"""Hand-crafted system routes for health, sync, config and lint rules.

These endpoints are NOT auto-generated from MCP tools; they provide
platform-level functionality for the Web UI and operational monitoring.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Response

logger = logging.getLogger(__name__)

router = APIRouter(tags=["System"])

# Vault lint rules — mirrors scripts/lint-vault.py constants
LINT_RULES = {
    "required_keys": ["title", "tags", "created", "updated", "status", "type"],
    "allowed_status": ["active", "draft", "archived", "completed", "permanent"],
    "allowed_type": ["permanent", "fleeting", "log", "feature", "decision", "concept"],
    "allowed_area": ["work", "personal"],
    "kebab_regex": r"^[a-z0-9]+(-[a-z0-9]+)*\.md$",
    "name_exceptions": ["CLAUDE.md", "README.md", "_moc.md", "index.md"],
    "min_links": 2,
}


def _get_sync_service():
    """Get the running SyncService instance from shared state."""
    from app import state
    return state.sync_service


@router.get("/lint-rules")
async def get_lint_rules() -> dict:
    """Return vault lint validation rules for the Web UI."""
    return LINT_RULES


@router.get("/config")
async def get_config() -> dict:
    """Return read-only platform configuration (no secrets)."""
    import os

    return {
        "vault_dir": os.environ.get("VAULT_DIR", "/data/vault"),
        "vault_backend": os.environ.get("VAULT_BACKEND", "filesystem"),
        "platform_version": "1.0.0",
        "mcp_sdk_version": "2.x",
    }


@router.get("/health")
async def health_check(response: Response) -> dict:
    """Aggregated health check across backend, MCP bridge and sync service."""
    components: dict[str, Any] = {}
    all_healthy = True

    # MCP bridge health — always available if we got here
    components["mcp_bridge"] = {"healthy": True, "detail": "running"}

    # Backend + sync service health via the running SyncService
    svc = _get_sync_service()
    if svc is not None:
        try:
            backend_health = await svc.get_health()
            components["backend"] = {
                "healthy": backend_health.healthy,
                "backend_type": backend_health.backend_type,
                "last_sync": backend_health.last_sync,
                "error_message": backend_health.error_message,
            }
            if not backend_health.healthy:
                all_healthy = False
            components["sync_service"] = {"healthy": True, "detail": "running"}
        except Exception as exc:
            components["backend"] = {"healthy": False, "error": str(exc)}
            components["sync_service"] = {"healthy": False, "error": str(exc)}
            all_healthy = False
    else:
        components["backend"] = {"healthy": True, "detail": "not yet initialized"}
        components["sync_service"] = {"healthy": True, "detail": "not yet initialized"}

    status_code = 200 if all_healthy else 503
    response.status_code = status_code

    return {
        "status": "healthy" if all_healthy else "degraded",
        "components": components,
    }


@router.get("/health/backend")
async def backend_health(response: Response) -> dict:
    """Backend-specific health check."""
    svc = _get_sync_service()
    if svc is None:
        return {"healthy": True, "detail": "SyncService not yet initialized"}
    try:
        h = await svc.get_health()
        if not h.healthy:
            response.status_code = 503
        return {
            "healthy": h.healthy,
            "backend_type": h.backend_type,
            "last_sync": h.last_sync,
            "error_message": h.error_message,
            "details": h.details,
        }
    except Exception as exc:
        response.status_code = 503
        return {"healthy": False, "error": str(exc)}


@router.post("/sync/pull")
async def trigger_sync_pull(response: Response) -> dict:
    """Trigger manual pull/fetch from remote (alias for /api/sync)."""
    return await trigger_sync(response)


@router.post("/sync")
async def trigger_sync(response: Response) -> dict:
    """Trigger manual sync from remote."""
    svc = _get_sync_service()
    if svc is None:
        response.status_code = 503
        return {
            "success": False,
            "error_message": "SyncService not yet initialized",
            "files_changed": 0,
            "conflict_resolution": [],
        }
    try:
        result = await svc.trigger_sync_from_remote()
        if not result.success:
            response.status_code = 500
        return {
            "success": result.success,
            "files_changed": result.files_changed,
            "error_message": result.error_message,
            "conflict_resolution": result.conflict_resolution,
        }
    except Exception as exc:
        logger.exception("Sync from remote failed")
        response.status_code = 500
        return {
            "success": False,
            "error_message": str(exc),
            "files_changed": 0,
            "conflict_resolution": [],
        }


@router.post("/sync/push")
async def trigger_sync_push(response: Response) -> dict:
    """Trigger manual sync to remote."""
    svc = _get_sync_service()
    if svc is None:
        response.status_code = 503
        return {
            "success": False,
            "error_message": "SyncService not yet initialized",
            "files_changed": 0,
            "conflict_resolution": [],
        }
    try:
        result = await svc.trigger_sync_to_remote()
        if not result.success:
            response.status_code = 500
        return {
            "success": result.success,
            "files_changed": result.files_changed,
            "error_message": result.error_message,
            "conflict_resolution": result.conflict_resolution,
        }
    except Exception as exc:
        logger.exception("Sync to remote failed")
        response.status_code = 500
        return {
            "success": False,
            "error_message": str(exc),
            "files_changed": 0,
            "conflict_resolution": [],
        }