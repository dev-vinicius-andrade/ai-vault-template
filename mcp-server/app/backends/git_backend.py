"""Git vault backend.

Clones a remote Git repository into the working directory and keeps it
synchronised via fetch/merge/push cycles. Conflict resolution strategy
is configurable between ``remote-wins`` and ``local-wins``.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from .base import HealthStatus, SyncResult, VaultBackend, WatchCallback

logger = logging.getLogger(__name__)


class GitBackend(VaultBackend):
    """Vault backend synchronised through a Git remote.

    Environment variables:
        VAULT_GIT_REMOTE (required): clone URL.
        VAULT_GIT_BRANCH (default ``main``): branch to track.
        VAULT_GIT_TOKEN: optional personal-access token injected into the URL.
        VAULT_GIT_USER / VAULT_GIT_EMAIL: committer identity overrides.
        VAULT_GIT_SYNC_INTERVAL (default 300): polling interval for watch.
        VAULT_GIT_CONFLICT_STRATEGY (default ``remote-wins``): either
            ``remote-wins`` or ``local-wins``.
    """

    def __init__(self) -> None:
        self._remote: str | None = None
        self._branch: str = "main"
        self._conflict_strategy: str = "remote-wins"
        self._sync_interval: int = 300
        self._last_sync: str | None = None

    # -- helpers ------------------------------------------------------------

    @staticmethod
    def _strip_credentials(url: str) -> str:
        """Remove embedded user:pass or token@ from an HTTPS URL for comparison."""
        if url.startswith("https://") and "@" in url:
            # https://token@github.com/... -> https://github.com/...
            # https://user:pass@github.com/... -> https://github.com/...
            prefix = "https://"
            rest = url[len(prefix):]
            at_idx = rest.find("@")
            if at_idx != -1:
                return prefix + rest[at_idx + 1:]
        return url

    @staticmethod
    def _build_url(remote: str, token: str | None) -> str:
        """Inject a PAT into an HTTPS clone URL when provided."""
        clean = GitBackend._strip_credentials(remote)
        if token and clean.startswith("https://"):
            return clean.replace("https://", f"https://{token}@", 1)
        return clean

    async def _run_git(
        self, *args: str, cwd: Path | None = None
    ) -> tuple[int, str]:
        """Run a git command asynchronously and return (returncode, output)."""
        cmd = ["git", *args]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            cwd=cwd,
        )
        stdout, _ = await proc.communicate()
        return proc.returncode, stdout.decode(errors="replace").strip()

    # -- VaultBackend implementation ----------------------------------------

    @property
    def backend_type(self) -> str:
        return "git"

    async def init(self, working_dir: Path) -> None:
        """Clone the remote into *working_dir* or validate an existing clone."""
        remote = os.environ.get("VAULT_GIT_REMOTE")
        if not remote:
            raise RuntimeError("VAULT_GIT_REMOTE environment variable is required.")

        self._remote = remote
        self._branch = os.environ.get("VAULT_GIT_BRANCH", "main")
        self._conflict_strategy = os.environ.get(
            "VAULT_GIT_CONFLICT_STRATEGY", "remote-wins"
        )
        self._sync_interval = int(os.environ.get("VAULT_GIT_SYNC_INTERVAL", "300"))

        token = os.environ.get("VAULT_GIT_TOKEN")
        url = self._build_url(remote, token)

        git_dir = working_dir / ".git"
        if git_dir.is_dir():
            rc, current_url = await self._run_git(
                "remote", "get-url", "origin", cwd=working_dir
            )
            if rc != 0:
                raise RuntimeError(f"Failed to read origin URL: {current_url}")
            clean_current = self._build_url(current_url, None)
            clean_configured = self._build_url(remote, None)
            if clean_current != clean_configured:
                raise RuntimeError(
                    f"Existing clone remote {clean_current!r} does not match "
                    f"configured VAULT_GIT_REMOTE {clean_configured!r}."
                )
            logger.info("Validated existing Git clone at %s", working_dir)
        else:
            working_dir.mkdir(parents=True, exist_ok=True)
            rc, output = await self._run_git(
                "clone", "--branch", self._branch, url, str(working_dir)
            )
            if rc != 0:
                raise RuntimeError(f"git clone failed: {output}")
            logger.info("Cloned %s into %s", remote, working_dir)

        user = os.environ.get("VAULT_GIT_USER")
        email = os.environ.get("VAULT_GIT_EMAIL")
        if user:
            await self._run_git("config", "user.name", user, cwd=working_dir)
        if email:
            await self._run_git("config", "user.email", email, cwd=working_dir)

    async def sync_from_remote(self, working_dir: Path) -> SyncResult:
        """Fetch and merge (or reset) from the remote."""
        rc, fetch_out = await self._run_git("fetch", "origin", cwd=working_dir)
        if rc != 0:
            return SyncResult(
                success=False, error_message=f"git fetch failed: {fetch_out}"
            )

        if self._conflict_strategy == "remote-wins":
            rc, out = await self._run_git(
                "reset", "--hard", f"origin/{self._branch}", cwd=working_dir
            )
            if rc != 0:
                return SyncResult(
                    success=False, error_message=f"git reset failed: {out}"
                )
        else:
            rc, out = await self._run_git(
                "merge",
                "-X",
                "ours",
                f"origin/{self._branch}",
                "--no-edit",
                cwd=working_dir,
            )
            if rc != 0:
                return SyncResult(
                    success=False,
                    error_message=f"git merge failed: {out}",
                    conflict_resolution=[
                        "Merge had conflicts; resolved with local-wins."
                    ],
                )

        rc, diff_out = await self._run_git(
            "diff", "--stat", "HEAD@{1}", "HEAD", cwd=working_dir
        )
        files_changed = 0
        if rc == 0 and diff_out:
            for line in diff_out.splitlines():
                if "file" in line and "changed" in line:
                    try:
                        files_changed = int(line.strip().split()[0])
                    except (ValueError, IndexError):
                        pass
                    break

        self._last_sync = datetime.now(timezone.utc).isoformat()
        return SyncResult(success=True, files_changed=files_changed)

    async def sync_to_remote(self, working_dir: Path) -> SyncResult:
        """Stage, commit and push local changes. Skip if nothing changed."""
        rc, status_out = await self._run_git(
            "status", "--porcelain", cwd=working_dir
        )
        if rc != 0:
            return SyncResult(
                success=False, error_message=f"git status failed: {status_out}"
            )
        if not status_out.strip():
            return SyncResult(success=True, files_changed=0)

        await self._run_git("add", "-A", cwd=working_dir)
        rc, commit_out = await self._run_git(
            "commit", "-m", "vault sync: auto-commit", cwd=working_dir
        )
        if rc != 0:
            return SyncResult(
                success=False, error_message=f"git commit failed: {commit_out}"
            )

        rc, push_out = await self._run_git(
            "push", "origin", self._branch, cwd=working_dir
        )
        if rc != 0:
            return SyncResult(
                success=False, error_message=f"git push failed: {push_out}"
            )

        rc, diff_out = await self._run_git(
            "diff", "--stat", "HEAD~1", "HEAD", cwd=working_dir
        )
        files_changed = 0
        if rc == 0 and diff_out:
            for line in diff_out.splitlines():
                if "file" in line and "changed" in line:
                    try:
                        files_changed = int(line.strip().split()[0])
                    except (ValueError, IndexError):
                        pass
                    break

        self._last_sync = datetime.now(timezone.utc).isoformat()
        return SyncResult(success=True, files_changed=files_changed)

    async def watch(self, working_dir: Path, callback: WatchCallback) -> None:
        """Poll the remote periodically. Real-time watch is not supported."""
        logger.info(
            "Git watch polling every %ds (real-time watch not supported).",
            self._sync_interval,
        )
        try:
            while True:
                result = await self.sync_from_remote(working_dir)
                if result.success and result.files_changed > 0:
                    await callback(working_dir)
                await asyncio.sleep(self._sync_interval)
        except asyncio.CancelledError:
            logger.info("Git watch cancelled.")

    async def health_check(self) -> HealthStatus:
        """Verify the remote is reachable via ``git ls-remote``."""
        if self._remote is None:
            return HealthStatus(
                healthy=False,
                backend_type=self.backend_type,
                error_message="Backend not initialised.",
            )

        token = os.environ.get("VAULT_GIT_TOKEN")
        url = self._build_url(self._remote, token)
        rc, output = await self._run_git("ls-remote", url)
        if rc != 0:
            return HealthStatus(
                healthy=False,
                backend_type=self.backend_type,
                error_message=f"git ls-remote failed: {output}",
            )

        return HealthStatus(
            healthy=True,
            backend_type=self.backend_type,
            last_sync=self._last_sync,
            details={
                "remote": self._remote,
                "branch": self._branch,
                "conflict_strategy": self._conflict_strategy,
            },
        )