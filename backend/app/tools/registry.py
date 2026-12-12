"""Universal Tool Registry: discovery, catalog seeding, registration, and connections."""
from typing import Any, Dict, List, Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import settings
from backend.app.core.security import obfuscate_secret
from backend.app.db.models import ToolConnection, ToolRegistry, gen_id, utcnow
from backend.app.schemas.api import ToolConnectRequest, ToolRegisterRequest
from backend.app.tools.adapters import validate_safe_external_url


BUILTIN_TOOL_DEFINITIONS: List[Dict[str, Any]] = [
    {
        "id": "workspace_file_read",
        "name": "Workspace File Reader",
        "description": "Reads files strictly inside the approved workspace sandbox directory.",
        "integration_type": "BUILTIN",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "list_dir": {"type": "boolean"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": [],
        "permission_level": "READ",
        "timeout_seconds": 10,
        "is_simulated": False,
        "adapter_name": "local_sandbox_fs",
    },
    {
        "id": "workspace_file_write",
        "name": "Workspace File Writer",
        "description": "Creates or updates files strictly inside the approved workspace sandbox.",
        "integration_type": "BUILTIN",
        "input_schema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "content": {"type": "string"},
            },
            "required": ["path", "content"],
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": [],
        "permission_level": "WRITE",
        "timeout_seconds": 10,
        "is_simulated": False,
        "adapter_name": "local_sandbox_fs",
    },
    {
        "id": "file_processor",
        "name": "Document & File Processor",
        "description": "Extracts structured text and tabular data from uploaded PDF, DOCX, CSV, XLSX, JSON, and TXT files.",
        "integration_type": "BUILTIN",
        "input_schema": {
            "type": "object",
            "properties": {
                "document_ids": {"type": "array", "items": {"type": "string"}},
                "goal": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": [],
        "permission_level": "READ",
        "timeout_seconds": 20,
        "is_simulated": False,
        "adapter_name": "local_file_processor",
    },
    {
        "id": "data_analyzer",
        "name": "Tabular Data Analyzer",
        "description": "Computes summary statistics, correlations, trends, and chart series from CSV/Excel/JSON data.",
        "integration_type": "BUILTIN",
        "input_schema": {
            "type": "object",
            "properties": {
                "document_ids": {"type": "array", "items": {"type": "string"}},
                "goal": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": [],
        "permission_level": "READ",
        "timeout_seconds": 25,
        "is_simulated": False,
        "adapter_name": "local_pandas_analyzer",
    },
    {
        "id": "memory_lookup",
        "name": "Memory Retrieval Tool",
        "description": "Queries approved long-term user preferences and short-term task context.",
        "integration_type": "BUILTIN",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}, "goal": {"type": "string"}},
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": [],
        "permission_level": "READ",
        "timeout_seconds": 10,
        "is_simulated": False,
        "adapter_name": "local_memory_store",
    },
    {
        "id": "knowledge_search",
        "name": "Knowledge Semantic Search",
        "description": "Searches indexed knowledge chunks across uploaded documents and research notes.",
        "integration_type": "BUILTIN",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "document_ids": {"type": "array", "items": {"type": "string"}},
                "top_k": {"type": "integer"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": [],
        "permission_level": "READ",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "local_knowledge_index",
    },
    {
        "id": "web_research",
        "name": "Web Research Adapter",
        "description": "Searches external web endpoints or DuckDuckGo/REST search providers for verified citations.",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_results": {"type": "integer"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["WEB_SEARCH_ENDPOINT_OR_SIMULATED"],
        "permission_level": "READ",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "web_research_adapter",
    },
    {
        "id": "gmail_draft",
        "name": "Gmail Draft Composer",
        "description": "Prepares an email draft without sending externally.",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET"],
        "permission_level": "WRITE",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "gmail_oauth_adapter",
    },
    {
        "id": "gmail_send",
        "name": "Gmail Send Message",
        "description": "Sends an email externally via Gmail API (always requires explicit user approval).",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "to": {"type": "string"},
                "subject": {"type": "string"},
                "body": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET"],
        "permission_level": "EXTERNAL_ACTION",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "gmail_oauth_adapter",
    },
    {
        "id": "google_calendar",
        "name": "Google Calendar Adapter",
        "description": "Reads or schedules events on Google Calendar (writes require user approval).",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "action": {"type": "string"},
                "title": {"type": "string"},
                "start_time": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["GOOGLE_CALENDAR_CLIENT_ID", "GOOGLE_CALENDAR_CLIENT_SECRET"],
        "permission_level": "EXTERNAL_ACTION",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "gcal_oauth_adapter",
    },
    {
        "id": "github_api",
        "name": "GitHub REST Adapter",
        "description": "Inspects repositories, issues, and pull requests via GitHub REST API.",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string"},
                "action": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["GITHUB_TOKEN"],
        "permission_level": "EXTERNAL_ACTION",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "github_rest_adapter",
    },
    {
        "id": "postgres_query",
        "name": "PostgreSQL Read-Only Inspector",
        "description": "Executes read-only SELECT metadata/analytical queries when PostgreSQL is configured.",
        "integration_type": "BUILTIN",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["DATABASE_URL(postgresql)"],
        "permission_level": "READ",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "postgres_adapter",
    },
    {
        "id": "custom_rest_api",
        "name": "Custom REST API Adapter",
        "description": "Calls a user-configured REST API endpoint with strict input/output validation.",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "method": {"type": "string"},
                "path": {"type": "string"},
                "payload": {"type": "object"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["ENDPOINT_URL"],
        "permission_level": "EXTERNAL_ACTION",
        "timeout_seconds": 15,
        "is_simulated": False,
        "adapter_name": "custom_rest_adapter",
    },
    {
        "id": "mcp_gateway",
        "name": "Model Context Protocol (MCP) Client",
        "description": "Connects to configured MCP tool servers over Streamable HTTP/SSE or stdio.",
        "integration_type": "MCP",
        "input_schema": {
            "type": "object",
            "properties": {
                "server_url": {"type": "string"},
                "tool_name": {"type": "string"},
                "arguments": {"type": "object"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["MCP_SERVER_URLS"],
        "permission_level": "READ",
        "timeout_seconds": 20,
        "is_simulated": False,
        "adapter_name": "mcp_protocol_client",
    },
    {
        "id": "google_flow",
        "name": "Google Flow Video Generator (Veo / Gemini Omni)",
        "description": "Generates AI videos from creative prompts via Google Flow / Gemini Omni video API or simulated storyboard mode.",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "visual_prompt": {"type": "string"},
                "duration": {"type": "integer"},
                "aspect_ratio": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["GEMINI_API_KEY_OR_FLOW_ENDPOINT"],
        "permission_level": "WRITE",
        "timeout_seconds": 60,
        "is_simulated": False,
        "adapter_name": "google_flow_adapter",
    },
    {
        "id": "youtube_upload",
        "name": "YouTube Publisher (Data API v3)",
        "description": "Posts generated video and SEO titles/description to YouTube (always requires explicit user confirmation).",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "video_path": {"type": "string"},
                "title": {"type": "string"},
                "description": {"type": "string"},
                "privacy_status": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"],
        "permission_level": "EXTERNAL_ACTION",
        "timeout_seconds": 30,
        "is_simulated": False,
        "adapter_name": "youtube_data_api_adapter",
    },
    {
        "id": "youtube_studio_analytics",
        "name": "Google / YouTube Studio Analytics",
        "description": "Retrieves post-publish video performance metrics (views, impressions, CTR, watch time, retention) from Studio.",
        "integration_type": "REST",
        "input_schema": {
            "type": "object",
            "properties": {
                "video_id": {"type": "string"},
            },
        },
        "output_schema": {"type": "object", "required": ["ok", "summary"]},
        "auth_requirements": ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET"],
        "permission_level": "READ",
        "timeout_seconds": 20,
        "is_simulated": False,
        "adapter_name": "youtube_studio_adapter",
    },
]


def _initial_connection_status(tool_id: str, integration_type: str) -> str:
    if integration_type == "BUILTIN" and tool_id != "postgres_query":
        return "connected"
    if tool_id == "postgres_query":
        return "connected" if "postgresql" in settings.database_url else "disconnected"
    if tool_id == "github_api":
        return "connected" if bool(settings.github_token) else "disconnected"
    if tool_id in ("gmail_draft", "gmail_send"):
        return (
            "connected"
            if (settings.gmail_client_id and settings.gmail_client_secret)
            else "disconnected"
        )
    if tool_id == "google_calendar":
        return (
            "connected"
            if (settings.google_calendar_client_id and settings.google_calendar_client_secret)
            else "disconnected"
        )
    if tool_id == "mcp_gateway":
        return "connected" if bool(settings.mcp_server_urls.strip()) else "disconnected"
    if tool_id == "google_flow":
        return "connected" if bool(settings.gemini_api_key.strip()) else "disconnected"
    if tool_id in ("youtube_upload", "youtube_studio_analytics"):
        return "disconnected"
    return "disconnected"


async def seed_tools(db: AsyncSession) -> None:
    """Idempotently seeds tool definitions and explicit connection statuses."""
    for tdef in BUILTIN_TOOL_DEFINITIONS:
        existing = await db.execute(select(ToolRegistry).where(ToolRegistry.id == tdef["id"]))
        tool = existing.scalar_one_or_none()
        if not tool:
            tool = ToolRegistry(
                id=tdef["id"],
                name=tdef["name"],
                description=tdef["description"],
                integration_type=tdef["integration_type"],
                input_schema=tdef["input_schema"],
                output_schema=tdef["output_schema"],
                auth_requirements=tdef["auth_requirements"],
                permission_level=tdef["permission_level"],
                timeout_seconds=tdef["timeout_seconds"],
                is_available=True,
                is_simulated=tdef["is_simulated"],
            )
            db.add(tool)
            await db.flush()

        conn_res = await db.execute(
            select(ToolConnection).where(ToolConnection.tool_id == tdef["id"])
        )
        existing_conn = conn_res.scalar_one_or_none()
        if not existing_conn:
            init_status = _initial_connection_status(tdef["id"], tdef["integration_type"])
            db.add(
                ToolConnection(
                    id=gen_id("conn"),
                    tool_id=tdef["id"],
                    adapter_name=tdef["adapter_name"],
                    status=init_status,
                    endpoint_url=(
                        settings.mcp_server_urls.split(",")[0].strip()
                        if tdef["id"] == "mcp_gateway" and settings.mcp_server_urls.strip()
                        else None
                    ),
                    config_meta={"auth_requirements": tdef["auth_requirements"]},
                    last_checked_at=utcnow(),
                )
            )
        elif (
            existing_conn.status != "simulated"
            and not existing_conn.endpoint_url
            and not (existing_conn.config_meta or {}).get("oauth_access_token")
        ):
            existing_conn.status = _initial_connection_status(tdef["id"], tdef["integration_type"])
            existing_conn.last_checked_at = utcnow()
    await db.commit()


class ToolRegistryService:
    """Discovers, registers, and manages tool adapters and connection states."""

    async def list_tools(self, db: AsyncSession) -> List[Dict[str, Any]]:
        reg_res = await db.execute(select(ToolRegistry).order_by(ToolRegistry.id.asc()))
        conn_res = await db.execute(select(ToolConnection))
        conns = {c.tool_id: c for c in conn_res.scalars().all()}
        items: List[Dict[str, Any]] = []
        for t in reg_res.scalars().all():
            c = conns.get(t.id)
            items.append(
                {
                    "id": t.id,
                    "name": t.name,
                    "description": t.description,
                    "integration_type": t.integration_type,
                    "input_schema": t.input_schema,
                    "output_schema": t.output_schema,
                    "auth_requirements": t.auth_requirements,
                    "permission_level": t.permission_level,
                    "timeout_seconds": t.timeout_seconds,
                    "is_available": t.is_available,
                    "is_simulated": t.is_simulated,
                    "connection": {
                        "id": c.id if c else None,
                        "adapter_name": c.adapter_name if c else t.id,
                        "status": c.status if c else "disconnected",
                        "endpoint_url": c.endpoint_url if c else None,
                        "last_checked_at": c.last_checked_at.isoformat() if (c and c.last_checked_at) else None,
                        "last_error": c.last_error if c else None,
                    },
                }
            )
        return items

    async def register_tool(
        self, db: AsyncSession, req: ToolRegisterRequest, user_id: str
    ) -> Dict[str, Any]:
        res = await db.execute(select(ToolRegistry).where(ToolRegistry.id == req.id))
        existing = res.scalar_one_or_none()
        if existing:
            raise ValueError(f"Tool '{req.id}' is already registered")

        is_sim = req.integration_type == "SIMULATED"
        tool = ToolRegistry(
            id=req.id,
            name=req.name,
            description=req.description,
            integration_type=req.integration_type,
            input_schema=req.input_schema or {"type": "object", "properties": {}},
            output_schema=req.output_schema or {"type": "object", "required": ["ok", "summary"]},
            auth_requirements=req.auth_requirements,
            permission_level=req.permission_level,
            timeout_seconds=req.timeout_seconds,
            is_available=True,
            is_simulated=is_sim,
        )
        db.add(tool)
        status = "simulated" if is_sim else ("connected" if req.endpoint_url else "disconnected")
        conn = ToolConnection(
            id=gen_id("conn"),
            tool_id=tool.id,
            user_id=user_id,
            adapter_name=f"custom_{req.integration_type.lower()}",
            status=status,
            endpoint_url=req.endpoint_url,
            config_meta={"registered_by": user_id},
            last_checked_at=utcnow(),
        )
        db.add(conn)
        await db.commit()
        return {"tool_id": tool.id, "status": conn.status, "integration_type": tool.integration_type}

    async def list_connections(self, db: AsyncSession) -> List[Dict[str, Any]]:
        res = await db.execute(select(ToolConnection).order_by(ToolConnection.tool_id.asc()))
        secret_keys = {"oauth_access_token", "oauth_refresh_token", "token", "api_key"}
        out = []
        for c in res.scalars().all():
            safe_meta = {
                k: ("••••••••" if k in secret_keys and v else v)
                for k, v in (c.config_meta or {}).items()
            }
            out.append(
                {
                    "id": c.id,
                    "tool_id": c.tool_id,
                    "adapter_name": c.adapter_name,
                    "status": c.status,
                    "endpoint_url": c.endpoint_url,
                    "config_meta": safe_meta,
                    "last_checked_at": c.last_checked_at.isoformat() if c.last_checked_at else None,
                    "last_error": c.last_error,
                }
            )
        return out

    async def configure_connection(
        self, db: AsyncSession, req: ToolConnectRequest, user_id: str
    ) -> Dict[str, Any]:
        t_res = await db.execute(select(ToolRegistry).where(ToolRegistry.id == req.tool_id))
        tool = t_res.scalar_one_or_none()
        if not tool:
            raise ValueError(f"Unknown tool '{req.tool_id}'")

        c_res = await db.execute(
            select(ToolConnection).where(ToolConnection.tool_id == req.tool_id)
        )
        conn = c_res.scalar_one_or_none()
        if not conn:
            conn = ToolConnection(
                id=gen_id("conn"),
                tool_id=req.tool_id,
                user_id=user_id,
                adapter_name=req.tool_id,
            )
            db.add(conn)

        if req.use_simulated:
            conn.status = "simulated"
            tool.is_simulated = True
            conn.last_error = None
        elif req.endpoint_url:
            conn.endpoint_url = validate_safe_external_url(req.endpoint_url.strip())
            conn.status = "connected"
            tool.is_simulated = False
            conn.last_error = None
        else:
            # Explicit disconnect if neither simulated nor endpoint provided
            conn.status = _initial_connection_status(tool.id, tool.integration_type)
            tool.is_simulated = False

        if req.config_meta:
            merged = dict(conn.config_meta or {})
            secret_fields = {"token", "oauth_access_token", "oauth_refresh_token", "api_key", "secret"}
            for k, v in req.config_meta.items():
                if k in secret_fields and isinstance(v, str) and v.strip() and not v.startswith("fernet:"):
                    merged[k] = obfuscate_secret(v.strip())
                else:
                    merged[k] = v
            conn.config_meta = merged
        conn.last_checked_at = utcnow()
        await db.commit()
        return {
            "tool_id": tool.id,
            "status": conn.status,
            "endpoint_url": conn.endpoint_url,
            "is_simulated": tool.is_simulated,
        }


tool_registry = ToolRegistryService()
