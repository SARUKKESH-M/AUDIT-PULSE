"""Comprehensive M3 tests for isolated ClamAV scanning, signed callbacks, and Decision 12 lifecycle."""

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import io
import json
from pathlib import Path
import secrets
import socket
import struct
import sys
import tempfile
import threading
import time
from typing import Any, Callable

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.schema import CreateTable

from app.core import ledger as ledger_module
from app.core.config import settings
from app.models import (
    Approval,
    Check,
    Control,
    Evidence,
    EvidenceDocument,
    Framework,
    LedgerEntryRecord,
    LedgerOutbox,
    RiskScore,
    ScanJob,
    UserRole,
)
from app.models.db import validate_document_lifecycle_transition
from app.services import auth_service
from app.services.antivirus_scanner import (
    ClamAVScanner,
    ScanResult,
    ScanVerdict,
    parse_clamd_response,
)
from app.services.evidence_upload import (
    upload_ip_rate_limiter,
    upload_user_rate_limiter,
)
from app.services.scan_jobs import (
    ScanJobError,
    claim_scan_job_for_runner,
    dispatch_scan_workflow,
    enqueue_scan_job,
    process_runner_scan_callback,
    reclaim_abandoned_jobs,
    sign_runner_request,
)
from app.services.storage import LocalStorageBackend, R2StorageBackend
from app.services.summary_service import gather_dashboard

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.run_clamav_scan import (  # noqa: E402
    RUNNER_HTTP_TIMEOUT_SECONDS,
    run_remote_scan_job,
)

_CALLBACK_SECRET = "synthetic-32-plus-byte-scan-callback-secret-m3"
_TEST_MALWARE_BYTES = (
    b"%PDF-1.4\n1 0 obj\n(AUDITPULSE_MALWARE_FIXTURE_EICAR_SIM)\nendobj\n%%EOF\n"
)
_EICAR_BYTES = (
    b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
)


def _make_pdf(label: bytes = b"AuditPulse clean compliance proof") -> bytes:
    """Create a valid PDF payload carrying recognizable content bytes."""
    return b"%PDF-1.4\n1 0 obj\n(" + label + b")\nendobj\n%%EOF\n"


def _local_clamd_available() -> bool:
    """Return True only if a live ClamAV daemon responds to PING on localhost:3310."""
    try:
        with socket.create_connection(("127.0.0.1", 3310), timeout=0.3) as sock:
            sock.settimeout(0.5)
            sock.sendall(b"zPING\x00")
            return sock.recv(64) == b"PONG\x00"
    except OSError:
        return False


def _recv_exact(conn: socket.socket, n: int) -> bytes:
    """Receive exactly n bytes or raise EOFError."""
    buf = bytearray()
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise EOFError("Unexpected EOF from scanner client")
        buf.extend(chunk)
    return bytes(buf)


