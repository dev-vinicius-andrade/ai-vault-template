#!/bin/bash
set -euo pipefail

VAULT_DIR="${VAULT_DIR:-/data/vault}"
API_PORT="${API_PORT:-8000}"
LOG_LEVEL="${LOG_LEVEL:-info}"

# Ensure vault directory exists and is writable
mkdir -p "$VAULT_DIR"
export VAULT_DIR

echo "Starting AI Vault"
echo "  VAULT_DIR=$VAULT_DIR"
echo "  VAULT_BACKEND=${VAULT_BACKEND:-filesystem}"
echo "  API_PORT=$API_PORT"
echo "  LOG_LEVEL=$LOG_LEVEL"

# Start FastAPI (includes SyncService in lifespan) in background
uvicorn app.main:app --host 0.0.0.0 --port "$API_PORT" --log-level "$LOG_LEVEL" &
FASTAPI_PID=$!
echo "FastAPI starting (PID $FASTAPI_PID)"

# Wait for FastAPI to be ready (up to 30 seconds)
echo "Waiting for FastAPI health check..."
for i in $(seq 1 30); do
    if curl -sf "http://localhost:$API_PORT/api/health" > /dev/null 2>&1; then
        echo "FastAPI ready on port $API_PORT"
        break
    fi
    if [ "$i" -eq 30 ]; then
        echo "WARNING: FastAPI did not become healthy within 30 seconds, continuing anyway"
    fi
    sleep 1
done

# Start MCP server: Streamable HTTP on MCP_HTTP_PORT, SSE on MCP_SSE_PORT, or stdio if interactive
MCP_HTTP_PORT="${MCP_HTTP_PORT:-8765}"
if [ -t 0 ]; then
    echo "MCP server starting in stdio mode (interactive)"
    python server.py &
    MCP_PID=$!
else
    # Create a small ASGI app that serves Streamable HTTP transport at /mcp
    cat > /app/mcp_streamable_app.py << 'PYEOF'
import sys
sys.path.insert(0, "/app")
from server import mcp
from mcp.server.streamable_http import TransportSecuritySettings
app = mcp.streamable_http_app(
    streamable_http_path="/mcp",
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)
PYEOF
    echo "MCP server starting Streamable HTTP on port $MCP_HTTP_PORT at /mcp"
    cd /app && uvicorn mcp_streamable_app:app --host 0.0.0.0 --port "$MCP_HTTP_PORT" --log-level "$LOG_LEVEL" &
    MCP_PID=$!
fi
echo "MCP server started (PID $MCP_PID)"

# Trap SIGTERM/SIGINT for graceful shutdown
cleanup() {
    echo ""
    echo "Shutting down..."
    kill "$MCP_PID" 2>/dev/null || true
    kill "$FASTAPI_PID" 2>/dev/null || true
    wait "$MCP_PID" 2>/dev/null || true
    wait "$FASTAPI_PID" 2>/dev/null || true
    echo "Shutdown complete"
    exit 0
}
trap cleanup SIGTERM SIGINT

# Wait for either process to exit unexpectedly
wait -n "$MCP_PID" "$FASTAPI_PID" 2>/dev/null || true
echo "A process exited unexpectedly, shutting down..."
cleanup