const API_BASE_STORAGE_KEY = 'zenith_api_base';

function normalizeBaseUrl(raw: string): string {
  const trimmed = raw.trim().replace(/\/+$/, '');
  if (!trimmed) return '';
  const parsed = new URL(trimmed);
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    throw new Error('Backend URL must start with http:// or https://');
  }
  return parsed.origin;
}

function hydrateApiBaseFromQuery(): void {
  if (typeof window === 'undefined') return;
  try {
    const params = new URLSearchParams(window.location.search);
    const qBackend = params.get('backend');
    if (qBackend) {
      const normalized = normalizeBaseUrl(qBackend);
      if (normalized) {
        localStorage.setItem(API_BASE_STORAGE_KEY, normalized);
      }
      params.delete('backend');
      const nextSearch = params.toString();
      const nextUrl = `${window.location.pathname}${nextSearch ? `?${nextSearch}` : ''}${window.location.hash}`;
      window.history.replaceState({}, '', nextUrl);
    }
  } catch {
    // ignore malformed query URL
  }
}

hydrateApiBaseFromQuery();

export function isStaticPagesHost(): boolean {
  return typeof window !== 'undefined' && window.location.hostname.endsWith('.github.io');
}

export function getApiBase(): string {
  const stored = typeof window !== 'undefined' ? localStorage.getItem(API_BASE_STORAGE_KEY) : null;
  if (stored) return stored.replace(/\/+$/, '');
  return ((import.meta as any).env?.VITE_API_BASE || '').replace(/\/+$/, '');
}

export function setApiBase(url: string): string {
  const normalized = normalizeBaseUrl(url);
  if (typeof window !== 'undefined') {
    if (normalized) {
      localStorage.setItem(API_BASE_STORAGE_KEY, normalized);
    } else {
      localStorage.removeItem(API_BASE_STORAGE_KEY);
    }
  }
  return normalized;
}

