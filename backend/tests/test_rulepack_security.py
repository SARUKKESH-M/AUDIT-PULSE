"""Security regression tests for rulepack and mapping path traversal protection."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.services import rule_parser


async def test_valid_bundled_rulepacks_and_mapping_load(
    db_session: AsyncSession,
) -> None:
    """Legitimate bundled rulepacks and mappings still load cleanly."""
    iso = await rule_parser.load_rulepack(db_session, "iso27001.yaml")
    dpdp = await rule_parser.load_rulepack(db_session, "dpdp_act_2023.yaml")
    mappings = await rule_parser.load_mapping(db_session, "mapping.yaml")

    assert iso.code == "ISO27001"
    assert dpdp.code == "DPDP2023"
    assert len(mappings) == 4


async def test_valid_file_inside_rules_dir_loads(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    db_session: AsyncSession,
) -> None:
    """Valid YAML files placed inside RULES_DIR (including subdirectories) load."""
    rules_dir = tmp_path / "rules"
    sub_dir = rules_dir / "custom"
    sub_dir.mkdir(parents=True)
    custom_pack = sub_dir / "sample.yaml"
    custom_pack.write_text(
        "\n".join(
            [
                "framework:",
                "  code: CUSTOM1",
                "  name: Custom Test Framework",
                '  version: "1.0"',
                "controls:",
                "  - code: C.1",
                "    title: Sample control",
                "    evidence:",
                "      kind: github_file",
                "      path: README.md",
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(rule_parser, "RULES_DIR", rules_dir)

    fw_rel = await rule_parser.load_rulepack(db_session, "custom/sample.yaml")
    assert fw_rel.code == "CUSTOM1"

    fw_abs = await rule_parser.load_rulepack(db_session, str(custom_pack))
    assert fw_abs.code == "CUSTOM1"


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../core/config.py",
        "../../README.md",
        "subdir/../../outside.yaml",
        ".",
        "",
        "iso27001.yaml\x00.txt",
    ],
)
async def test_parent_directory_traversal_rejected(
    unsafe_path: str,
    db_session: AsyncSession,
) -> None:
    """Traversal or malformed paths outside RULES_DIR are rejected without leaks."""
    with pytest.raises(ValueError, match="Invalid rule file path") as exc_info:
        await rule_parser.load_rulepack(db_session, unsafe_path)
    assert "AUDIT PULSE" not in str(exc_info.value)

    with pytest.raises(ValueError, match="Invalid rule file path"):
        await rule_parser.load_mapping(db_session, unsafe_path)


async def test_absolute_external_path_rejected(
    tmp_path: Path,
    db_session: AsyncSession,
) -> None:
    """Absolute paths outside RULES_DIR are rejected for rulepacks and mappings."""
    external = tmp_path / "external.yaml"
    external.write_text("framework:\n  code: EXT\n", encoding="utf-8")

    with pytest.raises(ValueError, match="must reside inside the rules directory") as exc_info:
        await rule_parser.load_rulepack(db_session, str(external))
    assert str(tmp_path) not in str(exc_info.value)

    with pytest.raises(ValueError, match="must reside inside the rules directory"):
        await rule_parser.load_mapping(db_session, str(external))


async def test_symlink_escape_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    db_session: AsyncSession,
) -> None:
    """A symlink inside RULES_DIR targeting an external file is rejected."""
    rules_dir = tmp_path / "rules"
    rules_dir.mkdir()
    external = tmp_path / "secret.yaml"
    external.write_text("framework:\n  code: SECRET\n", encoding="utf-8")

    symlink_path = rules_dir / "escape.yaml"
    try:
        symlink_path.symlink_to(external)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Symlink creation not supported in this environment: {exc}")

    monkeypatch.setattr(rule_parser, "RULES_DIR", rules_dir)
    with pytest.raises(ValueError, match="must reside inside the rules directory"):
        await rule_parser.load_rulepack(db_session, "escape.yaml")


async def test_resolved_symlink_escape_rejected_via_resolution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    db_session: AsyncSession,
) -> None:
    """Any file inside RULES_DIR whose canonical resolution escapes RULES_DIR fails."""
    rules_dir = (tmp_path / "rules").resolve()
    rules_dir.mkdir()
    external = (tmp_path / "secret.yaml").resolve()
    external.write_text("framework:\n  code: SECRET\n", encoding="utf-8")

    monkeypatch.setattr(rule_parser, "RULES_DIR", rules_dir)
    orig_resolve = Path.resolve

    def _fake_resolve(self: Path, strict: bool = False) -> Path:
        if self.name == "escape.yaml":
            return external
        return orig_resolve(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", _fake_resolve)
    with pytest.raises(ValueError, match="must reside inside the rules directory"):
        await rule_parser.load_rulepack(db_session, "escape.yaml")


@pytest.mark.parametrize("endpoint", ["/rulepacks/load", "/rulepacks/load-mapping"])
def test_api_routes_reject_unsafe_paths(
    endpoint: str,
    tmp_path: Path,
) -> None:
    """Both rulepack API endpoints return 400 for traversal and external paths."""
    external = tmp_path / "outside.yaml"
    external.write_text("mappings: []\n", encoding="utf-8")

    client = TestClient(app)
    for unsafe in ("../core/config.py", str(external)):
        response = client.post(endpoint, json={"path": unsafe})
        assert response.status_code == 400
        body = response.json()
        assert body["error"] == "HTTPException"
        assert "Invalid rule file path" in body["detail"]
        assert str(tmp_path) not in body["detail"]
        assert "AUDIT PULSE" not in body["detail"]
