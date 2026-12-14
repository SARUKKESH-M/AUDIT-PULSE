"""Google ID-token verification, replay defense, HMAC sessions, and IP rate limiting."""

import asyncio
import base64
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import threading
import time
from typing import Any

from google.auth.exceptions import GoogleAuthError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import (
    MIN_SESSION_SECRET_BYTES,
    MIN_SESSION_SECRET_UNIQUE_BYTES,
    settings,
)
from app.models.db import AuthNonce, RedeemedGoogleToken, UserSession

_GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
_GOOGLE_TRANSPORT = google_requests.Request()
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_DEV_ENVIRONMENTS = frozenset({"development", "dev", "local", "test"})


class AuthConfigurationError(RuntimeError):
    """Raised when required authentication configuration is absent or weak."""


class AuthVerificationError(ValueError):
    """Raised when a Google ID token, nonce, or session token is invalid."""


@dataclass(frozen=True)
class GoogleIdentity:
    """Verified identity claims extracted from a Google ID token."""

    subject: str
    email: str
    name: str
    picture: str
    expires_at: datetime


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Server-verified caller context attached to authenticated API requests."""

    auth_type: str
    session_id: str | None
    subject: str
    email: str
    name: str
    picture: str
    expires_at: datetime | None


class SlidingWindowRateLimiter:
    """In-memory per-IP sliding window rate limiter for public auth endpoints."""

    def __init__(self, max_requests: int = 15, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> tuple[bool, int]:
        """Record a hit for key and return (allowed, retry_after_seconds)."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if len(self._hits) > 4096:
                stale = [
                    k for k, q in self._hits.items() if not q or q[-1] <= cutoff
                ]
                for k in stale:
                    del self._hits[k]

            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(bucket[0] + self.window_seconds - now) + 1)
                return False, retry_after

            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets."""
        with self._lock:
            self._hits.clear()


auth_rate_limiter = SlidingWindowRateLimiter(max_requests=15, window_seconds=60)
nonce_rate_limiter = SlidingWindowRateLimiter(max_requests=30, window_seconds=60)


def _is_development_env() -> bool:
    """Return True only when running in an explicit development environment."""
    return settings.environment.strip().lower() in _DEV_ENVIRONMENTS


def validate_session_secret_strength(secret: str) -> None:
    """Enforce >=32 bytes of non-trivial session secret in non-development modes."""
    if _is_development_env():
        return
    stripped = secret.strip()
    secret_bytes = stripped.encode("utf-8")
    if (
        len(secret_bytes) < MIN_SESSION_SECRET_BYTES
        or len(set(secret_bytes)) < MIN_SESSION_SECRET_UNIQUE_BYTES
    ):
        raise AuthConfigurationError(
            "AUDITPULSE_SESSION_SECRET must contain at least 32 bytes "
            "of random material in production."
        )


def resolve_client_ip(
    peer_host: str | None,
    x_forwarded_for: str | None = None,
    trusted_cidrs: list[str] | None = None,
) -> str:
    """Resolve client IP, trusting X-Forwarded-For only from verified proxy peers."""
    direct_host = (peer_host or "").strip()
    if not direct_host:
        return "unknown"

    try:
        peer_ip = ipaddress.ip_address(direct_host)
    except ValueError:
        return direct_host

    cidrs = trusted_cidrs if trusted_cidrs is not None else settings.trusted_proxy_cidrs
    networks = [ipaddress.ip_network(cidr.strip(), strict=False) for cidr in cidrs]

    if not any(peer_ip in net for net in networks):
        return str(peer_ip)

    if not x_forwarded_for or not x_forwarded_for.strip():
        return str(peer_ip)

    raw_parts = [part.strip() for part in x_forwarded_for.split(",")]
    for raw_candidate in reversed(raw_parts):
        if not raw_candidate:
            return str(peer_ip)
        try:
            candidate_ip = ipaddress.ip_address(raw_candidate)
        except ValueError:
            return str(peer_ip)
        if not any(candidate_ip in net for net in networks):
            return str(candidate_ip)

    return str(peer_ip)


def _as_utc(value: datetime) -> datetime:
    """Return a timezone-aware UTC datetime, attaching UTC to naive SQLite values."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _b64url_encode(raw: bytes) -> str:
    """Encode bytes using unpadded URL-safe base64."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    """Decode strict unpadded URL-safe ASCII base64."""
    if not segment or not segment.isascii() or not _B64URL_RE.fullmatch(segment):
        raise AuthVerificationError("Malformed session token.")
    padding = "=" * (-len(segment) % 4)
    try:
        return base64.urlsafe_b64decode(
            segment.encode("ascii") + padding.encode("ascii")
        )
    except (ValueError, UnicodeEncodeError) as exc:
        raise AuthVerificationError("Malformed session token.") from exc


def _sign_segment(payload_b64: str, secret: str) -> str:
    """Compute HMAC-SHA256 signature over the encoded payload segment."""
    digest = hmac.new(
        secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _b64url_encode(digest)


def _validate_google_claims(
    claims: Any,
    expected_client_id: str,
    expected_nonce: str,
) -> GoogleIdentity:
    """Enforce audience, issuer, expiry, nonce, and verified-email claims."""
    if not isinstance(claims, dict):
        raise AuthVerificationError("Invalid Google ID token claims.")

    if claims.get("aud") != expected_client_id:
        raise AuthVerificationError("Google ID token audience mismatch.")

    if claims.get("iss") not in _GOOGLE_ISSUERS:
        raise AuthVerificationError("Invalid Google ID token issuer.")

    exp_claim = claims.get("exp")
    try:
        exp_ts = float(exp_claim)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise AuthVerificationError("Google ID token missing expiration.") from exc

    if exp_ts <= time.time():
        raise AuthVerificationError("Google ID token has expired.")

    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not token_nonce.strip():
        raise AuthVerificationError("Google ID token missing nonce.")
    if not hmac.compare_digest(
        token_nonce.strip().encode("utf-8"),
        expected_nonce.encode("utf-8"),
    ):
        raise AuthVerificationError("Google ID token nonce mismatch.")

    if claims.get("email_verified") is not True:
        raise AuthVerificationError("Google account email is not verified.")

    subject = str(claims.get("sub", "")).strip()
    email = str(claims.get("email", "")).strip()
    if not subject or not email:
        raise AuthVerificationError("Google ID token missing account identity.")

    return GoogleIdentity(
        subject=subject,
        email=email,
        name=str(claims.get("name", "")).strip(),
        picture=str(claims.get("picture", "")).strip(),
        expires_at=datetime.fromtimestamp(exp_ts, tz=timezone.utc),
    )


async def create_login_nonce(db: AsyncSession) -> AuthNonce:
    """Issue and persist a single-use cryptographic login nonce."""
    now = datetime.now(timezone.utc)
    await db.execute(delete(AuthNonce).where(AuthNonce.expires_at <= now))
    record = AuthNonce(
        nonce=secrets.token_urlsafe(32),
        created_at=now,
        expires_at=now + timedelta(seconds=settings.nonce_ttl_seconds),
        consumed=False,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    record.created_at = _as_utc(record.created_at)
    record.expires_at = _as_utc(record.expires_at)
    return record


async def _consume_login_nonce(db: AsyncSession, raw_nonce: str) -> None:
    """Atomically consume an unexpired login nonce or raise AuthVerificationError."""
    clean_nonce = raw_nonce.strip()
    if not clean_nonce:
        raise AuthVerificationError("Missing login nonce.")

    now = datetime.now(timezone.utc)
    stmt = (
        update(AuthNonce)
        .where(AuthNonce.nonce == clean_nonce, AuthNonce.consumed.is_(False))
        .values(consumed=True, consumed_at=now)
    )
    result = await db.execute(stmt)
    if (result.rowcount or 0) != 1:
        await db.rollback()
        raise AuthVerificationError("Login nonce is invalid or already used.")

    row_res = await db.execute(
        select(AuthNonce).where(AuthNonce.nonce == clean_nonce)
    )
    nonce_row = row_res.scalar_one_or_none()
    if nonce_row is None or _as_utc(nonce_row.expires_at) <= now:
        await db.commit()
        raise AuthVerificationError("Login nonce has expired.")


async def _record_redeemed_token(
    db: AsyncSession,
    raw_id_token: str,
    expires_at: datetime,
) -> None:
    """Persist SHA-256 digest of a redeemed Google ID token to block replays."""
    now = datetime.now(timezone.utc)
    await db.execute(
        delete(RedeemedGoogleToken).where(RedeemedGoogleToken.expires_at <= now)
    )
    digest = hashlib.sha256(raw_id_token.strip().encode("utf-8")).hexdigest()
    db.add(
        RedeemedGoogleToken(
            token_digest=digest,
            expires_at=expires_at,
            redeemed_at=now,
        )
    )
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise AuthVerificationError("Google ID token has already been redeemed.") from exc


async def verify_google_id_token(
    raw_id_token: str,
    expected_nonce: str,
) -> GoogleIdentity:
    """Verify a GIS Google ID token against Google's official verifier and nonce."""
    client_id = settings.google_client_id.strip()
    session_secret = settings.session_secret.strip()
    if not client_id or not session_secret:
        raise AuthConfigurationError(
            "Google authentication is not configured on the server."
        )
    validate_session_secret_strength(session_secret)

    clean_nonce = expected_nonce.strip()
    if not clean_nonce:
        raise AuthVerificationError("Missing login nonce.")

    token = raw_id_token.strip()
    if not token:
        raise AuthVerificationError("Missing Google ID token.")

    try:
        claims = await asyncio.to_thread(
            google_id_token.verify_oauth2_token,
            token,
            _GOOGLE_TRANSPORT,
            client_id,
        )
    except (ValueError, GoogleAuthError) as exc:
        raise AuthVerificationError("Invalid or expired Google ID token.") from exc

    return _validate_google_claims(claims, client_id, clean_nonce)


