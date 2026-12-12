"""Validated, permission-checked, timeout-bounded tool execution engine."""
import asyncio
import json
import re
from typing import Any, Dict, Optional

import httpx
import jsonschema
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.config import WORKSPACE_SANDBOX_DIR, settings
from backend.app.core.security import resolve_safe_path
from backend.app.db.models import (
    ExecutionLog,
    PermissionPolicy,
    ToolConnection,
    ToolRegistry,
    gen_id,
)
from backend.app.tools.simulated import run_simulated_tool


class ToolExecutor:
    """Executes registered BUILTIN, REST, MCP, and SIMULATED tools safely."""

    async def execute_tool(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        tool_id: str,
        arguments: Dict[str, Any],
        approved: bool = False,
        task_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        t_res = await db.execute(select(ToolRegistry).where(ToolRegistry.id == tool_id))
        tool = t_res.scalar_one_or_none()
        if not tool:
            return {"ok": False, "non_retryable": True, "error": f"Unknown tool '{tool_id}'"}

        if not tool.is_available:
            return {"ok": False, "non_retryable": True, "error": f"Tool '{tool_id}' is marked unavailable"}

        c_res = await db.execute(select(ToolConnection).where(ToolConnection.tool_id == tool_id))
        conn = c_res.scalar_one_or_none()
        conn_status = conn.status if conn else "disconnected"

        # Never assume an external integration is connected
        if conn_status == "disconnected" and not tool.is_simulated:
            return {
                "ok": False,
                "non_retryable": True,
                "disconnected": True,
                "error": (
                    f"Tool '{tool.name}' ({tool_id}) is currently disconnected. "
                    f"Required: {', '.join(tool.auth_requirements or ['configuration'])}, "
                    "or enable Simulated Mode in Tool Connections."
                ),
            }

        # Permission enforcement
        if not approved:
            p_res = await db.execute(
                select(PermissionPolicy).where(PermissionPolicy.level == tool.permission_level)
            )
            policy = p_res.scalar_one_or_none()
            must_approve = (
                tool.permission_level in ("EXTERNAL_ACTION", "RESTRICTED")
                or (policy is not None and (policy.requires_approval or not policy.auto_allow))
            )
            if must_approve:
                return {
                    "ok": False,
                    "non_retryable": True,
                    "requires_approval": True,
                    "permission_level": tool.permission_level,
                    "error": (
                        f"Permission '{tool.permission_level}' requires explicit user approval before running '{tool_id}'."
                    ),
                }

        # Input schema validation
        try:
            if tool.input_schema:
                jsonschema.validate(instance=arguments, schema=tool.input_schema)
        except jsonschema.ValidationError as exc:
            return {
                "ok": False,
                "non_retryable": True,
                "error": f"Invalid tool input for '{tool_id}': {exc.message}",
            }

        timeout_sec = max(1, min(tool.timeout_seconds or settings.default_tool_timeout_sec, 120))
        try:
            if conn_status == "simulated" or tool.is_simulated or tool.integration_type == "SIMULATED":
                result = await asyncio.wait_for(
                    asyncio.to_thread(run_simulated_tool, tool_id, arguments),
                    timeout=timeout_sec,
                )
            elif tool.integration_type == "BUILTIN":
                result = await asyncio.wait_for(
                    self._execute_builtin(db, user_id=user_id, tool_id=tool_id, arguments=arguments),
                    timeout=timeout_sec,
                )
            elif tool.integration_type == "MCP":
                result = await asyncio.wait_for(
                    self._execute_mcp(conn=conn, arguments=arguments),
                    timeout=timeout_sec,
                )
            else:
                result = await asyncio.wait_for(
                    self._execute_rest(tool_id=tool_id, conn=conn, arguments=arguments),
                    timeout=timeout_sec,
                )
        except asyncio.TimeoutError:
            result = {"ok": False, "error": f"Tool '{tool_id}' timed out after {timeout_sec}s"}
        except PermissionError as exc:
            result = {"ok": False, "non_retryable": True, "error": str(exc)}
        except Exception as exc:
            result = {"ok": False, "error": f"Tool '{tool_id}' failed: {exc}"}

        # Output schema validation: never accept HTTP 200 empty response as valid
        if result.get("ok") and tool.output_schema:
            try:
                jsonschema.validate(instance=result, schema=tool.output_schema)
            except jsonschema.ValidationError as exc:
                result = {
                    "ok": False,
                    "error": f"Tool '{tool_id}' returned invalid output schema: {exc.message}",
                    "raw_result": result,
                }

        db.add(
            ExecutionLog(
                id=gen_id("log"),
                task_id=task_id,
                user_id=user_id,
                stage="TOOL_EXECUTION",
                agent_name="ToolExecutor",
                tool_id=tool_id,
                permission_level=tool.permission_level,
                status="INFO" if result.get("ok") else "WARN",
                message=str(result.get("summary") or result.get("error") or tool_id)[:500],
                details={"simulated": bool(result.get("simulated", False))},
            )
        )
        await db.commit()
        return result

    async def _execute_builtin(
        self,
        db: AsyncSession,
        *,
        user_id: str,
        tool_id: str,
        arguments: Dict[str, Any],
    ) -> Dict[str, Any]:
        if tool_id == "workspace_file_read":
            rel = str(arguments.get("path") or "")
            if arguments.get("list_dir") or not rel:
                files = [
                    p.relative_to(WORKSPACE_SANDBOX_DIR).as_posix()
                    for p in WORKSPACE_SANDBOX_DIR.rglob("*")
                    if p.is_file() and p.name != ".gitkeep"
                ]
                return {
                    "ok": True,
                    "summary": f"Listed {len(files)} file(s) inside approved workspace sandbox.",
                    "files": files[:100],
                }
            safe = resolve_safe_path(rel, WORKSPACE_SANDBOX_DIR)
            if not safe.exists() or not safe.is_file():
                return {"ok": False, "non_retryable": True, "error": f"File '{rel}' not found in workspace sandbox"}
            content = safe.read_text(encoding="utf-8", errors="replace")[:16000]
            return {
                "ok": True,
                "summary": f"Read '{rel}' ({len(content)} chars) from workspace sandbox.",
                "path": rel,
                "content": content,
            }

        if tool_id == "workspace_file_write":
            rel = str(arguments.get("path") or "")
            content = str(arguments.get("content") or "")
            if not rel:
                return {"ok": False, "non_retryable": True, "error": "Target relative path is required"}
            safe = resolve_safe_path(rel, WORKSPACE_SANDBOX_DIR)
            safe.parent.mkdir(parents=True, exist_ok=True)
            safe.write_text(content, encoding="utf-8")
            return {
                "ok": True,
                "summary": f"Wrote {len(content)} chars to approved workspace path '{rel}'.",
                "path": rel,
                "bytes": len(content.encode("utf-8")),
            }

        if tool_id == "memory_lookup":
            from backend.app.db.models import MemoryRecord
            res = await db.execute(
                select(MemoryRecord).where(
                    MemoryRecord.user_id == user_id,
                    MemoryRecord.approved_by_user.is_(True),
                )
            )
            rows = list(res.scalars().all())
            q = str(arguments.get("query") or arguments.get("goal") or "").lower()
            matched = [
                {"id": r.id, "layer": r.layer, "key": r.key, "content": r.content}
                for r in rows
                if not q or any(tok in (r.key + " " + r.content).lower() for tok in q.split()[:5])
            ][:8]
            return {
                "ok": True,
                "summary": f"Retrieved {len(matched)} approved memory record(s).",
                "memories": matched,
            }

        if tool_id in ("file_processor", "knowledge_search", "data_analyzer"):
            # Phase 6 hooks seamlessly when implemented; fallback reads UploadedDocument rows directly
            try:
                if tool_id == "knowledge_search":
                    from backend.app.memory.knowledge import search_knowledge_chunks
                    hits = await search_knowledge_chunks(
                        db,
                        user_id=user_id,
                        query=str(arguments.get("query") or arguments.get("goal") or ""),
                        document_ids=arguments.get("document_ids") or [],
                        top_k=int(arguments.get("top_k") or 5),
                    )
                    return {
                        "ok": True,
                        "summary": f"Knowledge search returned {len(hits)} relevant chunk(s).",
                        "hits": hits,
                    }
            except ImportError:
                pass

            from backend.app.db.models import UploadedDocument
            doc_ids = arguments.get("document_ids") or []
            q = select(UploadedDocument).where(UploadedDocument.user_id == user_id)
            if doc_ids:
                q = q.where(UploadedDocument.id.in_(doc_ids))
            d_res = await db.execute(q)
            docs = list(d_res.scalars().all())
            if not docs:
                return {
                    "ok": False,
                    "non_retryable": True,
                    "error": "No uploaded documents found for analysis. Please upload a file first.",
                }
            if tool_id == "data_analyzer":
                from backend.app.api.datalab import _load_user_dataframe, profile_dataframe
                tabular = [d for d in docs if f".{d.file_type.lower().lstrip('.')}" in (".csv", ".xlsx", ".xls", ".json")]
                if not tabular:
                    return {
                        "ok": False,
                        "non_retryable": True,
                        "error": "Uploaded files are not tabular datasets (.csv, .xlsx, .xls, .json).",
                    }
                profiles = []
                charts = []
                summary_parts = []
                for d in tabular[:3]:
                    df = _load_user_dataframe(d)
                    prof = profile_dataframe(df, d)
                    profiles.append(prof)
                    charts.extend(prof.get("charts") or [])
                    summary_parts.append(
                        f"{d.filename}: {prof['document']['rows']}x{prof['document']['columns']}, "
                        f"quality={prof['quality_score']}/100, missing={prof['missing_values_total']}, "
                        f"duplicates={prof['duplicate_rows']}, anomalies={prof['anomaly_count']}"
                    )
                return {
                    "ok": True,
                    "summary": "Data analysis complete — " + " | ".join(summary_parts),
                    "profiles": profiles,
                    "charts": charts,
                    "hits_count": len(tabular),
                }
            return {
                "ok": True,
                "summary": f"Processed {len(docs)} uploaded document(s): {', '.join(d.filename for d in docs)}.",
                "documents": [
                    {
                        "id": d.id,
                        "filename": d.filename,
                        "file_type": d.file_type,
                        "summary": d.summary,
                        "metadata": d.doc_metadata,
                        "injection_warnings": d.injection_warnings,
                        "excerpt": d.extracted_text[:1200],
                    }
                    for d in docs
                ],
            }

        if tool_id == "postgres_query":
            sql = str(arguments.get("sql") or "").strip().rstrip(";").strip()
            lowered = sql.lower()
            if not re.match(r"^select\b", lowered) or ";" in sql:
                return {
                    "ok": False,
                    "non_retryable": True,
                    "error": "postgres_query only permits a single read-only SELECT statement.",
                }
            if re.search(r"\b(insert|update|delete|drop|alter|create|attach|pragma|truncate|exec|grant|revoke)\b", lowered):
                return {
                    "ok": False,
                    "non_retryable": True,
                    "error": "Mutating or privileged SQL keywords are blocked by security policy.",
                }
            if re.search(r"\b(users|model_configurations|tool_connections)\b", lowered):
                return {
                    "ok": False,
                    "non_retryable": True,
                    "error": "Querying sensitive credential or auth tables is restricted.",
                }
            from sqlalchemy import text
            res = await db.execute(text(sql))
            rows = [dict(r._mapping) for r in res.fetchmany(50)]
            return {
                "ok": True,
                "summary": f"PostgreSQL query returned {len(rows)} row(s).",
                "rows": rows,
            }

        return {"ok": False, "non_retryable": True, "error": f"No builtin handler for '{tool_id}'"}

    async def _execute_rest(
        self,
        *,
        tool_id: str,
        conn: Optional[ToolConnection],
        arguments: Dict[str, Any],
    ) -> Dict[str, Any]:
        # Phase 8 extends this cleanly via backend.app.tools.adapters
        try:
            from backend.app.tools.adapters import dispatch_external_rest
            return await dispatch_external_rest(tool_id=tool_id, conn=conn, arguments=arguments)
        except ImportError:
            pass

        if not conn or not conn.endpoint_url:
            return {
                "ok": False,
                "non_retryable": True,
                "disconnected": True,
                "error": f"REST endpoint not configured for '{tool_id}'.",
            }
        method = str(arguments.get("method") or "GET").upper()
        if method not in ("GET", "POST"):
            return {"ok": False, "non_retryable": True, "error": f"Unsupported HTTP method '{method}'"}
        async with httpx.AsyncClient(timeout=15.0) as client:
            if method == "GET":
                resp = await client.get(conn.endpoint_url, params=arguments.get("params") or {})
            else:
                resp = await client.post(conn.endpoint_url, json=arguments.get("payload") or arguments)
            resp.raise_for_status()
            body = resp.text.strip()
            if not body:
                return {"ok": False, "error": "Endpoint returned HTTP 200 with empty body"}
            try:
                parsed = json.loads(body)
            except Exception:
                parsed = {"raw_text": body[:2000]}
            return {
                "ok": True,
                "summary": f"REST call to {conn.endpoint_url} succeeded ({resp.status_code}).",
                "data": parsed,
            }

    async def _execute_mcp(
        self, *, conn: Optional[ToolConnection], arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        try:
            from backend.app.tools.mcp_client import call_mcp_remote_tool
            return await call_mcp_remote_tool(conn=conn, arguments=arguments)
        except ImportError:
            return {
                "ok": False,
                "non_retryable": True,
                "disconnected": True,
                "error": "MCP client adapter initializes in Phase 8 (or enable Simulated Mode).",
            }


tool_executor = ToolExecutor()
