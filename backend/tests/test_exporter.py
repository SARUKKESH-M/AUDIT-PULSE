"""Tests for audit report data aggregation and CSV/PDF export generation."""

import csv
import io

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.evaluator import evaluate_evidence
from app.services.exporter import generate_csv, generate_pdf
from app.services.github_adapter import collect_evidence_for_framework
from app.services.report_service import gather_report_data
from app.services.rule_parser import load_rulepack


async def _setup_full_flow(db_session: AsyncSession) -> str:
    """Load ISO27001 rules, collect mock evidence, evaluate checks, return run_id."""
    await load_rulepack(db_session, "iso27001.yaml")
    evidence_list = await collect_evidence_for_framework(
        db_session,
        "test/demo-repo",
        "ISO27001",
    )
    run_id = evidence_list[0].run_id
    await evaluate_evidence(db_session, run_id)
    return run_id


async def test_gather_report_data_summary(db_session: AsyncSession) -> None:
    """Report summary aggregates pass/fail counts, compliance %, and pending approvals."""
    run_id = await _setup_full_flow(db_session)
    report = await gather_report_data(db_session, run_id)

    assert report["run_id"] == run_id
    assert report["summary"]["total"] == 6
    assert report["summary"]["passed"] == 4
    assert report["summary"]["failed"] == 2
    assert report["summary"]["compliance_pct"] == 66.7
    assert report["summary"]["pending_approvals"] == 2
    assert report["framework_code"] == "ISO27001"
    assert report["repo"] == "test/demo-repo"


async def test_generate_csv(db_session: AsyncSession) -> None:
    """CSV output includes header plus 6 rows and expected compliance fields."""
    run_id = await _setup_full_flow(db_session)
    report = await gather_report_data(db_session, run_id)
    csv_content = generate_csv(report)

    lines = csv_content.strip().split("\n")
    assert len(lines) == 7
    header = lines[0].lower()
    assert "framework" in header
    assert "status" in header
    assert "risk_level" in header
    assert "ledger_seq" in header
    assert "ISO27001" in csv_content
    assert "A.5.1" in csv_content


async def test_generate_pdf(db_session: AsyncSession) -> None:
    """PDF output is non-trivial and carries valid PDF header and EOF markers."""
    run_id = await _setup_full_flow(db_session)
    report = await gather_report_data(db_session, run_id)
    pdf_bytes = generate_pdf(report)

    assert len(pdf_bytes) > 2000
    assert pdf_bytes[:4] == b"%PDF"
    assert b"%%EOF" in pdf_bytes[-1024:]


async def test_csv_contains_risk_info(db_session: AsyncSession) -> None:
    """CSV rows for failed checks include risk levels and numeric risk scores."""
    run_id = await _setup_full_flow(db_session)
    report = await gather_report_data(db_session, run_id)
    csv_content = generate_csv(report)

    assert (
        "medium" in csv_content
        or "high" in csv_content
        or "critical" in csv_content
    )
    rows = list(csv.DictReader(io.StringIO(csv_content)))
    risk_rows = [
        row
        for row in rows
        if row["risk_level"] in ("medium", "high", "critical", "low")
    ]
    assert len(risk_rows) == 2
    assert all(float(row["risk_score"]) > 0 for row in risk_rows)


async def test_report_data_includes_ledger_info(db_session: AsyncSession) -> None:
    """Report dictionary embeds verified ledger entry count and Merkle root."""
    run_id = await _setup_full_flow(db_session)
    report = await gather_report_data(db_session, run_id)
    ledger = report["ledger"]

    assert ledger["entry_count"] == 6
    assert ledger["verification_ok"] is True
    assert len(ledger["merkle_root"]) == 64
    assert ledger["errors"] == []

