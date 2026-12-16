"""Human approval workflow for evaluated compliance checks."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Approval, Check, Control, Framework
from app.services.ledger_outbox import enqueue_outbox_event, reconcile_ledger_outbox


async def approve_check(
    session: AsyncSession,
    check_id: int,
    approver: str,
    decision: str,
    comment: str,
) -> Approval:
    """Record a human approval or rejection for a check and persist via transactional outbox."""
    if decision not in ("approved", "rejected"):
        raise ValueError("decision must be 'approved' or 'rejected'")

    check = await session.get(Check, check_id)
    if check is None:
        raise ValueError(f"check {check_id} not found")

    existing = await session.execute(
        select(Approval).where(Approval.check_id == check_id)
    )
    if existing.scalar_one_or_none() is not None:
        raise ValueError(f"check {check_id} already has an approval")

    control = await session.get(Control, check.control_id)
    if control is None:
        raise ValueError(f"control {check.control_id} not found")
    framework = await session.get(Framework, control.framework_id)
    if framework is None:
        raise ValueError(f"framework {control.framework_id} not found")

    approval = Approval(
        check_id=check_id,
        approver=approver,
        decision=decision,
        comment=comment,
    )
    session.add(approval)
    await session.flush()

    approval_payload = {
        "approval_id": approval.id,
        "check_id": check_id,
        "control_code": control.code,
        "framework_code": framework.code,
        "approver": approver,
        "decision": decision,
        "comment": comment,
        "original_check_status": check.status,
        "original_check_reason": check.reason,
        "original_ledger_seq": check.ledger_seq,
    }
    outbox_row = await enqueue_outbox_event(
        session,
        idempotency_key=f"approval:check:{check_id}:id:{approval.id}",
        payload_type="approval",
        payload_id=str(approval.id),
        payload=approval_payload,
        target_table="approvals",
        target_id=approval.id,
    )
    await session.flush()
    outbox_ids = [outbox_row.id] if outbox_row.id is not None else []

    await session.commit()
    if outbox_ids:
        await reconcile_ledger_outbox(session, outbox_ids=outbox_ids)

    await session.refresh(approval)
    return approval
