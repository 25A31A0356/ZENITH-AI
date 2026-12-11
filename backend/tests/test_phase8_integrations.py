"""Phase 8 tests: REST adapters, MCP client, SSRF guardrails, and HTTP 200 empty-body check."""
from types import SimpleNamespace
import httpx
import pytest

from backend.app.db.models import ToolConnection
from backend.app.tools.adapters import dispatch_external_rest, validate_safe_external_url
from backend.app.tools.mcp_client import call_mcp_remote_tool


def test_ssrf_and_url_validation():
    assert validate_safe_external_url("https://api.github.com/repos/a/b") == "https://api.github.com/repos/a/b"
    with pytest.raises(ValueError):
        validate_safe_external_url("file:///etc/passwd")
    with pytest.raises(PermissionError):
        validate_safe_external_url("http://169.254.169.254/latest/meta-data/")


@pytest.mark.asyncio
async def test_external_rest_adapters_and_empty_200_rejection(monkeypatch):
    conn_none = ToolConnection(id="c1", tool_id="github_api", adapter_name="gh", status="disconnected")
    gh_res = await dispatch_external_rest(
        tool_id="github_api", conn=conn_none, arguments={"repo": "org/repo"}
    )
    assert gh_res["ok"] is False
    assert gh_res["disconnected"] is True

    # Custom REST returning HTTP 200 with empty body MUST NOT be marked ok
    class Empty200Client:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            return httpx.Response(200, text="   ", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "AsyncClient", Empty200Client)
    custom_conn = ToolConnection(
        id="c2",
        tool_id="custom_rest_api",
        adapter_name="custom",
        status="connected",
        endpoint_url="https://example.org/api/status",
    )
    empty_res = await dispatch_external_rest(
        tool_id="custom_rest_api", conn=custom_conn, arguments={"method": "GET"}
    )
    assert empty_res["ok"] is False
    assert "empty" in empty_res["error"].lower()


@pytest.mark.asyncio
async def test_mcp_client_disconnected_and_mocked_call(monkeypatch):
    conn_dis = ToolConnection(id="c3", tool_id="mcp_gateway", adapter_name="mcp", status="disconnected")
    dis = await call_mcp_remote_tool(conn=conn_dis, arguments={})
    assert dis["ok"] is False
    assert dis["disconnected"] is True

    # Mock streamable_http_client and ClientSession
    class FakeSession:
        def __init__(self, r, w):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def initialize(self):
            return None

        async def list_tools(self):
            return SimpleNamespace(
                tools=[SimpleNamespace(name="echo_tool", description="Echo", inputSchema={"type": "object"})]
            )

        async def call_tool(self, name, args):
            return SimpleNamespace(
                isError=False,
                content=[SimpleNamespace(text=f"MCP executed {name} with {args}")],
            )

    class FakeTransport:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return (None, None, None)

        async def __aexit__(self, *args):
            return False

    import backend.app.tools.mcp_client as mc
    monkeypatch.setattr(mc, "streamable_http_client", lambda *a, **kw: FakeTransport())
    monkeypatch.setattr(mc, "ClientSession", FakeSession)

    conn_ok = ToolConnection(
        id="c4",
        tool_id="mcp_gateway",
        adapter_name="mcp",
        status="connected",
        endpoint_url="https://mcp.example.org/mcp",
    )
    disc = await call_mcp_remote_tool(conn=conn_ok, arguments={})
    assert disc["ok"] is True
    assert disc["tools"][0]["name"] == "echo_tool"

    called = await call_mcp_remote_tool(
        conn=conn_ok, arguments={"tool_name": "echo_tool", "arguments": {"x": 1}}
    )
    assert called["ok"] is True
    assert "MCP executed echo_tool" in called["output"]
