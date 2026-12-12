import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  BarChart3,
  Bot,
  Code2,
  Database,
  FileSearch,
  Globe,
  History,
  LayoutDashboard,
  ListTodo,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Plug,
  Server,
  Settings,
  Shield,
  Sparkles,
  Store,
  Sun,
  Workflow,
  X,
} from 'lucide-react';
import { api, getApiBase, getToken, setApiBase, setToken } from './api/client';
import { AuthScreen } from './components/AuthScreen';
import { ChatPanel } from './components/ChatPanel';
import { ToolsAndIntegrationsView } from './components/ToolsAndIntegrations';
import { MemoryKnowledgeHubView } from './components/MemoryAndKnowledge';
import { ExecutionHistoryView, SettingsView } from './components/OperationsAndSettings';
import { WorkflowBuilderView } from './components/WorkflowBuilder';
import { AnalyticsView, OverviewView, SecurityCenterView } from './components/OverviewAndAnalytics';
import {
  DataLabView,
  DocumentIntelligenceView,
  ResearchIntelligenceView,
} from './components/IntelligenceAndLabs';
import { DeveloperStudioView, ProductivityHubView } from './components/DevAndProductivity';
import { AIAgentsView, WorkflowMarketplaceView } from './components/AgentsAndMarketplace';
import { StatusBadge } from './components/StatusBadge';
import { AgentTask, LiveEvent, SectionId, User } from './types/zenith';

interface NavItem {
  id: SectionId;
  label: string;
  group: string;
  icon: React.ComponentType<{ className?: string }>;
}

const NAV_ITEMS: NavItem[] = [
  { id: 'overview', label: 'Overview', group: 'Workspace', icon: LayoutDashboard },
  { id: 'chat', label: 'AI Command Center', group: 'Workspace', icon: MessageSquare },
  { id: 'agents', label: 'AI Agents', group: 'Workspace', icon: Bot },
  { id: 'workflows', label: 'Workflow Studio', group: 'Automation & Intelligence', icon: Workflow },
  { id: 'marketplace', label: 'Workflow Marketplace', group: 'Automation & Intelligence', icon: Store },
  { id: 'research', label: 'Research Intelligence', group: 'Automation & Intelligence', icon: Globe },
  { id: 'datalab', label: 'Data Lab', group: 'Automation & Intelligence', icon: Database },
  { id: 'documents', label: 'Document Intelligence', group: 'Automation & Intelligence', icon: FileSearch },
  { id: 'developer', label: 'Developer Studio', group: 'Build & Productivity', icon: Code2 },
  { id: 'productivity', label: 'Productivity Hub', group: 'Build & Productivity', icon: ListTodo },
  { id: 'memory', label: 'Knowledge Memory', group: 'Build & Productivity', icon: Sparkles },
  { id: 'tools', label: 'Integrations', group: 'System & Guard', icon: Plug },
  { id: 'history', label: 'Execution History', group: 'System & Guard', icon: History },
  { id: 'analytics', label: 'Analytics', group: 'System & Guard', icon: BarChart3 },
  { id: 'security', label: 'Security Center', group: 'System & Guard', icon: Shield },
  { id: 'settings', label: 'Settings', group: 'System & Guard', icon: Settings },
];

