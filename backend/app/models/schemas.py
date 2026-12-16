"""Pydantic API schemas for AuditPulse."""

from datetime import date, datetime, timezone
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, Field


def _ensure_utc(value: datetime) -> datetime:
    """Normalize datetimes to timezone-aware UTC so JSON always includes 'Z'."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UtcDateTime = Annotated[datetime, AfterValidator(_ensure_utc)]


class LedgerError(BaseModel):
    """Single integrity verification error reported for a ledger entry."""

    seq: int
    reason: str


class LedgerEntryOut(BaseModel):
    """Public metadata view of a single ledger entry without payload body."""

    seq: int
    timestamp: str
    payload_type: str
    payload_id: str
    payload_hash: str
    leaf_hash: str
    prev_leaf_hash: str
    merkle_root: str


class LedgerVerifyResult(BaseModel):
    """Verification summary across the entire ledger chain and Merkle tree."""

    ok: bool
    entry_count: int
    latest_root: str
    errors: list[LedgerError] = Field(default_factory=list)


class AppendRequest(BaseModel):
    """Request payload for appending a new record to the evidence ledger."""

    payload_type: str
    payload_id: str
    payload: dict[str, Any]


class TamperDemoResult(BaseModel):
    """Response from the demo-only tamper endpoint showing verification failure."""

    seq: int
    message: str
    verify_after: LedgerVerifyResult


class FrameworkOut(BaseModel):
    """Public summary of a loaded compliance framework."""

    id: int
    code: str
    name: str
    version: str
    description: str
    control_count: int = 0


class ControlOut(BaseModel):
    """Public representation of a compliance control and its evidence spec."""

    id: int
    framework_code: str
    code: str
    title: str
    description: str
    criticality: int
    evidence_kind: str
    evidence_spec: dict[str, Any]
    created_at: datetime


class MappingOut(BaseModel):
    """Bidirectional cross-framework control equivalence mapping."""

    mapping_id: int
    this_control_id: int
    this_control_code: str
    this_framework_code: str
    other_control_id: int
    other_control_code: str
    other_framework_code: str
    other_control_title: str
    similarity: float
    note: str


class RulePackLoadRequest(BaseModel):
    """Request body specifying a YAML rule pack or mapping file path."""

    path: str


class RulePackLoadResult(BaseModel):
    """Summary returned after loading or updating a YAML rule pack."""

    framework_code: str
    framework_name: str
    controls_loaded: int


class MappingLoadResult(BaseModel):
    """Summary returned after loading cross-framework control mappings."""

    mappings_loaded: int
    mappings: list[MappingOut]


class CollectRequest(BaseModel):
    """Request payload to collect evidence for all controls in a framework."""

    repo: str
    framework_code: str
    owner: str = "compliance-lead"


class EvidenceOut(BaseModel):
    """Enriched evidence record joined with control and framework metadata."""

    id: int
    source: str
    control_id: int
    control_code: str
    control_title: str
    framework_code: str
    spec_kind: str
    status: str
    content_hash: str
    collected_at: datetime
    raw: dict[str, Any]
    detail: str
    run_id: str


class CollectResult(BaseModel):
    """Summary and collected evidence items produced by an evidence run."""

    run_id: str
    repo: str
    framework_code: str
    evidence_count: int
    present: int
    missing: int
    error: int
    evidence: list[EvidenceOut]


class RiskScoreOut(BaseModel):
    """Risk quantification attached to a failed or errored compliance check."""

    id: int
    check_id: int
    level: str
    likelihood: float
    impact: float
    score: float
    owner: str
    due_date: date | None
    rationale: str


class ApprovalOut(BaseModel):
    """Human approval or rejection recorded against a compliance check."""

    id: int
    check_id: int
    approver: str
    decision: str
    comment: str
    created_at: datetime
    ledger_seq: int | None


class CheckOut(BaseModel):
    """Enriched compliance check with optional risk score and approval."""

    id: int
    control_id: int
    control_code: str
    control_title: str
    framework_code: str
    evidence_id: int | None
    status: str
    reason: str
    run_id: str
    created_at: datetime
    ledger_seq: int | None
    risk_score: RiskScoreOut | None = None
    approval: ApprovalOut | None = None


class EvaluateRequest(BaseModel):
    """Request payload specifying the evidence run_id to evaluate."""

    run_id: str


class EvaluateResult(BaseModel):
    """Summary counts produced by evaluating an evidence run."""

    run_id: str
    total_checks: int
    passed: int
    failed: int
    errors: int
    risk_scores_created: int
    ledger_entries: int


class ApproveRequest(BaseModel):
    """Request payload for submitting a human decision on a check."""

    approver: str
    decision: str
    comment: str = ""


class TrustScoreComponent(BaseModel):
    """Single weighted component contributing to the composite trust score."""

    weight: float
    value: float
    contribution: float


class TrustScoreOut(BaseModel):
    """Composite trust score, letter grade, and component breakdown."""

    score: float
    grade: str
    components: dict[str, TrustScoreComponent]


class RunHistoryItem(BaseModel):
    """Summary of one evidence collection and compliance evaluation cycle."""

    run_id: str
    framework_code: str
    collected_at: str
    total: int
    passed: int
    failed: int
    errors: int
    compliance_pct: float
    pending_approvals: int


class DashboardOut(BaseModel):
    """Full system posture returned by the dashboard endpoint."""

    status: str
    message: str | None = None
    trust_score: TrustScoreOut
    most_recent_run: dict[str, Any] | None
    summary: dict[str, Any]
    risk_breakdown: dict[str, Any]
    ledger: dict[str, Any]
    runs: list[RunHistoryItem]


class DriftChange(BaseModel):
    """Per-control status delta between two evaluation runs."""

    control_code: str
    control_title: str
    change_type: str
    status_a: str
    status_b: str
    direction: str


class DriftReport(BaseModel):
    """Comparison summary and control-level changes between two runs."""

    run_a: str
    run_b: str
    drift_detected: bool
    summary: dict[str, Any]
    changes: list[DriftChange]


class ErrorResponse(BaseModel):
    """Standardized JSON error payload returned by the centralized error handler."""

    error: str
    detail: str
    status_code: int


class GoogleNonceOut(BaseModel):
    """Single-use server-issued nonce for Google Identity Services login."""

    nonce: str
    expires_at: UtcDateTime


class GoogleAuthRequest(BaseModel):
    """Request payload carrying a Google ID token and bound login nonce."""

    id_token: str = Field(min_length=1)
    nonce: str = ""


class AuthUserOut(BaseModel):
    """Authenticated user profile derived from server-verified identity or session."""

    subject: str
    email: str
    name: str = ""
    picture: str = ""
    auth_type: str


class AuthSessionOut(BaseModel):
    """Application session token issued after Google ID-token verification."""

    access_token: str
    token_type: str = "bearer"
    expires_at: UtcDateTime
    user: AuthUserOut


class LogoutOut(BaseModel):
    """Response returned when an active session is invalidated."""

    logged_out: bool


class DuplicateDocumentOut(BaseModel):
    """Safe metadata summary describing an existing duplicate upload on a control."""

    document_id: int
    original_filename: str
    uploaded_at: UtcDateTime
    lifecycle_status: str


class EvidenceUploadOut(BaseModel):
    """Sanitized metadata returned upon quarantined manual document upload."""

    document_id: int
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256_hash: str
    uploaded_at: UtcDateTime
    lifecycle_status: str
    duplicate_detected: bool
    duplicate_warning: str | None = None
    duplicate_of: DuplicateDocumentOut | None = None
    control_id: int
    control_code: str
    control_title: str
    framework_code: str
    run_id: str | None = None


class DocumentScanStatusOut(BaseModel):
    """Sanitized quarantine scan status and compliance review state."""

    document_id: int
    control_id: int
    control_code: str
    framework_code: str
    run_id: str | None = None
    sha256_hash: str
    file_size_bytes: int
    mime_type: str
    lifecycle_status: str
    scan_outcome: str
    review_status: str
    promoted: bool
    evidence_id: int | None = None
    scanner_version: str = ""
    scan_signature: str = ""
    scan_error_message: str = ""
    uploaded_at: UtcDateTime
    scan_started_at: UtcDateTime | None = None
    scan_completed_at: UtcDateTime | None = None
    job_id: int | None = None
    job_status: str | None = None
    dispatch_status: str = ""
    attempt_count: int = 0
    max_attempts: int = 0
    last_error: str = ""


class ScanClaimRequest(BaseModel):
    """Runner claim request for a queued or retryable antivirus scan job."""

    job_id: int | None = None
    worker_id: str = Field(min_length=1, max_length=128)


class ScanClaimOut(BaseModel):
    """Scoped private object fetch lease granted to verified GitHub Actions runners."""

    job_id: int
    document_id: int
    storage_key: str
    storage_backend: str
    sha256_hash: str
    mime_type: str
    file_size_bytes: int
    claim_token: str
    lease_expires_at: UtcDateTime
    download_url: str | None = Field(default=None, repr=False)


class ScanCallbackRequest(BaseModel):
    """Authenticated antivirus scan result payload submitted by the isolated runner."""

    job_id: int
    document_id: int
    sha256_hash: str = Field(min_length=64, max_length=64)
    claim_token: str = Field(min_length=16, max_length=256)
    verdict: Literal["CLEAN", "INFECTED", "ERROR"]
    scanner_version: str = Field(default="", max_length=160)
    signature: str = Field(default="", max_length=256)
    error_message: str = Field(default="", max_length=300)


class ScanCallbackOut(BaseModel):
    """Sanitized confirmation returned to the runner upon callback acceptance."""

    accepted: bool
    job_id: int
    document_id: int
    lifecycle_status: str
    scan_outcome: str
    review_status: str
    promoted: bool


class StorageDiagnosticOut(BaseModel):
    """Temporary ADMIN-only non-sensitive storage readiness diagnostic."""

    storage_backend: str
    supabase_config_vars_present: dict[str, bool]
    all_supabase_vars_present: bool
    is_supabase_storage_configured: bool
    supabase_backend_initialized: bool
    connectivity_check_attempted: bool
    connectivity_ok: bool | None = None
    bucket_accessible: bool | None = None
    diagnostic_detail: str = ""


