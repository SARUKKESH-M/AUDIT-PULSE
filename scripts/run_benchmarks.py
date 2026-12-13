"""Standalone async performance benchmark runner for AuditPulse."""

import asyncio
from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import shutil
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND = REPO_ROOT / "backend"
DOCS_OUT = REPO_ROOT / "docs" / "BENCHMARKS.md"

sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

from app.core.database import Base, async_session_maker, engine, init_db
from app.core.ledger import Ledger
from app.services.evaluator import evaluate_evidence
from app.services.exporter import generate_csv, generate_pdf
from app.services.github_adapter import collect_evidence_for_framework
from app.services.report_service import gather_report_data
from app.services.rule_parser import load_rulepack


def bench_ledger_append(n: int = 1000) -> dict[str, Any]:
    """Measure sequential append throughput on a temp JSONL ledger."""
    tmp_dir = Path(tempfile.mkdtemp())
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
    tmp_dir = Path(tempfile.mkdtemp())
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


async def _reset_bench_db() -> None:
    """Drop and recreate all tables before a DB-backed benchmark."""
    await init_db()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def bench_evidence_collection() -> dict[str, Any]:
    """Measure mock GitHub evidence collection across ISO27001 controls."""
    await _reset_bench_db()
    async with async_session_maker() as session:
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
    tmp_dir = Path(tempfile.mkdtemp())
    try:
        from app.core import ledger as ledger_module

        ledger_module._singleton = Ledger(tmp_dir / "bench_pipeline.jsonl")
        await _reset_bench_db()
        async with async_session_maker() as session:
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
        if isinstance(ledger_module._singleton, Ledger):
            ledger_module._singleton.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def bench_pdf_generation() -> dict[str, Any]:
    """Measure ReportLab PDF generation throughput across 10 sequential builds."""
    tmp_dir = Path(tempfile.mkdtemp())
    try:
        from app.core import ledger as ledger_module

        ledger_module._singleton = Ledger(tmp_dir / "bench_pdf.jsonl")
        await _reset_bench_db()
        async with async_session_maker() as session:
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
        if isinstance(ledger_module._singleton, Ledger):
            ledger_module._singleton.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def main() -> None:
    """Run all benchmarks, write docs/BENCHMARKS.md, print markdown, and clean DB."""
    results = [
        bench_ledger_append(),
        bench_ledger_verify(),
        await bench_evidence_collection(),
        await bench_full_pipeline(),
        await bench_pdf_generation(),
    ]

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

    DOCS_OUT.parent.mkdir(parents=True, exist_ok=True)
    DOCS_OUT.write_text(doc_content, encoding="utf-8")
    print(table_md)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
