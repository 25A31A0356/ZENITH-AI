"""ResearchAgent: retrieves sources, compares evidence, flags unreliable claims, provides citations."""
from typing import Any, Dict, List
from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent


class ResearchAgent(BaseSpecializedAgent):
    name = "ResearchAgent"
    system_role = (
        "You are the ZENITH ResearchAgent. Investigate questions using connected sources, "
        "compare evidence, flag unreliable or simulated claims, and always include citations/links."
    )
    capabilities = ["source_retrieval", "claim_comparison", "citation_tracking", "evidence_synthesis"]
    allowed_tools = ["web_research", "knowledge_search", "memory_lookup"]
    permission_level = "READ"

    async def synthesize(
        self, ctx: AgentStepInput, tool_outputs: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        citations: List[Dict[str, str]] = []
        reliability_notes: List[str] = []

        for out in tool_outputs:
            for item in out.get("results", []) or []:
                citations.append(
                    {
                        "title": str(item.get("title", "Source")),
                        "url": str(item.get("url", "")),
                        "snippet": str(item.get("snippet", ""))[:220],
                        "reliability": str(item.get("reliability", "unverified")),
                    }
                )
            if out.get("simulated"):
                reliability_notes.append(
                    f"Tool '{out.get('tool_id')}' ran in SIMULATED mode; treat findings as demonstration references, not live web facts."
                )

        # Carry forward citations from prior steps when comparing/shortlisting
        for prev in ctx.prior_results.values():
            for c in prev.get("citations", []) or []:
                if c not in citations:
                    citations.append(c)

        base_res = await super().synthesize(ctx, tool_outputs)
        base_res["citations"] = citations
        base_res["reliability_notes"] = reliability_notes
        if citations:
            base_res["evidence"] = list(base_res.get("evidence", [])) + [
                f"Cited {len(citations)} source(s): " + ", ".join(c["url"] or c["title"] for c in citations[:5])
            ]
        return base_res

    def deterministic_fallback(
        self, ctx: AgentStepInput, tool_outputs: List[Dict[str, Any]]
    ) -> str:
        citations = [
            item
            for out in tool_outputs
            for item in (out.get("results", []) or [])
        ]
        if citations:
            bullets = "; ".join(f"{c.get('title')} ({c.get('url')})" for c in citations[:4])
            return f"[ResearchAgent] Compiled {len(citations)} referenced source(s): {bullets}"
        if ctx.prior_results:
            prev_cits = [
                c
                for prev in ctx.prior_results.values()
                for c in (prev.get("citations", []) or [])
            ]
            if prev_cits:
                return (
                    f"[ResearchAgent] Compared {len(prev_cits)} candidate item(s) against eligibility "
                    f"criteria for '{ctx.task.actual_objective or ctx.task.goal}'."
                )
        return f"[ResearchAgent] Scoped research criteria for '{ctx.task.actual_objective or ctx.task.goal}'."
