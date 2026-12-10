"""Bridge between FastAPI REST layer and MCP server tools.

Introspects the MCPServer instance to extract tool metadata (name, description,
JSON Schema parameters) and invokes tool functions directly without going through
the MCP stdio/SSE transport.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ToolMeta:
    """Metadata for a single MCP tool, extracted via introspection."""

    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema object
    required_params: list[str] = field(default_factory=list)


class MCPBridge:
    """Introspect and invoke MCP server tools programmatically.

    The bridge reads from ``mcp_server._tool_manager`` (MCP SDK v2 internal API)
    to discover registered tools and their JSON Schema parameter definitions.
    Tool invocation calls the underlying Python function directly, bypassing
    the MCP protocol transport.
    """

    def __init__(self, mcp_server: Any) -> None:
        self._server = mcp_server
        self._tools: dict[str, ToolMeta] = {}
        self._tool_fns: dict[str, Any] = {}
        self._introspect()

    def _introspect(self) -> None:
        """Extract tool metadata from the MCP server's tool manager."""
        tool_manager = getattr(self._server, "_tool_manager", None)
        if tool_manager is None:
            logger.warning("MCPServer has no _tool_manager attribute; no tools available")
            return

        for tool in tool_manager.list_tools():
            params = tool.parameters if isinstance(tool.parameters, dict) else {}
            required = params.get("required", [])
            meta = ToolMeta(
                name=tool.name,
                description=tool.description or "",
                parameters=params,
                required_params=list(required),
            )
            self._tools[tool.name] = meta
            self._tool_fns[tool.name] = tool.fn
            logger.debug("Introspected tool: %s (%d params)", tool.name, len(params.get("properties", {})))

        logger.info("MCPBridge introspected %d tools", len(self._tools))

    def get_tools(self) -> list[ToolMeta]:
        """Return metadata for all registered tools."""
        return list(self._tools.values())

    def get_tool(self, name: str) -> ToolMeta | None:
        """Return metadata for a specific tool, or None if not found."""
        return self._tools.get(name)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        """Invoke a tool by name with the given arguments.

        Calls the underlying Python function directly. If the function is
        async, it is awaited. The raw return value is returned (typically
        a JSON string from the vault tools).

        Raises:
            KeyError: if the tool name is not registered
            Exception: any exception raised by the tool function propagates
        """
        fn = self._tool_fns.get(name)
        if fn is None:
            raise KeyError(f"Unknown tool: {name}")

        import asyncio
        import inspect

        if inspect.iscoroutinefunction(fn):
            result = await fn(**arguments)
        else:
            result = await asyncio.to_thread(fn, **arguments)

        return result