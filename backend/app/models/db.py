"""SQLAlchemy 2.0 ORM models for AuditPulse GRC entities."""

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    JSON,
    UniqueConstraint,
    event,
    inspect,
    text,
)
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship, validates

from app.core.database import Base


def _utcnow() -> datetime:
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc)


class Framework(Base):
    """Compliance framework definition such as ISO/IEC 27001 or India DPDP."""

    __tablename__ = "frameworks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(unique=True, nullable=False)
    name: Mapped[str] = mapped_column(nullable=False)
    version: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    controls: Mapped[list["Control"]] = relationship(
        "Control",
        back_populates="framework",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class Control(Base):
    """Individual control requirement belonging to a compliance framework."""

    __tablename__ = "controls"
    __table_args__ = (
        UniqueConstraint("framework_id", "code", name="uq_control_framework_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    framework_id: Mapped[int] = mapped_column(
        ForeignKey("frameworks.id", ondelete="CASCADE"),
        nullable=False,
    )
    code: Mapped[str] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(nullable=False)
    description: Mapped[str] = mapped_column(default="")
    criticality: Mapped[int] = mapped_column(default=3)
    evidence_kind: Mapped[str] = mapped_column(default="github_file")
    evidence_spec: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    framework: Mapped["Framework"] = relationship(
        "Framework",
        back_populates="controls",
        lazy="selectin",
    )
    evidence_items: Mapped[list["Evidence"]] = relationship(
        "Evidence",
        back_populates="control",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ControlMapping(Base):
    """Cross-framework equivalence or similarity mapping between two controls."""

    __tablename__ = "control_mappings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    control_id: Mapped[int] = mapped_column(ForeignKey("controls.id"), nullable=False)
    mapped_control_id: Mapped[int] = mapped_column(
        ForeignKey("controls.id"),
        nullable=False,
    )
    similarity: Mapped[float] = mapped_column(default=1.0)
    note: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Evidence(Base):
    """Collected compliance proof artifact tied to a control and evaluation run."""

    __tablename__ = "evidence"
    __table_args__ = (
        Index("ix_evidence_control", "control_id"),
        Index("ix_evidence_run", "run_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    source: Mapped[str] = mapped_column(nullable=False)
    control_id: Mapped[int] = mapped_column(ForeignKey("controls.id"), nullable=False)
    spec_kind: Mapped[str] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(nullable=False)
    content_hash: Mapped[str] = mapped_column(default="")
    collected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    raw: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    detail: Mapped[str] = mapped_column(default="")
    run_id: Mapped[str] = mapped_column(nullable=False)

    control: Mapped["Control"] = relationship(
        "Control",
        back_populates="evidence_items",
        lazy="selectin",
    )


class Check(Base):
    """Automated compliance evaluation result for a control."""

    __tablename__ = "checks"
    __table_args__ = (
        UniqueConstraint("run_id", "control_id", name="uq_checks_run_control"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    control_id: Mapped[int] = mapped_column(ForeignKey("controls.id"), nullable=False)
    evidence_id: Mapped[int | None] = mapped_column(
        ForeignKey("evidence.id"),
        nullable=True,
        default=None,
    )
    status: Mapped[str] = mapped_column(nullable=False)
    reason: Mapped[str] = mapped_column(nullable=False)
    run_id: Mapped[str] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    ledger_seq: Mapped[int | None] = mapped_column(nullable=True, default=None)

    risk_scores: Mapped[list["RiskScore"]] = relationship(
        "RiskScore",
        back_populates="check",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    approvals: Mapped[list["Approval"]] = relationship(
        "Approval",
        back_populates="check",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class RiskScore(Base):
    """Risk quantification and remediation assignment for a compliance check."""

    __tablename__ = "risk_scores"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    check_id: Mapped[int] = mapped_column(
        ForeignKey("checks.id", ondelete="CASCADE"),
        nullable=False,
    )
    level: Mapped[str] = mapped_column(nullable=False)
    likelihood: Mapped[float] = mapped_column(nullable=False)
    impact: Mapped[float] = mapped_column(nullable=False)
    score: Mapped[float] = mapped_column(nullable=False)
    owner: Mapped[str] = mapped_column(nullable=False)
    due_date: Mapped[date | None] = mapped_column(nullable=True, default=None)
    rationale: Mapped[str] = mapped_column(default="")

    check: Mapped["Check"] = relationship(
        "Check",
        back_populates="risk_scores",
        lazy="selectin",
    )


class Approval(Base):
    """Human sign-off or rejection recorded against a compliance check."""

    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    check_id: Mapped[int] = mapped_column(
        ForeignKey("checks.id", ondelete="CASCADE"),
        nullable=False,
    )
    approver: Mapped[str] = mapped_column(nullable=False)
    decision: Mapped[str] = mapped_column(nullable=False)
    comment: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    ledger_seq: Mapped[int | None] = mapped_column(nullable=True, default=None)

    check: Mapped["Check"] = relationship(
        "Check",
        back_populates="approvals",
        lazy="selectin",
    )


class UserSession(Base):
    """Persisted server-side application session for revocation and expiry checks."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    subject: Mapped[str] = mapped_column(nullable=False)
    email: Mapped[str] = mapped_column(nullable=False)
    name: Mapped[str] = mapped_column(default="")
    picture: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(default=False)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )


class AuthNonce(Base):
    """Single-use cryptographic nonce issued for Google Sign-In replay defense."""

    __tablename__ = "auth_nonces"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nonce: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed: Mapped[bool] = mapped_column(default=False)
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )


class RedeemedGoogleToken(Base):
    """SHA-256 digest of redeemed Google ID tokens tracked until token expiry."""

    __tablename__ = "redeemed_google_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    token_digest: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    redeemed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


EVIDENCE_DOCUMENT_LIFECYCLE_STATES: tuple[str, ...] = (
    "UPLOADED",
    "VALIDATING",
    "VALIDATED",
    "AWAITING_SCAN",
    "SCANNING",
    "CLEAN",
    "PENDING_REVIEW",
    "ACCEPTED",
    "REJECTED",
    "INFECTED",
    "SCAN_ERROR",
    "ASSOCIATED",
    "AVAILABLE_FOR_EVALUATION",
    "REJECTED_VALIDATION",
    "REJECTED_SECURITY",
    "SUPERSEDED",
)

SCAN_OUTCOMES: tuple[str, ...] = ("PENDING", "CLEAN", "INFECTED", "ERROR")
REVIEW_STATUSES: tuple[str, ...] = (
    "NOT_READY",
    "PENDING_REVIEW",
    "ACCEPTED",
    "REJECTED",
)
SCAN_JOB_STATES: tuple[str, ...] = (
    "QUEUED",
    "RUNNING",
    "RETRY_WAIT",
    "SUCCEEDED",
    "FAILED",
)
SCAN_JOB_ACTIVE_STATES: tuple[str, ...] = ("QUEUED", "RUNNING", "RETRY_WAIT")

VALID_DOCUMENT_LIFECYCLE_TRANSITIONS: dict[str, frozenset[str]] = {
    "UPLOADED": frozenset({"VALIDATING", "REJECTED_VALIDATION", "SUPERSEDED"}),
    "VALIDATING": frozenset({"VALIDATED", "AWAITING_SCAN", "REJECTED_VALIDATION"}),
    "VALIDATED": frozenset({"AWAITING_SCAN", "SCANNING", "SUPERSEDED"}),
    "AWAITING_SCAN": frozenset({"SCANNING", "SCAN_ERROR", "SUPERSEDED"}),
    "SCANNING": frozenset({"CLEAN", "INFECTED", "SCAN_ERROR", "REJECTED_SECURITY"}),
    "SCAN_ERROR": frozenset({"SCANNING", "SUPERSEDED"}),
    "CLEAN": frozenset({"PENDING_REVIEW", "SCAN_ERROR", "SUPERSEDED"}),
    "PENDING_REVIEW": frozenset({"ACCEPTED", "REJECTED", "SUPERSEDED"}),
    "ACCEPTED": frozenset({"AVAILABLE_FOR_EVALUATION", "SUPERSEDED"}),
    "REJECTED": frozenset(),
    "INFECTED": frozenset({"REJECTED_SECURITY"}),
    "ASSOCIATED": frozenset({"AVAILABLE_FOR_EVALUATION", "SUPERSEDED"}),
    "AVAILABLE_FOR_EVALUATION": frozenset({"SUPERSEDED"}),
    "REJECTED_VALIDATION": frozenset(),
    "REJECTED_SECURITY": frozenset(),
    "SUPERSEDED": frozenset(),
}


def validate_document_lifecycle_transition(current: str, target: str) -> None:
    """Enforce allowed EvidenceDocument lifecycle state transitions."""
    if current == target:
        return
    allowed = VALID_DOCUMENT_LIFECYCLE_TRANSITIONS.get(current, frozenset())
    if target not in allowed:
        raise ValueError(
            f"Invalid EvidenceDocument lifecycle transition: {current!r} -> {target!r}."
        )


STORAGE_BACKENDS: tuple[str, ...] = ("local", "r2", "supabase")
USER_ROLES: tuple[str, ...] = ("ADMIN", "USER")
REVIEW_ACTIONS: tuple[str, ...] = ("ACCEPTED", "REJECTED")
OUTBOX_STATES: tuple[str, ...] = ("PENDING", "PUBLISHED")


class EvidenceDocument(Base):
    """Metadata and lifecycle record for manually uploaded compliance evidence files."""

    __tablename__ = "evidence_documents"
    __table_args__ = (
        Index("ix_evidence_documents_sha256", "sha256_hash"),
        Index("ix_evidence_documents_control", "control_id"),
        Index("ix_evidence_documents_run", "run_id"),
        Index("ix_evidence_documents_lifecycle", "lifecycle_status"),
        Index("ix_evidence_documents_uploader", "uploaded_by_subject"),
        CheckConstraint(
            "file_size_bytes >= 0",
            name="ck_evidence_documents_size_nonneg",
        ),
        CheckConstraint(
            "storage_backend IN ('local', 'r2', 'supabase')",
            name="ck_evidence_documents_backend",
        ),
        CheckConstraint(
            "lifecycle_status IN ("
            "'UPLOADED','VALIDATING','VALIDATED','AWAITING_SCAN','SCANNING',"
            "'CLEAN','PENDING_REVIEW','ACCEPTED','REJECTED','INFECTED','SCAN_ERROR',"
            "'ASSOCIATED','AVAILABLE_FOR_EVALUATION','REJECTED_VALIDATION',"
            "'REJECTED_SECURITY','SUPERSEDED')",
            name="ck_evidence_documents_lifecycle",
        ),
        CheckConstraint(
            "scan_outcome IN ('PENDING', 'CLEAN', 'INFECTED', 'ERROR')",
            name="ck_evidence_documents_scan_outcome",
        ),
        CheckConstraint(
            "review_status IN ('NOT_READY', 'PENDING_REVIEW', 'ACCEPTED', 'REJECTED')",
            name="ck_evidence_documents_review_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    storage_key: Mapped[str] = mapped_column(unique=True, nullable=False)
    storage_backend: Mapped[str] = mapped_column(default="local", nullable=False)
    original_filename: Mapped[str] = mapped_column(nullable=False)
    mime_type: Mapped[str] = mapped_column(nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(nullable=False)
    sha256_hash: Mapped[str] = mapped_column(nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    uploaded_by_subject: Mapped[str] = mapped_column(nullable=False)
    uploaded_by_email: Mapped[str] = mapped_column(nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(default="UPLOADED", nullable=False)
    rejection_reason: Mapped[str] = mapped_column(default="", nullable=False)
    scan_outcome: Mapped[str] = mapped_column(default="PENDING", nullable=False)
    scan_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    scan_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    scanner_version: Mapped[str] = mapped_column(default="", nullable=False)
    scan_signature: Mapped[str] = mapped_column(default="", nullable=False)
    scan_error_message: Mapped[str] = mapped_column(default="", nullable=False)
    review_status: Mapped[str] = mapped_column(default="NOT_READY", nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    reviewed_by_subject: Mapped[str] = mapped_column(default="", nullable=False)
    review_notes: Mapped[str] = mapped_column(default="", nullable=False)
    framework_id: Mapped[int] = mapped_column(
        ForeignKey("frameworks.id"),
        nullable=False,
    )
    control_id: Mapped[int] = mapped_column(
        ForeignKey("controls.id"),
        nullable=False,
    )
    run_id: Mapped[str | None] = mapped_column(nullable=True, default=None)
    evidence_id: Mapped[int | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="SET NULL"),
        nullable=True,
        default=None,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    framework: Mapped["Framework"] = relationship("Framework", lazy="selectin")
    control: Mapped["Control"] = relationship("Control", lazy="selectin")
    evidence: Mapped["Evidence | None"] = relationship("Evidence", lazy="selectin")

    @validates("storage_backend")
    def _validate_storage_backend(self, _key: str, value: str) -> str:
        if value not in STORAGE_BACKENDS:
            raise ValueError(
                f"Invalid storage_backend {value!r}; expected one of {STORAGE_BACKENDS}."
            )
        return value

    @validates("lifecycle_status")
    def _validate_lifecycle_status(self, _key: str, value: str) -> str:
        if value not in EVIDENCE_DOCUMENT_LIFECYCLE_STATES:
            raise ValueError(
                f"Invalid lifecycle_status {value!r}; expected one of "
                f"{EVIDENCE_DOCUMENT_LIFECYCLE_STATES}."
            )
        return value

    @validates("scan_outcome")
    def _validate_scan_outcome(self, _key: str, value: str) -> str:
        if value not in SCAN_OUTCOMES:
            raise ValueError(
                f"Invalid scan_outcome {value!r}; expected one of {SCAN_OUTCOMES}."
            )
        return value

    @validates("review_status")
    def _validate_review_status(self, _key: str, value: str) -> str:
        if value not in REVIEW_STATUSES:
            raise ValueError(
                f"Invalid review_status {value!r}; expected one of {REVIEW_STATUSES}."
            )
        return value


class ScanJob(Base):
    """Persistent DB-backed asynchronous antivirus scan job for quarantined documents."""

    __tablename__ = "scan_jobs"
    __table_args__ = (
        Index("ix_scan_jobs_status_available", "status", "available_at"),
        Index("ix_scan_jobs_lease", "status", "lease_expires_at"),
        Index(
            "uq_scan_jobs_active_document",
            "document_id",
            unique=True,
            sqlite_where=text("status IN ('QUEUED', 'RUNNING', 'RETRY_WAIT')"),
            postgresql_where=text("status IN ('QUEUED', 'RUNNING', 'RETRY_WAIT')"),
        ),
        CheckConstraint(
            "status IN ('QUEUED', 'RUNNING', 'RETRY_WAIT', 'SUCCEEDED', 'FAILED')",
            name="ck_scan_jobs_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_scan_jobs_attempt_nonneg"),
        CheckConstraint("max_attempts >= 1", name="ck_scan_jobs_max_attempts"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("evidence_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(default="QUEUED", nullable=False)
    attempt_count: Mapped[int] = mapped_column(default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(default=3, nullable=False)
    worker_id: Mapped[str] = mapped_column(default="", nullable=False)
    claim_token_digest: Mapped[str] = mapped_column(default="", nullable=False)
    dispatch_status: Mapped[str] = mapped_column(default="", nullable=False)
    last_error: Mapped[str] = mapped_column(default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    available_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    document: Mapped["EvidenceDocument"] = relationship(
        "EvidenceDocument", lazy="selectin"
    )

    @validates("status")
    def _validate_status(self, _key: str, value: str) -> str:
        if value not in SCAN_JOB_STATES:
            raise ValueError(
                f"Invalid scan job status {value!r}; expected one of {SCAN_JOB_STATES}."
            )
        return value


class ScanRunnerNonce(Base):
    """Single-use cryptographic nonce for GitHub Actions runner callback replay defense."""

    __tablename__ = "scan_runner_nonces"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    nonce: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class UserRole(Base):
    """Server-authoritative RBAC role keyed by verified Google subject identifier."""

    __tablename__ = "user_roles"
    __table_args__ = (
        CheckConstraint("role IN ('ADMIN', 'USER')", name="ck_user_roles_valid_role"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    subject: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    role: Mapped[str] = mapped_column(default="USER", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )
    assigned_by: Mapped[str] = mapped_column(
        default="system:default", nullable=False
    )

    @validates("role")
    def _validate_role(self, _key: str, value: str) -> str:
        if value not in USER_ROLES:
            raise ValueError(f"Invalid role {value!r}; expected 'ADMIN' or 'USER'.")
        return value


class EvidenceReview(Base):
    """Immutable audit record of an ADMIN review decision on an EvidenceDocument."""

    __tablename__ = "evidence_reviews"
    __table_args__ = (
        Index("ix_evidence_reviews_document", "document_id"),
        Index("ix_evidence_reviews_reviewed_at", "reviewed_at"),
        CheckConstraint(
            "action IN ('ACCEPTED', 'REJECTED')",
            name="ck_evidence_reviews_action",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("evidence_documents.id", ondelete="RESTRICT"),
        nullable=False,
    )
    action: Mapped[str] = mapped_column(nullable=False)
    previous_lifecycle_status: Mapped[str] = mapped_column(nullable=False)
    new_lifecycle_status: Mapped[str] = mapped_column(nullable=False)
    previous_review_status: Mapped[str] = mapped_column(nullable=False)
    new_review_status: Mapped[str] = mapped_column(nullable=False)
    reviewer_subject: Mapped[str] = mapped_column(nullable=False)
    review_notes: Mapped[str] = mapped_column(default="", nullable=False)
    rejection_reason: Mapped[str] = mapped_column(default="", nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    promoted_evidence_id: Mapped[int | None] = mapped_column(
        ForeignKey("evidence.id", ondelete="RESTRICT"),
        nullable=True,
        default=None,
    )
    evaluation_run_id: Mapped[str | None] = mapped_column(nullable=True, default=None)
    ledger_seq: Mapped[int | None] = mapped_column(nullable=True, default=None)

    document: Mapped["EvidenceDocument"] = relationship(
        "EvidenceDocument", lazy="selectin"
    )

    @validates("action")
    def _validate_action(self, _key: str, value: str) -> str:
        if value not in REVIEW_ACTIONS:
            raise ValueError(
                f"Invalid review action {value!r}; expected one of {REVIEW_ACTIONS}."
            )
        return value


class LedgerOutbox(Base):
    """Durable transactional outbox guaranteeing DB-to-ledger consistency across crashes."""

    __tablename__ = "ledger_outbox"
    __table_args__ = (
        Index("ix_ledger_outbox_status_id", "status", "id"),
        CheckConstraint(
            "status IN ('PENDING', 'PUBLISHED')",
            name="ck_ledger_outbox_status",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    idempotency_key: Mapped[str] = mapped_column(unique=True, nullable=False)
    payload_type: Mapped[str] = mapped_column(nullable=False)
    payload_id: Mapped[str] = mapped_column(nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(default="PENDING", nullable=False)
    ledger_seq: Mapped[int | None] = mapped_column(nullable=True, default=None)
    target_table: Mapped[str] = mapped_column(default="", nullable=False)
    target_id: Mapped[int | None] = mapped_column(nullable=True, default=None)
    attempts: Mapped[int] = mapped_column(default=0, nullable=False)
    last_error: Mapped[str] = mapped_column(default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    @validates("status")
    def _validate_status(self, _key: str, value: str) -> str:
        if value not in OUTBOX_STATES:
            raise ValueError(
                f"Invalid outbox status {value!r}; expected one of {OUTBOX_STATES}."
            )
        return value


_IMMUTABLE_REVIEW_FIELDS = (
    "document_id",
    "action",
    "previous_lifecycle_status",
    "new_lifecycle_status",
    "previous_review_status",
    "new_review_status",
    "reviewer_subject",
    "review_notes",
    "rejection_reason",
    "reviewed_at",
    "promoted_evidence_id",
    "evaluation_run_id",
)


@event.listens_for(EvidenceReview, "before_delete")
def _prevent_evidence_review_delete(_mapper: Any, _connection: Any, _target: EvidenceReview) -> None:
    """Reject any ORM deletion of immutable EvidenceReview audit records."""
    raise ValueError("EvidenceReview audit records are immutable and cannot be deleted.")


@event.listens_for(EvidenceReview, "before_update")
def _prevent_evidence_review_update(_mapper: Any, _connection: Any, target: EvidenceReview) -> None:
    """Reject ORM modifications to EvidenceReview except one-time ledger_seq backfill."""
    state = inspect(target)
    for field_name in _IMMUTABLE_REVIEW_FIELDS:
        if state.attrs[field_name].history.has_changes():
            raise ValueError(
                f"EvidenceReview.{field_name} is immutable and cannot be modified."
            )
    ledger_hist = state.attrs["ledger_seq"].history
    if ledger_hist.has_changes():
        prev = ledger_hist.deleted[0] if ledger_hist.deleted else None
        if prev is not None:
            raise ValueError("EvidenceReview.ledger_seq cannot be modified once recorded.")


@event.listens_for(EvidenceDocument, "before_delete")
def _prevent_reviewed_document_delete(_mapper: Any, _connection: Any, target: EvidenceDocument) -> None:
    """Reject ORM deletion of EvidenceDocument records that have review history."""
    if target.review_status in ("ACCEPTED", "REJECTED") or target.reviewed_at is not None:
        raise ValueError("EvidenceDocument records with review history cannot be deleted.")
    sess = Session.object_session(target)
    if sess is not None and any(
        isinstance(obj, EvidenceReview) and obj.document_id == target.id
        for obj in sess.identity_map.values()
    ):
        raise ValueError("EvidenceDocument records with review history cannot be deleted.")


class LedgerEntryRecord(Base):
    """Authoritative persistent, append-only hash-chained ledger record."""

    __tablename__ = "ledger_entries"
    __table_args__ = (
        CheckConstraint("seq >= 0", name="ck_ledger_entries_seq_nonneg"),
    )

    seq: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    timestamp: Mapped[str] = mapped_column(nullable=False)
    payload_type: Mapped[str] = mapped_column(nullable=False)
    payload_id: Mapped[str] = mapped_column(nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    payload_hash: Mapped[str] = mapped_column(nullable=False)
    leaf_hash: Mapped[str] = mapped_column(unique=True, nullable=False)
    prev_leaf_hash: Mapped[str] = mapped_column(nullable=False)
    merkle_root: Mapped[str] = mapped_column(nullable=False)
    outbox_key: Mapped[str | None] = mapped_column(unique=True, nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


@event.listens_for(LedgerEntryRecord, "before_delete")
def _prevent_ledger_entry_delete(_mapper: Any, _connection: Any, _target: LedgerEntryRecord) -> None:
    """Reject any ORM deletion of append-only LedgerEntryRecord rows."""
    raise ValueError("LedgerEntryRecord rows are append-only and cannot be deleted.")


@event.listens_for(LedgerEntryRecord, "before_update")
def _prevent_ledger_entry_update(_mapper: Any, _connection: Any, _target: LedgerEntryRecord) -> None:
    """Reject any ORM update of immutable LedgerEntryRecord rows."""
    raise ValueError("LedgerEntryRecord rows are append-only and cannot be modified.")

