"""Standalone async performance benchmark runner for AuditPulse."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND = REPO_ROOT / "backend"
DOCS_OUT = REPO_ROOT / "docs" / "BENCHMARKS.md"

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.ledger import Ledger
from app.services.evaluator import evaluate_evidence
from app.services.exporter import generate_csv, generate_pdf
from app.services.github_adapter import collect_evidence_for_framework
from app.services.report_service import gather_report_data
from app.services.rule_parser import load_rulepack


@asynccontextmanager
async def _isolated_bench_db() -> AsyncIterator[
    tuple[async_sessionmaker[AsyncSession], Path]
]:
    """Create and dispose a dedicated temporary SQLite database for a benchmark run."""
    import app.models.db

    tmp_dir = Path(tempfile.mkdtemp(prefix="auditpulse_bench_db_"))
    db_path = tmp_dir / "benchmark.db"
    db_url = f"sqlite+aiosqlite:///{db_path.as_posix()}"
    bench_engine = create_async_engine(db_url, echo=False)
    bench_session_maker = async_sessionmaker(bench_engine, expire_on_commit=False)
    try:
        async with bench_engine.begin() as conn:
            await conn.run_sync(app.models.db.Base.metadata.create_all)
        yield bench_session_maker, db_path
    finally:
        await bench_engine.dispose()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def bench_ledger_append(n: int = 1000) -> dict[str, Any]:
    """Measure sequential append throughput on a temp JSONL ledger."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="auditpulse_bench_ledger_"))
    ledger = Ledger(tmp_dir / "bench_ledger.jsonl")
    try:
        start = time.perf_counter()
        for i in range(n):
            ledger.append(
                "check",
                f"c{i}",
                {"i": i, "status": "pass", "control": f"A.{i}"},
            )
        elapsed = time.perf_counter() - start
        return {
            "name": "Ledger Append",
            "n": n,
            "elapsed_s": round(elapsed, 4),
            "rate": int(round(n / elapsed, 0)),
            "unit": "entries/sec",
        }
    finally:
        ledger.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def bench_ledger_verify(n: int = 1000) -> dict[str, Any]:
    """Measure full hash-chain and Merkle tree verification throughput."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="auditpulse_bench_verify_"))
    ledger = Ledger(tmp_dir / "bench_verify.jsonl")
    try:
        for i in range(n):
            ledger.append("check", f"c{i}", {"i": i})
        start = time.perf_counter()
        ok, errors = ledger.verify()
        elapsed = time.perf_counter() - start
        assert ok and not errors
        return {
            "name": "Ledger Verify",
            "n": n,
            "elapsed_s": round(elapsed, 4),
            "rate": int(round(n / elapsed, 0)),
            "unit": "entries/sec",
        }
    finally:
        ledger.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def bench_evidence_collection() -> dict[str, Any]:
    """Measure mock GitHub evidence collection across ISO27001 controls."""
    async with _isolated_bench_db() as (session_maker, _db_path):
        async with session_maker() as session:
            await load_rulepack(session, "iso27001.yaml")
            start = time.perf_counter()
            evidence = await collect_evidence_for_framework(
                session,
                "bench/repo",
                "ISO27001",
            )
            elapsed = time.perf_counter() - start
    return {
        "name": "Evidence Collection (mock)",
        "n": len(evidence),
        "elapsed_s": round(elapsed, 4),
        "rate": int(round(len(evidence) / elapsed, 0)),
        "unit": "controls/sec",
    }


async def bench_full_pipeline() -> dict[str, Any]:
    """Measure end-to-end latency: collect -> evaluate -> report -> CSV -> PDF."""
    from app.core import ledger as ledger_module

    tmp_dir = Path(tempfile.mkdtemp(prefix="auditpulse_bench_pipeline_"))
    previous_ledger = ledger_module._singleton
    bench_ledger = Ledger(tmp_dir / "bench_pipeline.jsonl")
    ledger_module._singleton = bench_ledger
    try:
        async with _isolated_bench_db() as (session_maker, _db_path):
            async with session_maker() as session:
                await load_rulepack(session, "iso27001.yaml")
                start = time.perf_counter()
                evidence = await collect_evidence_for_framework(
                    session,
                    "bench/repo",
                    "ISO27001",
                )
                checks = await evaluate_evidence(session, evidence[0].run_id)
                report = await gather_report_data(session, evidence[0].run_id)
                csv_text = generate_csv(report)
                pdf_bytes = generate_pdf(report)
                elapsed = time.perf_counter() - start
                assert len(checks) == 6 and len(csv_text) > 0 and len(pdf_bytes) > 0
        return {
            "name": "Full Pipeline (collect->evaluate->report->CSV->PDF)",
            "n": 1,
            "elapsed_s": round(elapsed, 4),
            "rate": round(1 / elapsed, 1),
            "unit": "runs/sec",
        }
    finally:
        bench_ledger.close()
        ledger_module._singleton = previous_ledger
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def bench_pdf_generation() -> dict[str, Any]:
    """Measure ReportLab PDF generation throughput across 10 sequential builds."""
    from app.core import ledger as ledger_module

    tmp_dir = Path(tempfile.mkdtemp(prefix="auditpulse_bench_pdf_"))
    previous_ledger = ledger_module._singleton
    bench_ledger = Ledger(tmp_dir / "bench_pdf.jsonl")
    ledger_module._singleton = bench_ledger
    try:
        async with _isolated_bench_db() as (session_maker, _db_path):
            async with session_maker() as session:
                await load_rulepack(session, "iso27001.yaml")
                evidence = await collect_evidence_for_framework(
                    session,
                    "bench/repo",
                    "ISO27001",
                )
                await evaluate_evidence(session, evidence[0].run_id)
                report = await gather_report_data(session, evidence[0].run_id)

        n = 10
        start = time.perf_counter()
        for _ in range(n):
            generate_pdf(report)
        elapsed = time.perf_counter() - start
        return {
            "name": "PDF Generation",
            "n": n,
            "elapsed_s": round(elapsed, 4),
            "rate": int(round(n / elapsed, 0)),
            "unit": "PDFs/sec",
        }
    finally:
        bench_ledger.close()
        ledger_module._singleton = previous_ledger
        shutil.rmtree(tmp_dir, ignore_errors=True)


def render_benchmarks_markdown(results: list[dict[str, Any]]) -> tuple[str, str]:
    """Render the benchmark table and full markdown document string."""
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    py_ver = platform.python_version()

    table_lines = [
        "| Benchmark | N | Time (s) | Rate | Unit |",
        "|---|---|---|---|---|",
    ]
    for row in results:
        table_lines.append(
            f"| {row['name']} | {row['n']} | {row['elapsed_s']} | {row['rate']} | {row['unit']} |"
        )
    table_md = "\n".join(table_lines)

    summary_text = (
        f"All benchmarks run on Python {py_ver}, SQLite (file-based), "
        "SHA-256 (hashlib stdlib). Mock mode (no network). "
        "Results are representative of single-threaded performance."
    )

    doc_content = f"""# AuditPulse — Benchmark Results

