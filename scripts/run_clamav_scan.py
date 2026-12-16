"""Isolated ClamAV runner executed on ephemeral GitHub Actions runners."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
from typing import Any

import boto3
from botocore.config import Config
import httpx

# Allow execution from repository root or backend/
_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_DIR = _REPO_ROOT / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.services.antivirus_scanner import (  # noqa: E402
    ClamAVScanner,
    MAX_SCAN_BYTES,
    SCAN_CHUNK_SIZE,
    ScanResult,
    ScanVerdict,
)
from app.services.scan_jobs import sign_runner_request  # noqa: E402
from app.services.storage import redact_signed_url, validate_storage_key  # noqa: E402

logger = logging.getLogger("auditpulse.runner")


class _SignedUrlRedactingFilter(logging.Filter):
    """Ensure signed URL query parameters are never emitted by HTTP client loggers."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_signed_url(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_signed_url(str(arg)) if "http" in str(arg).lower() else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_signed_url(str(v)) if "http" in str(v).lower() else v
                    for k, v in record.args.items()
                }
        return True


for _http_logger_name in ("httpx", "httpcore"):
    _http_logger = logging.getLogger(_http_logger_name)
    _http_logger.addFilter(_SignedUrlRedactingFilter())

RUNNER_HTTP_TIMEOUT_SECONDS = 60.0
RUNNER_MAX_ATTEMPTS = 3
_RUNNER_RETRY_BACKOFF_SECONDS: tuple[float, ...] = (2.0, 5.0)


def _build_signed_headers(method_tag: str, body_bytes: bytes, secret: str) -> dict[str, str]:
    """Generate replay-resistant HMAC authentication headers for runner API calls."""
    timestamp = str(int(time.time()))
    nonce = secrets.token_hex(16)
    signature = sign_runner_request(
        method_tag=method_tag,
        timestamp=timestamp,
        nonce=nonce,
        body_bytes=body_bytes,
        secret=secret,
    )
    return {
        "Content-Type": "application/json",
        "X-AuditPulse-Timestamp": timestamp,
        "X-AuditPulse-Nonce": nonce,
        "X-AuditPulse-Signature": signature,
    }


def _fetch_quarantined_object_from_signed_url(
    *,
    download_url: str,
    expected_sha256: str,
    expected_size_bytes: int | None,
    dest_file: Any,
    http_client: httpx.Client | None = None,
) -> tuple[int, str]:
    """Stream one private object from a short-lived signed URL, verifying size & SHA-256."""
    clean_url = download_url.strip()
    if not clean_url.startswith(("https://", "http://")):
        raise ValueError("Invalid signed download URL scheme.")

    own_client = http_client is None
    client = http_client or httpx.Client(timeout=RUNNER_HTTP_TIMEOUT_SECONDS)
    hasher = hashlib.sha256()
    total_bytes = 0
    try:
        try:
            with client.stream("GET", clean_url, follow_redirects=False) as resp:
                resp.raise_for_status()
                for chunk in resp.iter_bytes(chunk_size=SCAN_CHUNK_SIZE):
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > MAX_SCAN_BYTES:
                        raise ValueError("Quarantined object exceeded 10 MiB scan cap.")
                    hasher.update(chunk)
                    dest_file.write(chunk)
                dest_file.flush()
        except httpx.HTTPStatusError as exc:
            raise ValueError(
                f"Signed download URL request failed with HTTP {exc.response.status_code}."
            ) from exc
        except (httpx.TimeoutException, httpx.TransportError, OSError) as exc:
            raise ValueError(
                redact_signed_url(f"Signed download transfer error: {exc.__class__.__name__}")
            ) from exc
    finally:
        if own_client:
            client.close()

    if total_bytes == 0:
        raise ValueError("Downloaded quarantined object is empty.")
    if expected_size_bytes is not None and total_bytes != int(expected_size_bytes):
        raise ValueError("Downloaded object size mismatch (incomplete download).")

    actual_sha = hasher.hexdigest()
    if not hmac.compare_digest(actual_sha.lower(), expected_sha256.strip().lower()):
        raise ValueError("Downloaded object SHA-256 digest mismatch.")
    return total_bytes, actual_sha


