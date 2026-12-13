"""Error-path and boundary tests across AuditPulse services."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.approval import approve_check
from app.services.drift_service import compare_runs
from app.services.evaluator import evaluate_evidence
from app.services.github_adapter import collect_evidence_for_framework
from app.services.report_service import gather_report_data


async def test_collect_evidence_nonexistent_framework(
    db_session: AsyncSession,
) -> None:
    """Collecting evidence for an unknown framework raises ValueError."""
    with pytest.raises(ValueError, match="framework"):
        await collect_evidence_for_framework(
            db_session,
            "test/repo",
            "NONEXISTENT",
        )


async def test_evaluate_nonexistent_run_id(db_session: AsyncSession) -> None:
    """Evaluating an unknown run_id raises ValueError."""
    with pytest.raises(ValueError, match="no evidence found"):
        await evaluate_evidence(db_session, "run-does-not-exist-12345")


async def test_approve_nonexistent_check(db_session: AsyncSession) -> None:
    """Approving an unknown check ID raises ValueError."""
    with pytest.raises(ValueError, match="check 99999 not found"):
        await approve_check(db_session, 99999, "alice", "approved", "comment")


async def test_export_nonexistent_run(db_session: AsyncSession) -> None:
    """Gathering report data for an unknown run_id raises ValueError."""
    with pytest.raises(ValueError, match="no checks found"):
        await gather_report_data(db_session, "run-does-not-exist-67890")


async def test_drift_nonexistent_runs(db_session: AsyncSession) -> None:
    """Comparing unknown run IDs raises ValueError."""
    with pytest.raises(ValueError, match="has no checks"):
        await compare_runs(db_session, "run-fake-a", "run-fake-b")
