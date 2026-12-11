"""Model Context Protocol (MCP) client adapter using the official mcp Python SDK."""
from typing import Any, Dict, List, Optional

from mcp.client.session import ClientSession
from mcp.client.sse import sse_client
from mcp.client.streamable_http import streamable_http_client

from backend.app.config import settings
from backend.app.db.models import ToolConnection
from backend.app.tools.adapters import validate_safe_external_url


def _extract_mcp_text(result: Any) -> str:
    content = getattr(result, "content", None) or []
    parts: List[str] = []
    for item in content:
        txt = getattr(item, "text", None)
        if txt:
            parts.append(str(txt))
        elif isinstance(item, dict) and item.get("text"):
            parts.append(str(item["text"]))
    return "\n".join(parts).strip()


async def discover_mcp_tools(
    server_url: str, transport: str = "streamable_http"
) -> List[Dict[str, Any]]:
    """Connects to an MCP server, initializes session, and lists available tools."""
    safe_url = validate_safe_external_url(server_url)

    if transport == "sse":
        async with sse_client(safe_url) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listed = await session.list_tools()
    else:
        # pyrefly: ignore[bad-unpacking]
        async with streamable_http_client(safe_url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                listed = await session.list_tools()

    tools = getattr(listed, "tools", None) or []
    return [
        {
            "name": t.name,
            "description": getattr(t, "description", "") or f"MCP tool {t.name}",
            "input_schema": getattr(t, "inputSchema", None) or {"type": "object", "properties": {}},
        }
        for t in tools
    ]


async def call_mcp_remote_tool(
    *, conn: Optional[ToolConnection], arguments: Dict[str, Any]
) -> Dict[str, Any]:
    """Invokes a remote MCP tool via Streamable HTTP or SSE."""
    default_url = settings.mcp_server_urls.split(",")[0].strip() if settings.mcp_server_urls.strip() else ""
    server_url = str(arguments.get("server_url") or (conn.endpoint_url if conn else "") or default_url).strip()
    if not server_url:
        return {
            "ok": False,
            "non_retryable": True,
            "disconnected": True,
            "error": "No MCP server URL configured. Set MCP_SERVER_URLS or configure endpoint_url.",
        }

    safe_url = validate_safe_external_url(server_url)
    tool_name = str(arguments.get("tool_name") or "").strip()
    tool_args = arguments.get("arguments") if isinstance(arguments.get("arguments"), dict) else {}
    meta = (conn.config_meta if conn else None) or {}
    transport = str(arguments.get("transport") or meta.get("transport") or "streamable_http")

    if not tool_name:
        discovered = await discover_mcp_tools(safe_url, transport=transport)
        return {
            "ok": True,
            "simulated": False,
            "summary": f"Discovered {len(discovered)} MCP tool(s) from {safe_url}.",
            "tools": discovered,
        }

    if transport == "sse":
        async with sse_client(safe_url) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, tool_args)
    else:
        # pyrefly: ignore[bad-unpacking]
        async with streamable_http_client(safe_url) as (read, write, _):
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(tool_name, tool_args)

    is_err = bool(getattr(result, "isError", False))
    text_out = _extract_mcp_text(result)
    if is_err:
        return {"ok": False, "error": text_out or f"MCP tool '{tool_name}' returned error"}
    if not text_out:
        return {"ok": False, "error": f"MCP tool '{tool_name}' returned empty output"}
    return {
        "ok": True,
        "simulated": False,
        "summary": f"MCP tool '{tool_name}' succeeded: {text_out[:240]}",
        "output": text_out,
    }
