"""Vault backend factory and public API.

Usage::

    from app.backends import create_backend

    backend = create_backend()          # reads VAULT_BACKEND env var
    backend = create_backend("git")     # explicit override
"""

from __future__ import annotations

import os

from .base import HealthStatus, SyncResult, VaultBackend

__all__ = [
    "HealthStatus",
    "SyncResult",
    "VaultBackend",
    "create_backend",
]

_VALID_TYPES = {"filesystem", "git", "s3"}


def create_backend(backend_type: str | None = None) -> VaultBackend:
    """Instantiate a vault storage backend.

    The backend is selected by *backend_type* or, when ``None``, by the
    ``VAULT_BACKEND`` environment variable. Supported values are
    ``'filesystem'`` (default), ``'git'``, and ``'s3'``.

    Args:
        backend_type: Explicit backend selector. Overrides the env var.

    Returns:
        A concrete :class:`VaultBackend` instance.

    Raises:
        ValueError: If the requested backend type is not recognised.
    """
    resolved = (
        backend_type or os.environ.get("VAULT_BACKEND", "filesystem")
    ).strip().lower()

    if resolved not in _VALID_TYPES:
        raise ValueError(
            f"Unknown backend type {resolved!r}. "
            f"Must be one of {sorted(_VALID_TYPES)}."
        )

    if resolved == "filesystem":
        from .filesystem import FilesystemBackend

        return FilesystemBackend()

    if resolved == "git":
        from .git_backend import GitBackend

        return GitBackend()

    # resolved == "s3"
    from .s3 import S3Backend

    return S3Backend()