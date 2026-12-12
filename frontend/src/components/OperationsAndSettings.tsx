import React, { useEffect, useState } from 'react';
import { Check, Cpu, HeartPulse, History, Shield, X } from 'lucide-react';
import { api } from '../api/client';
import {
  ApprovalRequest,
  ExecutionLog,
  ModelConfig,
  PermissionPolicy,
  SystemHealth,
} from '../types/zenith';
import { StatusBadge } from './StatusBadge';

export const ExecutionHistoryView: React.FC = () => {
  const [logs, setLogs] = useState<ExecutionLog[]>([]);
  const [filter, setFilter] = useState('');

  useEffect(() => {
    api
      .listExecutions()
      .then((res) => setLogs(res.logs))
      .catch(() => {});
  }, []);

  const visible = logs.filter(
    (l) =>
      !filter ||
      l.agent_name.toLowerCase().includes(filter.toLowerCase()) ||
      l.stage.toLowerCase().includes(filter.toLowerCase()) ||
      l.message.toLowerCase().includes(filter.toLowerCase())
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <History className="h-4 w-4" /> Execution History & Audit Logs
          </h2>
          <p className="text-xs text-zinc-500">
            Complete audit trail across pipeline stages, tools, permissions, and verification.
          </p>
        </div>
        <input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter by stage, agent, or message..."
          className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-1.5 text-xs w-64"
        />
      </div>

      <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="border-b border-zinc-200 dark:border-zinc-800 text-[11px] font-mono text-zinc-500">
            <tr>
              <th className="p-3">Stage</th>
              <th className="p-3">Agent</th>
              <th className="p-3">Tool</th>
              <th className="p-3">Permission</th>
              <th className="p-3">Message</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
            {visible.map((lg) => (
              <tr key={lg.id} className="hover:bg-zinc-50 dark:hover:bg-zinc-950/60">
                <td className="p-3 font-mono text-[11px]">{lg.stage}</td>
                <td className="p-3 font-medium">{lg.agent_name}</td>
                <td className="p-3 font-mono text-[11px] text-zinc-500">{lg.tool_id || '—'}</td>
                <td className="p-3">
                  <StatusBadge value={lg.permission_level} />
                </td>
                <td className="p-3 text-zinc-700 dark:text-zinc-300">{lg.message}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export const ModelSettingsView: React.FC = () => {
  const [models, setModels] = useState<ModelConfig[]>([]);
  const [apiKeys, setApiKeys] = useState<Record<string, string>>({});
  const [modelEdits, setModelEdits] = useState<Record<string, string>>({});
  const [statusMsg, setStatusMsg] = useState('');

  const load = async () => {
    const res = await api.listModels();
    setModels(res.models);
    const edits: Record<string, string> = {};
    for (const m of res.models) edits[m.provider] = m.model_name;
    setModelEdits(edits);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const saveAndActivate = async (m: ModelConfig, activate: boolean) => {
    setStatusMsg('');
    const res = await api.updateModel({
      provider: m.provider,
      model_name: modelEdits[m.provider] || m.model_name,
      base_url: m.base_url,
      api_key: apiKeys[m.provider] || undefined,
      temperature: m.temperature,
      max_tokens: m.max_tokens,
      activate,
    });
    setApiKeys((prev) => ({ ...prev, [m.provider]: '' }));
    setStatusMsg(`Updated ${res.provider} (${res.model_name}).`);
    await load();
  };

  const runTest = async (m: ModelConfig) => {
    setStatusMsg('Testing connectivity...');
    const res = await api.testModel({
      provider: m.provider,
      model_name: modelEdits[m.provider] || m.model_name,
      api_key: apiKeys[m.provider] || undefined,
    });
    setStatusMsg(res.message);
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
          <Cpu className="h-4 w-4" /> Model Provider Settings
        </h2>
        <p className="text-xs text-zinc-500">
          Configure provider-independent LLM backends (Deterministic Local, Gemini, OpenAI, Groq, Ollama). API keys are stored encrypted server-side and never sent back to the browser.
        </p>
      </div>

      {statusMsg && (
        <div className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-900 px-3 py-2 text-xs">
          {statusMsg}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {models.map((m) => (
          <div
            key={m.id}
            className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3"
          >
            <div className="flex items-center justify-between">
              <div>
                <div className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                  {m.display_name}
                </div>
                <div className="text-[11px] font-mono text-zinc-500">{m.provider}</div>
              </div>
              <StatusBadge value={m.is_active ? 'connected' : 'PENDING'} />
            </div>

            <div className="space-y-2">
              <input
                value={modelEdits[m.provider] || ''}
                onChange={(e) => setModelEdits({ ...modelEdits, [m.provider]: e.target.value })}
                placeholder="Model name"
                className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-1.5 text-xs font-mono"
              />
              {['gemini', 'openai', 'groq'].includes(m.provider) && (
                <input
                  type="password"
                  value={apiKeys[m.provider] || ''}
                  onChange={(e) => setApiKeys({ ...apiKeys, [m.provider]: e.target.value })}
                  placeholder={m.has_api_key ? `Saved (${m.masked_api_key}) — paste to rotate` : 'Paste API key (stored server-side only)'}
                  className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-1.5 text-xs font-mono"
                />
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => saveAndActivate(m, true)}
                className="rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1.5 text-xs font-medium"
              >
                Save & Activate
              </button>
              <button
                type="button"
                onClick={() => runTest(m)}
                className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 text-xs"
              >
                Test Connection
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export const PermissionsSecurityView: React.FC = () => {
  const [policies, setPolicies] = useState<PermissionPolicy[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRequest[]>([]);
  const [error, setError] = useState('');

  const load = async () => {
    const res = await api.listPermissions();
    setPolicies(res.policies);
    setApprovals(res.approvals);
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  const togglePolicy = async (p: PermissionPolicy) => {
    setError('');
    try {
      await api.updatePermission(p.level, {
        auto_allow: !p.auto_allow,
        requires_approval: p.level === 'RESTRICTED' ? true : p.auto_allow,
      });
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const resolveApproval = async (a: ApprovalRequest, decision: 'approve' | 'reject') => {
    if (!a.task_id) return;
    await api.approveTask(a.task_id, decision, '', a.id);
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
          <Shield className="h-4 w-4" /> Permissions & Security Controls
        </h2>
        <p className="text-xs text-zinc-500">
          Least-privilege execution policies and pending human-in-the-loop approval checkpoints.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {policies.map((p) => (
          <div
            key={p.level}
            className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 flex items-start justify-between gap-3"
          >
            <div className="space-y-1">
              <StatusBadge value={p.level} />
              <p className="text-xs text-zinc-600 dark:text-zinc-400">{p.description}</p>
            </div>
            <button
              type="button"
              disabled={p.level === 'RESTRICTED'}
              onClick={() => togglePolicy(p)}
              className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 text-xs disabled:opacity-50"
            >
              {p.requires_approval ? 'Approval Required' : 'Auto-Allow'}
            </button>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
        <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
          Approval Requests
        </div>
        {approvals.length === 0 && (
          <p className="text-xs text-zinc-500">No approval requests recorded yet.</p>
        )}
        {approvals.map((a) => (
          <div
            key={a.id}
            className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
          >
            <div>
              <div className="font-medium text-zinc-900 dark:text-zinc-100">{a.action_summary}</div>
              <div className="font-mono text-[11px] text-zinc-500">
                {a.tool_id} · {a.permission_level}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <StatusBadge value={a.status} />
              {a.status === 'PENDING' && (
                <>
                  <button
                    type="button"
                    onClick={() => resolveApproval(a, 'approve')}
                    className="inline-flex items-center gap-1 rounded bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-2.5 py-1 text-xs"
                  >
                    <Check className="h-3 w-3" /> Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => resolveApproval(a, 'reject')}
                    className="inline-flex items-center gap-1 rounded border border-zinc-400 px-2.5 py-1 text-xs"
                  >
                    <X className="h-3 w-3" /> Reject
                  </button>
                </>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export const SystemHealthView: React.FC<{ sseConnected: boolean }> = ({ sseConnected }) => {
  const [health, setHealth] = useState<SystemHealth | null>(null);

  useEffect(() => {
    api
      .getHealth()
      .then(setHealth)
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
          <HeartPulse className="h-4 w-4" /> System Health
        </h2>
        <p className="text-xs text-zinc-500">
          Real-time runtime diagnostics, database dialect, active AI provider, and tool telemetry.
        </p>
      </div>

      {health && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-1">
            <div className="text-[11px] font-mono text-zinc-500">BACKEND STATUS</div>
            <div className="text-lg font-semibold capitalize">{health.status}</div>
            <div className="text-xs text-zinc-500">v{health.version} · {health.environment}</div>
          </div>
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-1">
            <div className="text-[11px] font-mono text-zinc-500">DATABASE</div>
            <div className="text-lg font-semibold uppercase">{health.database.dialect}</div>
            <div className="text-xs text-zinc-500">
              {health.database.connected ? 'Connected' : 'Degraded'}
            </div>
          </div>
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-1">
            <div className="text-[11px] font-mono text-zinc-500">ACTIVE MODEL</div>
            <div className="text-sm font-semibold truncate">{health.active_model.model_name}</div>
            <div className="text-xs text-zinc-500">Provider: {health.active_model.provider}</div>
          </div>
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-1">
            <div className="text-[11px] font-mono text-zinc-500">METRICS & STREAM</div>
            <div className="text-sm font-semibold">
              {health.metrics.total_tasks} tasks · {health.metrics.uploaded_documents} docs
            </div>
            <div className="text-xs text-zinc-500">
              SSE: {sseConnected ? 'Connected' : 'Reconnecting'} · Tools: {health.metrics.connected_tools} live / {health.metrics.simulated_tools} sim
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const SettingsView: React.FC<{ sseConnected: boolean }> = ({ sseConnected }) => (
  <div className="space-y-8">
    <SystemHealthView sseConnected={sseConnected} />
    <div className="border-t border-zinc-200 dark:border-zinc-800 pt-6">
      <ModelSettingsView />
    </div>
  </div>
);
