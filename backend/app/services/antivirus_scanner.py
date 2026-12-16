"""Fail-closed ClamAV antivirus scanning service using clamd INSTREAM protocol."""

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
import socket
import struct
import tempfile
from typing import BinaryIO, Protocol, runtime_checkable

from app.core.config import settings
from app.services.storage import DocumentStorage, StorageError

MAX_SCAN_BYTES = 10 * 1024 * 1024
SCAN_CHUNK_SIZE = 64 * 1024
_MAX_SCAN_RESPONSE_BYTES = 4096
_MAX_VERSION_LEN = 160
_MAX_SIGNATURE_LEN = 256
_MAX_ERROR_LEN = 300


class ScanVerdict(str, Enum):
    """Normalized fail-closed antivirus scan outcomes."""

    CLEAN = "CLEAN"
    INFECTED = "INFECTED"
    ERROR = "ERROR"


@dataclass(frozen=True)
class ScanResult:
    """Structured result emitted by an antivirus scanner."""

    verdict: ScanVerdict
    scanner_version: str = ""
    signature: str = ""
    error_message: str = ""


def _sanitize_text(raw: str, max_len: int) -> str:
    """Strip control characters and bound diagnostic strings stored in DB/API."""
    cleaned = "".join(ch for ch in raw if 32 <= ord(ch) < 127).strip()
    if len(cleaned) > max_len:
        return cleaned[: max_len - 3] + "..."
    return cleaned


def parse_clamd_response(raw_response: bytes) -> tuple[ScanVerdict, str, str]:
    """Strictly parse a clamd INSTREAM response; fail closed on anything unexpected.

    Returns ``(verdict, signature, error_message)``.
    """
    if not raw_response:
        return ScanVerdict.ERROR, "", "ClamAV returned an empty response."
    if b"\x00" not in raw_response:
        return ScanVerdict.ERROR, "", "ClamAV response was truncated or missing terminator."

    frame, _rest = raw_response.split(b"\x00", 1)
    try:
        text = frame.decode("utf-8", errors="strict").strip()
    except UnicodeDecodeError:
        return ScanVerdict.ERROR, "", "ClamAV returned non-UTF-8 response bytes."

    if text == "stream: OK":
        return ScanVerdict.CLEAN, "", ""

    if text.startswith("stream: ") and text.endswith(" FOUND"):
        sig = _sanitize_text(text[len("stream: ") : -len(" FOUND")], _MAX_SIGNATURE_LEN)
        if not sig:
            return ScanVerdict.ERROR, "", "ClamAV reported FOUND without a threat signature."
        return ScanVerdict.INFECTED, sig, ""

    safe_msg = _sanitize_text(text, _MAX_ERROR_LEN) or "Malformed ClamAV response."
    return ScanVerdict.ERROR, "", f"ClamAV scan failed: {safe_msg}"


@runtime_checkable
class AntivirusScanner(Protocol):
    """Protocol for scanning quarantined document streams."""

    def scan_storage_object(
        self,
        storage: DocumentStorage,
        storage_key: str,
    ) -> ScanResult:
        """Scan actual bytes stored at storage_key and return normalized ScanResult."""


