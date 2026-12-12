"""Additional specialized agents: Planning, Vision, WorkflowAutomation, Security, KnowledgeManagement."""
import os
from pathlib import Path
from typing import Any, Dict, List

import pymupdf
from sqlalchemy import select

from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent
from backend.app.config import UPLOADS_DIR
from backend.app.core.security import (
    contains_secret_like_content,
    resolve_safe_path,
    scan_prompt_injection,
)
from backend.app.db.models import ExecutionLog, PermissionPolicy, UploadedDocument, Workflow, gen_id
from backend.app.db.session import AsyncSessionLocal
from backend.app.memory.knowledge import search_knowledge_chunks
from backend.app.memory.manager import memory_manager
from backend.app.workflows.ai_generator import generate_workflow_from_prompt


class PlanningAgent(BaseSpecializedAgent):
    name = "PlanningAgent"
    system_role = (
        "You are the ZENITH PlanningAgent. Decompose complex multi-domain goals into "
        "dependency-ordered milestones, agent assignments, and verifiable deliverables."
    )
    capabilities = [
        "goal_decomposition",
        "dependency_analysis",
        "workstream_assignment",
        "risk_identification",
    ]
    allowed_tools = ["memory_lookup"]
    permission_level = "READ"

    def deterministic_fallback(
        self, ctx: AgentStepInput, tool_outputs: List[Dict[str, Any]]
    ) -> str:
        plan_lines = []
        for item in (ctx.task.plan_summary or [])[:6]:
            plan_lines.append(
                f"Step {item.get('step_order')}: [{item.get('selected_agent')}] {item.get('description')}"
            )
        overview = "\n".join(f"- {ln}" for ln in plan_lines) or "- Single cohesive execution stage"
        return (
            f"[PlanningAgent] Structured workstream plan for '{ctx.task.actual_objective or ctx.task.goal}':\n"
            f"{overview}"
        )


class VisionAgent(BaseSpecializedAgent):
    name = "VisionAgent"
    system_role = (
        "You are the ZENITH VisionAgent. Inspect uploaded images and visual documents, report real image "
        "dimensions/metadata, run multimodal analysis when configured, and state limitations honestly."
    )
    capabilities = [
        "image_inspection",
        "visual_metadata_extraction",
        "scanned_pdf_detection",
        "multimodal_analysis",
    ]
    allowed_tools = ["file_processor"]
    permission_level = "READ"

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        inspected: List[Dict[str, Any]] = []
        image_paths: List[Path] = []

        if ctx.document_ids:
            async with AsyncSessionLocal() as db:
                res = await db.execute(
                    select(UploadedDocument).where(
                        UploadedDocument.user_id == ctx.task.user_id,
                        UploadedDocument.id.in_(ctx.document_ids),
                    )
                )
                for doc in res.scalars().all():
                    ext = f".{doc.file_type.lower().lstrip('.')}"
                    path = resolve_safe_path(doc.storage_path, UPLOADS_DIR)
                    if ext in (".png", ".jpg", ".jpeg", ".webp") and path.exists():
                        pix = pymupdf.Pixmap(path.read_bytes())
                        inspected.append(
                            {
                                "document_id": doc.id,
                                "filename": doc.filename,
                                "format": ext.lstrip(".").upper(),
                                "width": int(pix.width),
                                "height": int(pix.height),
                                "file_size_bytes": doc.file_size,
                            }
                        )
                        image_paths.append(path)
                    elif ext == ".pdf" and path.exists():
                        meta = doc.doc_metadata or {}
                        inspected.append(
                            {
                                "document_id": doc.id,
                                "filename": doc.filename,
                                "format": "PDF",
                                "page_count": meta.get("page_count", 0),
                                "scanned_image_pages": meta.get("scanned_image_pages", []),
                                "ocr_needed": bool(meta.get("ocr_needed")),
                            }
                        )

        vision_note = ""
        if image_paths and ctx.llm_config.get("provider") == "gemini" and ctx.llm_config.get("api_key"):
            try:
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=ctx.llm_config["api_key"])
                img_path = image_paths[0]
                mime = f"image/{'jpeg' if img_path.suffix.lower() in ('.jpg', '.jpeg') else img_path.suffix.lower().lstrip('.')}"
                resp = client.models.generate_content(
                    model=ctx.llm_config.get("model_name") or "gemini-2.5-flash",
                    contents=[
                        types.Part.from_bytes(data=img_path.read_bytes(), mime_type=mime),
                        f"Analyze this image concisely for the goal: {ctx.task.goal}",
                    ],
                )
                vision_note = (resp.text or "").strip()
            except Exception as exc:
                vision_note = f"Gemini multimodal call failed: {exc}"

        if not inspected:
            return {
                "ok": True,
                "agent": self.name,
                "inspected": [],
                "summary": (
                    "[VisionAgent] No image files (.png, .jpg, .webp) or scanned PDFs were attached. "
                    "Attach an image in Knowledge Base / Document Intelligence to inspect dimensions and run vision analysis."
                ),
                "evidence": ["Inspected task attachments: 0 visual files attached"],
            }

        lines = []
        for item in inspected:
            if "width" in item:
                lines.append(
                    f"- **{item['filename']}**: {item['format']} ({item['width']}x{item['height']} px, {item['file_size_bytes']} bytes)"
                )
            else:
                lines.append(
                    f"- **{item['filename']}**: PDF ({item.get('page_count', 0)} pages, scanned image pages: {item.get('scanned_image_pages') or 'none'})"
                )
        if vision_note:
            lines.append(f"\n**Multimodal Analysis:**\n{vision_note}")
        else:
            lines.append(
                "\nNote: Configure `GEMINI_API_KEY` in Model Settings for semantic object/scene understanding beyond structural inspection."
            )

        return {
            "ok": True,
            "agent": self.name,
            "inspected": inspected,
            "summary": "[VisionAgent] Inspected visual attachment(s):\n" + "\n".join(lines),
            "evidence": [f"Inspected {len(inspected)} visual file(s)"],
        }


