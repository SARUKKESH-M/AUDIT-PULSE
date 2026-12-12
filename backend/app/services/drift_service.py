"""Compliance drift detection across two evaluation runs."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Check, Control


def _classify_change(
    status_a: str | None,
    status_b: str | None,
) -> tuple[str, str]:
    """Return (change_type, direction) for a control between run_a and run_b."""
    if status_a is not None and status_b is not None:
        if status_a == status_b:
            return ("unchanged", "none")
        if status_a in ("fail", "error") and status_b == "pass":
            return ("status_changed", "improvement")
        if status_a == "pass" and status_b in ("fail", "error"):
            return ("status_changed", "regression")
        return ("status_changed", "none")

    if status_a is not None and status_b is None:
        return ("removed", "improvement")

    if status_b == "pass":
        return ("added", "improvement")
    if status_b in ("fail", "error"):
        return ("added", "regression")
    return ("added", "none")


async def _load_run_checks(
    session: AsyncSession,
    run_id: str,
) -> dict[str, tuple[Check, Control]]:
    """Load checks for run_id indexed by control code."""
    result = await session.execute(
        select(Check, Control)
        .join(Control, Check.control_id == Control.id)
        .where(Check.run_id == run_id)
    )
    rows = result.all()
    if not rows:
        raise ValueError(f"run {run_id} has no checks")
    return {control.code: (check, control) for check, control in rows}


async def compare_runs(
    session: AsyncSession,
    run_a: str,
    run_b: str,
) -> dict[str, Any]:
    """Compare two evaluation runs by control code and report improvements/regressions."""
    a_map = await _load_run_checks(session, run_a)
    b_map = await _load_run_checks(session, run_b)

    all_codes = sorted(set(a_map) | set(b_map))
    changes: list[dict[str, Any]] = []

    for code in all_codes:
        entry_a = a_map.get(code)
        entry_b = b_map.get(code)
        status_a = entry_a[0].status if entry_a is not None else None
        status_b = entry_b[0].status if entry_b is not None else None
        control = entry_b[1] if entry_b is not None else entry_a[1]

        change_type, direction = _classify_change(status_a, status_b)
        changes.append(
            {
                "control_code": code,
                "control_title": control.title,
                "change_type": change_type,
                "status_a": status_a or "",
                "status_b": status_b or "",
                "direction": direction,
            }
        )

    improvements = sum(1 for c in changes if c["direction"] == "improvement")
    regressions = sum(1 for c in changes if c["direction"] == "regression")
    unchanged = sum(1 for c in changes if c["change_type"] == "unchanged")

    return {
        "run_a": run_a,
        "run_b": run_b,
        "drift_detected": (improvements + regressions) > 0,
        "summary": {
            "total_compared": len(all_codes),
            "improvements": improvements,
            "regressions": regressions,
            "unchanged": unchanged,
        },
        "changes": changes,
    }

