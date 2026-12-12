"""GitHub evidence collection adapter supporting deterministic mock and live API modes."""

import asyncio
from datetime import datetime, timezone
import hashlib
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.db import Control, Evidence, Framework

MOCK_FILE_RESULTS: dict[str, tuple[str, str]] = {
    "SECURITY.md": ("present", "mock-security-policy-v1"),
    "CODEOWNERS": ("present", "mock-codeowners-v1"),
    ".github/workflows/ci.yml": ("present", "mock-ci-workflow-v1"),
}

MOCK_BRANCH_PROTECTION: dict[str, bool] = {
    "main": True,
}


class GitHubAdapter:
    """Collects compliance proof from GitHub repositories or deterministic mock data."""

    def __init__(self, token: str = "") -> None:
        self.token = token or settings.github_token
        self._client: Any = None

    def _is_mock(self) -> bool:
        """Return True when no GitHub token is configured."""
        return not self.token

    def _get_client(self) -> Any:
        """Lazily initialize the PyGithub client only in real API mode."""
        if self._client is None:
            from github import Github

            self._client = Github(self.token)
        return self._client

    async def collect_for_control(
        self,
        repo_full_name: str,
        control: Control,
        run_id: str,
    ) -> Evidence:
        """Collect evidence for a single control in mock or thread-pooled real mode."""
        if self._is_mock():
            return self._mock_collect(repo_full_name, control, run_id)
        return await asyncio.to_thread(
            self._real_collect,
            repo_full_name,
            control,
            run_id,
        )

    def _mock_collect(
        self,
        repo_full_name: str,
        control: Control,
        run_id: str,
    ) -> Evidence:
        """Return deterministic mock evidence for offline tests and demos."""
        source = f"github:{repo_full_name}"
        kind = control.evidence_kind
        spec = control.evidence_spec or {}
        collected_at = datetime.now(timezone.utc)

        if kind == "github_file":
            path = str(spec.get("path", ""))
            if path in MOCK_FILE_RESULTS:
                status, content = MOCK_FILE_RESULTS[path]
                content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
                raw: dict[str, Any] = {
                    "path": path,
                    "size": len(content),
                    "mock": True,
                }
                detail = (
                    f"File {path} found in {repo_full_name} "
                    f"(mock mode, {len(content)} bytes)."
                )
            else:
                status = "missing"
                content_hash = ""
                raw = {"path": path, "mock": True}
                detail = f"File {path} not found in {repo_full_name} (mock mode)."

        elif kind == "github_branch_protection":
            branch = str(spec.get("branch", "main"))
            protected = MOCK_BRANCH_PROTECTION.get(branch, False)
            status = "present" if protected else "missing"
            content_hash = hashlib.sha256(
                f"protected:{branch}:{protected}".encode("utf-8")
            ).hexdigest()
            raw = {"branch": branch, "protected": protected, "mock": True}
            state_label = "enabled" if protected else "disabled"
            detail = f"Branch {branch} protection {state_label} (mock mode)."

        elif kind == "document":
            status = "missing"
            content_hash = ""
            raw = {"mock": True}
            detail = (
                "Document evidence requires manual upload "
                "(not auto-checkable from GitHub)."
            )

        else:
            status = "error"
            content_hash = ""
            raw = {}
            detail = f"Unknown evidence kind: {kind}"

        return Evidence(
            source=source,
            control_id=control.id,
            spec_kind=kind,
            status=status,
            content_hash=content_hash,
            collected_at=collected_at,
            raw=raw,
            detail=detail,
            run_id=run_id,
        )

    def _real_collect(
        self,
        repo_full_name: str,
        control: Control,
        run_id: str,
    ) -> Evidence:
        """Collect live evidence from GitHub via PyGithub (runs in worker thread)."""
        source = f"github:{repo_full_name}"
        kind = control.evidence_kind
        spec = control.evidence_spec or {}
        collected_at = datetime.now(timezone.utc)

        client = self._get_client()
        try:
            repo = client.get_repo(repo_full_name)
        except Exception:
            return Evidence(
                source=source,
                control_id=control.id,
                spec_kind=kind,
                status="error",
                content_hash="",
                collected_at=collected_at,
                raw={},
                detail="Repository not found or not accessible.",
                run_id=run_id,
            )

        if kind == "github_file":
            path = str(spec.get("path", ""))
            try:
                content = repo.get_contents(path)
                if isinstance(content, list):
                    raise ValueError(f"Path {path} is a directory, expected a file")
                file_bytes = content.decoded_content
                content_hash = hashlib.sha256(file_bytes).hexdigest()
                return Evidence(
                    source=source,
                    control_id=control.id,
                    spec_kind=kind,
                    status="present",
                    content_hash=content_hash,
                    collected_at=collected_at,
                    raw={"path": path, "size": content.size, "sha": content.sha},
                    detail=(
                        f"File {path} found ({content.size} bytes, "
                        f"GitHub SHA {content.sha[:7]})."
                    ),
                    run_id=run_id,
                )
            except Exception:
                return Evidence(
                    source=source,
                    control_id=control.id,
                    spec_kind=kind,
                    status="missing",
                    content_hash="",
                    collected_at=collected_at,
                    raw={"path": path},
                    detail=f"File {path} not found in {repo_full_name}.",
                    run_id=run_id,
                )

        if kind == "github_branch_protection":
            branch = str(spec.get("branch", "main"))
            try:
                branch_obj = repo.get_branch(branch)
                protected = bool(branch_obj.protected)
                content_hash = hashlib.sha256(
                    f"protected:{branch}:{protected}".encode("utf-8")
                ).hexdigest()
                state_label = "enabled" if protected else "disabled"
                return Evidence(
                    source=source,
                    control_id=control.id,
                    spec_kind=kind,
                    status="present" if protected else "missing",
                    content_hash=content_hash,
                    collected_at=collected_at,
                    raw={"branch": branch, "protected": protected},
                    detail=f"Branch {branch} protection: {state_label}.",
                    run_id=run_id,
                )
            except Exception as exc:
                return Evidence(
                    source=source,
                    control_id=control.id,
                    spec_kind=kind,
                    status="error",
                    content_hash="",
                    collected_at=collected_at,
                    raw={"branch": branch, "error": str(exc)},
                    detail=f"Could not check branch {branch}: {exc}",
                    run_id=run_id,
                )

        if kind == "document":
            return Evidence(
                source=source,
                control_id=control.id,
                spec_kind=kind,
                status="missing",
                content_hash="",
                collected_at=collected_at,
                raw={},
                detail="Document evidence requires manual upload.",
                run_id=run_id,
            )

        return Evidence(
            source=source,
            control_id=control.id,
            spec_kind=kind,
            status="error",
            content_hash="",
            collected_at=collected_at,
            raw={},
            detail=f"Unknown evidence kind: {kind}",
            run_id=run_id,
        )


async def collect_evidence_for_framework(
    session: AsyncSession,
    repo: str,
    framework_code: str,
) -> list[Evidence]:
    """Collect and persist an evidence snapshot for every control in a framework."""
    fw_result = await session.execute(
        select(Framework).where(Framework.code == framework_code)
    )
    framework = fw_result.scalar_one_or_none()
    if framework is None:
        raise ValueError(f"framework {framework_code} not found")

    ctrl_result = await session.execute(
        select(Control)
        .where(Control.framework_id == framework.id)
        .order_by(Control.code.asc())
    )
    controls = ctrl_result.scalars().all()
    if not controls:
        raise ValueError(f"framework {framework_code} has no controls")

    run_id = f"run-{uuid.uuid4().hex[:12]}"
    adapter = GitHubAdapter()
    collected: list[Evidence] = []

    for control in controls:
        evidence = await adapter.collect_for_control(repo, control, run_id)
        session.add(evidence)
        collected.append(evidence)

    await session.commit()
    for evidence in collected:
        await session.refresh(evidence)
    return collected

