"""Tests for YAML rule pack parsing, idempotent upserts, and cross-framework mapping."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Control, ControlMapping, Framework
from app.services.control_mapper import get_framework_summary, get_mappings_for_control
from app.services.rule_parser import load_mapping, load_rulepack


async def test_load_iso27001_rulepack(db_session: AsyncSession) -> None:
    """Loading iso27001.yaml inserts the ISO27001 framework and its 6 controls."""
    framework = await load_rulepack(db_session, "iso27001.yaml")
    assert framework.code == "ISO27001"
    assert framework.name == "ISO/IEC 27001:2022"

    result = await db_session.execute(
        select(Control).where(Control.framework_id == framework.id)
    )
    controls = result.scalars().all()
    assert len(controls) == 6

    a51 = next(c for c in controls if c.code == "A.5.1")
    assert a51.criticality == 5
    assert a51.evidence_kind == "github_file"
    assert a51.evidence_spec["path"] == "SECURITY.md"


async def test_load_dpdp_rulepack(db_session: AsyncSession) -> None:
    """Loading dpdp_act_2023.yaml inserts DPDP2023 and its 5 controls."""
    framework = await load_rulepack(db_session, "dpdp_act_2023.yaml")
    assert framework.code == "DPDP2023"

    result = await db_session.execute(
        select(Control).where(Control.framework_id == framework.id)
    )
    controls = result.scalars().all()
    assert len(controls) == 5

    s8 = next(c for c in controls if c.code == "§8")
    assert s8.criticality == 5


async def test_load_mapping(db_session: AsyncSession) -> None:
    """Loading mapping.yaml inserts 4 cross-framework control mappings."""
    await load_rulepack(db_session, "iso27001.yaml")
    await load_rulepack(db_session, "dpdp_act_2023.yaml")
    mappings = await load_mapping(db_session, "mapping.yaml")
    assert len(mappings) == 4

    result = await db_session.execute(select(ControlMapping))
    all_mappings = result.scalars().all()
    assert any(m.similarity == 0.85 for m in all_mappings)


async def test_get_mappings_for_control(db_session: AsyncSession) -> None:
    """get_mappings_for_control resolves ISO27001 A.5.1 to DPDP2023 §8."""
    await load_rulepack(db_session, "iso27001.yaml")
    await load_rulepack(db_session, "dpdp_act_2023.yaml")
    await load_mapping(db_session, "mapping.yaml")

    result = await db_session.execute(
        select(Control)
        .join(Framework, Control.framework_id == Framework.id)
        .where(Framework.code == "ISO27001", Control.code == "A.5.1")
    )
    a51 = result.scalar_one()

    mappings = await get_mappings_for_control(db_session, a51.id)
    assert len(mappings) >= 1
    dpdp_map = next(m for m in mappings if m["other_framework_code"] == "DPDP2023")
    assert dpdp_map["other_control_code"] == "§8"
    assert dpdp_map["similarity"] == 0.85


async def test_idempotent_load(db_session: AsyncSession) -> None:
    """Reloading the same rule pack updates in place without duplicating rows."""
    await load_rulepack(db_session, "iso27001.yaml")
    await load_rulepack(db_session, "iso27001.yaml")

    fw_result = await db_session.execute(
        select(Framework).where(Framework.code == "ISO27001")
    )
    frameworks = fw_result.scalars().all()
    assert len(frameworks) == 1

    ctrl_result = await db_session.execute(
        select(Control)
        .join(Framework, Control.framework_id == Framework.id)
        .where(Framework.code == "ISO27001")
    )
    controls = ctrl_result.scalars().all()
    assert len(controls) == 6

    summary = await get_framework_summary(db_session)
    assert summary == [
        {
            "id": frameworks[0].id,
            "code": "ISO27001",
            "name": "ISO/IEC 27001:2022",
            "version": "2022",
            "description": frameworks[0].description,
            "control_count": 6,
        }
    ]

