"""Input understanding, intent classification, and structured DAG task planning."""
from dataclasses import dataclass, field
import json
import re
from typing import Any, Dict, List, Optional, Set

from backend.app.ai.prompts import INTENT_AND_PLAN_SYSTEM_PROMPT
from backend.app.ai.provider import llm_gateway


MAX_PLAN_STEPS = 10

VALID_AGENTS = {
    "PlanningAgent",
    "ResearchAgent",
    "CodingAgent",
    "EducationAgent",
    "DataAgent",
    "DocumentAgent",
    "ProductivityAgent",
    "VisionAgent",
    "WorkflowAutomationAgent",
    "SecurityAgent",
    "KnowledgeManagementAgent",
    "VerificationAgent",
    "ContentStrategistAgent",
    "GoogleFlowAgent",
    "YouTubePublisherAgent",
    "YouTubeStudioAgent",
    "GeneralAssistant",
}

PERMISSION_ORDER = {"READ": 0, "WRITE": 1, "EXTERNAL_ACTION": 2, "RESTRICTED": 3}


@dataclass
class PlannedStepSpec:
    step_order: int
    description: str
    selected_agent: str
    selected_tools: List[str] = field(default_factory=list)
    dependencies: List[int] = field(default_factory=list)
    permission_level: str = "READ"
    parallel_safe: bool = False
    condition: Optional[Dict[str, Any]] = None
    input_params: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "step_order": self.step_order,
            "description": self.description,
            "selected_agent": self.selected_agent,
            "selected_tools": list(self.selected_tools),
            "dependencies": list(self.dependencies),
            "permission_level": self.permission_level,
            "parallel_safe": self.parallel_safe,
            "condition": self.condition,
            "input_params": dict(self.input_params),
        }


@dataclass
class PlanBundle:
    actual_objective: str
    intent_category: str
    complexity: str  # simple | multi_step
    needs_clarification: bool
    clarification_questions: List[str]
    selected_agents: List[str]
    steps: List[PlannedStepSpec]
    planner_source: str = "deterministic"
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "actual_objective": self.actual_objective,
            "intent_category": self.intent_category,
            "complexity": self.complexity,
            "needs_clarification": self.needs_clarification,
            "clarification_questions": list(self.clarification_questions),
            "selected_agents": list(self.selected_agents),
            "steps": [s.to_dict() for s in self.steps],
            "planner_source": self.planner_source,
            "warnings": list(self.warnings),
        }


