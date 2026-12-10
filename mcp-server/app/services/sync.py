"""Vault sync service.

Orchestrates periodic synchronisation between a vault backend and the
local working directory. On start it initialises the backend, performs an
initial pull from remote, then enters a polling loop. On stop it cancels
the loop and pushes any pending local changes.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from app.backends.base import HealthStatus, SyncResult, VaultBackend

logger = logging.getLogger(__name__)


class SyncService:
    """Periodic sync orchestrator for a vault backend.

    Args:
        backend: The storage backend to synchronise with.
        working_dir: Local directory where vault files live.
        interval: Seconds between automatic sync cycles (default 300).
    """

    def __init__(
        self,
        backend: VaultBackend,
        working_dir: Path,
        interval: int = 300,
    ) -> None:
        self._backend = backend
        self._working_dir = working_dir
        self._interval = interval
        self._task: asyncio.Task | None = None
        self._running = False

    async def start(self) -> None:
        """Initialise backend, perform initial sync, and start periodic loop."""
        logger.info(
            "Starting SyncService (backend=%s, interval=%ds).",
            self._backend.backend_type,
            self._interval,
        )
        await self._backend.init(self._working_dir)
        result = await self._backend.sync_from_remote(self._working_dir)
        if not result.success:
            logger.error("Initial sync failed: %s", result.error_message)
        else:
            logger.info(
                "Initial sync complete: %d files changed.", result.files_changed
            )

        self._running = True
        self._task = asyncio.create_task(self._sync_loop())

    async def stop(self) -> None:
        """Cancel the periodic loop and push final local changes."""
        logger.info("Stopping SyncService.")
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

        # Final push of any uncommitted local work.
        result = await self._backend.sync_to_remote(self._working_dir)
        if not result.success:
            logger.error("Final sync_to_remote failed: %s", result.error_message)
        else:
            logger.info(
                "Final sync_to_remote complete: %d files changed.",
                result.files_changed,
            )

    async def trigger_sync_from_remote(self) -> SyncResult:
        """Manually trigger a pull from the remote store."""
        return await self._backend.sync_from_remote(self._working_dir)

    async def trigger_sync_to_remote(self) -> SyncResult:
        """Manually trigger a push to the remote store."""
        return await self._backend.sync_to_remote(self._working_dir)

    async def get_health(self) -> HealthStatus:
        """Return the current health status of the underlying backend."""
        return await self._backend.health_check()

    async def _sync_loop(self) -> None:
        """Background loop that periodically pulls from remote."""
        try:
            while self._running:
                await asyncio.sleep(self._interval)
                if not self._running:
                    break
                result = await self._backend.sync_from_remote(self._working_dir)
                if not result.success:
                    logger.warning(
                        "Periodic sync_from_remote failed: %s",
                        result.error_message,
                    )
                elif result.files_changed > 0:
                    logger.info(
                        "Periodic sync pulled %d file changes.",
                        result.files_changed,
                    )
        except asyncio.CancelledError:
            logger.debug("Sync loop cancelled.")