def _fetch_quarantined_object_from_r2(
    *,
    endpoint_url: str,
    bucket_name: str,
    access_key_id: str,
    secret_access_key: str,
    region_name: str,
    storage_key: str,
    expected_sha256: str,
    dest_file: Any,
    s3_client: Any = None,
) -> tuple[int, str]:
    """Download private R2 object into temporary file while verifying size & SHA-256."""
    clean_key = validate_storage_key(storage_key).as_posix()
    client = s3_client or boto3.client(
        "s3",
        endpoint_url=endpoint_url.strip(),
        aws_access_key_id=access_key_id.strip(),
        aws_secret_access_key=secret_access_key.strip(),
        region_name=region_name.strip() or "auto",
        config=Config(signature_version="s3v4"),
    )
    resp = client.get_object(Bucket=bucket_name.strip(), Key=clean_key)
    body = resp["Body"]
    hasher = hashlib.sha256()
    total_bytes = 0
    try:
        while True:
            chunk = body.read(SCAN_CHUNK_SIZE)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_SCAN_BYTES:
                raise ValueError("Quarantined object exceeded 10 MiB scan cap.")
            hasher.update(chunk)
            dest_file.write(chunk)
        dest_file.flush()
    finally:
        if hasattr(body, "close"):
            body.close()

    actual_sha = hasher.hexdigest()
    if not hmac.compare_digest(actual_sha.lower(), expected_sha256.strip().lower()):
        raise ValueError("Downloaded object SHA-256 digest mismatch.")
    return total_bytes, actual_sha


def _post_signed_with_retry(
    *,
    client: httpx.Client,
    path: str,
    method_tag: str,
    body_bytes: bytes,
    callback_secret: str,
    max_attempts: int = RUNNER_MAX_ATTEMPTS,
    retry_backoff: tuple[float, ...] = _RUNNER_RETRY_BACKOFF_SECONDS,
) -> httpx.Response:
    """POST signed payload with fresh per-attempt nonce/timestamp/HMAC on transient failures."""
    attempts = max(1, max_attempts)
    for attempt in range(attempts):
        headers = _build_signed_headers(method_tag, body_bytes, callback_secret)
        try:
            resp = client.post(path, headers=headers, content=body_bytes)
        except (httpx.TimeoutException, httpx.TransportError, TimeoutError, OSError):
            if attempt >= attempts - 1:
                raise
            delay = retry_backoff[min(attempt, len(retry_backoff) - 1)] if retry_backoff else 0.0
            if delay > 0:
                time.sleep(delay)
            continue

        if 500 <= resp.status_code < 600 and attempt < attempts - 1:
            delay = retry_backoff[min(attempt, len(retry_backoff) - 1)] if retry_backoff else 0.0
            if delay > 0:
                time.sleep(delay)
            continue

        return resp

    raise RuntimeError("Exhausted signed runner POST attempts unexpectedly.")


