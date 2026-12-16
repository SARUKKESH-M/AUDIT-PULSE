"""Private streaming document storage abstraction for local disk, R2, and Supabase Storage."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import time
from typing import IO, Any, Protocol, runtime_checkable
import uuid

from app.core.config import DATA_DIR, settings

_KEY_SEGMENT_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_STREAM_CHUNK_BYTES = 64 * 1024
_SIGNED_URL_QUERY_RE = re.compile(r"(https?://[^\s'\"<>?]+)\?[^\s'\"<>]+", re.IGNORECASE)


def redact_signed_url(message: str) -> str:
    """Strip query parameters from HTTP(S) URLs so presigned tokens/signatures never leak."""
    return _SIGNED_URL_QUERY_RE.sub(r"\1?[REDACTED]", message)


class StorageError(RuntimeError):
    """Raised when reading, writing, or deleting a document object fails."""


def generate_quarantine_storage_key(now: datetime | None = None) -> str:
    """Generate an opaque, unguessable storage key under a private quarantine prefix."""
    ts = now or datetime.now(timezone.utc)
    return f"quarantine/{ts:%Y}/{ts:%m}/{uuid.uuid4().hex}"


def validate_storage_key(storage_key: str) -> PurePosixPath:
    """Validate canonical relative storage keys without traversal or control characters."""
    if not storage_key or "\x00" in storage_key or "\\" in storage_key:
        raise StorageError("Invalid document storage key.")
    if storage_key.startswith("/") or ":" in storage_key:
        raise StorageError("Invalid document storage key.")

    parts = storage_key.split("/")
    if any(not p or p in (".", "..") or not _KEY_SEGMENT_RE.fullmatch(p) for p in parts):
        raise StorageError("Invalid document storage key.")
    return PurePosixPath(*parts)


@runtime_checkable
class DocumentStorage(Protocol):
    """Protocol for private binary evidence storage backends."""

    @property
    def backend_name(self) -> str:
        """Canonical storage backend identifier ('local', 'r2', or 'supabase')."""

    def put_stream(
        self,
        storage_key: str,
        stream: IO[bytes],
        size_bytes: int | None = None,
        content_type: str | None = None,
    ) -> None:
        """Persist a binary stream at storage_key without buffering unnecessarily."""

    @contextmanager
    def open_stream(self, storage_key: str) -> Iterator[IO[bytes]]:
        """Open a readable binary stream for storage_key."""

    def delete_object(self, storage_key: str) -> None:
        """Delete storage_key if present; ignore missing objects."""

    def object_exists(self, storage_key: str) -> bool:
        """Return True when storage_key currently exists in storage."""


class LocalStorageBackend:
    """Local filesystem quarantine storage with canonical path containment."""

    backend_name = "local"

    def __init__(self, root_dir: Path | None = None) -> None:
        base = root_dir or (DATA_DIR / "evidence_storage")
        base.mkdir(parents=True, exist_ok=True)
        self.root_dir = base.resolve()

    def _resolve_target(self, storage_key: str) -> Path:
        rel = validate_storage_key(storage_key)
        target_parent = (self.root_dir / rel.parent).resolve()
        if not (target_parent == self.root_dir or target_parent.is_relative_to(self.root_dir)):
            raise StorageError("Storage key resolves outside storage root.")
        target = (self.root_dir / rel).resolve()
        if target == self.root_dir or not target.is_relative_to(self.root_dir):
            raise StorageError("Storage key resolves outside storage root.")
        if target.is_symlink():
            raise StorageError("Symlinks are not permitted in document storage.")
        return target

    def put_stream(
        self,
        storage_key: str,
        stream: IO[bytes],
        size_bytes: int | None = None,
        content_type: str | None = None,
    ) -> None:
        _ = size_bytes, content_type
        target = self._resolve_target(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)

        tmp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=target.parent,
                prefix=".upload_",
                delete=False,
            ) as tmp_file:
                tmp_path = tmp_file.name
                shutil.copyfileobj(stream, tmp_file, length=_STREAM_CHUNK_BYTES)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            for attempt in range(4):
                try:
                    os.replace(tmp_path, target)
                    break
                except PermissionError:
                    if attempt == 3:
                        raise
                    time.sleep(0.02 * (attempt + 1))
            tmp_path = None
        except OSError as exc:
            raise StorageError("Failed to persist uploaded document to local storage.") from exc
        finally:
            if tmp_path is not None:
                try:
                    Path(tmp_path).unlink(missing_ok=True)
                except OSError:
                    pass

    @contextmanager
    def open_stream(self, storage_key: str) -> Iterator[IO[bytes]]:
        target = self._resolve_target(storage_key)
        if not target.is_file():
            raise StorageError("Requested document object does not exist.")
        try:
            with target.open("rb") as handle:
                yield handle
        except OSError as exc:
            raise StorageError("Failed to read document from local storage.") from exc

    def delete_object(self, storage_key: str) -> None:
        target = self._resolve_target(storage_key)
        try:
            target.unlink(missing_ok=True)
        except OSError as exc:
            raise StorageError("Failed to remove document from local storage.") from exc

    def object_exists(self, storage_key: str) -> bool:
        target = self._resolve_target(storage_key)
        return target.is_file()


class _S3CompatibleStorageBackend:
    """Shared S3-compatible private object storage operations using boto3 SigV4."""

    backend_name: str = ""
    _provider_label: str = "S3"

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
        region_name: str,
        addressing_style: str | None = None,
        client: Any = None,
    ) -> None:
        clean_bucket = bucket_name.strip()
        if not clean_bucket:
            raise StorageError(f"{self._provider_label} bucket name is required.")
        self.bucket_name = clean_bucket
        if client is not None:
            self._client = client
            return

        clean_endpoint = endpoint_url.strip().rstrip("/")
        clean_key_id = access_key_id.strip()
        clean_secret = secret_access_key.strip()
        clean_region = region_name.strip()
        if not clean_endpoint or not clean_key_id or not clean_secret or not clean_region:
            raise StorageError(f"{self._provider_label} configuration is incomplete.")

        import boto3
        from botocore.config import Config

        config_kwargs: dict[str, Any] = {"signature_version": "s3v4"}
        if addressing_style:
            config_kwargs["s3"] = {"addressing_style": addressing_style}

        self._client = boto3.client(
            "s3",
            endpoint_url=clean_endpoint,
            aws_access_key_id=clean_key_id,
            aws_secret_access_key=clean_secret,
            region_name=clean_region,
            config=Config(**config_kwargs),
        )

    def put_stream(
        self,
        storage_key: str,
        stream: IO[bytes],
        size_bytes: int | None = None,
        content_type: str | None = None,
    ) -> None:
        _ = size_bytes
        clean_key = validate_storage_key(storage_key).as_posix()
        extra_args: dict[str, Any] = {}
        if content_type:
            extra_args["ContentType"] = content_type
        try:
            if extra_args:
                self._client.upload_fileobj(
                    stream,
                    self.bucket_name,
                    clean_key,
                    ExtraArgs=extra_args,
                )
            else:
                self._client.upload_fileobj(stream, self.bucket_name, clean_key)
        except Exception as exc:
            raise StorageError(
                f"Failed to persist uploaded document to {self._provider_label} storage."
            ) from exc

    @contextmanager
    def open_stream(self, storage_key: str) -> Iterator[IO[bytes]]:
        clean_key = validate_storage_key(storage_key).as_posix()
        body: Any = None
        try:
            response = self._client.get_object(Bucket=self.bucket_name, Key=clean_key)
            body = response["Body"]
            yield body
        except Exception as exc:
            raise StorageError(
                f"Failed to read document from {self._provider_label} storage."
            ) from exc
        finally:
            if body is not None and hasattr(body, "close"):
                try:
                    body.close()
                except Exception:
                    pass

    def delete_object(self, storage_key: str) -> None:
        clean_key = validate_storage_key(storage_key).as_posix()
        try:
            self._client.delete_object(Bucket=self.bucket_name, Key=clean_key)
        except Exception as exc:
            raise StorageError(
                f"Failed to delete document from {self._provider_label} storage."
            ) from exc

    def object_exists(self, storage_key: str) -> bool:
        clean_key = validate_storage_key(storage_key).as_posix()
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=clean_key)
            return True
        except Exception as exc:
            response = getattr(exc, "response", None)
            if isinstance(response, dict):
                status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                code = str(response.get("Error", {}).get("Code", ""))
                if status == 404 or code in ("404", "NoSuchKey", "NotFound"):
                    return False
            raise StorageError(
                f"Failed to check document existence in {self._provider_label} storage."
            ) from exc

    def generate_signed_download_url(
        self,
        storage_key: str,
        *,
        expires_in: int,
    ) -> str:
        """Mint a short-lived, read-only presigned GET URL for a single private object."""
        if expires_in <= 0:
            raise StorageError("Signed URL expiration must be positive.")
        clean_key = validate_storage_key(storage_key).as_posix()
        try:
            url = self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket_name, "Key": clean_key},
                ExpiresIn=int(expires_in),
            )
        except Exception as exc:
            raise StorageError(
                f"Failed to generate signed download URL from {self._provider_label} storage."
            ) from exc
        if not isinstance(url, str) or not url.strip():
            raise StorageError(
                f"{self._provider_label} storage returned an empty signed download URL."
            )
        return url


class R2StorageBackend(_S3CompatibleStorageBackend):
    """Private Cloudflare R2 S3-compatible object storage (no public URLs)."""

    backend_name = "r2"
    _provider_label = "R2"

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket_name: str,
        access_key_id: str,
        secret_access_key: str,
        region_name: str = "auto",
        client: Any = None,
    ) -> None:
        super().__init__(
            endpoint_url=endpoint_url,
            bucket_name=bucket_name,
            access_key_id=access_key_id,
            secret_access_key=secret_access_key,
            region_name=region_name.strip() or "auto",
            addressing_style=None,
            client=client,
        )


class SupabaseStorageBackend(_S3CompatibleStorageBackend):
    """Private Supabase Storage S3-compatible backend with path-style SigV4 signing."""

    backend_name = "supabase"
    _provider_label = "Supabase"

    def __init__(
        self,
        *,
        endpoint_url: str,
        bucket_name: str,
        region_name: str,
        access_key_id: str,
        secret_access_key: str,
        client: Any = None,
    ) -> None:
        clean_region = region_name.strip()
        if not clean_region or clean_region.lower() == "auto":
            raise StorageError(
                "Supabase Storage requires an explicit project region (not 'auto')."
            )
        super().__init__(
            endpoint_url=endpoint_url,
            bucket_name=bucket_name,
            access_key_id=access_key_id,
            secret_access_key=secret_access_key,
            region_name=clean_region,
            addressing_style="path",
            client=client,
        )


def get_document_storage() -> DocumentStorage:
    """Return the configured private DocumentStorage implementation."""
    if settings.storage_backend == "supabase":
        if not settings.is_supabase_storage_configured:
            raise StorageError("Supabase Storage is selected but not configured.")
        return SupabaseStorageBackend(
            endpoint_url=settings.supabase_storage_endpoint,
            bucket_name=settings.supabase_storage_bucket_name,
            region_name=settings.supabase_storage_region,
            access_key_id=settings.supabase_storage_access_key_id,
            secret_access_key=settings.supabase_storage_secret_access_key,
        )
    if settings.storage_backend == "r2":
        if not settings.is_r2_configured:
            raise StorageError("Cloudflare R2 storage is selected but not configured.")
        return R2StorageBackend(
            endpoint_url=settings.r2_endpoint,
            bucket_name=settings.r2_bucket_name,
            access_key_id=settings.r2_access_key_id,
            secret_access_key=settings.r2_secret_access_key,
            region_name=settings.r2_region,
        )
    return LocalStorageBackend()
