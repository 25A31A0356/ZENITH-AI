export type SectionId =
  | 'overview'
  | 'chat'
  | 'agents'
  | 'workflows'
  | 'marketplace'
  | 'research'
  | 'datalab'
  | 'documents'
  | 'developer'
  | 'productivity'
  | 'memory'
  | 'tools'
  | 'history'
  | 'analytics'
  | 'security'
  | 'settings';

export type TaskStatus =
  | 'PENDING'
  | 'PLANNING'
  | 'AWAITING_APPROVAL'
  | 'RUNNING'
  | 'VERIFYING'
  | 'COMPLETED'
  | 'FAILED'
  | 'CANCELLED';

export type PermissionLevel = 'READ' | 'WRITE' | 'EXTERNAL_ACTION' | 'RESTRICTED';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active?: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface ChatMessage {
  id: string | null;
  role: 'user' | 'assistant' | 'system';
  content: string;
  task_id?: string | null;
  meta?: Record<string, any>;
  created_at?: string | null;
}

export interface TaskStep {
  id: string;
  task_id: string;
  step_order: number;
  description: string;
  dependencies: string[];
  selected_agent: string;
  selected_tools: string[];
  permission_level: PermissionLevel;
  status: string;
  result: Record<string, any>;
  verification_status: string;
  retries: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface AnalyticsOverview {
  kpis: {
    total_workflows: number;
    active_workflows: number;
    total_workflow_runs: number;
    workflow_success_count: number;
    workflow_failed_count: number;
    avg_workflow_duration_ms: number | null;
    total_tasks: number;
    task_success_count: number;
    task_failed_count: number;
    avg_task_duration_ms: number | null;
    successful_executions: number;
    failed_executions: number;
    registered_agents: number;
    active_agents: number;
    connected_integrations: number;
    simulated_integrations: number;
    uploaded_documents: number;
    memory_records: number;
    productivity_items: number;
  };
  agent_usage: Array<{ agent: string; executions: number }>;
  workflow_performance: Array<{
    workflow_id: string;
    name: string;
    runs: number;
    completed: number;
    failed: number;
    avg_duration_ms: number | null;
  }>;
  recent_errors: Array<{
    id: string;
    stage: string;
    agent_name: string;
    status: string;
    message: string;
    timestamp: string | null;
  }>;
  charts: Record<string, any>;
}

export interface SecurityOverview {
  rbac_role: string;
  user_email: string;
  rate_limit_per_minute: number;
  encrypted_provider_keys: number;
  encrypted_oauth_tokens: number;
  injection_alerts_total: number;
  flagged_documents: Array<{
    id: string;
    filename: string;
    warnings_count: number;
    warnings: Array<Record<string, any>>;
  }>;
  pending_approvals_count: number;
  policies: PermissionPolicy[];
  audit_events: Array<{
    id: string;
    stage: string;
    agent_name: string;
    permission_level: string;
    status: string;
    message: string;
    timestamp: string | null;
  }>;
}

export interface ProductivityItem {
  id: string;
  item_type: 'task' | 'project' | 'reminder' | 'study_plan' | 'meeting_note';
  title: string;
  description: string;
  status: 'todo' | 'in_progress' | 'done';
  priority: 'low' | 'medium' | 'high';
  project_name: string | null;
  due_at: string | null;
  action_items: string[];
  metadata: Record<string, any>;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkflowTemplate {
  id: string;
  name: string;
  category?: string;
  description: string;
  trigger_type: 'manual' | 'schedule' | 'webhook';
  schedule_cron?: string | null;
  input_requirements?: string[];
  agents?: string[];
  expected_output?: string;
  permissions?: string[];
  nodes: CanonicalWorkflowNode[];
  edges: CanonicalWorkflowEdge[];
  ai_rationale?: string;
}

export interface ApprovalRequest {
  id: string;
  task_id?: string;
  step_id?: string | null;
  tool_id: string;
  permission_level: PermissionLevel;
  action_summary: string;
  proposed_payload: Record<string, any>;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  decision_note: string | null;
  created_at: string | null;
  decided_at: string | null;
}

export interface ExecutionLog {
  id: string;
  task_id?: string | null;
  stage: string;
  agent_name: string;
  tool_id: string | null;
  permission_level: string;
  status: string;
  message: string;
  details: Record<string, any>;
  timestamp: string | null;
}

export interface AgentTask {
  id: string;
  conversation_id: string | null;
  goal: string;
  actual_objective: string;
  intent_category: string;
  status: TaskStatus;
  provider: string;
  model_name: string;
  execution_mode: string;
  selected_agents: string[];
  plan_summary: Array<Record<string, any>>;
  final_response: string | null;
  verification_report: Record<string, any>;
  incomplete_items: string[];
  error_message: string | null;
  timeout_seconds: number;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  duration_ms?: number | null;
  collaboration_trace?: Array<{
    from_agent: string;
    to_agent: string;
    message_type: string;
    step_order?: number;
    summary: string;
    timestamp: string;
  }>;
  steps?: TaskStep[];
  approvals?: ApprovalRequest[];
  logs?: ExecutionLog[];
}

export interface AgentSpec {
  name: string;
  category?: string;
  description: string;
  capabilities?: string[];
  allowed_tools?: string[];
  permission_level?: PermissionLevel;
  input_schema?: Record<string, any>;
  output_schema?: Record<string, any>;
}

export interface ToolItem {
  id: string;
  name: string;
  description: string;
  integration_type: 'BUILTIN' | 'REST' | 'MCP' | 'SIMULATED';
  input_schema: Record<string, any>;
  output_schema: Record<string, any>;
  auth_requirements: string[];
  permission_level: PermissionLevel;
  timeout_seconds: number;
  is_available: boolean;
  is_simulated: boolean;
  connection: {
    id: string | null;
    adapter_name: string;
    status: 'connected' | 'disconnected' | 'simulated' | 'error';
    endpoint_url: string | null;
    last_checked_at: string | null;
    last_error: string | null;
  };
}

export interface MemoryRecord {
  id: string;
  layer: 'short_term' | 'long_term' | 'knowledge';
  scope?: 'user' | 'project' | 'workflow';
  project_name?: string | null;
  retention_days?: number | null;
  expires_at?: string | null;
  key: string;
  content: string;
  source: string;
  approved_by_user: boolean;
  tags: string[];
  created_at: string | null;
  updated_at: string | null;
}

export interface UploadedDoc {
  id: string;
  filename: string;
  file_type: string;
  file_size: number;
  summary: string;
  metadata: Record<string, any>;
  injection_warnings: Array<Record<string, string>>;
  chunks_indexed?: number;
  uploaded_at: string | null;
}

export interface KnowledgeHit {
  chunk_id: string;
  document_id: string;
  filename: string;
  chunk_index: number;
  score: number;
  content: string;
  untrusted_data: boolean;
  injection_warnings: Array<Record<string, string>>;
}

export interface ModelConfig {
  id: string;
  provider: string;
  display_name: string;
  model_name: string;
  base_url: string | null;
  supports_tool_calling: boolean;
  supports_structured_output: boolean;
  is_active: boolean;
  temperature: number;
  max_tokens: number;
  has_api_key: boolean;
  masked_api_key: string;
}

export interface PermissionPolicy {
  level: PermissionLevel;
  auto_allow: boolean;
  requires_approval: boolean;
  description: string;
}

export interface SystemHealth {
  status: string;
  app_name: string;
  tagline: string;
  version: string;
  environment: string;
  database: { connected: boolean; dialect: string };
  active_model: { provider: string; model_name: string; has_api_key: boolean };
  metrics: {
    total_tasks: number;
    uploaded_documents: number;
    connected_tools: number;
    simulated_tools: number;
  };
}

export interface LiveEvent {
  type: string;
  timestamp: string;
  payload: Record<string, any>;
}

export type WorkflowCategory = 'trigger' | 'ai' | 'application' | 'data' | 'logic' | 'output';

export interface CanonicalWorkflowNode {
  id: string;
  category: WorkflowCategory;
  node_type: string;
  label: string;
  position: { x: number; y: number };
  config: Record<string, any>;
}

export interface CanonicalWorkflowEdge {
  id: string;
  source: string;
  target: string;
  sourceHandle?: string | null;
  label?: string | null;
}

export interface WorkflowPaletteItem {
  category: WorkflowCategory;
  node_type: string;
  label: string;
  tool_id?: string;
  description: string;
  permission_level: PermissionLevel;
}

export interface WorkflowDefinition {
  id: string;
  name: string;
  description: string;
  trigger_type: 'manual' | 'schedule' | 'webhook';
  schedule_cron?: string | null;
  schedule_interval_minutes?: number | null;
  has_webhook_token?: boolean;
  is_active: boolean;
  nodes: CanonicalWorkflowNode[];
  edges: CanonicalWorkflowEdge[];
  ai_rationale: string;
  created_by_mode: string;
  last_run_at?: string | null;
  validation?: {
    valid: boolean;
    topological_order: string[];
    errors: string[];
    warnings: string[];
    disconnected_tools: string[];
    approval_nodes: string[];
  };
}

export interface WorkflowRun {
  id: string;
  workflow_id: string;
  trigger_source: string;
  status: string;
  current_node_id: string | null;
  node_results: Record<string, any>;
  execution_logs: Array<{ timestamp: string; node_id: string; status: string; message: string }>;
  pending_approval: Record<string, any>;
  final_output: string | null;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface AnalyticsOverview {
  kpis: {
    total_workflows: number;
    active_workflows: number;
    total_workflow_runs: number;
    workflow_success_count: number;
    workflow_failed_count: number;
    avg_workflow_duration_ms: number | null;
    total_tasks: number;
    task_success_count: number;
    task_failed_count: number;
    avg_task_duration_ms: number | null;
    successful_executions: number;
    failed_executions: number;
    registered_agents: number;
    active_agents: number;
    connected_integrations: number;
    simulated_integrations: number;
    uploaded_documents: number;
    memory_records: number;
    productivity_items: number;
  };
  agent_usage: Array<{ agent: string; executions: number }>;
  workflow_performance: Array<{
    workflow_id: string;
    name: string;
    runs: number;
    completed: number;
    failed: number;
    avg_duration_ms: number | null;
  }>;
  recent_errors: Array<{
    id: string;
    stage: string;
    agent_name: string;
    status: string;
    message: string;
    timestamp: string | null;
  }>;
  charts: Record<string, any>;
}

export interface SecurityOverview {
  rbac_role: string;
  user_email: string;
  rate_limit_per_minute: number;
  encrypted_provider_keys: number;
  encrypted_oauth_tokens: number;
  injection_alerts_total: number;
  flagged_documents: Array<{
    id: string;
    filename: string;
    warnings_count: number;
    warnings: Array<Record<string, any>>;
  }>;
  pending_approvals_count: number;
  policies: PermissionPolicy[];
  audit_events: Array<{
    id: string;
    stage: string;
    agent_name: string;
    permission_level: string;
    status: string;
    message: string;
    timestamp: string | null;
  }>;
}

export interface ProductivityItem {
  id: string;
  item_type: 'task' | 'project' | 'reminder' | 'study_plan' | 'meeting_note';
  title: string;
  description: string;
  status: 'todo' | 'in_progress' | 'done';
  priority: 'low' | 'medium' | 'high';
  project_name: string | null;
  due_at: string | null;
  action_items: string[];
  metadata: Record<string, any>;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkflowTemplate {
  id: string;
  name: string;
  category?: string;
  description: string;
  trigger_type: 'manual' | 'schedule' | 'webhook';
  schedule_cron?: string | null;
  input_requirements?: string[];
  agents?: string[];
  expected_output?: string;
  permissions?: string[];
  nodes: CanonicalWorkflowNode[];
  edges: CanonicalWorkflowEdge[];
  ai_rationale?: string;
}
