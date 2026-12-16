"""Dashboard posture aggregation, run history, and composite trust score."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.db import Approval, Check, Control, Evidence, Framework, RiskScore
from app.services.ledger_service import sync_and_verify_ledger


def _normalized_weights() -> tuple[float, float, float, float]:
    """Read and defensively normalize the four trust score weights from settings."""
    raw = (
        settings.trust_weight_compliance,
        settings.trust_weight_ledger,
        settings.trust_weight_approvals,
        settings.trust_weight_freshness,
    )
    total = sum(raw)
    if total <= 0:
        return (0.40, 0.30, 0.20, 0.10)
    return (raw[0] / total, raw[1] / total, raw[2] / total, raw[3] / total)


def compute_trust_score(
    compliance_pct: float,
    ledger_ok: bool,
    approval_ratio: float,
    freshness_days: float,
) -> dict[str, Any]:
    """Compute a 0-100 composite trust score, letter grade, and component breakdown."""
    w_c, w_l, w_a, w_f = _normalized_weights()

    compliance_component = max(0.0, min(1.0, compliance_pct / 100.0))
    ledger_component = 1.0 if ledger_ok else 0.0
    approval_component = max(0.0, min(1.0, approval_ratio))

    if freshness_days <= 7:
        freshness_component = 1.0
    elif freshness_days >= 30:
        freshness_component = 0.0
    else:
        freshness_component = 1.0 - (freshness_days - 7.0) / 23.0

    score = round(
        (
            w_c * compliance_component
            + w_l * ledger_component
            + w_a * approval_component
            + w_f * freshness_component
        )
        * 100,
        1,
    )

    if score >= 85:
        grade = "A"
    elif score >= 70:
        grade = "B"
    elif score >= 55:
        grade = "C"
    elif score >= 40:
        grade = "D"
    else:
        grade = "F"

    return {
        "score": score,
        "grade": grade,
        "components": {
            "compliance": {
                "weight": round(w_c, 3),
                "value": round(compliance_component, 3),
                "contribution": round(w_c * compliance_component * 100, 1),
            },
            "ledger": {
                "weight": round(w_l, 3),
                "value": round(ledger_component, 3),
                "contribution": round(w_l * ledger_component * 100, 1),
            },
            "approvals": {
                "weight": round(w_a, 3),
                "value": round(approval_component, 3),
                "contribution": round(w_a * approval_component * 100, 1),
            },
            "freshness": {
                "weight": round(w_f, 3),
                "value": round(freshness_component, 3),
                "contribution": round(w_f * freshness_component * 100, 1),
            },
        },
    }


async def gather_run_history(session: AsyncSession) -> list[dict[str, Any]]:
    """Return evaluated framework runs ordered most-recent-first (excluding standalone docs)."""
    evaluated_runs_subquery = select(Check.run_id).distinct()
    runs_result = await session.execute(
        select(
            Evidence.run_id,
            Framework.code,
            func.max(Evidence.collected_at).label("latest_at"),
        )
        .join(Control, Evidence.control_id == Control.id)
        .join(Framework, Control.framework_id == Framework.id)
        .where(
            Evidence.spec_kind != "manual_document_standalone",
            Evidence.run_id.in_(evaluated_runs_subquery),
        )
        .group_by(Evidence.run_id, Framework.code)
        .order_by(desc("latest_at"), desc(func.max(Evidence.id)))
    )

    history: list[dict[str, Any]] = []
    for run_id, framework_code, latest_at in runs_result.all():
        counts_result = await session.execute(
            select(Check.status, func.count(Check.id))
            .where(Check.run_id == run_id)
            .group_by(Check.status)
        )
        counts = {status: int(cnt) for status, cnt in counts_result.all()}
        passed = counts.get("pass", 0)
        failed = counts.get("fail", 0)
        errors = counts.get("error", 0)
        total = passed + failed + errors
        compliance_pct = round(passed / total * 100, 1) if total > 0 else 0.0

        pending_result = await session.execute(
            select(func.count(Check.id))
            .outerjoin(Approval, Approval.check_id == Check.id)
            .where(
                Check.run_id == run_id,
                Check.status.in_(("fail", "error")),
                Approval.id.is_(None),
            )
        )
        pending_approvals = int(pending_result.scalar_one() or 0)

        collected_iso = (
            latest_at.isoformat() if isinstance(latest_at, datetime) else str(latest_at)
        )
        history.append(
            {
                "run_id": run_id,
                "framework_code": framework_code,
                "collected_at": collected_iso,
                "total": total,
                "passed": passed,
                "failed": failed,
                "errors": errors,
                "compliance_pct": compliance_pct,
                "pending_approvals": pending_approvals,
            }
        )

    return history


def _zero_trust_score() -> dict[str, Any]:
    """Return a zeroed trust score structure for cold-start state."""
    w_c, w_l, w_a, w_f = _normalized_weights()
    return {
        "score": 0.0,
        "grade": "F",
        "components": {
            "compliance": {"weight": round(w_c, 3), "value": 0.0, "contribution": 0.0},
            "ledger": {"weight": round(w_l, 3), "value": 0.0, "contribution": 0.0},
            "approvals": {"weight": round(w_a, 3), "value": 0.0, "contribution": 0.0},
            "freshness": {"weight": round(w_f, 3), "value": 0.0, "contribution": 0.0},
        },
    }


async def gather_dashboard(session: AsyncSession) -> dict[str, Any]:
    """Aggregate current compliance posture, trust score, ledger state, and run history."""
    runs = await gather_run_history(session)
    ledger_ok, ledger_errors, ledger_entries = await sync_and_verify_ledger(session)
    ledger_info: dict[str, Any] = {
        "entry_count": len(ledger_entries),
        "verification_ok": ledger_ok,
        "merkle_root": ledger_entries[-1].merkle_root if ledger_entries else "",
    }
    if ledger_errors:
        ledger_info["errors"] = [
            {"seq": err.seq, "reason": err.reason} for err in ledger_errors
        ]

    if not runs:
        return {
            "status": "cold_start",
            "message": "No evidence collected yet. POST /evidence/collect to begin.",
            "trust_score": _zero_trust_score(),
            "most_recent_run": None,
            "summary": {
                "total_runs": 0,
                "total_checks": 0,
                "avg_compliance": 0.0,
                "critical_risks": 0,
                "high_risks": 0,
                "pending_approvals": 0,
            },
            "risk_breakdown": {"critical": 0, "high": 0, "medium": 0, "low": 0},
            "ledger": ledger_info,
            "runs": [],
        }

    most_recent = runs[0]
    recent_run_id = most_recent["run_id"]

    risk_breakdown = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    risk_result = await session.execute(
        select(RiskScore.level, func.count(RiskScore.id))
        .join(Check, RiskScore.check_id == Check.id)
        .where(Check.run_id == recent_run_id)
        .group_by(RiskScore.level)
    )
    for level, cnt in risk_result.all():
        if level in risk_breakdown:
            risk_breakdown[level] = int(cnt)

    decisions_needed = most_recent["failed"] + most_recent["errors"]
    decisions_made = decisions_needed - most_recent["pending_approvals"]
    approval_ratio = (
        decisions_made / decisions_needed if decisions_needed > 0 else 1.0
    )

    collected_dt = datetime.fromisoformat(most_recent["collected_at"])
    if collected_dt.tzinfo is None:
        collected_dt = collected_dt.replace(tzinfo=timezone.utc)
    freshness_days = max(
        0.0,
        (datetime.now(timezone.utc) - collected_dt).total_seconds() / 86400.0,
    )

    trust_score = compute_trust_score(
        compliance_pct=most_recent["compliance_pct"],
        ledger_ok=ledger_ok,
        approval_ratio=approval_ratio,
        freshness_days=freshness_days,
    )

    avg_compliance = round(
        sum(run["compliance_pct"] for run in runs) / len(runs),
        1,
    )

    return {
        "status": "active",
        "trust_score": trust_score,
        "most_recent_run": {
            "run_id": most_recent["run_id"],
            "framework_code": most_recent["framework_code"],
            "collected_at": most_recent["collected_at"],
            "compliance_pct": most_recent["compliance_pct"],
        },
        "summary": {
            "total_runs": len(runs),
            "total_checks": sum(run["total"] for run in runs),
            "avg_compliance": avg_compliance,
            "critical_risks": risk_breakdown["critical"],
            "high_risks": risk_breakdown["high"],
            "medium_risks": risk_breakdown["medium"],
            "low_risks": risk_breakdown["low"],
            "pending_approvals": sum(run["pending_approvals"] for run in runs),
        },
        "risk_breakdown": risk_breakdown,
        "ledger": ledger_info,
        "runs": runs,
    }

