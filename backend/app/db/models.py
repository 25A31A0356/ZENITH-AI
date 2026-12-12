"""Async SQLAlchemy ORM models covering all 13+ ZENITH AI entities."""
from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def compute_duration_ms(start, end) -> int | None:
    if not start or not end:
        return None
    s = start.replace(tzinfo=timezone.utc) if getattr(start, "tzinfo", None) is None else start
    e = end.replace(tzinfo=timezone.utc) if getattr(end, "tzinfo", None) is None else end
    return max(0, int((e - s).total_seconds() * 1000))


def gen_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("usr"))
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(50), default="user", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    tasks = relationship("AgentTask", back_populates="user", cascade="all, delete-orphan")
    memories = relationship("MemoryRecord", back_populates="user", cascade="all, delete-orphan")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("conv"))
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), default="New Conversation", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="conversations")
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("msg"))
    conversation_id = Column(String(64), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False)  # user | assistant | system
    content = Column(Text, nullable=False)
    task_id = Column(String(64), ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True)
    meta = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    conversation = relationship("Conversation", back_populates="messages")


class AgentTask(Base):
    __tablename__ = "agent_tasks"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("task"))
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(String(64), ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True)
    goal = Column(Text, nullable=False)
    actual_objective = Column(Text, default="", nullable=False)
    intent_category = Column(String(64), default="general", nullable=False)
    status = Column(String(32), default="PENDING", nullable=False, index=True)
    provider = Column(String(64), default="local", nullable=False)
    model_name = Column(String(128), default="zenith-deterministic-v1", nullable=False)
    execution_mode = Column(String(32), default="adaptive", nullable=False)
    selected_agents = Column(JSON, default=list, nullable=False)
    plan_summary = Column(JSON, default=list, nullable=False)
    context_snapshot = Column(JSON, default=dict, nullable=False)
    final_response = Column(Text, nullable=True)
    verification_report = Column(JSON, default=dict, nullable=False)
    collaboration_trace = Column(JSON, default=list, nullable=False)
    incomplete_items = Column(JSON, default=list, nullable=False)
    error_message = Column(Text, nullable=True)
    timeout_seconds = Column(Integer, default=120, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="tasks")
    steps = relationship("TaskStep", back_populates="task", cascade="all, delete-orphan")
    logs = relationship("ExecutionLog", back_populates="task", cascade="all, delete-orphan")
    approvals = relationship("ApprovalRequest", back_populates="task", cascade="all, delete-orphan")


