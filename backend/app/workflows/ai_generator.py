"""AI-to-Workflow Graph Generator and Starter Templates using canonical React Flow schema."""
import json
from typing import Any, Dict, List

from backend.app.ai.provider import llm_gateway
from backend.app.workflows.marketplace import MARKETPLACE_TEMPLATES
from backend.app.workflows.validator import validate_workflow_graph


_BASE_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "tpl_morning_research",
        "name": "Morning AI Research Briefing",
        "description": "Every morning at 8 AM, collect AI research papers, summarize them, identify datasets, build a report, and draft an email.",
        "trigger_type": "schedule",
        "schedule_cron": "0 8 * * *",
        "schedule_interval_minutes": 1440,
        "ai_rationale": "Selected Schedule Trigger -> Web Research -> ResearchAgent -> DataAgent -> Report Output -> Gmail Draft (safe non-sending default).",
        "nodes": [
            {"id": "n1", "category": "trigger", "node_type": "schedule_trigger", "label": "Daily 8:00 AM Trigger", "position": {"x": 60, "y": 140}, "config": {"schedule_cron": "0 8 * * *", "schedule_interval_minutes": 1440}},
            {"id": "n2", "category": "data", "node_type": "tool_action", "label": "Collect AI Research", "position": {"x": 300, "y": 140}, "config": {"tool_id": "web_research", "query": "latest AI research papers and open datasets", "permission_level": "READ"}},
            {"id": "n3", "category": "ai", "node_type": "summarizer", "label": "Summarize Findings", "position": {"x": 540, "y": 60}, "config": {"agent_name": "ResearchAgent", "prompt": "Summarize key papers and flag unreliable claims.", "permission_level": "READ"}},
            {"id": "n4", "category": "ai", "node_type": "ai_agent", "label": "Identify Datasets", "position": {"x": 540, "y": 220}, "config": {"agent_name": "DataAgent", "prompt": "Extract notable public datasets and metrics.", "permission_level": "READ"}},
            {"id": "n5", "category": "output", "node_type": "output_report", "label": "Compile Daily Report", "position": {"x": 790, "y": 140}, "config": {"format": "markdown"}},
            {"id": "n6", "category": "application", "node_type": "tool_action", "label": "Prepare Email Brief", "position": {"x": 1030, "y": 140}, "config": {"tool_id": "gmail_draft", "subject": "Daily AI Research Briefing", "permission_level": "WRITE"}},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
            {"id": "e3", "source": "n2", "target": "n4"},
            {"id": "e4", "source": "n3", "target": "n5"},
            {"id": "e5", "source": "n4", "target": "n5"},
            {"id": "e6", "source": "n5", "target": "n6"},
        ],
    },
    {
        "id": "tpl_content_creator",
        "name": "Content Creator (Flow -> YouTube -> Studio)",
        "description": "Orchestrate ChatGPT Brief -> Google Flow Video -> Approval-Gated YouTube Post -> ChatGPT SEO -> Studio Analytics.",
        "trigger_type": "manual",
        "ai_rationale": "Combines ContentStrategistAgent, Google Flow, YouTube Publisher (approval-gated), and YouTube Studio Analytics.",
        "nodes": [
            {"id": "n1", "category": "trigger", "node_type": "manual_trigger", "label": "Creator Topic Trigger", "position": {"x": 40, "y": 140}, "config": {}},
            {"id": "n2", "category": "ai", "node_type": "ai_agent", "label": "ChatGPT Brief & Prompt", "position": {"x": 270, "y": 140}, "config": {"agent_name": "ContentStrategistAgent", "mode": "brief", "permission_level": "READ"}},
            {"id": "n3", "category": "application", "node_type": "tool_action", "label": "Google Flow Video", "position": {"x": 510, "y": 140}, "config": {"tool_id": "google_flow", "duration": 10, "aspect_ratio": "16:9", "permission_level": "WRITE"}},
            {"id": "n4", "category": "application", "node_type": "tool_action", "label": "YouTube Publish", "position": {"x": 750, "y": 140}, "config": {"tool_id": "youtube_upload", "privacy_status": "unlisted", "permission_level": "EXTERNAL_ACTION"}},
            {"id": "n5", "category": "ai", "node_type": "ai_agent", "label": "ChatGPT SEO Titles", "position": {"x": 990, "y": 140}, "config": {"agent_name": "ContentStrategistAgent", "mode": "metadata", "permission_level": "READ"}},
            {"id": "n6", "category": "application", "node_type": "tool_action", "label": "Studio Analytics", "position": {"x": 1230, "y": 140}, "config": {"tool_id": "youtube_studio_analytics", "permission_level": "READ"}},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
            {"id": "e3", "source": "n3", "target": "n4"},
            {"id": "e4", "source": "n4", "target": "n5"},
            {"id": "e5", "source": "n5", "target": "n6"},
        ],
    },
    {
        "id": "tpl_conditional_triage",
        "name": "Conditional Knowledge & Alert Workflow",
        "category": "Logic",
        "description": "Search knowledge base, evaluate match condition, and route to report or alert.",
        "trigger_type": "manual",
        "ai_rationale": "Demonstrates conditional If/Else routing over retrieved knowledge chunks.",
        "nodes": [
            {"id": "n1", "category": "trigger", "node_type": "manual_trigger", "label": "Manual Input", "position": {"x": 60, "y": 140}, "config": {}},
            {"id": "n2", "category": "data", "node_type": "tool_action", "label": "Search Knowledge Base", "position": {"x": 300, "y": 140}, "config": {"tool_id": "knowledge_search", "query": "architecture metrics", "permission_level": "READ"}},
            {"id": "n3", "category": "logic", "node_type": "condition", "label": "Hits Found?", "position": {"x": 540, "y": 140}, "config": {"field": "hits_count", "operator": "gt", "value": 0}},
            {"id": "n4", "category": "ai", "node_type": "summarizer", "label": "Summarize Evidence", "position": {"x": 800, "y": 50}, "config": {"agent_name": "DocumentAgent", "permission_level": "READ"}},
            {"id": "n5", "category": "output", "node_type": "output_notification", "label": "No Data Notice", "position": {"x": 800, "y": 230}, "config": {"message": "No matching knowledge documents found; upload files first."}},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
            {"id": "e3", "source": "n3", "target": "n4", "sourceHandle": "true", "label": "true"},
            {"id": "e4", "source": "n3", "target": "n5", "sourceHandle": "false", "label": "false"},
        ],
    },
]