const NAV_GROUPS = [
  'Workspace',
  'Automation & Intelligence',
  'Build & Productivity',
  'System & Guard',
];

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [section, setSection] = useState<SectionId>('overview');
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    const saved = localStorage.getItem('zenith_theme');
    return saved === 'light' ? 'light' : 'dark';
  });
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [activeTask, setActiveTask] = useState<AgentTask | null>(null);
  const [clonedWorkflowId, setClonedWorkflowId] = useState<string | null>(null);
  const [liveEvents, setLiveEvents] = useState<LiveEvent[]>([]);
  const [sseConnected, setSseConnected] = useState(false);
  const [showBackendModal, setShowBackendModal] = useState(false);
  const [backendInput, setBackendInput] = useState(() => getApiBase());
  const [backendErr, setBackendErr] = useState('');
  const sseRef = useRef<EventSource | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    localStorage.setItem('zenith_theme', theme);
  }, [theme]);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setCheckingAuth(false);
      return;
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => setToken(null))
      .finally(() => setCheckingAuth(false));
  }, []);

  useEffect(() => {
    if (!user) {
      sseRef.current?.close();
      sseRef.current = null;
      setSseConnected(false);
      return;
    }

    const token = getToken();
    if (!token || typeof EventSource === 'undefined') return;

    const base = getApiBase();
    const url = `${base}/api/events/stream?token=${encodeURIComponent(token)}`;
    const es = new EventSource(url);
    sseRef.current = es;

    es.onopen = () => setSseConnected(true);
    es.onerror = () => setSseConnected(false);

    const handleEvent = (ev: MessageEvent) => {
      try {
        const parsed = JSON.parse(ev.data) as LiveEvent;
        setLiveEvents((prev) => [parsed, ...prev].slice(0, 60));
        if (
          (parsed.type === 'task_progress' ||
            parsed.type === 'task_completed' ||
            parsed.type === 'approval_resolved') &&
          parsed.payload?.task_id
        ) {
          api
            .getTask(parsed.payload.task_id)
            .then((t) => setActiveTask(t))
            .catch(() => {});
        }
      } catch {
        // ignore malformed heartbeat/payload
      }
    };

    const eventTypes = [
      'connected',
      'task_started',
      'task_progress',
      'task_completed',
      'approval_resolved',
      'workflow_started',
      'workflow_node_completed',
      'workflow_completed',
    ];
    for (const et of eventTypes) {
      es.addEventListener(et, handleEvent);
    }

    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [user]);

  const handleLogout = () => {
    setToken(null);
    setUser(null);
    setActiveTask(null);
  };

  const handleSaveBackendUrl = (e: React.FormEvent) => {
    e.preventDefault();
    setBackendErr('');
    try {
      setApiBase(backendInput);
      setShowBackendModal(false);
    } catch (err: any) {
      setBackendErr(err?.message || 'Invalid URL');
    }
  };

  const handleClonedTemplate = (workflowId: string) => {
    setClonedWorkflowId(workflowId);
    setSection('workflows');
  };

  if (checkingAuth) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-zinc-950 text-zinc-200 text-sm font-mono">
        Initializing ZENITH AI Workspace...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={(u) => setUser(u)} />;
  }

  const activeNav = NAV_ITEMS.find((n) => n.id === section);

  const renderSection = () => {
    switch (section) {
      case 'overview':
        return <OverviewView onNavigate={setSection} />;
      case 'chat':
        return (
          <ChatPanel
            activeTask={activeTask}
            liveEvents={liveEvents}
            onTaskUpdated={setActiveTask}
            onOpenWorkflow={handleClonedTemplate}
          />
        );
      case 'agents':
        return (
          <AIAgentsView
            activeTask={activeTask}
            liveEvents={liveEvents}
            onSelectTask={setActiveTask}
          />
        );
      case 'workflows':
        return <WorkflowBuilderView initialWorkflowId={clonedWorkflowId} />;
      case 'marketplace':
        return <WorkflowMarketplaceView onClonedToStudio={handleClonedTemplate} />;
      case 'research':
        return <ResearchIntelligenceView />;
      case 'datalab':
        return <DataLabView />;
      case 'documents':
        return <DocumentIntelligenceView />;
      case 'developer':
        return <DeveloperStudioView />;
      case 'productivity':
        return <ProductivityHubView />;
      case 'memory':
        return <MemoryKnowledgeHubView />;
      case 'tools':
        return <ToolsAndIntegrationsView />;
      case 'history':
        return <ExecutionHistoryView />;
      case 'analytics':
        return <AnalyticsView />;
      case 'security':
        return <SecurityCenterView />;
      case 'settings':
        return <SettingsView sseConnected={sseConnected} />;
      default:
        return <OverviewView onNavigate={setSection} />;
    }
  };

  const renderNavList = (onPick?: () => void) => (
    <div className="space-y-4">
      {NAV_GROUPS.map((group) => (
        <div key={group} className="space-y-1">
          <div className="px-2.5 text-[10px] font-mono uppercase tracking-wider text-zinc-500">
            {group}
          </div>
          {NAV_ITEMS.filter((i) => i.group === group).map((item) => {
            const Icon = item.icon;
            const selected = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setSection(item.id);
                  onPick?.();
                }}
                className={`w-full flex items-center gap-2.5 rounded-xl px-2.5 py-2 text-xs font-medium transition-colors ${
                  selected
                    ? 'bg-zinc-900 text-white dark:bg-violet-600/20 dark:text-violet-200 border border-transparent dark:border-violet-500/40'
                    : 'text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900 hover:text-zinc-900 dark:hover:text-zinc-100'
                }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </div>
      ))}
    </div>
  );

  return (
    <div className="min-h-screen flex bg-zinc-50 dark:bg-zinc-950 text-zinc-900 dark:text-zinc-100">
      {/* Desktop Left Sidebar */}
      <aside className="hidden md:flex md:w-64 lg:w-68 flex-col border-r border-zinc-200 dark:border-zinc-900 bg-white dark:bg-zinc-950 shrink-0">
        <div className="px-4 py-4 border-b border-zinc-200 dark:border-zinc-900">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-xl bg-zinc-900 dark:bg-violet-600 text-white flex items-center justify-center font-mono text-xs font-bold">
              Z
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight">ZENITH AI</div>
              <div className="text-[10px] font-mono text-zinc-500">
                Understand · Plan · Execute · Verify
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-3">{renderNavList()}</nav>

        <div className="p-3 border-t border-zinc-200 dark:border-zinc-900 space-y-2 text-xs">
          <div className="flex items-center justify-between px-1">
            <span className="truncate text-[11px] font-mono text-zinc-500">{user.email}</span>
            <span
              className={`h-2 w-2 rounded-full ${sseConnected ? 'bg-emerald-500' : 'bg-zinc-500'}`}
              title={sseConnected ? 'Real-time stream connected' : 'Stream reconnecting'}
            />
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 py-1.5 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-900"
            >
              {theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              {theme === 'dark' ? 'Light' : 'Dark'}
            </button>
            <button
              type="button"
              onClick={() => setShowBackendModal(true)}
              className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-1.5 hover:bg-zinc-100 dark:hover:bg-zinc-900"
              title="Configure Backend Server URL"
            >
              <Server className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleLogout}
              className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-1.5 hover:bg-red-500/10 text-red-500"
              title="Sign Out"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 flex items-center justify-between gap-2 border-b border-zinc-200 dark:border-zinc-900 bg-white/85 dark:bg-zinc-950/85 backdrop-blur px-4 py-2.5">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              className="md:hidden rounded-lg border border-zinc-200 dark:border-zinc-800 p-1.5"
              aria-label="Open navigation menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="text-xs font-semibold truncate">{activeNav?.label || 'ZENITH AI'}</span>
            {activeTask && (
              <button
                type="button"
                onClick={() => setSection('agents')}
                className="hidden sm:inline-flex items-center gap-1.5 rounded-full border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-0.5 text-[11px] font-mono"
              >
                <Activity className="h-3 w-3 text-violet-500" />
                <span className="truncate max-w-[180px]">{activeTask.actual_objective || activeTask.goal}</span>
                <StatusBadge value={activeTask.status} />
                {activeTask.duration_ms !== undefined && activeTask.duration_ms !== null && (
                  <span className="text-zinc-500">{activeTask.duration_ms}ms</span>
                )}
              </button>
            )}
          </div>

          <div className="flex items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="md:hidden rounded-lg border border-zinc-200 dark:border-zinc-800 p-1.5"
              aria-label="Toggle Theme"
            >
              {theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
            <button
              type="button"
              onClick={() => setSection('chat')}
              className="hidden sm:inline-flex items-center gap-1 rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-2.5 py-1 text-[11px] font-medium"
            >
              <MessageSquare className="h-3 w-3" /> Command Center
            </button>
          </div>
        </header>

        {/* Active View Body */}
        <main className="flex-1 p-4 md:p-6 max-w-7xl w-full mx-auto">{renderSection()}</main>
      </div>

      {/* Mobile Navigation Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-40 md:hidden flex">
          <div className="w-72 max-w-[85vw] bg-white dark:bg-zinc-950 border-r border-zinc-200 dark:border-zinc-800 p-4 flex flex-col">
            <div className="flex items-center justify-between mb-4">
              <span className="text-sm font-bold">ZENITH AI</span>
              <button
                type="button"
                onClick={() => setMobileNavOpen(false)}
                className="rounded-lg p-1 text-zinc-500"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{renderNavList(() => setMobileNavOpen(false))}</div>
            <div className="pt-3 border-t border-zinc-200 dark:border-zinc-800 flex items-center justify-between text-xs">
              <span className="font-mono text-[11px] text-zinc-500 truncate">{user.email}</span>
              <button type="button" onClick={handleLogout} className="text-red-500 font-medium">
                Sign Out
              </button>
            </div>
          </div>
          <div className="flex-1 bg-black/50" onClick={() => setMobileNavOpen(false)} />
        </div>
      )}

      {/* Backend URL Modal */}
      {showBackendModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
          <form
            onSubmit={handleSaveBackendUrl}
            className="w-full max-w-md rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 p-5 space-y-3 text-xs"
          >
            <div className="flex items-center justify-between">
              <span className="font-semibold text-sm">Configure Backend API URL</span>
              <button type="button" onClick={() => setShowBackendModal(false)}>
                <X className="h-4 w-4 text-zinc-500" />
              </button>
            </div>
            <p className="text-zinc-500">
              Leave blank when developing on localhost (Vite proxy), or set a deployed FastAPI URL (e.g., Render or Cloud Run).
            </p>
            <input
              value={backendInput}
              onChange={(e) => setBackendInput(e.target.value)}
              placeholder="https://your-zenith-backend.onrender.com"
              className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-900 px-3 py-2"
            />
            {backendErr && <div className="text-red-500">{backendErr}</div>}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setShowBackendModal(false)}
                className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-3 py-1.5 font-medium"
              >
                Save URL
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