def _start_mock_clamd_server(
    handler: Callable[[bytes], bytes],
    *,
    version_bytes: bytes = b"ClamAV 1.4.1/27485/mock\x00",
) -> tuple[str, int, list[bytes], Callable[[], None]]:
    """Run an ephemeral TCP clamd-compatible wire-protocol server in a daemon thread."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(8)
    host, port = srv.getsockname()
    received_payloads: list[bytes] = []
    stop_flag = threading.Event()

    def _serve() -> None:
        srv.settimeout(0.2)
        while not stop_flag.is_set():
            try:
                conn, _addr = srv.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(2.0)
                cmd = bytearray()
                while True:
                    ch = conn.recv(1)
                    if not ch or ch == b"\x00":
                        break
                    cmd.extend(ch)
                if bytes(cmd) == b"zVERSION":
                    conn.sendall(version_bytes)
                elif bytes(cmd) == b"zINSTREAM":
                    body = bytearray()
                    while True:
                        raw_len = _recv_exact(conn, 4)
                        (chunk_len,) = struct.unpack("!I", raw_len)
                        if chunk_len == 0:
                            break
                        body.extend(_recv_exact(conn, chunk_len))
                    payload_bytes = bytes(body)
                    received_payloads.append(payload_bytes)
                    resp = handler(payload_bytes)
                    if resp:
                        conn.sendall(resp)

    thread = threading.Thread(target=_serve, daemon=True)
    thread.start()

    def _close() -> None:
        stop_flag.set()
        try:
            srv.close()
        except OSError:
            pass
        thread.join(timeout=2.0)

    return host, port, received_payloads, _close


def _app_import():
    from app.main import app

    return app


def _async_client() -> httpx.AsyncClient:
    """Create a same-loop AsyncClient bound to the FastAPI app."""
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_app_import()),
        base_url="http://testserver",
    )


def _signed_headers(
    *,
    method_tag: str,
    body_bytes: bytes,
    secret: str = _CALLBACK_SECRET,
    timestamp: str | None = None,
    nonce: str | None = None,
) -> dict[str, str]:
    """Generate signed HMAC headers matching runner authentication."""
    ts = timestamp if timestamp is not None else str(int(time.time()))
    nc = nonce if nonce is not None else secrets.token_hex(16)
    sig = sign_runner_request(
        method_tag=method_tag,
        timestamp=ts,
        nonce=nc,
        body_bytes=body_bytes,
        secret=secret,
    )
    return {
        "Content-Type": "application/json",
        "X-AuditPulse-Timestamp": ts,
        "X-AuditPulse-Nonce": nc,
        "X-AuditPulse-Signature": sig,
    }


@pytest.fixture(autouse=True)
def _isolate_m3_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> LocalStorageBackend:
    """Isolate storage, upload rate limiters, and callback secret for M3 tests."""
    upload_user_rate_limiter.reset()
    upload_ip_rate_limiter.reset()
    local_backend = LocalStorageBackend(tmp_path / "m3_quarantine")
    monkeypatch.setattr(
        "app.services.evidence_upload.get_document_storage",
        lambda: local_backend,
    )
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(settings, "scan_callback_secret", _CALLBACK_SECRET)
    monkeypatch.setattr(settings, "scan_dispatch_enabled", False)
    return local_backend


async def _seed_control(db_session: AsyncSession) -> Control:
    """Create a Framework and 'document' Control for upload/scan tests."""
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


async def _issue_auth(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    *,
    subject: str = "google-m3-user",
    email: str = "m3.auditor@example.com",
    role: str = "USER",
) -> dict[str, str]:
    """Issue a verified Bearer session header in production auth mode."""
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(
        settings,
        "google_client_id",
        "test-google-client.apps.googleusercontent.com",
    )
    monkeypatch.setattr(
        settings,
        "session_secret",
        "synthetic-32-plus-byte-session-secret-m3",
    )
    existing_role = (
        await db_session.execute(select(UserRole).where(UserRole.subject == subject))
    ).scalar_one_or_none()
    if existing_role is None:
        db_session.add(UserRole(subject=subject, role=role, assigned_by="test:m3"))
        await db_session.commit()

    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject=subject,
            email=email,
            name="M3 Auditor",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    return {"Authorization": f"Bearer {token}"}


class _ASGIHttpBridge:
    """Minimal sync wrapper around httpx.AsyncClient(ASGITransport) for runner script tests."""

    def __init__(self, loop: asyncio.AbstractEventLoop, async_client: httpx.AsyncClient) -> None:
        self._loop = loop
        self._ac = async_client

    def post(self, url: str, *, headers: dict[str, str], content: bytes) -> httpx.Response:
        # Used from asyncio.to_thread inside tests to call the same-loop ASGITransport cleanly
        fut = asyncio.run_coroutine_threadsafe(
            self._ac.post(url, headers=headers, content=content),
            self._loop,
        )
        return fut.result(timeout=10.0)


async def test_clean_scan_produces_pending_review_never_creates_evidence_or_changes_scores(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Decision 12: CLEAN callback transitions to PENDING_REVIEW without creating Evidence or altering scores."""
    ctrl = await _seed_control(db_session)
    # Seed a historical check & risk baseline to prove clean scan leaves posture/scores untouched
    hist_check = Check(
        control_id=ctrl.id,
        status="fail",
        reason="Missing manual cloud evidence prior to review.",
        run_id="run-baseline",
    )
    db_session.add(hist_check)
    await db_session.flush()
    db_session.add(
        RiskScore(
            check_id=hist_check.id,
            level="high",
            likelihood=0.8,
            impact=0.8,
            score=64.0,
            owner="security",
            rationale="Unverified manual control.",
        )
    )
    await db_session.commit()
    baseline_dashboard = await gather_dashboard(db_session)
    baseline_trust = baseline_dashboard["trust_score"]["score"]

    headers = await _issue_auth(db_session, monkeypatch)
    payload = _make_pdf(b"SOC 2 Type II Bridge Letter 2026")
    expected_sha = hashlib.sha256(payload).hexdigest()

    stored_r2: dict[str, bytes] = {}

    class _MockR2S3:
        def upload_fileobj(self, fileobj: io.BytesIO, _bucket: str, key: str, **_kw: object) -> None:
            stored_r2[key] = fileobj.read()

        def get_object(self, Bucket: str, Key: str) -> dict[str, object]:
            _ = Bucket
            return {"Body": io.BytesIO(stored_r2[Key])}

        def delete_object(self, Bucket: str, Key: str) -> None:
            _ = Bucket
            stored_r2.pop(Key, None)

    mock_r2_client = _MockR2S3()
    r2_storage = R2StorageBackend(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        bucket_name="private-quarantine",
        access_key_id="r2-access",
        secret_access_key="r2-secret",
        client=mock_r2_client,
    )
    monkeypatch.setattr("app.services.evidence_upload.get_document_storage", lambda: r2_storage)
    monkeypatch.setattr(settings, "storage_backend", "r2")

    host, port, seen_bytes, close_srv = _start_mock_clamd_server(
        lambda _data: b"stream: OK\x00"
    )
    loop = asyncio.get_running_loop()
    try:
        async with _async_client() as ac:
            up = await ac.post(
                "/evidence/upload",
                headers=headers,
                data={"control_id": str(ctrl.id), "run_id": "run-m3-clean"},
                files={"file": ("soc2-bridge.pdf", payload, "application/pdf")},
            )
            assert up.status_code == 201, up.text
            doc_id = up.json()["document_id"]
            assert up.json()["lifecycle_status"] == "AWAITING_SCAN"
            await db_session.rollback()

            bridge = _ASGIHttpBridge(loop, ac)
            runner_out = await asyncio.to_thread(
                run_remote_scan_job,
                api_url="http://testserver",
                callback_secret=_CALLBACK_SECRET,
                r2_endpoint="https://acct.r2.cloudflarestorage.com",
                r2_bucket="private-quarantine",
                r2_access_key="r2-access",
                r2_secret_key="r2-secret",
                worker_id="gha-runner-101",
                scanner=ClamAVScanner(host=host, port=port, connect_timeout=2.0, scan_timeout=5.0),
                http_client=bridge,  # type: ignore[arg-type]
                s3_client=mock_r2_client,
            )
            assert runner_out["claimed"] is True
            assert runner_out["callback"]["lifecycle_status"] == "PENDING_REVIEW"
            assert runner_out["callback"]["scan_outcome"] == "CLEAN"
            assert runner_out["callback"]["review_status"] == "PENDING_REVIEW"
            assert runner_out["callback"]["promoted"] is False
            assert seen_bytes == [payload]

            status_resp = await ac.get(
                f"/evidence/documents/{doc_id}/scan-status",
                headers=headers,
            )
    finally:
        close_srv()

    db_session.expire_all()
    doc = await db_session.get(EvidenceDocument, doc_id)
    assert doc is not None
    assert doc.lifecycle_status == "PENDING_REVIEW"
    assert doc.scan_outcome == "CLEAN"
    assert doc.review_status == "PENDING_REVIEW"
    assert doc.evidence_id is None
    assert doc.sha256_hash == expected_sha
    assert doc.scanner_version == "ClamAV 1.4.1/27485/mock"

    # Zero Evidence(status="present"), zero Check mutations, zero score mutations
    assert (await db_session.execute(select(Evidence))).scalars().all() == []
    post_dashboard = await gather_dashboard(db_session)
    assert post_dashboard["trust_score"]["score"] == baseline_trust
    assert post_dashboard["summary"] == baseline_dashboard["summary"]
    assert post_dashboard["risk_breakdown"] == baseline_dashboard["risk_breakdown"]
    assert post_dashboard["most_recent_run"] == baseline_dashboard["most_recent_run"]
    assert len((await db_session.execute(select(Check))).scalars().all()) == 1
    assert len((await db_session.execute(select(RiskScore))).scalars().all()) == 1
    assert len((await db_session.execute(select(Approval))).scalars().all()) == 0

    assert status_resp.status_code == 200
    sbody = status_resp.json()
    assert sbody["lifecycle_status"] == "PENDING_REVIEW"
    assert sbody["review_status"] == "PENDING_REVIEW"
    assert sbody["promoted"] is False
    assert sbody["evidence_id"] is None
    assert "storage_key" not in sbody
    assert "quarantine/" not in status_resp.text
    assert "m3.auditor@example.com" not in status_resp.text

    ledger = ledger_module.get_ledger()
    assert ledger.verify() == (True, [])
    entries = ledger.all_entries()
    assert [e.payload_type for e in entries] == [
        "evidence_upload",
        "evidence_scan_started",
        "evidence_scan_clean",
        "evidence_pending_review",
    ]
    for entry in entries:
        serialized = str(entry.payload)
        assert "storage_key" not in entry.payload
        assert "quarantine/" not in serialized
        assert "soc2-bridge.pdf" not in serialized
        assert "m3.auditor@example.com" not in serialized


