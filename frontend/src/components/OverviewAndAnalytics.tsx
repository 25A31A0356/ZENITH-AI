import React, { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Bot,
  CheckCircle2,
  Database,
  FileText,
  Lock,
  ShieldCheck,
  Sparkles,
  Workflow as WorkflowIcon,
} from 'lucide-react';
import { api } from '../api/client';
import {
  AnalyticsOverview,
  ExecutionLog,
  SectionId,
  SecurityOverview,
  SystemHealth,
} from '../types/zenith';
import { DataChart } from './DataChart';
import { PermissionsSecurityView } from './OperationsAndSettings';
import { StatusBadge } from './StatusBadge';

interface OverviewProps {
  onNavigate: (section: SectionId) => void;
}

export const OverviewView: React.FC<OverviewProps> = ({ onNavigate }) => {
  const [analytics, setAnalytics] = useState<AnalyticsOverview | null>(null);
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [security, setSecurity] = useState<SecurityOverview | null>(null);
  const [logs, setLogs] = useState<ExecutionLog[]>([]);
  const [error, setError] = useState('');

  useEffect(() => {
    Promise.all([
      api.getAnalyticsOverview(),
      api.getHealth(),
      api.getSecurityOverview(),
      api.listExecutions(),
    ])
      .then(([a, h, s, l]) => {
        setAnalytics(a);
        setHealth(h);
        setSecurity(s);
        setLogs((l.logs || []).slice(0, 8));
      })
      .catch((err: any) => setError(err?.message || 'Failed to load workspace overview'));
  }, []);

  const k = analytics?.kpis;

  return (
    <div className="space-y-5">
      {error && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-xs text-amber-300">
          {error}
        </div>
      )}

      {/* Hero Command Strip */}
      <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-gradient-to-br from-white via-zinc-50 to-violet-50/40 dark:from-zinc-950 dark:via-zinc-900 dark:to-violet-950/20 p-5">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full border border-violet-500/30 bg-violet-500/10 px-2.5 py-0.5 text-[10px] font-mono uppercase tracking-wider text-violet-600 dark:text-violet-300 mb-2">
              <Sparkles className="h-3 w-3" /> ZENITH AI Operating Environment
            </div>
            <h1 className="text-xl font-bold tracking-tight text-zinc-900 dark:text-zinc-50">
              Understand. Plan. Execute. Verify.
            </h1>
            <p className="text-xs text-zinc-600 dark:text-zinc-400 mt-1 max-w-2xl">
              Autonomous 12+ specialist multi-agent orchestration, visual drag-and-drop workflows, Data Lab profiling,
              Document Intelligence, Research citations, and ZENITH Guard security enforcement.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => onNavigate('chat')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 text-white dark:bg-violet-600 px-3.5 py-2 text-xs font-medium hover:opacity-90"
            >
              AI Command Center <ArrowRight className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => onNavigate('workflows')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3.5 py-2 text-xs font-medium hover:bg-zinc-100 dark:hover:bg-zinc-800"
            >
              Workflow Studio
            </button>
            <button
              type="button"
              onClick={() => onNavigate('marketplace')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3.5 py-2 text-xs font-medium hover:bg-zinc-100 dark:hover:bg-zinc-800"
            >
              Marketplace
            </button>
          </div>
        </div>

        {/* Live Environment Pills */}
        <div className="mt-4 flex flex-wrap gap-2 text-[11px] font-mono">
          <span className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white/80 dark:bg-zinc-950/80 px-2.5 py-1">
            Model: {health?.active_model?.provider || 'loading'} / {health?.active_model?.model_name || '...'}
          </span>
          <span className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white/80 dark:bg-zinc-950/80 px-2.5 py-1">
            Agents Registered: {k?.registered_agents ?? 12}
          </span>
          <span className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white/80 dark:bg-zinc-950/80 px-2.5 py-1">
            Connected Tools: {k?.connected_integrations ?? 0} live · {k?.simulated_integrations ?? 0} simulated
          </span>
          <span className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white/80 dark:bg-zinc-950/80 px-2.5 py-1">
            RBAC Role: {security?.rbac_role || 'user'}
          </span>
        </div>
      </div>

      {/* Real Persisted KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: 'Workflows', val: k?.total_workflows ?? 0, icon: WorkflowIcon, target: 'workflows' as SectionId },
          { label: 'Agent Tasks', val: k?.total_tasks ?? 0, icon: Bot, target: 'agents' as SectionId },
          { label: 'Successful Runs', val: k?.successful_executions ?? 0, icon: CheckCircle2, target: 'analytics' as SectionId },
          { label: 'Uploaded Files', val: k?.uploaded_documents ?? 0, icon: FileText, target: 'datalab' as SectionId },
          { label: 'Memory Notes', val: k?.memory_records ?? 0, icon: Database, target: 'memory' as SectionId },
          { label: 'Pending Approvals', val: security?.pending_approvals_count ?? 0, icon: ShieldCheck, target: 'security' as SectionId },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.label}
              type="button"
              onClick={() => onNavigate(card.target)}
              className="text-left rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3.5 hover:border-violet-500/50 transition-colors"
            >
              <div className="flex items-center justify-between text-zinc-500 mb-1">
                <span className="text-[11px]">{card.label}</span>
                <Icon className="h-3.5 w-3.5 text-violet-500" />
              </div>
              <div className="text-xl font-bold text-zinc-900 dark:text-zinc-100">{card.val}</div>
            </button>
          );
        })}
      </div>

      {/* Workspace Launchpad + Recent Execution Feed */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3">
          <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
            Quick Module Access
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs">
            {[
              { id: 'research' as SectionId, title: 'Research Intelligence', sub: 'Wikipedia · arXiv · DuckDuckGo' },
              { id: 'datalab' as SectionId, title: 'Data Lab', sub: 'Profile, Clean & Anomalies' },
              { id: 'documents' as SectionId, title: 'Document Intelligence', sub: 'PDF Tables, Diff & Export' },
              { id: 'developer' as SectionId, title: 'Developer Studio', sub: 'AST Review, Tests & GitHub' },
              { id: 'productivity' as SectionId, title: 'Productivity Hub', sub: 'Tasks, Meetings & Study' },
              { id: 'security' as SectionId, title: 'Security Center', sub: 'ZENITH Guard & RBAC' },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onNavigate(m.id)}
                className="text-left rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-2.5 hover:border-violet-500/50"
              >
                <div className="font-semibold text-zinc-900 dark:text-zinc-100">{m.title}</div>
                <div className="text-[10px] text-zinc-500 mt-0.5">{m.sub}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="lg:col-span-7 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-1.5">
              <Activity className="h-3.5 w-3.5 text-violet-500" /> Recent Persisted Execution Events
            </span>
            <button
              type="button"
              onClick={() => onNavigate('history')}
              className="text-[11px] font-mono text-violet-500 hover:underline"
            >
              View full log
            </button>
          </div>
          {logs.length === 0 ? (
            <div className="text-xs text-zinc-500 py-6 text-center">
              No executions recorded yet. Run a task in AI Command Center or Workflow Studio to see live telemetry.
            </div>
          ) : (
            <div className="space-y-1.5 max-h-64 overflow-y-auto">
              {logs.map((lg) => (
                <div
                  key={lg.id}
                  className="flex items-start justify-between gap-2 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-mono text-[10px] text-zinc-500">
                      {lg.stage} · {lg.agent_name}
                    </div>
                    <div className="text-zinc-800 dark:text-zinc-200 truncate">{lg.message}</div>
                  </div>
                  <StatusBadge value={lg.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const AnalyticsView: React.FC = () => {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [error, setError] = useState('');

  const load = () => {
    setError('');
    api
      .getAnalyticsOverview()
      .then(setData)
      .catch((err: any) => setError(err?.message || 'Failed to load analytics'));
  };

  useEffect(() => {
    load();
  }, []);

  if (!data) {
    return (
      <div className="text-xs text-zinc-500 py-8">
        {error ? <span className="text-red-500">{error}</span> : 'Computing persisted analytics metrics...'}
      </div>
    );
  }

  const k = data.kpis;
  const totalExec = k.successful_executions + k.failed_executions;
  const successRate = totalExec > 0 ? Math.round((k.successful_executions / totalExec) * 100) : 100;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-violet-500" /> Execution Analytics
          </h2>
          <p className="text-xs text-zinc-500">
            All metrics, durations, error counts, and charts are computed strictly from persisted database records.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800"
        >
          Refresh Metrics
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: 'Total Workflows', value: k.total_workflows },
          { label: 'Successful Runs', value: k.successful_executions },
          { label: 'Failed Runs', value: k.failed_executions },
          { label: 'Success Rate', value: `${successRate}%` },
          { label: 'Avg Task Latency', value: k.avg_task_duration_ms !== null ? `${k.avg_task_duration_ms} ms` : '—' },
          { label: 'Active Agents', value: `${k.active_agents}/${k.registered_agents}` },
        ].map((item) => (
          <div
            key={item.label}
            className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3.5"
          >
            <div className="text-[11px] text-zinc-500">{item.label}</div>
            <div className="text-lg font-bold text-zinc-900 dark:text-zinc-100 mt-1">{item.value}</div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {data.charts?.agent_usage_chart && <DataChart chart={data.charts.agent_usage_chart} />}
        {data.charts?.execution_status_chart && <DataChart chart={data.charts.execution_status_chart} />}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4">
          <div className="text-xs font-semibold mb-2">Workflow Performance</div>
          {data.workflow_performance.length === 0 ? (
            <div className="text-xs text-zinc-500 py-4">No workflow runs recorded yet.</div>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="border-b border-zinc-200 dark:border-zinc-800 text-[11px] font-mono text-zinc-500">
                <tr>
                  <th className="py-2">Workflow</th>
                  <th className="py-2">Runs</th>
                  <th className="py-2">Completed</th>
                  <th className="py-2">Failed</th>
                  <th className="py-2">Avg Duration</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                {data.workflow_performance.map((wp) => (
                  <tr key={wp.workflow_id}>
                    <td className="py-2 font-medium">{wp.name}</td>
                    <td className="py-2 font-mono">{wp.runs}</td>
                    <td className="py-2 font-mono text-emerald-500">{wp.completed}</td>
                    <td className="py-2 font-mono text-red-500">{wp.failed}</td>
                    <td className="py-2 font-mono">
                      {wp.avg_duration_ms !== null ? `${wp.avg_duration_ms} ms` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="lg:col-span-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
          <div className="text-xs font-semibold flex items-center gap-1.5">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-500" /> Recent Error & Warning Reports
          </div>
          {data.recent_errors.length === 0 ? (
            <div className="text-xs text-zinc-500 py-4">No runtime errors or warnings logged.</div>
          ) : (
            <div className="space-y-1.5 max-h-56 overflow-y-auto">
              {data.recent_errors.map((err) => (
                <div
                  key={err.id}
                  className="rounded-lg border border-red-500/20 bg-red-500/5 p-2 text-[11px]"
                >
                  <div className="font-mono text-[10px] text-red-400">
                    {err.stage} · {err.agent_name}
                  </div>
                  <div className="text-zinc-700 dark:text-zinc-300 mt-0.5">{err.message}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const SecurityCenterView: React.FC = () => {
  const [sec, setSec] = useState<SecurityOverview | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .getSecurityOverview()
      .then(setSec)
      .catch((err: any) => setError(err?.message || 'Failed to load ZENITH Guard status'));
  }, []);

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
              <Lock className="h-4 w-4 text-violet-500" /> ZENITH Guard Security Telemetry
            </h2>
            <p className="text-xs text-zinc-500">
              RBAC enforcement, Fernet-encrypted credentials, SSRF filtering, prompt-injection alerts, and audit trail.
            </p>
          </div>
          {sec && <StatusBadge value={`ROLE: ${sec.rbac_role.toUpperCase()}`} />}
        </div>

        {error && <div className="text-xs text-red-500">{error}</div>}

        {sec && (
          <>
            <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3">
                <div className="text-[11px] text-zinc-500">Encrypted API Keys</div>
                <div className="text-lg font-bold mt-0.5">{sec.encrypted_provider_keys}</div>
              </div>
              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3">
                <div className="text-[11px] text-zinc-500">Encrypted OAuth Tools</div>
                <div className="text-lg font-bold mt-0.5">{sec.encrypted_oauth_tokens}</div>
              </div>
              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3">
                <div className="text-[11px] text-zinc-500">Rate Limit</div>
                <div className="text-lg font-bold mt-0.5">{sec.rate_limit_per_minute}/min</div>
              </div>
              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3">
                <div className="text-[11px] text-zinc-500">Injection Alerts</div>
                <div className="text-lg font-bold mt-0.5 text-amber-500">{sec.injection_alerts_total}</div>
              </div>
              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3">
                <div className="text-[11px] text-zinc-500">Pending Approvals</div>
                <div className="text-lg font-bold mt-0.5">{sec.pending_approvals_count}</div>
              </div>
            </div>

            {sec.flagged_documents.length > 0 && (
              <div className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 space-y-1.5">
                <div className="text-xs font-semibold text-amber-500">
                  Prompt-Injection Flagged Documents
                </div>
                {sec.flagged_documents.map((d) => (
                  <div key={d.id} className="text-[11px] text-zinc-700 dark:text-zinc-300">
                    <span className="font-mono font-semibold">{d.filename}</span> — {d.warnings_count} warning(s)
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>

      {/* Existing Interactive Permission Policies & Approval Gates */}
      <PermissionsSecurityView />
    </div>
  );
};
