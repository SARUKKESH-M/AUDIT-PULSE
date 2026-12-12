"""Compliance policy evaluator turning collected evidence into scored, ledgered checks."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ledger import get_ledger
from app.models.db import Check, Control, Evidence, Framework
from app.services.risk import compute_risk_score


async def evaluate_evidence(session: AsyncSession, run_id: str) -> list[Check]:
    """Evaluate all evidence for run_id into Checks, RiskScores, and ledger entries."""
    result = await session.execute(
        select(Evidence)
        .where(Evidence.run_id == run_id)
        .order_by(Evidence.id.asc())
    )
    evidence_items = result.scalars().all()
    if not evidence_items:
        raise ValueError(f"no evidence found for run_id {run_id}")

    ledger = get_ledger()
    created_checks: list[Check] = []

    for evidence in evidence_items:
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
        try:
            ledger_entry = ledger.append("check", str(check.id), check_payload)
            check.ledger_seq = ledger_entry.seq
        except Exception as exc:
            check.reason = f"{check.reason} (ledger write failed: {exc})"

        if check_status in ("fail", "error"):
            risk = compute_risk_score(check, control)
            session.add(risk)

        created_checks.append(check)

    await session.commit()
    for check in created_checks:
        await session.refresh(check)
    return created_checks

