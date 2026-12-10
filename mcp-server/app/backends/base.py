"""Vault storage backend abstraction.

Defines the abstract base class and data types that all vault storage
backends must implement. Backends sync remote state to a local working
directory so that MCP tools can operate on local files unaltered.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Coroutine


@dataclass
class HealthStatus:
    """Result of a backend health check.

    Attributes:
        healthy: Whether the backend is operational.
        backend_type: Identifier for the backend implementation.
        last_sync: ISO-8601 timestamp of the last successful sync, or None.
        error_message: Description of the failure when unhealthy, or None.
        details: Backend-specific metrics and metadata.
    """

    healthy: bool
    backend_type: str
    last_sync: str | None = None
    error_message: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class SyncResult:
    """Outcome of a sync operation between local and remote storage.

    Attributes:
        success: Whether the sync completed without errors.
        files_changed: Number of files added, modified, or deleted.
        error_message: Description of the failure when unsuccessful, or None.
        conflict_resolution: Human-readable descriptions of any conflicts
            that were automatically resolved during the sync.
    """

    success: bool
    files_changed: int = 0
    error_message: str | None = None
    conflict_resolution: list[str] = field(default_factory=list)


# Type alias for the watch callback: receives the path that changed.
WatchCallback = Callable[[Path], Coroutine[Any, Any, None]]


class VaultBackend(ABC):
    """Abstract interface for vault storage backends.

    Each backend synchronises vault content between a remote store and a
    local working directory. The MCP server reads and writes only the local
    directory; backends keep it consistent with the chosen remote.
    """

    @abstractmethod
    async def init(self, working_dir: Path) -> None:
        """Initialise the backend and prepare the working directory.

        For remote backends this typically means cloning or validating the
        local checkout. For the filesystem backend it validates that the
        configured vault directory exists and is accessible.

        Args:
            working_dir: Local directory where vault files are materialised.

        Raises:
            RuntimeError: If initialisation fails (missing config, bad creds).
        """
        ...

    @abstractmethod
    async def sync_from_remote(self, working_dir: Path) -> SyncResult:
        """Pull changes from the remote store into the working directory.

        Args:
            working_dir: Local directory to update.

        Returns:
            A SyncResult describing what changed.
        """
        ...

    @abstractmethod
    async def sync_to_remote(self, working_dir: Path) -> SyncResult:
        """Push local changes from the working directory to the remote store.

        Args:
            working_dir: Local directory whose contents should be uploaded.

        Returns:
            A SyncResult describing what was pushed.
        """
        ...

    @abstractmethod
    async def watch(self, working_dir: Path, callback: WatchCallback) -> None:
        """Monitor for external changes and invoke *callback* on each event.

        Implementations may use OS-level file watchers, polling, or raise
        ``NotImplementedError`` when real-time watching is not supported.

        Args:
            working_dir: Directory to observe.
            callback: Async callable invoked with the changed path.
        """
        ...

    @abstractmethod
    async def health_check(self) -> HealthStatus:
        """Return the current health of the backend.

        Returns:
            A HealthStatus indicating whether the backend is operational.
        """
        ...

    @property
    @abstractmethod
    def backend_type(self) -> str:
        """Short identifier for this backend (e.g. 'filesystem', 'git', 's3')."""
        ...