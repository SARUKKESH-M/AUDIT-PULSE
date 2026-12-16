"""Secure streaming validation, SHA-256 hashing, and quarantine upload service."""

import asyncio
import codecs
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import io
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
from typing import Any, BinaryIO
import xml.etree.ElementTree as ET
import zipfile

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ledger import Ledger, get_ledger
from app.models.db import Control, EvidenceDocument, Framework
from app.services.auth_service import AuthenticatedPrincipal, SlidingWindowRateLimiter
from app.services.ledger_outbox import enqueue_outbox_event, reconcile_ledger_outbox
from app.services.ledger_service import append_db_ledger_entry
from app.services.role_service import VALID_ROLES, ensure_user_role
from app.services.scan_jobs import enqueue_scan_job
from app.services.storage import (
    DocumentStorage,
    StorageError,
    generate_quarantine_storage_key,
    get_document_storage,
)

logger = logging.getLogger("auditpulse.evidence_upload")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB hard limit
UPLOAD_CHUNK_SIZE = 64 * 1024  # 64 KiB fixed streaming chunk size
MAX_CSV_ROWS = 50_000
MAX_DOCX_ENTRIES = 500
MAX_DOCX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_DOCX_XML_MEMBER_BYTES = 2 * 1024 * 1024
MAX_DOCX_COMPRESSION_RATIO = 100
MAX_FILENAME_LENGTH = 180
MAX_NOTES_LENGTH = 1000
_RUN_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_CONTROL_BYTES_DISALLOWED = frozenset(range(0x00, 0x09)) | {0x0B, 0x0C} | frozenset(
    range(0x0E, 0x20)
)

# 20 uploads/min per user subject and 30 uploads/min per client IP
upload_user_rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)
upload_ip_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)

ALLOWED_EXTENSION_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}

_ACCEPTED_CLAIMED_MIMES: dict[str, frozenset[str]] = {
    ".pdf": frozenset({"", "application/pdf", "application/octet-stream"}),
    ".docx": frozenset(
        {
            "",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip",
            "application/x-zip-compressed",
            "application/octet-stream",
        }
    ),
    ".txt": frozenset({"", "text/plain", "application/octet-stream"}),
    ".md": frozenset(
        {"", "text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"}
    ),
    ".csv": frozenset(
        {
            "",
            "text/csv",
            "application/csv",
            "application/vnd.ms-excel",
            "text/plain",
            "application/octet-stream",
        }
    ),
    ".json": frozenset(
        {"", "application/json", "text/json", "text/plain", "application/octet-stream"}
    ),
    ".png": frozenset({"", "image/png", "application/octet-stream"}),
    ".jpg": frozenset({"", "image/jpeg", "image/pjpeg", "application/octet-stream"}),
    ".jpeg": frozenset({"", "image/jpeg", "image/pjpeg", "application/octet-stream"}),
}


