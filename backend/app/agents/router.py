"""AgentRouter: dispatches planned steps cleanly across all 12+ modular specialized agents."""
from typing import Any, Dict, List

from backend.app.agents.base import AgentStepInput, BaseSpecializedAgent
from backend.app.agents.coding import CodingAgent
from backend.app.agents.content_creator import (
    ContentStrategistAgent,
    GoogleFlowAgent,
    YouTubePublisherAgent,
    YouTubeStudioAgent,
)
from backend.app.agents.data import DataAgent
from backend.app.agents.document import DocumentAgent
from backend.app.agents.education import EducationAgent
from backend.app.agents.productivity import ProductivityAgent
from backend.app.agents.research import ResearchAgent
from backend.app.agents.specialists import (
    KnowledgeManagementAgent,
    PlanningAgent,
    SecurityAgent,
    VisionAgent,
    WorkflowAutomationAgent,
)
from backend.app.agents.verification import VerificationAgent
from backend.app.db.models import AgentTask, TaskStep


class AgentRouter:
    """Uniform dispatch table mapping agent names to modular agent instances."""

    def __init__(self) -> None:
        self._agents: Dict[str, BaseSpecializedAgent] = {
            "PlanningAgent": PlanningAgent(),
            "ResearchAgent": ResearchAgent(),
            "DataAgent": DataAgent(),
            "DocumentAgent": DocumentAgent(),
            "CodingAgent": CodingAgent(),
            "EducationAgent": EducationAgent(),
            "ProductivityAgent": ProductivityAgent(),
            "VisionAgent": VisionAgent(),
            "WorkflowAutomationAgent": WorkflowAutomationAgent(),
            "SecurityAgent": SecurityAgent(),
            "KnowledgeManagementAgent": KnowledgeManagementAgent(),
            "VerificationAgent": VerificationAgent(),
            "ContentStrategistAgent": ContentStrategistAgent(),
            "GoogleFlowAgent": GoogleFlowAgent(),
            "YouTubePublisherAgent": YouTubePublisherAgent(),
            "YouTubeStudioAgent": YouTubeStudioAgent(),
            "GeneralAssistant": BaseSpecializedAgent(),
        }

    async def execute_step(
        self,
        *,
        task: AgentTask,
        step: TaskStep,
        spec: Dict[str, Any],
        prior_results: Dict[int, Any],
        tools_map: Dict[str, Any],
        llm_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        agent = self._agents.get(step.selected_agent) or self._agents["GeneralAssistant"]
        doc_ids = list((task.context_snapshot or {}).get("document_ids") or [])
        ctx = AgentStepInput(
            task=task,
            step=step,
            spec=spec,
            prior_results=prior_results,
            tools_map=tools_map,
            llm_config=llm_config,
            document_ids=doc_ids,
        )
        return await agent.run(ctx)

    def list_agent_specs(self) -> List[Dict[str, Any]]:
        return [agent.get_spec() for agent in self._agents.values()]


agent_router = AgentRouter()
