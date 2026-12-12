"""EducationAgent: structured explanations, worked exercises, and tailored study plans."""
import re
from typing import Any, Dict, List

from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent


class EducationAgent(BaseSpecializedAgent):
    name = "EducationAgent"
    system_role = (
        "You are the ZENITH EducationAgent. Explain academic concepts clearly, solve exercises "
        "step-by-step, build structured learning plans, and ground guidance in uploaded study material."
    )
    capabilities = ["concept_explanation", "study_plan_generation", "exercise_solving"]
    allowed_tools = ["knowledge_search", "memory_lookup"]
    permission_level = "READ"

    def deterministic_fallback(
        self, ctx: AgentStepInput, tool_outputs: List[Dict[str, Any]]
    ) -> str:
        goal = ctx.task.goal.strip()
        lower = goal.lower()

        if "study plan" in lower or "learn" in lower or "curriculum" in lower:
            topic = (
                re.sub(
                    r"(?i)^(create|build|make|prepare)\s+(a\s+)?(structured\s+|short\s+)?(study\s+plan|learning\s+plan)\s+(for\s+|to\s+learn\s+)?",
                    "",
                    goal,
                ).strip()
                or goal
            )
            return (
                f"### 4-Week Study Plan: {topic}\n"
                "- **Week 1 — Core Foundations**: Key definitions, intuition, and basic syntax/notation.\n"
                "- **Week 2 — Guided Practice**: Worked examples and 10-15 progressive exercises.\n"
                "- **Week 3 — Applied Mini-Project**: Build an end-to-end project applying core concepts.\n"
                "- **Week 4 — Testing & Review**: Timed self-quiz, edge cases, and weak-area revision."
            )

        if tool_outputs:
            hits = [h for out in tool_outputs for h in (out.get("hits") or [])]
            if hits:
                return (
                    "**Study Material Explanation:**\n"
                    + "\n".join(f"- [{h['filename']}] {h['content'][:260]}" for h in hits[:3])
                )

        if "vector database" in lower:
            return (
                "**How Vector Databases Work:**\n"
                "1. **Embeddings**: Text/images are converted into numeric vectors capturing meaning.\n"
                "2. **Indexing**: Vectors are indexed (e.g., HNSW/IVFFlat in `pgvector`) for fast lookup.\n"
                "3. **Similarity Search**: Queries are embedded and compared via cosine similarity to retrieve the closest matches."
            )

        if "binary search" in lower:
            return (
                "**Binary Search:**\n"
                "- Repeatedly halves a sorted array by comparing the target to the middle element.\n"
                "- **Time Complexity**: O(log n) worst/average, O(1) best; **Space**: O(1) iterative."
            )

        return (
            f"**Concept Guide — {goal[:100]}**\n"
            "1. **Core Intuition**: Break the problem into inputs, rules, and expected outputs.\n"
            "2. **Step-by-Step Method**: Solve a small concrete case first, then generalize.\n"
            "3. **Verification**: Check boundary cases and validate against known examples."
        )
