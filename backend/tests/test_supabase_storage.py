"""Isolated tests for SupabaseStorageBackend, signed claim URLs, and runner security."""

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
import logging
from pathlib import Path
import sys
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ledger as ledger_module
from app.core.config import settings
from app.main import _redact_secrets, app
from app.models import (
    Control,
    Evidence,
    EvidenceDocument,
    Framework,
    LedgerEntryRecord,
    LedgerOutbox,
    ScanJob,
    UserRole,
)
from app.models.schemas import ScanClaimOut
from app.services import auth_service
from app.services.antivirus_scanner import ClamAVScanner, ScanVerdict
from app.services.evidence_upload import (
    upload_ip_rate_limiter,
    upload_user_rate_limiter,
)
from app.services.scan_jobs import _sanitize_diag, sign_runner_request
from app.services.storage import (
    DocumentStorage,
    StorageError,
    SupabaseStorageBackend,
    redact_signed_url,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.run_clamav_scan import MAX_SCAN_BYTES, run_remote_scan_job  # noqa: E402
from tests.test_antivirus_scanning import _start_mock_clamd_server  # noqa: E402

_CALLBACK_SECRET = "synthetic-32-plus-byte-scan-callback-secret-supa"


def _make_pdf(label: bytes = b"Supabase storage evidence payload") -> bytes:
    return b"%PDF-1.4\n1 0 obj\n(" + label + b")\nendobj\n%%EOF\n"


def _signed_headers(
    *,
    method_tag: str,
    body_bytes: bytes,
    secret: str = _CALLBACK_SECRET,
) -> dict[str, str]:
    ts = str(int(datetime.now(timezone.utc).timestamp()))
    nonce = hashlib.sha256(f"{method_tag}:{ts}:{len(body_bytes)}:{id(body_bytes)}".encode()).hexdigest()[:24]
    sig = sign_runner_request(
        method_tag=method_tag,
        timestamp=ts,
        nonce=nonce,
        body_bytes=body_bytes,
        secret=secret,
    )
    return {
        "Content-Type": "application/json",
        "X-AuditPulse-Timestamp": ts,
        "X-AuditPulse-Nonce": nonce,
        "X-AuditPulse-Signature": sig,
    }


@pytest.fixture(autouse=True)
def _isolate_supa_env(monkeypatch: pytest.MonkeyPatch) -> None:
    upload_user_rate_limiter.reset()
    upload_ip_rate_limiter.reset()
    monkeypatch.setattr(settings, "environment", "test")
    monkeypatch.setattr(settings, "scan_callback_secret", _CALLBACK_SECRET)
    monkeypatch.setattr(settings, "scan_callback_max_skew_seconds", 300)
    monkeypatch.setattr(settings, "scan_dispatch_enabled", False)
    monkeypatch.setattr(settings, "scan_job_lease_seconds", 120)
    monkeypatch.setattr(settings, "scan_job_max_attempts", 3)


async def _seed_doc_control(db_session: AsyncSession) -> Control:
    fw = Framework(code="ISO27001", name="ISO/IEC 27001:2022", version="2022")
    db_session.add(fw)
    await db_session.flush()
    ctrl = Control(
        framework_id=fw.id,
        code="A.5.23",
        title="Cloud services security",
        evidence_kind="document",
    )
    db_session.add(ctrl)
    await db_session.commit()
    await db_session.refresh(ctrl)
    return ctrl


async def _issue_user_headers(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, str]:
    secret = "test-session-secret-0123456789abcdef0123456789"
    monkeypatch.setattr(settings, "session_secret", secret)
    db_session.add(UserRole(subject="sub-supa-user", role="USER", assigned_by="system:test"))
    await db_session.commit()
    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="sub-supa-user",
            email="auditor@example.com",
            name="Auditor",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    return {"Authorization": f"Bearer {token}"}


def test_supabase_storage_backend_path_style_region_and_crud() -> None:
    """Verify path-style addressing, explicit region, protocol compliance, and CRUD."""
    # Reject missing or 'auto' region
    with pytest.raises(StorageError, match="explicit project region"):
        SupabaseStorageBackend(
            endpoint_url="https://projref.storage.supabase.co/storage/v1/s3",
            bucket_name="auditpulse-private",
            region_name="auto",
            access_key_id="supa-key",
            secret_access_key="supa-secret",
        )

    # Real boto3 client configuration (offline, no network calls)
    real_backend = SupabaseStorageBackend(
        endpoint_url="https://projref.storage.supabase.co/storage/v1/s3",
        bucket_name="auditpulse-private",
        region_name="ap-south-1",
        access_key_id="supa-key",
        secret_access_key="supa-secret",
    )
    assert isinstance(real_backend, DocumentStorage)
    assert real_backend.backend_name == "supabase"
    assert real_backend._client._client_config.signature_version == "s3v4"
    assert real_backend._client._client_config.s3 == {"addressing_style": "path"}
    assert real_backend._client.meta.region_name == "ap-south-1"
    assert real_backend._client.meta.endpoint_url == "https://projref.storage.supabase.co/storage/v1/s3"

    # Offline presigned GET URL is path-style, single-object, and bounded by expires_in
    presigned = real_backend.generate_signed_download_url(
        "quarantine/2026/12/abcdef123456",
        expires_in=120,
    )
    parsed = urlsplit(presigned)
    assert parsed.scheme == "https"
    assert parsed.netloc == "projref.storage.supabase.co"
    assert parsed.path == "/storage/v1/s3/auditpulse-private/quarantine/2026/12/abcdef123456"
    qs = parse_qs(parsed.query)
    assert qs["X-Amz-Expires"] == ["120"]
    assert "X-Amz-Signature" in qs

    # CRUD, Content-Type preservation, existence, and idempotent delete with mock client
    stored: dict[str, tuple[bytes, dict[str, Any]]] = {}

    class _ClientError(Exception):
        def __init__(self, status: int, code: str) -> None:
            super().__init__(code)
            self.response = {
                "ResponseMetadata": {"HTTPStatusCode": status},
                "Error": {"Code": code},
            }

    class _MockS3:
        def upload_fileobj(
            self,
            stream: io.BytesIO,
            bucket: str,
            key: str,
            ExtraArgs: dict[str, Any] | None = None,
        ) -> None:
            assert bucket == "auditpulse-private"
            stored[key] = (stream.read(), dict(ExtraArgs or {}))

        def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            assert Bucket == "auditpulse-private"
            if Key not in stored:
                raise _ClientError(404, "NoSuchKey")
            return {"Body": io.BytesIO(stored[Key][0])}

        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            assert Bucket == "auditpulse-private"
            if Key not in stored:
                raise _ClientError(404, "404")
            return {"ContentLength": len(stored[Key][0])}

        def delete_object(self, Bucket: str, Key: str) -> None:
            assert Bucket == "auditpulse-private"
            stored.pop(Key, None)

    mock_backend = SupabaseStorageBackend(
        endpoint_url="https://projref.storage.supabase.co/storage/v1/s3",
        bucket_name="auditpulse-private",
        region_name="ap-south-1",
        access_key_id="supa-key",
        secret_access_key="supa-secret",
        client=_MockS3(),
    )
    key = "quarantine/2026/12/obj1"
    payload = _make_pdf(b"Content-type and streaming test")
    mock_backend.put_stream(
        key,
        io.BytesIO(payload),
        size_bytes=len(payload),
        content_type="application/pdf",
    )
    assert stored[key][1]["ContentType"] == "application/pdf"
    assert mock_backend.object_exists(key) is True
    with mock_backend.open_stream(key) as stream:
        assert stream.read() == payload

    mock_backend.delete_object(key)
    assert mock_backend.object_exists(key) is False
    # Idempotent second deletion succeeds
    mock_backend.delete_object(key)


def test_signed_url_redaction_and_workflow_has_no_storage_secrets() -> None:
    """Ensure signed URLs are redacted everywhere and workflow carries zero storage keys."""
    sample = (
        "Failed GET https://projref.storage.supabase.co/storage/v1/s3/bucket/quarantine/2026/12/abc"
        "?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Signature=supersecret123"
    )
    for scrubbed in (redact_signed_url(sample), _sanitize_diag(sample), _redact_secrets(sample)):
        assert "supersecret123" not in scrubbed
        assert "X-Amz-Algorithm" not in scrubbed
        assert "?[REDACTED]" in scrubbed

    claim_out = ScanClaimOut(
        job_id=1,
        document_id=2,
        storage_key="quarantine/2026/12/abc",
        storage_backend="supabase",
        sha256_hash="a" * 64,
        mime_type="application/pdf",
        file_size_bytes=123,
        claim_token="claim-tok-0123456789",
        lease_expires_at=datetime.now(timezone.utc) + timedelta(seconds=120),
        download_url="https://projref.storage.supabase.co/storage/v1/s3/b/k?X-Amz-Signature=secret",
    )
    assert "X-Amz-Signature" not in repr(claim_out)

    wf = yaml.safe_load((_REPO_ROOT / ".github" / "workflows" / "clamav-scan.yml").read_text(encoding="utf-8"))
    step_env = wf["jobs"]["clamav-scan"]["steps"][-1]["env"]
    assert set(step_env.keys()) == {
        "AUDITPULSE_API_URL",
        "AUDITPULSE_SCAN_CALLBACK_SECRET",
        "AUDITPULSE_CLAMAV_SOCKET",
        "AUDITPULSE_SCAN_JOB_ID",
    }


async def test_supabase_signed_claim_e2e_and_security_controls(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify upload -> lease-bounded signed claim -> runner scan -> CLEAN & error defenses."""
    caplog.set_level(logging.DEBUG)
    ctrl = await _seed_doc_control(db_session)
    headers = await _issue_user_headers(db_session, monkeypatch)

    stored: dict[str, bytes] = {}
    presign_calls: list[dict[str, Any]] = []

    class _MockSupabaseS3:
        def upload_fileobj(self, stream: io.BytesIO, _bucket: str, key: str, **_kw: object) -> None:
            stored[key] = stream.read()

        def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            _ = Bucket
            return {"Body": io.BytesIO(stored[Key])}

        def delete_object(self, Bucket: str, Key: str) -> None:
            _ = Bucket
            stored.pop(Key, None)

        def generate_presigned_url(
            self,
            operation: str,
            Params: dict[str, str],
            ExpiresIn: int,
        ) -> str:
            presign_calls.append({"op": operation, "params": dict(Params), "expires": ExpiresIn})
            nonce_tag = len(presign_calls)
            return (
                f"https://projref.storage.supabase.co/storage/v1/s3/{Params['Bucket']}/{Params['Key']}"
                f"?X-Amz-Expires={ExpiresIn}&X-Amz-Signature=sig{nonce_tag}"
            )

    supa_storage = SupabaseStorageBackend(
        endpoint_url="https://projref.storage.supabase.co/storage/v1/s3",
        bucket_name="auditpulse-private",
        region_name="ap-south-1",
        access_key_id="supa-access-secret",
        secret_access_key="supa-secret-secret",
        client=_MockSupabaseS3(),
    )
    monkeypatch.setattr("app.services.evidence_upload.get_document_storage", lambda: supa_storage)
    monkeypatch.setattr("app.services.scan_jobs.get_document_storage", lambda: supa_storage)
    monkeypatch.setattr(settings, "storage_backend", "supabase")

    payload = _make_pdf(b"Clean Supabase Storage PDF")
    expected_sha = hashlib.sha256(payload).hexdigest()

    host, port, seen_bytes, close_srv = _start_mock_clamd_server(lambda _d: b"stream: OK\x00")
    loop = asyncio.get_running_loop()

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as ac:
            up = await ac.post(
                "/evidence/upload",
                headers=headers,
                data={"control_id": str(ctrl.id)},
                files={"file": ("supa-proof.pdf", payload, "application/pdf")},
            )
            assert up.status_code == 201, up.text
            assert "download_url" not in up.json()
            doc_id = up.json()["document_id"]
            await db_session.rollback()

            status_before = await ac.get(f"/evidence/documents/{doc_id}/scan-status", headers=headers)
            assert status_before.status_code == 200
            assert "download_url" not in status_before.json()

            # Configure mock download client with failure modes, then valid signed-URL stream
            dl_mode = {"mode": "expired"}

            def _signed_download_handler(request: httpx.Request) -> httpx.Response:
                assert request.method == "GET"
                assert "X-Amz-Signature=" in str(request.url)
                if dl_mode["mode"] == "expired":
                    return httpx.Response(403, text="Signature expired")
                if dl_mode["mode"] == "sha_mismatch":
                    tampered = b"X" * len(payload)
                    return httpx.Response(200, content=tampered)
                if dl_mode["mode"] == "incomplete":
                    return httpx.Response(200, content=payload[:-5])
                if dl_mode["mode"] == "oversized":
                    return httpx.Response(200, content=b"A" * (MAX_SCAN_BYTES + 64))
                key_part = str(request.url.path).split("/auditpulse-private/", 1)[1]
                return httpx.Response(200, content=stored[key_part])

            dl_client = httpx.Client(transport=httpx.MockTransport(_signed_download_handler))

            class _APIBridge:
                def post(self, url: str, *, headers: dict[str, str], content: bytes) -> httpx.Response:
                    fut = asyncio.run_coroutine_threadsafe(
                        ac.post(url, headers=headers, content=content), loop
                    )
                    return fut.result(timeout=10.0)

            try:
                # 1. Expired signed URL (403) fails closed -> SCAN_ERROR + RETRY_WAIT, URL redacted
                out_exp = await asyncio.to_thread(
                    run_remote_scan_job,
                    api_url="http://testserver",
                    callback_secret=_CALLBACK_SECRET,
                    scanner=ClamAVScanner(host=host, port=port),
                    http_client=_APIBridge(),  # type: ignore[arg-type]
                    download_client=dl_client,
                    retry_backoff=(0.0, 0.0),
                )
                assert out_exp["callback"]["lifecycle_status"] == "SCAN_ERROR"
                assert presign_calls[-1]["op"] == "get_object"
                assert presign_calls[-1]["expires"] == 120

                # Make retry immediately due & confirm a fresh claim generates a fresh URL
                db_session.expire_all()
                job_row = (
                    await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_id))
                ).scalar_one()
                job_row.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                job_row.max_attempts = 6
                await db_session.commit()

                # 2. SHA-256 mismatch rejected
                dl_mode["mode"] = "sha_mismatch"
                out_sha = await asyncio.to_thread(
                    run_remote_scan_job,
                    api_url="http://testserver",
                    callback_secret=_CALLBACK_SECRET,
                    scanner=ClamAVScanner(host=host, port=port),
                    http_client=_APIBridge(),  # type: ignore[arg-type]
                    download_client=dl_client,
                    retry_backoff=(0.0, 0.0),
                )
                assert out_sha["callback"]["lifecycle_status"] == "SCAN_ERROR"
                assert "sig2" not in (await ac.get(f"/evidence/documents/{doc_id}/scan-status", headers=headers)).text

                # 3. Incomplete download rejected
                db_session.expire_all()
                job_row = (
                    await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_id))
                ).scalar_one()
                job_row.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                await db_session.commit()
                dl_mode["mode"] = "incomplete"
                out_inc = await asyncio.to_thread(
                    run_remote_scan_job,
                    api_url="http://testserver",
                    callback_secret=_CALLBACK_SECRET,
                    scanner=ClamAVScanner(host=host, port=port),
                    http_client=_APIBridge(),  # type: ignore[arg-type]
                    download_client=dl_client,
                    retry_backoff=(0.0, 0.0),
                )
                assert out_inc["callback"]["lifecycle_status"] == "SCAN_ERROR"

                # 4. Oversized download (>10 MiB) rejected
                db_session.expire_all()
                job_row = (
                    await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_id))
                ).scalar_one()
                job_row.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                await db_session.commit()
                dl_mode["mode"] = "oversized"
                out_big = await asyncio.to_thread(
                    run_remote_scan_job,
                    api_url="http://testserver",
                    callback_secret=_CALLBACK_SECRET,
                    scanner=ClamAVScanner(host=host, port=port),
                    http_client=_APIBridge(),  # type: ignore[arg-type]
                    download_client=dl_client,
                    retry_backoff=(0.0, 0.0),
                )
                assert out_big["callback"]["lifecycle_status"] == "SCAN_ERROR"

                # 5. Valid signed-URL stream succeeds -> PENDING_REVIEW, promoted=False
                db_session.expire_all()
                job_row = (
                    await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_id))
                ).scalar_one()
                job_row.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                await db_session.commit()
                dl_mode["mode"] = "ok"
                out_ok = await asyncio.to_thread(
                    run_remote_scan_job,
                    api_url="http://testserver",
                    callback_secret=_CALLBACK_SECRET,
                    scanner=ClamAVScanner(host=host, port=port),
                    http_client=_APIBridge(),  # type: ignore[arg-type]
                    download_client=dl_client,
                    retry_backoff=(0.0, 0.0),
                )
                assert out_ok["claimed"] is True
                assert out_ok["callback"]["lifecycle_status"] == "PENDING_REVIEW"
                assert out_ok["callback"]["promoted"] is False
                assert seen_bytes == [payload]
            finally:
                dl_client.close()

            # Check claim response does not leak permanent storage credentials
            up2 = await ac.post(
                "/evidence/upload",
                headers=headers,
                data={"control_id": str(ctrl.id)},
                files={"file": ("supa-claim-check.pdf", payload, "application/pdf")},
            )
            assert up2.status_code == 201
            doc2_id = up2.json()["document_id"]
            await db_session.rollback()
            job2 = (
                await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc2_id))
            ).scalar_one()
            claim_body = json.dumps({"job_id": job2.id, "worker_id": "runner-verify"}).encode()
            claim_resp = await ac.post(
                "/internal/scans/claim",
                headers=_signed_headers(method_tag="CLAIM", body_bytes=claim_body),
                content=claim_body,
            )
            assert claim_resp.status_code == 200
            claim_json = claim_resp.json()
            assert claim_json["storage_backend"] == "supabase"
            assert "X-Amz-Expires=120" in claim_json["download_url"]
            claim_text = json.dumps(claim_json)
            assert "supa-access-secret" not in claim_text
            assert "supa-secret-secret" not in claim_text
    finally:
        close_srv()

    # Verify zero signed URLs or storage secrets persisted in DB, ledger, or logs
    db_session.expire_all()
    doc = await db_session.get(EvidenceDocument, doc_id)
    assert doc is not None
    assert doc.storage_backend == "supabase"
    assert doc.sha256_hash == expected_sha
    assert doc.evidence_id is None
    assert (await db_session.execute(select(Evidence))).scalars().all() == []

    for row in (await db_session.execute(select(LedgerEntryRecord))).scalars().all():
        assert "X-Amz-Signature" not in str(row.payload_json)
    for row in (await db_session.execute(select(LedgerOutbox))).scalars().all():
        assert "X-Amz-Signature" not in str(row.payload_json)
    for entry in ledger_module.get_ledger().all_entries():
        assert "X-Amz-Signature" not in str(entry.payload)
    assert "X-Amz-Signature" not in caplog.text
    assert "supa-secret-secret" not in caplog.text


async def test_admin_storage_diagnostics_auth_and_safe_reporting(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify ADMIN-only auth, USER 403 denial, missing config, and secret-free S3 diagnostics."""
    session_secret = "test-session-secret-0123456789abcdef0123456789"
    monkeypatch.setattr(settings, "session_secret", session_secret)
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(
        settings,
        "google_client_id",
        "test-google-client.apps.googleusercontent.com",
    )

    db_session.add_all(
        [
            UserRole(subject="sub-diag-user", role="USER", assigned_by="system:test"),
            UserRole(subject="sub-diag-admin", role="ADMIN", assigned_by="system:test"),
        ]
    )
    await db_session.commit()

    user_tok, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="sub-diag-user",
            email="user@example.com",
            name="Regular User",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    admin_tok, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject="sub-diag-admin",
            email="admin@example.com",
            name="Admin User",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    user_headers = {"Authorization": f"Bearer {user_tok}"}
    admin_headers = {"Authorization": f"Bearer {admin_tok}"}

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        # 1. Unauthenticated request rejected (401)
        unauth_resp = await ac.get("/admin/diagnostics/storage")
        assert unauth_resp.status_code == 401

        # 2. Ordinary USER account denied (403)
        user_resp = await ac.get("/admin/diagnostics/storage", headers=user_headers)
        assert user_resp.status_code == 403

        # 3. Missing Supabase Storage config reported safely to ADMIN
        monkeypatch.setattr(settings, "storage_backend", "local")
        monkeypatch.setattr(settings, "supabase_storage_endpoint", "")
        monkeypatch.setattr(settings, "supabase_storage_bucket_name", "")
        monkeypatch.setattr(settings, "supabase_storage_region", "")
        monkeypatch.setattr(settings, "supabase_storage_access_key_id", "")
        monkeypatch.setattr(settings, "supabase_storage_secret_access_key", "")

        missing_resp = await ac.get("/admin/diagnostics/storage", headers=admin_headers)
        assert missing_resp.status_code == 200, missing_resp.text
        missing_body = missing_resp.json()
        assert missing_body["storage_backend"] == "local"
        assert missing_body["all_supabase_vars_present"] is False
        assert missing_body["is_supabase_storage_configured"] is False
        assert missing_body["supabase_backend_initialized"] is False
        assert missing_body["connectivity_check_attempted"] is False
        assert missing_body["connectivity_ok"] is None
        assert missing_body["bucket_accessible"] is None
        assert all(v is False for v in missing_body["supabase_config_vars_present"].values())

        # 4. Configured SupabaseStorageBackend with accessible bucket (404 NoSuchKey on head_object)
        monkeypatch.setattr(settings, "storage_backend", "supabase")
        monkeypatch.setattr(
            settings,
            "supabase_storage_endpoint",
            "https://projsecret.storage.supabase.co/storage/v1/s3",
        )
        monkeypatch.setattr(settings, "supabase_storage_bucket_name", "private-bucket-name")
        monkeypatch.setattr(settings, "supabase_storage_region", "eu-west-1")
        monkeypatch.setattr(settings, "supabase_storage_access_key_id", "supa-ak-secret-123")
        monkeypatch.setattr(settings, "supabase_storage_secret_access_key", "supa-sk-secret-456")

        class _ClientError(Exception):
            def __init__(self, status: int, code: str) -> None:
                super().__init__(
                    f"{code} https://projsecret.storage.supabase.co/storage/v1/s3/private-bucket-name?X-Amz-Signature=leak"
                )
                self.response = {
                    "ResponseMetadata": {"HTTPStatusCode": status},
                    "Error": {"Code": code},
                }

        class _ReachableHeadS3:
            def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
                _ = Bucket, Key
                raise _ClientError(404, "NoSuchKey")

        ok_backend = SupabaseStorageBackend(
            endpoint_url=settings.supabase_storage_endpoint,
            bucket_name=settings.supabase_storage_bucket_name,
            region_name=settings.supabase_storage_region,
            access_key_id=settings.supabase_storage_access_key_id,
            secret_access_key=settings.supabase_storage_secret_access_key,
            client=_ReachableHeadS3(),
        )
        monkeypatch.setattr("app.main.get_document_storage", lambda: ok_backend)

        ok_resp = await ac.get("/admin/diagnostics/storage", headers=admin_headers)
        assert ok_resp.status_code == 200, ok_resp.text
        ok_body = ok_resp.json()
        assert ok_body["storage_backend"] == "supabase"
        assert ok_body["all_supabase_vars_present"] is True
        assert ok_body["is_supabase_storage_configured"] is True
        assert ok_body["supabase_backend_initialized"] is True
        assert ok_body["connectivity_check_attempted"] is True
        assert ok_body["connectivity_ok"] is True
        assert ok_body["bucket_accessible"] is True
        ok_text = ok_resp.text
        for forbidden in (
            "projsecret",
            "private-bucket-name",
            "supa-ak-secret-123",
            "supa-sk-secret-456",
            "X-Amz-Signature",
            "sqlite",
            "postgresql",
        ):
            assert forbidden not in ok_text

        # 5. Safe error handling on S3 403 / connection failure (no leaked secrets/URLs)
        class _DeniedHeadS3:
            def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
                _ = Bucket, Key
                raise _ClientError(403, "AccessDenied")

        denied_backend = SupabaseStorageBackend(
            endpoint_url=settings.supabase_storage_endpoint,
            bucket_name=settings.supabase_storage_bucket_name,
            region_name=settings.supabase_storage_region,
            access_key_id=settings.supabase_storage_access_key_id,
            secret_access_key=settings.supabase_storage_secret_access_key,
            client=_DeniedHeadS3(),
        )
        monkeypatch.setattr("app.main.get_document_storage", lambda: denied_backend)

        err_resp = await ac.get("/admin/diagnostics/storage", headers=admin_headers)
        assert err_resp.status_code == 200, err_resp.text
        err_body = err_resp.json()
        assert err_body["supabase_backend_initialized"] is True
        assert err_body["connectivity_check_attempted"] is True
        assert err_body["connectivity_ok"] is False
        assert err_body["bucket_accessible"] is False
        assert "403" in err_body["diagnostic_detail"]
        for forbidden in (
            "projsecret",
            "private-bucket-name",
            "supa-ak-secret-123",
            "supa-sk-secret-456",
            "X-Amz-Signature",
        ):
            assert forbidden not in err_resp.text

    # 6. Zero evidence, scan_jobs, or ledger records created
    assert (await db_session.execute(select(EvidenceDocument))).scalars().all() == []
    assert (await db_session.execute(select(Evidence))).scalars().all() == []
    assert (await db_session.execute(select(ScanJob))).scalars().all() == []
    assert (await db_session.execute(select(LedgerEntryRecord))).scalars().all() == []
    assert (await db_session.execute(select(LedgerOutbox))).scalars().all() == []
