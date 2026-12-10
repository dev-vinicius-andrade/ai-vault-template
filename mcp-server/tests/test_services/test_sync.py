"""Tests for the vault sync service."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.backends.base import HealthStatus, SyncResult, VaultBackend
from app.services.sync import SyncService


class _StubBackend(VaultBackend):
    """Minimal backend stub for testing SyncService."""

    def __init__(self) -> None:
        self.init_calls = 0
        self.sync_from_calls = 0
        self.sync_to_calls = 0
        self._backend_type = "stub"

    @property
    def backend_type(self) -> str:
        return self._backend_type

    async def init(self, working_dir: Path) -> None:
        self.init_calls += 1

    async def sync_from_remote(self, working_dir: Path) -> SyncResult:
        self.sync_from_calls += 1
        return SyncResult(success=True, files_changed=0)

    async def sync_to_remote(self, working_dir: Path) -> SyncResult:
        self.sync_to_calls += 1
        return SyncResult(success=True, files_changed=0)

    async def watch(self, working_dir: Path, callback) -> None:
        raise NotImplementedError

    async def health_check(self) -> HealthStatus:
        return HealthStatus(healthy=True, backend_type=self._backend_type)


@pytest.fixture
def stub_backend() -> _StubBackend:
    return _StubBackend()


@pytest.fixture
def service(stub_backend: _StubBackend, tmp_path: Path) -> SyncService:
    return SyncService(backend=stub_backend, working_dir=tmp_path, interval=1)


@pytest.mark.asyncio
async def test_start_calls_init_and_initial_sync(
    service: SyncService, stub_backend: _StubBackend
) -> None:
    await service.start()
    try:
        assert stub_backend.init_calls == 1
        assert stub_backend.sync_from_calls == 1
    finally:
        await service.stop()


@pytest.mark.asyncio
async def test_stop_calls_final_sync_to_remote(
    service: SyncService, stub_backend: _StubBackend
) -> None:
    await service.start()
    await service.stop()
    assert stub_backend.sync_to_calls == 1


@pytest.mark.asyncio
async def test_trigger_sync_from_remote(
    service: SyncService, stub_backend: _StubBackend
) -> None:
    result = await service.trigger_sync_from_remote()
    assert result.success is True
    assert stub_backend.sync_from_calls == 1


@pytest.mark.asyncio
async def test_trigger_sync_to_remote(
    service: SyncService, stub_backend: _StubBackend
) -> None:
    result = await service.trigger_sync_to_remote()
    assert result.success is True
    assert stub_backend.sync_to_calls == 1


@pytest.mark.asyncio
async def test_get_health(service: SyncService) -> None:
    health = await service.get_health()
    assert health.healthy is True
    assert health.backend_type == "stub"


@pytest.mark.asyncio
async def test_periodic_sync_runs(
    stub_backend: _StubBackend, tmp_path: Path
) -> None:
    """Verify that the periodic loop triggers additional syncs."""
    svc = SyncService(backend=stub_backend, working_dir=tmp_path, interval=1)
    await svc.start()
    # Wait long enough for at least one periodic cycle.
    await asyncio.sleep(1.5)
    await svc.stop()
    # Initial sync + at least one periodic sync.
    assert stub_backend.sync_from_calls >= 2