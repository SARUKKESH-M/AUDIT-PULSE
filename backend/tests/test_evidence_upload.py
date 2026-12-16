"""Comprehensive M2 tests for secure document upload, validation, storage, duplicates, and ledger."""

import asyncio
from datetime import datetime, timedelta, timezone
import hashlib
import io
from pathlib import Path
import zipfile

from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ledger as ledger_module
from app.core.config import settings
from app.models import Control, Evidence, EvidenceDocument, Framework, UserRole
from app.services import auth_service
from app.services.evidence_upload import (
    MAX_UPLOAD_BYTES,
    upload_ip_rate_limiter,
    upload_user_rate_limiter,
)
from app.services.storage import LocalStorageBackend, R2StorageBackend


def _make_valid_docx(extra_entries: dict[str, bytes] | None = None) -> bytes:
    """Build a minimal valid OOXML .docx archive in memory."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Override PartName="/word/document.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>Cloud Policy Attestation</w:t></w:r></w:p></w:body>"
            "</w:document>",
        )
        if extra_entries:
            for name, payload in extra_entries.items():
                zf.writestr(name, payload)
    return buf.getvalue()


def _make_valid_pdf(total_size: int | None = None) -> bytes:
    """Build valid PDF bytes, optionally padded cleanly to exact byte length."""
    base = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"
    trailer = b"\n%%EOF\n"
    if total_size is None or total_size <= len(base) + len(trailer):
        return base + trailer
    pad_len = total_size - len(base) - len(trailer)
    return base + (b"%" + b"A" * (pad_len - 1)) + trailer


@pytest.fixture(autouse=True)
def _isolate_upload_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> LocalStorageBackend:
    """Reset upload rate limiters and isolate storage root into tmp_path per test."""
    upload_user_rate_limiter.reset()
    upload_ip_rate_limiter.reset()
    local_backend = LocalStorageBackend(tmp_path / "evidence_storage")
    monkeypatch.setattr(
        "app.services.evidence_upload.get_document_storage",
        lambda: local_backend,
    )
    monkeypatch.setattr(settings, "storage_backend", "local")
    return local_backend


async def _seed_controls(db_session: AsyncSession) -> tuple[Control, Control]:
    """Create a framework with one 'document' control and one 'github_file' control."""
    fw = Framework(code="ISO27001", name="ISO/IEC 27001:2022", version="2022")
    db_session.add(fw)
    await db_session.flush()

    doc_ctrl = Control(
        framework_id=fw.id,
        code="A.5.23",
        title="Cloud services security",
        evidence_kind="document",
    )
    git_ctrl = Control(
        framework_id=fw.id,
        code="A.5.1",
        title="Policies for information security",
        evidence_kind="github_file",
    )
    db_session.add_all([doc_ctrl, git_ctrl])
    await db_session.commit()
    await db_session.refresh(doc_ctrl)
    await db_session.refresh(git_ctrl)
    return doc_ctrl, git_ctrl


async def _issue_auth_headers(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    *,
    subject: str = "google-user-1",
    email: str = "user1@example.com",
    role: str | None = None,
    prod_mode: bool = True,
) -> dict[str, str]:
    """Issue a real HMAC-signed application session header matching prod auth."""
    if prod_mode:
        monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(
        settings,
        "google_client_id",
        "test-google-client.apps.googleusercontent.com",
    )
    monkeypatch.setattr(
        settings,
        "session_secret",
        "synthetic-32-plus-byte-session-secret-m2",
    )
    if role is not None:
        db_session.add(
            UserRole(subject=subject, role=role, assigned_by="test:setup")
        )
        await db_session.commit()

    token, _ = await auth_service.create_user_session(
        db_session,
        auth_service.GoogleIdentity(
            subject=subject,
            email=email,
            name="Test Uploader",
            picture="",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
        ),
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize(
    ("filename", "content_type", "payload", "expected_mime"),
    [
        ("policy.pdf", "application/pdf", _make_valid_pdf(), "application/pdf"),
        (
            "attestation.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            _make_valid_docx(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        ("notes.txt", "text/plain", b"Cloud assessment control summary.", "text/plain"),
        ("readme.md", "text/markdown", b"# Cloud Assessment\nVerified scope.", "text/markdown"),
        ("controls.csv", "text/csv", b"control,status\nA.5.23,review\n", "text/csv"),
        ("audit.json", "application/json", b'{"provider":"aws","soc2":true}', "application/json"),
        ("diagram.png", "image/png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "image/png"),
        ("scan.jpg", "image/jpeg", b"\xff\xd8\xff\xe0\x00\x10JFIF", "image/jpeg"),
        ("scan2.jpeg", "image/jpeg", b"\xff\xd8\xff\xe1\x00\x10Exif", "image/jpeg"),
    ],
)
async def test_valid_document_uploads_across_all_formats(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    _isolate_upload_env: LocalStorageBackend,
    filename: str,
    content_type: str,
    payload: bytes,
    expected_mime: str,
) -> None:
    """Every allowlisted document format validates cleanly, quarantines, and ledgers."""
    doc_ctrl, _ = await _seed_controls(db_session)
    doc_ctrl_id = doc_ctrl.id
    headers = await _issue_auth_headers(db_session, monkeypatch)
    client = TestClient(app_import())

    resp = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl.id), "run_id": "run-m2-valid"},
        files={"file": (filename, io.BytesIO(payload), content_type)},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()

    expected_sha = hashlib.sha256(payload).hexdigest()
    assert body["original_filename"] == filename
    assert body["mime_type"] == expected_mime
    assert body["file_size_bytes"] == len(payload)
    assert body["sha256_hash"] == expected_sha
    assert body["lifecycle_status"] == "AWAITING_SCAN"
    assert body["duplicate_detected"] is False
    assert body["control_code"] == "A.5.23"
    assert body["framework_code"] == "ISO27001"
    assert body["run_id"] == "run-m2-valid"
    assert "storage_key" not in body

    # Quarantine storage contains the opaque object; no Evidence row created as 'present'
    doc_row = (
        await db_session.execute(
            select(EvidenceDocument).where(EvidenceDocument.id == body["document_id"])
        )
    ).scalar_one()
    assert doc_row.storage_key.startswith("quarantine/")
    assert filename not in doc_row.storage_key
    assert _isolate_upload_env.object_exists(doc_row.storage_key)

    ev_rows = (await db_session.execute(select(Evidence))).scalars().all()
    assert len(ev_rows) == 0


def app_import():
    from app.main import app

    return app


@pytest.mark.parametrize(
    ("filename", "content_type", "payload"),
    [
        ("xss.html", "text/html", b"<html><script>alert(1)</script></html>"),
        ("vector.svg", "image/svg+xml", b'<svg onload="alert(1)"></svg>'),
        ("dropper.exe", "application/octet-stream", b"MZ\x90\x00\x03\x00\x00\x00"),
        ("script.js", "application/javascript", b"console.log('pwn')"),
        ("shell.sh", "text/x-shellscript", b"#!/bin/sh\nid\n"),
        ("spoofed_html.pdf", "text/html", b"%PDF-1.4\n%%EOF"),
        ("wrong_mime.pdf", "image/png", b"%PDF-1.4\n%%EOF"),
        ("fake.pdf", "application/pdf", b"Not actually a PDF document"),
        ("fake.png", "image/png", b"Plain text pretending to be PNG"),
        ("fake.jpg", "image/jpeg", b"GIF89a;not a jpeg"),
        ("broken.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK\x03\x04corrupt"),
        ("bad_json.json", "application/json", b'{"unterminated": [1, 2'),
        ("binary.txt", "text/plain", b"\xff\xfe\x00\x01invalid-utf8"),
        ("nullbytes.md", "text/markdown", b"# heading\x00payload"),
    ],
)
async def test_invalid_and_spoofed_files_rejected_without_artifacts(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    _isolate_upload_env: LocalStorageBackend,
    filename: str,
    content_type: str,
    payload: bytes,
) -> None:
    """Disallowed extensions, spoofed MIME, bad signatures, and corrupt files are rejected."""
    doc_ctrl, _ = await _seed_controls(db_session)
    doc_ctrl_id = doc_ctrl.id
    headers = await _issue_auth_headers(db_session, monkeypatch)
    client = TestClient(app_import())

    resp = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl.id)},
        files={"file": (filename, io.BytesIO(payload), content_type)},
    )
    assert resp.status_code == 415, resp.text
    assert (await db_session.execute(select(EvidenceDocument))).scalars().all() == []
    assert list(_isolate_upload_env.root_dir.rglob("*")) == []


async def test_docx_missing_word_xml_and_xxe_rejected(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """DOCX archives missing word/document.xml or containing XXE DOCTYPE fail validation."""
    doc_ctrl, _ = await _seed_controls(db_session)
    doc_ctrl_id = doc_ctrl.id
    headers = await _issue_auth_headers(db_session, monkeypatch)
    client = TestClient(app_import())

    # ZIP without word/document.xml
    incomplete_buf = io.BytesIO()
    with zipfile.ZipFile(incomplete_buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
    r1 = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl.id)},
        files={
            "file": (
                "incomplete.docx",
                io.BytesIO(incomplete_buf.getvalue()),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert r1.status_code == 415

    # DOCX with DOCTYPE/ENTITY inside XML
    xxe_buf = io.BytesIO()
    with zipfile.ZipFile(xxe_buf, "w") as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><Types/>',
        )
        zf.writestr("word/document.xml", "<document/>")
    r2 = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl.id)},
        files={
            "file": (
                "xxe.docx",
                io.BytesIO(xxe_buf.getvalue()),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert r2.status_code == 415


async def test_upload_size_boundaries_and_content_length_bypass(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exactly 10 MiB succeeds; >10 MiB fails 413 even when Content-Length lies."""
    doc_ctrl, _ = await _seed_controls(db_session)
    doc_ctrl_id = doc_ctrl.id
    headers = await _issue_auth_headers(db_session, monkeypatch)
    client = TestClient(app_import())

    exact_10mib = _make_valid_pdf(MAX_UPLOAD_BYTES)
    assert len(exact_10mib) == MAX_UPLOAD_BYTES
    ok_resp = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl.id)},
        files={"file": ("exact10.pdf", io.BytesIO(exact_10mib), "application/pdf")},
    )
    assert ok_resp.status_code == 201, ok_resp.text
    assert ok_resp.json()["file_size_bytes"] == MAX_UPLOAD_BYTES

    over_10mib = _make_valid_pdf(MAX_UPLOAD_BYTES + 1)
    assert len(over_10mib) == MAX_UPLOAD_BYTES + 1
    big_resp = client.post(
        "/evidence/upload",
        headers={**headers, "X-Claimed-Length": "10"},
        data={"control_id": str(doc_ctrl.id)},
        files={"file": ("over10.pdf", io.BytesIO(over_10mib), "application/pdf")},
    )
    assert big_resp.status_code == 413


