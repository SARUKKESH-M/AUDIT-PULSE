"""Audit report data aggregation service."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ledger import _sha
from app.models.db import Approval, Check, Control, Evidence, Framework, RiskScore
from app.services.ledger_service import sync_and_verify_ledger


def _extract_repo(source: str) -> str:
    """Extract repository slug from an evidence source string."""
    if source.startswith("github:"):
        return source.split(":", 1)[1]
    return source


async def gather_report_data(session: AsyncSession, run_id: str) -> dict[str, Any]:
    """Gather checks, risk scores, approvals, evidence, and ledger proof for run_id."""
    result = await session.execute(
        select(Check, Control, Framework)
        .join(Control, Check.control_id == Control.id)
        .join(Framework, Control.framework_id == Framework.id)
        .where(Check.run_id == run_id)
        .order_by(Framework.code.asc(), Control.code.asc())
    )
    rows = result.all()
    if not rows:
        raise ValueError(f"no checks found for run_id {run_id}")

    enriched_checks: list[dict[str, Any]] = []
    first_source = ""
    framework_code = rows[0][2].code

    for check, control, framework in rows:
        risk_res = await session.execute(
            select(RiskScore).where(RiskScore.check_id == check.id)
        )
        risk = risk_res.scalar_one_or_none()

        approval_res = await session.execute(
            select(Approval).where(Approval.check_id == check.id)
        )
        approval = approval_res.scalar_one_or_none()

        evidence = (
            await session.get(Evidence, check.evidence_id)
            if check.evidence_id is not None
            else None
        )
        evidence_source = evidence.source if evidence is not None else ""
        if not first_source and evidence_source:
            first_source = evidence_source

        enriched_checks.append(
            {
                "framework_code": framework.code,
                "control_code": control.code,
                "control_title": control.title,
                "criticality": control.criticality,
                "status": check.status,
                "reason": check.reason,
                "ledger_seq": check.ledger_seq,
                "risk_level": risk.level if risk is not None else "",
                "risk_score": risk.score if risk is not None else "",
                "risk_owner": risk.owner if risk is not None else "",
                "risk_due_date": (
                    risk.due_date.isoformat()
                    if risk is not None and risk.due_date is not None
                    else ""
                ),
                "risk_rationale": risk.rationale if risk is not None else "",
                "approver": approval.approver if approval is not None else "",
                "approval_decision": approval.decision if approval is not None else "",
                "approval_comment": approval.comment if approval is not None else "",
                "evidence_hash": evidence.content_hash if evidence is not None else "",
                "evidence_source": evidence_source,
                "collected_at": (
                    evidence.collected_at.isoformat(timespec="seconds")
                    if evidence is not None and evidence.collected_at is not None
                    else ""
                ),
            }
        )

    total = len(enriched_checks)
    passed = sum(1 for c in enriched_checks if c["status"] == "pass")
    failed = sum(1 for c in enriched_checks if c["status"] == "fail")
    errors = sum(1 for c in enriched_checks if c["status"] == "error")
    compliance_pct = round(passed / total * 100, 1) if total > 0 else 0.0

    critical_risks = sum(1 for c in enriched_checks if c["risk_level"] == "critical")
    high_risks = sum(1 for c in enriched_checks if c["risk_level"] == "high")
    medium_risks = sum(1 for c in enriched_checks if c["risk_level"] == "medium")
    low_risks = sum(1 for c in enriched_checks if c["risk_level"] == "low")
    pending_approvals = sum(
        1
        for c in enriched_checks
        if c["status"] in ("fail", "error") and c["approval_decision"] == ""
    )

    ok, ledger_errors, ledger_entries = await sync_and_verify_ledger(session)

    return {
        "run_id": run_id,
        "repo": _extract_repo(first_source),
        "framework_code": framework_code,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "compliance_pct": compliance_pct,
            "critical_risks": critical_risks,
            "high_risks": high_risks,
            "medium_risks": medium_risks,
            "low_risks": low_risks,
            "pending_approvals": pending_approvals,
        },
        "ledger": {
            "entry_count": len(ledger_entries),
            "merkle_root": ledger_entries[-1].merkle_root if ledger_entries else _sha(),
            "verification_ok": ok,
            "errors": [{"seq": err.seq, "reason": err.reason} for err in ledger_errors],
        },
        "checks": enriched_checks,
    }

