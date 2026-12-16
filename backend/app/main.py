"""FastAPI application entrypoint for AuditPulse."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
import logging
import re

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.database import async_session_maker, get_db, init_db
from app.core.ledger import _sha, get_ledger
from app.models.db import (
    Approval,
    Check as CheckModel,
    Control,
    Evidence as EvidenceModel,
    EvidenceDocument,
    Framework,
    RiskScore,
    ScanJob,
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
    DocumentScanStatusOut,
    DriftReport,
    DuplicateDocumentOut,
    ErrorResponse,
    EvaluateRequest,
    EvaluateResult,
    EvidenceOut,
    EvidenceUploadOut,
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
    ScanCallbackOut,
    ScanCallbackRequest,
    ScanClaimOut,
    ScanClaimRequest,
    StorageDiagnosticOut,
    TamperDemoResult,
    TrustScoreOut,
)
from app.services.antivirus_scanner import ScanResult, ScanVerdict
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
from app.services.ledger_outbox import reconcile_ledger_outbox
from app.services.ledger_service import (
    LedgerDatabaseError,
    append_db_ledger_entry,
    import_legacy_jsonl_if_db_empty,
    reconstruct_ledger_from_db,
    record_to_ledger_entry,
    sync_and_verify_ledger,
)
from app.services.evidence_upload import (
    UploadError,
    enforce_upload_rate_limit,
    upload_manual_evidence,
)
from app.services.exporter import generate_csv, generate_pdf
from app.services.github_adapter import collect_evidence_for_framework
from app.services.report_service import gather_report_data
from app.services.role_service import ROLE_ADMIN, VALID_ROLES, ensure_user_role
from app.services.rule_parser import load_all_rulepacks, load_mapping, load_rulepack
from app.services.scan_jobs import (
    ScanJobError,
    claim_scan_job_for_runner,
    dispatch_scan_workflow,
    enqueue_scan_job,
    process_runner_scan_callback,
    verify_runner_request,
)
from app.services.storage import (
    StorageError,
    SupabaseStorageBackend,
    get_document_storage,
    redact_signed_url,
)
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
    """Scrub configured tokens, signed URL queries, and credential patterns from log output."""
    sanitized = redact_signed_url(_SECRET_PATTERN.sub("[REDACTED]", message))
    if settings.github_token:
        sanitized = sanitized.replace(settings.github_token, "[REDACTED]")
    if settings.session_secret:
        sanitized = sanitized.replace(settings.session_secret, "[REDACTED]")
    if settings.r2_access_key_id:
        sanitized = sanitized.replace(settings.r2_access_key_id, "[REDACTED]")
    if settings.r2_secret_access_key:
        sanitized = sanitized.replace(settings.r2_secret_access_key, "[REDACTED]")
    if settings.supabase_storage_endpoint:
        sanitized = sanitized.replace(settings.supabase_storage_endpoint, "[REDACTED]")
    if settings.supabase_storage_bucket_name:
        sanitized = sanitized.replace(settings.supabase_storage_bucket_name, "[REDACTED]")
    if settings.supabase_storage_access_key_id:
        sanitized = sanitized.replace(settings.supabase_storage_access_key_id, "[REDACTED]")
    if settings.supabase_storage_secret_access_key:
        sanitized = sanitized.replace(settings.supabase_storage_secret_access_key, "[REDACTED]")
    if settings.scan_callback_secret:
        sanitized = sanitized.replace(settings.scan_callback_secret, "[REDACTED]")
    if settings.github_actions_token:
        sanitized = sanitized.replace(settings.github_actions_token, "[REDACTED]")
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


class SessionAuthMiddleware:
    """Enforce signed Google session Bearer auth and hide API docs outside dev."""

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
            or (
                method == "POST"
                and path in ("/internal/scans/claim", "/internal/scans/callback")
            )
        ):
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        auth_header = headers.get("authorization", "")
        try:
            async with async_session_maker() as db:
                principal = await authenticate_bearer_token(auth_header, db)
        except AuthVerificationError:
            response = JSONResponse(
                status_code=401,
                content=ErrorResponse(
                    error="Unauthorized",
                    detail="Valid authentication credentials required.",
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
        has_google_id = bool(settings.google_client_id.strip())
        has_session_secret = bool(settings.session_secret.strip())
        if not has_google_id or not has_session_secret:
            raise RuntimeError(
                "Both AUDITPULSE_GOOGLE_CLIENT_ID and AUDITPULSE_SESSION_SECRET "
                "must be set in production."
            )
        validate_session_secret_strength(settings.session_secret)
    await init_db()
    async with async_session_maker() as session:
        result = await session.execute(select(Framework))
        if result.scalars().first() is None:
            await load_all_rulepacks(session)
        await import_legacy_jsonl_if_db_empty(session)
        await reconstruct_ledger_from_db(session)
        await reconcile_ledger_outbox(session)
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

app.add_middleware(SessionAuthMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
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
async def ledger_append(
    body: AppendRequest,
    session: AsyncSession = Depends(get_db),
) -> LedgerEntryOut:
    """Append a payload entry to the authoritative evidence ledger."""
    try:
        record = await append_db_ledger_entry(
            session,
            payload_type=body.payload_type,
            payload_id=body.payload_id,
            payload=body.payload,
        )
    except LedgerDatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    entry = record_to_ledger_entry(record)
    return LedgerEntryOut(**entry.to_api_dict())


@app.get("/ledger", tags=["ledger"], response_model=list[LedgerEntryOut])
async def ledger_list(session: AsyncSession = Depends(get_db)) -> list[LedgerEntryOut]:
    """List all entries recorded in the evidence ledger without payload bodies."""
    try:
        _ok, _errors, entries = await sync_and_verify_ledger(session)
    except LedgerDatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return [LedgerEntryOut(**entry.to_api_dict()) for entry in entries]


@app.get("/ledger/verify", tags=["ledger"], response_model=LedgerVerifyResult)
async def ledger_verify(session: AsyncSession = Depends(get_db)) -> LedgerVerifyResult:
    """Verify hash chaining and Merkle roots across all authoritative ledger entries."""
    try:
        ok, errors, entries = await sync_and_verify_ledger(session)
    except LedgerDatabaseError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return LedgerVerifyResult(
        ok=ok,
        entry_count=len(entries),
        latest_root=entries[-1].merkle_root if entries else _sha(),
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


@app.post(
    "/evidence/upload",
    tags=["evidence"],
    status_code=201,
    response_model=EvidenceUploadOut,
)
async def evidence_upload(
    request: Request,
    file: UploadFile = File(...),
    control_id: int = Form(...),
    run_id: str | None = Form(default=None),
    notes: str | None = Form(default=None),
    principal: AuthenticatedPrincipal = Depends(_require_authenticated_principal),
    session: AsyncSession = Depends(get_db),
) -> EvidenceUploadOut:
    """Validate, hash, and quarantine a manually uploaded compliance document."""
    try:
        enforce_upload_rate_limit(principal.subject, _client_ip(request))
        outcome = await upload_manual_evidence(
            session,
            principal=principal,
            upload_file=file,
            control_id=control_id,
            run_id=run_id,
            notes=notes,
        )
    except UploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    doc = outcome.document
    scan_job_id = (doc.metadata_json or {}).get("scan_job_id")
    if isinstance(scan_job_id, int) and settings.scan_dispatch_enabled:
        await dispatch_scan_workflow(session, scan_job_id)
    dup = outcome.duplicate_of
    warning = (
        f"Duplicate SHA-256 detected for control {outcome.control.code}: "
        f"matches earlier upload #{dup.document_id} ({dup.original_filename}). "
        "Separate upload record preserved."
        if outcome.duplicate_detected and dup is not None
        else None
    )

    return EvidenceUploadOut(
        document_id=doc.id,
        original_filename=doc.original_filename,
        mime_type=doc.mime_type,
        file_size_bytes=doc.file_size_bytes,
        sha256_hash=doc.sha256_hash,
        uploaded_at=doc.uploaded_at,
        lifecycle_status=doc.lifecycle_status,
        duplicate_detected=outcome.duplicate_detected,
        duplicate_warning=warning,
        duplicate_of=(
            DuplicateDocumentOut(
                document_id=dup.document_id,
                original_filename=dup.original_filename,
                uploaded_at=dup.uploaded_at,
                lifecycle_status=dup.lifecycle_status,
            )
            if dup is not None
            else None
        ),
        control_id=outcome.control.id,
        control_code=outcome.control.code,
        control_title=outcome.control.title,
        framework_code=outcome.framework.code,
        run_id=doc.run_id,
    )


async def _build_scan_status_out(
    session: AsyncSession,
    doc: EvidenceDocument,
    latest_job: ScanJob | None = None,
) -> DocumentScanStatusOut:
    """Assemble safe scan and promotion metadata without storage keys or PII."""
    control = await session.get(Control, doc.control_id)
    framework = await session.get(Framework, doc.framework_id)
    if latest_job is None:
        latest_job = (
            await session.execute(
                select(ScanJob)
                .where(ScanJob.document_id == doc.id)
                .order_by(ScanJob.id.desc())
            )
        ).scalars().first()

    return DocumentScanStatusOut(
        document_id=doc.id,
        control_id=doc.control_id,
        control_code=control.code if control is not None else "",
        framework_code=framework.code if framework is not None else "",
        run_id=doc.run_id,
        sha256_hash=doc.sha256_hash,
        file_size_bytes=doc.file_size_bytes,
        mime_type=doc.mime_type,
        lifecycle_status=doc.lifecycle_status,
        scan_outcome=doc.scan_outcome,
        review_status=doc.review_status,
        promoted=doc.evidence_id is not None,
        evidence_id=doc.evidence_id,
        scanner_version=doc.scanner_version,
        scan_signature=doc.scan_signature,
        scan_error_message=doc.scan_error_message,
        uploaded_at=doc.uploaded_at,
        scan_started_at=doc.scan_started_at,
        scan_completed_at=doc.scan_completed_at,
        job_id=latest_job.id if latest_job is not None else None,
        job_status=latest_job.status if latest_job is not None else None,
        dispatch_status=latest_job.dispatch_status if latest_job is not None else "",
        attempt_count=latest_job.attempt_count if latest_job is not None else 0,
        max_attempts=latest_job.max_attempts if latest_job is not None else 0,
        last_error=latest_job.last_error if latest_job is not None else "",
    )


async def _authorize_document_access(
    session: AsyncSession,
    *,
    document_id: int,
    principal: AuthenticatedPrincipal,
    action_label: str,
) -> EvidenceDocument:
    """Resolve DB role and enforce ADMIN or uploader ownership before document access."""
    role_record = await ensure_user_role(
        session,
        subject=principal.subject,
        verified_email=principal.email,
        email_verified=True,
    )
    if role_record.role not in VALID_ROLES:
        raise HTTPException(
            status_code=403,
            detail=f"Caller is not authorized to {action_label}.",
        )

    doc = await session.get(EvidenceDocument, document_id)
    if doc is None:
        raise HTTPException(
            status_code=404,
            detail=f"Evidence document {document_id} not found.",
        )

    if role_record.role != ROLE_ADMIN and doc.uploaded_by_subject != principal.subject:
        raise HTTPException(
            status_code=403,
            detail=f"Caller is not authorized to {action_label}.",
        )
    return doc


@app.get(
    "/evidence/documents/{document_id}/scan-status",
    tags=["evidence"],
    response_model=DocumentScanStatusOut,
)
async def get_document_scan_status(
    document_id: int,
    principal: AuthenticatedPrincipal = Depends(_require_authenticated_principal),
    session: AsyncSession = Depends(get_db),
) -> DocumentScanStatusOut:
    """Return quarantine antivirus scan status for a manually uploaded document."""
    doc = await _authorize_document_access(
        session,
        document_id=document_id,
        principal=principal,
        action_label="view document scan status",
    )
    return await _build_scan_status_out(session, doc)


@app.post(
    "/evidence/documents/{document_id}/scan",
    tags=["evidence"],
    status_code=202,
    response_model=DocumentScanStatusOut,
)
async def queue_document_scan_retry(
    document_id: int,
    principal: AuthenticatedPrincipal = Depends(_require_authenticated_principal),
    session: AsyncSession = Depends(get_db),
) -> DocumentScanStatusOut:
    """Queue or retry an antivirus scan job without bypassing ClamAV."""
    await _authorize_document_access(
        session,
        document_id=document_id,
        principal=principal,
        action_label="trigger document scans",
    )

    try:
        job = await enqueue_scan_job(
            session,
            document_id=document_id,
            allow_retry_error=True,
        )
        await session.commit()
    except ScanJobError as exc:
        await session.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    doc = await session.get(EvidenceDocument, document_id)
    if doc is None:
        raise HTTPException(
            status_code=404,
            detail=f"Evidence document {document_id} not found.",
        )
    if settings.scan_dispatch_enabled:
        await dispatch_scan_workflow(session, job.id)
    return await _build_scan_status_out(session, doc, latest_job=job)


_MAX_INTERNAL_SCAN_BODY_BYTES = 64 * 1024


async def _read_bounded_internal_body(
    request: Request,
    max_bytes: int = _MAX_INTERNAL_SCAN_BODY_BYTES,
) -> bytes:
    """Read request body up to max_bytes, rejecting oversized Content-Length or stream."""
    raw_cl = request.headers.get("content-length")
    if raw_cl is not None:
        try:
            declared = int(raw_cl.strip())
        except ValueError as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length header.",
            ) from exc
        if declared < 0:
            raise HTTPException(
                status_code=400,
                detail="Invalid Content-Length header.",
            )
        if declared > max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Request body exceeds maximum allowed size of 64 KiB.",
            )

    buf = bytearray()
    async for chunk in request.stream():
        if not chunk:
            continue
        if len(buf) + len(chunk) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Request body exceeds maximum allowed size of 64 KiB.",
            )
        buf.extend(chunk)
    return bytes(buf)


@app.post(
    "/internal/scans/claim",
    tags=["evidence"],
    response_model=ScanClaimOut,
)
async def claim_scan_job_endpoint(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> ScanClaimOut:
    """Protected endpoint for GitHub Actions ClamAV runners to claim a queued scan job."""
    raw_body = await _read_bounded_internal_body(request)
    try:
        await verify_runner_request(
            session,
            method_tag="CLAIM",
            timestamp_header=request.headers.get("x-auditpulse-timestamp", ""),
            nonce_header=request.headers.get("x-auditpulse-nonce", ""),
            signature_header=request.headers.get("x-auditpulse-signature", ""),
            body_bytes=raw_body,
        )
        req_payload = ScanClaimRequest.model_validate_json(raw_body)
        claimed = await claim_scan_job_for_runner(
            session,
            worker_id=req_payload.worker_id,
            job_id=req_payload.job_id,
        )
    except ScanJobError as exc:
        await session.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail="Malformed scan claim request.") from exc

    return ScanClaimOut(**claimed)


@app.post(
    "/internal/scans/callback",
    tags=["evidence"],
    response_model=ScanCallbackOut,
)
async def receive_scan_callback_endpoint(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> ScanCallbackOut:
    """Authenticated, replay-resistant callback for isolated GitHub Actions ClamAV verdicts."""
    raw_body = await _read_bounded_internal_body(request)
    try:
        await verify_runner_request(
            session,
            method_tag="CALLBACK",
            timestamp_header=request.headers.get("x-auditpulse-timestamp", ""),
            nonce_header=request.headers.get("x-auditpulse-nonce", ""),
            signature_header=request.headers.get("x-auditpulse-signature", ""),
            body_bytes=raw_body,
        )
        cb_payload = ScanCallbackRequest.model_validate_json(raw_body)
        result = ScanResult(
            verdict=ScanVerdict(cb_payload.verdict),
            scanner_version=cb_payload.scanner_version,
            signature=cb_payload.signature,
            error_message=cb_payload.error_message,
        )
        outcome = await process_runner_scan_callback(
            session,
            job_id=cb_payload.job_id,
            document_id=cb_payload.document_id,
            sha256_hash=cb_payload.sha256_hash,
            claim_token=cb_payload.claim_token,
            result=result,
        )
    except ScanJobError as exc:
        await session.rollback()
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    except Exception as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail="Malformed scan callback payload.") from exc

    return ScanCallbackOut(**outcome)


async def _require_admin_principal(
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> AuthenticatedPrincipal:
    """Authenticate Bearer token and require server-authoritative ADMIN role."""
    principal = await _require_authenticated_principal(request, session)
    role_record = await ensure_user_role(
        session,
        subject=principal.subject,
        verified_email=principal.email,
        email_verified=True,
    )
    if role_record.role != ROLE_ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Administrator privileges are required.",
        )
    return principal


def _safe_storage_error_detail(exc: BaseException) -> str:
    """Return a secret-free diagnostic summary for storage connectivity failures."""
    cause = exc.__cause__
    resp = getattr(cause, "response", None)
    if isinstance(resp, dict):
        status = resp.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if isinstance(status, int):
            return f"Supabase S3 connectivity or bucket access failed (HTTP {status})."
    if cause is not None:
        return f"Supabase S3 connectivity or bucket access failed ({cause.__class__.__name__})."
    return _redact_secrets(str(exc)) or "Supabase S3 connectivity or bucket access failed."


@app.get(
    "/admin/diagnostics/storage",
    tags=["admin-diagnostics"],
    response_model=StorageDiagnosticOut,
)
async def get_admin_storage_diagnostics(
    principal: AuthenticatedPrincipal = Depends(_require_admin_principal),
) -> StorageDiagnosticOut:
    """Temporary ADMIN-only diagnostic verifying Supabase Storage configuration and bucket access."""
    _ = principal
    vars_present: dict[str, bool] = {
        "AUDITPULSE_SUPABASE_STORAGE_ENDPOINT": bool(
            settings.supabase_storage_endpoint.strip()
        ),
        "AUDITPULSE_SUPABASE_STORAGE_BUCKET_NAME": bool(
            settings.supabase_storage_bucket_name.strip()
        ),
        "AUDITPULSE_SUPABASE_STORAGE_REGION": bool(
            settings.supabase_storage_region.strip()
        ),
        "AUDITPULSE_SUPABASE_STORAGE_ACCESS_KEY_ID": bool(
            settings.supabase_storage_access_key_id.strip()
        ),
        "AUDITPULSE_SUPABASE_STORAGE_SECRET_ACCESS_KEY": bool(
            settings.supabase_storage_secret_access_key.strip()
        ),
    }
    all_present = all(vars_present.values())
    is_configured = settings.is_supabase_storage_configured

    backend: object | None = None
    initialized = False
    detail = ""

    if settings.storage_backend == "supabase" or is_configured:
        try:
            if settings.storage_backend == "supabase":
                candidate = get_document_storage()
            else:
                candidate = SupabaseStorageBackend(
                    endpoint_url=settings.supabase_storage_endpoint,
                    bucket_name=settings.supabase_storage_bucket_name,
                    region_name=settings.supabase_storage_region,
                    access_key_id=settings.supabase_storage_access_key_id,
                    secret_access_key=settings.supabase_storage_secret_access_key,
                )
            if getattr(candidate, "backend_name", "") == "supabase":
                backend = candidate
                initialized = True
            else:
                detail = "Active storage backend is not SupabaseStorageBackend."
        except StorageError as exc:
            detail = _redact_secrets(str(exc))
        except Exception as exc:
            detail = f"SupabaseStorageBackend initialization failed ({exc.__class__.__name__})."
    else:
        detail = "Supabase Storage configuration is incomplete or inactive."

    if not initialized or backend is None:
        return StorageDiagnosticOut(
            storage_backend=settings.storage_backend,
            supabase_config_vars_present=vars_present,
            all_supabase_vars_present=all_present,
            is_supabase_storage_configured=is_configured,
            supabase_backend_initialized=False,
            connectivity_check_attempted=False,
            connectivity_ok=None,
            bucket_accessible=None,
            diagnostic_detail=_redact_secrets(detail),
        )

    try:
        await asyncio.to_thread(
            backend.object_exists,  # type: ignore[attr-defined]
            "quarantine/0000/00/diagnosticprobe",
        )
        return StorageDiagnosticOut(
            storage_backend=settings.storage_backend,
            supabase_config_vars_present=vars_present,
            all_supabase_vars_present=all_present,
            is_supabase_storage_configured=is_configured,
            supabase_backend_initialized=True,
            connectivity_check_attempted=True,
            connectivity_ok=True,
            bucket_accessible=True,
            diagnostic_detail="Supabase S3 connectivity and bucket access verified.",
        )
    except StorageError as exc:
        return StorageDiagnosticOut(
            storage_backend=settings.storage_backend,
            supabase_config_vars_present=vars_present,
            all_supabase_vars_present=all_present,
            is_supabase_storage_configured=is_configured,
            supabase_backend_initialized=True,
            connectivity_check_attempted=True,
            connectivity_ok=False,
            bucket_accessible=False,
            diagnostic_detail=_redact_secrets(_safe_storage_error_detail(exc)),
        )
    except Exception as exc:
        return StorageDiagnosticOut(
            storage_backend=settings.storage_backend,
            supabase_config_vars_present=vars_present,
            all_supabase_vars_present=all_present,
            is_supabase_storage_configured=is_configured,
            supabase_backend_initialized=True,
            connectivity_check_attempted=True,
            connectivity_ok=False,
            bucket_accessible=False,
            diagnostic_detail=f"Supabase S3 connectivity check failed ({exc.__class__.__name__}).",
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