async def test_infected_and_error_callbacks_stay_quarantined_without_promotion(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    _isolate_m3_env: LocalStorageBackend,
) -> None:
    """INFECTED and SCAN_ERROR documents stay quarantined, unpromoted, and non-bypassable."""
    ctrl = await _seed_control(db_session)
    headers = await _issue_auth(db_session, monkeypatch, role="ADMIN")

    async with _async_client() as ac:
        # 1. INFECTED path
        up_inf = await ac.post(
            "/evidence/upload",
            headers=headers,
            data={"control_id": str(ctrl.id), "run_id": "run-infected"},
            files={"file": ("eicar.pdf", _TEST_MALWARE_BYTES, "application/pdf")},
        )
        assert up_inf.status_code == 201
        inf_doc_id = up_inf.json()["document_id"]
        await db_session.rollback()

        inf_job = (
            await db_session.execute(
                select(ScanJob).where(ScanJob.document_id == inf_doc_id)
            )
        ).scalar_one()
        inf_job_id = inf_job.id
        await db_session.rollback()

        claim_req = json.dumps(
            {"job_id": inf_job_id, "worker_id": "gha-inf-1"},
            separators=(",", ":"),
        ).encode("utf-8")
        claim_resp = await ac.post(
            "/internal/scans/claim",
            headers=_signed_headers(method_tag="CLAIM", body_bytes=claim_req),
            content=claim_req,
        )
        assert claim_resp.status_code == 200
        claim = claim_resp.json()

        inf_cb = json.dumps(
            {
                "job_id": claim["job_id"],
                "document_id": claim["document_id"],
                "sha256_hash": claim["sha256_hash"],
                "claim_token": claim["claim_token"],
                "verdict": "INFECTED",
                "scanner_version": "ClamAV 1.4.1",
                "signature": "Win.Test.EICAR_HDB-1",
            },
            separators=(",", ":"),
        ).encode("utf-8")
        cb_resp = await ac.post(
            "/internal/scans/callback",
            headers=_signed_headers(method_tag="CALLBACK", body_bytes=inf_cb),
            content=inf_cb,
        )
        assert cb_resp.status_code == 200
        assert cb_resp.json()["lifecycle_status"] == "INFECTED"
        assert cb_resp.json()["promoted"] is False

        db_session.expire_all()
        inf_doc = await db_session.get(EvidenceDocument, inf_doc_id)
        assert inf_doc is not None
        assert inf_doc.lifecycle_status == "INFECTED"
        assert inf_doc.scan_outcome == "INFECTED"
        assert inf_doc.review_status == "NOT_READY"
        assert inf_doc.scan_signature == "Win.Test.EICAR_HDB-1"
        assert inf_doc.evidence_id is None
        assert _isolate_m3_env.object_exists(inf_doc.storage_key)

        # ADMIN cannot bypass or re-queue INFECTED doc; no download route exists
        assert (await ac.get(f"/evidence/documents/{inf_doc_id}/download", headers=headers)).status_code == 404
        assert (await ac.post(f"/evidence/documents/{inf_doc_id}/scan", headers=headers)).status_code == 409

        # 2. ERROR path
        err_pdf = _make_pdf(b"Scanner error doc")
        up_err = await ac.post(
            "/evidence/upload",
            headers=headers,
            data={"control_id": str(ctrl.id), "run_id": "run-error"},
            files={"file": ("err.pdf", err_pdf, "application/pdf")},
        )
        assert up_err.status_code == 201
        err_doc_id = up_err.json()["document_id"]
        await db_session.rollback()

        err_job = (
            await db_session.execute(
                select(ScanJob).where(ScanJob.document_id == err_doc_id)
            )
        ).scalar_one()
        err_job_id = err_job.id
        await db_session.rollback()

        err_claim_req = json.dumps(
            {"job_id": err_job_id, "worker_id": "gha-err-1"},
            separators=(",", ":"),
        ).encode("utf-8")
        err_claim = (
            await ac.post(
                "/internal/scans/claim",
                headers=_signed_headers(method_tag="CLAIM", body_bytes=err_claim_req),
                content=err_claim_req,
            )
        ).json()

        err_cb = json.dumps(
            {
                "job_id": err_claim["job_id"],
                "document_id": err_claim["document_id"],
                "sha256_hash": err_claim["sha256_hash"],
                "claim_token": err_claim["claim_token"],
                "verdict": "ERROR",
                "error_message": "ClamAV freshclam DB corrupt on runner",
            },
            separators=(",", ":"),
        ).encode("utf-8")
        err_cb_resp = await ac.post(
            "/internal/scans/callback",
            headers=_signed_headers(method_tag="CALLBACK", body_bytes=err_cb),
            content=err_cb,
        )
        assert err_cb_resp.status_code == 200
        assert err_cb_resp.json()["lifecycle_status"] == "SCAN_ERROR"
        assert err_cb_resp.json()["promoted"] is False

    db_session.expire_all()
    err_doc = await db_session.get(EvidenceDocument, err_doc_id)
    err_job_after = await db_session.get(ScanJob, err_job_id)
    assert err_doc is not None and err_job_after is not None
    assert err_doc.lifecycle_status == "SCAN_ERROR"
    assert err_doc.evidence_id is None
    assert err_job_after.status == "RETRY_WAIT"
    assert _isolate_m3_env.object_exists(err_doc.storage_key)
    assert (await db_session.execute(select(Evidence))).scalars().all() == []
    assert ledger_module.get_ledger().verify() == (True, [])


