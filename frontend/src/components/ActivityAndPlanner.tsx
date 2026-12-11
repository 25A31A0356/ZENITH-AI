import React, { useEffect, useState } from 'react';
import { Activity, Check, Play, Plus, RefreshCw, Square, X } from 'lucide-react';
import { api } from '../api/client';
import { AgentTask, LiveEvent } from '../types/zenith';
import { StatusBadge } from './StatusBadge';

export const AgentActivityView: React.FC<{
  activeTask: AgentTask | null;
  liveEvents: LiveEvent[];
  onSelectTask: (t: AgentTask) => void;
}> = ({ activeTask, liveEvents, onSelectTask }) => {
  const [agents, setAgents] = useState<Array<{ name: string; description: string }>>([]);
  const [tasks, setTasks] = useState<AgentTask[]>([]);

  const load = async () => {
    const [aRes, tRes] = await Promise.all([api.listAgents(), api.listTasks()]);
    setAgents(aRes.agents);
    setTasks(tRes.tasks);
    if (!activeTask && tRes.tasks.length > 0) {
      const full = await api.getTask(tRes.tasks[0].id);
      onSelectTask(full);
    }
  };

  useEffect(() => {
    load().catch(() => {});
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
            Agent Activity
          </h2>
          <p className="text-xs text-zinc-500">
            Active modular agents, step execution progress, tool usage, and independent verification.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {/* Specialized Agents Roster */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
        {agents
          .filter((a) => a.name !== 'GeneralAssistant')
          .map((a) => {
            const isWorking = activeTask?.steps?.some(
              (s) => s.selected_agent === a.name && s.status === 'RUNNING'
            );
            const usedInTask = activeTask?.selected_agents?.includes(a.name);
            return (
              <div
                key={a.name}
                className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3.5"
              >
                <div className="flex items-center justify-between mb-1.5">
                  <span className="text-xs font-semibold font-mono text-zinc-900 dark:text-zinc-100">
                    {a.name}
                  </span>
                  <StatusBadge value={isWorking ? 'RUNNING' : usedInTask ? 'COMPLETED' : 'PENDING'} />
                </div>
                <p className="text-[11px] text-zinc-500 dark:text-zinc-400 line-clamp-2">
                  {a.description}
                </p>
              </div>
            );
          })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* Recent Tasks */}
        <div className="lg:col-span-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2 max-h-[55vh] overflow-y-auto">
          <div className="text-xs font-semibold text-zinc-800 dark:text-zinc-200 mb-2">
            Recent Agent Tasks
          </div>
          {tasks.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={async () => onSelectTask(await api.getTask(t.id))}
              className={`w-full text-left rounded-lg border p-3 transition-colors ${
                activeTask?.id === t.id
                  ? 'border-zinc-900 dark:border-zinc-200 bg-zinc-50 dark:bg-zinc-950'
                  : 'border-zinc-200 dark:border-zinc-800 hover:bg-zinc-50 dark:hover:bg-zinc-800/60'
              }`}
            >
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="font-mono text-[11px] text-zinc-500">{t.id}</span>
                <StatusBadge value={t.status} />
              </div>
              <div className="text-xs font-medium text-zinc-900 dark:text-zinc-100 truncate">
                {t.goal}
              </div>
            </button>
          ))}
        </div>

        {/* Live Telemetry & Selected Task Steps */}
        <div className="lg:col-span-7 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-4 max-h-[55vh] overflow-y-auto">
          {activeTask ? (
            <>
              <div className="flex items-center justify-between">
                <div>
                  <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                    {activeTask.actual_objective || activeTask.goal}
                  </div>
                  <div className="text-[11px] font-mono text-zinc-500">
                    {activeTask.provider} · {activeTask.model_name} · {activeTask.execution_mode}
                  </div>
                </div>
                <StatusBadge value={activeTask.status} />
              </div>
              <div className="space-y-2">
                {(activeTask.steps || []).map((s) => (
                  <div
                    key={s.id}
                    className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium">
                        Step {s.step_order} · {s.selected_agent}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <StatusBadge value={s.verification_status} />
                        <StatusBadge value={s.status} />
                      </div>
                    </div>
                    <div className="text-zinc-600 dark:text-zinc-400">{s.description}</div>
                    {s.result?.summary && (
                      <div className="text-[11px] text-zinc-500 pt-1 border-t border-zinc-200 dark:border-zinc-800">
                        {s.result.summary}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="text-xs text-zinc-500">Select a task to inspect its step timeline.</div>
          )}

          <div className="pt-3 border-t border-zinc-200 dark:border-zinc-800">
            <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-700 dark:text-zinc-300 mb-2">
              <Activity className="h-3.5 w-3.5" /> Real-Time SSE Event Stream
            </div>
            <div className="space-y-1 max-h-36 overflow-y-auto font-mono text-[11px]">
              {liveEvents.length === 0 && (
                <div className="text-zinc-500">Listening for live orchestrator events...</div>
              )}
              {liveEvents.slice(0, 15).map((ev, i) => (
                <div key={i} className="text-zinc-600 dark:text-zinc-400 truncate">
                  [{ev.type}] {ev.payload?.message || ev.payload?.task_id || JSON.stringify(ev.payload)}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};

export const TaskPlannerView: React.FC<{ onTaskCreated: (t: AgentTask) => void }> = ({
  onTaskCreated,
}) => {
  const [goal, setGoal] = useState('');
  const [mode, setMode] = useState<'adaptive' | 'sequential' | 'parallel'>('adaptive');
  const [plannedTask, setPlannedTask] = useState<AgentTask | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const createPlanOnly = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goal.trim()) return;
    setBusy(true);
    setError('');
    try {
      const task = await api.runTask({
        goal: goal.trim(),
        execution_mode: mode,
        execute_immediately: false,
      });
      setPlannedTask(task);
      onTaskCreated(task);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const executePlanned = async () => {
    if (!plannedTask) return;
    setBusy(true);
    try {
      const updated = await api.executeTask(plannedTask.id);
      setPlannedTask(updated);
      onTaskCreated(updated);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const decideApproval = async (decision: 'approve' | 'reject') => {
    if (!plannedTask) return;
    setBusy(true);
    try {
      const updated = await api.approveTask(plannedTask.id, decision);
      setPlannedTask(updated);
      onTaskCreated(updated);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const cancelPlanned = async () => {
    if (!plannedTask) return;
    setBusy(true);
    try {
      const updated = await api.cancelTask(plannedTask.id);
      setPlannedTask(updated);
      onTaskCreated(updated);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">Task Planner</h2>
        <p className="text-xs text-zinc-500">
          Generate and inspect structured DAG execution plans with dependencies, agents, tools, and permissions before execution.
        </p>
      </div>

      <form
        onSubmit={createPlanOnly}
        className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 flex flex-wrap gap-2"
      >
        <input
          type="text"
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          placeholder="e.g., Research suitable AI internships and create a shortlist"
          className="flex-1 min-w-[240px] rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-sm"
        />
        <select
          value={mode}
          onChange={(e) => setMode(e.target.value as any)}
          className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-xs"
        >
          <option value="adaptive">Adaptive Mode</option>
          <option value="sequential">Sequential Mode</option>
          <option value="parallel">Parallel Safe Mode</option>
        </select>
        <button
          type="submit"
          disabled={busy || !goal.trim()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-4 py-2 text-xs font-medium"
        >
          <Plus className="h-3.5 w-3.5" /> Generate Inspectable Plan
        </button>
      </form>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-600 dark:text-red-300">
          {error}
        </div>
      )}

      {plannedTask && (
        <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
                {plannedTask.actual_objective}
              </div>
              <div className="text-xs font-mono text-zinc-500">
                {plannedTask.id} · Intent: {plannedTask.intent_category}
              </div>
            </div>
            <div className="flex items-center gap-2">
              <StatusBadge value={plannedTask.status} />
              {plannedTask.status === 'PENDING' && (
                <button
                  type="button"
                  onClick={executePlanned}
                  disabled={busy}
                  className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1.5 text-xs font-medium"
                >
                  <Play className="h-3.5 w-3.5" /> Approve & Execute Plan
                </button>
              )}
              {plannedTask.status === 'AWAITING_APPROVAL' && (
                <>
                  <button
                    type="button"
                    onClick={() => decideApproval('approve')}
                    className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1.5 text-xs"
                  >
                    <Check className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => decideApproval('reject')}
                    className="inline-flex items-center gap-1 rounded-lg border border-zinc-400 px-3 py-1.5 text-xs"
                  >
                    <X className="h-3.5 w-3.5" /> Reject
                  </button>
                </>
              )}
              {['PENDING', 'RUNNING', 'AWAITING_APPROVAL'].includes(plannedTask.status) && (
                <button
                  type="button"
                  onClick={cancelPlanned}
                  className="inline-flex items-center gap-1 rounded-lg border border-red-500/40 px-3 py-1.5 text-xs text-red-600 dark:text-red-300"
                >
                  <Square className="h-3.5 w-3.5" /> Cancel
                </button>
              )}
            </div>
          </div>

          <div className="space-y-2">
            {(plannedTask.steps || []).map((s) => (
              <div
                key={s.id}
                className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3 flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div className="space-y-0.5">
                  <div className="font-medium text-zinc-900 dark:text-zinc-100">
                    {s.step_order}. [{s.selected_agent}] {s.description}
                  </div>
                  <div className="font-mono text-[11px] text-zinc-500">
                    ID: {s.id} · Deps: {s.dependencies.length ? s.dependencies.join(', ') : 'none'} · Tools:{' '}
                    {s.selected_tools.length ? s.selected_tools.join(', ') : 'none'}
                  </div>
                </div>
                <div className="flex items-center gap-1.5">
                  <StatusBadge value={s.permission_level} />
                  <StatusBadge value={s.verification_status} />
                  <StatusBadge value={s.status} />
                </div>
              </div>
            ))}
          </div>

          {plannedTask.final_response && (
            <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-3 text-xs whitespace-pre-wrap bg-zinc-50 dark:bg-zinc-950">
              {plannedTask.final_response}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
