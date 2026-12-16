"""Compliance policy evaluator turning collected evidence into scored, ledgered checks."""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import acquire_pg_xact_lock
from app.models.db import Check, Control, Evidence, Framework
from app.services.ledger_outbox import enqueue_outbox_event, reconcile_ledger_outbox
from app.services.risk import compute_risk_score

_EVALUATION_LOCKS: dict[str, asyncio.Lock] = {}


def get_run_evaluation_lock(run_id: str) -> asyncio.Lock:
    """Return a process-local asyncio lock scoped to a single evaluation run_id."""
    lock = _EVALUATION_LOCKS.get(run_id)
    if lock is None:
        lock = asyncio.Lock()
        _EVALUATION_LOCKS[run_id] = lock
    return lock


async def evaluate_evidence(session: AsyncSession, run_id: str) -> list[Check]:
    """Evaluate all evidence for run_id idempotently into Checks, RiskScores, and outbox."""
    async with get_run_evaluation_lock(run_id):
        await acquire_pg_xact_lock(session, prefix="evaluate", key=run_id)
        result = await session.execute(
            select(Evidence)
            .where(Evidence.run_id == run_id)
            .order_by(Evidence.id.asc())
        )
        evidence_items = list(result.scalars().all())
        if not evidence_items:
            raise ValueError(f"no evidence found for run_id {run_id}")

        if any(ev.spec_kind == "manual_document_standalone" for ev in evidence_items):
            raise ValueError(
                "Cannot evaluate standalone manual evidence without a valid baseline framework snapshot."
            )

        existing_checks = list(
            (
                await session.execute(
                    select(Check)
                    .where(Check.run_id == run_id)
                    .order_by(Check.id.asc())
                )
            )
            .scalars()
            .all()
        )
        existing_by_control = {chk.control_id: chk for chk in existing_checks}

        newly_created: list[Check] = []
        outbox_rows = []

        for evidence in evidence_items:
            if evidence.control_id in existing_by_control:
                continue

            control = await session.get(Control, evidence.control_id)
            if control is None:
                raise ValueError(f"control {evidence.control_id} not found")
            framework = await session.get(Framework, control.framework_id)
            if framework is None:
                raise ValueError(f"framework {control.framework_id} not found")

            if evidence.status == "present":
                check_status = "pass"
                reason = f"Evidence verified: {evidence.detail}"
            elif evidence.status == "missing":
                check_status = "fail"
                reason = f"Evidence missing: {evidence.detail}"
            else:
                check_status = "error"
                reason = f"Evidence collection error: {evidence.detail}"

            check = Check(
                control_id=evidence.control_id,
                evidence_id=evidence.id,
                status=check_status,
                reason=reason,
                run_id=run_id,
            )
            session.add(check)
            await session.flush()

            check_payload = {
                "check_id": check.id,
                "control_id": control.id,
                "control_code": control.code,
                "framework_code": framework.code,
                "evidence_id": evidence.id,
                "status": check_status,
                "reason": reason,
                "run_id": run_id,
                "evidence_content_hash": evidence.content_hash,
                "evidence_source": evidence.source,
            }
            outbox_row = await enqueue_outbox_event(
                session,
                idempotency_key=f"check:run:{run_id}:ctrl:{control.id}",
                payload_type="check",
                payload_id=str(check.id),
                payload=check_payload,
                target_table="checks",
                target_id=check.id,
            )
            outbox_rows.append(outbox_row)

            if check_status in ("fail", "error"):
                risk = compute_risk_score(check, control)
                session.add(risk)

            newly_created.append(check)
            existing_by_control[evidence.control_id] = check

        if newly_created:
            try:
                await session.flush()
                outbox_ids = [row.id for row in outbox_rows if row.id is not None]
                await session.commit()
                if outbox_ids:
                    await reconcile_ledger_outbox(session, outbox_ids=outbox_ids)
            except IntegrityError:
                await session.rollback()
                reread = list(
                    (
                        await session.execute(
                            select(Check)
                            .where(Check.run_id == run_id)
                            .order_by(Check.id.asc())
                        )
                    )
                    .scalars()
                    .all()
                )
                if len(reread) < len(evidence_items):
                    raise
                await reconcile_ledger_outbox(session)
        else:
            await reconcile_ledger_outbox(session)

        final_checks = list(
            (
                await session.execute(
                    select(Check)
                    .where(Check.run_id == run_id)
                    .order_by(Check.id.asc())
                )
            )
            .scalars()
            .all()
        )
        for check in final_checks:
            await session.refresh(check)
        return final_checks
