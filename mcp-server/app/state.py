"""Shared mutable state for the AI Vault Platform.

Avoids circular imports between main.py (which creates the app and runs
the lifespan) and routes/system.py (which needs access to the running
SyncService instance for health checks and manual sync triggers).
"""
from __future__ import annotations

from typing import Any

# Set by main.py lifespan on startup; read by system.py routes.
sync_service: Any = None