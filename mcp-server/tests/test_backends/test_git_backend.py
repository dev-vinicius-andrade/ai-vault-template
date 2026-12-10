"""Tests for the Git vault backend."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from app.backends.git_backend import GitBackend


@pytest.fixture
def backend() -> GitBackend:
    return GitBackend()


@pytest.mark.asyncio
async def test_init_raises_when_remote_unset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("VAULT_GIT_REMOTE", raising=False)
    backend = GitBackend()
    with pytest.raises(RuntimeError, match="VAULT_GIT_REMOTE.*required"):
        await backend.init(tmp_path)


@pytest.mark.asyncio
async def test_init_clones_repo(
    backend: GitBackend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_GIT_REMOTE", "https://example.com/repo.git")
    monkeypatch.setenv("VAULT_GIT_BRANCH", "main")

    async def fake_run_git(*args, cwd=None):
        if args[0] == "clone":
            # git clone puts the target dir as the last positional arg
            target = Path(args[-1])
            (target / ".git").mkdir(parents=True, exist_ok=True)
            return 0, ""
        return 0, ""

    with patch.object(backend, "_run_git", side_effect=fake_run_git):
        await backend.init(tmp_path)

    assert backend._remote == "https://example.com/repo.git"
    assert (tmp_path / ".git").is_dir()


@pytest.mark.asyncio
async def test_sync_from_remote_remote_wins(
    backend: GitBackend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_GIT_REMOTE", "https://example.com/repo.git")
    monkeypatch.setenv("VAULT_GIT_CONFLICT_STRATEGY", "remote-wins")
    backend._remote = "https://example.com/repo.git"
    backend._conflict_strategy = "remote-wins"
    backend._branch = "main"

    call_log: list[tuple] = []

    async def fake_run_git(*args, cwd=None):
        call_log.append(args)
        if args[0] == "fetch":
            return 0, ""
        if args[0] == "reset":
            return 0, ""
        if args[0] == "diff":
            return 0, "2 files changed, 3 insertions(+)"
        return 0, ""

    with patch.object(backend, "_run_git", side_effect=fake_run_git):
        result = await backend.sync_from_remote(tmp_path)

    assert result.success is True
    assert result.files_changed == 2
    # Verify reset was used (remote-wins strategy)
    assert any(args[0] == "reset" for args in call_log)


@pytest.mark.asyncio
async def test_sync_from_remote_local_wins(
    backend: GitBackend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_GIT_REMOTE", "https://example.com/repo.git")
    backend._remote = "https://example.com/repo.git"
    backend._conflict_strategy = "local-wins"
    backend._branch = "main"

    call_log: list[tuple] = []

    async def fake_run_git(*args, cwd=None):
        call_log.append(args)
        if args[0] == "fetch":
            return 0, ""
        if args[0] == "merge":
            return 0, ""
        if args[0] == "diff":
            return 0, "1 file changed, 1 insertion(+)"
        return 0, ""

    with patch.object(backend, "_run_git", side_effect=fake_run_git):
        result = await backend.sync_from_remote(tmp_path)

    assert result.success is True
    assert any(args[0] == "merge" for args in call_log)


@pytest.mark.asyncio
async def test_sync_to_remote_no_changes(
    backend: GitBackend, tmp_path: Path
) -> None:
    backend._remote = "https://example.com/repo.git"
    backend._branch = "main"

    async def fake_run_git(*args, cwd=None):
        if args[0] == "status":
            return 0, ""  # No changes
        return 0, ""

    with patch.object(backend, "_run_git", side_effect=fake_run_git):
        result = await backend.sync_to_remote(tmp_path)

    assert result.success is True
    assert result.files_changed == 0


@pytest.mark.asyncio
async def test_sync_to_remote_with_changes(
    backend: GitBackend, tmp_path: Path
) -> None:
    backend._remote = "https://example.com/repo.git"
    backend._branch = "main"

    async def fake_run_git(*args, cwd=None):
        if args[0] == "status":
            return 0, "M file.md"
        if args[0] == "diff":
            return 0, "1 file changed, 2 insertions(+)"
        return 0, ""

    with patch.object(backend, "_run_git", side_effect=fake_run_git):
        result = await backend.sync_to_remote(tmp_path)

    assert result.success is True
    assert result.files_changed == 1


@pytest.mark.asyncio
async def test_health_check_uninitialised(backend: GitBackend) -> None:
    health = await backend.health_check()
    assert health.healthy is False
    assert "not initialised" in (health.error_message or "")


@pytest.mark.asyncio
async def test_health_check_healthy(
    backend: GitBackend, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend._remote = "https://example.com/repo.git"
    backend._branch = "main"
    backend._conflict_strategy = "remote-wins"

    async def fake_run_git(*args, cwd=None):
        if args[0] == "ls-remote":
            return 0, "abc123\tHEAD"
        return 0, ""

    with patch.object(backend, "_run_git", side_effect=fake_run_git):
        health = await backend.health_check()

    assert health.healthy is True
    assert health.backend_type == "git"
    assert health.details["remote"] == "https://example.com/repo.git"


@pytest.mark.asyncio
async def test_health_check_unreachable(backend: GitBackend) -> None:
    backend._remote = "https://example.com/bad.git"

    async def fake_run_git(*args, cwd=None):
        return 128, "fatal: repository not found"

    with patch.object(backend, "_run_git", side_effect=fake_run_git):
        health = await backend.health_check()

    assert health.healthy is False


def test_backend_type(backend: GitBackend) -> None:
    assert backend.backend_type == "git"


def test_build_url_with_token() -> None:
    url = GitBackend._build_url("https://github.com/user/repo.git", "tok_abc")
    assert url == "https://tok_abc@github.com/user/repo.git"


def test_build_url_without_token() -> None:
    url = GitBackend._build_url("https://github.com/user/repo.git", None)
    assert url == "https://github.com/user/repo.git"


def test_build_url_ssh_unchanged() -> None:
    url = GitBackend._build_url("git@github.com:user/repo.git", "tok_abc")
    assert url == "git@github.com:user/repo.git"