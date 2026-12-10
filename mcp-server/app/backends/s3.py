"""S3 vault backend.

Stores vault files as objects under an S3 prefix. A local ``.etag``
cache tracks which objects have been downloaded so that incremental
syncs only transfer changed files.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .base import HealthStatus, SyncResult, VaultBackend, WatchCallback

logger = logging.getLogger(__name__)

_ETAG_CACHE_FILE = ".s3_etag_cache.json"


class S3Backend(VaultBackend):
    """Vault backend synchronised through Amazon S3 (or compatible).

    Environment variables:
        VAULT_S3_BUCKET (required): bucket name.
        VAULT_S3_PREFIX (default ``""``): key prefix inside the bucket.
        VAULT_S3_REGION (default ``us-east-1``): AWS region.
        VAULT_S3_ENDPOINT: custom endpoint for MinIO / LocalStack.
        AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY: credentials.
        VAULT_S3_SYNC_INTERVAL (default 300): polling interval for watch.
        VAULT_S3_CONFLICT_STRATEGY (default ``remote-wins``): either
            ``remote-wins`` or ``local-wins``.
    """

    def __init__(self) -> None:
        self._bucket: str | None = None
        self._prefix: str = ""
        self._region: str = "us-east-1"
        self._endpoint: str | None = None
        self._sync_interval: int = 300
        self._conflict_strategy: str = "remote-wins"
        self._last_sync: str | None = None
        self._client: Any = None  # boto3 S3 client

    # -- helpers ------------------------------------------------------------

    def _make_client(self) -> Any:
        """Create a boto3 S3 client from environment configuration."""
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError(
                "boto3 is required for the S3 backend. "
                "Install it with: pip install boto3"
            ) from exc

        kwargs: dict[str, Any] = {"region_name": self._region}
        if self._endpoint:
            kwargs["endpoint_url"] = self._endpoint
        return boto3.client("s3", **kwargs)

    def _key_for(self, rel_path: str) -> str:
        """Build the full S3 key for a relative file path."""
        if self._prefix:
            return f"{self._prefix.rstrip('/')}/{rel_path}"
        return rel_path

    def _rel_for(self, key: str) -> str:
        """Strip the prefix from an S3 key to get the relative path."""
        if self._prefix:
            prefix_with_slash = self._prefix.rstrip("/") + "/"
            if key.startswith(prefix_with_slash):
                return key[len(prefix_with_slash) :]
        return key

    def _load_etag_cache(self, working_dir: Path) -> dict[str, str]:
        cache_path = working_dir / _ETAG_CACHE_FILE
        if cache_path.exists():
            try:
                return json.loads(cache_path.read_text())
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save_etag_cache(self, working_dir: Path, cache: dict[str, str]) -> None:
        cache_path = working_dir / _ETAG_CACHE_FILE
        cache_path.write_text(json.dumps(cache))

    def _list_objects(self) -> list[dict[str, Any]]:
        """List all objects under the configured prefix."""
        paginator = self._client.get_paginator("list_objects_v2")
        pages = paginator.paginate(Bucket=self._bucket, Prefix=self._prefix)
        objects: list[dict[str, Any]] = []
        for page in pages:
            objects.extend(page.get("Contents", []))
        return objects

    # -- VaultBackend implementation ----------------------------------------

    @property
    def backend_type(self) -> str:
        return "s3"

    async def init(self, working_dir: Path) -> None:
        """Validate bucket access and prepare the working directory."""
        bucket = os.environ.get("VAULT_S3_BUCKET")
        if not bucket:
            raise RuntimeError("VAULT_S3_BUCKET environment variable is required.")

        self._bucket = bucket
        self._prefix = os.environ.get("VAULT_S3_PREFIX", "")
        self._region = os.environ.get("VAULT_S3_REGION", "us-east-1")
        self._endpoint = os.environ.get("VAULT_S3_ENDPOINT")
        self._sync_interval = int(os.environ.get("VAULT_S3_SYNC_INTERVAL", "300"))
        self._conflict_strategy = os.environ.get(
            "VAULT_S3_CONFLICT_STRATEGY", "remote-wins"
        )

        self._client = self._make_client()

        # Validate bucket access.
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except Exception as exc:
            raise RuntimeError(
                f"Cannot access S3 bucket {self._bucket!r}: {exc}"
            ) from exc

        working_dir.mkdir(parents=True, exist_ok=True)
        logger.info(
            "S3 backend initialised: bucket=%s prefix=%s", self._bucket, self._prefix
        )

    async def sync_from_remote(self, working_dir: Path) -> SyncResult:
        """Download new/modified objects and delete locally-removed files."""
        loop = asyncio.get_running_loop()
        cache = self._load_etag_cache(working_dir)
        remote_objects = await loop.run_in_executor(None, self._list_objects)

        remote_keys: set[str] = set()
        files_changed = 0

        for obj in remote_objects:
            key: str = obj["Key"]
            etag: str = obj["ETag"]
            rel = self._rel_for(key)
            if not rel or rel.endswith("/"):
                continue
            remote_keys.add(rel)

            local_file = working_dir / rel
            cached_etag = cache.get(rel)
            if cached_etag == etag and local_file.exists():
                continue

            # Download.
            local_file.parent.mkdir(parents=True, exist_ok=True)
            await loop.run_in_executor(
                None, self._client.download_file, self._bucket, key, str(local_file)
            )
            cache[rel] = etag
            files_changed += 1

        # Delete local files no longer present remotely.
        for rel in list(cache.keys()):
            if rel not in remote_keys:
                local_file = working_dir / rel
                if local_file.exists():
                    local_file.unlink()
                files_changed += 1
                del cache[rel]

        self._save_etag_cache(working_dir, cache)
        self._last_sync = datetime.now(timezone.utc).isoformat()
        return SyncResult(success=True, files_changed=files_changed)

    async def sync_to_remote(self, working_dir: Path) -> SyncResult:
        """Upload new/modified local files and delete removed keys."""
        loop = asyncio.get_running_loop()
        cache = self._load_etag_cache(working_dir)
        remote_objects = await loop.run_in_executor(None, self._list_objects)
        remote_map: dict[str, str] = {
            self._rel_for(o["Key"]): o["ETag"] for o in remote_objects
        }

        files_changed = 0
        local_rels: set[str] = set()

        # Upload new or modified files.
        for local_file in working_dir.rglob("*"):
            if not local_file.is_file():
                continue
            rel = str(local_file.relative_to(working_dir))
            if rel == _ETAG_CACHE_FILE:
                continue
            local_rels.add(rel)

            key = self._key_for(rel)
            remote_etag = remote_map.get(rel)

            # Compare ETags: upload if different or missing.
            if remote_etag and cache.get(rel) == remote_etag:
                continue

            await loop.run_in_executor(
                None, self._client.upload_file, str(local_file), self._bucket, key
            )
            # After upload, fetch the new ETag.
            head = await loop.run_in_executor(
                None,
                lambda k=key: self._client.head_object(
                    Bucket=self._bucket, Key=k
                ),
            )
            cache[rel] = head["ETag"]
            files_changed += 1

        # Delete remote keys that no longer exist locally.
        for rel in list(remote_map.keys()):
            if rel not in local_rels and rel != _ETAG_CACHE_FILE:
                key = self._key_for(rel)
                await loop.run_in_executor(
                    None,
                    lambda k=key: self._client.delete_object(
                        Bucket=self._bucket, Key=k
                    ),
                )
                cache.pop(rel, None)
                files_changed += 1

        self._save_etag_cache(working_dir, cache)
        self._last_sync = datetime.now(timezone.utc).isoformat()
        return SyncResult(success=True, files_changed=files_changed)

    async def watch(self, working_dir: Path, callback: WatchCallback) -> None:
        """Poll S3 via ListObjectsV2 every sync interval."""
        logger.info("S3 watch polling every %ds.", self._sync_interval)
        try:
            while True:
                result = await self.sync_from_remote(working_dir)
                if result.success and result.files_changed > 0:
                    await callback(working_dir)
                await asyncio.sleep(self._sync_interval)
        except asyncio.CancelledError:
            logger.info("S3 watch cancelled.")

    async def health_check(self) -> HealthStatus:
        """HeadBucket + ListObjectsV2(limit=1) to verify connectivity."""
        if self._client is None or self._bucket is None:
            return HealthStatus(
                healthy=False,
                backend_type=self.backend_type,
                error_message="Backend not initialised.",
            )

        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(
                None, self._client.head_bucket, {"Bucket": self._bucket}
            )
            await loop.run_in_executor(
                None,
                lambda: self._client.list_objects_v2(
                    Bucket=self._bucket, Prefix=self._prefix, MaxKeys=1
                ),
            )
        except Exception as exc:
            return HealthStatus(
                healthy=False,
                backend_type=self.backend_type,
                error_message=str(exc),
            )

        return HealthStatus(
            healthy=True,
            backend_type=self.backend_type,
            last_sync=self._last_sync,
            details={
                "bucket": self._bucket,
                "prefix": self._prefix,
                "region": self._region,
                "conflict_strategy": self._conflict_strategy,
            },
        )