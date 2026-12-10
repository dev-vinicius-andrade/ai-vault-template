# Stage 1: Build Web UI
FROM node:20-slim AS webui-builder
WORKDIR /build/webui
COPY mcp-server/webui/package.json mcp-server/webui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY mcp-server/webui/ ./
RUN npm run build

# Stage 2: Python runtime
FROM python:3.12-slim

# System dependencies: git for vault backend, curl for healthcheck
RUN apt-get update && \
    apt-get install -y --no-install-recommends git curl && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python dependencies (cached layer)
COPY mcp-server/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Application source
COPY mcp-server/server.py ./server.py
COPY mcp-server/app/ ./app/
COPY scripts/ ./scripts/

# Web UI static assets from Stage 1
COPY --from=webui-builder /build/webui/dist ./webui/dist/

# Default environment
ENV VAULT_DIR=/data/vault \
    API_PORT=8000 \
    LOG_LEVEL=info \
    VAULT_BACKEND=filesystem

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --retries=3 --start-period=10s \
    CMD curl -f http://localhost:${API_PORT:-8000}/api/health || exit 1

COPY mcp-server/entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh

ENTRYPOINT ["./entrypoint.sh"]