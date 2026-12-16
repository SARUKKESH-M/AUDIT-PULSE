"""Hash-chained, Merkle-rooted, append-only evidence ledger."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
import threading
from typing import Any, TextIO

from app.core.config import DATA_DIR

LEDGER_PATH = DATA_DIR / "ledger.jsonl"
_singleton: "Ledger | None" = None


def _sha(*parts: bytes) -> str:
    """Compute hex-encoded SHA-256 over the concatenation of byte parts."""
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part)
    return digest.hexdigest()


def _canonical_json(payload: dict[str, Any]) -> bytes:
    """Serialize a payload dictionary into deterministic UTF-8 JSON bytes."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _payload_hash(payload: dict[str, Any]) -> str:
    """Hash a canonicalized payload dictionary using SHA-256."""
    return _sha(_canonical_json(payload))


def _leaf_hash(prev_leaf_hash: str, timestamp: str, payload_hash: str) -> str:
    """Bind a ledger entry to its predecessor leaf hash and timestamp."""
    return _sha(
        prev_leaf_hash.encode("utf-8"),
        timestamp.encode("utf-8"),
        payload_hash.encode("utf-8"),
    )


def _merkle_root(leaf_hashes: list[str]) -> str:
    """Compute an RFC 6962-style binary Merkle root over leaf hashes."""
    if not leaf_hashes:
        return _sha()
    level = list(leaf_hashes)
    while len(level) > 1:
        if len(level) % 2 == 1:
            level.append(level[-1])
        level = [
            _sha(bytes.fromhex(level[i]), bytes.fromhex(level[i + 1]))
            for i in range(0, len(level), 2)
        ]
    return level[0]


@dataclass(frozen=True)
class LedgerEntry:
    """Immutable record stored in the append-only evidence ledger."""

    seq: int
    timestamp: str
    payload_type: str
    payload_id: str
    payload: dict[str, Any]
    payload_hash: str
    leaf_hash: str
    prev_leaf_hash: str
    merkle_root: str

    def to_json_line(self) -> str:
        """Serialize the full entry, including payload, as a single JSONL line."""
        return json.dumps(asdict(self), separators=(",", ":"), sort_keys=True)

    def to_api_dict(self) -> dict[str, Any]:
        """Return entry metadata without the embedded payload."""
        return {
            "seq": self.seq,
            "timestamp": self.timestamp,
            "payload_type": self.payload_type,
            "payload_id": self.payload_id,
            "payload_hash": self.payload_hash,
            "leaf_hash": self.leaf_hash,
            "prev_leaf_hash": self.prev_leaf_hash,
            "merkle_root": self.merkle_root,
        }


class TamperedLedgerError(Exception):
    """Raised or reported when ledger integrity verification fails."""

    def __init__(self, seq: int, reason: str) -> None:
        self.seq = seq
        self.reason = reason
        super().__init__(f"ledger tamper detected at seq={seq}: {reason}")


def verify_ledger_entries(entries: Sequence[LedgerEntry]) -> tuple[bool, list[TamperedLedgerError]]:
    """Verify sequential ordering, payload hashes, chain links, and Merkle roots."""
    errors: list[TamperedLedgerError] = []
    prev = ""
    leaf_hashes: list[str] = []

    for expected_seq, entry in enumerate(entries):
        if entry.seq != expected_seq:
            errors.append(
                TamperedLedgerError(
                    entry.seq,
                    f"sequence gap or mismatch — expected seq={expected_seq}",
                )
            )
        recomputed_payload_hash = _payload_hash(entry.payload)
        if recomputed_payload_hash != entry.payload_hash:
            errors.append(
                TamperedLedgerError(
                    entry.seq,
                    "payload hash mismatch — payload was edited after signing",
                )
            )

        if entry.prev_leaf_hash != prev:
            errors.append(
                TamperedLedgerError(
                    entry.seq,
                    "prev_leaf_hash mismatch — predecessor chain link was altered",
                )
            )

        expected_leaf = _leaf_hash(prev, entry.timestamp, recomputed_payload_hash)
        if expected_leaf != entry.leaf_hash:
            errors.append(
                TamperedLedgerError(
                    entry.seq,
                    "leaf hash / chain broken — timestamp or hash was forged",
                )
            )
        leaf_hashes.append(entry.leaf_hash)
        prev = entry.leaf_hash

        expected_root = _merkle_root(leaf_hashes)
        if expected_root != entry.merkle_root:
            errors.append(
                TamperedLedgerError(
                    entry.seq,
                    "merkle root mismatch — tree structure was altered",
                )
            )

    return (len(errors) == 0, errors)


