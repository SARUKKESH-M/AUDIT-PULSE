"""Database-backed scan queue, GitHub Actions dispatch, signed runner callbacks, and recovery."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import logging
import re
import secrets
from typing import Any

import httpx
from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.db import (
    Control,
    EvidenceDocument,
    Framework,
    SCAN_JOB_ACTIVE_STATES,
    ScanJob,
    ScanRunnerNonce,
    validate_document_lifecycle_transition,
)
from app.services.antivirus_scanner import ScanResult, ScanVerdict
from app.services.ledger_outbox import enqueue_outbox_event, reconcile_ledger_outbox
from app.services.storage import (
    DocumentStorage,
    StorageError,
    get_document_storage,
    redact_signed_url,
)

logger = logging.getLogger("auditpulse.scan_jobs")

_RETRY_BACKOFF_BASE_SECONDS = 5
_NONCE_RE = re.compile(r"^[A-Za-z0-9._-]{16,128}$")
_SIGNATURE_RE = re.compile(r"^[0-9a-f]{64}$")
_TERMINAL_UNSCANNABLE_STATES = frozenset(
    {
        "INFECTED",
        "REJECTED",
        "REJECTED_SECURITY",
        "REJECTED_VALIDATION",
        "SUPERSEDED",
    }
)
_POST_SCAN_NON_SCANNABLE_STATES = frozenset(
    {
        "CLEAN",
        "PENDING_REVIEW",
        "ACCEPTED",
        "AVAILABLE_FOR_EVALUATION",
    }
)


class ScanJobError(Exception):
    """Domain error mapped cleanly to HTTP error responses for scan endpoints."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


