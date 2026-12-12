"""Human approval workflow for evaluated compliance checks."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ledger import get_ledger
from app.models.db import Approval, Check, Control, Framework


async def approve_check(
    session: AsyncSession,
    check_id: int,
    approver: str,
    decision: str,
    comment: str,
) -> Approval:
    """Record a human approval or rejection for a check and append it to the ledger."""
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

    approval = Approval(
        check_id=check_id,
        approver=approver,
        decision=decision,
        comment=comment,
    )
    session.add(approval)
    await session.flush()

    control = await session.get(Control, check.control_id)
    if control is None:
        raise ValueError(f"control {check.control_id} not found")
    framework = await session.get(Framework, control.framework_id)
    if framework is None:
        raise ValueError(f"framework {control.framework_id} not found")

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
    ledger_entry = get_ledger().append("approval", str(approval.id), approval_payload)
    approval.ledger_seq = ledger_entry.seq

    await session.commit()
    await session.refresh(approval)
    return approval

