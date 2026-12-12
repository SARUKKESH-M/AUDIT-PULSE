"""Query helpers for compliance frameworks and cross-framework control mappings."""

from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Control, ControlMapping, Framework


async def get_mappings_for_control(
    session: AsyncSession,
    control_id: int,
) -> list[dict[str, Any]]:
    """Return bidirectional enriched cross-framework mappings for a control."""
    result = await session.execute(
        select(ControlMapping).where(
            or_(
                ControlMapping.control_id == control_id,
                ControlMapping.mapped_control_id == control_id,
            )
        )
    )
    mappings = result.scalars().all()
    if not mappings:
        return []

    control_ids = {
        cid for m in mappings for cid in (m.control_id, m.mapped_control_id)
    }
    ctrl_result = await session.execute(
        select(Control, Framework)
        .join(Framework, Control.framework_id == Framework.id)
        .where(Control.id.in_(control_ids))
    )
    by_id: dict[int, tuple[Control, Framework]] = {
        ctrl.id: (ctrl, fw) for ctrl, fw in ctrl_result.all()
    }

    enriched: list[dict[str, Any]] = []
    for mapping in mappings:
        if mapping.control_id == control_id:
            this_id = mapping.control_id
            other_id = mapping.mapped_control_id
        else:
            this_id = mapping.mapped_control_id
            other_id = mapping.control_id

        this_ctrl, this_fw = by_id[this_id]
        other_ctrl, other_fw = by_id[other_id]
        enriched.append(
            {
                "mapping_id": mapping.id,
                "this_control_id": this_ctrl.id,
                "this_control_code": this_ctrl.code,
                "this_framework_code": this_fw.code,
                "other_control_id": other_ctrl.id,
                "other_control_code": other_ctrl.code,
                "other_framework_code": other_fw.code,
                "other_control_title": other_ctrl.title,
                "similarity": mapping.similarity,
                "note": mapping.note,
            }
        )
    return enriched


async def get_framework_summary(session: AsyncSession) -> list[dict[str, Any]]:
    """Return all frameworks ordered by code with their control counts."""
    result = await session.execute(
        select(Framework, func.count(Control.id))
        .outerjoin(Control, Control.framework_id == Framework.id)
        .group_by(Framework.id)
        .order_by(Framework.code.asc())
    )
    return [
        {
            "id": fw.id,
            "code": fw.code,
            "name": fw.name,
            "version": fw.version,
            "description": fw.description,
            "control_count": int(control_count),
        }
        for fw, control_count in result.all()
    ]

