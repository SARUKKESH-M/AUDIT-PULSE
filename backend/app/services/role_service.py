"""Server-authoritative user role resolution and first-Admin bootstrap preparation."""

import hmac

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.db import UserRole

ROLE_ADMIN = "ADMIN"
ROLE_USER = "USER"
VALID_ROLES = frozenset({ROLE_ADMIN, ROLE_USER})


def normalize_role(role: str) -> str:
    """Validate and return canonical RBAC role ('ADMIN' or 'USER')."""
    clean = role.strip().upper()
    if clean not in VALID_ROLES:
        raise ValueError(f"Unsupported role {role!r}; expected 'ADMIN' or 'USER'.")
    return clean


def resolve_bootstrap_role(verified_email: str, *, email_verified: bool = True) -> str:
    """Determine initial role strictly from verified server claims and private config."""
    if not email_verified:
        return ROLE_USER

    configured = settings.admin_bootstrap_email.strip().lower()
    candidate = verified_email.strip().lower()
    if not configured or not candidate:
        return ROLE_USER

    if hmac.compare_digest(candidate.encode("utf-8"), configured.encode("utf-8")):
        return ROLE_ADMIN
    return ROLE_USER


async def ensure_user_role(
    db: AsyncSession,
    *,
    subject: str,
    verified_email: str,
    email_verified: bool = True,
) -> UserRole:
    """Return existing UserRole for subject or create default/bootstrapped role."""
    clean_subject = subject.strip()
    if not clean_subject:
        raise ValueError("Authenticated Google subject is required for role lookup.")

    existing = await db.execute(
        select(UserRole).where(UserRole.subject == clean_subject)
    )
    current = existing.scalar_one_or_none()
    if current is not None:
        return current

    target_role = ROLE_USER
    assigned_by = "system:default"

    if resolve_bootstrap_role(verified_email, email_verified=email_verified) == ROLE_ADMIN:
        admin_count_res = await db.execute(
            select(func.count(UserRole.id)).where(UserRole.role == ROLE_ADMIN)
        )
        existing_admins = int(admin_count_res.scalar_one() or 0)
        if existing_admins == 0:
            target_role = ROLE_ADMIN
            assigned_by = "system:bootstrap"

    record = UserRole(
        subject=clean_subject,
        role=target_role,
        assigned_by=assigned_by,
    )
    db.add(record)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        retry = await db.execute(
            select(UserRole).where(UserRole.subject == clean_subject)
        )
        resolved = retry.scalar_one_or_none()
        if resolved is None:
            raise
        return resolved

    await db.refresh(record)
    return record


async def get_user_role(db: AsyncSession, subject: str) -> str:
    """Look up persisted role for Google subject, defaulting safely to USER."""
    clean_subject = subject.strip()
    if not clean_subject:
        return ROLE_USER

    res = await db.execute(
        select(UserRole.role).where(UserRole.subject == clean_subject)
    )
    role = res.scalar_one_or_none()
    return role if role in VALID_ROLES else ROLE_USER
