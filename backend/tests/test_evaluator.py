"""Tests for policy evaluation, risk scoring, ledger integration, and approvals."""

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ledger import get_ledger
from app.models.db import Approval, Check, Evidence, RiskScore
from app.services.approval import approve_check
from app.services.evaluator import evaluate_evidence
from app.services.github_adapter import collect_evidence_for_framework
from app.services.rule_parser import load_rulepack


async def _setup_and_collect(db_session: AsyncSession) -> str:
    """Load ISO27001 rule pack, collect mock evidence, and return run_id."""
    await load_rulepack(db_session, "iso27001.yaml")
    evidence_list = await collect_evidence_for_framework(
        db_session,
        "test/repo",
        "ISO27001",
    )
    return evidence_list[0].run_id


async def test_evaluate_creates_checks_with_correct_statuses(
    db_session: AsyncSession,
) -> None:
    """Evaluating ISO27001 mock evidence creates 4 pass and 2 fail checks."""
    run_id = await _setup_and_collect(db_session)
    checks = await evaluate_evidence(db_session, run_id)

    assert len(checks) == 6
    passed = [c for c in checks if c.status == "pass"]
    failed = [c for c in checks if c.status == "fail"]
    assert len(passed) == 4
    assert len(failed) == 2
    assert all(c.reason for c in checks)

    ev_result = await db_session.execute(
        select(Evidence).where(Evidence.run_id == run_id)
    )
    assert len(ev_result.scalars().all()) == 6
    check_result = await db_session.execute(
        select(Check).where(Check.run_id == run_id)
    )
    assert len(check_result.scalars().all()) == 6


async def test_failed_checks_get_risk_scores(db_session: AsyncSession) -> None:
    """Only failed or errored checks receive RiskScore records with SLAs."""
    run_id = await _setup_and_collect(db_session)
    await evaluate_evidence(db_session, run_id)

    result = await db_session.execute(select(RiskScore))
    risk_scores = result.scalars().all()
    assert len(risk_scores) == 2
    for rs in risk_scores:
        assert rs.level in ("low", "medium", "high", "critical")
        assert rs.owner == "compliance-lead"
        assert rs.due_date is not None
        assert rs.rationale != ""
        assert 0 <= rs.score <= 100


async def test_checks_are_written_to_ledger(db_session: AsyncSession) -> None:
    """Every evaluated check is appended to the ledger with a valid seq."""
    run_id = await _setup_and_collect(db_session)
    checks = await evaluate_evidence(db_session, run_id)

    assert all(c.ledger_seq is not None and c.ledger_seq >= 0 for c in checks)
    ledger = get_ledger()
    assert len(ledger) == 6
    entries = ledger.all_entries()
    assert all(e.payload_type == "check" for e in entries)

    ok, errors = ledger.verify()
    assert ok
    assert errors == []


async def test_approve_check_writes_to_ledger(db_session: AsyncSession) -> None:
    """Human approval persists an Approval row and appends an approval ledger entry."""
    run_id = await _setup_and_collect(db_session)
    checks = await evaluate_evidence(db_session, run_id)

    failed_check = next(c for c in checks if c.status == "fail")
    approval = await approve_check(
        db_session,
        failed_check.id,
        "alice",
        "approved",
        "Remediation plan accepted.",
    )
    assert approval.id > 0
    assert approval.decision == "approved"
    assert approval.ledger_seq is not None

    persisted = await db_session.execute(
        select(Approval).where(Approval.check_id == failed_check.id)
    )
    assert persisted.scalar_one().approver == "alice"

    ledger = get_ledger()
    assert len(ledger) == 7
    approval_entries = [
        e for e in ledger.all_entries() if e.payload_type == "approval"
    ]
    assert len(approval_entries) == 1

    ok, errors = ledger.verify()
    assert ok
    assert errors == []


async def test_cannot_approve_twice(db_session: AsyncSession) -> None:
    """Submitting a second approval for the same check raises ValueError."""
    run_id = await _setup_and_collect(db_session)
    checks = await evaluate_evidence(db_session, run_id)

    failed_check = next(c for c in checks if c.status == "fail")
    await approve_check(
        db_session,
        failed_check.id,
        "alice",
        "approved",
        "First approval.",
    )
    with pytest.raises(ValueError, match="already has an approval"):
        await approve_check(
            db_session,
            failed_check.id,
            "bob",
            "rejected",
            "Second attempt.",
        )


async def test_evaluate_nonexistent_run_raises(db_session: AsyncSession) -> None:
    """Evaluating an unknown run_id raises ValueError."""
    with pytest.raises(ValueError, match="no evidence found"):
        await evaluate_evidence(db_session, "run-does-not-exist")

