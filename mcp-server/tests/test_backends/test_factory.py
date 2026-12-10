"""Tests for the vault backend factory."""

from __future__ import annotations

import pytest

from app.backends import create_backend
from app.backends.filesystem import FilesystemBackend
from app.backends.git_backend import GitBackend
from app.backends.s3 import S3Backend


def test_create_filesystem_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VAULT_BACKEND", raising=False)
    backend = create_backend()
    assert isinstance(backend, FilesystemBackend)


def test_create_filesystem_explicit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_BACKEND", "filesystem")
    backend = create_backend()
    assert isinstance(backend, FilesystemBackend)


def test_create_git(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_BACKEND", "git")
    backend = create_backend()
    assert isinstance(backend, GitBackend)


def test_create_s3(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_BACKEND", "s3")
    backend = create_backend()
    assert isinstance(backend, S3Backend)


def test_create_explicit_overrides_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_BACKEND", "filesystem")
    backend = create_backend("git")
    assert isinstance(backend, GitBackend)


def test_create_unknown_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_BACKEND", "redis")
    with pytest.raises(ValueError, match="Unknown backend type"):
        create_backend()


def test_create_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VAULT_BACKEND", "GIT")
    backend = create_backend()
    assert isinstance(backend, GitBackend)