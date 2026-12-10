"""Tests for the S3 vault backend."""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.backends.s3 import S3Backend


@pytest.fixture
def backend() -> S3Backend:
    return S3Backend()


@pytest.mark.asyncio
async def test_init_raises_when_bucket_unset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("VAULT_S3_BUCKET", raising=False)
    backend = S3Backend()
    with pytest.raises(RuntimeError, match="VAULT_S3_BUCKET.*required"):
        await backend.init(tmp_path)


@pytest.mark.asyncio
async def test_init_validates_bucket_access(
    backend: S3Backend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_S3_BUCKET", "test-bucket")
    monkeypatch.setenv("VAULT_S3_REGION", "us-east-1")

    mock_client = MagicMock()
    mock_client.head_bucket.return_value = {}

    with patch.object(backend, "_make_client", return_value=mock_client):
        await backend.init(tmp_path)

    assert backend._bucket == "test-bucket"
    mock_client.head_bucket.assert_called_once_with(Bucket="test-bucket")


@pytest.mark.asyncio
async def test_init_raises_on_bucket_access_failure(
    backend: S3Backend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_S3_BUCKET", "bad-bucket")

    mock_client = MagicMock()
    mock_client.head_bucket.side_effect = Exception("Access Denied")

    with patch.object(backend, "_make_client", return_value=mock_client):
        with pytest.raises(RuntimeError, match="Cannot access S3 bucket"):
            await backend.init(tmp_path)


@pytest.mark.asyncio
async def test_sync_from_remote_downloads_new_files(
    backend: S3Backend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_S3_BUCKET", "test-bucket")
    backend._bucket = "test-bucket"
    backend._prefix = ""
    backend._client = MagicMock()

    # Simulate one remote object
    backend._client.get_paginator.return_value.paginate.return_value = [
        {"Contents": [{"Key": "note.md", "ETag": '"abc123"'}]}
    ]

    result = await backend.sync_from_remote(tmp_path)

    assert result.success is True
    assert result.files_changed == 1
    backend._client.download_file.assert_called_once()


@pytest.mark.asyncio
async def test_sync_from_remote_skips_unchanged(
    backend: S3Backend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_S3_BUCKET", "test-bucket")
    backend._bucket = "test-bucket"
    backend._prefix = ""
    backend._client = MagicMock()

    # Create local file and cache matching ETag
    (tmp_path / "note.md").write_text("content")
    cache_file = tmp_path / ".s3_etag_cache.json"
    cache_file.write_text('{"note.md": "\\"abc123\\""}')

    backend._client.get_paginator.return_value.paginate.return_value = [
        {"Contents": [{"Key": "note.md", "ETag": '"abc123"'}]}
    ]

    result = await backend.sync_from_remote(tmp_path)

    assert result.success is True
    assert result.files_changed == 0
    backend._client.download_file.assert_not_called()


@pytest.mark.asyncio
async def test_sync_to_remote_uploads_new_files(
    backend: S3Backend, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VAULT_S3_BUCKET", "test-bucket")
    backend._bucket = "test-bucket"
    backend._prefix = ""
    backend._client = MagicMock()

    # Create a local file
    (tmp_path / "new-note.md").write_text("hello")

    # No remote objects
    backend._client.get_paginator.return_value.paginate.return_value = [
        {"Contents": []}
    ]
    backend._client.head_object.return_value = {"ETag": '"new-etag"'}

    result = await backend.sync_to_remote(tmp_path)

    assert result.success is True
    assert result.files_changed == 1
    backend._client.upload_file.assert_called_once()


@pytest.mark.asyncio
async def test_health_check_uninitialised(backend: S3Backend) -> None:
    health = await backend.health_check()
    assert health.healthy is False
    assert "not initialised" in (health.error_message or "")


@pytest.mark.asyncio
async def test_health_check_healthy(
    backend: S3Backend, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend._bucket = "test-bucket"
    backend._prefix = ""
    backend._region = "us-east-1"
    backend._conflict_strategy = "remote-wins"
    backend._client = MagicMock()
    backend._client.head_bucket.return_value = {}
    backend._client.list_objects_v2.return_value = {"Contents": []}

    health = await backend.health_check()

    assert health.healthy is True
    assert health.backend_type == "s3"
    assert health.details["bucket"] == "test-bucket"


@pytest.mark.asyncio
async def test_health_check_failure(backend: S3Backend) -> None:
    backend._bucket = "test-bucket"
    backend._client = MagicMock()
    backend._client.head_bucket.side_effect = Exception("Connection refused")

    health = await backend.health_check()

    assert health.healthy is False


def test_backend_type(backend: S3Backend) -> None:
    assert backend.backend_type == "s3"


def test_key_for_with_prefix(backend: S3Backend) -> None:
    backend._prefix = "vault/"
    assert backend._key_for("notes/a.md") == "vault/notes/a.md"


def test_key_for_without_prefix(backend: S3Backend) -> None:
    backend._prefix = ""
    assert backend._key_for("notes/a.md") == "notes/a.md"


def test_rel_for_with_prefix(backend: S3Backend) -> None:
    backend._prefix = "vault/"
    assert backend._rel_for("vault/notes/a.md") == "notes/a.md"


def test_rel_for_without_prefix(backend: S3Backend) -> None:
    backend._prefix = ""
    assert backend._rel_for("notes/a.md") == "notes/a.md"