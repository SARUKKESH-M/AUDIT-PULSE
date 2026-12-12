"""FastAPI application entrypoint for AuditPulse."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session_maker, get_db, init_db
from app.core.ledger import get_ledger
from app.models.db import Control, Evidence as EvidenceModel, Framework
from app.models.schemas import (
    AppendRequest,
    CollectRequest,
    CollectResult,
    ControlOut,
    EvidenceOut,
    FrameworkOut,
    LedgerEntryOut,
    LedgerError,
    LedgerVerifyResult,
    MappingLoadResult,
    MappingOut,
    RulePackLoadRequest,
    RulePackLoadResult,
    TamperDemoResult,
)
from app.services.control_mapper import get_framework_summary, get_mappings_for_control
from app.services.github_adapter import collect_evidence_for_framework
from app.services.rule_parser import load_all_rulepacks, load_mapping, load_rulepack


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    await init_db()
    async with async_session_maker() as session:
        result = await session.execute(select(Framework))
        if result.scalars().first() is None:
            await load_all_rulepacks(session)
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


@app.post("/rulepacks/load", tags=["rules"], response_model=RulePackLoadResult)
async def rulepacks_load(
    body: RulePackLoadRequest,
    session: AsyncSession = Depends(get_db),
) -> RulePackLoadResult:
    """Load or update a framework rule pack from a YAML file."""
    try:
        framework = await load_rulepack(session, body.path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    count = await session.scalar(
        select(func.count(Control.id)).where(Control.framework_id == framework.id)
    )
    return RulePackLoadResult(
        framework_code=framework.code,
        framework_name=framework.name,
        controls_loaded=int(count or 0),
    )


@app.post("/rulepacks/load-mapping", tags=["rules"], response_model=MappingLoadResult)
async def rulepacks_load_mapping(
    body: RulePackLoadRequest,
    session: AsyncSession = Depends(get_db),
) -> MappingLoadResult:
    """Load or update cross-framework control mappings from a YAML file."""
    try:
        mappings = await load_mapping(session, body.path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    result_items: list[MappingOut] = []
    for mapping in mappings:
        enriched = await get_mappings_for_control(session, mapping.control_id)
        result_items.extend(
            MappingOut(**item) for item in enriched if item["mapping_id"] == mapping.id
        )
    return MappingLoadResult(mappings_loaded=len(mappings), mappings=result_items)


@app.get("/frameworks", tags=["rules"], response_model=list[FrameworkOut])
async def list_frameworks(
    session: AsyncSession = Depends(get_db),
) -> list[FrameworkOut]:
    """List all loaded compliance frameworks with their control counts."""
    summary = await get_framework_summary(session)
    return [FrameworkOut(**item) for item in summary]


@app.get(
    "/frameworks/{code}/controls",
    tags=["rules"],
    response_model=list[ControlOut],
)
async def list_framework_controls(
    code: str,
    session: AsyncSession = Depends(get_db),
) -> list[ControlOut]:
    """List all controls belonging to a specific compliance framework."""
    result = await session.execute(
        select(Control)
        .join(Framework, Control.framework_id == Framework.id)
        .where(Framework.code == code)
        .order_by(Control.code)
    )
    controls = result.scalars().all()
    if not controls:
        raise HTTPException(
            status_code=404,
            detail=f"framework {code} not found or has no controls",
        )
    return [
        ControlOut(
            id=c.id,
            framework_code=code,
            code=c.code,
            title=c.title,
            description=c.description,
            criticality=c.criticality,
            evidence_kind=c.evidence_kind,
            evidence_spec=c.evidence_spec,
            created_at=c.created_at,
        )
        for c in controls
    ]


@app.get(
    "/controls/{control_id}/mappings",
    tags=["rules"],
    response_model=list[MappingOut],
)
async def list_control_mappings(
    control_id: int,
    session: AsyncSession = Depends(get_db),
) -> list[MappingOut]:
    """List cross-framework mappings involving a specific control."""
    mappings = await get_mappings_for_control(session, control_id)
    return [MappingOut(**item) for item in mappings]


def _to_evidence_out(
    ev: EvidenceModel,
    control: Control,
    framework: Framework,
) -> EvidenceOut:
    """Build an enriched EvidenceOut schema from ORM rows."""
    return EvidenceOut(
        id=ev.id,
        source=ev.source,
        control_id=ev.control_id,
        control_code=control.code,
        control_title=control.title,
        framework_code=framework.code,
        spec_kind=ev.spec_kind,
        status=ev.status,
        content_hash=ev.content_hash,
        collected_at=ev.collected_at,
        raw=ev.raw,
        detail=ev.detail,
        run_id=ev.run_id,
    )


@app.post("/evidence/collect", tags=["evidence"], response_model=CollectResult)
async def evidence_collect(
    body: CollectRequest,
    session: AsyncSession = Depends(get_db),
) -> CollectResult:
    """Collect evidence for all controls in a compliance framework."""
    try:
        evidence_list = await collect_evidence_for_framework(
            session,
            body.repo,
            body.framework_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    evidence_out: list[EvidenceOut] = []
    for ev in evidence_list:
        control = await session.get(Control, ev.control_id)
        if control is None:
            raise HTTPException(
                status_code=404,
                detail=f"control {ev.control_id} not found",
            )
        framework = await session.get(Framework, control.framework_id)
        if framework is None:
            raise HTTPException(
                status_code=404,
                detail=f"framework {control.framework_id} not found",
            )
        evidence_out.append(_to_evidence_out(ev, control, framework))

    present = sum(1 for item in evidence_list if item.status == "present")
    missing = sum(1 for item in evidence_list if item.status == "missing")
    error = sum(1 for item in evidence_list if item.status == "error")
    return CollectResult(
        run_id=evidence_list[0].run_id if evidence_list else "",
        repo=body.repo,
        framework_code=body.framework_code,
        evidence_count=len(evidence_list),
        present=present,
        missing=missing,
        error=error,
        evidence=evidence_out,
    )


@app.get("/evidence", tags=["evidence"], response_model=list[EvidenceOut])
async def list_evidence(
    run_id: str | None = Query(default=None),
    framework_code: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[EvidenceOut]:
    """List collected evidence, optionally filtered by run_id and framework_code."""
    stmt = (
        select(EvidenceModel, Control, Framework)
        .join(Control, EvidenceModel.control_id == Control.id)
        .join(Framework, Control.framework_id == Framework.id)
    )
    if run_id is not None:
        stmt = stmt.where(EvidenceModel.run_id == run_id)
    if framework_code is not None:
        stmt = stmt.where(Framework.code == framework_code)
    stmt = stmt.order_by(EvidenceModel.collected_at.desc())

    result = await session.execute(stmt)
    return [
        _to_evidence_out(ev, control, framework)
        for ev, control, framework in result.all()
    ]


@app.get("/evidence/{evidence_id}", tags=["evidence"], response_model=EvidenceOut)
async def get_evidence(
    evidence_id: int,
    session: AsyncSession = Depends(get_db),
) -> EvidenceOut:
    """Retrieve a single collected evidence record by ID."""
    result = await session.execute(
        select(EvidenceModel, Control, Framework)
        .join(Control, EvidenceModel.control_id == Control.id)
        .join(Framework, Control.framework_id == Framework.id)
        .where(EvidenceModel.id == evidence_id)
    )
    row = result.first()
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"evidence {evidence_id} not found",
        )
    ev, control, framework = row
    return _to_evidence_out(ev, control, framework)

