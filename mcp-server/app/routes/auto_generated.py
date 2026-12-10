"""Auto-generated REST endpoints for MCP tools.

Registers a POST endpoint at ``/api/tools/{tool_name}`` for every tool
discovered by the MCPBridge. Each endpoint accepts a JSON body matching
the tool's parameter schema and returns the tool's output wrapped in an
error envelope.

Dynamically creates Pydantic models from MCP tool JSON Schemas so that
FastAPI generates correct OpenAPI requestBody definitions with full
parameter documentation in Swagger UI.
"""
from __future__ import annotations

import json
import logging
import sys
from typing import Any, Optional

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pydantic import create_model

from app.services.mcp_bridge import MCPBridge

logger = logging.getLogger(__name__)

# Module reference for registering dynamic models so Pydantic can resolve them
_this_module = sys.modules[__name__]


def _parse_tool_result(raw: Any) -> Any:
    """Attempt to parse a tool's JSON string return value into structured data."""
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, ValueError):
            return raw
    return raw


def _json_schema_to_python_type(schema: dict) -> type:
    """Map a JSON Schema type to a Python type for Pydantic model creation."""
    json_type = schema.get("type", "string")
    if "anyOf" in schema:
        types = [s.get("type") for s in schema["anyOf"] if s.get("type") != "null"]
        json_type = types[0] if types else "string"

    mapping = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict,
    }
    return mapping.get(json_type, str)


def _build_pydantic_model(tool_name: str, parameters: dict) -> type:
    """Create a Pydantic model from a tool's JSON Schema parameters.

    The model is registered as a module-level attribute so that Pydantic's
    schema generator can resolve the forward reference when building the
    OpenAPI spec.
    """
    properties = parameters.get("properties", {})
    required = set(parameters.get("required", []))
    field_definitions: dict[str, Any] = {}

    for param_name, param_schema in properties.items():
        python_type = _json_schema_to_python_type(param_schema)
        default_value = param_schema.get("default", ...)

        is_nullable = False
        if "anyOf" in param_schema:
            is_nullable = any(s.get("type") == "null" for s in param_schema["anyOf"])

        if is_nullable or param_name not in required:
            python_type = Optional[python_type]
            if default_value is ...:
                default_value = None

        field_definitions[param_name] = (python_type, default_value)

    model_name = f"{tool_name.replace('-', '_').replace('.', '_')}Arguments"
    if not field_definitions:
        model = create_model(model_name)
    else:
        model = create_model(model_name, **field_definitions)

    # Register in module globals so Pydantic can resolve the forward ref
    setattr(_this_module, model_name, model)
    return model


def register_auto_routes(app: FastAPI, bridge: MCPBridge) -> None:
    """Register POST /api/tools/{tool_name} for each MCP tool.

    Creates a dynamic Pydantic model per tool from its JSON Schema so that
    FastAPI generates correct OpenAPI requestBody definitions visible in
    Swagger UI at /docs.
    """
    tools = bridge.get_tools()
    logger.info("Registering %d auto-generated tool endpoints", len(tools))

    for meta in tools:
        operation_id = f"call_tool_{meta.name}"
        request_model = _build_pydantic_model(meta.name, meta.parameters)

        # Build the endpoint handler with the model as a typed body parameter.
        # We use exec to create a function whose signature includes the actual
        # model class, so FastAPI's dependency injection picks it up natively.
        func_code = (
            f"async def endpoint(body: {request_model.__name__} = None):\n"
            f"    arguments = body.model_dump(exclude_none=True) if body is not None else {{}}\n"
            f"    try:\n"
            f"        raw_result = await bridge.call_tool({meta.name!r}, arguments)\n"
            f"    except KeyError as exc:\n"
            f"        return JSONResponse(status_code=404, content={{'error': 'not_found', 'message': str(exc)}})\n"
            f"    except TypeError as exc:\n"
            f"        return JSONResponse(status_code=400, content={{'error': 'validation', 'message': f'Invalid arguments for tool {meta.name}: {{exc}}', 'details': {{'tool': {meta.name!r}}}}})\n"
            f"    except Exception as exc:\n"
            f"        return JSONResponse(status_code=500, content={{'error': 'execution', 'message': str(exc), 'tool': {meta.name!r}}})\n"
            f"    parsed = _parse_tool_result(raw_result)\n"
            f"    return JSONResponse(content={{'result': parsed}})\n"
        )

        local_ns: dict[str, Any] = {}
        exec(func_code, {
            "bridge": bridge,
            "JSONResponse": JSONResponse,
            "_parse_tool_result": _parse_tool_result,
            request_model.__name__: request_model,
        }, local_ns)
        endpoint = local_ns["endpoint"]

        app.post(
            f"/api/tools/{meta.name}",
            operation_id=operation_id,
            summary=f"Call tool: {meta.name}",
            description=meta.description or f"Invoke the {meta.name} MCP tool.",
            tags=["MCP Tools"],
        )(endpoint)

    # Catch-all for unknown tool names
    async def unknown_tool_handler(tool_name: str, request: Request) -> Response:
        return JSONResponse(
            status_code=404,
            content={
                "error": "not_found",
                "message": f"Unknown tool: {tool_name}",
            },
        )

    app.api_route(
        "/api/tools/{tool_name:path}",
        methods=["POST", "GET", "PUT", "DELETE", "PATCH"],
        include_in_schema=False,
    )(unknown_tool_handler)