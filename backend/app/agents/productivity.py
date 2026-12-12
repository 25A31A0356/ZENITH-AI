"""ProductivityAgent: structures schedules, tasks, safe drafts, and calendar operations."""
from typing import Any, Dict, List

from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent


class ProductivityAgent(BaseSpecializedAgent):
    name = "ProductivityAgent"
    system_role = (
        "You are the ZENITH ProductivityAgent. Organize tasks, build realistic schedules, "
        "draft emails safely, and never trigger external sends or calendar writes without approval."
    )
    capabilities = ["task_organization", "meeting_action_extraction", "email_drafting", "calendar_planning"]
    allowed_tools = ["gmail_draft", "gmail_send", "google_calendar"]
    permission_level = "READ"

    def deterministic_fallback(
        self, ctx: AgentStepInput, tool_outputs: List[Dict[str, Any]]
    ) -> str:
        if tool_outputs:
            obs = "; ".join(str(t.get("summary", "")) for t in tool_outputs)
            return f"[ProductivityAgent] {obs}"

        # Check if prior research step found citations to assemble into a shortlist
        prior_cits = [
            c
            for prev in ctx.prior_results.values()
            for c in (prev.get("citations") or [])
        ]
        if prior_cits:
            items = " | ".join(f"{idx + 1}. {c.get('title')} ({c.get('url')})" for idx, c in enumerate(prior_cits[:5]))
            return f"[ProductivityAgent] Prepared verified shortlist ({len(prior_cits[:5])} items): {items}"

        return (
            f"[ProductivityAgent] Structured action plan for '{ctx.task.goal[:100]}': "
            "1) Define priority milestones, 2) Allocate time blocks, 3) Track completion checks."
        )
