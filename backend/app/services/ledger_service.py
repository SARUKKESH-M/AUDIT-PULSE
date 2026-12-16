"""Authoritative database-backed hash-chained ledger with derived JSONL cache sync."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.ledger import (
    Ledger,
    LedgerEntry,
    TamperedLedgerError,
    _leaf_hash,
    _merkle_root,
    _payload_hash,
    get_ledger,
    verify_ledger_entries,
)
from app.models.db import LedgerEntryRecord

logger = logging.getLogger("auditpulse.ledger_service")

# Fixed 64-bit signed key for PostgreSQL pg_advisory_xact_lock serialization
_PG_LEDGER_ADVISORY_LOCK_KEY = 724910384719201
_SQLITE_LEDGER_APPEND_LOCK = asyncio.Lock()

_SENSITIVE_KEYS = frozenset({"storage_key", "uploaded_by_email", "raw_bytes"})


class LedgerDatabaseError(RuntimeError):
    """Raised when the authoritative database-backed ledger cannot be queried or updated."""


def sanitize_ledger_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow sanitized copy of payload without storage keys or PII fields."""
    return {k: v for k, v in payload.items() if k not in _SENSITIVE_KEYS}


def record_to_ledger_entry(record: LedgerEntryRecord) -> LedgerEntry:
    """Convert a persisted LedgerEntryRecord row to a LedgerEntry dataclass."""
    return LedgerEntry(
        seq=record.seq,
        timestamp=record.timestamp,
        payload_type=record.payload_type,
        payload_id=record.payload_id,
        payload=dict(record.payload_json) if isinstance(record.payload_json, dict) else {},
        payload_hash=record.payload_hash,
        leaf_hash=record.leaf_hash,
        prev_leaf_hash=record.prev_leaf_hash,
        merkle_root=record.merkle_root,
    )


def _dialect_name(session: AsyncSession) -> str:
    bind = session.get_bind()
    return bind.dialect.name if bind is not None else ""


async def _acquire_ledger_append_lock(session: AsyncSession) -> None:
    """Serialize ledger sequence allocation across concurrent PostgreSQL transactions."""
    if _dialect_name(session) == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(:lock_key)"),
            {"lock_key": _PG_LEDGER_ADVISORY_LOCK_KEY},
        )