async def test_replay_forged_and_cross_document_callbacks_rejected(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Forged signatures, expired timestamps, replayed nonces, and cross-doc claims fail closed."""
    ctrl = await _seed_control(db_session)
    ctrl_id = ctrl.id
    headers = await _issue_auth(db_session, monkeypatch)

    async with _async_client() as ac:
        up_a = await ac.post(
            "/evidence/upload",
            headers=headers,
            data={"control_id": str(ctrl.id)},
            files={"file": ("doc_a.pdf", _make_pdf(b"Doc A"), "application/pdf")},
        )
        up_b = await ac.post(
            "/evidence/upload",
            headers=headers,
            data={"control_id": str(ctrl.id)},
            files={"file": ("doc_b.pdf", _make_pdf(b"Doc B"), "application/pdf")},
        )
        assert up_a.status_code == 201 and up_b.status_code == 201
        doc_a_id = up_a.json()["document_id"]
        doc_b_id = up_b.json()["document_id"]
        await db_session.rollback()

        job_a = (
            await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_a_id))
        ).scalar_one()
        job_b = (
            await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_b_id))
        ).scalar_one()
        job_a_id, job_b_id = job_a.id, job_b.id
        await db_session.rollback()

        # 1. Missing headers rejected (401)
        body_a = json.dumps({"job_id": job_a_id, "worker_id": "gha-1"}).encode("utf-8")
        assert (await ac.post("/internal/scans/claim", content=body_a)).status_code == 401

        # 2. Invalid HMAC signature rejected (401)
        bad_hdrs = _signed_headers(method_tag="CLAIM", body_bytes=body_a, secret="wrong-secret")
        assert (await ac.post("/internal/scans/claim", headers=bad_hdrs, content=body_a)).status_code == 401

        # 3. Stale timestamp rejected (401)
        old_ts = str(int(time.time()) - 1000)
        stale_hdrs = _signed_headers(method_tag="CLAIM", body_bytes=body_a, timestamp=old_ts)
        assert (await ac.post("/internal/scans/claim", headers=stale_hdrs, content=body_a)).status_code == 401

        # Valid claims for A and B
        claim_a_body = json.dumps({"job_id": job_a_id, "worker_id": "gha-a"}).encode("utf-8")
        claim_a = (
            await ac.post(
                "/internal/scans/claim",
                headers=_signed_headers(method_tag="CLAIM", body_bytes=claim_a_body),
                content=claim_a_body,
            )
        ).json()

        claim_b_body = json.dumps({"job_id": job_b_id, "worker_id": "gha-b"}).encode("utf-8")
        claim_b = (
            await ac.post(
                "/internal/scans/claim",
                headers=_signed_headers(method_tag="CLAIM", body_bytes=claim_b_body),
                content=claim_b_body,
            )
        ).json()

        # 4. Cross-document replay: valid claim_token from A submitted against B's job -> 401
        cross_doc = json.dumps(
            {
                "job_id": job_b_id,
                "document_id": doc_b_id,
                "sha256_hash": claim_b["sha256_hash"],
                "claim_token": claim_a["claim_token"],
                "verdict": "CLEAN",
            }
        ).encode("utf-8")
        cross_resp = await ac.post(
            "/internal/scans/callback",
            headers=_signed_headers(method_tag="CALLBACK", body_bytes=cross_doc),
            content=cross_doc,
        )
        assert cross_resp.status_code == 401

        # 5. Tampered SHA-256 hash rejected -> 409
        bad_hash = json.dumps(
            {
                "job_id": job_a_id,
                "document_id": doc_a_id,
                "sha256_hash": "0" * 64,
                "claim_token": claim_a["claim_token"],
                "verdict": "CLEAN",
            }
        ).encode("utf-8")
        assert (
            await ac.post(
                "/internal/scans/callback",
                headers=_signed_headers(method_tag="CALLBACK", body_bytes=bad_hash),
                content=bad_hash,
            )
        ).status_code == 409

        # 6. Legitimate callback for A succeeds once -> PENDING_REVIEW
        good_a = json.dumps(
            {
                "job_id": job_a_id,
                "document_id": doc_a_id,
                "sha256_hash": claim_a["sha256_hash"],
                "claim_token": claim_a["claim_token"],
                "verdict": "CLEAN",
                "scanner_version": "ClamAV 1.4.1",
            }
        ).encode("utf-8")
        fixed_nonce = secrets.token_hex(16)
        good_hdrs = _signed_headers(
            method_tag="CALLBACK",
            body_bytes=good_a,
            nonce=fixed_nonce,
        )
        ok_a = await ac.post("/internal/scans/callback", headers=good_hdrs, content=good_a)
        assert ok_a.status_code == 200
        assert ok_a.json()["lifecycle_status"] == "PENDING_REVIEW"

        # 7. Exact HTTP replay (same nonce) rejected -> 401
        replay_exact = await ac.post("/internal/scans/callback", headers=good_hdrs, content=good_a)
        assert replay_exact.status_code == 401

        # 8. Freshly signed replay against completed job A rejected -> 409
        fresh_replay = await ac.post(
            "/internal/scans/callback",
            headers=_signed_headers(method_tag="CALLBACK", body_bytes=good_a),
            content=good_a,
        )
        assert fresh_replay.status_code == 409

        # Doc B remains unaffected in SCANNING
        b_doc = await db_session.get(EvidenceDocument, doc_b_id)
        assert b_doc is not None and b_doc.lifecycle_status == "SCANNING"


async def test_workflow_dispatch_failure_does_not_promote_document(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GitHub Actions workflow_dispatch failure leaves document AWAITING_SCAN with zero promotion."""
    ctrl = await _seed_control(db_session)
    ctrl_id = ctrl.id
    headers = await _issue_auth(db_session, monkeypatch)

    monkeypatch.setattr(settings, "scan_dispatch_enabled", True)
    monkeypatch.setattr(settings, "github_actions_repo", "SARUKKESH-M/AUDIT-PULSE")
    monkeypatch.setattr(settings, "github_actions_token", "ghp_synthetic_dispatch_token")

    captured_payloads: list[dict[str, Any]] = []

    class _FailingGitHubClient:
        def __init__(self, **_kw: object) -> None:
            pass

        async def __aenter__(self) -> "_FailingGitHubClient":
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def post(self, _url: str, *, headers: dict[str, str], json: dict[str, Any]) -> httpx.Response:
            _ = headers
            captured_payloads.append(json)
            return httpx.Response(status_code=503, text="GitHub Actions unavailable")

    async with _async_client() as ac:
        monkeypatch.setattr("app.services.scan_jobs.httpx.AsyncClient", _FailingGitHubClient)
        up = await ac.post(
            "/evidence/upload",
            headers=headers,
            data={"control_id": str(ctrl.id)},
            files={"file": ("dispatch_fail.pdf", _make_pdf(b"Dispatch fail"), "application/pdf")},
        )
    assert up.status_code == 201
    doc_id = up.json()["document_id"]
    await db_session.rollback()

    # Dispatch payload passes ONLY job_id (never secrets or storage keys)
    assert len(captured_payloads) == 1
    assert set(captured_payloads[0]["inputs"].keys()) == {"job_id"}

    doc = await db_session.get(EvidenceDocument, doc_id)
    job = (
        await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_id))
    ).scalar_one()
    assert doc is not None and job is not None
    assert doc.lifecycle_status == "AWAITING_SCAN"
    assert doc.evidence_id is None
    assert job.dispatch_status == "dispatch_failed"
    assert (await db_session.execute(select(Evidence))).scalars().all() == []