class WorkflowAutomationAgent(BaseSpecializedAgent):
    name = "WorkflowAutomationAgent"
    system_role = (
        "You are the ZENITH WorkflowAutomationAgent. Convert automation goals into validated "
        "node-and-edge workflows ready for Workflow Studio execution."
    )
    capabilities = [
        "workflow_graph_synthesis",
        "dag_validation",
        "trigger_configuration",
        "template_matching",
    ]
    allowed_tools = ["web_research", "gmail_draft", "google_calendar"]
    permission_level = "READ"

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        generated = await generate_workflow_from_prompt(
            prompt=ctx.task.goal,
            llm_config=ctx.llm_config,
            tools_map=ctx.tools_map,
        )
        nodes = generated.get("nodes") or []
        edges = generated.get("edges") or []
        val = generated.get("validation") or {}

        saved_wf_id = None
        if val.get("valid") and nodes:
            async with AsyncSessionLocal() as db:
                wf = Workflow(
                    id=gen_id("wf"),
                    user_id=ctx.task.user_id,
                    name=str(generated.get("name") or "AI Generated Workflow")[:160],
                    description=str(generated.get("description") or ctx.task.goal)[:500],
                    trigger_type=str(generated.get("trigger_type") or "manual"),
                    schedule_cron=generated.get("schedule_cron"),
                    schedule_interval_minutes=generated.get("schedule_interval_minutes"),
                    is_active=True,
                    nodes=nodes,
                    edges=edges,
                    ai_rationale=str(generated.get("ai_rationale") or ""),
                    created_by_mode="ai",
                )
                db.add(wf)
                await db.commit()
                saved_wf_id = wf.id

        node_preview = " -> ".join(str(n.get("label") or n.get("id")) for n in nodes)
        return {
            "ok": True,
            "agent": self.name,
            "workflow_id": saved_wf_id,
            "workflow_graph": {
                "id": saved_wf_id,
                "name": generated.get("name"),
                "trigger_type": generated.get("trigger_type"),
                "nodes": nodes,
                "edges": edges,
                "validation": val,
            },
            "summary": (
                f"[WorkflowAutomationAgent] Created & saved workflow **'{generated.get('name')}'**"
                + (f" (`{saved_wf_id}`)" if saved_wf_id else "")
                + f" ({len(nodes)} nodes, {len(edges)} edges, trigger={generated.get('trigger_type')}, "
                + f"DAG valid={val.get('valid')}).\n**Flow:** {node_preview}\n**Rationale:** {generated.get('ai_rationale')}"
            ),
            "evidence": [
                f"Validated {len(nodes)}-node DAG ({generated.get('generator_source')})",
                f"Persisted workflow ID: {saved_wf_id}" if saved_wf_id else "Validation preview only",
            ],
        }


