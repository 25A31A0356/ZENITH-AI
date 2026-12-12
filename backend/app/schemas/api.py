"""Request and response Pydantic schemas for ZENITH AI."""
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------- Auth ----------

class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=4, max_length=255)
    full_name: str = Field(..., min_length=2, max_length=150)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool


# ---------- Chat & Orchestrator ----------

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=8000)
    conversation_id: Optional[str] = None
    provider: Optional[str] = None
    model_name: Optional[str] = None
    run_as_agent: bool = False
    background: bool = False
    document_ids: List[str] = Field(default_factory=list)


class AgentPlanRequest(BaseModel):
    goal: str = Field(..., min_length=2, max_length=8000)
    document_ids: List[str] = Field(default_factory=list)
    execution_mode: str = Field(default="adaptive", pattern="^(adaptive|sequential|parallel)$")
    provider: Optional[str] = None
    model_name: Optional[str] = None


class AgentRunRequest(BaseModel):
    goal: str = Field(..., min_length=2, max_length=8000)
    conversation_id: Optional[str] = None
    document_ids: List[str] = Field(default_factory=list)
    execution_mode: str = Field(default="adaptive", pattern="^(adaptive|sequential|parallel)$")
    provider: Optional[str] = None
    model_name: Optional[str] = None
    execute_immediately: bool = True
    plan_override: Optional[List[Dict[str, Any]]] = None
    timeout_seconds: int = Field(default=120, ge=5, le=600)
    background: bool = False


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    decision_note: str = ""
    approval_id: Optional[str] = None


# ---------- Tools ----------

class ToolRegisterRequest(BaseModel):
    id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=5, max_length=2000)
    integration_type: str = Field(default="REST", pattern="^(BUILTIN|REST|MCP|SIMULATED)$")
    input_schema: Dict[str, Any] = Field(default_factory=dict)
    output_schema: Dict[str, Any] = Field(default_factory=dict)
    auth_requirements: List[str] = Field(default_factory=list)
    permission_level: str = Field(default="READ", pattern="^(READ|WRITE|EXTERNAL_ACTION|RESTRICTED)$")
    timeout_seconds: int = Field(default=15, ge=1, le=120)
    endpoint_url: Optional[str] = None


class ToolConnectRequest(BaseModel):
    tool_id: str
    endpoint_url: Optional[str] = None
    config_meta: Dict[str, Any] = Field(default_factory=dict)
    use_simulated: bool = False


# ---------- Memory & Knowledge ----------

class MemoryCreateRequest(BaseModel):
    layer: str = Field(default="long_term", pattern="^(short_term|long_term|knowledge)$")
    scope: str = Field(default="user", pattern="^(user|project|workflow)$")
    project_name: Optional[str] = Field(default=None, max_length=120)
    key: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=1, max_length=8000)
    source: str = "user"
    approved_by_user: bool = True
    retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    tags: List[str] = Field(default_factory=list)


class MemoryUpdateRequest(BaseModel):
    key: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, min_length=1, max_length=8000)
    scope: Optional[str] = Field(default=None, pattern="^(user|project|workflow)$")
    project_name: Optional[str] = Field(default=None, max_length=120)
    approved_by_user: Optional[bool] = None
    retention_days: Optional[int] = Field(default=None, ge=1, le=3650)
    tags: Optional[List[str]] = None


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    document_ids: List[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)


# ---------- Models & Permissions ----------

class ModelConfigUpdateRequest(BaseModel):
    provider: str
    model_name: str
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2048, ge=128, le=32768)
    activate: bool = True


class PermissionPolicyUpdateRequest(BaseModel):
    auto_allow: Optional[bool] = None
    requires_approval: Optional[bool] = None


# ---------- Visual Workflows ----------

class WorkflowNodeSchema(BaseModel):
    id: str = Field(..., min_length=1, max_length=64)
    category: str = Field(..., pattern="^(trigger|ai|application|data|logic|output)$")
    node_type: str = Field(..., min_length=1, max_length=64)
    label: str = Field(..., min_length=1, max_length=140)
    position: Dict[str, float] = Field(default_factory=lambda: {"x": 100.0, "y": 100.0})
    config: Dict[str, Any] = Field(default_factory=dict)


class WorkflowEdgeSchema(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    source: str = Field(..., min_length=1, max_length=64)
    target: str = Field(..., min_length=1, max_length=64)
    sourceHandle: Optional[str] = None
    label: Optional[str] = None


class WorkflowCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    trigger_type: str = Field(default="manual", pattern="^(manual|schedule|webhook)$")
    schedule_cron: Optional[str] = None
    schedule_interval_minutes: Optional[int] = Field(default=None, ge=1, le=10080)
    is_active: bool = True
    nodes: List[WorkflowNodeSchema] = Field(default_factory=list)
    edges: List[WorkflowEdgeSchema] = Field(default_factory=list)
    ai_rationale: str = ""
    created_by_mode: str = Field(default="builder", pattern="^(builder|ai|template)$")


class WorkflowUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    trigger_type: Optional[str] = Field(default=None, pattern="^(manual|schedule|webhook)$")
    schedule_cron: Optional[str] = None
    schedule_interval_minutes: Optional[int] = Field(default=None, ge=1, le=10080)
    is_active: Optional[bool] = None
    nodes: Optional[List[WorkflowNodeSchema]] = None
    edges: Optional[List[WorkflowEdgeSchema]] = None
    ai_rationale: Optional[str] = None


class WorkflowGenerateRequest(BaseModel):
    prompt: str = Field(..., min_length=4, max_length=6000)
    save_workflow: bool = False
    name: Optional[str] = None


class WorkflowRunRequest(BaseModel):
    initial_input: Dict[str, Any] = Field(default_factory=dict)
    background: bool = False


class WorkflowApprovalRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    decision_note: str = ""