def run_remote_scan_job(
    *,
    api_url: str,
    callback_secret: str,
    r2_endpoint: str = "",
    r2_bucket: str = "",
    r2_access_key: str = "",
    r2_secret_key: str = "",
    r2_region: str = "auto",
    worker_id: str = "github-actions-runner",
    job_id: int | None = None,
    scanner: ClamAVScanner | None = None,
    http_client: httpx.Client | None = None,
    download_client: httpx.Client | None = None,
    s3_client: Any = None,
    retry_backoff: tuple[float, ...] = _RUNNER_RETRY_BACKOFF_SECONDS,
) -> dict[str, Any]:
    """Claim one job, stream the object via short-lived signed URL (or S3), and send callback."""
    base_url = api_url.strip().rstrip("/")
    own_client = http_client is None
    client = http_client or httpx.Client(
        base_url=base_url,
        timeout=RUNNER_HTTP_TIMEOUT_SECONDS,
    )

    try:
        claim_body_obj: dict[str, Any] = {"worker_id": worker_id}
        if job_id is not None:
            claim_body_obj["job_id"] = job_id
        claim_bytes = json.dumps(claim_body_obj, separators=(",", ":")).encode("utf-8")

        claim_resp = _post_signed_with_retry(
            client=client,
            path="/internal/scans/claim",
            method_tag="CLAIM",
            body_bytes=claim_bytes,
            callback_secret=callback_secret,
            retry_backoff=retry_backoff,
        )
        if claim_resp.status_code == 404:
            logger.info("No eligible queued scan jobs available.")
            return {"claimed": False, "status_code": 404}
        claim_resp.raise_for_status()
        claim = claim_resp.json()

        tmp_path: str | None = None
        scan_result: ScanResult
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                prefix="auditpulse_gha_scan_",
                delete=False,
            ) as tmp:
                tmp_path = tmp.name
                signed_url = claim.get("download_url")
                if isinstance(signed_url, str) and signed_url.strip():
                    dl_http = download_client or (
                        http_client if hasattr(http_client, "stream") else None
                    )
                    total_bytes, _digest = _fetch_quarantined_object_from_signed_url(
                        download_url=signed_url,
                        expected_sha256=claim["sha256_hash"],
                        expected_size_bytes=claim.get("file_size_bytes"),
                        dest_file=tmp,
                        http_client=dl_http,
                    )
                elif s3_client is not None or (
                    r2_endpoint and r2_bucket and r2_access_key and r2_secret_key
                ):
                    total_bytes, _digest = _fetch_quarantined_object_from_r2(
                        endpoint_url=r2_endpoint,
                        bucket_name=r2_bucket,
                        access_key_id=r2_access_key,
                        secret_access_key=r2_secret_key,
                        region_name=r2_region,
                        storage_key=claim["storage_key"],
                        expected_sha256=claim["sha256_hash"],
                        dest_file=tmp,
                        s3_client=s3_client,
                    )
                else:
                    raise ValueError("Scan claim did not provide a scoped download URL.")

            if total_bytes == 0:
                scan_result = ScanResult(
                    verdict=ScanVerdict.ERROR,
                    error_message="Quarantined object is empty.",
                )
            else:
                active_scanner = scanner or ClamAVScanner(
                    host=os.getenv("AUDITPULSE_CLAMAV_HOST", "127.0.0.1"),
                    port=int(os.getenv("AUDITPULSE_CLAMAV_PORT", "3310")),
                    socket_path=os.getenv("AUDITPULSE_CLAMAV_SOCKET", ""),
                )
                with Path(tmp_path).open("rb") as scan_handle:
                    scan_result = active_scanner.scan_stream(scan_handle)
        except Exception as exc:
            safe_reason = redact_signed_url(str(exc)) or exc.__class__.__name__
            scan_result = ScanResult(
                verdict=ScanVerdict.ERROR,
                error_message=f"Runner scan failure: {safe_reason}"[:300],
            )
        finally:
            if tmp_path is not None:
                Path(tmp_path).unlink(missing_ok=True)

        cb_payload = {
            "job_id": claim["job_id"],
            "document_id": claim["document_id"],
            "sha256_hash": claim["sha256_hash"],
            "claim_token": claim["claim_token"],
            "verdict": scan_result.verdict.value,
            "scanner_version": scan_result.scanner_version,
            "signature": scan_result.signature,
            "error_message": scan_result.error_message,
        }
        cb_bytes = json.dumps(cb_payload, separators=(",", ":")).encode("utf-8")

        cb_resp = _post_signed_with_retry(
            client=client,
            path="/internal/scans/callback",
            method_tag="CALLBACK",
            body_bytes=cb_bytes,
            callback_secret=callback_secret,
            retry_backoff=retry_backoff,
        )
        cb_resp.raise_for_status()
        logger.info(
            "Scan callback delivered for job_id=%s document_id=%s verdict=%s",
            claim["job_id"],
            claim["document_id"],
            scan_result.verdict.value,
        )
        return {"claimed": True, "callback": cb_resp.json()}
    finally:
        if own_client:
            client.close()


def main() -> int:
    """CLI entrypoint for GitHub Actions isolated ClamAV workflow."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    raw_job_id = os.getenv("AUDITPULSE_SCAN_JOB_ID", "").strip()
    job_id = int(raw_job_id) if raw_job_id else None
    worker_id = f"gha-{os.getenv('GITHUB_RUN_ID', 'local')}"

    result = run_remote_scan_job(
        api_url=os.environ["AUDITPULSE_API_URL"],
        callback_secret=os.environ["AUDITPULSE_SCAN_CALLBACK_SECRET"],
        worker_id=worker_id,
        job_id=job_id,
    )
    if not result.get("claimed"):
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
