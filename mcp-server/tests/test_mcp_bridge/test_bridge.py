"""Unit tests for MCPBridge introspection and tool invocation."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

# Ensure mcp-server dir is on path so server.py can be imported
SERVER_DIR = Path(__file__).resolve().parent.parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))


@pytest.fixture(scope="module")
def mcp_server():
    """Import the MCPServer instance from server.py (module-level singleton)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("server", SERVER_DIR / "server.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    mod.__name__ = "server"
    spec.loader.exec_module(mod)
    return mod.mcp


@pytest.fixture(scope="module")
def bridge(mcp_server):
    from app.services.mcp_bridge import MCPBridge

    return MCPBridge(mcp_server)


class TestIntrospection:
    def test_discovers_all_13_tools(self, bridge):
        tools = bridge.get_tools()
        names = {t.name for t in tools}
        expected = {
            "search_notes", "read_note", "list_project", "create_note",
            "update_note", "lint_vault", "resolve_link", "get_backlinks",
            "search_recipes", "get_session_state", "list_templates",
            "create_note_from_template", "graph_neighbors",
        }
        assert names == expected, f"Missing: {expected - names}, Extra: {names - expected}"

    def test_tool_meta_has_parameters(self, bridge):
        for meta in bridge.get_tools():
            assert isinstance(meta.parameters, dict), f"{meta.name} parameters not a dict"
            assert "properties" in meta.parameters or meta.parameters == {}, (
                f"{meta.name} missing 'properties' key"
            )

    def test_tool_meta_has_description(self, bridge):
        for meta in bridge.get_tools():
            assert meta.description, f"{meta.name} has empty description"

    def test_get_tool_returns_none_for_unknown(self, bridge):
        assert bridge.get_tool("nonexistent_tool") is None

    def test_get_tool_returns_meta_for_known(self, bridge):
        meta = bridge.get_tool("search_notes")
        assert meta is not None
        assert meta.name == "search_notes"
        assert "query" in meta.parameters.get("properties", {})


@pytest.mark.asyncio
class TestCallTool:
    async def test_call_search_notes(self, bridge):
        result = await bridge.call_tool("search_notes", {"limit": 5})
        assert isinstance(result, str)
        parsed = json.loads(result)
        assert isinstance(parsed, list)

    async def test_call_list_templates(self, bridge):
        result = await bridge.call_tool("list_templates", {})
        assert isinstance(result, str)
        parsed = json.loads(result)
        assert isinstance(parsed, list)

    async def test_call_unknown_tool_raises_key_error(self, bridge):
        with pytest.raises(KeyError, match="Unknown tool"):
            await bridge.call_tool("does_not_exist", {})

    async def test_call_resolve_link(self, bridge):
        result = await bridge.call_tool("resolve_link", {"target": "index"})
        assert isinstance(result, str)
        parsed = json.loads(result)
        assert "matches" in parsed