async def authenticate_google_login(
    db: AsyncSession,
    raw_id_token: str,
    nonce: str,
) -> tuple[str, UserSession]:
    """Verify Google ID token + nonce, prevent token replay, and issue session."""
    identity = await verify_google_id_token(raw_id_token, nonce)
    await _consume_login_nonce(db, nonce)
    await _record_redeemed_token(db, raw_id_token, identity.expires_at)
    return await create_user_session(db, identity)


async def create_user_session(
    db: AsyncSession,
    identity: GoogleIdentity,
) -> tuple[str, UserSession]:
    """Create a persisted session record and return a server-signed Bearer token."""
    secret = settings.session_secret.strip()
    if not secret:
        raise AuthConfigurationError("Session signing secret is not configured.")
    validate_session_secret_strength(secret)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=settings.session_ttl_seconds)
    session_id = secrets.token_urlsafe(32)

    record = UserSession(
        session_id=session_id,
        subject=identity.subject,
        email=identity.email,
        name=identity.name,
        picture=identity.picture,
        created_at=now,
        expires_at=expires_at,
        revoked=False,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    record.created_at = _as_utc(record.created_at)
    record.expires_at = _as_utc(record.expires_at)

    payload = {
        "sid": session_id,
        "sub": identity.subject,
        "email": identity.email,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(
        "utf-8"
    )
    payload_b64 = _b64url_encode(payload_bytes)
    sig_b64 = _sign_segment(payload_b64, secret)
    return f"{payload_b64}.{sig_b64}", record


async def verify_session_token(
    token: str,
    db: AsyncSession,
) -> AuthenticatedPrincipal:
    """Validate ASCII structure, HMAC signature, expiry, and DB session state."""
    secret = settings.session_secret.strip()
    if not secret:
        raise AuthVerificationError("Session verification is unavailable.")

    if not token or not token.isascii():
        raise AuthVerificationError("Malformed session token.")

    parts = token.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise AuthVerificationError("Malformed session token.")
    payload_b64, sig_b64 = parts

    if not _B64URL_RE.fullmatch(payload_b64) or not _B64URL_RE.fullmatch(sig_b64):
        raise AuthVerificationError("Malformed session token.")

    try:
        sig_bytes = sig_b64.encode("ascii")
        expected_bytes = _sign_segment(payload_b64, secret).encode("ascii")
    except UnicodeEncodeError as exc:
        raise AuthVerificationError("Malformed session token.") from exc

    if not hmac.compare_digest(sig_bytes, expected_bytes):
        raise AuthVerificationError("Invalid session signature.")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise AuthVerificationError("Malformed session payload.") from exc

    if not isinstance(payload, dict):
        raise AuthVerificationError("Malformed session payload.")

    sid = str(payload.get("sid", "")).strip()
    sub = str(payload.get("sub", "")).strip()
    email = str(payload.get("email", "")).strip()
    exp_val = payload.get("exp")
    if not sid or not sub or not email or not isinstance(exp_val, (int, float)):
        raise AuthVerificationError("Incomplete session claims.")

    if int(exp_val) <= int(time.time()):
        raise AuthVerificationError("Session token has expired.")

    result = await db.execute(
        select(UserSession).where(UserSession.session_id == sid)
    )
    record = result.scalar_one_or_none()
    if record is None or record.revoked:
        raise AuthVerificationError("Session is invalid or revoked.")

    expires_utc = _as_utc(record.expires_at)
    if expires_utc <= datetime.now(timezone.utc):
        raise AuthVerificationError("Session has expired.")

    if record.subject != sub or record.email != email:
        raise AuthVerificationError("Session identity mismatch.")

    return AuthenticatedPrincipal(
        auth_type="google",
        session_id=record.session_id,
        subject=record.subject,
        email=record.email,
        name=record.name,
        picture=record.picture,
        expires_at=expires_utc,
    )


async def revoke_user_session(db: AsyncSession, session_id: str) -> bool:
    """Invalidate a persisted user session immediately."""
    result = await db.execute(
        select(UserSession).where(UserSession.session_id == session_id)
    )
    record = result.scalar_one_or_none()
    if record is None:
        return False
    if not record.revoked:
        record.revoked = True
        record.revoked_at = datetime.now(timezone.utc)
        await db.commit()
    return True


async def authenticate_bearer_token(
    auth_header: str,
    db: AsyncSession,
) -> AuthenticatedPrincipal:
    """Authenticate either a legacy demo Bearer key or a signed user session token."""
    if not auth_header or not auth_header.isascii():
        raise AuthVerificationError("Invalid or missing authorization header.")

    scheme, _, raw_token = auth_header.strip().partition(" ")
    token = raw_token.strip()
    if scheme.lower() != "bearer" or not token:
        raise AuthVerificationError("Invalid authorization scheme.")

    expected_demo = settings.demo_api_key.strip()
    if expected_demo:
        try:
            demo_bytes = expected_demo.encode("utf-8")
            token_bytes = token.encode("ascii")
        except UnicodeEncodeError as exc:
            raise AuthVerificationError("Malformed authorization token.") from exc
        if hmac.compare_digest(token_bytes, demo_bytes):
            return AuthenticatedPrincipal(
                auth_type="demo_key",
                session_id=None,
                subject="demo",
                email="demo@auditpulse.local",
                name="Demo Reviewer",
                picture="",
                expires_at=None,
            )

    if settings.session_secret.strip():
        return await verify_session_token(token, db)

    raise AuthVerificationError("Valid authentication credentials required.")
