"""Filesystem vault backend.

The simplest backend: the vault directory *is* the source of truth.
Sync operations are no-ops and ``watch`` uses :mod:`watchdog` to detect
external changes so the MCP server can reload its index.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

from .base import HealthStatus, SyncResult, VaultBackend, WatchCallback

logger = logging.getLogger(__name__)


class FilesystemBackend(VaultBackend):
    """Vault backend backed by a local directory.

    Configuration is read from the ``VAULT_DIR`` environment variable at
    construction time.  All sync methods are no-ops because the local
    filesystem is already authoritative.
    """

    def __init__(self) -> None:
        self._vault_dir: Path | None = None
        self._last_sync: str | None = None

    # -- VaultBackend implementation ----------------------------------------

    @property
    def backend_type(self) -> str:
        return "filesystem"

    async def init(self, working_dir: Path) -> None:
        """Validate that VAULT_DIR exists and is readable/writable."""
        vault_dir_str = os.environ.get("VAULT_DIR")
        if not vault_dir_str:
            raise RuntimeError(
                "VAULT_DIR environment variable is required for the "
                "filesystem backend."
            )

        vault_dir = Path(vault_dir_str).expanduser().resolve()
        if not vault_dir.is_dir():
            raise RuntimeError(f"VAULT_DIR {vault_dir} does not exist or is not a directory.")

        # Check read/write access with a probe file.
        probe = vault_dir / ".vault_backend_probe"
        try:
            probe.write_text("probe")
            probe.unlink()
        except OSError as exc:
            raise RuntimeError(
                f"VAULT_DIR {vault_dir} is not readable/writable: {exc}"
            ) from exc

        self._vault_dir = vault_dir
        logger.info("Filesystem backend initialised with VAULT_DIR=%s", vault_dir)

    async def sync_from_remote(self, working_dir: Path) -> SyncResult:
        """No-op: local filesystem is the source of truth."""
        self._last_sync = datetime.now(timezone.utc).isoformat()
        return SyncResult(success=True, files_changed=0)

    async def sync_to_remote(self, working_dir: Path) -> SyncResult:
        """No-op: local filesystem is the source of truth."""
        self._last_sync = datetime.now(timezone.utc).isoformat()
        return SyncResult(success=True, files_changed=0)

    async def watch(self, working_dir: Path, callback: WatchCallback) -> None:
        """Use watchdog to monitor VAULT_DIR for external changes."""
        try:
            from watchdog.observers import Observer
            from watchdog.events import FileSystemEventHandler, FileSystemEvent
        except ImportError as exc:
            raise RuntimeError(
                "watchdog is required for filesystem watch. "
                "Install it with: pip install watchdog"
            ) from exc

        loop = asyncio.get_running_loop()

        class _Handler(FileSystemEventHandler):
            def on_any_event(self, event: FileSystemEvent) -> None:
                path = Path(event.src_path)
                asyncio.run_coroutine_threadsafe(callback(path), loop)

        observer = Observer()
        observer.schedule(_Handler(), str(self._vault_dir or working_dir), recursive=True)
        observer.start()
        logger.info("Filesystem watcher started on %s", self._vault_dir or working_dir)

        # Block until cancelled — the caller manages the lifecycle.
        try:
            while True:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            observer.stop()
            observer.join()
            logger.info("Filesystem watcher stopped.")

    async def health_check(self) -> HealthStatus:
        """Check that VAULT_DIR exists and is writable."""
        if self._vault_dir is None:
            return HealthStatus(
                healthy=False,
                backend_type=self.backend_type,
                error_message="Backend not initialised.",
            )

        if not self._vault_dir.is_dir():
            return HealthStatus(
                healthy=False,
                backend_type=self.backend_type,
                error_message=f"VAULT_DIR {self._vault_dir} no longer exists.",
            )

        writable = os.access(self._vault_dir, os.W_OK)
        if not writable:
            return HealthStatus(
                healthy=False,
                backend_type=self.backend_type,
                error_message=f"VAULT_DIR {self._vault_dir} is not writable.",
            )

        return HealthStatus(
            healthy=True,
            backend_type=self.backend_type,
            last_sync=self._last_sync,
            details={"vault_dir": str(self._vault_dir)},
        )