async def test_retry_lease_recovery_concurrency_and_clamd_wire_safety(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Verify duplicate job prevention, abandoned lease recovery, retry exhaustion, and temp cleanup."""
    # Lifecycle transition guard checks
    with pytest.raises(ValueError, match="Invalid EvidenceDocument lifecycle transition"):
        validate_document_lifecycle_transition("INFECTED", "CLEAN")
    with pytest.raises(ValueError, match="Invalid EvidenceDocument lifecycle transition"):
        validate_document_lifecycle_transition("CLEAN", "AVAILABLE_FOR_EVALUATION")
    with pytest.raises(ValueError, match="Invalid EvidenceDocument lifecycle transition"):
        validate_document_lifecycle_transition("AWAITING_SCAN", "PENDING_REVIEW")

    pg_ddl = str(CreateTable(ScanJob.__table__).compile(dialect=postgresql.dialect()))
    assert "CREATE TABLE scan_jobs" in pg_ddl

    ctrl = await _seed_control(db_session)
    ctrl_id = ctrl.id
    headers = await _issue_auth(db_session, monkeypatch)

    async with _async_client() as ac:
        up = await ac.post(
            "/evidence/upload",
            headers=headers,
            data={"control_id": str(ctrl.id)},
            files={"file": ("recovery.pdf", _make_pdf(b"Recovery payload"), "application/pdf")},
        )
        assert up.status_code == 201
        doc_id = up.json()["document_id"]
        await db_session.rollback()

        first_job = await enqueue_scan_job(db_session, document_id=doc_id)
        second_job = await enqueue_scan_job(db_session, document_id=doc_id)
        assert first_job.id == second_job.id
        job_id = first_job.id

        # DB partial unique index prevents duplicate active jobs
        db_session.add(ScanJob(document_id=doc_id, status="QUEUED"))
        with pytest.raises(IntegrityError):
            await db_session.commit()
        await db_session.rollback()

        # Simulate crashed runner holding expired lease while doc stuck in SCANNING
        stuck_doc = await db_session.get(EvidenceDocument, doc_id)
        stuck_job = await db_session.get(ScanJob, job_id)
        assert stuck_doc is not None and stuck_job is not None
        stuck_doc.lifecycle_status = "SCANNING"
        stuck_job.status = "RUNNING"
        stuck_job.attempt_count = 1
        stuck_job.worker_id = "crashed-gha-runner"
        stuck_job.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=60)
        await db_session.commit()

        assert await reclaim_abandoned_jobs(db_session) == 1
        db_session.expire_all()
        recovered_doc = await db_session.get(EvidenceDocument, doc_id)
        recovered_job = await db_session.get(ScanJob, job_id)
        assert recovered_doc is not None and recovered_job is not None
        assert recovered_doc.lifecycle_status == "SCAN_ERROR"
        assert recovered_job.status == "RETRY_WAIT"

        # Exhaust attempts -> terminal FAILED -> controlled retry via POST /scan
        recovered_job.attempt_count = recovered_job.max_attempts
        recovered_job.status = "RUNNING"
        recovered_job.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        recovered_doc.lifecycle_status = "SCANNING"
        await db_session.commit()

        assert await reclaim_abandoned_jobs(db_session) == 1
        db_session.expire_all()
        assert (await db_session.get(ScanJob, job_id)).status == "FAILED"  # type: ignore[union-attr]

        retry_resp = await ac.post(f"/evidence/documents/{doc_id}/scan", headers=headers)
        assert retry_resp.status_code == 202
        new_job_id = retry_resp.json()["job_id"]
        assert retry_resp.json()["job_status"] == "QUEUED"

        # Concurrent claims on new_job_id: only one runner succeeds
        c1_body = json.dumps({"job_id": new_job_id, "worker_id": "runner-1"}).encode("utf-8")
        c2_body = json.dumps({"job_id": new_job_id, "worker_id": "runner-2"}).encode("utf-8")
        r1, r2 = await asyncio.gather(
            ac.post(
                "/internal/scans/claim",
                headers=_signed_headers(method_tag="CLAIM", body_bytes=c1_body),
                content=c1_body,
            ),
            ac.post(
                "/internal/scans/claim",
                headers=_signed_headers(method_tag="CLAIM", body_bytes=c2_body),
                content=c2_body,
            ),
        )
        assert sorted([r1.status_code, r2.status_code]) == [200, 404]

    # Direct ClamAVScanner wire error + timeout + temp cleanup checks
    stage_dir = tmp_path / "clam_tmp"
    stage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(tempfile, "tempdir", str(stage_dir))
    store = LocalStorageBackend(tmp_path / "local_store")
    store.put_stream("quarantine/2026/12/testfile", io.BytesIO(_make_pdf(b"wire")))

    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    closed_port = probe.getsockname()[1]
    probe.close()

    refused_res = ClamAVScanner(host="127.0.0.1", port=closed_port, connect_timeout=0.2).scan_storage_object(
        store, "quarantine/2026/12/testfile"
    )
    assert refused_res.verdict == ScanVerdict.ERROR
    assert list(stage_dir.glob("auditpulse_scan_*")) == []

    def _slow(_data: bytes) -> bytes:
        time.sleep(0.4)
        return b"stream: OK\x00"

    host, port, _seen, close_srv = _start_mock_clamd_server(_slow)
    try:
        timeout_res = ClamAVScanner(host=host, port=port, connect_timeout=0.5, scan_timeout=0.1).scan_storage_object(
            store, "quarantine/2026/12/testfile"
        )
        assert timeout_res.verdict == ScanVerdict.ERROR
    finally:
        close_srv()
    assert list(stage_dir.glob("auditpulse_scan_*")) == []


@pytest.mark.parametrize(
    "raw_response",
    [
        b"",
        b"stream: OK",
        b"GARBAGE_PROTOCOL_BYTES\x00",
        b"stream: Can't allocate memory ERROR\x00",
        b"stream: FOUND\x00",
        b"\xff\xfe\xfd\x00",
    ],
)
def test_malformed_clamd_responses_always_fail_closed_to_error(raw_response: bytes) -> None:
    """Malformed, empty, or error clamd frames never classify as CLEAN."""
    verdict, sig, err = parse_clamd_response(raw_response)
    assert verdict == ScanVerdict.ERROR
    assert sig == ""
    assert err != ""


async def test_internal_scan_endpoints_enforce_64kib_body_limit_and_preserve_hmac(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce 64 KiB limit via Content-Length and streaming before HMAC parsing."""
    ctrl = await _seed_control(db_session)
    ctrl_id = ctrl.id
    headers = await _issue_auth(db_session, monkeypatch)

    async with _async_client() as ac:
        up = await ac.post(
            "/evidence/upload",
            headers=headers,
            data={"control_id": str(ctrl.id)},
            files={"file": ("sizecap.pdf", _make_pdf(b"Body size cap test"), "application/pdf")},
        )
        assert up.status_code == 201
        doc_id = up.json()["document_id"]
        await db_session.rollback()

        job = (
            await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_id))
        ).scalar_one()
        job_id = job.id
        await db_session.rollback()

        # 1. Declared oversized Content-Length (> 64 KiB) rejected with 413 on both endpoints
        for endpoint in ("/internal/scans/claim", "/internal/scans/callback"):
            over_cl = await ac.post(
                endpoint,
                headers={"Content-Length": str(64 * 1024 + 1)},
                content=b"{}",
            )
            assert over_cl.status_code == 413

        # 2. Missing Content-Length with oversized streamed body stops reading early and returns 413
        yielded_chunks = 0

        async def _oversized_stream():
            nonlocal yielded_chunks
            for _ in range(16):
                yielded_chunks += 1
                yield b"a" * (16 * 1024)

        stream_resp = await ac.post("/internal/scans/claim", content=_oversized_stream())
        assert stream_resp.status_code == 413
        assert yielded_chunks <= 6

        # 3. Signed payload just above 64 KiB still rejected cleanly with 413
        over_64k_body = json.dumps(
            {"job_id": job_id, "worker_id": "w", "pad": "x" * (64 * 1024)}
        ).encode("utf-8")
        assert len(over_64k_body) > 64 * 1024
        over_signed = await ac.post(
            "/internal/scans/claim",
            headers=_signed_headers(method_tag="CLAIM", body_bytes=over_64k_body),
            content=over_64k_body,
        )
        assert over_signed.status_code == 413

        # 4. Valid ~48 KiB body below 64 KiB preserves HMAC check (bad secret -> 401; valid -> 200)
        under_64k_body = json.dumps(
            {"job_id": job_id, "worker_id": "w-under-cap", "pad": "x" * 48000}
        ).encode("utf-8")
        assert len(under_64k_body) < 64 * 1024

        bad_hmac = await ac.post(
            "/internal/scans/claim",
            headers=_signed_headers(
                method_tag="CLAIM", body_bytes=under_64k_body, secret="wrong-hmac"
            ),
            content=under_64k_body,
        )
        assert bad_hmac.status_code == 401

        good_claim = await ac.post(
            "/internal/scans/claim",
            headers=_signed_headers(method_tag="CLAIM", body_bytes=under_64k_body),
            content=under_64k_body,
        )
        assert good_claim.status_code == 200
        claim = good_claim.json()

        # Callback < 64 KiB succeeds with valid HMAC; bad HMAC rejected 401
        cb_under_64k = json.dumps(
            {
                "job_id": claim["job_id"],
                "document_id": claim["document_id"],
                "sha256_hash": claim["sha256_hash"],
                "claim_token": claim["claim_token"],
                "verdict": "CLEAN",
                "pad": "y" * 48000,
            }
        ).encode("utf-8")
        assert len(cb_under_64k) < 64 * 1024
        assert (
            await ac.post(
                "/internal/scans/callback",
                headers=_signed_headers(
                    method_tag="CALLBACK", body_bytes=cb_under_64k, secret="wrong-hmac"
                ),
                content=cb_under_64k,
            )
        ).status_code == 401
        cb_ok = await ac.post(
            "/internal/scans/callback",
            headers=_signed_headers(method_tag="CALLBACK", body_bytes=cb_under_64k),
            content=cb_under_64k,
        )
        assert cb_ok.status_code == 200
        assert cb_ok.json()["lifecycle_status"] == "PENDING_REVIEW"


