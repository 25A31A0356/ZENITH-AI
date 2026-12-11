import React, { useEffect, useState } from 'react';
import {
  Activity,
  BookOpen,
  Brain,
  Clapperboard,
  Cpu,
  HeartPulse,
  History,
  ListChecks,
  LogOut,
  Menu,
  MessageSquare,
  Moon,
  Plug,
  Shield,
  Sun,
  Workflow as WorkflowIcon,
  X,
} from 'lucide-react';
import { api, getApiBase, getToken, setToken } from './api/client';
import { AgentTask, LiveEvent, SectionId, User } from './types/zenith';
import { AuthScreen } from './components/AuthScreen';
import { ChatPanel } from './components/ChatPanel';
import { ContentStudioView } from './components/ContentStudio';
import { WorkflowBuilderView } from './components/WorkflowBuilder';
import { AgentActivityView, TaskPlannerView } from './components/ActivityAndPlanner';
import { ToolsAndIntegrationsView } from './components/ToolsAndIntegrations';
import { KnowledgeBaseView, MemoryManagerView } from './components/MemoryAndKnowledge';
import {
  ExecutionHistoryView,
  ModelSettingsView,
  PermissionsSecurityView,
  SystemHealthView,
} from './components/OperationsAndSettings';

const NAV_ITEMS: Array<{
  id: SectionId;
  label: string;
  group: 'core' | 'advanced';
  icon: React.ComponentType<any>;
}> = [
  { id: 'chat', label: 'Main AI Chat', group: 'core', icon: MessageSquare },
  { id: 'workflows', label: 'Workflow Builder', group: 'core', icon: WorkflowIcon },
  { id: 'studio', label: 'Content Studio', group: 'core', icon: Clapperboard },
  { id: 'planner', label: 'Task Planner', group: 'core', icon: ListChecks },
  { id: 'knowledge', label: 'Knowledge Base', group: 'core', icon: BookOpen },
  { id: 'memory', label: 'Memory Manager', group: 'core', icon: Brain },
  { id: 'activity', label: 'Agent Activity', group: 'advanced', icon: Activity },
  { id: 'tools', label: 'Tool Connections', group: 'advanced', icon: Plug },
  { id: 'history', label: 'Execution History', group: 'advanced', icon: History },
  { id: 'models', label: 'Model Settings', group: 'advanced', icon: Cpu },
  { id: 'permissions', label: 'Permissions & Security', group: 'advanced', icon: Shield },
  { id: 'health', label: 'System Health', group: 'advanced', icon: HeartPulse },
];

