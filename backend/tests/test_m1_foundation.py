"""M1 tests for EvidenceDocument, UserRole, Admin bootstrap, R2, and PostgreSQL compatibility."""

import pytest
from sqlalchemy import text
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.schema import CreateTable

from app.core.config import Settings, settings
from app.core.database import build_async_engine_config
from app.models import (
    Control,
    Evidence,
    EvidenceDocument,
    Framework,
    UserRole,
)
from app.services.role_service import (
    ROLE_ADMIN,
    ROLE_USER,
    ensure_user_role,
    get_user_role,
    normalize_role,
    resolve_bootstrap_role,
)


async def _seed_control_and_evidence(
    db_session: AsyncSession,
) -> tuple[Framework, Control, Evidence]:
    """Create minimal Framework, Control, and Evidence rows for M1 tests."""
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
    await db_session.flush()

    ev = Evidence(
        source="manual_upload:pending",
        control_id=ctrl.id,
        spec_kind="document",
        status="missing",
        content_hash="",
        detail="Document evidence requires manual upload.",
        run_id="run-m1-001",
    )
    db_session.add(ev)
    await db_session.commit()
    await db_session.refresh(fw)
    await db_session.refresh(ctrl)
    await db_session.refresh(ev)
    return fw, ctrl, ev


async def test_evidence_document_creation_and_relationships(
    db_session: AsyncSession,
) -> None:
    """Create EvidenceDocument with full metadata and verify relationships."""
    fw, ctrl, ev = await _seed_control_and_evidence(db_session)

    doc = EvidenceDocument(
        storage_key="2026/12/a1b2c3d4e5f6",
        storage_backend="local",
        original_filename="cloud-security-attestation.pdf",
        mime_type="application/pdf",
        file_size_bytes=4096,
        sha256_hash="a" * 64,
        uploaded_by_subject="google-sub-123",
        uploaded_by_email="auditor@example.com",
        lifecycle_status="VALIDATED",
        framework_id=fw.id,
        control_id=ctrl.id,
        run_id="run-m1-001",
        evidence_id=ev.id,
        metadata_json={"scanner": "pending"},
    )
    db_session.add(doc)
    await db_session.commit()
    await db_session.refresh(doc)

    assert doc.id > 0
    assert doc.storage_key == "2026/12/a1b2c3d4e5f6"
    assert doc.lifecycle_status == "VALIDATED"
    assert doc.rejection_reason == ""
    assert doc.framework.code == "ISO27001"
    assert doc.control.code == "A.5.23"
    assert doc.evidence is not None
    assert doc.evidence.id == ev.id
    assert doc.metadata_json == {"scanner": "pending"}


async def test_evidence_document_constraints_and_defaults(
    db_session: AsyncSession,
) -> None:
    """Verify EvidenceDocument defaults, unique storage_key, and field checks."""
    fw, ctrl, _ = await _seed_control_and_evidence(db_session)
    fw_id = fw.id
    ctrl_id = ctrl.id

    doc1 = EvidenceDocument(
        storage_key="unique-key-1",
        original_filename="policy.pdf",
        mime_type="application/pdf",
        file_size_bytes=512,
        sha256_hash="b" * 64,
        uploaded_by_subject="sub-1",
        uploaded_by_email="u1@example.com",
        framework_id=fw_id,
        control_id=ctrl_id,
    )
    db_session.add(doc1)
    await db_session.commit()
    await db_session.refresh(doc1)
    assert doc1.lifecycle_status == "UPLOADED"
    assert doc1.storage_backend == "local"

    # Unique storage_key enforced
    doc_dup = EvidenceDocument(
        storage_key="unique-key-1",
        original_filename="policy2.pdf",
        mime_type="application/pdf",
        file_size_bytes=512,
        sha256_hash="c" * 64,
        uploaded_by_subject="sub-2",
        uploaded_by_email="u2@example.com",
        framework_id=fw_id,
        control_id=ctrl_id,
    )
    db_session.add(doc_dup)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    with pytest.raises(ValueError, match="lifecycle_status"):
        EvidenceDocument(
            storage_key="unique-key-2",
            original_filename="x.pdf",
            mime_type="application/pdf",
            file_size_bytes=10,
            sha256_hash="d" * 64,
            uploaded_by_subject="sub-1",
            uploaded_by_email="u1@example.com",
            lifecycle_status="BOGUS_STATE",
            framework_id=fw_id,
            control_id=ctrl_id,
        )

    with pytest.raises(ValueError, match="storage_backend"):
        EvidenceDocument(
            storage_key="unique-key-3",
            original_filename="x.pdf",
            mime_type="application/pdf",
            file_size_bytes=10,
            sha256_hash="d" * 64,
            uploaded_by_subject="sub-1",
            uploaded_by_email="u1@example.com",
            storage_backend="public_bucket",
            framework_id=fw_id,
            control_id=ctrl_id,
        )


