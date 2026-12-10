"""Tests for the filesystem vault backend."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from app.backends.filesystem import FilesystemBackend


@pytest.fixture
def vault_dir(tmp_path: Path) -> Path:
    """Create a temporary directory to act as VAULT_DIR."""
    return tmp_path / "vault"


@pytest.fixture
def backend(vault_dir: Path, monkeypatch: pytest.MonkeyPatch) -> FilesystemBackend:
    """Return a FilesystemBackend with VAULT_DIR set to *vault_dir*."""
    vault_dir.mkdir()
    monkeypatch.setenv("VAULT_DIR", str(vault_dir))
    return FilesystemBackend()


@pytest.mark.asyncio
async def test_init_validates_vault_dir(backend: FilesystemBackend, vault_dir: Path) -> None:
    await backend.init(vault_dir)
    assert backend._vault_dir == vault_dir.resolve()


@pytest.mark.asyncio
async def test_init_raises_when_vault_dir_missing(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("VAULT_DIR", str(tmp_path / "nonexistent"))
    backend = FilesystemBackend()
    with pytest.raises(RuntimeError, match="does not exist"):
        await backend.init(tmp_path)


@pytest.mark.asyncio
async def test_init_raises_when_vault_dir_unset(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("VAULT_DIR", raising=False)
    backend = FilesystemBackend()
    with pytest.raises(RuntimeError, match="VAULT_DIR.*required"):
        await backend.init(tmp_path)


@pytest.mark.asyncio
async def test_sync_from_remote_is_noop(backend: FilesystemBackend, vault_dir: Path) -> None:
    await backend.init(vault_dir)
    result = await backend.sync_from_remote(vault_dir)
    assert result.success is True
    assert result.files_changed == 0


@pytest.mark.asyncio
async def test_sync_to_remote_is_noop(backend: FilesystemBackend, vault_dir: Path) -> None:
    await backend.init(vault_dir)
    result = await backend.sync_to_remote(vault_dir)
    assert result.success is True
    assert result.files_changed == 0


@pytest.mark.asyncio
async def test_health_check_healthy(backend: FilesystemBackend, vault_dir: Path) -> None:
    await backend.init(vault_dir)
    health = await backend.health_check()
    assert health.healthy is True
    assert health.backend_type == "filesystem"
    assert health.error_message is None


@pytest.mark.asyncio
async def test_health_check_uninitialised() -> None:
    backend = FilesystemBackend()
    health = await backend.health_check()
    assert health.healthy is False
    assert "not initialised" in (health.error_message or "")


@pytest.mark.asyncio
async def test_backend_type(backend: FilesystemBackend) -> None:
    assert backend.backend_type == "filesystem"