class TaskStep(Base):
    __tablename__ = "task_steps"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("step"))
    task_id = Column(String(64), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    step_order = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    dependencies = Column(JSON, default=list, nullable=False)
    selected_agent = Column(String(64), nullable=False)
    selected_tools = Column(JSON, default=list, nullable=False)
    permission_level = Column(String(32), default="READ", nullable=False)
    status = Column(String(32), default="PENDING", nullable=False)
    result = Column(JSON, default=dict, nullable=False)
    verification_status = Column(String(32), default="UNVERIFIED", nullable=False)
    retries = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    task = relationship("AgentTask", back_populates="steps")


class ToolRegistry(Base):
    __tablename__ = "tool_registry"

    id = Column(String(64), primary_key=True)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=False)
    integration_type = Column(String(32), default="BUILTIN", nullable=False)  # BUILTIN | REST | MCP | SIMULATED
    input_schema = Column(JSON, default=dict, nullable=False)
    output_schema = Column(JSON, default=dict, nullable=False)
    auth_requirements = Column(JSON, default=list, nullable=False)
    permission_level = Column(String(32), default="READ", nullable=False)
    timeout_seconds = Column(Integer, default=15, nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    is_simulated = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class ToolConnection(Base):
    __tablename__ = "tool_connections"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("conn"))
    tool_id = Column(String(64), ForeignKey("tool_registry.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    adapter_name = Column(String(100), nullable=False)
    status = Column(String(32), default="disconnected", nullable=False)  # connected | disconnected | simulated | error
    endpoint_url = Column(String(500), nullable=True)
    config_meta = Column(JSON, default=dict, nullable=False)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    last_error = Column(Text, nullable=True)


class MemoryRecord(Base):
    __tablename__ = "memory_records"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("mem"))
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    layer = Column(String(32), nullable=False, index=True)  # short_term | long_term | knowledge
    scope = Column(String(32), default="user", nullable=False, index=True)  # user | project | workflow
    project_name = Column(String(120), nullable=True)
    key = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    source = Column(String(255), default="user", nullable=False)
    approved_by_user = Column(Boolean, default=True, nullable=False)
    retention_days = Column(Integer, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    tags = Column(JSON, default=list, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="memories")


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("doc"))
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    file_type = Column(String(32), nullable=False)
    file_size = Column(Integer, nullable=False)
    storage_path = Column(String(500), nullable=False)
    extracted_text = Column(Text, default="", nullable=False)
    summary = Column(Text, default="", nullable=False)
    doc_metadata = Column(JSON, default=dict, nullable=False)
    injection_warnings = Column(JSON, default=list, nullable=False)
    uploaded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    chunks = relationship("KnowledgeChunk", back_populates="document", cascade="all, delete-orphan")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("chk"))
    document_id = Column(String(64), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    content = Column(Text, nullable=False)
    embedding_vector = Column(JSON, default=list, nullable=False)
    token_count = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    document = relationship("UploadedDocument", back_populates="chunks")


class ExecutionLog(Base):
    __tablename__ = "execution_logs"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("log"))
    task_id = Column(String(64), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    stage = Column(String(64), nullable=False)
    agent_name = Column(String(100), nullable=False)
    tool_id = Column(String(64), nullable=True)
    permission_level = Column(String(32), default="READ", nullable=False)
    status = Column(String(32), nullable=False)
    message = Column(Text, nullable=False)
    details = Column(JSON, default=dict, nullable=False)
    timestamp = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    task = relationship("AgentTask", back_populates="logs")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("apr"))
    task_id = Column(String(64), ForeignKey("agent_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    step_id = Column(String(64), nullable=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    tool_id = Column(String(64), nullable=False)
    permission_level = Column(String(32), nullable=False)  # EXTERNAL_ACTION | RESTRICTED
    action_summary = Column(Text, nullable=False)
    proposed_payload = Column(JSON, default=dict, nullable=False)
    status = Column(String(32), default="PENDING", nullable=False, index=True)  # PENDING | APPROVED | REJECTED
    decision_note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)

    task = relationship("AgentTask", back_populates="approvals")


class ModelConfiguration(Base):
    __tablename__ = "model_configurations"

    id = Column(String(64), primary_key=True)
    provider = Column(String(64), unique=True, nullable=False)
    display_name = Column(String(120), nullable=False)
    model_name = Column(String(128), nullable=False)
    base_url = Column(String(300), nullable=True)
    api_key_encrypted = Column(Text, nullable=True)
    supports_tool_calling = Column(Boolean, default=True, nullable=False)
    supports_structured_output = Column(Boolean, default=True, nullable=False)
    is_active = Column(Boolean, default=False, nullable=False)
    temperature = Column(Float, default=0.1, nullable=False)
    max_tokens = Column(Integer, default=2048, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class PermissionPolicy(Base):
    __tablename__ = "permission_policies"

    level = Column(String(32), primary_key=True)  # READ | WRITE | EXTERNAL_ACTION | RESTRICTED
    auto_allow = Column(Boolean, default=False, nullable=False)
    requires_approval = Column(Boolean, default=True, nullable=False)
    description = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Workflow(Base):
    __tablename__ = "workflows"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("wf"))
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    description = Column(Text, default="", nullable=False)
    trigger_type = Column(String(32), default="manual", nullable=False)  # manual | schedule | webhook
    schedule_cron = Column(String(120), nullable=True)
    schedule_interval_minutes = Column(Integer, nullable=True)
    webhook_token = Column(String(128), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    is_template = Column(Boolean, default=False, nullable=False)
    nodes = Column(JSON, default=list, nullable=False)
    edges = Column(JSON, default=list, nullable=False)
    ai_rationale = Column(Text, default="", nullable=False)
    created_by_mode = Column(String(24), default="builder", nullable=False)  # builder | ai | template
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    runs = relationship("WorkflowRun", back_populates="workflow", cascade="all, delete-orphan")


class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("wfrun"))
    workflow_id = Column(String(64), ForeignKey("workflows.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    trigger_source = Column(String(32), default="manual", nullable=False)
    status = Column(String(32), default="PENDING", nullable=False, index=True)
    current_node_id = Column(String(64), nullable=True)
    node_results = Column(JSON, default=dict, nullable=False)
    execution_logs = Column(JSON, default=list, nullable=False)
    pending_approval = Column(JSON, default=dict, nullable=False)
    checkpoint_state = Column(JSON, default=dict, nullable=False)
    final_output = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    paused_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    workflow = relationship("Workflow", back_populates="runs")


class ProductivityItem(Base):
    __tablename__ = "productivity_items"

    id = Column(String(64), primary_key=True, default=lambda: gen_id("prod"))
    user_id = Column(String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    item_type = Column(String(32), default="task", nullable=False, index=True)  # task | project | reminder | study_plan | meeting_note
    title = Column(String(200), nullable=False)
    description = Column(Text, default="", nullable=False)
    status = Column(String(32), default="todo", nullable=False)  # todo | in_progress | done
    priority = Column(String(24), default="medium", nullable=False)  # low | medium | high
    project_name = Column(String(120), nullable=True)
    due_at = Column(DateTime(timezone=True), nullable=True)
    action_items = Column(JSON, default=list, nullable=False)
    metadata_json = Column(JSON, default=dict, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


Index("ix_task_steps_task_order", TaskStep.task_id, TaskStep.step_order)
