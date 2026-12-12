"""Unit and integration tests for the GitHub evidence adapter."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Control, Evidence, Framework
from app.services.github_adapter import GitHubAdapter, collect_evidence_for_framework
from app.services.rule_parser import load_rulepack


async def _make_control(
    db_session: AsyncSession,
    kind: str,
    spec: dict[str, Any],
) -> Control:
    """Create a temporary Framework and Control row for adapter tests."""
    fw = Framework(code="TESTFW", name="Test Framework", version="1")
    db_session.add(fw)
    await db_session.flush()
    ctrl = Control(
        framework_id=fw.id,
        code="T.1",
        title="Test control",
        criticality=3,
        evidence_kind=kind,
        evidence_spec=spec,
    )
    db_session.add(ctrl)
    await db_session.flush()
    return ctrl


async def test_mock_collect_github_file_present(db_session: AsyncSession) -> None:
    """Mock adapter returns present and a SHA-256 hash for SECURITY.md."""
    ctrl = await _make_control(
        db_session,
        "github_file",
        {"path": "SECURITY.md", "description": "Security policy"},
    )
    adapter = GitHubAdapter(token="")
    ev = await adapter.collect_for_control("test/repo", ctrl, "run-test-001")

    assert ev.status == "present"
    assert len(ev.content_hash) == 64
    assert ev.raw["path"] == "SECURITY.md"
    assert ev.run_id == "run-test-001"


async def test_mock_collect_github_file_missing(db_session: AsyncSession) -> None:
    """Mock adapter returns missing for files outside MOCK_FILE_RESULTS."""
    ctrl = await _make_control(
        db_session,
        "github_file",
        {"path": "docs/threat-model.md", "description": "Threat model"},
    )
    adapter = GitHubAdapter(token="")
    ev = await adapter.collect_for_control("test/repo", ctrl, "run-test-002")

    assert ev.status == "missing"
    assert ev.content_hash == ""
    assert "not found" in ev.detail


async def test_mock_collect_branch_protection(db_session: AsyncSession) -> None:
    """Mock adapter reports main branch protection as present."""
    ctrl = await _make_control(
        db_session,
        "github_branch_protection",
        {"branch": "main", "description": "Branch protection"},
    )
    adapter = GitHubAdapter(token="")
    ev = await adapter.collect_for_control("test/repo", ctrl, "run-test-003")

    assert ev.status == "present"
    assert ev.raw["protected"] is True
    assert len(ev.content_hash) == 64


async def test_mock_collect_document_missing(db_session: AsyncSession) -> None:
    """Mock adapter marks manual document controls as missing."""
    ctrl = await _make_control(
        db_session,
        "document",
        {"doc_text": "Some document", "description": "Manual doc"},
    )
    adapter = GitHubAdapter(token="")
    ev = await adapter.collect_for_control("test/repo", ctrl, "run-test-004")

    assert ev.status == "missing"
    assert ev.content_hash == ""
    assert "manual upload" in ev.detail


async def test_collect_evidence_for_framework(db_session: AsyncSession) -> None:
    """Full ISO27001 collection persists 4 present and 2 missing rows under one run_id."""
    await load_rulepack(db_session, "iso27001.yaml")
    evidence_list = await collect_evidence_for_framework(
        db_session,
        "test/demo-repo",
        "ISO27001",
    )

    assert len(evidence_list) == 6
    present = [e for e in evidence_list if e.status == "present"]
    missing = [e for e in evidence_list if e.status == "missing"]
    assert len(present) == 4
    assert len(missing) == 2

    run_ids = {e.run_id for e in evidence_list}
    assert len(run_ids) == 1
    run_id = run_ids.pop()
    assert run_id.startswith("run-")
    assert all(e.id is not None and e.id > 0 for e in evidence_list)

    persisted = await db_session.execute(
        select(Evidence).where(Evidence.run_id == run_id)
    )
    assert len(persisted.scalars().all()) == 6

