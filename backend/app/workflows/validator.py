"""Canonical workflow graph validation, topological DAG sorting, and node library catalog."""
from collections import deque
from typing import Any, Dict, List, Set


NODE_PALETTE: List[Dict[str, Any]] = [
    # Triggers
    {"category": "trigger", "node_type": "start", "label": "Start Node", "description": "Explicit entry point for the workflow.", "permission_level": "READ"},
    {"category": "trigger", "node_type": "manual_trigger", "label": "Manual Trigger", "description": "Start workflow on demand.", "permission_level": "READ"},
    {"category": "trigger", "node_type": "user_input", "label": "User Input", "description": "Collect structured parameters before execution.", "permission_level": "READ"},
    {"category": "trigger", "node_type": "schedule_trigger", "label": "Schedule Trigger", "description": "Run automatically on a recurring interval or cron.", "permission_level": "READ"},
    {"category": "trigger", "node_type": "webhook_trigger", "label": "Webhook Trigger", "description": "Trigger via authenticated HTTP webhook.", "permission_level": "READ"},
    # AI
    {"category": "ai", "node_type": "ai_agent", "label": "AI Agent", "description": "Run any of ZENITH AI's 12+ specialized agents.", "permission_level": "READ"},
    {"category": "ai", "node_type": "llm_prompt", "label": "LLM Reasoning", "description": "Execute a structured prompt on configured LLM.", "permission_level": "READ"},
    {"category": "ai", "node_type": "summarizer", "label": "AI Summarizer", "description": "Summarize upstream documents, data, or research.", "permission_level": "READ"},
    # Applications
    {"category": "application", "node_type": "tool_action", "label": "Gmail Draft", "tool_id": "gmail_draft", "description": "Prepare a Gmail draft safely.", "permission_level": "WRITE"},
    {"category": "application", "node_type": "tool_action", "label": "Gmail Send", "tool_id": "gmail_send", "description": "Send email via Gmail (requires approval).", "permission_level": "EXTERNAL_ACTION"},
    {"category": "application", "node_type": "tool_action", "label": "Google Calendar", "tool_id": "google_calendar", "description": "Read or create calendar events.", "permission_level": "EXTERNAL_ACTION"},
    {"category": "application", "node_type": "tool_action", "label": "GitHub", "tool_id": "github_api", "description": "Inspect repositories, issues, and PRs.", "permission_level": "EXTERNAL_ACTION"},
    {"category": "application", "node_type": "tool_action", "label": "Google Flow Video", "tool_id": "google_flow", "description": "Generate AI video via Google Flow / Gemini Omni.", "permission_level": "WRITE"},
    {"category": "application", "node_type": "tool_action", "label": "YouTube Publisher", "tool_id": "youtube_upload", "description": "Publish video to YouTube (requires approval).", "permission_level": "EXTERNAL_ACTION"},
    {"category": "application", "node_type": "tool_action", "label": "YouTube Studio Analytics", "tool_id": "youtube_studio_analytics", "description": "Fetch video metrics and retention charts.", "permission_level": "READ"},
    # Data
    {"category": "data", "node_type": "tool_action", "label": "Web Research", "tool_id": "web_research", "description": "Search web sources and extract citations.", "permission_level": "READ"},
    {"category": "data", "node_type": "tool_action", "label": "Data Analyzer", "tool_id": "data_analyzer", "description": "Analyze CSV/Excel/JSON datasets and produce charts.", "permission_level": "READ"},
    {"category": "data", "node_type": "tool_action", "label": "File Processing", "tool_id": "file_processor", "description": "Process uploaded PDF/DOCX/CSV/XLSX/Image documents.", "permission_level": "READ"},
    {"category": "data", "node_type": "tool_action", "label": "Knowledge Search", "tool_id": "knowledge_search", "description": "Semantic search over indexed documents.", "permission_level": "READ"},
    {"category": "data", "node_type": "tool_action", "label": "PostgreSQL Query", "tool_id": "postgres_query", "description": "Execute read-only SQL SELECT queries.", "permission_level": "READ"},
    {"category": "data", "node_type": "tool_action", "label": "REST API Request", "tool_id": "custom_rest_api", "description": "Invoke an external REST endpoint.", "permission_level": "EXTERNAL_ACTION"},
    {"category": "data", "node_type": "tool_action", "label": "MCP Tool Call", "tool_id": "mcp_gateway", "description": "Invoke a remote Model Context Protocol tool.", "permission_level": "READ"},
    # Logic & Control
    {"category": "logic", "node_type": "condition", "label": "Conditional Branch", "description": "Route workflow to 'true' or 'false' branch.", "permission_level": "READ"},
    {"category": "logic", "node_type": "loop", "label": "Bounded Loop", "description": "Iterate safely (1-10 bounded iterations) over upstream steps.", "permission_level": "READ"},
    {"category": "logic", "node_type": "human_approval", "label": "Human Approval", "description": "Pause execution until user explicitly approves or rejects.", "permission_level": "EXTERNAL_ACTION"},
    {"category": "logic", "node_type": "verification", "label": "Verification", "description": "Independently check upstream outputs & evidence completeness.", "permission_level": "READ"},
    {"category": "logic", "node_type": "filter", "label": "Filter", "description": "Filter upstream items by keyword or rule.", "permission_level": "READ"},
    {"category": "logic", "node_type": "merge", "label": "Merge Branches", "description": "Combine multiple upstream node outputs.", "permission_level": "READ"},
    {"category": "logic", "node_type": "delay", "label": "Delay", "description": "Pause cleanly (bounded) between steps.", "permission_level": "READ"},
    # Output
    {"category": "output", "node_type": "file_generation", "label": "File Generation", "description": "Write formatted output report inside approved workspace sandbox.", "permission_level": "WRITE"},
    {"category": "output", "node_type": "output_report", "label": "Report Output", "description": "Compile structured markdown/data report.", "permission_level": "READ"},
    {"category": "output", "node_type": "output_notification", "label": "Notification Output", "description": "Emit final notification summary.", "permission_level": "READ"},
    {"category": "output", "node_type": "end", "label": "End Node", "description": "Mark explicit terminal completion of workflow branch.", "permission_level": "READ"},
]