export function getToken(): string | null {
  return localStorage.getItem('zenith_token') || localStorage.getItem('nexus_token');
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem('zenith_token', token);
  } else {
    localStorage.removeItem('zenith_token');
    localStorage.removeItem('nexus_token');
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const apiBase = getApiBase();
  if (isStaticPagesHost() && !apiBase) {
    throw new Error(
      'GitHub Pages hosts only the UI. Enter your live ZENITH AI Backend URL (Render / Cloudflare Tunnel) in Backend Server settings below.'
    );
  }
  const token = getToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && !(init.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  let resp: Response;
  try {
    resp = await fetch(`${apiBase}${path}`, { ...init, headers });
  } catch {
    throw new Error(
      apiBase
        ? `Could not reach backend at ${apiBase}. Check that the server is running and CORS allows ${window.location.origin}.`
        : 'Could not reach backend API server.'
    );
  }
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      if (data?.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(detail);
  }
  const ct = resp.headers.get('content-type') || '';
  if (ct.includes('text/html')) {
    throw new Error('Received HTML instead of JSON API data. Configure Backend Server URL.');
  }
  try {
    return (await resp.json()) as T;
  } catch {
    throw new Error('Invalid JSON response from backend. Verify your Backend Server URL.');
  }
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<{ access_token: string; user: any }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (email: string, full_name: string, password: string) =>
    request<{ access_token: string; user: any }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, full_name, password }),
    }),
  me: () => request<any>('/api/auth/me'),

  // Chat & Conversations
  listConversations: () => request<{ conversations: any[] }>('/api/conversations'),
  getMessages: (convId: string) => request<{ conversation: any; messages: any[] }>(`/api/conversations/${convId}/messages`),
  chat: (payload: {
    message: string;
    conversation_id?: string | null;
    run_as_agent?: boolean;
    background?: boolean;
    document_ids?: string[];
  }) => request<any>('/api/chat', { method: 'POST', body: JSON.stringify(payload) }),

  // Agent Orchestrator
  listAgents: () => request<{ agents: any[] }>('/api/agent/agents'),
  previewPlan: (payload: { goal: string; document_ids?: string[]; execution_mode?: string }) =>
    request<any>('/api/agent/plan', { method: 'POST', body: JSON.stringify(payload) }),
  runTask: (payload: {
    goal: string;
    conversation_id?: string | null;
    document_ids?: string[];
    execution_mode?: string;
    execute_immediately?: boolean;
    background?: boolean;
    plan_override?: any[];
  }) => request<any>('/api/agent/run', { method: 'POST', body: JSON.stringify(payload) }),
  executeTask: (taskId: string) => request<any>(`/api/agent/tasks/${taskId}/execute`, { method: 'POST' }),
  listTasks: () => request<{ tasks: any[] }>('/api/agent/tasks'),
  getTask: (taskId: string) => request<any>(`/api/agent/tasks/${taskId}`),
  approveTask: (taskId: string, decision: 'approve' | 'reject', decision_note = '', approval_id?: string) =>
    request<any>(`/api/agent/tasks/${taskId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ decision, decision_note, approval_id }),
    }),
  cancelTask: (taskId: string) => request<any>(`/api/agent/tasks/${taskId}/cancel`, { method: 'POST' }),

  // Tools
  listTools: () => request<{ tools: any[] }>('/api/tools'),
  connectTool: (payload: { tool_id: string; endpoint_url?: string | null; use_simulated?: boolean }) =>
    request<any>('/api/tools/connect', { method: 'POST', body: JSON.stringify(payload) }),
  registerTool: (payload: any) =>
    request<any>('/api/tools/register', { method: 'POST', body: JSON.stringify(payload) }),
  discoverMcp: (server_url: string, auto_register = false) =>
    request<any>('/api/tools/mcp/discover', {
      method: 'POST',
      body: JSON.stringify({ server_url, auto_register }),
    }),
  startGoogleOAuth: (service: 'youtube' | 'gmail' | 'calendar') =>
    request<{ auth_url: string; redirect_uri: string }>(`/api/tools/oauth/google/start?service=${service}`),

  // Memory & Files
  listMemory: (layer?: string, query?: string, scope?: string) => {
    const params = new URLSearchParams();
    if (layer) params.set('layer', layer);
    if (query) params.set('query', query);
    if (scope) params.set('scope', scope);
    const qs = params.toString();
    return request<{ memories: any[] }>(`/api/memory${qs ? `?${qs}` : ''}`);
  },
  createMemory: (payload: any) => request<any>('/api/memory', { method: 'POST', body: JSON.stringify(payload) }),
  updateMemory: (id: string, payload: any) =>
    request<any>(`/api/memory/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteMemory: (id: string) => request<any>(`/api/memory/${id}`, { method: 'DELETE' }),
  uploadFile: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ document: any }>('/api/files/upload', { method: 'POST', body: fd });
  },
  listFiles: () => request<{ files: any[] }>('/api/files'),
  deleteFile: (docId: string) => request<any>(`/api/files/${docId}`, { method: 'DELETE' }),
  searchKnowledge: (query: string, document_ids: string[] = [], top_k = 5) =>
    request<{ results: any[]; security_note: string }>('/api/knowledge/search', {
      method: 'POST',
      body: JSON.stringify({ query, document_ids, top_k }),
    }),

  // Models, Permissions, Health, Logs
  listModels: () => request<{ models: any[] }>('/api/models'),
  updateModel: (payload: any) => request<any>('/api/models', { method: 'PUT', body: JSON.stringify(payload) }),
  testModel: (payload: any) => request<any>('/api/models/test', { method: 'POST', body: JSON.stringify(payload) }),
  listPermissions: () => request<{ policies: any[]; approvals: any[] }>('/api/permissions'),
  updatePermission: (level: string, payload: any) =>
    request<any>(`/api/permissions/${level}`, { method: 'PUT', body: JSON.stringify(payload) }),
  listExecutions: () => request<{ logs: any[] }>('/api/executions'),
  getHealth: () => request<any>('/api/system/health'),

  // Visual Workflows
  getWorkflowCatalog: () => request<{ node_palette: any[]; templates: any[] }>('/api/workflows/catalog'),
  listWorkflows: () => request<{ workflows: any[] }>('/api/workflows'),
  getWorkflow: (id: string) => request<any>(`/api/workflows/${id}`),
  createWorkflow: (payload: any) =>
    request<any>('/api/workflows', { method: 'POST', body: JSON.stringify(payload) }),
  updateWorkflow: (id: string, payload: any) =>
    request<any>(`/api/workflows/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteWorkflow: (id: string) =>
    request<any>(`/api/workflows/${id}`, { method: 'DELETE' }),
  duplicateWorkflow: (id: string) =>
    request<any>(`/api/workflows/${id}/duplicate`, { method: 'POST' }),
  validateWorkflow: (id: string) =>
    request<any>(`/api/workflows/${id}/validate`, { method: 'POST' }),
  generateWorkflow: (prompt: string, save_workflow = false, name?: string) =>
    request<any>('/api/workflows/generate', {
      method: 'POST',
      body: JSON.stringify({ prompt, save_workflow, name }),
    }),
  runWorkflow: (id: string, initial_input: Record<string, any> = {}, background = false) =>
    request<any>(`/api/workflows/${id}/run`, {
      method: 'POST',
      body: JSON.stringify({ initial_input, background }),
    }),
  getWorkflowRun: (runId: string) => request<any>(`/api/workflows/runs/${runId}`),
  approveWorkflowRun: (runId: string, decision: 'approve' | 'reject', decision_note = '') =>
    request<any>(`/api/workflows/runs/${runId}/approve`, {
      method: 'POST',
      body: JSON.stringify({ decision, decision_note }),
    }),
  cloneMarketplaceTemplate: (templateId: string) =>
    request<any>(`/api/workflows/marketplace/${templateId}/clone`, { method: 'POST' }),
  cancelWorkflowRun: (runId: string) =>
    request<any>(`/api/workflows/runs/${runId}/cancel`, { method: 'POST' }),
  pauseWorkflowRun: (runId: string) =>
    request<any>(`/api/workflows/runs/${runId}/pause`, { method: 'POST' }),
  retryWorkflowRun: (runId: string) =>
    request<any>(`/api/workflows/runs/${runId}/retry`, { method: 'POST' }),

  // Analytics & ZENITH Guard Security
  getAnalyticsOverview: () => request<any>('/api/analytics/overview'),
  getSecurityOverview: () => request<any>('/api/security/overview'),

  // Research Intelligence
  queryResearch: (payload: {
    query: string;
    providers?: string[];
    max_per_provider?: number;
    allow_simulated_fallback?: boolean;
  }) => request<any>('/api/research/query', { method: 'POST', body: JSON.stringify(payload) }),
  saveResearch: (payload: {
    title: string;
    content: string;
    source_url?: string;
    project_name?: string | null;
    tags?: string[];
  }) => request<any>('/api/research/save', { method: 'POST', body: JSON.stringify(payload) }),

  // Data Lab
  profileDataset: (docId: string) => request<any>(`/api/datalab/profile/${docId}`),
  cleanDataset: (
    docId: string,
    payload: {
      drop_duplicates: boolean;
      fill_missing: 'none' | 'mean' | 'median' | 'zero' | 'drop_rows';
      trim_whitespace: boolean;
      save_as_new_document: boolean;
    }
  ) => request<any>(`/api/datalab/clean/${docId}`, { method: 'POST', body: JSON.stringify(payload) }),
  exportDatasetUrl: (docId: string, format: 'markdown' | 'json' | 'csv') =>
    `${getApiBase()}/api/datalab/export/${docId}?format=${format}`,

  // Document Intelligence
  analyzeDocument: (docId: string) => request<any>(`/api/documents/${docId}/analyze`),
  compareDocuments: (doc_id_a: string, doc_id_b: string) =>
    request<any>('/api/documents/compare', {
      method: 'POST',
      body: JSON.stringify({ doc_id_a, doc_id_b }),
    }),
  exportDocumentUrl: (docId: string, format: 'markdown' | 'json') =>
    `${getApiBase()}/api/documents/${docId}/export?format=${format}`,

  // Developer Studio
  listSandboxFiles: (path?: string) =>
    request<any>(`/api/dev/sandbox/files${path ? `?path=${encodeURIComponent(path)}` : ''}`),
  writeSandboxFile: (path: string, content: string, approved: boolean) =>
    request<any>('/api/dev/sandbox/write', {
      method: 'POST',
      body: JSON.stringify({ path, content, approved }),
    }),
  analyzeCode: (payload: {
    source: 'sandbox' | 'github' | 'snippet';
    path?: string;
    repo?: string;
    branch?: string;
    code?: string;
  }) => request<any>('/api/dev/analyze', { method: 'POST', body: JSON.stringify(payload) }),
  inspectGitHub: (payload: {
    repo: string;
    action: 'get_repo' | 'get_tree' | 'get_file' | 'list_issues' | 'list_pulls' | 'list_commits';
    path?: string;
    branch?: string;
  }) => request<any>('/api/dev/github/inspect', { method: 'POST', body: JSON.stringify(payload) }),

  // Productivity Hub
  listProductivity: (item_type?: string) =>
    request<{ items: any[] }>(`/api/productivity/items${item_type ? `?item_type=${encodeURIComponent(item_type)}` : ''}`),
  createProductivity: (payload: any) =>
    request<any>('/api/productivity/items', { method: 'POST', body: JSON.stringify(payload) }),
  updateProductivity: (id: string, payload: any) =>
    request<any>(`/api/productivity/items/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteProductivity: (id: string) =>
    request<any>(`/api/productivity/items/${id}`, { method: 'DELETE' }),
  extractMeetingActions: (payload: {
    title: string;
    transcript: string;
    create_tasks: boolean;
    project_name?: string | null;
  }) => request<any>('/api/productivity/meeting-extract', { method: 'POST', body: JSON.stringify(payload) }),
  getProductivitySummary: () => request<any>('/api/productivity/daily-summary'),
};
