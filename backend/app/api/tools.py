"""Tool Registry, discovery, connection management, and controlled test execution endpoints."""
from typing import Any, Dict
from urllib.parse import urlencode
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.auth import get_current_user
from backend.app.config import settings
from backend.app.core.security import create_access_token, decode_access_token, obfuscate_secret
from backend.app.db.models import ToolConnection, ToolRegistry, User, utcnow
from backend.app.db.session import get_db
from backend.app.schemas.api import ToolConnectRequest, ToolRegisterRequest
from backend.app.tools.executor import tool_executor
from backend.app.tools.registry import tool_registry


router = APIRouter(prefix="/api/tools", tags=["Tools & Integrations"])


@router.get("")
async def list_tools(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tools = await tool_registry.list_tools(db)
    return {"tools": tools}


@router.post("/register", status_code=201)
async def register_tool(
    req: ToolRegisterRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await tool_registry.register_tool(db, req, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/connections")
async def list_tool_connections(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    connections = await tool_registry.list_connections(db)
    return {"connections": connections}


@router.post("/connect")
async def connect_tool(
    req: ToolConnectRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    try:
        return await tool_registry.configure_connection(db, req, current_user.id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{tool_id}/execute")
async def execute_tool_endpoint(
    tool_id: str,
    payload: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    arguments = payload.get("arguments") if isinstance(payload.get("arguments"), dict) else payload
    approved = bool(payload.get("approved", False))
    res = await tool_executor.execute_tool(
        db,
        user_id=current_user.id,
        tool_id=tool_id,
        arguments=arguments,
        approved=approved,
    )
    if res.get("requires_approval"):
        raise HTTPException(status_code=403, detail=res.get("error"))
    return res


@router.post("/mcp/discover")
async def discover_mcp_endpoint(
    payload: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from backend.app.tools.mcp_client import discover_mcp_tools
    from backend.app.schemas.api import ToolRegisterRequest

    server_url = str(payload.get("server_url") or "").strip()
    transport = str(payload.get("transport") or "streamable_http")
    auto_register = bool(payload.get("auto_register", False))
    if not server_url:
        raise HTTPException(status_code=400, detail="server_url is required")

    try:
        discovered = await discover_mcp_tools(server_url, transport=transport)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"MCP discovery failed: {exc}")

    registered = []
    if auto_register:
        for t in discovered:
            tid = f"mcp_{t['name']}"[:64]
            try:
                await tool_registry.register_tool(
                    db,
                    ToolRegisterRequest(
                        id=tid,
                        name=t["name"],
                        description=t["description"],
                        integration_type="MCP",
                        input_schema=t["input_schema"],
                        permission_level="READ",
                        endpoint_url=server_url,
                    ),
                    current_user.id,
                )
                registered.append(tid)
            except ValueError:
                pass

    return {"server_url": server_url, "discovered": discovered, "registered": registered}


GOOGLE_OAUTH_SCOPES = {
    "youtube": {
        "scopes": [
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube.readonly",
            "https://www.googleapis.com/auth/yt-analytics.readonly",
        ],
        "tool_ids": ["youtube_upload", "youtube_studio_analytics"],
    },
    "gmail": {
        "scopes": [
            "https://www.googleapis.com/auth/gmail.compose",
            "https://www.googleapis.com/auth/gmail.send",
        ],
        "tool_ids": ["gmail_draft", "gmail_send"],
    },
    "calendar": {
        "scopes": ["https://www.googleapis.com/auth/calendar.events"],
        "tool_ids": ["google_calendar"],
    },
}


def _google_client_creds(service: str) -> tuple[str, str]:
    if service == "youtube":
        return settings.youtube_client_id.strip(), settings.youtube_client_secret.strip()
    if service == "gmail":
        return settings.gmail_client_id.strip(), settings.gmail_client_secret.strip()
    if service == "calendar":
        return settings.google_calendar_client_id.strip(), settings.google_calendar_client_secret.strip()
    return "", ""


@router.get("/oauth/google/start")
async def start_google_oauth(
    request: Request,
    service: str = "youtube",
    current_user: User = Depends(get_current_user),
):
    if service not in GOOGLE_OAUTH_SCOPES:
        raise HTTPException(status_code=400, detail=f"Unsupported Google OAuth service '{service}'")
    client_id, client_secret = _google_client_creds(service)
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=400,
            detail=f"Google OAuth client credentials for '{service}' are not configured in .env.",
        )

    redirect_uri = str(request.url_for("google_oauth_callback"))
    state_token = jwt.encode(
        {"sub": current_user.id, "service": service, "redirect_uri": redirect_uri},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(GOOGLE_OAUTH_SCOPES[service]["scopes"]),
            "access_type": "offline",
            "prompt": "consent",
            "state": state_token,
        }
    )
    return {
        "auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{params}",
        "redirect_uri": redirect_uri,
        "service": service,
    }


@router.get("/oauth/google/callback", name="google_oauth_callback", response_class=HTMLResponse)
async def google_oauth_callback(
    code: str = "",
    state: str = "",
    error: str = "",
    db: AsyncSession = Depends(get_db),
):
    if error:
        return HTMLResponse(f"<h3>Google OAuth canceled or failed: {error}</h3>", status_code=400)
    if not code or not state:
        return HTMLResponse(
            "<div style='font-family:sans-serif;padding:24px;max-width:600px'>"
            "<h3>ZENITH AI — Google OAuth Callback Endpoint</h3>"
            "<p>Missing <code>code</code> or <code>state</code> parameter because this callback URL was opened directly.</p>"
            "<p>To connect YouTube:</p>"
            "<ol>"
            "<li>Put <code>YOUTUBE_CLIENT_ID</code> and <code>YOUTUBE_CLIENT_SECRET</code> in your local <code>.env</code> file (and restart the backend if just edited).</li>"
            "<li>Open <a href='http://127.0.0.1:5173/'>http://127.0.0.1:5173/</a> → <b>Tool Connections</b>.</li>"
            "<li>Click the <b>OAuth</b> button on <b>YouTube Publisher (Data API v3)</b> or <b>Google / YouTube Studio Analytics</b>.</li>"
            "</ol>"
            "</div>",
            status_code=400,
        )

    payload = decode_access_token(state)
    service = str(payload.get("service") or "")
    redirect_uri = str(payload.get("redirect_uri") or "")
    if service not in GOOGLE_OAUTH_SCOPES:
        return HTMLResponse("<h3>Invalid OAuth service state.</h3>", status_code=400)

    client_id, client_secret = _google_client_creds(service)
    async with httpx.AsyncClient(timeout=20.0) as client:
        tok_resp = await client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if tok_resp.status_code != 200:
            return HTMLResponse(
                f"<h3>Token exchange failed ({tok_resp.status_code}). Check Redirect URI and credentials.</h3>",
                status_code=400,
            )
        tokens = tok_resp.json()

    access_token = tokens.get("access_token", "")
    refresh_token = tokens.get("refresh_token", "")
    if not access_token:
        return HTMLResponse("<h3>No access_token returned by Google.</h3>", status_code=400)

    for tid in GOOGLE_OAUTH_SCOPES[service]["tool_ids"]:
        c_res = await db.execute(select(ToolConnection).where(ToolConnection.tool_id == tid))
        conn = c_res.scalar_one_or_none()
        if conn:
            meta = dict(conn.config_meta or {})
            meta["oauth_access_token"] = obfuscate_secret(access_token)
            if refresh_token:
                meta["oauth_refresh_token"] = obfuscate_secret(refresh_token)
            conn.config_meta = meta
            conn.status = "connected"
            conn.last_error = None
            conn.last_checked_at = utcnow()
        t_res = await db.execute(select(ToolRegistry).where(ToolRegistry.id == tid))
        tool = t_res.scalar_one_or_none()
        if tool:
            tool.is_simulated = False
    await db.commit()

    return HTMLResponse(
        f"<html><body style='font-family:sans-serif;padding:24px'>"
        f"<h2>ZENITH AI — {service.title()} Connected</h2>"
        f"<p>OAuth authorization succeeded. You can close this window and return to ZENITH AI.</p>"
        f"</body></html>"
    )