async def test_security_auth_roles_traversal_rate_limit_and_no_download_route(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enforce auth, USER/ADMIN roles, control kind, identity spoofing block, traversal, rate limit."""
    doc_ctrl, git_ctrl = await _seed_controls(db_session)
    monkeypatch.setattr(settings, "environment", "production")
    client = TestClient(app_import())

    # 1. Unauthenticated upload -> 401
    unauth = client.post(
        "/evidence/upload",
        data={"control_id": str(doc_ctrl.id)},
        files={"file": ("policy.pdf", io.BytesIO(_make_valid_pdf()), "application/pdf")},
    )
    assert unauth.status_code == 401

    # 2. USER upload succeeds & ignores spoofed browser uploader/role fields
    user_headers = await _issue_auth_headers(
        db_session,
        monkeypatch,
        subject="real-user-sub",
        email="real.user@example.com",
        role="USER",
    )
    user_resp = client.post(
        "/evidence/upload",
        headers=user_headers,
        data={
            "control_id": str(doc_ctrl.id),
            "uploaded_by_subject": "spoofed-admin-sub",
            "uploaded_by_email": "spoofed@evil.com",
            "role": "ADMIN",
        },
        files={"file": ("policy.pdf", io.BytesIO(_make_valid_pdf()), "application/pdf")},
    )
    assert user_resp.status_code == 201
    user_doc = (
        await db_session.execute(
            select(EvidenceDocument).where(
                EvidenceDocument.id == user_resp.json()["document_id"]
            )
        )
    ).scalar_one()
    assert user_doc.uploaded_by_subject == "real-user-sub"
    assert user_doc.uploaded_by_email == "real.user@example.com"

    # 3. ADMIN upload succeeds
    admin_headers = await _issue_auth_headers(
        db_session,
        monkeypatch,
        subject="real-admin-sub",
        email="real.admin@example.com",
        role="ADMIN",
    )
    admin_resp = client.post(
        "/evidence/upload",
        headers=admin_headers,
        data={"control_id": str(doc_ctrl.id)},
        files={"file": ("admin_policy.pdf", io.BytesIO(_make_valid_pdf()), "application/pdf")},
    )
    assert admin_resp.status_code == 201

    # 4. Non-document control rejected (400)
    non_doc_resp = client.post(
        "/evidence/upload",
        headers=user_headers,
        data={"control_id": str(git_ctrl.id)},
        files={"file": ("policy.pdf", io.BytesIO(_make_valid_pdf()), "application/pdf")},
    )
    assert non_doc_resp.status_code == 400

    # 5. Filename traversal rejected (400)
    for bad_name in ("../../evil.pdf", "..\\..\\secret.pdf"):
        trav = client.post(
            "/evidence/upload",
            headers=user_headers,
            data={"control_id": str(doc_ctrl.id)},
            files={"file": (bad_name, io.BytesIO(_make_valid_pdf()), "application/pdf")},
        )
        assert trav.status_code == 400

    # 6. No public or private download endpoint exists in M2
    dl_unauth = client.get("/evidence/documents/1/download")
    assert dl_unauth.status_code == 401
    dl_auth = client.get("/evidence/documents/1/download", headers=user_headers)
    assert dl_auth.status_code == 404

    # 7. Rate limit enforces 429 cleanly
    monkeypatch.setattr(upload_user_rate_limiter, "max_requests", 2)
    upload_user_rate_limiter.reset()
    for _ in range(2):
        ok = client.post(
            "/evidence/upload",
            headers=user_headers,
            data={"control_id": str(doc_ctrl.id)},
            files={"file": ("ok.txt", io.BytesIO(b"ok"), "text/plain")},
        )
        assert ok.status_code == 201
    limited = client.post(
        "/evidence/upload",
        headers=user_headers,
        data={"control_id": str(doc_ctrl.id)},
        files={"file": ("ok2.txt", io.BytesIO(b"ok2"), "text/plain")},
    )
    assert limited.status_code == 429


async def test_duplicate_detection_preserves_both_records_and_ledger(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    _isolate_upload_env: LocalStorageBackend,
) -> None:
    """Duplicate uploads warn, allow continuation, keep separate storage keys, and ledger cleanly."""
    doc_ctrl, _ = await _seed_controls(db_session)
    headers = await _issue_auth_headers(
        db_session,
        monkeypatch,
        subject="sub-dup-check",
        email="dup.auditor@example.com",
    )
    client = TestClient(app_import())
    payload = _make_valid_pdf()

    r1 = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl.id), "run_id": "run-dup-1"},
        files={"file": ("soc2-v1.pdf", io.BytesIO(payload), "application/pdf")},
    )
    assert r1.status_code == 201
    b1 = r1.json()
    assert b1["duplicate_detected"] is False
    assert b1["duplicate_warning"] is None

    r2 = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl.id), "run_id": "run-dup-1"},
        files={"file": ("soc2-v2.pdf", io.BytesIO(payload), "application/pdf")},
    )
    assert r2.status_code == 201
    b2 = r2.json()
    assert b2["duplicate_detected"] is True
    assert "Duplicate SHA-256 detected" in b2["duplicate_warning"]
    assert b2["duplicate_of"]["document_id"] == b1["document_id"]
    assert b2["document_id"] != b1["document_id"]

    rows = (
        await db_session.execute(
            select(EvidenceDocument).order_by(EvidenceDocument.id.asc())
        )
    ).scalars().all()
    assert len(rows) == 2
    assert rows[0].storage_key != rows[1].storage_key
    assert _isolate_upload_env.object_exists(rows[0].storage_key)
    assert _isolate_upload_env.object_exists(rows[1].storage_key)

    # Verify ledger entries omit sensitive fields and pass full Merkle verification
    ledger = ledger_module.get_ledger()
    ok, errors = ledger.verify()
    assert ok is True
    assert errors == []
    entries = ledger.all_entries()
    assert len(entries) == 2
    for entry in entries:
        assert entry.payload_type == "evidence_upload"
        assert entry.payload["actor_subject"] == "sub-dup-check"
        assert entry.payload["sha256_hash"] == hashlib.sha256(payload).hexdigest()
        assert "original_filename" not in entry.payload
        assert "storage_key" not in entry.payload
        assert "email" not in entry.payload
        assert "dup.auditor@example.com" not in str(entry.payload)
        assert "soc2-v1.pdf" not in str(entry.payload)


async def test_simultaneous_duplicate_uploads_succeed_without_collision(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Concurrent uploads of the same file create distinct records safely."""
    doc_ctrl, _ = await _seed_controls(db_session)
    doc_ctrl_id = doc_ctrl.id
    headers = await _issue_auth_headers(db_session, monkeypatch)
    payload = _make_valid_pdf()

    transport = httpx.ASGITransport(app=app_import())
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
        r1, r2 = await asyncio.gather(
            ac.post(
                "/evidence/upload",
                headers=headers,
                data={"control_id": str(doc_ctrl.id)},
                files={"file": ("concurrent1.pdf", payload, "application/pdf")},
            ),
            ac.post(
                "/evidence/upload",
                headers=headers,
                data={"control_id": str(doc_ctrl.id)},
                files={"file": ("concurrent2.pdf", payload, "application/pdf")},
            ),
        )
    assert r1.status_code == 201, r1.text
    assert r2.status_code == 201, r2.text
    b1, b2 = r1.json(), r2.json()
    assert b1["document_id"] != b2["document_id"]
    assert b1["sha256_hash"] == b2["sha256_hash"]


async def test_failure_cleanup_on_r2_db_and_ledger_errors_and_retry(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
    _isolate_upload_env: LocalStorageBackend,
) -> None:
    """Failures in R2 storage, DB, or ledger clean up partial files and allow clean retry."""
    doc_ctrl, _ = await _seed_controls(db_session)
    doc_ctrl_id = doc_ctrl.id
    headers = await _issue_auth_headers(db_session, monkeypatch)
    client = TestClient(app_import())
    payload = _make_valid_pdf()

    # 1. R2 storage error returns 500 with no DB row or ledger entry
    class _FailingS3Client:
        def upload_fileobj(self, *_args: object, **_kwargs: object) -> None:
            raise RuntimeError("R2 connection refused")

        def delete_object(self, **_kwargs: object) -> None:
            pass

    failing_r2 = R2StorageBackend(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        bucket_name="private-bucket",
        access_key_id="key",
        secret_access_key="secret",
        client=_FailingS3Client(),
    )
    monkeypatch.setattr(
        "app.services.evidence_upload.get_document_storage",
        lambda: failing_r2,
    )
    r2_fail = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl_id)},
        files={"file": ("r2fail.pdf", io.BytesIO(payload), "application/pdf")},
    )
    assert r2_fail.status_code == 500
    assert (await db_session.execute(select(EvidenceDocument))).scalars().all() == []
    await db_session.rollback()
    assert len(ledger_module.get_ledger()) == 0

    # 2. Ledger append failure cleans up written local storage object and rolls back DB
    monkeypatch.setattr(
        "app.services.evidence_upload.get_document_storage",
        lambda: _isolate_upload_env,
    )

    class _BrokenLedger:
        def append(self, *_args: object, **_kwargs: object) -> None:
            raise OSError("disk full")

        def verify(self) -> tuple[bool, list[object]]:
            return True, []

    monkeypatch.setattr(
        "app.services.evidence_upload.get_ledger",
        lambda: _BrokenLedger(),
    )
    ledger_fail = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl_id)},
        files={"file": ("ledgerfail.pdf", io.BytesIO(payload), "application/pdf")},
    )
    assert ledger_fail.status_code == 500
    assert (await db_session.execute(select(EvidenceDocument))).scalars().all() == []
    await db_session.rollback()
    assert list(_isolate_upload_env.root_dir.rglob("*")) == [] or all(
        p.is_dir() for p in _isolate_upload_env.root_dir.rglob("*")
    )

    # 3. DB commit failure after ledger append cleans up storage & records compensating event
    monkeypatch.setattr(
        "app.services.evidence_upload.get_ledger",
        lambda: ledger_module.get_ledger(),
    )
    orig_commit = AsyncSession.commit
    fail_once = {"flag": True}

    async def _flaky_commit(self: AsyncSession) -> None:
        if fail_once["flag"]:
            fail_once["flag"] = False
            raise RuntimeError("simulated DB commit drop")
        await orig_commit(self)

    monkeypatch.setattr(AsyncSession, "commit", _flaky_commit)
    db_fail = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl_id)},
        files={"file": ("dbfail.pdf", io.BytesIO(payload), "application/pdf")},
    )
    assert db_fail.status_code == 500
    assert all(p.is_dir() for p in _isolate_upload_env.root_dir.rglob("*"))
    ok, errs = ledger_module.get_ledger().verify()
    assert ok is True
    assert errs == []
    assert ledger_module.get_ledger().all_entries()[-1].payload_type == "evidence_upload_failed"

    # 4. Subsequent retry succeeds cleanly
    retry_ok = client.post(
        "/evidence/upload",
        headers=headers,
        data={"control_id": str(doc_ctrl_id)},
        files={"file": ("retry_ok.pdf", io.BytesIO(payload), "application/pdf")},
    )
    assert retry_ok.status_code == 201
    assert ledger_module.get_ledger().verify() == (True, [])
