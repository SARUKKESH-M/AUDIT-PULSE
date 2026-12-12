"""Deterministic risk scoring for failed or errored compliance checks."""

from datetime import date, timedelta

from app.models.db import Check, Control, RiskScore

_SLA_DAYS: dict[str, int] = {
    "critical": 3,
    "high": 7,
    "medium": 14,
    "low": 30,
}


def compute_risk_score(check: Check, control: Control) -> RiskScore:
    """Compute a RiskScore row from check status and control criticality."""
    impact = control.criticality / 5.0
    if check.status == "fail":
        likelihood = 0.6
    elif check.status == "error":
        likelihood = 0.3
    else:
        likelihood = 0.1

    score = round(likelihood * impact * 100, 1)
    if score >= 55:
        level = "critical"
    elif score >= 40:
        level = "high"
    elif score >= 20:
        level = "medium"
    else:
        level = "low"

    sla_days = _SLA_DAYS[level]
    due_date = date.today() + timedelta(days=sla_days)
    rationale = (
        f"Control {control.code} ({control.title}) status: {check.status}. "
        f"Criticality {control.criticality}/5. "
        f"Likelihood {likelihood:.1f}, impact {impact:.1f}. "
        f"Score {score} → {level}. Remediation due in {sla_days} days."
    )

    return RiskScore(
        check_id=check.id,
        level=level,
        likelihood=likelihood,
        impact=impact,
        score=score,
        owner="compliance-lead",
        due_date=due_date,
        rationale=rationale,
    )

