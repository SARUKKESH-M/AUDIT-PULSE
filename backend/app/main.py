"""FastAPI application entrypoint for AuditPulse."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import re

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.database import async_session_maker, get_db, init_db
from app.core.ledger import get_ledger
from app.models.db import (
    Approval,
    Check as CheckModel,
    Control,
    Evidence as EvidenceModel,
    Framework,
    RiskScore,
)
from app.models.schemas import (
    AppendRequest,
    ApprovalOut,
    ApproveRequest,
    AuthSessionOut,
    AuthUserOut,
    CheckOut,
    CollectRequest,
    CollectResult,
    ControlOut,
    DashboardOut,
    DriftReport,
    ErrorResponse,
    EvaluateRequest,
    EvaluateResult,
    EvidenceOut,
    FrameworkOut,
    GoogleAuthRequest,
    GoogleNonceOut,
    LedgerEntryOut,
    LedgerError,
    LedgerVerifyResult,
    LogoutOut,
    MappingLoadResult,
    MappingOut,
    RiskScoreOut,
    RulePackLoadRequest,
    RulePackLoadResult,
    RunHistoryItem,
    TamperDemoResult,
    TrustScoreOut,
)
from app.services.approval import approve_check
from app.services.auth_service import (
    AuthConfigurationError,
    AuthenticatedPrincipal,
    AuthVerificationError,
    auth_rate_limiter,
    authenticate_bearer_token,
    authenticate_google_login,
    create_login_nonce,
    nonce_rate_limiter,
    resolve_client_ip,
    revoke_user_session,
    validate_session_secret_strength,
)
from app.services.control_mapper import get_framework_summary, get_mappings_for_control
from app.services.drift_service import compare_runs
from app.services.evaluator import evaluate_evidence
from app.services.exporter import generate_csv, generate_pdf
from app.services.github_adapter import collect_evidence_for_framework
from app.services.report_service import gather_report_data
from app.services.rule_parser import load_all_rulepacks, load_mapping, load_rulepack
from app.services.summary_service import gather_dashboard, gather_run_history


logger = logging.getLogger("auditpulse.api")

_DEV_ENVIRONMENTS = frozenset({"development", "dev", "local", "test"})
_DISABLED_PROD_PATHS = frozenset(
    {"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"}
)
_SECRET_PATTERN = re.compile(
    r"(gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+|Bearer\s+[A-Za-z0-9._\-]+)",
    re.IGNORECASE,
)
_SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


def _is_development() -> bool:
    """Return True only when running in an explicit development environment."""
    return settings.environment.strip().lower() in _DEV_ENVIRONMENTS


def _redact_secrets(message: str) -> str:
    """Scrub configured tokens and common credential patterns from log output."""
    sanitized = _SECRET_PATTERN.sub("[REDACTED]", message)
    if settings.github_token:
        sanitized = sanitized.replace(settings.github_token, "[REDACTED]")
    if settings.demo_api_key:
        sanitized = sanitized.replace(settings.demo_api_key, "[REDACTED]")
    if settings.session_secret:
        sanitized = sanitized.replace(settings.session_secret, "[REDACTED]")
    return sanitized


def _client_ip(request: Request) -> str:
    """Resolve caller IP safely, validating trusted proxies and forwarded headers."""
    peer_host = request.client.host if request.client else None
    return resolve_client_ip(peer_host, request.headers.get("x-forwarded-for"))


async def _require_authenticated_principal(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> AuthenticatedPrincipal:
    """Return the verified caller principal from middleware or Bearer header."""
    cached = getattr(request.state, "principal", None)
    if isinstance(cached, AuthenticatedPrincipal):
        return cached

    auth_header = request.headers.get("authorization", "")
    try:
        return await authenticate_bearer_token(auth_header, session)
    except AuthVerificationError as exc:
        raise HTTPException(
            status_code=401,
            detail="Valid authentication credentials required.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


class DemoAccessMiddleware:
    """Enforce session or shared demo Bearer key and hide API docs outside dev."""

    def __init__(self, asgi_app: ASGIApp) -> None:
        self.app = asgi_app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http" or _is_development():
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        method = str(scope.get("method", "GET")).upper()

        if path in _DISABLED_PROD_PATHS:
            response = JSONResponse(
                status_code=404,
                content=ErrorResponse(
                    error="NotFound",
                    detail="Not Found",
                    status_code=404,
                ).model_dump(),
            )
            await response(scope, receive, send)
            return

        if (
            method == "OPTIONS"
            or (method == "GET" and path == "/health")
            or (method == "GET" and path == "/auth/google/nonce")
            or (method == "POST" and path == "/auth/google")
        ):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        auth_header = headers.get("authorization", "")
        try:
            async with async_session_maker() as db:
                principal = await authenticate_bearer_token(auth_header, db)
        except AuthVerificationError:
            detail = (
                "Valid authentication credentials required."
                if settings.google_client_id.strip()
                else "Valid demo access key required."
            )
            response = JSONResponse(
                status_code=401,
                content=ErrorResponse(
                    error="Unauthorized",
                    detail=detail,
                    status_code=401,
                ).model_dump(),
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        scope.setdefault("state", {})["principal"] = principal
        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Attach baseline HTTP security headers to all HTTP responses."""

    def __init__(self, asgi_app: ASGIApp) -> None:
        self.app = asgi_app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in _SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle."""
    if not _is_development():
        has_demo = bool(settings.demo_api_key.strip())
        has_google_id = bool(settings.google_client_id.strip())
        has_session_secret = bool(settings.session_secret.strip())
        if has_google_id != has_session_secret:
            raise RuntimeError(
                "Both AUDITPULSE_GOOGLE_CLIENT_ID and AUDITPULSE_SESSION_SECRET "
                "must be set together in production."
            )
        has_google = has_google_id and has_session_secret
        if has_google:
            validate_session_secret_strength(settings.session_secret)
        if not has_demo and not has_google:
            raise RuntimeError(
                "AUDITPULSE_DEMO_API_KEY or Google authentication must be set in production."
            )
    await init_db()
    async with async_session_maker() as session:
        result = await session.execute(select(Framework))
        if result.scalars().first() is None:
            await load_all_rulepacks(session)
    get_ledger()
    try:
        yield
    finally:
        get_ledger().close()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Continuous GRC — turns rules into daily checks, "
        "collects proof, locks results in a tamper-proof ledger."
    ),
    docs_url="/docs" if _is_development() else None,
    redoc_url="/redoc" if _is_development() else None,
    openapi_url="/openapi.json" if _is_development() else None,
    lifespan=lifespan,
)

app.add_middleware(DemoAccessMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(HTTPException)
async def http_exception_handler(
    _request: Request,
    exc: HTTPException,
) -> JSONResponse:
    """Reshape FastAPI HTTPExceptions into the standard ErrorResponse shape."""
    payload = ErrorResponse(
        error="HTTPException",
        detail=str(exc.detail),
        status_code=exc.status_code,
    )
    return JSONResponse(
        status_code=exc.status_code,
        content=payload.model_dump(),
        headers=exc.headers,
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Return consistent JSON errors, sanitizing internal details outside development."""
    logger.error(
        "Unhandled %s on %s %s: %s",
        exc.__class__.__name__,
        request.method,
        request.url.path,
        _redact_secrets(str(exc)),
    )
    if _is_development():
        payload = ErrorResponse(
            error=exc.__class__.__name__,
            detail=str(exc),
            status_code=500,
        )
    else:
        payload = ErrorResponse(
            error="InternalServerError",
            detail="An internal server error occurred.",
            status_code=500,
        )
    return JSONResponse(
        status_code=500,
        content=payload.model_dump(),
        headers=_SECURITY_HEADERS,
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


@app.get("/auth/google/nonce", tags=["auth"], response_model=GoogleNonceOut)
async def auth_google_nonce(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> GoogleNonceOut:
    """Issue a single-use cryptographic login nonce for Google Identity Services."""
    allowed, retry_after = nonce_rate_limiter.check(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many authentication attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )
    record = await create_login_nonce(session)
    return GoogleNonceOut(nonce=record.nonce, expires_at=record.expires_at)


@app.post("/auth/google", tags=["auth"], response_model=AuthSessionOut)
async def auth_google(
    body: GoogleAuthRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> AuthSessionOut:
    """Verify a Google ID token + nonce and issue a persisted application session."""
    allowed, retry_after = auth_rate_limiter.check(_client_ip(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Too many authentication attempts. Please try again later.",
            headers={"Retry-After": str(retry_after)},
        )

    try:
        token, record = await authenticate_google_login(
            session, body.id_token, body.nonce
        )
    except AuthConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AuthVerificationError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc

    return AuthSessionOut(
        access_token=token,
        token_type="bearer",
        expires_at=record.expires_at,
        user=AuthUserOut(
            subject=record.subject,
            email=record.email,
            name=record.name,
            picture=record.picture,
            auth_type="google",
        ),
    )


@app.get("/auth/me", tags=["auth"], response_model=AuthUserOut)
async def auth_me(
    principal: AuthenticatedPrincipal = Depends(_require_authenticated_principal),
) -> AuthUserOut:
    """Return the server-verified user profile for the active session."""
    return AuthUserOut(
        subject=principal.subject,
        email=principal.email,
        name=principal.name,
        picture=principal.picture,
        auth_type=principal.auth_type,
    )


@app.post("/auth/logout", tags=["auth"], response_model=LogoutOut)
async def auth_logout(
    principal: AuthenticatedPrincipal = Depends(_require_authenticated_principal),
    session: AsyncSession = Depends(get_db),
) -> LogoutOut:
    """Invalidate the current application session immediately."""
    if principal.session_id is not None:
        await revoke_user_session(session, principal.session_id)
    return LogoutOut(logged_out=True)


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
    if settings.environment.strip().lower() == "production":
        raise HTTPException(
            status_code=403,
            detail="Tamper demo endpoint is disabled in production.",
        )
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


async def _to_check_out(
    session: AsyncSession,
    check: CheckModel,
    control: Control,
    framework: Framework,
) -> CheckOut:
    """Build an enriched CheckOut schema with optional RiskScore and Approval."""
    risk_result = await session.execute(
        select(RiskScore).where(RiskScore.check_id == check.id)
    )
    risk = risk_result.scalar_one_or_none()
    approval_result = await session.execute(
        select(Approval).where(Approval.check_id == check.id)
    )
    approval = approval_result.scalar_one_or_none()

    return CheckOut(
        id=check.id,
        control_id=check.control_id,
        control_code=control.code,
        control_title=control.title,
        framework_code=framework.code,
        evidence_id=check.evidence_id,
        status=check.status,
        reason=check.reason,
        run_id=check.run_id,
        created_at=check.created_at,
        ledger_seq=check.ledger_seq,
        risk_score=(
            RiskScoreOut(
                id=risk.id,
                check_id=risk.check_id,
                level=risk.level,
                likelihood=risk.likelihood,
                impact=risk.impact,
                score=risk.score,
                owner=risk.owner,
                due_date=risk.due_date,
                rationale=risk.rationale,
            )
            if risk is not None
            else None
        ),
        approval=(
            ApprovalOut(
                id=approval.id,
                check_id=approval.check_id,
                approver=approval.approver,
                decision=approval.decision,
                comment=approval.comment,
                created_at=approval.created_at,
                ledger_seq=approval.ledger_seq,
            )
            if approval is not None
            else None
        ),
    )


@app.post("/checks/evaluate", tags=["checks"], response_model=EvaluateResult)
async def checks_evaluate(
    body: EvaluateRequest,
    session: AsyncSession = Depends(get_db),
) -> EvaluateResult:
    """Evaluate all evidence for run_id into scored, ledgered compliance checks."""
    try:
        checks = await evaluate_evidence(session, body.run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    passed = sum(1 for item in checks if item.status == "pass")
    failed = sum(1 for item in checks if item.status == "fail")
    errors = sum(1 for item in checks if item.status == "error")
    risk_count = 0
    for item in checks:
        if item.status in ("fail", "error"):
            risk_res = await session.execute(
                select(RiskScore).where(RiskScore.check_id == item.id)
            )
            if risk_res.scalar_one_or_none() is not None:
                risk_count += 1

    return EvaluateResult(
        run_id=body.run_id,
        total_checks=len(checks),
        passed=passed,
        failed=failed,
        errors=errors,
        risk_scores_created=risk_count,
        ledger_entries=sum(1 for item in checks if item.ledger_seq is not None),
    )


@app.get("/checks", tags=["checks"], response_model=list[CheckOut])
async def list_checks(
    run_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    framework_code: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[CheckOut]:
    """List evaluated checks with optional filtering by run_id, status, and framework."""
    stmt = (
        select(CheckModel, Control, Framework)
        .join(Control, CheckModel.control_id == Control.id)
        .join(Framework, Control.framework_id == Framework.id)
    )
    if run_id is not None:
        stmt = stmt.where(CheckModel.run_id == run_id)
    if status is not None:
        stmt = stmt.where(CheckModel.status == status)
    if framework_code is not None:
        stmt = stmt.where(Framework.code == framework_code)
    stmt = stmt.order_by(CheckModel.created_at.desc())

    result = await session.execute(stmt)
    return [
        await _to_check_out(session, check, control, framework)
        for check, control, framework in result.all()
    ]


@app.get("/checks/{check_id}", tags=["checks"], response_model=CheckOut)
async def get_check(
    check_id: int,
    session: AsyncSession = Depends(get_db),
) -> CheckOut:
    """Retrieve a single evaluated compliance check by ID."""
    result = await session.execute(
        select(CheckModel, Control, Framework)
        .join(Control, CheckModel.control_id == Control.id)
        .join(Framework, Control.framework_id == Framework.id)
        .where(CheckModel.id == check_id)
    )
    row = result.first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"check {check_id} not found")
    check, control, framework = row
    return await _to_check_out(session, check, control, framework)


@app.post(
    "/checks/{check_id}/approve",
    tags=["checks"],
    response_model=ApprovalOut,
)
async def approve_check_route(
    check_id: int,
    body: ApproveRequest,
    session: AsyncSession = Depends(get_db),
) -> ApprovalOut:
    """Record a human approval or rejection for a compliance check."""
    try:
        approval = await approve_check(
            session,
            check_id,
            body.approver,
            body.decision,
            body.comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return ApprovalOut(
        id=approval.id,
        check_id=approval.check_id,
        approver=approval.approver,
        decision=approval.decision,
        comment=approval.comment,
        created_at=approval.created_at,
        ledger_seq=approval.ledger_seq,
    )


@app.get("/reports/audit.csv", tags=["reports"])
async def export_audit_csv(
    run_id: str = Query(...),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Download an audit report for run_id as a CSV attachment."""
    try:
        report_data = await gather_report_data(session, run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    csv_content = generate_csv(report_data)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={
            "Content-Disposition": f"attachment; filename=auditpulse_{run_id}.csv"
        },
    )


@app.get("/reports/audit.pdf", tags=["reports"])
async def export_audit_pdf(
    run_id: str = Query(...),
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Download an audit report for run_id as a PDF attachment."""
    try:
        report_data = await gather_report_data(session, run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    pdf_bytes = generate_pdf(report_data)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=auditpulse_{run_id}.pdf"
        },
    )


@app.get("/dashboard", tags=["dashboard"], response_model=DashboardOut)
async def get_dashboard(
    session: AsyncSession = Depends(get_db),
) -> DashboardOut:
    """Return full compliance posture, trust score, risk breakdown, and run history."""
    data = await gather_dashboard(session)
    return DashboardOut(**data)


@app.get("/runs", tags=["dashboard"], response_model=list[RunHistoryItem])
async def list_runs(
    session: AsyncSession = Depends(get_db),
) -> list[RunHistoryItem]:
    """List all evidence collection and evaluation runs ordered most-recent-first."""
    runs = await gather_run_history(session)
    return [RunHistoryItem(**item) for item in runs]


@app.get("/drift", tags=["dashboard"], response_model=DriftReport)
async def get_drift(
    run_a: str = Query(...),
    run_b: str = Query(...),
    session: AsyncSession = Depends(get_db),
) -> DriftReport:
    """Compare two evaluation runs and report control-level compliance drift."""
    try:
        report = await compare_runs(session, run_a, run_b)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return DriftReport(**report)


@app.get("/trust-score", tags=["dashboard"], response_model=TrustScoreOut)
async def get_trust_score(
    session: AsyncSession = Depends(get_db),
) -> TrustScoreOut:
    """Return the current composite trust score and component breakdown."""
    dashboard = await gather_dashboard(session)
    return TrustScoreOut(**dashboard["trust_score"])