async def test_user_role_model_defaults_and_constraints(
    db_session: AsyncSession,
) -> None:
    """Verify UserRole defaults to USER, uniqueness by subject, and role CHECK constraint."""
    user_role = UserRole(subject="google-sub-default")
    db_session.add(user_role)
    await db_session.commit()
    await db_session.refresh(user_role)

    assert user_role.role == "USER"
    assert user_role.assigned_by == "system:default"
    assert user_role.created_at is not None
    assert user_role.updated_at is not None

    admin_role = UserRole(
        subject="google-sub-admin",
        role="ADMIN",
        assigned_by="system:bootstrap",
    )
    db_session.add(admin_role)
    await db_session.commit()

    # Duplicate subject rejected
    db_session.add(UserRole(subject="google-sub-default", role="ADMIN"))
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()

    # ORM-level validation rejects arbitrary role names
    with pytest.raises(ValueError, match="Invalid role"):
        UserRole(subject="bad-sub", role="SUPERADMIN")

    # DB CHECK constraint enforces ADMIN/USER even on raw SQL insert
    with pytest.raises(IntegrityError):
        await db_session.execute(
            text(
                "INSERT INTO user_roles (subject, role, created_at, updated_at, assigned_by) "
                "VALUES ('raw-sub', 'OWNER', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 'raw')"
            )
        )
    await db_session.rollback()

    assert normalize_role("admin") == ROLE_ADMIN
    assert normalize_role(" user ") == ROLE_USER
    with pytest.raises(ValueError):
        normalize_role("moderator")