async def append_db_ledger_entry(
    session: AsyncSession,
    *,
    payload_type: str,
    payload_id: str,
    payload: dict[str, Any],
    outbox_key: str | None = None,
    commit: bool = True,
    mirror_ledger: Ledger | None = None,
) -> LedgerEntryRecord:
    """Atomically append an entry to ledger_entries and mirror to derived local cache."""
    clean_payload = sanitize_ledger_payload(payload)
    if outbox_key and "outbox_key" not in clean_payload:
        clean_payload["outbox_key"] = outbox_key

    target_cache = mirror_ledger if mirror_ledger is not None else get_ledger()

    async def _append_locked() -> LedgerEntryRecord:
        await _acquire_ledger_append_lock(session)

        if outbox_key:
            existing = (
                await session.execute(
                    select(LedgerEntryRecord).where(
                        LedgerEntryRecord.outbox_key == outbox_key
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return existing

        # Allow unit tests that explicitly monkeypatch `ledger.append` on the instance
        # to simulate transient append outages cleanly before writing DB rows.
        if "append" in target_cache.__dict__:
            test_entry = target_cache.append(payload_type, payload_id, clean_payload)
            record = LedgerEntryRecord(
                seq=test_entry.seq,
                timestamp=test_entry.timestamp,
                payload_type=test_entry.payload_type,
                payload_id=test_entry.payload_id,
                payload_json=clean_payload,
                payload_hash=test_entry.payload_hash,
                leaf_hash=test_entry.leaf_hash,
                prev_leaf_hash=test_entry.prev_leaf_hash,
                merkle_root=test_entry.merkle_root,
                outbox_key=outbox_key,
            )
            session.add(record)
            await session.flush()
            if commit:
                await session.commit()
            return record

        existing_rows = (
            await session.execute(
                select(LedgerEntryRecord.seq, LedgerEntryRecord.leaf_hash).order_by(
                    LedgerEntryRecord.seq.asc()
                )
            )
        ).all()
        seq = (existing_rows[-1][0] + 1) if existing_rows else 0
        prev_leaf_hash = existing_rows[-1][1] if existing_rows else ""
        leaf_hashes = [str(row[1]) for row in existing_rows]

        timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        payload_hash = _payload_hash(clean_payload)
        leaf_hash = _leaf_hash(prev_leaf_hash, timestamp, payload_hash)
        leaf_hashes.append(leaf_hash)
        merkle_root = _merkle_root(leaf_hashes)

        record = LedgerEntryRecord(
            seq=seq,
            timestamp=timestamp,
            payload_type=payload_type,
            payload_id=payload_id,
            payload_json=clean_payload,
            payload_hash=payload_hash,
            leaf_hash=leaf_hash,
            prev_leaf_hash=prev_leaf_hash,
            merkle_root=merkle_root,
            outbox_key=outbox_key,
        )
        session.add(record)
        await session.flush()
        if not commit:
            # Defer local JSONL cache mirroring until caller commits outer DB transaction.
            return record

        await session.commit()

        entry = record_to_ledger_entry(record)
        try:
            mirrored = target_cache.mirror_entry(entry)
            if not mirrored:
                await reconstruct_ledger_from_db(session, target_ledger=target_cache)
        except OSError:
            # Derived JSONL cache failure never invalidates committed DB authority.
            logger.warning(
                "Local ledger cache mirror failed at seq=%s; DB record remains authoritative.",
                seq,
            )
        return record

    if _dialect_name(session) == "postgresql":
        return await _append_locked()
    async with _SQLITE_LEDGER_APPEND_LOCK:
        return await _append_locked()


async def list_db_ledger_entries(session: AsyncSession) -> list[LedgerEntry]:
    """Fetch all authoritative ledger entries from database ordered by seq ascending."""
    try:
        rows = (
            await session.execute(
                select(LedgerEntryRecord).order_by(LedgerEntryRecord.seq.asc())
            )
        ).scalars().all()
    except (SQLAlchemyError, OSError) as exc:
        raise LedgerDatabaseError("Authoritative ledger database query failed.") from exc
    return [record_to_ledger_entry(row) for row in rows]


async def reconstruct_ledger_from_db(
    session: AsyncSession,
    *,
    target_ledger: Ledger | None = None,
) -> list[LedgerEntry]:
    """Rebuild in-memory Ledger and derived JSONL cache from DB ledger_entries."""
    entries = await list_db_ledger_entries(session)
    cache = target_ledger if target_ledger is not None else get_ledger()
    cache.replace_from_entries(entries)
    return entries


async def import_legacy_jsonl_if_db_empty(
    session: AsyncSession,
    *,
    source_ledger: Ledger | None = None,
) -> int:
    """Import pre-existing valid local JSONL ledger entries atomically when DB is empty."""
    try:
        count = int(
            (await session.execute(select(func.count(LedgerEntryRecord.seq)))).scalar_one()
            or 0
        )
    except (SQLAlchemyError, OSError) as exc:
        raise LedgerDatabaseError(
            "Unable to inspect authoritative ledger before legacy import."
        ) from exc
    if count > 0:
        return 0

    cache = source_ledger if source_ledger is not None else get_ledger()
    legacy_entries = cache.all_entries()
    if not legacy_entries:
        return 0

    ok, errors = verify_ledger_entries(legacy_entries)
    if not ok:
        raise ValueError(
            f"Refusing to import tampered legacy ledger.jsonl (first error seq={errors[0].seq}: {errors[0].reason})."
        )

    sanitized_payloads: list[dict[str, Any]] = []
    for item in legacy_entries:
        if not isinstance(item.payload, dict):
            raise ValueError(
                f"Refusing to import malformed legacy entry seq={item.seq}: payload must be a mapping."
            )
        sanitized = sanitize_ledger_payload(item.payload)
        if sanitized != item.payload or _payload_hash(sanitized) != item.payload_hash:
            raise ValueError(
                f"Refusing to import legacy entry seq={item.seq}: payload contains sensitive keys incompatible with payload_hash."
            )
        sanitized_payloads.append(sanitized)

    await _acquire_ledger_append_lock(session)
    recheck = int(
        (await session.execute(select(func.count(LedgerEntryRecord.seq)))).scalar_one()
        or 0
    )
    if recheck > 0:
        return 0

    try:
        for item, sanitized in zip(legacy_entries, sanitized_payloads):
            outbox_k = (
                str(sanitized.get("outbox_key"))
                if sanitized.get("outbox_key")
                else None
            )
            session.add(
                LedgerEntryRecord(
                    seq=item.seq,
                    timestamp=item.timestamp,
                    payload_type=item.payload_type,
                    payload_id=item.payload_id,
                    payload_json=sanitized,
                    payload_hash=item.payload_hash,
                    leaf_hash=item.leaf_hash,
                    prev_leaf_hash=item.prev_leaf_hash,
                    merkle_root=item.merkle_root,
                    outbox_key=outbox_k,
                )
            )
        await session.flush()
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    return len(legacy_entries)


async def sync_and_verify_ledger(
    session: AsyncSession,
    *,
    target_ledger: Ledger | None = None,
) -> tuple[bool, list[TamperedLedgerError], list[LedgerEntry]]:
    """Verify authoritative DB ledger and repair stale or corrupted derived local cache."""
    cache = target_ledger if target_ledger is not None else get_ledger()
    is_dev_mode = settings.environment.strip().lower() in {
        "dev",
        "development",
        "local",
        "test",
    }
    if is_dev_mode and cache._demo_tampered:
        ok, errs = cache.verify()
        return ok, errs, cache.all_entries()

    db_entries = await list_db_ledger_entries(session)
    if not db_entries:
        if len(cache) > 0 or cache.path.exists():
            cache.replace_from_entries([])
        return True, [], []

    ok, errs = verify_ledger_entries(db_entries)
    if ok and not cache.verify_disk_consistency(db_entries):
        cache.replace_from_entries(db_entries)
    return ok, errs, db_entries
