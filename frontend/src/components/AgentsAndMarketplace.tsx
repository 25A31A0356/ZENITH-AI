import React, { useEffect, useState } from 'react';
import {
  ArrowRightLeft,
  Bot,
  Clapperboard,
  Copy,
  ListChecks,
  Search,
  Sparkles,
  Store,
} from 'lucide-react';
import { api } from '../api/client';
import { AgentSpec, AgentTask, LiveEvent, WorkflowTemplate } from '../types/zenith';
import { AgentActivityView, TaskPlannerView } from './ActivityAndPlanner';
import { ContentStudioView } from './ContentStudio';
import { StatusBadge } from './StatusBadge';

export const AIAgentsView: React.FC<{
  activeTask: AgentTask | null;
  liveEvents: LiveEvent[];
  onSelectTask: (t: AgentTask) => void;
}> = ({ activeTask, liveEvents, onSelectTask }) => {
  const [subTab, setSubTab] = useState<'architecture' | 'planner' | 'studio'>('architecture');
  const [specs, setSpecs] = useState<AgentSpec[]>([]);
  const [expanded, setExpanded] = useState<string | null>(null);

  useEffect(() => {
    api
      .listAgents()
      .then((res) => setSpecs(res.agents || []))
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <Bot className="h-4 w-4 text-violet-500" /> AI Agents & Orchestration
          </h2>
          <p className="text-xs text-zinc-500">
            Modular 12+ specialist agents, structured inter-agent collaboration trace, DAG task planner, and Content Studio.
          </p>
        </div>

        <div className="flex gap-1 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-1 text-xs">
          <button
            type="button"
            onClick={() => setSubTab('architecture')}
            className={`inline-flex items-center gap-1 rounded-lg px-3 py-1 ${
              subTab === 'architecture' ? 'bg-zinc-900 text-white dark:bg-violet-600' : 'text-zinc-500'
            }`}
          >
            <Bot className="h-3.5 w-3.5" /> Agents ({specs.filter((s) => s.name !== 'GeneralAssistant').length})
          </button>
          <button
            type="button"
            onClick={() => setSubTab('planner')}
            className={`inline-flex items-center gap-1 rounded-lg px-3 py-1 ${
              subTab === 'planner' ? 'bg-zinc-900 text-white dark:bg-violet-600' : 'text-zinc-500'
            }`}
          >
            <ListChecks className="h-3.5 w-3.5" /> Task Planner
          </button>
          <button
            type="button"
            onClick={() => setSubTab('studio')}
            className={`inline-flex items-center gap-1 rounded-lg px-3 py-1 ${
              subTab === 'studio' ? 'bg-zinc-900 text-white dark:bg-violet-600' : 'text-zinc-500'
            }`}
          >
            <Clapperboard className="h-3.5 w-3.5" /> Content Studio
          </button>
        </div>
      </div>

      {subTab === 'planner' && <TaskPlannerView onTaskCreated={onSelectTask} />}

      {subTab === 'studio' && (
        <ContentStudioView activeTask={activeTask} liveEvents={liveEvents} onTaskUpdated={onSelectTask} />
      )}

      {subTab === 'architecture' && (
        <div className="space-y-4">
          {/* Active Collaboration Handoff Trace */}
          {activeTask && (activeTask.collaboration_trace?.length || 0) > 0 && (
            <div className="rounded-xl border border-violet-500/30 bg-violet-500/5 p-4 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold flex items-center gap-1.5 text-violet-400">
                  <ArrowRightLeft className="h-3.5 w-3.5" /> Multi-Agent Collaboration Trace ({activeTask.id})
                </span>
                <div className="flex items-center gap-2 font-mono text-[11px] text-zinc-500">
                  {activeTask.duration_ms !== undefined && activeTask.duration_ms !== null && (
                    <span>Duration: {activeTask.duration_ms} ms</span>
                  )}
                  {activeTask.verification_report?.consensus_verified !== undefined && (
                    <StatusBadge
                      value={activeTask.verification_report.consensus_verified ? 'CONSENSUS VERIFIED' : 'INCOMPLETE'}
                    />
                  )}
                </div>
              </div>
              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                {activeTask.collaboration_trace!.map((tr, i) => (
                  <div
                    key={i}
                    className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950 px-3 py-1.5 flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <span className="font-mono text-[11px] text-violet-400">
                        {tr.from_agent} → {tr.to_agent}
                      </span>
                      <span className="ml-2 text-zinc-600 dark:text-zinc-300">{tr.summary}</span>
                    </div>
                    <span className="font-mono text-[10px] text-zinc-500 shrink-0">{tr.message_type}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Detailed Agent Specifications */}
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
            {specs
              .filter((s) => s.name !== 'GeneralAssistant')
              .map((sp) => {
                const isOpen = expanded === sp.name;
                return (
                  <div
                    key={sp.name}
                    className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3.5 text-xs space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-zinc-900 dark:text-zinc-100">
                        {sp.name}
                      </span>
                      <StatusBadge value={sp.permission_level || 'READ'} />
                    </div>
                    <p className="text-[11px] text-zinc-500 dark:text-zinc-400">{sp.description}</p>
                    {sp.capabilities && sp.capabilities.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {sp.capabilities.slice(0, 4).map((c) => (
                          <span
                            key={c}
                            className="rounded bg-zinc-100 dark:bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-600 dark:text-zinc-300"
                          >
                            {c}
                          </span>
                        ))}
                      </div>
                    )}
                    <button
                      type="button"
                      onClick={() => setExpanded(isOpen ? null : sp.name)}
                      className="text-[11px] font-mono text-violet-500 hover:underline"
                    >
                      {isOpen ? 'Hide I/O Schemas' : 'Inspect Tools & Schemas'}
                    </button>
                    {isOpen && (
                      <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-2 text-[10px] font-mono space-y-1">
                        <div>Allowed Tools: {(sp.allowed_tools || []).join(', ') || 'none'}</div>
                        <div>Input Schema: {JSON.stringify(sp.input_schema || {})}</div>
                        <div>Output Schema: {JSON.stringify(sp.output_schema || {})}</div>
                      </div>
                    )}
                  </div>
                );
              })}
          </div>

          {/* Live Task Selection & Step Telemetry */}
          <AgentActivityView activeTask={activeTask} liveEvents={liveEvents} onSelectTask={onSelectTask} />
        </div>
      )}
    </div>
  );
};

export const WorkflowMarketplaceView: React.FC<{
  onClonedToStudio: (workflowId: string) => void;
}> = ({ onClonedToStudio }) => {
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [category, setCategory] = useState('all');
  const [search, setSearch] = useState('');
  const [cloningId, setCloningId] = useState<string | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .getWorkflowCatalog()
      .then((res) => setTemplates(res.templates || []))
      .catch((err: any) => setError(err?.message || 'Failed to load Workflow Marketplace'));
  }, []);

  const categories = ['all', ...Array.from(new Set(templates.map((t) => t.category || 'general')))];

  const visible = templates.filter((t) => {
    const matchCat = category === 'all' || (t.category || 'general') === category;
    const q = search.trim().toLowerCase();
    const matchSearch =
      !q ||
      t.name.toLowerCase().includes(q) ||
      t.description.toLowerCase().includes(q) ||
      (t.agents || []).some((a) => a.toLowerCase().includes(q));
    return matchCat && matchSearch;
  });

  const cloneTemplate = async (templateId: string) => {
    setCloningId(templateId);
    setError('');
    try {
      const wf = await api.cloneMarketplaceTemplate(templateId);
      onClonedToStudio(wf.id);
    } catch (err: any) {
      setError(err?.message || 'Failed to clone template');
    } finally {
      setCloningId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <Store className="h-4 w-4 text-violet-500" /> Workflow Marketplace
          </h2>
          <p className="text-xs text-zinc-500">
            Production workflow blueprints ready to clone, inspect, customize, and execute in Workflow Studio.
          </p>
        </div>
        <div className="relative w-64">
          <Search className="h-3.5 w-3.5 absolute left-2.5 top-2.5 text-zinc-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search templates or agents..."
            className="w-full rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 pl-8 pr-3 py-1.5 text-xs"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          {error}
        </div>
      )}

      <div className="flex flex-wrap gap-1.5 text-xs">
        {categories.map((cat) => (
          <button
            key={cat}
            type="button"
            onClick={() => setCategory(cat)}
            className={`rounded-lg px-2.5 py-1 capitalize border ${
              category === cat
                ? 'bg-zinc-900 text-white border-zinc-900 dark:bg-violet-600 dark:border-violet-600'
                : 'border-zinc-300 dark:border-zinc-700 text-zinc-600 dark:text-zinc-300'
            }`}
          >
            {cat}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {visible.map((tpl) => (
          <div
            key={tpl.id}
            className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 flex flex-col justify-between gap-3 text-xs"
          >
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-sm text-zinc-900 dark:text-zinc-100">{tpl.name}</span>
                <StatusBadge value={(tpl.category || tpl.trigger_type).toUpperCase()} />
              </div>
              <p className="text-[11px] text-zinc-600 dark:text-zinc-400 leading-relaxed">{tpl.description}</p>

              {(tpl.agents || []).length > 0 && (
                <div className="flex flex-wrap gap-1">
                  {tpl.agents!.map((ag) => (
                    <span
                      key={ag}
                      className="rounded bg-violet-500/10 border border-violet-500/30 px-1.5 py-0.5 font-mono text-[10px] text-violet-400"
                    >
                      {ag}
                    </span>
                  ))}
                </div>
              )}

              {(tpl.input_requirements || []).length > 0 && (
                <div className="text-[11px] text-zinc-500">
                  <strong className="text-zinc-700 dark:text-zinc-300">Inputs:</strong>{' '}
                  {tpl.input_requirements!.join(', ')}
                </div>
              )}

              {tpl.expected_output && (
                <div className="text-[11px] text-zinc-500">
                  <strong className="text-zinc-700 dark:text-zinc-300">Output:</strong> {tpl.expected_output}
                </div>
              )}
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-zinc-200 dark:border-zinc-800">
              <div className="flex flex-wrap gap-1">
                {(tpl.permissions || ['READ']).map((p) => (
                  <StatusBadge key={p} value={p} />
                ))}
                <span className="font-mono text-[10px] text-zinc-500 self-center ml-1">
                  {tpl.nodes?.length || 0} nodes
                </span>
              </div>
              <button
                type="button"
                disabled={cloningId === tpl.id}
                onClick={() => cloneTemplate(tpl.id)}
                className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 text-white dark:bg-violet-600 px-3 py-1.5 text-xs font-medium hover:opacity-90 disabled:opacity-50"
              >
                <Copy className="h-3.5 w-3.5" />
                {cloningId === tpl.id ? 'Cloning...' : 'Clone & Open'}
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};