async def test_admin_bootstrap_and_role_service(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """First verified bootstrap email promotes to ADMIN; all others default to USER."""
    monkeypatch.setattr(settings, "admin_bootstrap_email", "founder@example.com")

    # Unknown subject returns USER
    assert await get_user_role(db_session, "unknown-sub") == ROLE_USER

    # Unverified email claim cannot trigger Admin bootstrap
    assert (
        resolve_bootstrap_role("founder@example.com", email_verified=False)
        == ROLE_USER
    )
    unverified = await ensure_user_role(
        db_session,
        subject="sub-unverified",
        verified_email="founder@example.com",
        email_verified=False,
    )
    assert unverified.role == ROLE_USER
    assert unverified.assigned_by == "system:default"

    # Verified bootstrap email promotes first Admin
    admin = await ensure_user_role(
        db_session,
        subject="sub-founder",
        verified_email="Founder@Example.com",
        email_verified=True,
    )
    assert admin.role == ROLE_ADMIN
    assert admin.assigned_by == "system:bootstrap"
    assert await get_user_role(db_session, "sub-founder") == ROLE_ADMIN

    # Subsequent ordinary user defaults to USER
    ordinary = await ensure_user_role(
        db_session,
        subject="sub-member",
        verified_email="member@example.com",
        email_verified=True,
    )
    assert ordinary.role == ROLE_USER

    # Second distinct subject cannot become bootstrap admin once an admin exists
    second_attempt = await ensure_user_role(
        db_session,
        subject="sub-second-founder",
        verified_email="founder@example.com",
        email_verified=True,
    )
    assert second_attempt.role == ROLE_USER
    assert second_attempt.assigned_by == "system:default"


def test_postgresql_and_sqlite_engine_config() -> None:
    """Verify SQLite preservation and Supabase PostgreSQL URL normalization."""
    sqlite_url, sqlite_kwargs = build_async_engine_config(
        "sqlite+aiosqlite:///./data/auditpulse.db"
    )
    assert sqlite_url == "sqlite+aiosqlite:///./data/auditpulse.db"
    assert sqlite_kwargs == {"connect_args": {"timeout": 30}}

    pg_url, pg_kwargs = build_async_engine_config(
        "postgres://postgres:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?sslmode=require"
    )
    assert pg_url == (
        "postgresql+asyncpg://postgres:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
    )
    assert pg_kwargs["pool_pre_ping"] is True
    assert pg_kwargs["connect_args"]["ssl"] == "require"
    assert pg_kwargs["connect_args"]["statement_cache_size"] == 0

    # Compile new tables cleanly against PostgreSQL dialect DDL
    pg_dialect = postgresql.dialect()
    doc_ddl = str(CreateTable(EvidenceDocument.__table__).compile(dialect=pg_dialect))
    role_ddl = str(CreateTable(UserRole.__table__).compile(dialect=pg_dialect))
    assert "CREATE TABLE evidence_documents" in doc_ddl
    assert "CREATE TABLE user_roles" in role_ddl


def test_supabase_ssl_and_pooler_engine_config() -> None:
    """Verify Supabase direct/pooler SSL detection, explicit SSL, and SQLite invariance."""
    # 1. SQLite remains unchanged
    sqlite_url, sqlite_kwargs = build_async_engine_config(
        "sqlite+aiosqlite:///./data/auditpulse.db"
    )
    assert sqlite_url == "sqlite+aiosqlite:///./data/auditpulse.db"
    assert sqlite_kwargs == {"connect_args": {"timeout": 30}}

    # 2. Supabase direct hostname (.supabase.co) without SSL query param
    direct_url, direct_kwargs = build_async_engine_config(
        "postgresql://postgres:pw@db.example.supabase.co:5432/postgres"
    )
    assert direct_url == "postgresql+asyncpg://postgres:pw@db.example.supabase.co:5432/postgres"
    assert direct_kwargs["connect_args"] == {"ssl": "require"}

    # 3. Supabase Session Pooler (port 5432, .pooler.supabase.com) without SSL query param
    session_url, session_kwargs = build_async_engine_config(
        "postgres://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    assert (
        session_url
        == "postgresql+asyncpg://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    assert session_kwargs["pool_pre_ping"] is True
    assert session_kwargs["connect_args"] == {"ssl": "require"}
    assert "statement_cache_size" not in session_kwargs["connect_args"]

    # 4. Supabase Transaction Pooler (port 6543) without SSL query param keeps statement_cache_size=0
    tx_url, tx_kwargs = build_async_engine_config(
        "postgresql://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
    )
    assert (
        tx_url
        == "postgresql+asyncpg://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:6543/postgres"
    )
    assert tx_kwargs["connect_args"] == {"ssl": "require", "statement_cache_size": 0}

    # 5. Explicit SSL query parameters are honored and stripped from normalized URL
    explicit_req_url, explicit_req_kwargs = build_async_engine_config(
        "postgresql://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=verify-full"
    )
    assert (
        explicit_req_url
        == "postgresql+asyncpg://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    assert explicit_req_kwargs["connect_args"] == {"ssl": "require"}

    explicit_ssl_true_url, explicit_ssl_true_kwargs = build_async_engine_config(
        "postgresql://postgres:pw@db.example.internal:5432/auditpulse?ssl=true"
    )
    assert explicit_ssl_true_url == "postgresql+asyncpg://postgres:pw@db.example.internal:5432/auditpulse"
    assert explicit_ssl_true_kwargs["connect_args"] == {"ssl": "require"}

    explicit_disable_url, explicit_disable_kwargs = build_async_engine_config(
        "postgresql://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=disable"
    )
    assert (
        explicit_disable_url
        == "postgresql+asyncpg://postgres.projref:pw@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"
    )
    assert "connect_args" not in explicit_disable_kwargs

    # 6. Non-Supabase host without SSL query param does not auto-enable SSL
    local_pg_url, local_pg_kwargs = build_async_engine_config(
        "postgresql://postgres:pw@localhost:5432/auditpulse"
    )
    assert local_pg_url == "postgresql+asyncpg://postgres:pw@localhost:5432/auditpulse"
    assert "connect_args" not in local_pg_kwargs


def test_r2_and_postgres_settings_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify R2/PostgreSQL/Admin Settings parsing, redaction, and safe missing handling."""
    for key in (
        "AUDITPULSE_ENVIRONMENT",
        "AUDITPULSE_DATABASE_URL",
        "AUDITPULSE_STORAGE_BACKEND",
        "AUDITPULSE_R2_ENDPOINT",
        "AUDITPULSE_R2_BUCKET_NAME",
        "AUDITPULSE_R2_ACCESS_KEY_ID",
        "AUDITPULSE_R2_SECRET_ACCESS_KEY",
        "AUDITPULSE_R2_REGION",
        "AUDITPULSE_ADMIN_BOOTSTRAP_EMAIL",
    ):
        monkeypatch.delenv(key, raising=False)

    # Missing R2 credentials handled safely with local default
    default_cfg = Settings(_env_file=None)
    assert default_cfg.storage_backend == "local"
    assert default_cfg.is_r2_configured is False

    # Production with storage_backend='r2' fails closed if credentials missing
    with pytest.raises(ValueError, match="Cloudflare R2 credentials"):
        Settings(
            _env_file=None,
            environment="production",
            storage_backend="r2",
        )

    # Complete production R2 + Supabase PostgreSQL + Admin bootstrap loads safely
    prod_cfg = Settings(
        _env_file=None,
        environment="production",
        database_url="postgresql+asyncpg://postgres:pw@db.example.supabase.co:5432/postgres?sslmode=require",
        storage_backend="r2",
        r2_endpoint="https://acct123.r2.cloudflarestorage.com/",
        r2_bucket_name="auditpulse-evidence-private",
        r2_access_key_id="synthetic-r2-access-key",
        r2_secret_access_key="synthetic-r2-secret-key",
        r2_region="auto",
        admin_bootstrap_email="  Admin@Example.com ",
    )
    assert prod_cfg.is_r2_configured is True
    assert prod_cfg.r2_endpoint == "https://acct123.r2.cloudflarestorage.com"
    assert prod_cfg.admin_bootstrap_email == "admin@example.com"

    # Secrets are excluded from repr()
    cfg_repr = repr(prod_cfg)
    assert "synthetic-r2-access-key" not in cfg_repr
    assert "synthetic-r2-secret-key" not in cfg_repr
    assert "admin@example.com" not in cfg_repr

    # Embedded credentials in R2 endpoint rejected
    with pytest.raises(ValueError, match="embedded credentials"):
        Settings(
            _env_file=None,
            r2_endpoint="https://key:secret@acct.r2.cloudflarestorage.com",
        )

    # Unsupported database scheme rejected
    with pytest.raises(ValueError, match="database_url"):
        Settings(_env_file=None, database_url="mysql://user:pw@localhost/db")


def test_supabase_storage_settings_and_postgres_backend_constraint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify Supabase Storage settings, DDL constraint, and idempotent PG migration."""
    from contextlib import contextmanager
    from app.core.database import ensure_postgres_storage_backend_constraint

    for key in (
        "AUDITPULSE_ENVIRONMENT",
        "AUDITPULSE_STORAGE_BACKEND",
        "AUDITPULSE_SUPABASE_STORAGE_ENDPOINT",
        "AUDITPULSE_SUPABASE_STORAGE_BUCKET_NAME",
        "AUDITPULSE_SUPABASE_STORAGE_REGION",
        "AUDITPULSE_SUPABASE_STORAGE_ACCESS_KEY_ID",
        "AUDITPULSE_SUPABASE_STORAGE_SECRET_ACCESS_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    # Reject 'auto' region for Supabase Storage
    with pytest.raises(ValueError, match="explicit Supabase project region"):
        Settings(_env_file=None, supabase_storage_region="auto")

    # Reject embedded credentials in Supabase Storage endpoint
    with pytest.raises(ValueError, match="embedded credentials"):
        Settings(
            _env_file=None,
            supabase_storage_endpoint="https://key:secret@proj.storage.supabase.co/storage/v1/s3",
        )

    # Production with storage_backend='supabase' fails closed when credentials missing
    with pytest.raises(ValueError, match="Supabase Storage credentials"):
        Settings(
            _env_file=None,
            environment="production",
            storage_backend="supabase",
        )

    # Complete Supabase Storage production settings load cleanly and hide secrets
    supa_cfg = Settings(
        _env_file=None,
        environment="production",
        storage_backend="supabase",
        supabase_storage_endpoint="https://projref.storage.supabase.co/storage/v1/s3/",
        supabase_storage_bucket_name="auditpulse-evidence-private",
        supabase_storage_region="ap-south-1",
        supabase_storage_access_key_id="supa-access-key-secret",
        supabase_storage_secret_access_key="supa-secret-key-secret",
    )
    assert supa_cfg.is_supabase_storage_configured is True
    assert (
        supa_cfg.supabase_storage_endpoint
        == "https://projref.storage.supabase.co/storage/v1/s3"
    )
    cfg_repr = repr(supa_cfg)
    assert "supa-access-key-secret" not in cfg_repr
    assert "supa-secret-key-secret" not in cfg_repr

    # ORM PostgreSQL DDL includes 'supabase' in ck_evidence_documents_backend
    pg_ddl = str(
        CreateTable(EvidenceDocument.__table__).compile(dialect=postgresql.dialect())
    )
    assert "ck_evidence_documents_backend" in pg_ddl
    assert "'local'" in pg_ddl and "'r2'" in pg_ddl and "'supabase'" in pg_ddl

    # Isolated migration helper test on simulated PostgreSQL dialect connection
    class _FakeScalarResult:
        def __init__(self, value: object) -> None:
            self._value = value

        def first(self) -> tuple[object] | None:
            return (self._value,) if self._value is not None else None

    class _FakePGDialect:
        name = "postgresql"

    class _FakePGConnection:
        def __init__(self, existing_def: str | None) -> None:
            self.dialect = _FakePGDialect()
            self.existing_def = existing_def
            self.executed: list[str] = []

        @contextmanager
        def begin_nested(self):
            yield

        def execute(self, stmt: object) -> _FakeScalarResult:
            sql = str(stmt)
            self.executed.append(sql)
            if "pg_get_constraintdef" in sql:
                return _FakeScalarResult(self.existing_def)
            return _FakeScalarResult(None)

    # Legacy ('local', 'r2') constraint triggers idempotent ALTER TABLE upgrade
    legacy_conn = _FakePGConnection("CHECK ((storage_backend = ANY (ARRAY['local'::text, 'r2'::text])))")
    ensure_postgres_storage_backend_constraint(legacy_conn)  # type: ignore[arg-type]
    assert any("DROP CONSTRAINT IF EXISTS ck_evidence_documents_backend" in s for s in legacy_conn.executed)
    assert any(
        "ADD CONSTRAINT ck_evidence_documents_backend CHECK (storage_backend IN ('local', 'r2', 'supabase'))"
        in s
        for s in legacy_conn.executed
    )

    # Already-upgraded constraint is an exact no-op (no DDL emitted)
    upgraded_conn = _FakePGConnection(
        "CHECK ((storage_backend = ANY (ARRAY['local'::text, 'r2'::text, 'supabase'::text])))"
    )
    ensure_postgres_storage_backend_constraint(upgraded_conn)  # type: ignore[arg-type]
    assert len(upgraded_conn.executed) == 1
    assert "pg_get_constraintdef" in upgraded_conn.executed[0]