class Ledger:
    """Append-only, hash-chained, Merkle-rooted JSONL evidence log / cache."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._entries: list[LedgerEntry] = []
        self._leaf_hashes: list[str] = []
        self._peaks: list[str | None] = []
        self._file_handle: TextIO | None = None
        self._demo_tampered: bool = False
        self._lock = threading.Lock()
        if path.exists():
            self._load()

    def _rebuild_peak(self, leaf_hash: str) -> str:
        """Fold a leaf hash into MMR peaks and return the RFC 6962-equivalent root."""
        node = leaf_hash
        idx = 0
        while idx < len(self._peaks) and self._peaks[idx] is not None:
            left_peak = self._peaks[idx]
            assert left_peak is not None
            node = _sha(bytes.fromhex(left_peak), bytes.fromhex(node))
            self._peaks[idx] = None
            idx += 1
        if idx < len(self._peaks):
            self._peaks[idx] = node
        else:
            self._peaks.append(node)

        first = 0
        while first < len(self._peaks) and self._peaks[first] is None:
            first += 1
        if first >= len(self._peaks):
            return _sha()

        cur = self._peaks[first]
        assert cur is not None
        cur_height = first
        for level in range(first + 1, len(self._peaks)):
            peak = self._peaks[level]
            if peak is None:
                continue
            while cur_height < level:
                cur = _sha(bytes.fromhex(cur), bytes.fromhex(cur))
                cur_height += 1
            cur = _sha(bytes.fromhex(peak), bytes.fromhex(cur))
            cur_height += 1
        return cur

    def _get_file_handle(self) -> TextIO:
        """Lazily open and cache the append-mode file handle."""
        if self._file_handle is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._file_handle = self.path.open("a", encoding="utf-8")
        return self._file_handle

    def close(self) -> None:
        """Close the cached append file handle if currently open."""
        if self._file_handle is not None:
            self._file_handle.close()
            self._file_handle = None

    def _load(self) -> None:
        """Load existing ledger entries from the backing JSONL file."""
        with self.path.open("r", encoding="utf-8") as handle:
            for raw_line in handle:
                line = raw_line.strip()
                if not line:
                    continue
                data = json.loads(line)
                entry = LedgerEntry(**data)
                self._entries.append(entry)
                self._leaf_hashes.append(entry.leaf_hash)
                self._rebuild_peak(entry.leaf_hash)

    def append(
        self,
        payload_type: str,
        payload_id: str,
        payload: dict[str, Any],
    ) -> LedgerEntry:
        """Append a new tamper-evident entry and persist it to disk."""
        with self._lock:
            seq = len(self._entries)
            timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            prev = self._entries[-1].leaf_hash if self._entries else ""
            payload_hash = _payload_hash(payload)
            leaf_hash = _leaf_hash(prev, timestamp, payload_hash)
            self._leaf_hashes.append(leaf_hash)
            root = self._rebuild_peak(leaf_hash)
            entry = LedgerEntry(
                seq,
                timestamp,
                payload_type,
                payload_id,
                payload,
                payload_hash,
                leaf_hash,
                prev,
                root,
            )
            handle = self._get_file_handle()
            handle.write(entry.to_json_line() + "\n")
            handle.flush()
            self._entries.append(entry)
            return entry

    def mirror_entry(self, entry: LedgerEntry) -> bool:
        """Append an authoritative DB-committed entry to local cache if contiguous."""
        with self._lock:
            if self._demo_tampered:
                return False
            expected_seq = len(self._entries)
            expected_prev = self._entries[-1].leaf_hash if self._entries else ""
            if entry.seq != expected_seq or entry.prev_leaf_hash != expected_prev:
                return False
            self._leaf_hashes.append(entry.leaf_hash)
            self._rebuild_peak(entry.leaf_hash)
            handle = self._get_file_handle()
            handle.write(entry.to_json_line() + "\n")
            handle.flush()
            self._entries.append(entry)
            return True

    def replace_from_entries(self, entries: Sequence[LedgerEntry]) -> None:
        """Reconstruct in-memory state and derived JSONL cache from authoritative DB rows."""
        with self._lock:
            self.close()
            self._entries.clear()
            self._leaf_hashes.clear()
            self._peaks.clear()
            self._demo_tampered = False

            for entry in entries:
                self._entries.append(entry)
                self._leaf_hashes.append(entry.leaf_hash)
                self._rebuild_peak(entry.leaf_hash)

            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=self.path.parent,
                    prefix=".ledger_sync_",
                    delete=False,
                ) as tmp:
                    tmp_path = Path(tmp.name)
                    for entry in self._entries:
                        tmp.write(entry.to_json_line() + "\n")
                    tmp.flush()
                os.replace(tmp_path, self.path)
            except OSError:
                pass

    def verify(self) -> tuple[bool, list[TamperedLedgerError]]:
        """Recompute payload hashes, chain links, and Merkle roots across entries."""
        with self._lock:
            return verify_ledger_entries(self._entries)

    def verify_disk_consistency(self, expected_entries: Sequence[LedgerEntry]) -> bool:
        """Verify memory and disk JSONL cache match authoritative entries element-for-element."""
        with self._lock:
            if len(self._entries) != len(expected_entries):
                return False
            for cached_entry, expected_entry in zip(self._entries, expected_entries):
                if cached_entry != expected_entry:
                    return False

            if not expected_entries:
                if not self.path.exists():
                    return True
                try:
                    raw = self.path.read_text(encoding="utf-8").strip()
                except OSError:
                    return False
                return raw == ""

            if not self.path.exists():
                return False
            try:
                disk_entries: list[LedgerEntry] = []
                with self.path.open("r", encoding="utf-8") as handle:
                    for raw_line in handle:
                        line = raw_line.strip()
                        if not line:
                            continue
                        disk_entries.append(LedgerEntry(**json.loads(line)))
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                return False

            if len(disk_entries) != len(expected_entries):
                return False
            for disk_entry, expected_entry in zip(disk_entries, expected_entries):
                if disk_entry != expected_entry:
                    return False

            ok, _ = verify_ledger_entries(disk_entries)
            return ok

    def all_entries(self) -> list[LedgerEntry]:
        """Return a shallow copy of all entries currently in the ledger."""
        return list(self._entries)

    def latest_root(self) -> str:
        """Return the latest Merkle root, or the empty-tree SHA-256 constant."""
        return self._entries[-1].merkle_root if self._entries else _sha()

    def __len__(self) -> int:
        """Return the number of entries in the ledger."""
        return len(self._entries)

    def _tamper_for_demo(self, seq: int) -> None:
        """DEMO ONLY: Forge a leaf hash on disk to prove verification fails."""
        with self._lock:
            self.close()
            self._demo_tampered = True
            with self.path.open("r", encoding="utf-8") as handle:
                lines = [line.strip() for line in handle if line.strip()]
            target = json.loads(lines[seq])
            target["leaf_hash"] = "0" * 64
            lines[seq] = json.dumps(target, separators=(",", ":"), sort_keys=True)
            with self.path.open("w", encoding="utf-8") as handle:
                for line in lines:
                    handle.write(line + "\n")
            self._entries.clear()
            self._leaf_hashes.clear()
            self._peaks.clear()
            self._load()


def get_ledger() -> Ledger:
    """Return the process-wide Ledger singleton."""
    global _singleton
    if _singleton is None:
        _singleton = Ledger(LEDGER_PATH)
    return _singleton

