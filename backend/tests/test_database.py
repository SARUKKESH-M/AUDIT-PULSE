"""CRUD smoke tests across the AuditPulse ORM entity chain."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Approval, Check, Control, Evidence, Framework, RiskScore


async def test_create_framework_and_query(db_session: AsyncSession) -> None:
    """Create a Framework row and query it back by code."""
    fw = Framework(code="ISO27001", name="ISO/IEC 27001:2022", version="2022")
    db_session.add(fw)
    await db_session.commit()
    await db_session.refresh(fw)

    result = await db_session.execute(
        select(Framework).where(Framework.code == "ISO27001")
    )
    fetched = result.scalar_one()
    assert fetched.id > 0
    assert fetched.name == "ISO/IEC 27001:2022"


async def test_create_control_links_to_framework(db_session: AsyncSession) -> None:
    """Create a Control linked to a Framework and verify its relationship."""
    fw = Framework(code="ISO27001", name="ISO/IEC 27001:2022", version="2022")
    db_session.add(fw)
    await db_session.commit()
    await db_session.refresh(fw)

    ctrl = Control(
        framework_id=fw.id,
        code="A.5.1",
        title="Policies for information security",
        evidence_kind="github_file",
        evidence_spec={
            "path": "SECURITY.md",
            "description": "Security policy file",
        },
    )
    db_session.add(ctrl)
    await db_session.commit()
    await db_session.refresh(ctrl, attribute_names=["framework"])

    assert ctrl.id > 0
    assert ctrl.framework.code == "ISO27001"


async def test_create_evidence_for_control(db_session: AsyncSession) -> None:
    """Create Evidence tied to a Control and verify its parent relationship."""
    fw = Framework(code="ISO27001", name="ISO/IEC 27001:2022", version="2022")
    db_session.add(fw)
    await db_session.commit()
    await db_session.refresh(fw)

    ctrl = Control(
        framework_id=fw.id,
        code="A.5.1",
        title="Policies for information security",
    )
    db_session.add(ctrl)
    await db_session.commit()
    await db_session.refresh(ctrl)

    ev = Evidence(
        source="github:test/repo",
        control_id=ctrl.id,
        spec_kind="github_file",
        status="present",
        content_hash="abc123def",
        run_id="run-001",
    )
    db_session.add(ev)
    await db_session.commit()
    await db_session.refresh(ev, attribute_names=["control"])

    assert ev.id > 0
    assert ev.control.code == "A.5.1"


async def test_create_check_with_evidence_and_risk_score(
    db_session: AsyncSession,
) -> None:
    """Create Check and RiskScore linked to Control and Evidence."""
    fw = Framework(code="ISO27001", name="ISO/IEC 27001:2022", version="2022")
    db_session.add(fw)
    await db_session.commit()
    await db_session.refresh(fw)

    ctrl = Control(
        framework_id=fw.id,
        code="A.5.1",
        title="Policies for information security",
    )
    db_session.add(ctrl)
    await db_session.commit()
    await db_session.refresh(ctrl)

    ev = Evidence(
        source="github:test/repo",
        control_id=ctrl.id,
        spec_kind="github_file",
        status="missing",
        run_id="run-001",
    )
    db_session.add(ev)
    await db_session.commit()
    await db_session.refresh(ev)

    check = Check(
        control_id=ctrl.id,
        evidence_id=ev.id,
        status="fail",
        reason="SECURITY.md not found in repo root",
        run_id="run-001",
    )
    db_session.add(check)
    await db_session.commit()
    await db_session.refresh(check)

    risk = RiskScore(
        check_id=check.id,
        level="high",
        likelihood=0.7,
        impact=0.8,
        score=56.0,
        owner="compliance-lead",
        rationale="Missing security policy",
    )
    db_session.add(risk)
    await db_session.commit()
    await db_session.refresh(check, attribute_names=["risk_scores"])

    assert check.id > 0
    assert len(check.risk_scores) == 1
    assert check.risk_scores[0].level == "high"
    assert check.risk_scores[0].score == 56.0


async def test_create_approval_for_check(db_session: AsyncSession) -> None:
    """Create an Approval linked to a Check and verify the relationship."""
    fw = Framework(code="ISO27001", name="ISO/IEC 27001:2022", version="2022")
    db_session.add(fw)
    await db_session.commit()
    await db_session.refresh(fw)

    ctrl = Control(
        framework_id=fw.id,
        code="A.5.1",
        title="Policies for information security",
    )
    db_session.add(ctrl)
    await db_session.commit()
    await db_session.refresh(ctrl)

    check = Check(
        control_id=ctrl.id,
        status="fail",
        reason="SECURITY.md not found in repo root",
        run_id="run-001",
    )
    db_session.add(check)
    await db_session.commit()
    await db_session.refresh(check)

    approval = Approval(
        check_id=check.id,
        approver="alice",
        decision="approved",
        comment="Remediation accepted, evidence attached",
    )
    db_session.add(approval)
    await db_session.commit()
    await db_session.refresh(approval)
    await db_session.refresh(check, attribute_names=["approvals"])

    assert approval.id > 0
    assert len(check.approvals) == 1
    assert check.approvals[0].approver == "alice"

