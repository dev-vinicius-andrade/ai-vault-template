"""FastAPI application for the AI Vault Platform.

Creates a REST API that:
- Auto-generates POST endpoints for each MCP tool under /api/tools/{name}
- Provides hand-crafted system routes (health, sync, lint-rules, config)
- Serves the Web UI static files at root (if built)
- Generates OpenAPI docs automatically at /docs
- Initializes vault backend and sync service on startup via lifespan
"""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize vault backend and sync service on startup, tear down on shutdown."""
    from app import state

    vault_dir = Path(os.environ.get("VAULT_DIR", "/data/vault"))
    backend_type = os.environ.get("VAULT_BACKEND", "filesystem")
    sync_interval = int(os.environ.get("VAULT_GIT_SYNC_INTERVAL", os.environ.get("VAULT_S3_SYNC_INTERVAL", "300")))

    logger.info("Initializing vault backend: %s (dir=%s)", backend_type, vault_dir)

    try:
        from app.backends import create_backend
        from app.services.sync import SyncService

        backend = create_backend(backend_type)
        await backend.init(vault_dir)

        state.sync_service = SyncService(backend, vault_dir, interval=sync_interval)
        await state.sync_service.start()
        logger.info("SyncService started (backend=%s, interval=%ds)", backend_type, sync_interval)
    except Exception:
        logger.exception("Failed to initialize vault backend/sync service")

    yield

    # Shutdown
    if state.sync_service is not None:
        logger.info("Stopping SyncService...")
        try:
            await state.sync_service.stop()
        except Exception:
            logger.exception("Error stopping SyncService")


def _get_mcp_server():
    """Import and return the MCPServer instance from server.py.

    Adds the mcp-server directory to sys.path so that server.py can be
    imported as a module. The ``mcp`` object at module level is the
    MCPServer instance with all tools registered via @mcp.tool().
    """
    server_dir = Path(__file__).resolve().parent.parent
    if str(server_dir) not in sys.path:
        sys.path.insert(0, str(server_dir))

    # Prevent server.py's __main__ block from running on import
    import importlib
    spec = importlib.util.spec_from_file_location("server", server_dir / "server.py")
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load server.py from {server_dir}")
    server_module = importlib.util.module_from_spec(spec)
    # Set __name__ to avoid triggering if __name__ == "__main__"
    server_module.__name__ = "server"
    spec.loader.exec_module(server_module)

    return server_module.mcp


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    from app.routes.auto_generated import register_auto_routes
    from app.routes.system import router as system_router
    from app.services.mcp_bridge import MCPBridge

    app = FastAPI(
        title="AI Vault Platform",
        version="1.0.0",
        description=(
            "REST API for the AI Vault Obsidian knowledge base. "
            "Auto-generates endpoints from MCP tools and provides system routes."
        ),
        lifespan=lifespan,
    )

    # System routes (hand-crafted, under /api prefix)
    app.include_router(system_router, prefix="/api")

    # Initialize MCP bridge and register auto-generated tool routes
    try:
        mcp_server = _get_mcp_server()
        bridge = MCPBridge(mcp_server)
        register_auto_routes(app, bridge)
        logger.info(
            "Registered %d MCP tool endpoints", len(bridge.get_tools())
        )
    except Exception:
        logger.exception("Failed to initialize MCP bridge; tool endpoints unavailable")

    # Mount MCP Streamable HTTP transport at /mcp for MCP clients (e.g., an MCP gateway)
    try:
        mcp_server_for_transport = _get_mcp_server()
        streamable_app = mcp_server_for_transport.streamable_http_app(
            streamable_http_path="/",
            stateless_http=True,
        )
        app.mount("/mcp", streamable_app, name="mcp-streamable-http")
        logger.info("Mounted MCP Streamable HTTP transport at /mcp")
    except Exception:
        logger.exception("Failed to mount MCP Streamable HTTP transport")

    # Static files for Web UI (mounted last as catch-all for SPA)
    webui_dist = Path(__file__).resolve().parent.parent / "webui" / "dist"
    if webui_dist.is_dir():
        app.mount("/", StaticFiles(directory=str(webui_dist), html=True), name="webui")
        logger.info("Serving Web UI from %s", webui_dist)
    else:
        logger.info("Web UI dist not found at %s; skipping static mount", webui_dist)

    return app


# Module-level app instance for uvicorn: `uvicorn app.main:app`
app = create_app()