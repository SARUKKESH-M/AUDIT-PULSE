"""Async SQLAlchemy engine, declarative base, and session management."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
import hashlib
import logging
import struct
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

from sqlalchemy import Connection, Engine, event, text
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

logger = logging.getLogger("auditpulse.database")


def build_async_engine_config(raw_url: str) -> tuple[str, dict[str, Any]]:
    """Normalize SQLite or Supabase PostgreSQL URLs and return safe engine kwargs."""
    clean = raw_url.strip()
    if clean.startswith("sqlite+aiosqlite://"):
        return clean, {"connect_args": {"timeout": 30}}

    if clean.startswith("postgres://"):
        clean = "postgresql+asyncpg://" + clean[len("postgres://") :]
    elif clean.startswith("postgresql://"):
        clean = "postgresql+asyncpg://" + clean[len("postgresql://") :]

    if not clean.startswith("postgresql+asyncpg://"):
        return clean, {}

    split = urlsplit(clean)
    query_params = parse_qs(split.query, keep_blank_values=True)
    connect_args: dict[str, Any] = {}

    ssl_values = query_params.pop("sslmode", None) or query_params.pop("ssl", None)
    if ssl_values:
        mode = ssl_values[-1].strip().lower()
        if mode in ("require", "verify-ca", "verify-full", "true"):
            connect_args["ssl"] = "require"
    elif (split.hostname or "").lower().endswith((".supabase.co", ".supabase.com")):
        connect_args["ssl"] = "require"

    pgbouncer_vals = query_params.pop("pgbouncer", None)
    if (
        (pgbouncer_vals and pgbouncer_vals[-1].strip().lower() == "true")
        or split.port == 6543
    ):
        # Supabase transaction pooler (port 6543) does not support prepared statement caching.
        connect_args["statement_cache_size"] = 0

    rebuilt_query = urlencode(
        [(k, v) for k, values in query_params.items() for v in values]
    )
    normalized_url = urlunsplit(
        (split.scheme, split.netloc, split.path, rebuilt_query, split.fragment)
    )
    engine_kwargs: dict[str, Any] = {
        "pool_pre_ping": True,
        "pool_size": 5,
        "max_overflow": 5,
    }
    if connect_args:
        engine_kwargs["connect_args"] = connect_args
    return normalized_url, engine_kwargs


_ENGINE_URL, _ENGINE_KWARGS = build_async_engine_config(settings.database_url)
engine: AsyncEngine = create_async_engine(_ENGINE_URL, echo=False, **_ENGINE_KWARGS)


@event.listens_for(engine.sync_engine, "connect")
def _configure_sqlite_connection(dbapi_conn: Any, _connection_record: Any) -> None:
    """Enforce SQLite foreign-key constraints (e.g. ON DELETE RESTRICT)."""
    if _ENGINE_URL.startswith("sqlite"):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


async_session_maker: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    """Declarative base class for all AuditPulse ORM models."""


def _ensure_sqlite_m4_constraints(sync_conn: Connection) -> None:
    """Upgrade legacy SQLite CASCADE FKs, install triggers, and add Check uniqueness."""
    fk_rows = sync_conn.execute(text("PRAGMA foreign_key_list('evidence_reviews')")).all()
    needs_rebuild = any(
        str(row[2]) in ("evidence_documents", "evidence")
        and str(row[6]).upper() != "RESTRICT"
        for row in fk_rows
    )
    if needs_rebuild:
        sync_conn.execute(text("PRAGMA foreign_keys=OFF"))
        sync_conn.execute(
            text(
                """
                CREATE TABLE evidence_reviews__new (
                    id INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL,
                    action VARCHAR NOT NULL,
                    previous_lifecycle_status VARCHAR NOT NULL,
                    new_lifecycle_status VARCHAR NOT NULL,
                    previous_review_status VARCHAR NOT NULL,
                    new_review_status VARCHAR NOT NULL,
                    reviewer_subject VARCHAR NOT NULL,
                    review_notes VARCHAR NOT NULL,
                    rejection_reason VARCHAR NOT NULL,
                    reviewed_at DATETIME NOT NULL,
                    promoted_evidence_id INTEGER,
                    evaluation_run_id VARCHAR,
                    ledger_seq INTEGER,
                    CONSTRAINT ck_evidence_reviews_action CHECK (action IN ('ACCEPTED', 'REJECTED')),
                    FOREIGN KEY(document_id) REFERENCES evidence_documents (id) ON DELETE RESTRICT,
                    FOREIGN KEY(promoted_evidence_id) REFERENCES evidence (id) ON DELETE RESTRICT
                )
                """
            )
        )
        sync_conn.execute(
            text(
                """
                INSERT INTO evidence_reviews__new (
                    id, document_id, action, previous_lifecycle_status,
                    new_lifecycle_status, previous_review_status, new_review_status,
                    reviewer_subject, review_notes, rejection_reason, reviewed_at,
                    promoted_evidence_id, evaluation_run_id, ledger_seq
                )
                SELECT
                    id, document_id, action, previous_lifecycle_status,
                    new_lifecycle_status, previous_review_status, new_review_status,
                    reviewer_subject, review_notes, rejection_reason, reviewed_at,
                    promoted_evidence_id, evaluation_run_id, ledger_seq
                FROM evidence_reviews
                """
            )
        )
        sync_conn.execute(text("DROP TABLE evidence_reviews"))
        sync_conn.execute(
            text("ALTER TABLE evidence_reviews__new RENAME TO evidence_reviews")
        )
        sync_conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_evidence_reviews_document "
                "ON evidence_reviews (document_id)"
            )
        )
        sync_conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_evidence_reviews_reviewed_at "
                "ON evidence_reviews (reviewed_at)"
            )
        )
        sync_conn.execute(text("PRAGMA foreign_keys=ON"))

    sync_conn.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_evidence_reviews_no_delete
            BEFORE DELETE ON evidence_reviews
            BEGIN
                SELECT RAISE(ABORT, 'evidence_reviews audit records cannot be deleted');
            END
            """
        )
    )
    sync_conn.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_evidence_reviews_immutable_update
            BEFORE UPDATE ON evidence_reviews
            WHEN NOT (
                OLD.ledger_seq IS NULL
                AND NEW.ledger_seq IS NOT NULL
                AND NEW.id = OLD.id
                AND NEW.document_id = OLD.document_id
                AND NEW.action = OLD.action
                AND NEW.previous_lifecycle_status = OLD.previous_lifecycle_status
                AND NEW.new_lifecycle_status = OLD.new_lifecycle_status
                AND NEW.previous_review_status = OLD.previous_review_status
                AND NEW.new_review_status = OLD.new_review_status
                AND NEW.reviewer_subject = OLD.reviewer_subject
                AND NEW.review_notes = OLD.review_notes
                AND NEW.rejection_reason = OLD.rejection_reason
                AND NEW.reviewed_at = OLD.reviewed_at
                AND COALESCE(NEW.promoted_evidence_id, -1) = COALESCE(OLD.promoted_evidence_id, -1)
                AND COALESCE(NEW.evaluation_run_id, '') = COALESCE(OLD.evaluation_run_id, '')
            )
            BEGIN
                SELECT RAISE(ABORT, 'evidence_reviews audit records are immutable');
            END
            """
        )
    )

    sync_conn.execute(
        text(
            """
            CREATE TRIGGER IF NOT EXISTS trg_evidence_documents_no_delete_if_reviewed
            BEFORE DELETE ON evidence_documents
            WHEN EXISTS (
                SELECT 1 FROM evidence_reviews WHERE document_id = OLD.id
            )
            BEGIN
                SELECT RAISE(ABORT, 'reviewed evidence_documents records cannot be deleted');
            END
            """
        )
    )

    dups = sync_conn.execute(
        text(
            "SELECT run_id, control_id FROM checks "
            "GROUP BY run_id, control_id HAVING COUNT(*) > 1 LIMIT 1"
        )
    ).first()
    if dups is None:
        sync_conn.execute(
            text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_checks_run_control "
                "ON checks (run_id, control_id)"
            )
        )
    else:
        logger.warning(
            "Skipped creating uq_checks_run_control due to existing duplicate check rows."
        )

    has_ledger_table = sync_conn.execute(
        text(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ledger_entries' LIMIT 1"
        )
    ).first()
    if has_ledger_table is not None:
        sync_conn.execute(
            text(
                """
                CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_delete
                BEFORE DELETE ON ledger_entries
                BEGIN
                    SELECT RAISE(ABORT, 'ledger_entries records are append-only and cannot be deleted');
                END
                """
            )
        )
        sync_conn.execute(
            text(
                """
                CREATE TRIGGER IF NOT EXISTS trg_ledger_entries_no_update
                BEFORE UPDATE ON ledger_entries
                BEGIN
                    SELECT RAISE(ABORT, 'ledger_entries records are append-only and cannot be modified');
                END
                """
            )
        )


def _is_privilege_error(exc: BaseException) -> bool:
    """Return True when a DB exception stems from insufficient DDL permissions."""
    orig = getattr(exc, "orig", exc)
    pgcode = str(getattr(orig, "sqlstate", "") or getattr(orig, "pgcode", ""))
    if pgcode == "42501":
        return True
    msg = str(orig).lower()
    return any(
        needle in msg
        for needle in (
            "permission denied",
            "insufficient privilege",
            "must be owner of",
            "42501",
        )
    )


def _run_pg_ddl_safe(
    sync_conn: Connection,
    step_name: str,
    fn: Callable[[], None],
) -> bool:
    """Run a PostgreSQL DDL migration step in a savepoint; degrade cleanly on privilege errors."""
    try:
        with sync_conn.begin_nested():
            fn()
        return True
    except (ProgrammingError, SQLAlchemyError) as exc:
        if _is_privilege_error(exc):
            logger.warning(
                "Skipping PostgreSQL DDL step %s due to insufficient privileges; "
                "ORM-level protections remain active.",
                step_name,
            )
            return False
        raise


_PG_MIGRATION_LOCK_KEY = 724910384719203


def advisory_lock_id(prefix: str, key: str) -> int:
    """Derive a deterministic signed 64-bit integer for PostgreSQL advisory locks."""
    digest = hashlib.sha256(f"{prefix}:{key}".encode("utf-8")).digest()[:8]
    return int(struct.unpack(">q", digest)[0])


async def acquire_pg_xact_lock(
    session: AsyncSession,
    *,
    prefix: str,
    key: str,
) -> None:
    """Acquire a transaction-scoped PostgreSQL advisory lock on an active session."""
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": advisory_lock_id(prefix, key)},
        )


@asynccontextmanager
async def distributed_pg_advisory_lock(
    session: AsyncSession,
    *,
    prefix: str,
    key: str,
) -> AsyncIterator[None]:
    """Hold a dedicated PostgreSQL advisory-lock transaction across multi-commit workflows.

    Holding ``pg_advisory_xact_lock`` in a dedicated lock transaction keeps the lock active
    across multiple ``session.commit()`` calls and works safely under PgBouncer transaction
    pooling, releasing deterministically on normal exit, exception, or cancellation.
    """
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "postgresql":
        yield
        return

    lock_key = advisory_lock_id(prefix, key)
    if isinstance(bind, Engine):
        async with AsyncEngine(bind).begin() as lock_conn:
            await lock_conn.execute(
                text("SELECT pg_advisory_xact_lock(:lock_key)"),
                {"lock_key": lock_key},
            )
            yield
        return

    await session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": lock_key},
    )
    yield


def _ensure_postgres_m4_constraints(sync_conn: Connection) -> None:
    """Upgrade existing PostgreSQL constraints, install immutability triggers, add unique index."""
    sync_conn.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": _PG_MIGRATION_LOCK_KEY},
    )
    fk_rows = sync_conn.execute(
        text(
            """
            SELECT c.conname, a.attname, c.confdeltype::text
            FROM pg_constraint c
            JOIN pg_class t ON c.conrelid = t.oid
            JOIN pg_namespace n ON n.oid = t.relnamespace
            JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(c.conkey)
            WHERE n.nspname = current_schema()
              AND t.relname = 'evidence_reviews'
              AND c.contype = 'f'
            """
        )
    ).all()
    for conname, colname, confdeltype in fk_rows:
        if colname == "document_id" and str(confdeltype) != "r":
            safe_name = str(conname).replace('"', '""')

            def _upgrade_doc_fk() -> None:
                sync_conn.execute(
                    text(f'ALTER TABLE evidence_reviews DROP CONSTRAINT "{safe_name}"')
                )
                sync_conn.execute(
                    text(
                        "ALTER TABLE evidence_reviews "
                        "ADD CONSTRAINT fk_evidence_reviews_document_restrict "
                        "FOREIGN KEY (document_id) REFERENCES evidence_documents (id) "
                        "ON DELETE RESTRICT"
                    )
                )

            _run_pg_ddl_safe(sync_conn, "fk_evidence_reviews_document_restrict", _upgrade_doc_fk)
        elif colname == "promoted_evidence_id" and str(confdeltype) != "r":
            safe_name = str(conname).replace('"', '""')

            def _upgrade_ev_fk() -> None:
                sync_conn.execute(
                    text(f'ALTER TABLE evidence_reviews DROP CONSTRAINT "{safe_name}"')
                )
                sync_conn.execute(
                    text(
                        "ALTER TABLE evidence_reviews "
                        "ADD CONSTRAINT fk_evidence_reviews_evidence_restrict "
                        "FOREIGN KEY (promoted_evidence_id) REFERENCES evidence (id) "
                        "ON DELETE RESTRICT"
                    )
                )

            _run_pg_ddl_safe(sync_conn, "fk_evidence_reviews_evidence_restrict", _upgrade_ev_fk)

    def _install_review_triggers() -> None:
        sync_conn.execute(
            text(
                """
                CREATE OR REPLACE FUNCTION auditpulse_prevent_review_mutation()
                RETURNS TRIGGER AS $$
                BEGIN
                    IF TG_OP IN ('DELETE', 'TRUNCATE') THEN
                        RAISE EXCEPTION 'evidence_reviews audit records cannot be deleted or truncated';
                    END IF;
                    IF NOT (
                        OLD.ledger_seq IS NULL
                        AND NEW.ledger_seq IS NOT NULL
                        AND NEW.id = OLD.id
                        AND NEW.document_id = OLD.document_id
                        AND NEW.action = OLD.action
                        AND NEW.previous_lifecycle_status = OLD.previous_lifecycle_status
                        AND NEW.new_lifecycle_status = OLD.new_lifecycle_status
                        AND NEW.previous_review_status = OLD.previous_review_status
                        AND NEW.new_review_status = OLD.new_review_status
                        AND NEW.reviewer_subject = OLD.reviewer_subject
                        AND NEW.review_notes = OLD.review_notes
                        AND NEW.rejection_reason = OLD.rejection_reason
                        AND NEW.reviewed_at = OLD.reviewed_at
                        AND NEW.promoted_evidence_id IS NOT DISTINCT FROM OLD.promoted_evidence_id
                        AND NEW.evaluation_run_id IS NOT DISTINCT FROM OLD.evaluation_run_id
                    ) THEN
                        RAISE EXCEPTION 'evidence_reviews audit records are immutable';
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;
                """
            )
        )
        sync_conn.execute(
            text("DROP TRIGGER IF EXISTS trg_evidence_reviews_immutable ON evidence_reviews")
        )
        sync_conn.execute(
            text(
                """
                CREATE TRIGGER trg_evidence_reviews_immutable
                BEFORE UPDATE OR DELETE ON evidence_reviews
                FOR EACH ROW
                EXECUTE FUNCTION auditpulse_prevent_review_mutation()
                """
            )
        )
        sync_conn.execute(
            text(
                "DROP TRIGGER IF EXISTS trg_evidence_reviews_no_truncate "
                "ON evidence_reviews"
            )
        )
        sync_conn.execute(
            text(
                """
                CREATE TRIGGER trg_evidence_reviews_no_truncate
                BEFORE TRUNCATE ON evidence_reviews
                FOR EACH STATEMENT
                EXECUTE FUNCTION auditpulse_prevent_review_mutation()
                """
            )
        )
        sync_conn.execute(
            text(
                """
                CREATE OR REPLACE FUNCTION auditpulse_prevent_reviewed_doc_delete()
                RETURNS TRIGGER AS $$
                BEGIN
                    IF EXISTS (
                        SELECT 1 FROM evidence_reviews WHERE document_id = OLD.id
                    ) THEN
                        RAISE EXCEPTION 'reviewed evidence_documents records cannot be deleted';
                    END IF;
                    RETURN OLD;
                END;
                $$ LANGUAGE plpgsql;
                """
            )
        )
        sync_conn.execute(
            text(
                "DROP TRIGGER IF EXISTS trg_evidence_documents_no_delete_if_reviewed "
                "ON evidence_documents"
            )
        )
        sync_conn.execute(
            text(
                """
                CREATE TRIGGER trg_evidence_documents_no_delete_if_reviewed
                BEFORE DELETE ON evidence_documents
                FOR EACH ROW
                EXECUTE FUNCTION auditpulse_prevent_reviewed_doc_delete()
                """
            )
        )

    _run_pg_ddl_safe(sync_conn, "evidence_reviews_triggers", _install_review_triggers)

    def _install_ledger_triggers() -> None:
        sync_conn.execute(
            text(
                """
                CREATE OR REPLACE FUNCTION auditpulse_prevent_ledger_mutation()
                RETURNS TRIGGER AS $$
                BEGIN
                    RAISE EXCEPTION 'ledger_entries audit records are append-only and immutable';
                END;
                $$ LANGUAGE plpgsql;
                """
            )
        )
        sync_conn.execute(
            text("DROP TRIGGER IF EXISTS trg_ledger_entries_immutable ON ledger_entries")
        )
        sync_conn.execute(
            text(
                """
                CREATE TRIGGER trg_ledger_entries_immutable
                BEFORE UPDATE OR DELETE ON ledger_entries
                FOR EACH ROW
                EXECUTE FUNCTION auditpulse_prevent_ledger_mutation()
                """
            )
        )
        sync_conn.execute(
            text("DROP TRIGGER IF EXISTS trg_ledger_entries_no_truncate ON ledger_entries")
        )
        sync_conn.execute(
            text(
                """
                CREATE TRIGGER trg_ledger_entries_no_truncate
                BEFORE TRUNCATE ON ledger_entries
                FOR EACH STATEMENT
                EXECUTE FUNCTION auditpulse_prevent_ledger_mutation()
                """
            )
        )

    _run_pg_ddl_safe(sync_conn, "ledger_entries_triggers", _install_ledger_triggers)

    dups = sync_conn.execute(
        text(
            "SELECT run_id, control_id FROM checks "
            "GROUP BY run_id, control_id HAVING COUNT(*) > 1 LIMIT 1"
        )
    ).first()
    if dups is None:
        def _create_check_unique() -> None:
            sync_conn.execute(
                text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS uq_checks_run_control "
                    "ON checks (run_id, control_id)"
                )
            )

        _run_pg_ddl_safe(sync_conn, "uq_checks_run_control", _create_check_unique)
    else:
        logger.warning(
            "Skipped creating uq_checks_run_control due to existing duplicate check rows."
        )

    ensure_postgres_storage_backend_constraint(sync_conn)


def ensure_postgres_storage_backend_constraint(sync_conn: Connection) -> None:
    """Idempotently ensure PostgreSQL ck_evidence_documents_backend allows supabase."""
    if sync_conn.dialect.name != "postgresql":
        return

    row = sync_conn.execute(
        text(
            """
            SELECT pg_get_constraintdef(c.oid)
            FROM pg_catalog.pg_constraint c
            JOIN pg_catalog.pg_class t ON c.conrelid = t.oid
            JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
            WHERE n.nspname = current_schema()
              AND t.relname = 'evidence_documents'
              AND c.conname = 'ck_evidence_documents_backend'
              AND c.contype = 'c'
            LIMIT 1
            """
        )
    ).first()
    existing_def = row[0] if row is not None else None

    if existing_def is not None:
        normalized = str(existing_def).lower()
        if all(token in normalized for token in ("'local'", "'r2'", "'supabase'")):
            return

    def _upgrade_backend_check() -> None:
        sync_conn.execute(
            text(
                "ALTER TABLE evidence_documents "
                "DROP CONSTRAINT IF EXISTS ck_evidence_documents_backend"
            )
        )
        sync_conn.execute(
            text(
                "ALTER TABLE evidence_documents "
                "ADD CONSTRAINT ck_evidence_documents_backend "
                "CHECK (storage_backend IN ('local', 'r2', 'supabase'))"
            )
        )

    _run_pg_ddl_safe(sync_conn, "ck_evidence_documents_backend", _upgrade_backend_check)


def ensure_m4_integrity_constraints(sync_conn: Connection) -> None:
    """Safely enforce non-destructive M4-R immutability and uniqueness constraints."""
    dialect = sync_conn.dialect.name
    if dialect == "sqlite":
        _ensure_sqlite_m4_constraints(sync_conn)
    elif dialect == "postgresql":
        _ensure_postgres_m4_constraints(sync_conn)


async def init_db() -> None:
    """Create database tables and enforce idempotent M4-R integrity constraints."""
    import app.models.db

    async with engine.begin() as conn:
        await conn.run_sync(app.models.db.Base.metadata.create_all)
        await conn.run_sync(ensure_m4_integrity_constraints)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Yield an async database session for FastAPI request dependencies."""
    async with async_session_maker() as session:
        yield session