def _utcnow() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def _as_utc(value: datetime | None) -> datetime | None:
    """Normalize SQLite-naive datetimes to timezone-aware UTC."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of a single-use runner claim token."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _sanitize_diag(raw: str, max_len: int = 300) -> str:
    """Strip URL query secrets, control characters, and bound diagnostic strings."""
    redacted = redact_signed_url(raw)
    clean = "".join(ch for ch in redacted if 32 <= ord(ch) < 127).strip()
    if len(clean) > max_len:
        return clean[: max_len - 3] + "..."
    return clean


def _retry_delay_seconds(attempt_count: int) -> int:
    """Compute bounded exponential backoff in seconds for transient scan errors."""
    return min(300, _RETRY_BACKOFF_BASE_SECONDS * (2 ** max(0, attempt_count - 1)))


def _base_ledger_payload(
    *,
    event_type: str,
    doc: EvidenceDocument,
    control: Control,
    framework: Framework,
    now: datetime,
) -> dict[str, Any]:
    """Construct privacy-preserving scan ledger metadata without filenames/keys/PII."""
    return {
        "event_type": event_type,
        "document_id": doc.id,
        "control_id": control.id,
        "control_code": control.code,
        "framework_code": framework.code,
        "run_id": doc.run_id,
        "sha256_hash": doc.sha256_hash,
        "timestamp": now.isoformat(),
    }


def sign_runner_request(
    *,
    method_tag: str,
    timestamp: str,
    nonce: str,
    body_bytes: bytes,
    secret: str,
) -> str:
    """Compute HMAC-SHA256 signature for protected GitHub Actions runner requests."""
    body_sha = hashlib.sha256(body_bytes).hexdigest()
    canonical = f"{method_tag.upper()}\n{timestamp}\n{nonce}\n{body_sha}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


async def verify_runner_request(
    db: AsyncSession,
    *,
    method_tag: str,
    timestamp_header: str,
    nonce_header: str,
    signature_header: str,
    body_bytes: bytes,
) -> None:
    """Authenticate HMAC signature, clock window, and single-use nonce for runner APIs."""
    secret = settings.scan_callback_secret.strip()
    if not secret:
        raise ScanJobError(401, "Runner callback authentication is not configured.")

    ts_clean = timestamp_header.strip()
    nonce_clean = nonce_header.strip()
    sig_clean = signature_header.strip().lower()

    if not ts_clean or not nonce_clean or not sig_clean:
        raise ScanJobError(401, "Missing runner authentication headers.")
    if not _NONCE_RE.fullmatch(nonce_clean) or not _SIGNATURE_RE.fullmatch(sig_clean):
        raise ScanJobError(401, "Malformed runner authentication headers.")

    try:
        ts_epoch = int(ts_clean)
    except ValueError as exc:
        raise ScanJobError(401, "Invalid runner request timestamp.") from exc

    now = _utcnow()
    now_epoch = int(now.timestamp())
    max_skew = settings.scan_callback_max_skew_seconds
    if abs(now_epoch - ts_epoch) > max_skew:
        raise ScanJobError(401, "Runner request timestamp outside allowed window.")

    expected_sig = sign_runner_request(
        method_tag=method_tag,
        timestamp=ts_clean,
        nonce=nonce_clean,
        body_bytes=body_bytes,
        secret=secret,
    )
    if not hmac.compare_digest(sig_clean.encode("ascii"), expected_sig.encode("ascii")):
        raise ScanJobError(401, "Invalid runner request signature.")

    await db.execute(delete(ScanRunnerNonce).where(ScanRunnerNonce.expires_at < now))
    nonce_record = ScanRunnerNonce(
        nonce=nonce_clean,
        expires_at=now + timedelta(seconds=max_skew * 2),
        consumed_at=now,
    )
    try:
        async with db.begin_nested():
            db.add(nonce_record)
            await db.flush()
    except IntegrityError as exc:
        raise ScanJobError(401, "Runner request nonce has already been consumed.") from exc


async def enqueue_scan_job(
    db: AsyncSession,
    *,
    document_id: int,
    max_attempts: int | None = None,
    allow_retry_error: bool = False,
) -> ScanJob:
    """Create or return the active ScanJob for an eligible quarantined document."""
    doc = await db.get(EvidenceDocument, document_id)
    if doc is None:
        raise ScanJobError(404, f"Evidence document {document_id} not found.")

    if doc.lifecycle_status in _TERMINAL_UNSCANNABLE_STATES:
        raise ScanJobError(
            409,
            f"Document {document_id} is in {doc.lifecycle_status} state and cannot be scanned.",
        )

    existing_active = (
        await db.execute(
            select(ScanJob).where(
                ScanJob.document_id == document_id,
                ScanJob.status.in_(SCAN_JOB_ACTIVE_STATES),
            )
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        return existing_active

    if (
        doc.lifecycle_status in _POST_SCAN_NON_SCANNABLE_STATES
        or doc.evidence_id is not None
    ):
        raise ScanJobError(
            409,
            f"Document {document_id} is already in {doc.lifecycle_status} state.",
        )

    if doc.lifecycle_status == "SCAN_ERROR" and not allow_retry_error:
        raise ScanJobError(
            409,
            f"Document {document_id} requires explicit retry from SCAN_ERROR state.",
        )

    if doc.lifecycle_status not in ("AWAITING_SCAN", "SCAN_ERROR", "VALIDATED"):
        raise ScanJobError(
            409,
            f"Document {document_id} cannot be queued from state {doc.lifecycle_status}.",
        )

    now = _utcnow()
    attempts = max_attempts if max_attempts is not None else settings.scan_job_max_attempts
    job = ScanJob(
        document_id=document_id,
        status="QUEUED",
        attempt_count=0,
        max_attempts=max(1, attempts),
        worker_id="",
        claim_token_digest="",
        dispatch_status="",
        last_error="",
        available_at=now,
    )
    try:
        async with db.begin_nested():
            db.add(job)
            await db.flush()
    except IntegrityError:
        concurrent = (
            await db.execute(
                select(ScanJob).where(
                    ScanJob.document_id == document_id,
                    ScanJob.status.in_(SCAN_JOB_ACTIVE_STATES),
                )
            )
        ).scalar_one_or_none()
        if concurrent is not None:
            return concurrent
        raise

    return job


async def dispatch_scan_workflow(db: AsyncSession, job_id: int) -> bool:
    """Trigger GitHub Actions ClamAV workflow dispatch safely; fail closed on error."""
    job = await db.get(ScanJob, job_id)
    if job is None:
        return False

    if not settings.scan_dispatch_enabled:
        job.dispatch_status = "disabled"
        await db.commit()
        return False

    repo = settings.github_actions_repo.strip()
    workflow_id = settings.github_actions_workflow_id.strip() or "clamav-scan.yml"
    ref = settings.github_actions_ref.strip() or "main"
    token = settings.github_actions_token.strip()
    if not repo or not token:
        job.dispatch_status = "dispatch_failed"
        job.last_error = "GitHub Actions workflow dispatch is enabled but unconfigured."
        await db.commit()
        return False

    url = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow_id}/dispatches"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {
        "ref": ref,
        "inputs": {"job_id": str(job_id)},
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
        if 200 <= resp.status_code < 300:
            job.dispatch_status = "dispatched"
            job.updated_at = _utcnow()
            await db.commit()
            return True

        job.dispatch_status = "dispatch_failed"
        job.last_error = f"GitHub Actions dispatch failed with HTTP {resp.status_code}."
        job.updated_at = _utcnow()
        await db.commit()
        return False
    except Exception as exc:
        job.dispatch_status = "dispatch_failed"
        job.last_error = _sanitize_diag(
            f"GitHub Actions dispatch error: {exc.__class__.__name__}"
        )
        job.updated_at = _utcnow()
        await db.commit()
        return False


async def reclaim_abandoned_jobs(
    db: AsyncSession,
    *,
    now: datetime | None = None,
) -> int:
    """Recover RUNNING jobs whose runner lease expired (e.g., runner crash or callback drop)."""
    current = now or _utcnow()
    expired_jobs = (
        (
            await db.execute(
                select(ScanJob).where(
                    ScanJob.status == "RUNNING",
                    ScanJob.lease_expires_at.is_not(None),
                    ScanJob.lease_expires_at < current,
                )
            )
        )
        .scalars()
        .all()
    )
    if not expired_jobs:
        return 0

    recovered = 0
    outbox_rows = []
    for job in expired_jobs:
        doc = await db.get(EvidenceDocument, job.document_id)
        if doc is not None and doc.lifecycle_status == "SCANNING":
            validate_document_lifecycle_transition(doc.lifecycle_status, "SCAN_ERROR")
            doc.lifecycle_status = "SCAN_ERROR"
            doc.scan_outcome = "ERROR"
            doc.review_status = "NOT_READY"
            doc.scan_completed_at = current
            doc.scan_error_message = "Runner lease expired before scan callback arrived."
            doc.metadata_json = {
                **(doc.metadata_json or {}),
                "scan_status": "error",
            }
            control = await db.get(Control, doc.control_id)
            framework = await db.get(Framework, doc.framework_id)
            if control is not None and framework is not None:
                payload = _base_ledger_payload(
                    event_type="evidence_scan_error",
                    doc=doc,
                    control=control,
                    framework=framework,
                    now=current,
                )
                payload["job_id"] = job.id
                payload["attempt"] = job.attempt_count
                payload["error"] = "runner_lease_expired"
                row = await enqueue_outbox_event(
                    db,
                    idempotency_key=f"evidence_scan_error:job:{job.id}:attempt:{job.attempt_count}:lease",
                    payload_type="evidence_scan_error",
                    payload_id=str(doc.id),
                    payload=payload,
                )
                outbox_rows.append(row)

        job.worker_id = ""
        job.claim_token_digest = ""
        job.lease_expires_at = None
        if job.attempt_count < job.max_attempts:
            delay = _retry_delay_seconds(job.attempt_count)
            job.status = "RETRY_WAIT"
            job.available_at = current + timedelta(seconds=delay)
            job.last_error = "Runner lease expired before callback completed; scheduled retry."
        else:
            job.status = "FAILED"
            job.completed_at = current
            job.last_error = "Runner lease expired after maximum scan attempts."
        job.updated_at = current
        recovered += 1

    await db.flush()
    outbox_ids = [r.id for r in outbox_rows if r.id is not None]
    await db.commit()
    if outbox_ids:
        await reconcile_ledger_outbox(db, outbox_ids=outbox_ids)
    return recovered


async def claim_scan_job_for_runner(
    db: AsyncSession,
    *,
    worker_id: str,
    job_id: int | None = None,
    lease_seconds: int | None = None,
    storage: DocumentStorage | None = None,
) -> dict[str, Any]:
    """Reclaim expired leases and atomically claim one queued/due job with a bound claim token."""
    now = _utcnow()
    await reclaim_abandoned_jobs(db, now=now)

    due_stmt = select(ScanJob.id).where(
        or_(
            ScanJob.status == "QUEUED",
            and_(ScanJob.status == "RETRY_WAIT", ScanJob.available_at <= now),
        ),
        ScanJob.attempt_count < ScanJob.max_attempts,
    )
    if job_id is not None:
        due_stmt = due_stmt.where(ScanJob.id == job_id)
    due_stmt = due_stmt.order_by(ScanJob.available_at.asc(), ScanJob.id.asc()).limit(1)

    target_job_id = (await db.execute(due_stmt)).scalar_one_or_none()
    if target_job_id is None:
        raise ScanJobError(404, "No eligible scan job is available to claim.")

    claim_token = secrets.token_urlsafe(32)
    claim_digest = _hash_token(claim_token)
    effective_lease_seconds = max(
        1,
        lease_seconds if lease_seconds is not None else settings.scan_job_lease_seconds,
    )
    lease_until = now + timedelta(seconds=effective_lease_seconds)

    claim_stmt = (
        update(ScanJob)
        .where(
            ScanJob.id == target_job_id,
            or_(
                ScanJob.status == "QUEUED",
                and_(ScanJob.status == "RETRY_WAIT", ScanJob.available_at <= now),
            ),
            ScanJob.attempt_count < ScanJob.max_attempts,
        )
        .values(
            status="RUNNING",
            worker_id=worker_id.strip(),
            claim_token_digest=claim_digest,
            claimed_at=now,
            lease_expires_at=lease_until,
            attempt_count=ScanJob.attempt_count + 1,
            updated_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    claim_res = await db.execute(claim_stmt)
    if claim_res.rowcount != 1:
        await db.rollback()
        raise ScanJobError(409, "Scan job was already claimed by another runner.")

    job = await db.get(ScanJob, target_job_id)
    if job is None:
        await db.rollback()
        raise ScanJobError(404, "Scan job not found after claim.")

    doc = await db.get(EvidenceDocument, job.document_id)
    if doc is None:
        job.status = "FAILED"
        job.claim_token_digest = ""
        job.completed_at = now
        job.lease_expires_at = None
        job.last_error = "Evidence document record is missing."
        await db.commit()
        raise ScanJobError(404, "Evidence document is missing.")

    if (
        doc.evidence_id is not None
        or doc.lifecycle_status in _POST_SCAN_NON_SCANNABLE_STATES
    ):
        job.status = "SUCCEEDED"
        job.claim_token_digest = ""
        job.completed_at = now
        job.lease_expires_at = None
        await db.commit()
        raise ScanJobError(409, f"Document {doc.id} has already completed scanning.")

    if doc.lifecycle_status in _TERMINAL_UNSCANNABLE_STATES or doc.lifecycle_status == "SCANNING":
        job.status = "FAILED"
        job.claim_token_digest = ""
        job.completed_at = now
        job.lease_expires_at = None
        job.last_error = f"Document in non-scannable state {doc.lifecycle_status}."
        await db.commit()
        raise ScanJobError(409, f"Document {doc.id} is not in a scannable state.")

    doc_claim_stmt = (
        update(EvidenceDocument)
        .where(
            EvidenceDocument.id == doc.id,
            EvidenceDocument.lifecycle_status.in_(("AWAITING_SCAN", "SCAN_ERROR", "VALIDATED")),
            EvidenceDocument.evidence_id.is_(None),
        )
        .values(
            lifecycle_status="SCANNING",
            scan_started_at=now,
            scan_error_message="",
        )
        .execution_options(synchronize_session=False)
    )
    doc_claim_res = await db.execute(doc_claim_stmt)
    if doc_claim_res.rowcount != 1:
        await db.rollback()
        raise ScanJobError(409, "Document state changed concurrently during claim.")

    await db.refresh(doc)
    control = await db.get(Control, doc.control_id)
    framework = await db.get(Framework, doc.framework_id)
    if control is None or framework is None:
        await db.rollback()
        raise ScanJobError(404, "Associated control or framework record missing.")

    download_url: str | None = None
    if doc.storage_backend == "supabase":
        try:
            active_storage = storage or get_document_storage()
            generator = getattr(active_storage, "generate_signed_download_url", None)
            if active_storage.backend_name != "supabase" or not callable(generator):
                raise StorageError("Supabase storage backend is unavailable for signed claim generation.")
            download_url = str(
                generator(doc.storage_key, expires_in=effective_lease_seconds)
            )
        except StorageError as exc:
            await db.rollback()
            raise ScanJobError(
                502,
                _sanitize_diag(f"Unable to issue scoped download URL: {exc}"),
            ) from exc
    elif doc.storage_backend == "r2":
        active_storage = storage or (
            get_document_storage()
            if settings.storage_backend == "r2" and settings.is_r2_configured
            else None
        )
        generator = getattr(active_storage, "generate_signed_download_url", None)
        s3_inner = getattr(active_storage, "_client", None)
        if (
            active_storage is not None
            and callable(generator)
            and callable(getattr(s3_inner, "generate_presigned_url", None))
        ):
            try:
                download_url = str(
                    generator(doc.storage_key, expires_in=effective_lease_seconds)
                )
            except StorageError as exc:
                await db.rollback()
                raise ScanJobError(
                    502,
                    _sanitize_diag(f"Unable to issue scoped download URL: {exc}"),
                ) from exc

    doc.metadata_json = {
        **(doc.metadata_json or {}),
        "scan_status": "scanning",
    }
    start_payload = _base_ledger_payload(
        event_type="evidence_scan_started",
        doc=doc,
        control=control,
        framework=framework,
        now=now,
    )
    start_payload["job_id"] = job.id
    start_payload["attempt"] = job.attempt_count
    start_outbox = await enqueue_outbox_event(
        db,
        idempotency_key=f"evidence_scan_started:job:{job.id}:attempt:{job.attempt_count}",
        payload_type="evidence_scan_started",
        payload_id=str(doc.id),
        payload=start_payload,
    )
    await db.flush()
    outbox_ids = [start_outbox.id] if start_outbox.id is not None else []
    await db.commit()
    if outbox_ids:
        await reconcile_ledger_outbox(db, outbox_ids=outbox_ids)

    return {
        "job_id": job.id,
        "document_id": doc.id,
        "storage_key": doc.storage_key,
        "storage_backend": doc.storage_backend,
        "sha256_hash": doc.sha256_hash,
        "mime_type": doc.mime_type,
        "file_size_bytes": doc.file_size_bytes,
        "claim_token": claim_token,
        "lease_expires_at": lease_until,
        "download_url": download_url,
    }


async def process_runner_scan_callback(
    db: AsyncSession,
    *,
    job_id: int,
    document_id: int,
    sha256_hash: str,
    claim_token: str,
    result: ScanResult,
) -> dict[str, Any]:
    """Validate claim token & bindings, then apply Decision 12 M3 scan outcome."""
    now = _utcnow()
    job = await db.get(ScanJob, job_id)
    if job is None:
        raise ScanJobError(404, f"Scan job {job_id} not found.")

    if job.status != "RUNNING":
        raise ScanJobError(
            409,
            f"Scan job {job_id} is in {job.status} state and cannot accept callbacks.",
        )

    if job.document_id != document_id:
        raise ScanJobError(
            401,
            "Callback document_id does not match the claimed scan job.",
        )

    if not job.claim_token_digest or not hmac.compare_digest(
        _hash_token(claim_token).encode("ascii"),
        job.claim_token_digest.encode("ascii"),
    ):
        raise ScanJobError(401, "Invalid or already consumed scan claim token.")

    lease_exp = _as_utc(job.lease_expires_at)
    if lease_exp is not None and lease_exp < now:
        raise ScanJobError(409, "Scan job lease expired before callback arrived.")

    doc = await db.get(EvidenceDocument, document_id)
    if doc is None:
        job.status = "FAILED"
        job.claim_token_digest = ""
        job.completed_at = now
        job.lease_expires_at = None
        job.last_error = "Evidence document deleted before scan callback."
        await db.commit()
        raise ScanJobError(404, f"Evidence document {document_id} not found.")

    if doc.lifecycle_status != "SCANNING":
        raise ScanJobError(
            409,
            f"Document {document_id} is in {doc.lifecycle_status} state, expected SCANNING.",
        )

    if not hmac.compare_digest(
        sha256_hash.strip().lower().encode("ascii"),
        doc.sha256_hash.strip().lower().encode("ascii"),
    ):
        raise ScanJobError(
            409,
            "Callback SHA-256 hash does not match quarantined document hash.",
        )

    control = await db.get(Control, doc.control_id)
    framework = await db.get(Framework, doc.framework_id)
    if control is None or framework is None:
        job.status = "FAILED"
        job.claim_token_digest = ""
        job.completed_at = now
        job.lease_expires_at = None
        job.last_error = "Associated control or framework record missing."
        await db.commit()
        raise ScanJobError(404, "Associated control or framework missing.")

    # Consume single-use claim token before committing terminal/retry transition
    job.claim_token_digest = ""

    if result.verdict == ScanVerdict.CLEAN:
        validate_document_lifecycle_transition(doc.lifecycle_status, "CLEAN")
        doc.lifecycle_status = "CLEAN"
        doc.scan_outcome = "CLEAN"
        doc.scan_completed_at = now
        doc.scanner_version = _sanitize_diag(result.scanner_version or "clamav", 160)
        doc.scan_signature = ""
        doc.scan_error_message = ""
        doc.evidence_id = None

        clean_payload = _base_ledger_payload(
            event_type="evidence_scan_clean",
            doc=doc,
            control=control,
            framework=framework,
            now=now,
        )
        clean_payload["job_id"] = job.id
        clean_payload["scanner_version"] = doc.scanner_version
        clean_outbox = await enqueue_outbox_event(
            db,
            idempotency_key=f"evidence_scan_clean:job:{job.id}:attempt:{job.attempt_count}",
            payload_type="evidence_scan_clean",
            payload_id=str(doc.id),
            payload=clean_payload,
        )

        # Decision 12: CLEAN transitions to PENDING_REVIEW, NOT Evidence(status="present")
        validate_document_lifecycle_transition("CLEAN", "PENDING_REVIEW")
        doc.lifecycle_status = "PENDING_REVIEW"
        doc.review_status = "PENDING_REVIEW"

        review_payload = _base_ledger_payload(
            event_type="evidence_pending_review",
            doc=doc,
            control=control,
            framework=framework,
            now=now,
        )
        review_payload["job_id"] = job.id
        review_payload["lifecycle_status"] = "PENDING_REVIEW"
        review_outbox = await enqueue_outbox_event(
            db,
            idempotency_key=f"evidence_pending_review:job:{job.id}:attempt:{job.attempt_count}",
            payload_type="evidence_pending_review",
            payload_id=str(doc.id),
            payload=review_payload,
        )
        doc.metadata_json = {
            **(doc.metadata_json or {}),
            "scan_status": "clean",
            "review_status": "PENDING_REVIEW",
        }

        job.status = "SUCCEEDED"
        job.completed_at = now
        job.lease_expires_at = None
        job.last_error = ""
        job.updated_at = now
        await db.flush()
        outbox_ids = [r.id for r in (clean_outbox, review_outbox) if r.id is not None]
        await db.commit()
        if outbox_ids:
            await reconcile_ledger_outbox(db, outbox_ids=outbox_ids)

    elif result.verdict == ScanVerdict.INFECTED:
        validate_document_lifecycle_transition(doc.lifecycle_status, "INFECTED")
        sig = _sanitize_diag(result.signature or "Malware.Detected", 256)
        doc.lifecycle_status = "INFECTED"
        doc.scan_outcome = "INFECTED"
        doc.review_status = "NOT_READY"
        doc.scan_completed_at = now
        doc.scanner_version = _sanitize_diag(result.scanner_version or "clamav", 160)
        doc.scan_signature = sig
        doc.scan_error_message = ""
        doc.rejection_reason = f"Malware threat detected: {sig}"
        doc.evidence_id = None

        inf_payload = _base_ledger_payload(
            event_type="evidence_scan_infected",
            doc=doc,
            control=control,
            framework=framework,
            now=now,
        )
        inf_payload["job_id"] = job.id
        inf_payload["scanner_version"] = doc.scanner_version
        inf_payload["threat_signature"] = sig
        inf_outbox = await enqueue_outbox_event(
            db,
            idempotency_key=f"evidence_scan_infected:job:{job.id}:attempt:{job.attempt_count}",
            payload_type="evidence_scan_infected",
            payload_id=str(doc.id),
            payload=inf_payload,
        )
        doc.metadata_json = {
            **(doc.metadata_json or {}),
            "scan_status": "infected",
        }

        job.status = "FAILED"
        job.completed_at = now
        job.lease_expires_at = None
        job.last_error = f"Infected: {sig}"
        job.updated_at = now
        await db.flush()
        outbox_ids = [inf_outbox.id] if inf_outbox.id is not None else []
        await db.commit()
        if outbox_ids:
            await reconcile_ledger_outbox(db, outbox_ids=outbox_ids)

    else:
        validate_document_lifecycle_transition(doc.lifecycle_status, "SCAN_ERROR")
        err_msg = _sanitize_diag(
            result.error_message or "Antivirus scanner returned an untrusted error."
        )
        doc.lifecycle_status = "SCAN_ERROR"
        doc.scan_outcome = "ERROR"
        doc.review_status = "NOT_READY"
        doc.scan_completed_at = now
        doc.scanner_version = _sanitize_diag(result.scanner_version or "", 160)
        doc.scan_signature = ""
        doc.scan_error_message = err_msg
        doc.evidence_id = None

        err_payload = _base_ledger_payload(
            event_type="evidence_scan_error",
            doc=doc,
            control=control,
            framework=framework,
            now=now,
        )
        err_payload["job_id"] = job.id
        err_payload["attempt"] = job.attempt_count
        err_payload["error"] = err_msg
        err_outbox = await enqueue_outbox_event(
            db,
            idempotency_key=f"evidence_scan_error:job:{job.id}:attempt:{job.attempt_count}",
            payload_type="evidence_scan_error",
            payload_id=str(doc.id),
            payload=err_payload,
        )
        doc.metadata_json = {
            **(doc.metadata_json or {}),
            "scan_status": "error",
        }

        job.last_error = err_msg
        job.updated_at = now
        job.lease_expires_at = None
        if job.attempt_count < job.max_attempts:
            delay = _retry_delay_seconds(job.attempt_count)
            job.status = "RETRY_WAIT"
            job.worker_id = ""
            job.available_at = now + timedelta(seconds=delay)
        else:
            job.status = "FAILED"
            job.completed_at = now
        await db.flush()
        outbox_ids = [err_outbox.id] if err_outbox.id is not None else []
        await db.commit()
        if outbox_ids:
            await reconcile_ledger_outbox(db, outbox_ids=outbox_ids)

    return {
        "accepted": True,
        "job_id": job.id,
        "document_id": doc.id,
        "lifecycle_status": doc.lifecycle_status,
        "scan_outcome": doc.scan_outcome,
        "review_status": doc.review_status,
        "promoted": doc.evidence_id is not None,
    }