def validate_workflow_graph(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    tools_map: Dict[str, Dict[str, Any]] | None = None,
) -> Dict[str, Any]:
    """Validates schema, DAG acyclicity, tool availability, and approval requirements."""
    errors: List[str] = []
    warnings: List[str] = []
    disconnected_tools: List[str] = []
    approval_nodes: List[str] = []
    tools_lookup = tools_map or {}

    if not nodes:
        errors.append("Workflow must contain at least one node.")
        return {
            "valid": False,
            "topological_order": [],
            "errors": errors,
            "warnings": warnings,
            "disconnected_tools": disconnected_tools,
            "approval_nodes": approval_nodes,
        }

    if len(nodes) > 40:
        errors.append("Workflow exceeds maximum limit of 40 nodes.")

    node_by_id: Dict[str, Dict[str, Any]] = {}
    for n in nodes:
        nid = str(n.get("id") or "")
        if not nid:
            errors.append("Every node must have a non-empty id.")
            continue
        if nid in node_by_id:
            errors.append(f"Duplicate node id '{nid}'.")
            continue
        node_by_id[nid] = n

        cfg = n.get("config") or {}
        tool_id = cfg.get("tool_id")
        perm = str(cfg.get("permission_level") or "READ").upper()
        if n.get("node_type") == "human_approval":
            approval_nodes.append(nid)
        if tool_id and tool_id in tools_lookup:
            tmeta = tools_lookup[tool_id]
            tperm = str(tmeta.get("permission_level") or "READ").upper()
            if tperm in ("EXTERNAL_ACTION", "RESTRICTED") or perm in ("EXTERNAL_ACTION", "RESTRICTED"):
                approval_nodes.append(nid)
            if tmeta.get("connection_status") == "disconnected":
                disconnected_tools.append(tool_id)
                warnings.append(
                    f"Node '{n.get('label', nid)}' uses '{tool_id}', which is currently disconnected."
                )
        elif tool_id and tools_lookup:
            warnings.append(f"Node '{n.get('label', nid)}' references unknown tool '{tool_id}'.")
        elif perm in ("EXTERNAL_ACTION", "RESTRICTED"):
            approval_nodes.append(nid)

    in_degree: Dict[str, int] = {nid: 0 for nid in node_by_id}
    adj: Dict[str, List[str]] = {nid: [] for nid in node_by_id}

    for e in edges:
        src = str(e.get("source") or "")
        tgt = str(e.get("target") or "")
        if src not in node_by_id or tgt not in node_by_id:
            errors.append(f"Edge '{e.get('id', '?')}' references missing node '{src}' -> '{tgt}'.")
            continue
        if src == tgt:
            errors.append(f"Self-loop detected on node '{src}'.")
            continue
        adj[src].append(tgt)
        in_degree[tgt] += 1

    # Kahn's topological sort for DAG cycle check
    q = deque([nid for nid, deg in in_degree.items() if deg == 0])
    topo: List[str] = []
    seen: Set[str] = set()
    while q:
        curr = q.popleft()
        topo.append(curr)
        seen.add(curr)
        for nxt in adj[curr]:
            in_degree[nxt] -= 1
            if in_degree[nxt] == 0:
                q.append(nxt)

    if len(topo) != len(node_by_id):
        errors.append("Workflow graph contains a cycle; cycles are not permitted in DAG execution.")

    return {
        "valid": len(errors) == 0,
        "topological_order": topo,
        "errors": errors,
        "warnings": warnings,
        "disconnected_tools": sorted(set(disconnected_tools)),
        "approval_nodes": sorted(set(approval_nodes)),
    }