STARTER_WORKFLOW_TEMPLATES: List[Dict[str, Any]] = _BASE_TEMPLATES + MARKETPLACE_TEMPLATES


async def generate_workflow_from_prompt(
    *,
    prompt: str,
    llm_config: Dict[str, Any],
    tools_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Transforms natural-language automation goals into a validated canonical workflow graph."""
    clean = prompt.strip()
    lower = clean.lower()

    # Try live LLM graph generation when configured
    if llm_config.get("provider") not in ("local", None) and (
        llm_config.get("api_key") or llm_config.get("provider") == "ollama"
    ):
        tool_list = [
            {"id": tid, "name": m.get("name"), "permission_level": m.get("permission_level"), "status": m.get("connection_status")}
            for tid, m in tools_map.items()
        ]
        sys_prompt = (
            "You are the ZENITH AI Workflow Architect. Convert user automation goals into a valid DAG "
            "using categories (trigger|ai|application|data|logic|output) and registered tool_ids. "
            "Return JSON with: name, description, trigger_type (manual|schedule|webhook), "
            "schedule_cron, ai_rationale, nodes (list of {id, category, node_type, label, position:{x,y}, config}), "
            "edges (list of {id, source, target, sourceHandle, label})."
        )
        usr_prompt = f"Goal: {clean}\nAvailable Tools: {json.dumps(tool_list)}"
        try:
            res = await llm_gateway.complete(
                system_prompt=sys_prompt,
                user_prompt=usr_prompt,
                config=llm_config,
                json_schema={"type": "object"},
                fallback_fn=lambda: "",
            )
            if res.get("live_api") and res.get("text"):
                parsed = json.loads(res["text"])
                nodes = parsed.get("nodes") or []
                edges = parsed.get("edges") or []
                validation = validate_workflow_graph(nodes, edges, tools_map)
                if validation["valid"] and nodes:
                    return {
                        "name": str(parsed.get("name") or clean[:60]),
                        "description": str(parsed.get("description") or clean),
                        "trigger_type": parsed.get("trigger_type") or "manual",
                        "schedule_cron": parsed.get("schedule_cron"),
                        "schedule_interval_minutes": 1440 if parsed.get("trigger_type") == "schedule" else None,
                        "nodes": nodes,
                        "edges": edges,
                        "ai_rationale": str(parsed.get("ai_rationale") or "Generated by live LLM workflow planner."),
                        "validation": validation,
                        "generator_source": f"llm:{res.get('provider_used')}",
                    }
        except Exception:
            pass

    # Deterministic smart workflow graph synthesis
    is_scheduled = any(k in lower for k in ("every morning", "daily", "every day", "schedule", "every hour"))
    trig_type = "schedule" if is_scheduled else ("webhook" if "webhook" in lower else "manual")
    interval_mins = 60 if "every hour" in lower else (1440 if is_scheduled else None)
    cron_expr = "0 * * * *" if "every hour" in lower else ("0 8 * * *" if is_scheduled else None)

    if any(k in lower for k in ("google flow", "youtube", "studio", "ai video", "publish video")):
        tpl = STARTER_WORKFLOW_TEMPLATES[1]
        nodes = [dict(n) for n in tpl["nodes"]]
        edges = [dict(e) for e in tpl["edges"]]
        name = f"Content Automation: {clean[:45]}"
        rationale = tpl["ai_rationale"]
    elif any(k in lower for k in ("research", "paper", "dataset")):
        tpl = STARTER_WORKFLOW_TEMPLATES[0]
        nodes = [dict(n) for n in tpl["nodes"]]
        edges = [dict(e) for e in tpl["edges"]]
        # Update email node to gmail_send if user explicitly asks to send email
        if "email" in lower and ("send" in lower or "email it to me" in lower):
            for n in nodes:
                if n["id"] == "n6":
                    n["label"] = "Email Report (Approval Gate)"
                    n["config"] = {
                        "tool_id": "gmail_send",
                        "subject": "Daily AI Research Briefing",
                        "permission_level": "EXTERNAL_ACTION",
                    }
        name = f"Research Workflow: {clean[:45]}"
        rationale = (
            "Selected Schedule/Manual trigger, Web Research for papers, ResearchAgent to summarize, "
            "DataAgent to identify datasets, Report Output, and Gmail node (approval-gated if sending externally)."
        )
    elif any(k in lower for k in ("calendar", "free time", "deadline", "task list")):
        nodes = [
            {"id": "n1", "category": "trigger", "node_type": "schedule_trigger" if is_scheduled else "manual_trigger", "label": "Schedule Trigger" if is_scheduled else "Manual Trigger", "position": {"x": 60, "y": 140}, "config": {"schedule_cron": cron_expr, "schedule_interval_minutes": interval_mins}},
            {"id": "n2", "category": "application", "node_type": "tool_action", "label": "Check Calendar Availability", "position": {"x": 300, "y": 70}, "config": {"tool_id": "google_calendar", "action": "list_events", "permission_level": "EXTERNAL_ACTION"}},
            {"id": "n3", "category": "data", "node_type": "tool_action", "label": "Scan Email / Memory Deadlines", "position": {"x": 300, "y": 210}, "config": {"tool_id": "memory_lookup", "query": "deadlines tasks", "permission_level": "READ"}},
            {"id": "n4", "category": "ai", "node_type": "ai_agent", "label": "Build Daily Task Plan", "position": {"x": 570, "y": 140}, "config": {"agent_name": "ProductivityAgent", "prompt": clean, "permission_level": "READ"}},
            {"id": "n5", "category": "output", "node_type": "output_notification", "label": "Daily Schedule Summary", "position": {"x": 830, "y": 140}, "config": {"format": "markdown"}},
        ]
        edges = [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n1", "target": "n3"},
            {"id": "e3", "source": "n2", "target": "n4"},
            {"id": "e4", "source": "n3", "target": "n4"},
            {"id": "e5", "source": "n4", "target": "n5"},
        ]
        name = f"Productivity Planner: {clean[:45]}"
        rationale = "Selected Calendar + Memory/Deadlines in parallel -> ProductivityAgent -> Summary Notification."
    elif any(k in lower for k in ("pdf", "docx", "document", "contract", "invoice")) and not any(
        k in lower for k in ("csv", "excel", "spreadsheet", "dataset")
    ):
        nodes = [
            {"id": "n1", "category": "trigger", "node_type": "manual_trigger", "label": "Receive Document", "position": {"x": 50, "y": 140}, "config": {}},
            {"id": "n2", "category": "data", "node_type": "tool_action", "label": "Extract Text, Tables & Security Scan", "position": {"x": 290, "y": 140}, "config": {"tool_id": "file_processor", "goal": clean, "permission_level": "READ"}},
            {"id": "n3", "category": "ai", "node_type": "ai_agent", "label": "Summarize & Extract Evidence", "position": {"x": 550, "y": 140}, "config": {"agent_name": "DocumentAgent", "prompt": clean, "permission_level": "READ"}},
            {"id": "n4", "category": "logic", "node_type": "verification", "label": "Verify Evidence & Claims", "position": {"x": 800, "y": 140}, "config": {}},
            {"id": "n5", "category": "output", "node_type": "file_generation", "label": "Save Document Report", "position": {"x": 1040, "y": 140}, "config": {"filename": "document_analysis_report.md", "format": "markdown"}},
            {"id": "n6", "category": "output", "node_type": "end", "label": "End Workflow", "position": {"x": 1270, "y": 140}, "config": {}},
        ]
        edges = [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
            {"id": "e3", "source": "n3", "target": "n4"},
            {"id": "e4", "source": "n4", "target": "n5"},
            {"id": "e5", "source": "n5", "target": "n6"},
        ]
        name = f"Document Workflow: {clean[:42]}"
        rationale = "Selected File Processor (with injection scan) -> DocumentAgent synthesis -> Verification -> Saved Report -> End."
    elif any(k in lower for k in ("csv", "excel", "dataset", "analyze", "graph", "chart", "duplicate", "clean")):
        nodes = [
            {"id": "n1", "category": "trigger", "node_type": "manual_trigger", "label": "Receive Dataset", "position": {"x": 40, "y": 140}, "config": {}},
            {"id": "n2", "category": "data", "node_type": "tool_action", "label": "Validate, Clean & Profile", "position": {"x": 270, "y": 140}, "config": {"tool_id": "data_analyzer", "goal": clean, "permission_level": "READ"}},
            {"id": "n3", "category": "ai", "node_type": "ai_agent", "label": "Detect Anomalies & Trends", "position": {"x": 510, "y": 80}, "config": {"agent_name": "DataAgent", "prompt": clean, "permission_level": "READ"}},
            {"id": "n4", "category": "ai", "node_type": "ai_agent", "label": "Compile Analytical Report", "position": {"x": 510, "y": 210}, "config": {"agent_name": "DocumentAgent", "prompt": clean, "permission_level": "READ"}},
            {"id": "n5", "category": "logic", "node_type": "verification", "label": "Verify Calculations", "position": {"x": 760, "y": 140}, "config": {}},
            {"id": "n6", "category": "output", "node_type": "file_generation", "label": "Generate Report File", "position": {"x": 1000, "y": 140}, "config": {"filename": "analytics_report.md", "format": "markdown"}},
            {"id": "n7", "category": "output", "node_type": "end", "label": "End Workflow", "position": {"x": 1240, "y": 140}, "config": {}},
        ]
        edges = [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
            {"id": "e3", "source": "n3", "target": "n4"},
            {"id": "e4", "source": "n4", "target": "n5"},
            {"id": "e5", "source": "n5", "target": "n6"},
            {"id": "e6", "source": "n6", "target": "n7"},
        ]
        name = f"Data Pipeline: {clean[:45]}"
        rationale = "Selected Receive Dataset -> Clean & Profile (Data Analyzer) -> DataAgent -> DocumentAgent Report -> Verification Gate -> File Output -> End."
    else:
        nodes = [
            {"id": "n1", "category": "trigger", "node_type": "schedule_trigger" if is_scheduled else "manual_trigger", "label": "Start Trigger", "position": {"x": 80, "y": 140}, "config": {"schedule_cron": cron_expr, "schedule_interval_minutes": interval_mins}},
            {"id": "n2", "category": "ai", "node_type": "ai_agent", "label": "Execute Goal Agent", "position": {"x": 350, "y": 140}, "config": {"agent_name": "ResearchAgent" if "find" in lower else "GeneralAssistant", "prompt": clean, "permission_level": "READ"}},
            {"id": "n3", "category": "output", "node_type": "output_report", "label": "Final Workflow Output", "position": {"x": 630, "y": 140}, "config": {"format": "markdown"}},
        ]
        edges = [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ]
        name = f"AI Workflow: {clean[:45]}"
        rationale = "Constructed modular trigger -> AI execution -> structured output report."

    validation = validate_workflow_graph(nodes, edges, tools_map)
    return {
        "name": name,
        "description": clean,
        "trigger_type": trig_type,
        "schedule_cron": cron_expr,
        "schedule_interval_minutes": interval_mins,
        "nodes": nodes,
        "edges": edges,
        "ai_rationale": rationale,
        "validation": validation,
        "generator_source": "deterministic",
    }
