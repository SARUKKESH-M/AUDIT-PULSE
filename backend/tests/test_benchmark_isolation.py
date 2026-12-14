"""Regression tests verifying temporary SQLite database isolation for benchmarks."""

import importlib.util
from pathlib import Path
import sqlite3
import tempfile
from types import ModuleType

import pytest
from sqlalchemy import text

from app.core.config import DATA_DIR, settings
from app.core.database import engine as app_engine

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_BENCH_SCRIPT = _REPO_ROOT / "scripts" / "run_benchmarks.py"


def _load_benchmark_module() -> ModuleType:
    """Import scripts/run_benchmarks.py without altering test working directories."""
    spec = importlib.util.spec_from_file_location("run_benchmarks", _BENCH_SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def test_isolated_bench_db_uses_temporary_file_and_cleans_up() -> None:
    """_isolated_bench_db creates tables in a temp DB outside DATA_DIR and deletes it."""
    bench = _load_benchmark_module()
    observed_paths: list[Path] = []
    dev_db_path = (DATA_DIR / "auditpulse.db").resolve()

    async with bench._isolated_bench_db() as (session_maker, db_path):
        observed_paths.append(db_path)
        assert db_path.exists()
        assert db_path.resolve() != dev_db_path
        assert not db_path.resolve().is_relative_to(DATA_DIR.resolve())
        async with session_maker() as session:
            res = await session.execute(
                text(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='frameworks'"
                )
            )
            assert res.fetchone() == ("frameworks",)

    created_db = observed_paths[0]
    assert not created_db.exists()
    assert not created_db.parent.exists()


async def test_isolated_bench_db_cleans_up_on_exception() -> None:
    """Temporary DB directory and file are removed even if an error is raised."""
    bench = _load_benchmark_module()
    captured: list[Path] = []

    with pytest.raises(RuntimeError, match="simulated benchmark error"):
        async with bench._isolated_bench_db() as (_session_maker, db_path):
            captured.append(db_path)
            assert db_path.exists()
            raise RuntimeError("simulated benchmark error")

    assert len(captured) == 1
    assert not captured[0].exists()
    assert not captured[0].parent.exists()


async def test_full_pipeline_cleanup_on_exception(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mid-pipeline exceptions still dispose DB handles and remove temp directories."""
    bench = _load_benchmark_module()
    scratch_root = tmp_path / "bench_scratch"
    scratch_root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch_root))

    async def _fail_evaluate(*_args: object, **_kwargs: object) -> object:
        raise ValueError("simulated evaluator failure")

    monkeypatch.setattr(bench, "evaluate_evidence", _fail_evaluate)

    with pytest.raises(ValueError, match="simulated evaluator failure"):
        await bench.bench_full_pipeline()

    assert list(scratch_root.iterdir()) == []


async def test_benchmarks_never_modify_dev_db_and_keep_output_format(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Benchmark suite leaves dev DB tables untouched and produces compatible output."""
    bench = _load_benchmark_module()

    sentinel_db = tmp_path / "dev_auditpulse.db"
    with sqlite3.connect(sentinel_db) as conn:
        conn.execute("CREATE TABLE frameworks (id INTEGER PRIMARY KEY, code TEXT)")
        conn.execute("INSERT INTO frameworks (code) VALUES ('SENTINEL')")
        conn.commit()

    monkeypatch.setattr(settings, "database_url", f"sqlite+aiosqlite:///{sentinel_db.as_posix()}")
    original_engine_url = str(app_engine.url)

    real_dev_db = DATA_DIR / "auditpulse.db"
    real_before = (
        (real_dev_db.stat().st_size, real_dev_db.stat().st_mtime_ns)
        if real_dev_db.exists()
        else None
    )

    isolated_temp = tmp_path / "temp_area"
    isolated_temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(isolated_temp))

    out_md = tmp_path / "BENCHMARKS.md"
    results = await bench.main(docs_out=out_md)

    with sqlite3.connect(sentinel_db) as conn:
        rows = conn.execute("SELECT code FROM frameworks").fetchall()
    assert rows == [("SENTINEL",)]

    if real_before is not None:
        real_after = (real_dev_db.stat().st_size, real_dev_db.stat().st_mtime_ns)
        assert real_after == real_before

    assert str(app_engine.url) == original_engine_url
    assert list(isolated_temp.iterdir()) == []

    assert [row["name"] for row in results] == [
        "Ledger Append",
        "Ledger Verify",
        "Evidence Collection (mock)",
        "Full Pipeline (collect->evaluate->report->CSV->PDF)",
        "PDF Generation",
    ]
    for row in results:
        assert set(row.keys()) == {"name", "n", "elapsed_s", "rate", "unit"}
        assert row["elapsed_s"] >= 0
        assert row["rate"] > 0

    rendered = out_md.read_text(encoding="utf-8")
    assert "# AuditPulse — Benchmark Results" in rendered
    assert "| Benchmark | N | Time (s) | Rate | Unit |" in rendered
    assert "## Summary" in rendered
    assert "## Methodology" in rendered