export const App: React.FC = () => {
  const [user, setUser] = useState<User | null>(null);
  const [authChecked, setAuthChecked] = useState(false);
  const [section, setSection] = useState<SectionId>('chat');
  const [theme, setTheme] = useState<'dark' | 'light'>(() =>
    ((localStorage.getItem('zenith_theme') || localStorage.getItem('nexus_theme')) as 'dark' | 'light') || 'dark'
  );
  const [mobileMenu, setMobileMenu] = useState(false);
  const [activeTask, setActiveTask] = useState<AgentTask | null>(null);
  const [liveEvents, setLiveEvents] = useState<LiveEvent[]>([]);
  const [sseConnected, setSseConnected] = useState(false);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    localStorage.setItem('zenith_theme', theme);
  }, [theme]);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setAuthChecked(true);
      return;
    }
    api
      .me()
      .then((u) => setUser(u))
      .catch(() => setToken(null))
      .finally(() => setAuthChecked(true));
  }, []);

  useEffect(() => {
    if (!user || typeof EventSource === 'undefined') return;
    const es = new EventSource(`${getApiBase()}/api/events/stream`);
    es.onopen = () => setSseConnected(true);
    es.onerror = () => setSseConnected(false);

    const handleEvent = (type: string) => (ev: MessageEvent) => {
      try {
        const parsed = JSON.parse(ev.data);
        setLiveEvents((prev) => [{ type, timestamp: parsed.timestamp, payload: parsed.payload }, ...prev.slice(0, 49)]);
      } catch {
        // ignore parse failures
      }
    };

    const eventTypes = [
      'connected',
      'task_planned',
      'task_started',
      'step_started',
      'step_completed',
      'approval_required',
      'approval_resolved',
      'task_verifying',
      'task_completed',
      'task_cancelled',
      'execution_log',
    ];
    eventTypes.forEach((t) => es.addEventListener(t, handleEvent(t)));

    return () => {
      es.close();
      setSseConnected(false);
    };
  }, [user]);

  if (!authChecked) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-zinc-50 dark:bg-zinc-950 text-xs font-mono text-zinc-500">
        Initializing ZENITH AI...
      </div>
    );
  }

  if (!user) {
    return <AuthScreen onAuthenticated={(u) => setUser(u)} />;
  }

  const renderSection = () => {
    switch (section) {
      case 'chat':
        return (
          <ChatPanel
            activeTask={activeTask}
            liveEvents={liveEvents}
            onTaskUpdated={setActiveTask}
          />
        );
      case 'workflows':
        return <WorkflowBuilderView />;
      case 'studio':
        return (
          <ContentStudioView
            activeTask={activeTask}
            liveEvents={liveEvents}
            onTaskUpdated={setActiveTask}
          />
        );
      case 'activity':
        return (
          <AgentActivityView
            activeTask={activeTask}
            liveEvents={liveEvents}
            onSelectTask={setActiveTask}
          />
        );
      case 'planner':
        return <TaskPlannerView onTaskCreated={setActiveTask} />;
      case 'tools':
        return <ToolsAndIntegrationsView />;
      case 'memory':
        return <MemoryManagerView />;
      case 'knowledge':
        return <KnowledgeBaseView />;
      case 'history':
        return <ExecutionHistoryView />;
      case 'models':
        return <ModelSettingsView />;
      case 'permissions':
        return <PermissionsSecurityView />;
      case 'health':
        return <SystemHealthView sseConnected={sseConnected} />;
    }
  };

  return (
    <div className="min-h-screen bg-zinc-50 dark:bg-zinc-950 text-zinc-900 dark:text-zinc-100 zenith-surface flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:w-64 flex-col border-r border-zinc-200 dark:border-zinc-800 bg-white/80 dark:bg-zinc-950/90 backdrop-blur">
        <div className="p-4 border-b border-zinc-200 dark:border-zinc-800 flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 flex items-center justify-center font-mono font-bold text-sm">
            ZN
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight">ZENITH AI</div>
            <div className="text-[10px] text-zinc-500">Understand. Plan. Execute. Verify.</div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-4 overflow-y-auto">
          <div>
            <div className="px-3 pb-1 text-[10px] font-mono uppercase tracking-wider text-zinc-400">
              Assistant
            </div>
            <div className="space-y-1">
              {NAV_ITEMS.filter((i) => i.group === 'core').map((item) => {
                const Icon = item.icon;
                const active = section === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSection(item.id)}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                      active
                        ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950'
                        : 'text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900 hover:text-zinc-900 dark:hover:text-zinc-100'
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="px-3 pb-1 text-[10px] font-mono uppercase tracking-wider text-zinc-400">
              Workspace & Controls
            </div>
            <div className="space-y-1">
              {NAV_ITEMS.filter((i) => i.group === 'advanced').map((item) => {
                const Icon = item.icon;
                const active = section === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSection(item.id)}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium transition-colors ${
                      active
                        ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950'
                        : 'text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-900 hover:text-zinc-900 dark:hover:text-zinc-100'
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
          </div>
        </nav>

        <div className="p-3 border-t border-zinc-200 dark:border-zinc-800 space-y-2">
          <div className="px-2 py-1 text-[11px] text-zinc-500 truncate">
            {user.full_name} ({user.role})
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="flex-1 flex items-center justify-center gap-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 py-1.5 text-xs hover:bg-zinc-100 dark:hover:bg-zinc-900"
            >
              {theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
              {theme === 'dark' ? 'Light' : 'Dark'}
            </button>
            <button
              type="button"
              onClick={() => {
                setToken(null);
                setUser(null);
              }}
              className="flex items-center justify-center gap-1 rounded-lg border border-zinc-200 dark:border-zinc-800 px-3 py-1.5 text-xs hover:bg-zinc-100 dark:hover:bg-zinc-900"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileMenu && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-black/50" onClick={() => setMobileMenu(false)} />
          <div className="relative w-64 bg-white dark:bg-zinc-950 h-full p-4 flex flex-col border-r border-zinc-800 z-10">
            <div className="flex items-center justify-between mb-4">
              <span className="font-semibold text-sm">ZENITH AI</span>
              <button type="button" onClick={() => setMobileMenu(false)}>
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="space-y-1 flex-1 overflow-y-auto">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      setSection(item.id);
                      setMobileMenu(false);
                    }}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-medium ${
                      section === item.id
                        ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950'
                        : 'text-zinc-600 dark:text-zinc-400'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </nav>
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 border-b border-zinc-200 dark:border-zinc-800 px-4 lg:px-6 flex items-center justify-between bg-white/60 dark:bg-zinc-950/60 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenu(true)}
              className="lg:hidden rounded-lg border border-zinc-300 dark:border-zinc-700 p-1.5"
            >
              <Menu className="h-4 w-4" />
            </button>
            <h1 className="text-sm font-semibold">
              {NAV_ITEMS.find((n) => n.id === section)?.label}
            </h1>
          </div>
          <div className="flex items-center gap-3 text-[11px] font-mono text-zinc-500">
            <span className="hidden sm:inline">
              SSE: {sseConnected ? 'ONLINE' : 'STANDBY'}
            </span>
            <button
              type="button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="lg:hidden rounded-lg border border-zinc-300 dark:border-zinc-700 p-1.5"
            >
              {theme === 'dark' ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 overflow-y-auto">{renderSection()}</main>
      </div>
    </div>
  );
};

export default App;
