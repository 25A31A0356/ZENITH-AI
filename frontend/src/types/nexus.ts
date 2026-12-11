export type SectionId =
  | 'chat'
  | 'workflows'
  | 'studio'
  | 'activity'
  | 'planner'
  | 'tools'
  | 'memory'
  | 'knowledge'
  | 'history'
  | 'models'
  | 'permissions'
  | 'health';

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
  steps?: TaskStep[];
  approvals?: ApprovalRequest[];
  logs?: ExecutionLog[];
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