**Generated:** {timestamp}
**Environment:** Python {py_ver}, SQLite (file-based), SHA-256 (hashlib stdlib)
**Mode:** Mock (no network I/O)

## Results

{table_md}

## Summary

{summary_text}

## Methodology

- Ledger benchmarks use 1000 entries in a temp JSONL file.
- Evidence collection uses mock mode (no GitHub API calls).
- Full pipeline measures: collect evidence -> evaluate checks -> gather report -> generate CSV + PDF.
- PDF generation measures 10 sequential PDFs from the same report data.
- All benchmarks are single-threaded. No concurrency (asyncio.gather) is used.
- The ledger is the performance bottleneck for large-scale deployments. For 1000+ entries/sec, consider batching appends or using a binary format instead of JSONL.
"""
    return table_md, doc_content


async def main(docs_out: Path | None = DOCS_OUT) -> list[dict[str, Any]]:
    """Run all benchmarks, optionally write markdown output, and return results."""
    results = [
        bench_ledger_append(),
        bench_ledger_verify(),
        await bench_evidence_collection(),
        await bench_full_pipeline(),
        await bench_pdf_generation(),
    ]

    table_md, doc_content = render_benchmarks_markdown(results)
    if docs_out is not None:
        docs_out.parent.mkdir(parents=True, exist_ok=True)
        docs_out.write_text(doc_content, encoding="utf-8")
    print(table_md)
    return results


if __name__ == "__main__":
    asyncio.run(main())
