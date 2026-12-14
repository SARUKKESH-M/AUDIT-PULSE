"""SQLAlchemy 2.0 ORM models for AuditPulse GRC entities."""

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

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

