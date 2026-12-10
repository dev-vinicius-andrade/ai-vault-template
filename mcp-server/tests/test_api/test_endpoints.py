"""Integration tests for the FastAPI REST endpoints.

Tests auto-generated tool routes, system routes, error envelopes,
and OpenAPI schema generation using Starlette's synchronous TestClient.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Ensure mcp-server dir is on path
SERVER_DIR = Path(__file__).resolve().parent.parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

EXPECTED_TOOLS = {
    "search_notes", "read_note", "list_project", "create_note",
    "update_note", "lint_vault", "resolve_link", "get_backlinks",
    "search_recipes", "get_session_state", "list_templates",
    "create_note_from_template", "graph_neighbors",
}


@pytest.fixture(scope="module")
def client():
    """Create a synchronous TestClient bound to the FastAPI app."""
    from starlette.testclient import TestClient
    from app.main import create_app

    app = create_app()
    return TestClient(app)


# -- Auto-generated route tests --


def test_all_13_tools_have_endpoints(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    paths = schema.get("paths", {})
    tool_paths = {
        p.removeprefix("/api/tools/")
        for p in paths
        if p.startswith("/api/tools/") and "post" in paths[p]
    }
    assert tool_paths == EXPECTED_TOOLS, (
        f"Missing: {EXPECTED_TOOLS - tool_paths}, Extra: {tool_paths - EXPECTED_TOOLS}"
    )


def test_search_notes_returns_result_envelope(client):
    response = client.post("/api/tools/search_notes", json={"limit": 3})
    assert response.status_code == 200
    body = response.json()
    assert "result" in body
    assert isinstance(body["result"], list)


def test_list_templates_returns_result_envelope(client):
    response = client.post("/api/tools/list_templates", json={})
    assert response.status_code == 200
    body = response.json()
    assert "result" in body


def test_resolve_link_returns_result_envelope(client):
    response = client.post("/api/tools/resolve_link", json={"target": "index"})
    assert response.status_code == 200
    body = response.json()
    assert "result" in body
    assert "matches" in body["result"]


def test_unknown_tool_returns_404(client):
    response = client.post("/api/tools/nonexistent_tool", json={})
    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "not_found"


def test_invalid_body_type_returns_400(client):
    response = client.post(
        "/api/tools/search_notes",
        content='"just a string"',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["error"] == "validation"


def test_openapi_docs_accessible(client):
    response = client.get("/docs")
    assert response.status_code == 200


def test_openapi_schema_has_tool_descriptions(client):
    response = client.get("/openapi.json")
    schema = response.json()
    paths = schema.get("paths", {})
    search_op = paths.get("/api/tools/search_notes", {}).get("post", {})
    assert "description" in search_op or "summary" in search_op


# -- System route tests --


def test_health_returns_200(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert "components" in body


def test_health_backend_returns_response(client):
    response = client.get("/api/health/backend")
    assert response.status_code == 200
    body = response.json()
    assert "healthy" in body


def test_lint_rules_returns_expected_structure(client):
    response = client.get("/api/lint-rules")
    assert response.status_code == 200
    body = response.json()
    assert body["required_keys"] == ["title", "tags", "created", "updated", "status", "type"]
    assert set(body["allowed_status"]) == {"active", "draft", "archived", "completed", "permanent"}
    assert set(body["allowed_type"]) == {"permanent", "fleeting", "log", "feature", "decision", "concept"}
    assert set(body["allowed_area"]) == {"work", "personal"}
    assert "kebab_regex" in body
    assert body["min_links"] == 2
    assert "CLAUDE.md" in body["name_exceptions"]


def test_config_returns_platform_info(client):
    response = client.get("/api/config")
    assert response.status_code == 200
    body = response.json()
    assert "platform_version" in body
    assert "vault_dir" in body


def test_sync_without_package_a_returns_503(client):
    response = client.post("/api/sync")
    assert response.status_code == 503
    body = response.json()
    assert body["success"] is False


def test_sync_push_without_package_a_returns_503(client):
    response = client.post("/api/sync/push")
    assert response.status_code == 503
    body = response.json()
    assert body["success"] is False


# -- Route conflict tests --


def test_system_routes_dont_overlap_tool_routes(client):
    response = client.get("/openapi.json")
    schema = response.json()
    paths = set(schema.get("paths", {}).keys())
    system_paths = {
        "/api/health", "/api/health/backend", "/api/sync",
        "/api/sync/push", "/api/config", "/api/lint-rules",
    }
    tool_paths = {p for p in paths if p.startswith("/api/tools/")}
    assert system_paths & tool_paths == set(), "System and tool routes overlap"
    assert system_paths <= paths, f"Missing system routes: {system_paths - paths}"