class SecurityAgent(BaseSpecializedAgent):
    name = "SecurityAgent"
    system_role = (
        "You are the ZENITH SecurityAgent (ZENITH Guard). Scan inputs and documents for prompt injections, "
        "exposed secrets, unsafe external URLs, and least-privilege compliance."
    )
    capabilities = [
        "prompt_injection_scan",
        "secret_exposure_scan",
        "policy_audit",
        "ssrf_url_audit",
    ]
    allowed_tools = ["workspace_file_read"]
    permission_level = "READ"

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        goal_inj = scan_prompt_injection(ctx.task.goal)
        goal_secret = contains_secret_like_content(ctx.task.goal)

        doc_warnings = 0
        async with AsyncSessionLocal() as db:
            pol_res = await db.execute(select(PermissionPolicy))
            policies = {p.level: bool(p.requires_approval) for p in pol_res.scalars().all()}
            if ctx.document_ids:
                d_res = await db.execute(
                    select(UploadedDocument).where(
                        UploadedDocument.user_id == ctx.task.user_id,
                        UploadedDocument.id.in_(ctx.document_ids),
                    )
                )
                for d in d_res.scalars().all():
                    doc_warnings += len(d.injection_warnings or [])

        findings = [
            f"- Prompt-injection patterns in request: {len(goal_inj)}",
            f"- Secret-like pattern in request: {'DETECTED' if goal_secret else 'none'}",
            f"- Document injection alerts across attached files: {doc_warnings}",
            f"- Policy gates: EXTERNAL_ACTION approval={policies.get('EXTERNAL_ACTION', True)}, RESTRICTED approval={policies.get('RESTRICTED', True)}",
        ]
        risk_flag = bool(goal_inj or goal_secret or doc_warnings)
        return {
            "ok": True,
            "agent": self.name,
            "risk_detected": risk_flag,
            "findings": {
                "goal_injections": len(goal_inj),
                "goal_secret": goal_secret,
                "doc_warnings": doc_warnings,
                "policies": policies,
            },
            "summary": (
                "[SecurityAgent] ZENITH Guard audit complete "
                + ("(WARNING: risk patterns detected):\n" if risk_flag else "(passed cleanly):\n")
                + "\n".join(findings)
            ),
            "evidence": ["Completed ZENITH Guard policy & payload scan"],
        }


class KnowledgeManagementAgent(BaseSpecializedAgent):
    name = "KnowledgeManagementAgent"
    system_role = (
        "You are the ZENITH KnowledgeManagementAgent. Retrieve relevant knowledge chunks and approved "
        "user/project/workflow memories, organize findings, and protect secret hygiene."
    )
    capabilities = [
        "semantic_retrieval",
        "memory_curation",
        "project_context_linking",
        "retention_awareness",
    ]
    allowed_tools = ["memory_lookup", "knowledge_search"]
    permission_level = "READ"

    async def run(self, ctx: AgentStepInput) -> Dict[str, Any]:
        async with AsyncSessionLocal() as db:
            memories = await memory_manager.list_memories(
                db,
                user_id=ctx.task.user_id,
                query=ctx.task.goal,
                approved_only=True,
            )
            hits = await search_knowledge_chunks(
                db,
                user_id=ctx.task.user_id,
                query=ctx.task.goal,
                document_ids=ctx.document_ids or None,
                top_k=5,
            )
        lines: List[str] = []
        if memories:
            lines.append(
                "**Approved Memories:** "
                + "; ".join(f"[{m.get('scope', 'user')}/{m['layer']}] {m['key']}" for m in memories[:5])
            )
        if hits:
            lines.append(
                "**Top Knowledge Chunks:**\n"
                + "\n".join(f"- [{h['filename']} · score={h['score']}] {h['content'][:180]}" for h in hits[:4])
            )
        if not lines:
            lines.append("No matching memories or indexed document chunks found yet for this query.")

        return {
            "ok": True,
            "agent": self.name,
            "memories_count": len(memories),
            "hits_count": len(hits),
            "summary": "[KnowledgeManagementAgent]\n" + "\n".join(lines),
            "evidence": [f"Searched {len(memories)} memories & {len(hits)} document chunks"],
        }