async def test_runner_cold_start_retry_fresh_nonces_auth_no_retry_and_no_dup_promotion(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Runner retries transient timeouts/5xx with fresh HMAC nonces, never retries 401/409."""
    assert RUNNER_HTTP_TIMEOUT_SECONDS == 60.0

    ctrl = await _seed_control(db_session)
    ctrl_id = ctrl.id
    headers = await _issue_auth(db_session, monkeypatch)
    payload = _make_pdf(b"Cold start retry payload")

    stored_r2: dict[str, bytes] = {}

    class _MockR2S3:
        def upload_fileobj(self, fileobj: io.BytesIO, _bucket: str, key: str, **_kw: object) -> None:
            stored_r2[key] = fileobj.read()

        def get_object(self, Bucket: str, Key: str) -> dict[str, object]:
            _ = Bucket
            return {"Body": io.BytesIO(stored_r2[Key])}

        def delete_object(self, Bucket: str, Key: str) -> None:
            _ = Bucket
            stored_r2.pop(Key, None)

    mock_r2 = _MockR2S3()
    r2_storage = R2StorageBackend(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        bucket_name="private-quarantine",
        access_key_id="r2-key",
        secret_access_key="r2-secret",
        client=mock_r2,
    )
    monkeypatch.setattr("app.services.evidence_upload.get_document_storage", lambda: r2_storage)
    monkeypatch.setattr(settings, "storage_backend", "r2")

    host, port, _seen, close_srv = _start_mock_clamd_server(lambda _d: b"stream: OK\x00")
    loop = asyncio.get_running_loop()

    try:
        async with _async_client() as ac:
            # 1. Transient ReadTimeout + 503 on callback recover on attempt 3 with unique nonces
            up1 = await ac.post(
                "/evidence/upload",
                headers=headers,
                data={"control_id": str(ctrl_id)},
                files={"file": ("retry1.pdf", payload, "application/pdf")},
            )
            assert up1.status_code == 201
            doc1_id = up1.json()["document_id"]
            await db_session.rollback()

            cb_nonces: list[str] = []
            cb_sigs: list[str] = []
            cb_calls = {"count": 0}

            class _FlakyBridge:
                def post(self, url: str, *, headers: dict[str, str], content: bytes) -> httpx.Response:
                    if url == "/internal/scans/callback":
                        cb_calls["count"] += 1
                        cb_nonces.append(headers["X-AuditPulse-Nonce"])
                        cb_sigs.append(headers["X-AuditPulse-Signature"])
                        if cb_calls["count"] == 1:
                            raise httpx.ReadTimeout("Render Free cold-start wakeup timeout")
                        if cb_calls["count"] == 2:
                            return httpx.Response(status_code=503, text="Bad Gateway warmup")
                    fut = asyncio.run_coroutine_threadsafe(
                        ac.post(url, headers=headers, content=content), loop
                    )
                    return fut.result(timeout=10.0)

            out1 = await asyncio.to_thread(
                run_remote_scan_job,
                api_url="http://testserver",
                callback_secret=_CALLBACK_SECRET,
                r2_endpoint="https://acct.r2.cloudflarestorage.com",
                r2_bucket="private-quarantine",
                r2_access_key="r2-key",
                r2_secret_key="r2-secret",
                scanner=ClamAVScanner(host=host, port=port),
                http_client=_FlakyBridge(),  # type: ignore[arg-type]
                s3_client=mock_r2,
                retry_backoff=(0.0, 0.0),
            )
            assert cb_calls["count"] == 3
            assert len(set(cb_nonces)) == 3
            assert len(set(cb_sigs)) == 3
            assert out1["callback"]["lifecycle_status"] == "PENDING_REVIEW"
            assert out1["callback"]["promoted"] is False

            # 2. Authentication failure (401) is NEVER retried
            up2 = await ac.post(
                "/evidence/upload",
                headers=headers,
                data={"control_id": str(ctrl_id)},
                files={"file": ("authfail.pdf", payload, "application/pdf")},
            )
            assert up2.status_code == 201
            await db_session.rollback()

            auth_attempts = {"count": 0}

            class _AuthFailBridge:
                def post(self, url: str, *, headers: dict[str, str], content: bytes) -> httpx.Response:
                    auth_attempts["count"] += 1
                    fut = asyncio.run_coroutine_threadsafe(
                        ac.post(url, headers=headers, content=content), loop
                    )
                    return fut.result(timeout=10.0)

            with pytest.raises(httpx.HTTPStatusError) as exc_auth:
                await asyncio.to_thread(
                    run_remote_scan_job,
                    api_url="http://testserver",
                    callback_secret="wrong-runner-secret-never-retried",
                    r2_endpoint="https://acct.r2.cloudflarestorage.com",
                    r2_bucket="private-quarantine",
                    r2_access_key="r2-key",
                    r2_secret_key="r2-secret",
                    scanner=ClamAVScanner(host=host, port=port),
                    http_client=_AuthFailBridge(),  # type: ignore[arg-type]
                    s3_client=mock_r2,
                    retry_backoff=(0.0, 0.0),
                )
            assert exc_auth.value.response.status_code == 401
            assert auth_attempts["count"] == 1

            # 3. Post-commit transient 502 triggers fresh-nonce retry -> 409 without duplicate processing/promotion
            cb2_calls = {"count": 0}

            class _PostCommitDropBridge:
                def post(self, url: str, *, headers: dict[str, str], content: bytes) -> httpx.Response:
                    fut = asyncio.run_coroutine_threadsafe(
                        ac.post(url, headers=headers, content=content), loop
                    )
                    real_resp = fut.result(timeout=10.0)
                    if url == "/internal/scans/callback":
                        cb2_calls["count"] += 1
                        if cb2_calls["count"] == 1 and real_resp.status_code == 200:
                            # Simulate proxy dropping the already-committed 200 response as 502
                            return httpx.Response(status_code=502, text="Upstream drop")
                    return real_resp

            with pytest.raises(httpx.HTTPStatusError) as exc_dup:
                await asyncio.to_thread(
                    run_remote_scan_job,
                    api_url="http://testserver",
                    callback_secret=_CALLBACK_SECRET,
                    r2_endpoint="https://acct.r2.cloudflarestorage.com",
                    r2_bucket="private-quarantine",
                    r2_access_key="r2-key",
                    r2_secret_key="r2-secret",
                    scanner=ClamAVScanner(host=host, port=port),
                    http_client=_PostCommitDropBridge(),  # type: ignore[arg-type]
                    s3_client=mock_r2,
                    retry_backoff=(0.0, 0.0),
                )
            # First retry returned 409 and stopped immediately (never retried 409)
            assert exc_dup.value.response.status_code == 409
            assert cb2_calls["count"] == 2
    finally:
        close_srv()

    db_session.expire_all()
    assert (await db_session.execute(select(Evidence))).scalars().all() == []
    doc1 = await db_session.get(EvidenceDocument, doc1_id)
    assert doc1 is not None and doc1.lifecycle_status == "PENDING_REVIEW"
    pending_events = [
        e for e in ledger_module.get_ledger().all_entries() if e.payload_type == "evidence_pending_review"
    ]
    # Exactly 1 pending_review event for doc1 and 1 for up2; zero duplicates
    assert len(pending_events) == 2
    assert ledger_module.get_ledger().verify() == (True, [])


@pytest.mark.skipif(
    not _local_clamd_available(),
    reason="Live ClamAV daemon (clamd) not running on 127.0.0.1:3310",
)
def test_live_clamd_integration_if_available(tmp_path: Path) -> None:
    """Optional real ClamAV daemon check when local clamd is running."""
    store = LocalStorageBackend(tmp_path / "live_clamd")
    clean_key = "quarantine/2026/12/liveclean01"
    eicar_key = "quarantine/2026/12/liveeicar01"
    store.put_stream(clean_key, io.BytesIO(b"clean text evidence"))
    store.put_stream(eicar_key, io.BytesIO(_EICAR_BYTES))

    scanner = ClamAVScanner(host="127.0.0.1", port=3310)
    clean_res = scanner.scan_storage_object(store, clean_key)
    eicar_res = scanner.scan_storage_object(store, eicar_key)

    assert clean_res.verdict == ScanVerdict.CLEAN
    assert eicar_res.verdict == ScanVerdict.INFECTED
    assert eicar_res.signature


async def test_document_scan_status_and_retry_ownership_authorization(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce ADMIN-or-uploader ownership on scan-status and scan-retry without side effects."""
    ctrl = await _seed_control(db_session)

    owner_headers = await _issue_auth(
        db_session,
        monkeypatch,
        subject="owner-user-sub",
        email="owner.user@example.com",
        role="USER",
    )
    other_user_headers = await _issue_auth(
        db_session,
        monkeypatch,
        subject="other-user-sub",
        email="other.user@example.com",
        role="USER",
    )
    admin_headers = await _issue_auth(
        db_session,
        monkeypatch,
        subject="admin-reviewer-sub",
        email="admin.reviewer@example.com",
        role="ADMIN",
    )

    async with _async_client() as ac:
        upload_resp = await ac.post(
            "/evidence/upload",
            headers=owner_headers,
            data={"control_id": str(ctrl.id)},
            files={"file": ("owner_doc.pdf", _make_pdf(b"Owner private proof"), "application/pdf")},
        )
        assert upload_resp.status_code == 201
        doc_id = upload_resp.json()["document_id"]
        sha256_hash = upload_resp.json()["sha256_hash"]

        # Move doc to retry-eligible SCAN_ERROR with terminal FAILED prior job
        await db_session.rollback()
        doc = await db_session.get(EvidenceDocument, doc_id)
        initial_job = (
            await db_session.execute(select(ScanJob).where(ScanJob.document_id == doc_id))
        ).scalar_one()
        assert doc is not None
        initial_job_id = initial_job.id
        doc.lifecycle_status = "SCAN_ERROR"
        doc.scan_outcome = "ERROR"
        initial_job.status = "FAILED"
        initial_job.attempt_count = initial_job.max_attempts
        await db_session.commit()

        async def _snapshot_counts() -> tuple[int, int, int]:
            jobs = int((await db_session.execute(select(func.count(ScanJob.id)))).scalar_one())
            ledger_rows = int(
                (await db_session.execute(select(func.count(LedgerEntryRecord.seq)))).scalar_one()
            )
            outbox_rows = int(
                (await db_session.execute(select(func.count(LedgerOutbox.id)))).scalar_one()
            )
            return jobs, ledger_rows, outbox_rows

        baseline_counts = await _snapshot_counts()

        # 1. GET scan-status matrix
        unauth_status = await ac.get(f"/evidence/documents/{doc_id}/scan-status")
        assert unauth_status.status_code == 401
        assert sha256_hash not in unauth_status.text
        assert "SCAN_ERROR" not in unauth_status.text

        spoofed_headers = {
            **other_user_headers,
            "X-User-Subject": "owner-user-sub",
            "X-User-Role": "ADMIN",
        }
        other_status = await ac.get(
            f"/evidence/documents/{doc_id}/scan-status",
            headers=spoofed_headers,
        )
        assert other_status.status_code == 403
        assert sha256_hash not in other_status.text
        assert "SCAN_ERROR" not in other_status.text

        own_status = await ac.get(
            f"/evidence/documents/{doc_id}/scan-status",
            headers=owner_headers,
        )
        assert own_status.status_code == 200
        assert own_status.json()["document_id"] == doc_id
        assert own_status.json()["sha256_hash"] == sha256_hash

        admin_status = await ac.get(
            f"/evidence/documents/{doc_id}/scan-status",
            headers=admin_headers,
        )
        assert admin_status.status_code == 200
        assert admin_status.json()["document_id"] == doc_id

        assert await _snapshot_counts() == baseline_counts

        # 2. POST scan-retry unauthorized checks produce zero side effects
        unauth_retry = await ac.post(f"/evidence/documents/{doc_id}/scan")
        assert unauth_retry.status_code == 401
        assert sha256_hash not in unauth_retry.text
        assert await _snapshot_counts() == baseline_counts

        other_retry = await ac.post(
            f"/evidence/documents/{doc_id}/scan",
            headers=spoofed_headers,
        )
        assert other_retry.status_code == 403
        assert sha256_hash not in other_retry.text
        assert await _snapshot_counts() == baseline_counts

        db_session.expire_all()
        unchanged_doc = await db_session.get(EvidenceDocument, doc_id)
        assert unchanged_doc is not None
        assert unchanged_doc.lifecycle_status == "SCAN_ERROR"
        assert unchanged_doc.scan_outcome == "ERROR"
        assert unchanged_doc.evidence_id is None

        # 3. Owner USER can retry their own eligible document
        own_retry = await ac.post(
            f"/evidence/documents/{doc_id}/scan",
            headers=owner_headers,
        )
        assert own_retry.status_code == 202
        assert own_retry.json()["job_status"] == "QUEUED"
        own_job_id = own_retry.json()["job_id"]
        assert own_job_id != initial_job_id

        # Reset second job to terminal FAILED so ADMIN cross-user retry creates a new job
        await db_session.rollback()
        second_job = await db_session.get(ScanJob, own_job_id)
        assert second_job is not None
        second_job.status = "FAILED"
        second_job.attempt_count = second_job.max_attempts
        await db_session.commit()

        # 4. ADMIN can retry another USER's eligible document
        admin_retry = await ac.post(
            f"/evidence/documents/{doc_id}/scan",
            headers=admin_headers,
        )
        assert admin_retry.status_code == 202
        assert admin_retry.json()["job_status"] == "QUEUED"
        assert admin_retry.json()["job_id"] != own_job_id
