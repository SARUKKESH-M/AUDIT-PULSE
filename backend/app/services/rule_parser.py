"""YAML rule pack and cross-framework mapping parser."""

from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
import yaml

from app.models.db import Control, ControlMapping, Framework

RULES_DIR = Path(__file__).resolve().parent.parent / "rules"


def _resolve_rule_path(path: str | Path) -> Path:
    """Resolve a rule path canonically and enforce containment inside RULES_DIR."""
    raw = str(path)
    if not raw or "\x00" in raw:
        raise ValueError("Invalid rule file path.")

    rules_root = RULES_DIR.resolve()
    candidate = Path(raw)
    target = candidate if candidate.is_absolute() else rules_root / candidate
    try:
        resolved = target.resolve()
    except OSError as exc:
        raise ValueError("Invalid rule file path.") from exc

    if resolved == rules_root or not resolved.is_relative_to(rules_root):
        raise ValueError(
            "Invalid rule file path: must reside inside the rules directory."
        )
    return resolved


def _read_yaml(path: str | Path) -> dict[str, Any]:
    """Load a YAML file strictly contained within RULES_DIR."""
    resolved = _resolve_rule_path(path)
    if not resolved.exists():
        raise FileNotFoundError(f"Rule file not found: {resolved.name}")
    if not resolved.is_file():
        raise ValueError("Invalid rule file path: expected a YAML file.")
    with resolved.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping at top level in {resolved.name}")
    return data


async def _resolve_control(
    session: AsyncSession,
    framework_code: str,
    control_code: str,
) -> Control:
    """Resolve a Framework:Control reference to its ORM Control row."""
    result = await session.execute(
        select(Control)
        .join(Framework, Control.framework_id == Framework.id)
        .where(Framework.code == framework_code, Control.code == control_code)
    )
    control = result.scalar_one_or_none()
    if control is None:
        raise ValueError(
            f"control {framework_code}:{control_code} not found — load rule packs first"
        )
    return control


def _parse_control_ref(ref: str) -> tuple[str, str]:
    """Split a 'FRAMEWORK_CODE:CONTROL_CODE' string into its two components."""
    if not isinstance(ref, str) or ":" not in ref:
        raise ValueError(f"Invalid control reference {ref!r}; expected FRAMEWORK:CODE")
    framework_code, control_code = ref.split(":", 1)
    if not framework_code or not control_code:
        raise ValueError(f"Invalid control reference {ref!r}; expected FRAMEWORK:CODE")
    return framework_code, control_code


async def load_rulepack(session: AsyncSession, yaml_path: str | Path) -> Framework:
    """Parse a YAML rule pack and upsert its Framework and Controls."""
    data = _read_yaml(yaml_path)
    fw_data = data.get("framework")
    controls_data = data.get("controls")
    if not isinstance(fw_data, dict) or not isinstance(controls_data, list):
        raise ValueError("Rule pack must contain 'framework' dict and 'controls' list")

    for required in ("code", "name", "version"):
        if not fw_data.get(required):
            raise ValueError(f"Framework missing required field: {required}")

    fw_code = str(fw_data["code"])
    fw_name = str(fw_data["name"])
    fw_version = str(fw_data["version"])
    fw_description = str(fw_data.get("description", ""))

    result = await session.execute(select(Framework).where(Framework.code == fw_code))
    framework = result.scalar_one_or_none()
    if framework is None:
        framework = Framework(
            code=fw_code,
            name=fw_name,
            version=fw_version,
            description=fw_description,
        )
        session.add(framework)
    else:
        framework.name = fw_name
        framework.version = fw_version
        framework.description = fw_description

    await session.flush()

    for item in controls_data:
        if not isinstance(item, dict) or not item.get("code") or not item.get("title"):
            raise ValueError("Each control must be a dict with 'code' and 'title'")
        evidence = item.get("evidence")
        if evidence is None:
            evidence = {}
        if not isinstance(evidence, dict):
            raise ValueError(f"Control {item['code']} 'evidence' must be a dict")
        evidence_kind = str(evidence.get("kind", "github_file"))
        evidence_spec = {k: v for k, v in evidence.items() if k != "kind"}

        ctrl_code = str(item["code"])
        ctrl_title = str(item["title"])
        ctrl_desc = str(item.get("description", ""))
        ctrl_crit = int(item.get("criticality", 3))

        ctrl_res = await session.execute(
            select(Control).where(
                Control.framework_id == framework.id,
                Control.code == ctrl_code,
            )
        )
        control = ctrl_res.scalar_one_or_none()
        if control is None:
            control = Control(
                framework_id=framework.id,
                code=ctrl_code,
                title=ctrl_title,
                description=ctrl_desc,
                criticality=ctrl_crit,
                evidence_kind=evidence_kind,
                evidence_spec=evidence_spec,
            )
            session.add(control)
        else:
            control.title = ctrl_title
            control.description = ctrl_desc
            control.criticality = ctrl_crit
            control.evidence_kind = evidence_kind
            control.evidence_spec = evidence_spec

    await session.commit()
    await session.refresh(framework)
    return framework


async def load_mapping(
    session: AsyncSession,
    yaml_path: str | Path,
) -> list[ControlMapping]:
    """Parse a cross-framework mapping YAML file and upsert ControlMapping rows."""
    data = _read_yaml(yaml_path)
    mappings_data = data.get("mappings")
    if not isinstance(mappings_data, list):
        raise ValueError("Mapping file must contain a 'mappings' list")

    upserted: list[ControlMapping] = []
    for entry in mappings_data:
        if not isinstance(entry, dict) or "from" not in entry or "to" not in entry:
            raise ValueError("Each mapping entry must contain 'from' and 'to'")
        from_fw, from_code = _parse_control_ref(entry["from"])
        to_fw, to_code = _parse_control_ref(entry["to"])

        from_ctrl = await _resolve_control(session, from_fw, from_code)
        to_ctrl = await _resolve_control(session, to_fw, to_code)
        similarity = float(entry.get("similarity", 1.0))
        note = str(entry.get("note", ""))

        existing_res = await session.execute(
            select(ControlMapping).where(
                ControlMapping.control_id == from_ctrl.id,
                ControlMapping.mapped_control_id == to_ctrl.id,
            )
        )
        mapping = existing_res.scalar_one_or_none()
        if mapping is None:
            mapping = ControlMapping(
                control_id=from_ctrl.id,
                mapped_control_id=to_ctrl.id,
                similarity=similarity,
                note=note,
            )
            session.add(mapping)
        else:
            mapping.similarity = similarity
            mapping.note = note
        upserted.append(mapping)

    await session.commit()
    for mapping in upserted:
        await session.refresh(mapping)
    return upserted


async def load_all_rulepacks(session: AsyncSession) -> dict[str, int]:
    """Load the bundled ISO 27001, DPDP Act 2023, and cross-mapping YAML packs."""
    frameworks_loaded = 0
    total_controls = 0
    for filename in ("iso27001.yaml", "dpdp_act_2023.yaml"):
        framework = await load_rulepack(session, filename)
        frameworks_loaded += 1
        ctrl_count = await session.scalar(
            select(func.count(Control.id)).where(Control.framework_id == framework.id)
        )
        total_controls += int(ctrl_count or 0)

    mappings = await load_mapping(session, "mapping.yaml")
    return {
        "frameworks": frameworks_loaded,
        "controls": total_controls,
        "mappings": len(mappings),
    }

