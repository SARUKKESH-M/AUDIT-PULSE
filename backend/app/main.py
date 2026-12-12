"""FastAPI application entrypoint for AuditPulse."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import init_db
from app.core.ledger import get_ledger
from app.models.schemas import (
    AppendRequest,
    LedgerEntryOut,
    LedgerError,
    LedgerVerifyResult,
    TamperDemoResult,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    await init_db()
    get_ledger()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Continuous GRC — turns rules into daily checks, "
        "collects proof, locks results in a tamper-proof ledger."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["meta"])
async def root() -> dict[str, str]:
    """Return service metadata and navigation links."""
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", tags=["meta"])
async def health() -> dict[str, str]:
    """Return liveness status for the service."""
    return {
        "status": "ok",
        "service": settings.app_name,
    }


@app.post("/ledger/append", tags=["ledger"], response_model=LedgerEntryOut)
async def ledger_append(body: AppendRequest) -> LedgerEntryOut:
    """Append a payload entry to the tamper-evident evidence ledger."""
    ledger = get_ledger()
    entry = ledger.append(body.payload_type, body.payload_id, body.payload)
    return LedgerEntryOut(**entry.to_api_dict())


@app.get("/ledger", tags=["ledger"], response_model=list[LedgerEntryOut])
async def ledger_list() -> list[LedgerEntryOut]:
    """List all entries recorded in the evidence ledger without payload bodies."""
    ledger = get_ledger()
    return [LedgerEntryOut(**entry.to_api_dict()) for entry in ledger.all_entries()]


@app.get("/ledger/verify", tags=["ledger"], response_model=LedgerVerifyResult)
async def ledger_verify() -> LedgerVerifyResult:
    """Verify hash chaining and Merkle roots across all ledger entries."""
    ledger = get_ledger()
    ok, errors = ledger.verify()
    return LedgerVerifyResult(
        ok=ok,
        entry_count=len(ledger),
        latest_root=ledger.latest_root(),
        errors=[LedgerError(seq=e.seq, reason=e.reason) for e in errors],
    )


@app.post(
    "/ledger/tamper/{seq}",
    tags=["ledger"],
    response_model=TamperDemoResult,
    description=(
        "DEMO ONLY — forges a leaf hash to prove verify() catches tampering. "
        "Do not use in production."
    ),
)
async def ledger_tamper_demo(seq: int) -> TamperDemoResult:
    """Forge a leaf hash at seq to demonstrate tamper detection."""
    ledger = get_ledger()
    if seq < 0 or seq >= len(ledger):
        raise HTTPException(
            status_code=404,
            detail=f"seq {seq} out of range (0..{len(ledger) - 1})",
        )
    ledger._tamper_for_demo(seq)
    ok, errors = ledger.verify()
    return TamperDemoResult(
        seq=seq,
        message=f"Forged leaf_hash at seq {seq}. Verify now reports tampering.",
        verify_after=LedgerVerifyResult(
            ok=ok,
            entry_count=len(ledger),
            latest_root=ledger.latest_root(),
            errors=[LedgerError(seq=e.seq, reason=e.reason) for e in errors],
        ),
    )

