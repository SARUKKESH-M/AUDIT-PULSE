"""Tests for dashboard posture, trust score, run history, drift detection, and errors."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models.db import Check
from app.services.approval import approve_check
from app.services.drift_service import compare_runs
from app.services.evaluator import evaluate_evidence
from app.services.github_adapter import collect_evidence_for_framework
from app.services.rule_parser import load_rulepack
from app.services.summary_service import (
    compute_trust_score,
    gather_dashboard,
    gather_run_history,
)


async def _full_run(db_session: AsyncSession, framework: str = "ISO27001") -> str:
    """Load framework rulepack, collect mock evidence, evaluate checks, return run_id."""
    pack = {"ISO27001": "iso27001.yaml", "DPDP2023": "dpdp_act_2023.yaml"}[framework]
    await load_rulepack(db_session, pack)
    evidence_list = await collect_evidence_for_framework(
        db_session,
        "test/demo-repo",
        framework,
    )
    run_id = evidence_list[0].run_id
    await evaluate_evidence(db_session, run_id)
    return run_id


async def test_dashboard_cold_start_and_active(db_session: AsyncSession) -> None:
    """Dashboard returns cold_start when empty and active posture after a run."""
    cold = await gather_dashboard(db_session)
    assert cold["status"] == "cold_start"
    assert cold["trust_score"]["score"] == 0.0
    assert cold["runs"] == []

    run_id = await _full_run(db_session, "ISO27001")
    active = await gather_dashboard(db_session)
    assert active["status"] == "active"
    assert active["most_recent_run"]["run_id"] == run_id
    assert active["summary"]["total_runs"] == 1
    assert active["summary"]["avg_compliance"] == 66.7
    assert active["risk_breakdown"]["high"] == 1
    assert active["risk_breakdown"]["medium"] == 1
    assert active["risk_breakdown"]["critical"] == 0
    assert active["ledger"]["verification_ok"] is True


async def test_trust_score_and_approval_boost(db_session: AsyncSession) -> None:
    """Trust score reflects compliance, ledger, approvals, and freshness."""
    pure = compute_trust_score(100.0, True, 1.0, 0.0)
    assert pure["score"] == 100.0
    assert pure["grade"] == "A"

    run_id = await _full_run(db_session, "ISO27001")
    dashboard = await gather_dashboard(db_session)
    ts = dashboard["trust_score"]
    assert 0 <= ts["score"] <= 100
    assert ts["grade"] in ("A", "B", "C", "D", "F")
    total_contribution = sum(c["contribution"] for c in ts["components"].values())
    assert abs(total_contribution - ts["score"]) < 1.0
    assert ts["score"] == 66.7

    result = await db_session.execute(
        select(Check).where(Check.run_id == run_id, Check.status == "fail")
    )
    failed_check = result.scalars().first()
    assert failed_check is not None
    await approve_check(db_session, failed_check.id, "alice", "approved", "Fixed.")

    updated = await gather_dashboard(db_session)
    ts_after = updated["trust_score"]
    assert ts_after["score"] == 76.7
    assert ts_after["grade"] in ("A", "B", "C")


async def test_run_history(db_session: AsyncSession) -> None:
    """Run history lists evaluation cycles ordered most-recent-first."""
    await _full_run(db_session, "ISO27001")
    run2 = await _full_run(db_session, "DPDP2023")

    history = await gather_run_history(db_session)
    assert len(history) == 2
    assert history[0]["run_id"] == run2
    assert history[0]["framework_code"] == "DPDP2023"
    assert history[0]["compliance_pct"] == 40.0
    assert history[1]["framework_code"] == "ISO27001"


async def test_drift_detection_no_change(db_session: AsyncSession) -> None:
    """Comparing two identical ISO27001 runs reports zero drift."""
    run_a = await _full_run(db_session, "ISO27001")
    run_b = await _full_run(db_session, "ISO27001")

    report = await compare_runs(db_session, run_a, run_b)
    assert report["drift_detected"] is False
    assert report["summary"]["unchanged"] == 6
    assert report["summary"]["improvements"] == 0
    assert report["summary"]["regressions"] == 0


async def test_drift_with_simulated_change(db_session: AsyncSession) -> None:
    """Flipping a passing check to fail in run_b is detected as a regression."""
    run_a = await _full_run(db_session, "ISO27001")
    run_b = await _full_run(db_session, "ISO27001")

    result = await db_session.execute(
        select(Check).where(Check.run_id == run_b, Check.status == "pass")
    )
    pass_check = result.scalars().first()
    assert pass_check is not None
    pass_check.status = "fail"
    pass_check.reason = "Simulated regression: file removed."
    await db_session.commit()

    report = await compare_runs(db_session, run_a, run_b)
    assert report["drift_detected"] is True
    assert report["summary"]["regressions"] == 1
    assert report["summary"]["unchanged"] == 5

    regression = next(
        c for c in report["changes"] if c["direction"] == "regression"
    )
    assert regression["status_a"] == "pass"
    assert regression["status_b"] == "fail"


async def test_centralized_error_shape(db_session: AsyncSession) -> None:
    """HTTPException errors return the standardized {error, detail, status_code} JSON."""
    assert db_session is not None
    client = TestClient(app)
    response = client.post(
        "/checks/99999/approve",
        json={"approver": "x", "decision": "approved", "comment": ""},
    )
    assert response.status_code == 400
    assert response.json() == {
        "error": "HTTPException",
        "detail": "check 99999 not found",
        "status_code": 400,
    }

