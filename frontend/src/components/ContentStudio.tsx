import React, { useEffect, useState } from 'react';
import {
  BarChart3,
  Check,
  CheckCircle2,
  CircleDashed,
  Clapperboard,
  Film,
  Loader2,
  Play,
  ShieldAlert,
  Sparkles,
  Square,
  UploadCloud,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { AgentTask, LiveEvent, ToolItem } from '../types/zenith';
import { StatusBadge } from './StatusBadge';
import { DataChart } from './DataChart';

interface ContentStudioProps {
  activeTask: AgentTask | null;
  liveEvents: LiveEvent[];
  onTaskUpdated: (task: AgentTask) => void;
}

const CREATOR_TOOL_IDS = ['google_flow', 'youtube_upload', 'youtube_studio_analytics'];
const TERMINAL_STATES = new Set(['COMPLETED', 'FAILED', 'CANCELLED']);

export const ContentStudioView: React.FC<ContentStudioProps> = ({
  activeTask,
  liveEvents,
  onTaskUpdated,
}) => {
  const [topic, setTopic] = useState('');
  const [duration, setDuration] = useState<'5' | '10' | '15'>('10');
  const [aspect, setAspect] = useState<'16:9' | '9:16'>('16:9');
  const [tools, setTools] = useState<ToolItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const loadTools = async () => {
    try {
      const res = await api.listTools();
      setTools(res.tools.filter((t: ToolItem) => CREATOR_TOOL_IDS.includes(t.id)));
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadTools();
  }, []);

  // Poll / react to SSE while creator task is running
  useEffect(() => {
    if (!activeTask || TERMINAL_STATES.has(activeTask.status) || activeTask.status === 'AWAITING_APPROVAL') {
      return;
    }
    const timer = window.setInterval(async () => {
      try {
        const fresh = await api.getTask(activeTask.id);
        onTaskUpdated(fresh);
        if (TERMINAL_STATES.has(fresh.status) || fresh.status === 'AWAITING_APPROVAL') {
          setBusy(false);
        }
      } catch {
        // ignore transient errors
      }
    }, 450);
    return () => window.clearInterval(timer);
  }, [activeTask?.id, activeTask?.status]);

  useEffect(() => {
    if (!activeTask || TERMINAL_STATES.has(activeTask.status) || liveEvents.length === 0) return;
    if (liveEvents[0]?.payload?.task_id === activeTask.id) {
      api
        .getTask(activeTask.id)
        .then((fresh) => {
          onTaskUpdated(fresh);
          if (TERMINAL_STATES.has(fresh.status) || fresh.status === 'AWAITING_APPROVAL') {
            setBusy(false);
          }
        })
        .catch(() => {});
    }
  }, [liveEvents]);

  const disconnectedCreatorTools = tools.filter((t) => t.connection.status === 'disconnected');

  const enableSimulatedSuite = async () => {
    setError('');
    setBusy(true);
    try {
      for (const tid of CREATOR_TOOL_IDS) {
        await api.connectTool({ tool_id: tid, use_simulated: true });
      }
      await loadTools();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const launchPipeline = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim() || busy) return;
    setError('');
    setBusy(true);
    const goal = `Create and publish a ${duration}s ${aspect === '9:16' ? 'vertical YouTube Short' : '16:9 YouTube'} AI video via Google Flow about ${topic.trim()}, add ChatGPT titles and description, and show YouTube Studio analytics`;
    try {
      const task = await api.runTask({
        goal,
        execution_mode: 'sequential',
        execute_immediately: true,
        background: true,
      });
      onTaskUpdated(task);
    } catch (err: any) {
      setError(err.message);
      setBusy(false);
    }
  };

  const handleApproval = async (decision: 'approve' | 'reject') => {
    if (!activeTask) return;
    setBusy(true);
    try {
      const updated = await api.approveTask(activeTask.id, decision);
      onTaskUpdated(updated);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async () => {
    if (!activeTask) return;
    setBusy(true);
    try {
      const updated = await api.cancelTask(activeTask.id);
      onTaskUpdated(updated);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const creatorTask =
    activeTask && activeTask.intent_category === 'content_creator' ? activeTask : null;
  const steps = creatorTask?.steps || [];
  const briefStep = steps.find((s) => s.step_order === 1)?.result;
  const flowStep = steps.find((s) => s.step_order === 2)?.result;
  const ytStep = steps.find((s) => s.step_order === 3)?.result;
  const metaStep = steps.find((s) => s.step_order === 4)?.result;
  const studioStep = steps.find((s) => s.step_order === 5)?.result;

  return (
    <div className="space-y-5 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <Clapperboard className="h-4 w-4" /> Content Creator Studio
          </h2>
          <p className="text-xs text-zinc-500">
            Central Orchestrator commanding ChatGPT Strategist, Google Flow Video Generator, YouTube Publisher, and Google/YouTube Studio Analytics.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {tools.map((t) => (
            <span
              key={t.id}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 px-2.5 py-1 text-[11px]"
            >
              <span className="font-mono">{t.id}</span>
              <StatusBadge value={t.connection.status} />
            </span>
          ))}
        </div>
      </div>

      {disconnectedCreatorTools.length > 0 && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-amber-800 dark:text-amber-200 space-y-0.5">
            <div className="font-semibold">
              {disconnectedCreatorTools.length} Creator integration(s) are currently disconnected
            </div>
            <div>
              Configure live Gemini/YouTube OAuth keys in <span className="font-mono">.env</span>, or enable Simulated Creator Mode to run the full end-to-end demo safely.
            </div>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={enableSimulatedSuite}
            className="rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3.5 py-2 text-xs font-medium hover:opacity-90"
          >
            Enable Creator Sim Mode
          </button>
        </div>
      )}

      {/* Goal Input Card */}
      <form
        onSubmit={launchPipeline}
        className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 grid grid-cols-1 md:grid-cols-12 gap-3 items-center"
      >
        <input
          type="text"
          required
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="Video topic (e.g., How AI Agents Collaborate to Automate Workflows)..."
          className="md:col-span-6 rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3.5 py-2.5 text-sm"
        />
        <select
          value={duration}
          onChange={(e) => setDuration(e.target.value as any)}
          className="md:col-span-2 rounded-xl border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-2.5 text-xs"
        >
          <option value="5">5 seconds</option>
          <option value="10">10 seconds</option>
          <option value="15">15 seconds</option>
        </select>
        <select
          value={aspect}
          onChange={(e) => setAspect(e.target.value as any)}
          className="md:col-span-2 rounded-xl border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-2.5 text-xs"
        >
          <option value="16:9">16:9 YouTube</option>
          <option value="9:16">9:16 Short</option>
        </select>
        <button
          type="submit"
          disabled={busy || !topic.trim()}
          className="md:col-span-2 inline-flex items-center justify-center gap-1.5 rounded-xl bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-4 py-2.5 text-xs font-semibold hover:opacity-90 disabled:opacity-40"
        >
          <Play className="h-3.5 w-3.5" /> Start Pipeline
        </button>
      </form>

      {error && (
        <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-600 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Live 6-Stage Command Chain */}
      {creatorTask && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                Orchestrator Command Chain ({creatorTask.id})
              </div>
              <div className="flex items-center gap-2">
                {['PENDING', 'PLANNING', 'RUNNING', 'AWAITING_APPROVAL', 'VERIFYING'].includes(
                  creatorTask.status
                ) && (
                  <button
                    type="button"
                    onClick={handleCancel}
                    className="inline-flex items-center gap-1 rounded-md border border-red-500/40 px-2.5 py-1 text-xs text-red-600 dark:text-red-300"
                  >
                    <Square className="h-3 w-3" /> Stop
                  </button>
                )}
                <StatusBadge value={creatorTask.status} />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
              {steps.map((s) => (
                <div
                  key={s.id}
                  className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold flex items-center gap-1.5">
                      {s.status === 'RUNNING' ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : s.status === 'COMPLETED' ? (
                        <CheckCircle2 className="h-3.5 w-3.5" />
                      ) : (
                        <CircleDashed className="h-3.5 w-3.5 text-zinc-400" />
                      )}
                      {s.step_order}. {s.selected_agent}
                    </span>
                    <StatusBadge value={s.status} />
                  </div>
                  <div className="text-zinc-500 line-clamp-2">{s.description}</div>
                </div>
              ))}
            </div>

            {creatorTask.status === 'AWAITING_APPROVAL' && (
              <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2 text-xs text-amber-800 dark:text-amber-200">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  <span>
                    YouTube Publisher requires your confirmation before posting the Google Flow video to YouTube.
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleApproval('approve')}
                    className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1.5 text-xs font-medium"
                  >
                    <Check className="h-3.5 w-3.5" /> Approve & Publish
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleApproval('reject')}
                    className="inline-flex items-center gap-1 rounded-lg border border-zinc-400 px-3 py-1.5 text-xs"
                  >
                    <X className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Structured Deliverables Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Step 1: ChatGPT Brief */}
            {briefStep?.brief && (
              <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <Sparkles className="h-4 w-4" /> 1. ChatGPT Brief & Google Flow Prompt
                </div>
                <div className="text-xs text-zinc-600 dark:text-zinc-300">
                  <span className="font-semibold">Prompt:</span> {briefStep.visual_prompt}
                </div>
                <ul className="text-xs text-zinc-500 space-y-1 list-disc pl-4">
                  {(briefStep.brief.script_outline || []).map((line: string, i: number) => (
                    <li key={i}>{line}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Step 2: Google Flow Video */}
            {flowStep?.video_path && (
              <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-xs font-semibold">
                    <Film className="h-4 w-4" /> 2. Google Flow Video Artifact
                  </span>
                  {flowStep.simulated && <StatusBadge value="simulated" />}
                </div>
                <div className="text-xs font-mono text-zinc-600 dark:text-zinc-300">
                  {flowStep.video_path} · {flowStep.duration_seconds}s · {flowStep.aspect_ratio} ·{' '}
                  {flowStep.resolution}
                </div>
                <div className="space-y-1">
                  {(flowStep.scenes || []).map((sc: any, i: number) => (
                    <div
                      key={i}
                      className="rounded-lg bg-zinc-50 dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800 px-2.5 py-1.5 text-xs"
                    >
                      <span className="font-mono text-zinc-400 mr-1.5">{sc.second}</span>
                      <span className="font-medium">{sc.shot}:</span> {sc.visual}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Step 3 & 4: YouTube Post + ChatGPT Titles/Description */}
            {(ytStep?.video_id || metaStep?.metadata) && (
              <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-xs font-semibold">
                    <UploadCloud className="h-4 w-4" /> 3 & 4. YouTube Post + ChatGPT SEO Pack
                  </span>
                  {ytStep?.simulated && <StatusBadge value="simulated" />}
                </div>
                {ytStep?.youtube_url && (
                  <div className="text-xs font-mono text-zinc-600 dark:text-zinc-300">
                    Video URL: {ytStep.youtube_url} ({ytStep.privacy_status})
                  </div>
                )}
                {metaStep?.metadata && (
                  <div className="space-y-1.5 text-xs">
                    <div>
                      <span className="font-semibold">Best Title:</span> {metaStep.metadata.best_title}
                    </div>
                    <div className="text-zinc-500">
                      Alternatives: {(metaStep.metadata.alternative_titles || []).join(' | ')}
                    </div>
                    <div className="rounded-lg bg-zinc-50 dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800 p-2.5 whitespace-pre-wrap text-[11px]">
                      {metaStep.metadata.seo_description}
                    </div>
                    <div className="font-mono text-[11px] text-zinc-500">
                      Tags: {(metaStep.metadata.tags || []).join(', ')}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Step 5: Google / YouTube Studio Analytics */}
            {studioStep?.metrics && (
              <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="flex items-center gap-2 text-xs font-semibold">
                    <BarChart3 className="h-4 w-4" /> 5. Google / YouTube Studio Analytics
                  </span>
                  {studioStep.simulated && <StatusBadge value="simulated" />}
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                  <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-2">
                    <div className="text-[10px] font-mono text-zinc-400">VIEWS</div>
                    <div className="text-base font-semibold">{studioStep.metrics.views}</div>
                  </div>
                  <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-2">
                    <div className="text-[10px] font-mono text-zinc-400">IMPRESSIONS</div>
                    <div className="text-base font-semibold">{studioStep.metrics.impressions}</div>
                  </div>
                  <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-2">
                    <div className="text-[10px] font-mono text-zinc-400">CTR</div>
                    <div className="text-base font-semibold">{studioStep.metrics.ctr_percent}%</div>
                  </div>
                  <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-2">
                    <div className="text-[10px] font-mono text-zinc-400">WATCH TIME</div>
                    <div className="text-base font-semibold">{studioStep.metrics.watch_time_hours}h</div>
                  </div>
                  <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-2">
                    <div className="text-[10px] font-mono text-zinc-400">AVG DURATION</div>
                    <div className="text-base font-semibold">{studioStep.metrics.avg_view_duration_sec}s</div>
                  </div>
                  <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 p-2">
                    <div className="text-[10px] font-mono text-zinc-400">LIKES</div>
                    <div className="text-base font-semibold">{studioStep.metrics.likes}</div>
                  </div>
                </div>
                {(studioStep.charts || []).map((ch: any, idx: number) => (
                  <DataChart key={idx} chart={ch} />
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