class UploadError(Exception):
    """Domain error mapped cleanly to controlled HTTP status responses."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass(frozen=True)
class DuplicateMatch:
    """Safe metadata summary describing an existing matching document hash."""

    document_id: int
    original_filename: str
    uploaded_at: datetime
    lifecycle_status: str


@dataclass(frozen=True)
class UploadOutcome:
    """Verified upload result returned to the HTTP layer."""

    document: EvidenceDocument
    control: Control
    framework: Framework
    duplicate_detected: bool
    duplicate_of: DuplicateMatch | None


def sanitize_filename(raw_filename: str | None) -> tuple[str, str]:
    """Sanitize display filename, reject traversal, and return (clean_name, ext)."""
    if raw_filename is None or not raw_filename.strip():
        raise UploadError(400, "A filename is required.")
    if "\x00" in raw_filename:
        raise UploadError(400, "Invalid filename.")

    normalized_slashes = raw_filename.replace("\\", "/")
    segments = [seg for seg in normalized_slashes.split("/") if seg != ""]
    if any(seg in (".", "..") for seg in segments):
        raise UploadError(400, "Invalid filename: path traversal is not permitted.")

    basename = PurePosixPath(normalized_slashes).name
    cleaned = "".join(ch for ch in basename if ord(ch) >= 32 and ord(ch) != 127)
    cleaned = cleaned.strip().lstrip(".")
    if not cleaned or "/" in cleaned or "\\" in cleaned:
        raise UploadError(400, "Invalid filename.")

    ext = Path(cleaned).suffix.lower()
    if ext not in ALLOWED_EXTENSION_MIME:
        raise UploadError(
            415,
            f"Unsupported file extension {ext or '(none)'}. "
            f"Allowed: {', '.join(sorted(ALLOWED_EXTENSION_MIME))}.",
        )

    stem = Path(cleaned).stem.strip()
    if not stem:
        raise UploadError(400, "Invalid filename.")

    if len(cleaned) > MAX_FILENAME_LENGTH:
        max_stem_len = max(1, MAX_FILENAME_LENGTH - len(ext))
        cleaned = f"{stem[:max_stem_len]}{ext}"

    return cleaned, ext


def validate_claimed_mime(ext: str, raw_content_type: str | None) -> None:
    """Reject explicitly mismatched or dangerous browser-declared MIME types."""
    claimed = (raw_content_type or "").split(";", 1)[0].strip().lower()
    allowed_claimed = _ACCEPTED_CLAIMED_MIMES[ext]
    if claimed not in allowed_claimed:
        raise UploadError(
            415,
            f"Declared Content-Type {claimed!r} does not match extension {ext}.",
        )


def _validate_binary_signature(ext: str, stream: BinaryIO) -> None:
    """Validate actual file magic bytes / container structure from stream."""
    stream.seek(0)
    header = stream.read(16)

    if ext == ".pdf":
        if not header.startswith(b"%PDF-"):
            raise UploadError(415, "File content does not match a valid PDF signature.")
        return

    if ext == ".png":
        if not header.startswith(b"\x89PNG\r\n\x1a\n"):
            raise UploadError(415, "File content does not match a valid PNG signature.")
        return

    if ext in (".jpg", ".jpeg"):
        if not header.startswith(b"\xff\xd8\xff"):
            raise UploadError(415, "File content does not match a valid JPEG signature.")
        return

    if ext == ".docx":
        if not header.startswith(b"PK\x03\x04"):
            raise UploadError(415, "File content does not match a valid DOCX archive.")
        stream.seek(0)
        _validate_docx_container(stream)
        return

    raise UploadError(415, f"Unsupported binary extension {ext}.")


def _read_bounded_zip_member(zf: zipfile.ZipFile, member_name: str) -> bytes:
    """Read a single DOCX XML member with strict size cap to prevent memory bloat."""
    info = zf.getinfo(member_name)
    if info.file_size > MAX_DOCX_XML_MEMBER_BYTES:
        raise UploadError(415, f"DOCX XML entry {member_name} exceeds maximum safe size.")
    with zf.open(info, "r") as handle:
        data = handle.read(MAX_DOCX_XML_MEMBER_BYTES + 1)
    if len(data) > MAX_DOCX_XML_MEMBER_BYTES:
        raise UploadError(415, f"DOCX XML entry {member_name} exceeds declared size.")
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise UploadError(415, "DOCX XML contains prohibited DTD or ENTITY declarations.")
    return data


def _validate_docx_container(stream: BinaryIO) -> None:
    """Verify DOCX ZIP archive integrity, Word XML parts, and anti-ZIP-bomb limits."""
    try:
        with zipfile.ZipFile(stream, "r") as zf:
            infos = zf.infolist()
            if not infos or len(infos) > MAX_DOCX_ENTRIES:
                raise UploadError(415, "DOCX archive entry count is invalid or excessive.")

            total_uncompressed = 0
            for info in infos:
                if info.file_size < 0 or info.compress_size < 0:
                    raise UploadError(415, "Invalid DOCX archive entry sizes.")
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                    raise UploadError(
                        415,
                        "DOCX uncompressed content exceeds maximum safe limit.",
                    )
                if info.file_size > 1_000_000:
                    comp = max(1, info.compress_size)
                    if info.file_size / comp > MAX_DOCX_COMPRESSION_RATIO:
                        raise UploadError(
                            415,
                            "DOCX archive compression ratio exceeds safe threshold.",
                        )

            names = {info.filename for info in infos}
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise UploadError(
                    415,
                    "DOCX archive is missing required Word document structure.",
                )

            for required_xml in ("[Content_Types].xml", "word/document.xml"):
                xml_bytes = _read_bounded_zip_member(zf, required_xml)
                try:
                    ET.fromstring(xml_bytes)
                except ET.ParseError as exc:
                    raise UploadError(
                        415,
                        f"Invalid XML inside DOCX member {required_xml}.",
                    ) from exc
    except UploadError:
        raise
    except (zipfile.BadZipFile, RuntimeError, OSError, KeyError) as exc:
        raise UploadError(415, "Uploaded DOCX file is corrupted or invalid.") from exc


def _decode_strict_utf8_text(stream: BinaryIO) -> str:
    """Decode stream incrementally as strict UTF-8 without NUL or binary bytes."""
    stream.seek(0)
    decoder = codecs.getincrementaldecoder("utf-8")(errors="strict")
    parts: list[str] = []
    try:
        while True:
            chunk = stream.read(UPLOAD_CHUNK_SIZE)
            if not chunk:
                parts.append(decoder.decode(b"", final=True))
                break
            if any(b in _CONTROL_BYTES_DISALLOWED for b in chunk):
                raise UploadError(
                    415,
                    "Text document contains disallowed binary or control bytes.",
                )
            parts.append(decoder.decode(chunk, final=False))
    except UnicodeDecodeError as exc:
        raise UploadError(415, "Text document must be valid UTF-8.") from exc

    text = "".join(parts)
    if not text.strip():
        raise UploadError(415, "Text document must contain non-whitespace content.")
    return text


def _validate_text_format(ext: str, stream: BinaryIO) -> None:
    """Validate TXT, Markdown, JSON, and CSV content safely."""
    text = _decode_strict_utf8_text(stream)
    if ext in (".txt", ".md"):
        return

    if ext == ".json":
        try:
            json.loads(text)
        except json.JSONDecodeError as exc:
            raise UploadError(415, "Uploaded JSON file is malformed.") from exc
        return

    if ext == ".csv":
        try:
            reader = csv.reader(io.StringIO(text))
            row_count = 0
            for _ in reader:
                row_count += 1
                if row_count > MAX_CSV_ROWS:
                    raise UploadError(
                        415,
                        f"CSV exceeds maximum allowed row count ({MAX_CSV_ROWS}).",
                    )
            if row_count == 0:
                raise UploadError(415, "CSV file contains no rows.")
        except csv.Error as exc:
            raise UploadError(415, "Uploaded CSV file is malformed.") from exc
        return

    raise UploadError(415, f"Unsupported text extension {ext}.")


def validate_file_content(ext: str, stream: BinaryIO) -> str:
    """Validate uploaded file bytes against extension rules and return verified MIME."""
    if ext in (".pdf", ".png", ".jpg", ".jpeg", ".docx"):
        _validate_binary_signature(ext, stream)
    else:
        _validate_text_format(ext, stream)
    return ALLOWED_EXTENSION_MIME[ext]


def _normalize_run_id(raw_run_id: str | None) -> str | None:
    """Validate optional run_id parameter."""
    if raw_run_id is None:
        return None
    clean = raw_run_id.strip()
    if not clean:
        return None
    if not _RUN_ID_RE.fullmatch(clean):
        raise UploadError(400, "Invalid run_id format.")
    return clean


def _normalize_notes(raw_notes: str | None) -> str:
    """Sanitize optional upload notes."""
    if raw_notes is None:
        return ""
    cleaned = "".join(ch for ch in raw_notes if ord(ch) >= 32 or ch in "\n\t")
    cleaned = cleaned.strip()
    if len(cleaned) > MAX_NOTES_LENGTH:
        raise UploadError(
            400,
            f"Notes must not exceed {MAX_NOTES_LENGTH} characters.",
        )
    return cleaned


async def _stream_to_temp_file(upload_file: UploadFile) -> tuple[str, int, str]:
    """Stream UploadFile in fixed chunks, enforcing 10 MiB cap and computing SHA-256."""
    hasher = hashlib.sha256()
    total_bytes = 0
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix="auditpulse_stage_",
            delete=False,
        ) as tmp:
            tmp_path = tmp.name
            while True:
                chunk = await upload_file.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise UploadError(
                        413,
                        "Uploaded file exceeds the maximum allowed size of 10 MiB.",
                    )
                hasher.update(chunk)
                tmp.write(chunk)
            tmp.flush()

        if total_bytes == 0:
            raise UploadError(400, "Uploaded file is empty.")

        return tmp_path, total_bytes, hasher.hexdigest()
    except Exception:
        if tmp_path is not None:
            Path(tmp_path).unlink(missing_ok=True)
        raise


def enforce_upload_rate_limit(subject: str, client_ip: str) -> None:
    """Enforce per-user and per-IP sliding-window upload rate limits."""
    allowed_user, retry_user = upload_user_rate_limiter.check(f"user:{subject}")
    if not allowed_user:
        raise UploadError(
            429,
            f"Upload rate limit exceeded for user. Retry after {retry_user} seconds.",
        )
    allowed_ip, retry_ip = upload_ip_rate_limiter.check(f"ip:{client_ip}")
    if not allowed_ip:
        raise UploadError(
            429,
            f"Upload rate limit exceeded for client IP. Retry after {retry_ip} seconds.",
        )


async def upload_manual_evidence(
    db: AsyncSession,
    *,
    principal: AuthenticatedPrincipal,
    upload_file: UploadFile,
    control_id: int,
    run_id: str | None = None,
    notes: str | None = None,
    storage: DocumentStorage | None = None,
) -> UploadOutcome:
    """Validate, hash, store privately, and ledger a manual compliance document."""
    # 1. Database-backed authorization check
    role_record = await ensure_user_role(
        db,
        subject=principal.subject,
        verified_email=principal.email,
        email_verified=True,
    )
    if role_record.role not in VALID_ROLES:
        raise UploadError(403, "Caller is not authorized to upload evidence.")

    # 2. Control & framework verification
    control = await db.get(Control, control_id)
    if control is None:
        raise UploadError(400, f"Control {control_id} not found.")
    if control.evidence_kind != "document":
        raise UploadError(
            400,
            f"Control {control.code} does not accept manual document uploads "
            "(only evidence_kind='document' is accepted).",
        )
    framework = await db.get(Framework, control.framework_id)
    if framework is None:
        raise UploadError(400, f"Framework {control.framework_id} not found.")

    clean_run_id = _normalize_run_id(run_id)
    clean_notes = _normalize_notes(notes)
    clean_filename, ext = sanitize_filename(upload_file.filename)
    validate_claimed_mime(ext, upload_file.content_type)

    # 3. Stream upload in bounded chunks with incremental SHA-256
    tmp_path, file_size_bytes, sha256_hash = await _stream_to_temp_file(upload_file)

    storage_backend = storage or get_document_storage()
    storage_key = generate_quarantine_storage_key()
    stored_object = False
    ledger_appended = False
    doc_id_for_comp: int | None = None
    control_id_value = control.id
    uploaded_at = datetime.now(timezone.utc)

    try:
        # 4. Content signature validation from staged file (never full RAM read)
        with Path(tmp_path).open("rb") as staged_stream:
            verified_mime = validate_file_content(ext, staged_stream)

        # 5. Duplicate detection by (control_id, sha256_hash)
        dup_result = await db.execute(
            select(EvidenceDocument)
            .where(
                EvidenceDocument.control_id == control.id,
                EvidenceDocument.sha256_hash == sha256_hash,
                EvidenceDocument.lifecycle_status.notin_(
                    ("REJECTED_VALIDATION", "REJECTED_SECURITY")
                ),
            )
            .order_by(EvidenceDocument.uploaded_at.desc(), EvidenceDocument.id.desc())
        )
        existing_dup = dup_result.scalars().first()
        duplicate_match = (
            DuplicateMatch(
                document_id=existing_dup.id,
                original_filename=existing_dup.original_filename,
                uploaded_at=existing_dup.uploaded_at,
                lifecycle_status=existing_dup.lifecycle_status,
            )
            if existing_dup is not None
            else None
        )

        # 6. Persist object into private quarantine storage
        def _write_storage() -> None:
            with Path(tmp_path).open("rb") as staged_stream:
                storage_backend.put_stream(
                    storage_key,
                    staged_stream,
                    size_bytes=file_size_bytes,
                    content_type=verified_mime,
                )

        await asyncio.to_thread(_write_storage)
        stored_object = True

        # 7. Persist EvidenceDocument record (VALIDATING -> flush -> ledger -> AWAITING_SCAN -> commit)
        doc = EvidenceDocument(
            storage_key=storage_key,
            storage_backend=storage_backend.backend_name,
            original_filename=clean_filename,
            mime_type=verified_mime,
            file_size_bytes=file_size_bytes,
            sha256_hash=sha256_hash,
            uploaded_at=uploaded_at,
            uploaded_by_subject=principal.subject,
            uploaded_by_email=principal.email,
            lifecycle_status="VALIDATING",
            rejection_reason="",
            framework_id=framework.id,
            control_id=control.id,
            run_id=clean_run_id,
            evidence_id=None,
            metadata_json={
                "notes": clean_notes,
                "duplicate_detected": duplicate_match is not None,
                "scan_status": "pending",
            },
        )
        db.add(doc)
        await db.flush()
        doc_id_for_comp = doc.id

        # 8. Append tamper-evident ledger event (excluding PII, filename, key, and raw bytes)
        ledger_payload: dict[str, Any] = {
            "event_type": "evidence_upload",
            "document_id": doc.id,
            "control_id": control.id,
            "control_code": control.code,
            "framework_code": framework.code,
            "run_id": clean_run_id,
            "sha256_hash": sha256_hash,
            "file_size_bytes": file_size_bytes,
            "mime_type": verified_mime,
            "timestamp": uploaded_at.isoformat(),
            "actor_subject": principal.subject,
        }
        target_ledger = get_ledger()
        outbox_row = None
        if not isinstance(target_ledger, Ledger):
            target_ledger.append("evidence_upload", str(doc.id), ledger_payload)
            ledger_appended = True
            upload_seq_meta: dict[str, Any] = {}
        else:
            outbox_row = await enqueue_outbox_event(
                db,
                idempotency_key=f"evidence_upload:doc:{doc.id}",
                payload_type="evidence_upload",
                payload_id=str(doc.id),
                payload=ledger_payload,
            )
            ledger_appended = True
            upload_seq_meta = {}

        doc.lifecycle_status = "AWAITING_SCAN"
        scan_job = await enqueue_scan_job(db, document_id=doc.id)
        doc.metadata_json = {
            **doc.metadata_json,
            **upload_seq_meta,
            "scan_job_id": scan_job.id,
        }
        await db.flush()
        outbox_ids = (
            [outbox_row.id] if outbox_row is not None and outbox_row.id is not None else []
        )

        await db.commit()
        stored_object = False  # DB commit succeeded; never delete persisted quarantine object
        if outbox_ids:
            try:
                await reconcile_ledger_outbox(db, outbox_ids=outbox_ids)
            except Exception:
                # Outbox row remains safely committed as PENDING for reconciliation.
                pass
        await db.refresh(doc)
        return UploadOutcome(
            document=doc,
            control=control,
            framework=framework,
            duplicate_detected=duplicate_match is not None,
            duplicate_of=duplicate_match,
        )

    except UploadError:
        raise
    except StorageError as exc:
        await db.rollback()
        if stored_object:
            try:
                await asyncio.to_thread(storage_backend.delete_object, storage_key)
            except Exception:
                pass
        raise UploadError(500, "Document storage service failed during upload.") from exc
    except Exception as exc:
        await db.rollback()
        if stored_object:
            try:
                await asyncio.to_thread(storage_backend.delete_object, storage_key)
            except Exception:
                pass
        if ledger_appended and doc_id_for_comp is not None:
            comp_payload = {
                "event_type": "evidence_upload_failed",
                "document_id": doc_id_for_comp,
                "control_id": control_id_value,
                "sha256_hash": sha256_hash,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "reason": "database_commit_failed",
            }
            try:
                await append_db_ledger_entry(
                    db,
                    payload_type="evidence_upload_failed",
                    payload_id=str(doc_id_for_comp),
                    payload=comp_payload,
                )
            except Exception as comp_exc:
                # Never fall back to local-only ledger writes when authoritative DB is unavailable.
                logger.error(
                    "Authoritative DB ledger unavailable while recording upload failure for doc_id=%s (%s).",
                    doc_id_for_comp,
                    type(comp_exc).__name__,
                )
                raise UploadError(
                    503,
                    "Authoritative ledger database is unavailable; upload rolled back cleanly.",
                ) from comp_exc
        raise UploadError(
            500,
            "Failed to finalize evidence upload cleanly.",
        ) from exc
    finally:
        Path(tmp_path).unlink(missing_ok=True)