def analyze_input_understanding(
    goal: str,
    document_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Extracts user's actual objective and identifies missing required information."""
    clean = " ".join(goal.strip().split())
    lower = clean.lower()
    doc_ids = document_ids or []
    questions: List[str] = []

    tokens = re.findall(r"[A-Za-z0-9_]+", lower)
    vague_phrases = {
        "help",
        "help me",
        "do it",
        "fix it",
        "run",
        "start",
        "analyze",
        "check this",
        "make something",
    }
    if lower in vague_phrases or len(tokens) < 2:
        questions.append(
            "Could you clarify the specific goal, target inputs, and expected deliverable?"
        )

    mentions_uploaded_doc = any(
        k in lower
        for k in ("uploaded file", "uploaded document", "attached file", "this pdf", "this csv", "this excel", "this docx")
    )
    if mentions_uploaded_doc and not doc_ids:
        questions.append(
            "You referenced an uploaded document, but no file is attached to this request. Please upload or select a document ID."
        )

    if any(k in lower for k in ("send email", "email to", "send an email")) and "@" not in clean:
        questions.append(
            "Who is the recipient email address and what key message points should be included?"
        )

    actual_objective = clean
    if len(clean) > 220:
        actual_objective = clean[:217].rstrip() + "..."

    return {
        "actual_objective": actual_objective,
        "needs_clarification": len(questions) > 0,
        "clarification_questions": questions,
    }


def classify_intent(
    goal: str,
    document_ids: Optional[List[str]] = None,
    document_types: Optional[List[str]] = None,
) -> Dict[str, str]:
    """Classifies primary domain and whether multi-step specialized orchestration is required."""
    lower = goal.lower()
    has_docs = bool(document_ids)
    ext_set = {str(t).lower().lstrip(".") for t in (document_types or []) if t}

    scores: Dict[str, int] = {
        "content_creator": 0,
        "research": 0,
        "coding": 0,
        "education": 0,
        "data": 0,
        "document": 0,
        "productivity": 0,
        "vision": 0,
        "workflow_automation": 0,
        "security": 0,
        "knowledge": 0,
    }

    keyword_map = {
        "content_creator": [
            "google flow", "flow agent", "youtube", "youtube studio", "google studio",
            "ai video", "ai-generated video", "generate video", "create video",
            "content creator", "publish video", "post video", "video analytics",
        ],
        "research": [
            "research", "internship", "shortlist", "compare", "sources", "citations",
            "web", "find information", "latest", "trends", "market", "benchmark",
        ],
        "coding": [
            "code", "python", "typescript", "react", "bug", "debug", "refactor",
            "test", "pytest", "function", "api", "github", "repository", "script",
        ],
        "education": [
            "explain", "teach", "learn", "study plan", "study", "curriculum", "exercise",
            "homework", "concept", "tutorial", "quiz", "syllabus", "derive", "4-week", "project plan",
        ],
        "data": [
            "csv", "excel", "xlsx", "dataset", "statistics", "mean", "median",
            "chart", "plot", "trend", "correlation", "analytics", "calculate", "json data",
            "manufacturing", "anomaly", "profile data",
        ],
        "document": [
            "pdf", "docx", "document", "summarize", "extract", "contract",
            "report", "clause", "reading", "evidence",
        ],
        "productivity": [
            "schedule", "calendar", "meeting", "email", "gmail", "draft email",
            "todo", "task list", "prioritize", "agenda", "reminder", "plan my",
        ],
        "vision": [
            "image", "screenshot", "photo", "picture", "png", "jpg", "webp",
            "vision", "ocr", "visual inspection", "diagram",
        ],
        "workflow_automation": [
            "build workflow", "create workflow", "workflow graph", "automation pipeline",
            "cron", "webhook trigger", "workflow node", "automate ", "reusable template", "save workflow",
        ],
        "security": [
            "security audit", "security guard", "security check", "prompt injection",
            "ignore previous", "secret scan", "ssrf", "rbac",
            "vulnerability", "zenith guard", "permission audit", "injection",
        ],
        "knowledge": [
            "knowledge base", "knowledge memory", "organize memory", "recall memory",
            "saved notes", "project memory",
        ],
    }

    for domain, kws in keyword_map.items():
        for kw in kws:
            if kw in lower:
                scores[domain] += 1

    # Explicit natural-language workflow creation requests ("Create a workflow that...", "Generate a workflow...")
    if re.search(r"\b(create|build|design|generate|make|convert)\b.{0,28}\bworkflow\b", lower):
        scores["workflow_automation"] += 6

    # Attached media modality boosts (never override explicit document or workflow requests)
    if ext_set & {"png", "jpg", "jpeg", "webp"}:
        scores["vision"] += 5
    elif ext_set & {"csv", "xlsx", "xls"} and scores["document"] == 0:
        scores["data"] += 2
    elif ext_set & {"pdf", "docx"} and scores["data"] == 0:
        scores["document"] += 2

    if has_docs and scores["data"] == 0 and scores["vision"] == 0 and scores["workflow_automation"] == 0:
        scores["document"] += 2

    best_domain = max(scores, key=lambda k: scores[k])
    if scores[best_domain] == 0:
        best_domain = "general"

    multi_signals = [
        " and ", " then ", "shortlist", "compare", "report", "study plan",
        "create ", "write ", "analyze", "verify", "draft ", "schedule",
        "step", "workflow", "research", "execute",
    ]
    is_multi = (
        len(goal.split()) >= 8
        or any(sig in lower for sig in multi_signals)
        or has_docs
        or sum(1 for v in scores.values() if v > 0) >= 2
    )
    return {
        "intent_category": best_domain,
        "complexity": "multi_step" if is_multi else "simple",
    }


def _highest_permission(tools: List[str], available_tools: Dict[str, Dict[str, Any]]) -> str:
    level = "READ"
    for tid in tools:
        meta = available_tools.get(tid)
        if not meta:
            continue
        t_level = str(meta.get("permission_level", "READ")).upper()
        if PERMISSION_ORDER.get(t_level, 0) > PERMISSION_ORDER.get(level, 0):
            level = t_level
    return level


def validate_and_normalize_steps(
    raw_steps: List[Dict[str, Any]],
    available_tools: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[PlannedStepSpec]:
    """Validates step ordering, removes dependency cycles, bounds steps, and clamps permissions."""
    tools_map = available_tools or {}
    bounded = raw_steps[:MAX_PLAN_STEPS]
    normalized: List[PlannedStepSpec] = []

    for idx, item in enumerate(bounded, start=1):
        agent = str(item.get("selected_agent") or "GeneralAssistant")
        if agent not in VALID_AGENTS:
            agent = "GeneralAssistant"

        selected_tools = [
            str(t) for t in (item.get("selected_tools") or [])
            if not tools_map or str(t) in tools_map
        ]
        # Never lower permission below the highest selected tool's required level
        declared_perm = str(item.get("permission_level") or "READ").upper()
        if declared_perm not in PERMISSION_ORDER:
            declared_perm = "READ"
        tool_perm = _highest_permission(selected_tools, tools_map)
        final_perm = (
            tool_perm
            if PERMISSION_ORDER[tool_perm] > PERMISSION_ORDER[declared_perm]
            else declared_perm
        )

        raw_deps = item.get("dependencies") or []
        clean_deps = []
        for d in raw_deps:
            try:
                di = int(d)
                # Strict DAG guarantee: dependencies may only reference earlier steps (< idx)
                if 1 <= di < idx and di not in clean_deps:
                    clean_deps.append(di)
            except (TypeError, ValueError):
                continue

        normalized.append(
            PlannedStepSpec(
                step_order=idx,
                description=str(item.get("description") or f"Execute step {idx}").strip(),
                selected_agent=agent,
                selected_tools=selected_tools,
                dependencies=clean_deps,
                permission_level=final_perm,
                parallel_safe=bool(item.get("parallel_safe", False)),
                condition=item.get("condition") if isinstance(item.get("condition"), dict) else None,
                input_params=item.get("input_params") if isinstance(item.get("input_params"), dict) else {},
            )
        )

    return normalized


class TaskPlanner:
    """Produces structured, dependency-aware execution plans with LLM or deterministic logic."""

    async def build_plan(
        self,
        *,
        goal: str,
        document_ids: Optional[List[str]] = None,
        document_types: Optional[List[str]] = None,
        execution_mode: str = "adaptive",
        llm_config: Optional[Dict[str, Any]] = None,
        available_tools: Optional[Dict[str, Dict[str, Any]]] = None,
        context_summary: str = "",
        plan_override: Optional[List[Dict[str, Any]]] = None,
    ) -> PlanBundle:
        understanding = analyze_input_understanding(goal, document_ids)
        intent = classify_intent(goal, document_ids, document_types=document_types)
        tools_map = available_tools or {}

        if plan_override:
            steps = validate_and_normalize_steps(plan_override, tools_map)
            agents = list(dict.fromkeys(s.selected_agent for s in steps))
            return PlanBundle(
                actual_objective=understanding["actual_objective"],
                intent_category=intent["intent_category"],
                complexity="multi_step" if len(steps) > 1 else "simple",
                needs_clarification=understanding["needs_clarification"],
                clarification_questions=understanding["clarification_questions"],
                selected_agents=agents,
                steps=steps,
                planner_source="user_override",
            )

        # Try LLM structured planner if a live provider config with credentials/endpoint is active
        if llm_config and llm_config.get("provider") not in (None, "local"):
            has_creds = bool(llm_config.get("api_key")) or llm_config.get("provider") == "ollama"
            if has_creds:
                llm_plan = await self._try_llm_plan(
                    goal=goal,
                    understanding=understanding,
                    intent=intent,
                    execution_mode=execution_mode,
                    llm_config=llm_config,
                    tools_map=tools_map,
                    context_summary=context_summary,
                )
                if llm_plan is not None:
                    return llm_plan

        steps = self._build_deterministic_plan(
            goal=goal,
            intent_category=intent["intent_category"],
            complexity=intent["complexity"],
            document_ids=document_ids or [],
            execution_mode=execution_mode,
            tools_map=tools_map,
        )
        steps = validate_and_normalize_steps([s.to_dict() for s in steps], tools_map)
        agents = list(dict.fromkeys(s.selected_agent for s in steps))
        return PlanBundle(
            actual_objective=understanding["actual_objective"],
            intent_category=intent["intent_category"],
            complexity=intent["complexity"],
            needs_clarification=understanding["needs_clarification"],
            clarification_questions=understanding["clarification_questions"],
            selected_agents=agents,
            steps=steps,
            planner_source="deterministic",
        )

    async def _try_llm_plan(
        self,
        *,
        goal: str,
        understanding: Dict[str, Any],
        intent: Dict[str, str],
        execution_mode: str,
        llm_config: Dict[str, Any],
        tools_map: Dict[str, Dict[str, Any]],
        context_summary: str,
    ) -> Optional[PlanBundle]:
        tool_catalog_brief = [
            {
                "id": tid,
                "name": meta.get("name"),
                "description": meta.get("description"),
                "permission_level": meta.get("permission_level"),
                "status": meta.get("connection_status", "unknown"),
            }
            for tid, meta in tools_map.items()
        ]
        prompt = (
            f"User Goal: {goal}\n"
            f"Suggested Intent: {intent['intent_category']} ({intent['complexity']})\n"
            f"Execution Mode: {execution_mode}\n"
            f"Context Summary: {context_summary[:1200] or 'None'}\n"
            f"Registered Tools: {json.dumps(tool_catalog_brief)}\n\n"
            "Return JSON with keys: actual_objective, intent_category, needs_clarification (bool), "
            "clarification_questions (list[str]), steps (list of objects with step_order, description, "
            "selected_agent, selected_tools, dependencies (list of earlier step_order ints), "
            "permission_level (READ|WRITE|EXTERNAL_ACTION|RESTRICTED), parallel_safe (bool))."
        )
        schema = {
            "type": "object",
            "properties": {
                "actual_objective": {"type": "string"},
                "intent_category": {"type": "string"},
                "needs_clarification": {"type": "boolean"},
                "clarification_questions": {"type": "array", "items": {"type": "string"}},
                "steps": {"type": "array"},
            },
            "required": ["actual_objective", "steps"],
        }
        try:
            res = await llm_gateway.complete(
                system_prompt=INTENT_AND_PLAN_SYSTEM_PROMPT,
                user_prompt=prompt,
                config=llm_config,
                json_schema=schema,
                fallback_fn=lambda: "",
            )
            if not res.get("live_api") or not res.get("text"):
                return None
            parsed = json.loads(res["text"])
            raw_steps = parsed.get("steps") or []
            if not raw_steps:
                return None
            steps = validate_and_normalize_steps(raw_steps, tools_map)
            agents = list(dict.fromkeys(s.selected_agent for s in steps))
            return PlanBundle(
                actual_objective=str(parsed.get("actual_objective") or understanding["actual_objective"]),
                intent_category=str(parsed.get("intent_category") or intent["intent_category"]),
                complexity="multi_step" if len(steps) > 1 else "simple",
                needs_clarification=bool(parsed.get("needs_clarification", understanding["needs_clarification"])),
                clarification_questions=list(
                    parsed.get("clarification_questions") or understanding["clarification_questions"]
                ),
                selected_agents=agents,
                steps=steps,
                planner_source=f"llm:{res.get('provider_used')}",
            )
        except Exception:
            return None

    def _build_deterministic_plan(
        self,
        *,
        goal: str,
        intent_category: str,
        complexity: str,
        document_ids: List[str],
        execution_mode: str,
        tools_map: Dict[str, Dict[str, Any]],
    ) -> List[PlannedStepSpec]:
        lower = goal.lower()
        parallel_ok = execution_mode in ("adaptive", "parallel")

        # Simple request: keep modular & lean (do NOT spin up unnecessary specialized agents)
        if complexity == "simple" and not document_ids:
            agent_map = {
                "education": "EducationAgent",
                "coding": "CodingAgent",
                "data": "DataAgent",
                "research": "ResearchAgent",
                "document": "DocumentAgent",
                "productivity": "ProductivityAgent",
                "vision": "VisionAgent",
                "workflow_automation": "WorkflowAutomationAgent",
                "security": "SecurityAgent",
                "knowledge": "KnowledgeManagementAgent",
                "general": "GeneralAssistant",
            }
            chosen = agent_map.get(intent_category, "GeneralAssistant")
            return [
                PlannedStepSpec(
                    step_order=1,
                    description=f"Respond directly to user goal: {goal[:120]}",
                    selected_agent=chosen,
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    parallel_safe=False,
                    input_params={"goal": goal},
                ),
            ]

        steps: List[PlannedStepSpec] = []

        # Domain-specific structured multi-step workflows
        if intent_category == "content_creator":
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Instruct ChatGPT Content Strategist to define video concept, script, and Google Flow visual prompt",
                    selected_agent="ContentStrategistAgent",
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"goal": goal, "mode": "brief"},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Command Google Flow Agent to generate AI video from ChatGPT prompt and return video to Orchestrator",
                    selected_agent="GoogleFlowAgent",
                    selected_tools=["google_flow"] if "google_flow" in tools_map else [],
                    dependencies=[1],
                    permission_level="WRITE",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=3,
                    description="Command YouTube Agent to post the generated video (requires user approval)",
                    selected_agent="YouTubePublisherAgent",
                    selected_tools=["youtube_upload"] if "youtube_upload" in tools_map else [],
                    dependencies=[2],
                    permission_level="EXTERNAL_ACTION",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=4,
                    description="Instruct ChatGPT Metadata Agent to craft best YouTube titles, SEO description, and tags for the video",
                    selected_agent="ContentStrategistAgent",
                    selected_tools=[],
                    dependencies=[3],
                    permission_level="READ",
                    input_params={"goal": goal, "mode": "metadata"},
                ),
                PlannedStepSpec(
                    step_order=5,
                    description="Retrieve Google / YouTube Studio video analytics and verify applied metadata",
                    selected_agent="YouTubeStudioAgent",
                    selected_tools=["youtube_studio_analytics"] if "youtube_studio_analytics" in tools_map else [],
                    dependencies=[3, 4],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=6,
                    description="Verify video generation, YouTube post, titles/description, and Studio analytics completeness",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[5],
                    permission_level="READ",
                    input_params={"verify_target_step": 5},
                ),
            ]
        elif "internship" in lower and ("shortlist" in lower or "research" in lower):
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Understand educational background, skills, and internship eligibility criteria from user context",
                    selected_agent="EducationAgent",
                    selected_tools=["memory_lookup"] if "memory_lookup" in tools_map else [],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Search connected web research sources for relevant internship opportunities",
                    selected_agent="ResearchAgent",
                    selected_tools=["web_research"] if "web_research" in tools_map else [],
                    dependencies=[1],
                    permission_level="READ",
                    parallel_safe=parallel_ok,
                    input_params={"query": goal},
                ),
                PlannedStepSpec(
                    step_order=3,
                    description="Extract and compare requirements, deadlines, and eligibility criteria",
                    selected_agent="ResearchAgent",
                    selected_tools=[],
                    dependencies=[1, 2],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=4,
                    description="Independently verify source links, eligibility match, and shortlist accuracy",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[3],
                    permission_level="READ",
                    input_params={"verify_target_step": 3},
                ),
                PlannedStepSpec(
                    step_order=5,
                    description="Prepare ranked internship shortlist with citations and remaining gaps",
                    selected_agent="ProductivityAgent",
                    selected_tools=[],
                    dependencies=[4],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
            ]
        elif intent_category == "research":
            needs_web = any(
                k in lower
                for k in (
                    "research", "search", "web", "find ", "internship",
                    "latest", "sources", "citations", "market", "opportunities",
                )
            )
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Clarify research scope, criteria, and relevant prior knowledge",
                    selected_agent="ResearchAgent",
                    selected_tools=["memory_lookup"] if "memory_lookup" in tools_map else [],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description=(
                        "Query web research adapter and knowledge sources for evidence"
                        if needs_web
                        else "Analyze and compare options using available internal knowledge"
                    ),
                    selected_agent="ResearchAgent",
                    selected_tools=(
                        ["web_research"] if (needs_web and "web_research" in tools_map) else []
                    ),
                    dependencies=[1],
                    permission_level="READ",
                    parallel_safe=parallel_ok,
                    input_params={"query": goal},
                ),
                PlannedStepSpec(
                    step_order=3,
                    description="Compare findings, flag unreliable claims, and verify source citations",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[2],
                    permission_level="READ",
                    input_params={"verify_target_step": 2},
                ),
            ]
        elif intent_category == "coding":
            needs_write = any(k in lower for k in ("create ", "write ", "implement", "edit ", "fix ", "refactor", "patch"))
            needs_github = "github" in lower or "pull request" in lower or "issue" in lower
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Inspect approved workspace files and understand programming requirements",
                    selected_agent="CodingAgent",
                    selected_tools=["workspace_file_read"] if "workspace_file_read" in tools_map else [],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
            ]
            if needs_write:
                steps.append(
                    PlannedStepSpec(
                        step_order=2,
                        description="Generate and apply proposed code changes inside approved workspace sandbox",
                        selected_agent="CodingAgent",
                        selected_tools=["workspace_file_write"] if "workspace_file_write" in tools_map else [],
                        dependencies=[1],
                        permission_level="WRITE",
                        input_params={"goal": goal},
                    )
                )
            if needs_github and "github_api" in tools_map:
                steps.append(
                    PlannedStepSpec(
                        step_order=len(steps) + 1,
                        description="Perform approved GitHub operation via GitHub adapter",
                        selected_agent="CodingAgent",
                        selected_tools=["github_api"],
                        dependencies=[len(steps)],
                        permission_level="EXTERNAL_ACTION",
                        input_params={"goal": goal},
                    )
                )
            steps.append(
                PlannedStepSpec(
                    step_order=len(steps) + 1,
                    description="Run verification checks and review implementation quality and test evidence",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[len(steps)],
                    permission_level="READ",
                    input_params={"goal": goal},
                )
            )
        elif intent_category == "data":
            wants_collab_report = any(k in lower for k in ("report", "manufacturing", "summary", "executive"))
            if wants_collab_report:
                steps = [
                    PlannedStepSpec(
                        step_order=1,
                        description="Decompose dataset analysis objectives, KPIs, and verification checks",
                        selected_agent="PlanningAgent",
                        selected_tools=[],
                        dependencies=[],
                        permission_level="READ",
                        input_params={"goal": goal},
                    ),
                    PlannedStepSpec(
                        step_order=2,
                        description="Analyze structured dataset, summary statistics, and anomaly/chart metrics",
                        selected_agent="DataAgent",
                        selected_tools=["data_analyzer"] if "data_analyzer" in tools_map else [],
                        dependencies=[1],
                        permission_level="READ",
                        parallel_safe=parallel_ok,
                        input_params={"document_ids": document_ids, "goal": goal},
                    ),
                    PlannedStepSpec(
                        step_order=3,
                        description="Synthesize structured findings report from dataset analytics",
                        selected_agent="DocumentAgent",
                        selected_tools=[],
                        dependencies=[2],
                        permission_level="READ",
                        input_params={"document_ids": document_ids, "goal": goal},
                    ),
                    PlannedStepSpec(
                        step_order=4,
                        description="Verify numerical accuracy, evidence links, and multi-agent consensus",
                        selected_agent="VerificationAgent",
                        selected_tools=[],
                        dependencies=[2, 3],
                        permission_level="READ",
                        input_params={"verify_target_step": 3},
                    ),
                ]
            else:
                steps = [
                    PlannedStepSpec(
                        step_order=1,
                        description="Load structured dataset (CSV/Excel/JSON) and inspect schema and data quality",
                        selected_agent="DataAgent",
                        selected_tools=["file_processor"] if "file_processor" in tools_map else [],
                        dependencies=[],
                        permission_level="READ",
                        input_params={"document_ids": document_ids, "goal": goal},
                    ),
                    PlannedStepSpec(
                        step_order=2,
                        description="Compute summary statistics, trends, and structured chart datasets",
                        selected_agent="DataAgent",
                        selected_tools=["data_analyzer"] if "data_analyzer" in tools_map else [],
                        dependencies=[1],
                        permission_level="READ",
                        input_params={"document_ids": document_ids, "goal": goal},
                    ),
                    PlannedStepSpec(
                        step_order=3,
                        description="Validate computed calculations and inspect analytical report completeness",
                        selected_agent="VerificationAgent",
                        selected_tools=[],
                        dependencies=[2],
                        permission_level="READ",
                        input_params={"verify_target_step": 2},
                    ),
                ]
        elif intent_category == "vision":
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Inspect attached visual assets or scanned PDFs via VisionAgent",
                    selected_agent="VisionAgent",
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"document_ids": document_ids, "goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Verify visual inspection evidence and limitations",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[1],
                    permission_level="READ",
                    input_params={"verify_target_step": 1},
                ),
            ]
        elif intent_category == "workflow_automation":
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Synthesize, validate, and save executable workflow DAG from user goal",
                    selected_agent="WorkflowAutomationAgent",
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"goal": goal, "document_ids": document_ids},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Verify workflow DAG structure, tools, and approval gates",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[1],
                    permission_level="READ",
                    input_params={"verify_target_step": 1},
                ),
            ]
        elif intent_category == "security":
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Run ZENITH Guard scan for prompt injections, secrets, and policy posture",
                    selected_agent="SecurityAgent",
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"document_ids": document_ids, "goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Verify security findings and policy status",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[1],
                    permission_level="READ",
                    input_params={"verify_target_step": 1},
                ),
            ]
        elif intent_category == "knowledge":
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Retrieve and organize user/project/workflow knowledge memories",
                    selected_agent="KnowledgeManagementAgent",
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"document_ids": document_ids, "goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Verify retrieved knowledge evidence",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[1],
                    permission_level="READ",
                    input_params={"verify_target_step": 1},
                ),
            ]
        elif intent_category == "document" or document_ids:
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Read uploaded document(s) and check for prompt-injection payloads",
                    selected_agent="DocumentAgent",
                    selected_tools=["file_processor"] if "file_processor" in tools_map else [],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"document_ids": document_ids, "goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Extract structured key facts, summary, and evidence citations",
                    selected_agent="DocumentAgent",
                    selected_tools=["knowledge_search"] if "knowledge_search" in tools_map else [],
                    dependencies=[1],
                    permission_level="READ",
                    input_params={"document_ids": document_ids, "goal": goal},
                ),
                PlannedStepSpec(
                    step_order=3,
                    description="Verify conclusions against retrieved document evidence",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[2],
                    permission_level="READ",
                    input_params={"verify_target_step": 2},
                ),
            ]
        elif intent_category == "education":
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Assess learner objective, prerequisites, and uploaded study material if any",
                    selected_agent="EducationAgent",
                    selected_tools=["knowledge_search"] if (document_ids and "knowledge_search" in tools_map) else [],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"document_ids": document_ids, "goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Create structured explanation, worked examples, and learning plan",
                    selected_agent="EducationAgent",
                    selected_tools=[],
                    dependencies=[1],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=3,
                    description="Verify accuracy and pedagogical completeness of exercises and explanations",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[2],
                    permission_level="READ",
                    input_params={"verify_target_step": 2},
                ),
            ]
        elif intent_category == "productivity":
            wants_email_send = any(k in lower for k in ("send email", "send an email", "send message"))
            wants_email_draft = "email" in lower or "gmail" in lower
            wants_calendar = any(k in lower for k in ("calendar", "schedule meeting", "book meeting", "event"))
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Structure action items, priorities, and constraints from user goal",
                    selected_agent="ProductivityAgent",
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"goal": goal},
                )
            ]
            if wants_email_draft:
                perm = "EXTERNAL_ACTION" if wants_email_send else "READ"
                tools = ["gmail_send"] if (wants_email_send and "gmail_send" in tools_map) else (
                    ["gmail_draft"] if "gmail_draft" in tools_map else []
                )
                steps.append(
                    PlannedStepSpec(
                        step_order=len(steps) + 1,
                        description=(
                            "Send email via Gmail (requires explicit user confirmation)"
                            if wants_email_send
                            else "Draft email content safely without sending externally"
                        ),
                        selected_agent="ProductivityAgent",
                        selected_tools=tools,
                        dependencies=[1],
                        permission_level=perm,
                        parallel_safe=parallel_ok and not wants_email_send,
                        input_params={"goal": goal, "send": wants_email_send},
                    )
                )
            if wants_calendar:
                tools = ["google_calendar"] if "google_calendar" in tools_map else []
                steps.append(
                    PlannedStepSpec(
                        step_order=len(steps) + 1,
                        description="Prepare or schedule calendar event via Google Calendar adapter",
                        selected_agent="ProductivityAgent",
                        selected_tools=tools,
                        dependencies=[1],
                        permission_level="EXTERNAL_ACTION" if tools else "READ",
                        parallel_safe=parallel_ok,
                        input_params={"goal": goal},
                    )
                )
            steps.append(
                PlannedStepSpec(
                    step_order=len(steps) + 1,
                    description="Verify task plan completeness and confirm no unauthorized external actions occurred",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[s.step_order for s in steps],
                    permission_level="READ",
                    input_params={"goal": goal},
                )
            )
        else:
            steps = [
                PlannedStepSpec(
                    step_order=1,
                    description="Analyze goal requirements and retrieve applicable context",
                    selected_agent="GeneralAssistant",
                    selected_tools=[],
                    dependencies=[],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
                PlannedStepSpec(
                    step_order=2,
                    description="Synthesize structured solution and verify key claims",
                    selected_agent="VerificationAgent",
                    selected_tools=[],
                    dependencies=[1],
                    permission_level="READ",
                    input_params={"goal": goal},
                ),
            ]

        return steps