class ClamAVScanner:
    """ClamAV daemon client supporting TCP and Unix domain sockets via zINSTREAM."""

    def __init__(
        self,
        *,
        host: str | None = None,
        port: int | None = None,
        socket_path: str | None = None,
        connect_timeout: float | None = None,
        scan_timeout: float | None = None,
    ) -> None:
        self.host = (settings.clamav_host if host is None else host).strip()
        self.port = settings.clamav_port if port is None else port
        self.socket_path = (
            settings.clamav_socket if socket_path is None else socket_path
        ).strip()
        self.connect_timeout = (
            settings.clamav_connect_timeout_seconds
            if connect_timeout is None
            else connect_timeout
        )
        self.scan_timeout = (
            settings.clamav_scan_timeout_seconds
            if scan_timeout is None
            else scan_timeout
        )

    def _open_connection(self) -> socket.socket:
        """Open a TCP or Unix domain socket to clamd with bounded connect timeout."""
        if self.socket_path:
            if not hasattr(socket, "AF_UNIX"):
                raise OSError("Unix domain sockets are unsupported on this platform.")
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(self.connect_timeout)
            try:
                sock.connect(self.socket_path)
            except Exception:
                sock.close()
                raise
            return sock

        return socket.create_connection(
            (self.host, self.port),
            timeout=self.connect_timeout,
        )

    def _read_null_frame(self, sock: socket.socket) -> bytes:
        """Read up to _MAX_SCAN_RESPONSE_BYTES until trailing NUL byte or EOF."""
        chunks: list[bytes] = []
        total = 0
        while total < _MAX_SCAN_RESPONSE_BYTES:
            data = sock.recv(_MAX_SCAN_RESPONSE_BYTES - total)
            if not data:
                break
            chunks.append(data)
            total += len(data)
            if b"\x00" in data:
                break
        return b"".join(chunks)

    def query_version(self) -> str:
        """Query clamd VERSION string safely; return empty string on failure."""
        try:
            with self._open_connection() as sock:
                sock.settimeout(self.connect_timeout)
                sock.sendall(b"zVERSION\x00")
                raw = self._read_null_frame(sock)
                if b"\x00" not in raw:
                    return ""
                frame, _ = raw.split(b"\x00", 1)
                return _sanitize_text(frame.decode("utf-8", errors="replace"), _MAX_VERSION_LEN)
        except Exception:
            return ""

    def scan_stream(self, stream: BinaryIO) -> ScanResult:
        """Stream bytes from binary stream to clamd using zINSTREAM protocol."""
        version = self.query_version()
        try:
            with self._open_connection() as sock:
                sock.settimeout(self.scan_timeout)
                sock.sendall(b"zINSTREAM\x00")
                total_sent = 0
                while True:
                    chunk = stream.read(SCAN_CHUNK_SIZE)
                    if not chunk:
                        break
                    total_sent += len(chunk)
                    if total_sent > MAX_SCAN_BYTES:
                        return ScanResult(
                            verdict=ScanVerdict.ERROR,
                            scanner_version=version,
                            error_message="Document exceeded maximum scannable size limit.",
                        )
                    sock.sendall(struct.pack("!I", len(chunk)) + chunk)

                if total_sent == 0:
                    return ScanResult(
                        verdict=ScanVerdict.ERROR,
                        scanner_version=version,
                        error_message="Cannot scan an empty document stream.",
                    )

                sock.sendall(struct.pack("!I", 0))
                raw_response = self._read_null_frame(sock)
        except TimeoutError:
            return ScanResult(
                verdict=ScanVerdict.ERROR,
                scanner_version=version,
                error_message="ClamAV scan timed out.",
            )
        except OSError as exc:
            return ScanResult(
                verdict=ScanVerdict.ERROR,
                scanner_version=version,
                error_message=_sanitize_text(
                    f"ClamAV daemon unavailable: {exc.__class__.__name__}",
                    _MAX_ERROR_LEN,
                ),
            )
        except Exception as exc:
            return ScanResult(
                verdict=ScanVerdict.ERROR,
                scanner_version=version,
                error_message=_sanitize_text(
                    f"Unexpected ClamAV failure: {exc.__class__.__name__}",
                    _MAX_ERROR_LEN,
                ),
            )

        verdict, signature, err_msg = parse_clamd_response(raw_response)
        return ScanResult(
            verdict=verdict,
            scanner_version=version or "clamd",
            signature=signature,
            error_message=err_msg,
        )

    def scan_storage_object(
        self,
        storage: DocumentStorage,
        storage_key: str,
    ) -> ScanResult:
        """Stage private object bytes to a bounded temp file and scan via ClamAV."""
        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix="auditpulse_scan_",
                delete=False,
            ) as staged:
                tmp_path = staged.name
                total = 0
                with storage.open_stream(storage_key) as source:
                    while True:
                        chunk = source.read(SCAN_CHUNK_SIZE)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > MAX_SCAN_BYTES:
                            return ScanResult(
                                verdict=ScanVerdict.ERROR,
                                error_message="Stored document exceeds maximum scannable size.",
                            )
                        staged.write(chunk)
                staged.flush()

            if total == 0:
                return ScanResult(
                    verdict=ScanVerdict.ERROR,
                    error_message="Stored document is empty and cannot be verified clean.",
                )

            with Path(tmp_path).open("rb") as scan_handle:
                return self.scan_stream(scan_handle)
        except StorageError as exc:
            return ScanResult(
                verdict=ScanVerdict.ERROR,
                error_message=_sanitize_text(
                    f"Failed to retrieve document from storage: {exc}",
                    _MAX_ERROR_LEN,
                ),
            )
        except OSError as exc:
            return ScanResult(
                verdict=ScanVerdict.ERROR,
                error_message=_sanitize_text(
                    f"Temporary scan staging error: {exc.__class__.__name__}",
                    _MAX_ERROR_LEN,
                ),
            )
        finally:
            if tmp_path is not None:
                Path(tmp_path).unlink(missing_ok=True)


def get_antivirus_scanner() -> AntivirusScanner:
    """Return the configured ClamAV antivirus scanner instance."""
    return ClamAVScanner()
