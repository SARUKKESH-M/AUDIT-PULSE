"""Ordered, lock-safe transactional outbox reconciling DB commits to ledger_entries."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import datetime, timezone
import logging
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ledger import _leaf_hash, _payload_hash, get_ledger
from app.models.db import Approval, Check, EvidenceReview, LedgerEntryRecord, LedgerOutbox
from app.services.ledger_service import (
    append_db_ledger_entry,
    reconstruct_ledger_from_db,
    record_to_ledger_entry,
    sanitize_ledger_payload,
)

logger = logging.getLogger("auditpulse.ledger_outbox")

_PG_OUTBOX_ADVISORY_LOCK_KEY = 724910384719202
_SQLITE_OUTBOX_LOCK = asyncio.Lock()


def _utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def _sanitize_outbox_payload(payload: dict[str, Any], idempotency_key: str) -> dict[str, Any]:
    """Attach outbox_key and strip sensitive internal fields before ledger persistence."""
    cleaned = sanitize_ledger_payload(payload)
    cleaned["outbox_key"] = idempotency_key
    return cleaned


async def enqueue_outbox_event(
    session: AsyncSession,
    *,
    idempotency_key: str,
    payload_type: str,
    payload_id: str,
    payload: dict[str, Any],
    target_table: str = "",
    target_id: int | None = None,
) -> LedgerOutbox:
    """Stage a pending ledger event inside the caller's active database transaction."""
    for pending in session.new:
        if isinstance(pending, LedgerOutbox) and pending.idempotency_key == idempotency_key:
            return pending

    existing = (
        await session.execute(
            select(LedgerOutbox).where(LedgerOutbox.idempotency_key == idempotency_key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    row = LedgerOutbox(
        idempotency_key=idempotency_key,
        payload_type=payload_type,
        payload_id=payload_id,
        payload_json=_sanitize_outbox_payload(payload, idempotency_key),
        status="PENDING",
        target_table=target_table,
        target_id=target_id,
    )
    session.add(row)
    return row


async def _backfill_target_seq(
    session: AsyncSession,
    *,
    target_table: str,
    target_id: int | None,
    seq: int,
) -> None:
    """Backfill ledger_seq onto domain table rows safely once published."""
    if target_id is None:
        return
    if target_table == "evidence_reviews":
        await session.execute(
            update(EvidenceReview)
            .where(
                EvidenceReview.id == target_id,
                EvidenceReview.ledger_seq.is_(None),
            )
            .values(ledger_seq=seq)
        )
    elif target_table == "checks":
        await session.execute(
            update(Check)
            .where(
                Check.id == target_id,
                Check.ledger_seq.is_(None),
            )
            .values(ledger_seq=seq)
        )
    elif target_table == "approvals":
        await session.execute(
            update(Approval)
            .where(
                Approval.id == target_id,
                Approval.ledger_seq.is_(None),
            )
            .values(ledger_seq=seq)
        )


async def reconcile_ledger_outbox(
    session: AsyncSession,
    *,
    outbox_ids: Sequence[int] | None = None,
    limit: int = 500,
) -> dict[str, int]:
    """Publish committed PENDING outbox rows strictly FIFO with locking and crash safety."""
    bind = session.get_bind()
    dialect = bind.dialect.name if bind is not None else ""

    async def _reconcile_locked() -> dict[str, int]:
        if outbox_ids is not None and not list(outbox_ids):
            return {"processed": 0, "published": 0, "reused_existing": 0, "failed": 0}

        max_id = max(int(oid) for oid in outbox_ids) if outbox_ids is not None else None
        ledger = get_ledger()

        total_published = 0
        total_reused_existing = 0
        total_failed = 0

        while True:
            if dialect == "postgresql":
                # Serialize FIFO outbox reconciliation across Render instances.
                await session.execute(
                    text("SELECT pg_advisory_xact_lock(:lock_key)"),
                    {"lock_key": _PG_OUTBOX_ADVISORY_LOCK_KEY},
                )
            elif dialect == "sqlite":
                # Acquire SQLite write lock upfront so SELECT -> INSERT never deadlocks
                # on read-to-write transaction upgrade (honors sqlite timeout=30).
                if session.in_transaction() and not (session.new or session.dirty or session.deleted):
                    await session.rollback()
                if not session.in_transaction():
                    await session.execute(text("BEGIN IMMEDIATE"))

            stmt = select(LedgerOutbox).where(LedgerOutbox.status == "PENDING")
            if max_id is not None:
                # Include all PENDING rows up through max requested id so no predecessor
                # event is ever skipped ahead of a later dependent event.
                stmt = stmt.where(LedgerOutbox.id <= max_id)
            stmt = stmt.order_by(LedgerOutbox.id.asc()).limit(limit)
            if dialect == "postgresql":
                stmt = stmt.with_for_update(skip_locked=True)

            pending_rows = list((await session.execute(stmt)).scalars().all())
            if not pending_rows:
                break

            now = _utcnow()
            pending_mirror_entries = []
            halted_on_failure = False

            for row in pending_rows:
                # Verify authoritative DB ledger_entries only — never trust local JSONL cache.
                db_existing = (
                    await session.execute(
                        select(LedgerEntryRecord).where(
                            LedgerEntryRecord.outbox_key == row.idempotency_key
                        )
                    )
                ).scalar_one_or_none()

                if db_existing is not None:
                    rec_entry = record_to_ledger_entry(db_existing)
                    recomputed_payload_hash = _payload_hash(rec_entry.payload)
                    recomputed_leaf_hash = _leaf_hash(
                        rec_entry.prev_leaf_hash,
                        rec_entry.timestamp,
                        recomputed_payload_hash,
                    )
                    identity_matches = (
                        db_existing.payload_type == row.payload_type
                        and str(db_existing.payload_id) == str(row.payload_id)
                        and db_existing.outbox_key == row.idempotency_key
                        and recomputed_payload_hash == rec_entry.payload_hash
                        and recomputed_leaf_hash == rec_entry.leaf_hash
                    )
                    if not identity_matches:
                        row.attempts += 1
                        row.last_error = "LedgerIntegrityMismatch"
                        total_failed += 1
                        halted_on_failure = True
                        logger.error(
                            "Existing ledger entry failed verification for key=%s; halting reconciliation.",
                            row.idempotency_key,
                        )
                        break
                    seq = db_existing.seq
                    total_reused_existing += 1
                else:
                    try:
                        async with session.begin_nested():
                            db_record = await append_db_ledger_entry(
                                session,
                                payload_type=row.payload_type,
                                payload_id=row.payload_id,
                                payload=row.payload_json,
                                outbox_key=row.idempotency_key,
                                commit=False,
                                mirror_ledger=ledger,
                            )
                        seq = db_record.seq
                        pending_mirror_entries.append(record_to_ledger_entry(db_record))
                        total_published += 1
                    except Exception as exc:
                        row.attempts += 1
                        row.last_error = type(exc).__name__
                        total_failed += 1
                        halted_on_failure = True
                        logger.warning(
                            "Ordered outbox reconciliation halted at key=%s (%s); halting later events.",
                            row.idempotency_key,
                            type(exc).__name__,
                        )
                        # Strict FIFO: never publish later events when an earlier event fails.
                        break

                row.status = "PUBLISHED"
                row.ledger_seq = seq
                row.published_at = now
                row.last_error = ""
                await _backfill_target_seq(
                    session,
                    target_table=row.target_table,
                    target_id=row.target_id,
                    seq=seq,
                )

            await session.commit()

            # Mirror into local JSONL cache ONLY after authoritative DB commit succeeds.
            if pending_mirror_entries:
                for entry in pending_mirror_entries:
                    try:
                        mirrored = ledger.mirror_entry(entry)
                        if not mirrored:
                            await reconstruct_ledger_from_db(session, target_ledger=ledger)
                            break
                    except OSError:
                        logger.warning(
                            "Post-commit local cache mirror failed at seq=%s; DB record remains authoritative.",
                            entry.seq,
                        )
                        break

            if halted_on_failure or len(pending_rows) < limit:
                break

        return {
            "processed": total_published + total_reused_existing + total_failed,
            "published": total_published,
            "reused_existing": total_reused_existing,
            "failed": total_failed,
        }

    if dialect == "postgresql":
        return await _reconcile_locked()
    async with _SQLITE_OUTBOX_LOCK:
        return await _reconcile_locked()
