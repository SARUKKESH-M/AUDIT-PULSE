"""End-to-end integration tests across rule loading, collection, evaluation, ledger, and export."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ledger import get_ledger
from app.models.db import Check
from app.services.approval import approve_check
from app.services.evaluator import evaluate_evidence
from app.services.exporter import generate_csv, generate_pdf
from app.services.github_adapter import collect_evidence_for_framework
from app.services.report_service import gather_report_data
from app.services.rule_parser import load_rulepack
from app.services.summary_service import gather_dashboard


async def test_full_pipeline_iso27001_end_to_end(db_session: AsyncSession) -> None:
    """Load, collect, evaluate, approve, export CSV/PDF, and verify ledger."""
    await load_rulepack(db_session, "iso27001.yaml")
    evidence = await collect_evidence_for_framework(
        db_session,
        "test/demo-repo",
        "ISO27001",
    )
    assert len(evidence) == 6

    run_id = evidence[0].run_id
    checks = await evaluate_evidence(db_session, run_id)
    assert len(checks) == 6
    assert sum(1 for c in checks if c.status == "pass") == 4
    assert sum(1 for c in checks if c.status == "fail") == 2

    persisted = await db_session.execute(
        select(Check).where(Check.run_id == run_id)
    )
    assert len(persisted.scalars().all()) == 6

    failed = next(c for c in checks if c.status == "fail")
    approval = await approve_check(
        db_session,
        failed.id,
        "alice",
        "approved",
        "Remediation planned.",
    )
    assert approval.ledger_seq is not None

    report = await gather_report_data(db_session, run_id)
    assert report["summary"]["total"] == 6
    assert report["summary"]["passed"] == 4
    assert report["summary"]["failed"] == 2
    assert report["summary"]["compliance_pct"] == 66.7

    csv_text = generate_csv(report)
    assert len(csv_text.strip().split("\n")) == 7

    pdf_bytes = generate_pdf(report)
    assert pdf_bytes[:4] == b"%PDF"
    assert len(pdf_bytes) > 2000

    ledger = get_ledger()
    assert len(ledger) == 7
    ok, errors = ledger.verify()
    assert ok is True
    assert errors == []


async def test_full_pipeline_both_frameworks_dashboard(
    db_session: AsyncSession,
) -> None:
    """Running both ISO27001 and DPDP2023 populates dashboard aggregates."""
    await load_rulepack(db_session, "iso27001.yaml")
    await load_rulepack(db_session, "dpdp_act_2023.yaml")

    ev1 = await collect_evidence_for_framework(
        db_session,
        "test/demo-repo",
        "ISO27001",
    )
    await evaluate_evidence(db_session, ev1[0].run_id)

    ev2 = await collect_evidence_for_framework(
        db_session,
        "test/demo-repo",
        "DPDP2023",
    )
    await evaluate_evidence(db_session, ev2[0].run_id)

    dashboard = await gather_dashboard(db_session)
    assert dashboard["status"] == "active"
    assert dashboard["summary"]["total_runs"] == 2
    assert dashboard["summary"]["total_checks"] == 11
    assert len(dashboard["runs"]) == 2
    assert dashboard["ledger"]["verification_ok"] is True
    assert dashboard["ledger"]["entry_count"] == 11
    assert dashboard["trust_score"]["score"] > 0


async def test_ledger_tamper_detection_in_full_pipeline(
    db_session: AsyncSession,
) -> None:
    """Tampering with a ledger entry after a full pipeline run is detected."""
    await load_rulepack(db_session, "iso27001.yaml")
    evidence = await collect_evidence_for_framework(
        db_session,
        "test/demo-repo",
        "ISO27001",
    )
    await evaluate_evidence(db_session, evidence[0].run_id)

    ledger = get_ledger()
    assert len(ledger) == 6
    ok, _ = ledger.verify()
    assert ok is True

    ledger._tamper_for_demo(2)
    ok, errors = ledger.verify()
    assert ok is False
    assert any(err.seq == 2 for err in errors)
