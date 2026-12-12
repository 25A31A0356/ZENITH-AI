import React, { useEffect, useRef, useState } from 'react';
import {
  Bot,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  CircleDashed,
  History,
  ListChecks,
  Loader2,
  MessageSquarePlus,
  Mic,
  MicOff,
  Paperclip,
  Send,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  Square,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { AgentTask, ChatMessage, Conversation, LiveEvent, UploadedDoc } from '../types/zenith';
import { StatusBadge } from './StatusBadge';
import { DataChart } from './DataChart';
import {
  getSpeechRecognitionCtor,
  isTtsSupported,
  speakText,
  stopSpeaking,
} from '../utils/speech';

interface ChatPanelProps {
  activeTask: AgentTask | null;
  liveEvents: LiveEvent[];
  onTaskUpdated: (task: AgentTask | null) => void;
  onOpenWorkflow?: (workflowId: string) => void;
}

const TERMINAL_STATES = new Set(['COMPLETED', 'FAILED', 'CANCELLED']);

const STARTER_PROMPTS = [
  {
    title: 'Content Creator (Flow + YouTube)',
    prompt:
      'Create and publish a 10s YouTube AI video via Google Flow about how vector databases work, add ChatGPT titles and description, and show YouTube Studio analytics',
  },
  {
    title: 'Research & Shortlist',
    prompt: 'Research suitable AI engineering internships and create a shortlist',
  },
  {
    title: 'Study Plan',
    prompt: 'Create a structured 4-week study plan to learn Python and FastAPI',
  },
  {
    title: 'Write Workspace Code',
    prompt: 'Inspect workspace and write a clean Python helper function to normalize scores',
  },
];

function getPipelineStageIndex(task: AgentTask | null): number {
  if (!task) return 0;
  switch (task.status) {
    case 'PENDING':
    case 'PLANNING':
      return 1;
    case 'RUNNING':
    case 'AWAITING_APPROVAL':
      return 2;
    case 'VERIFYING':
      return 3;
    case 'COMPLETED':
      return 4;
    default:
      return 2;
  }
}

export const ChatPanel: React.FC<ChatPanelProps> = ({
  activeTask,
  liveEvents,
  onTaskUpdated,
  onOpenWorkflow,
}) => {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [showOptions, setShowOptions] = useState(false);
  const [showStepsDetail, setShowStepsDetail] = useState(true);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [agentMode, setAgentMode] = useState(true);
  const [executionMode, setExecutionMode] = useState<'adaptive' | 'sequential' | 'parallel'>('adaptive');
  const [attachedDocs, setAttachedDocs] = useState<UploadedDoc[]>([]);
  const [planPreview, setPlanPreview] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState('');

  // Voice output & input state
  const [autoSpeak, setAutoSpeak] = useState<boolean>(
    () => (localStorage.getItem('zenith_auto_speak') ?? localStorage.getItem('nexus_auto_speak')) === 'true'
  );
  const [speakingMsgIdx, setSpeakingMsgIdx] = useState<number | null>(null);
  const [listening, setListening] = useState(false);

  const fileRef = useRef<HTMLInputElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const lastSpokenTaskRef = useRef<string | null>(null);
  const recognitionRef = useRef<any>(null);

  const loadConversations = async () => {
    try {
      const res = await api.listConversations();
      setConversations(res.conversations || []);
    } catch {
      // ignore initial fetch errors
    }
  };

  useEffect(() => {
    loadConversations();
    return () => {
      stopSpeaking();
      recognitionRef.current?.stop?.();
    };
  }, []);

  useEffect(() => {
    localStorage.setItem('zenith_auto_speak', String(autoSpeak));
    if (!autoSpeak) {
      stopSpeaking();
      setSpeakingMsgIdx(null);
    }
  }, [autoSpeak]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView?.({ behavior: 'smooth' });
  }, [messages.length, activeTask?.status, activeTask?.steps?.length]);

  const selectConversation = async (id: string) => {
    setActiveConvId(id);
    setError('');
    try {
      const res = await api.getMessages(id);
      setMessages(res.messages || []);
    } catch (err: any) {
      setError(err.message);
    }
  };

  // Real-time task tracking: refresh on SSE events + lightweight poll while running
  useEffect(() => {
    if (!activeTask || TERMINAL_STATES.has(activeTask.status)) return;

    let cancelled = false;
    const refreshTask = async () => {
      try {
        const fresh: AgentTask = await api.getTask(activeTask.id);
        if (cancelled) return;
        onTaskUpdated(fresh);

        if (TERMINAL_STATES.has(fresh.status)) {
          if (fresh.conversation_id) {
            await selectConversation(fresh.conversation_id);
          } else if (fresh.final_response) {
            setMessages((prev) => [
              ...prev,
              { id: fresh.id, role: 'assistant', content: fresh.final_response!, task_id: fresh.id },
            ]);
          }
          await loadConversations();
          setBusy(false);

          if (
            autoSpeak &&
            fresh.final_response &&
            lastSpokenTaskRef.current !== fresh.id
          ) {
            lastSpokenTaskRef.current = fresh.id;
            speakText(fresh.final_response, {
              onStart: () => setSpeakingMsgIdx(-1),
              onEnd: () => setSpeakingMsgIdx(null),
            });
          }
        }
      } catch {
        // ignore transient refresh issues
      }
    };

    const timer = window.setInterval(refreshTask, 450);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeTask?.id, activeTask?.status, autoSpeak]);

  // Trigger instant refresh whenever SSE delivers a new event for activeTask
  useEffect(() => {
    if (!activeTask || TERMINAL_STATES.has(activeTask.status) || liveEvents.length === 0) return;
    const latest = liveEvents[0];
    if (latest?.payload?.task_id === activeTask.id) {
      api
        .getTask(activeTask.id)
        .then((fresh) => onTaskUpdated(fresh))
        .catch(() => {});
    }
  }, [liveEvents]);

  const uploadSingleFile = async (file: File) => {
    setError('');
    setBusy(true);
    try {
      const res = await api.uploadFile(file);
      setAttachedDocs((prev) => [...prev, res.document]);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    for (const f of files) {
      await uploadSingleFile(f);
    }
    if (fileRef.current) fileRef.current.value = '';
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    const files = Array.from(e.dataTransfer.files || []);
    for (const f of files) {
      await uploadSingleFile(f);
    }
  };

  const handlePreviewPlan = async () => {
    if (!input.trim()) return;
    setBusy(true);
    setError('');
    try {
      const res = await api.previewPlan({
        goal: input,
        document_ids: attachedDocs.map((d) => d.id),
        execution_mode: executionMode,
      });
      setPlanPreview(res.plan);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const submitGoal = async (rawGoal: string) => {
    const goalText = rawGoal.trim();
    if (!goalText || busy) return;

    stopSpeaking();
    setSpeakingMsgIdx(null);

    const docIds = attachedDocs.map((d) => d.id);
    setInput('');
    setPlanPreview(null);
    setError('');
    setBusy(true);

    setMessages((prev) => [...prev, { id: null, role: 'user', content: goalText }]);

    try {
      if (agentMode) {
        let taskId: string | null = null;
        let convId = activeConvId;

        if (!convId) {
          const chatInit = await api.chat({
            message: goalText,
            run_as_agent: true,
            background: true,
            document_ids: docIds,
          });
          convId = chatInit.conversation_id;
          taskId = chatInit.task_id;
          setActiveConvId(convId);
        } else {
          const taskRes = await api.runTask({
            goal: goalText,
            conversation_id: convId,
            document_ids: docIds,
            execution_mode: executionMode,
            execute_immediately: true,
            background: true,
          });
          taskId = taskRes.id;
          onTaskUpdated(taskRes);
        }

        if (taskId) {
          const initialTask = await api.getTask(taskId);
          onTaskUpdated(initialTask);
          if (TERMINAL_STATES.has(initialTask.status)) {
            await selectConversation(convId!);
            await loadConversations();
            setBusy(false);
            if (autoSpeak && initialTask.final_response) {
              lastSpokenTaskRef.current = initialTask.id;
              speakText(initialTask.final_response, {
                onStart: () => setSpeakingMsgIdx(-1),
                onEnd: () => setSpeakingMsgIdx(null),
              });
            }
          }
        } else {
          setBusy(false);
        }
      } else {
        const res = await api.chat({
          message: goalText,
          conversation_id: activeConvId,
          run_as_agent: false,
          document_ids: docIds,
        });
        setActiveConvId(res.conversation_id);
        const reply: ChatMessage = res.message;
        setMessages((prev) => {
          const next = [...prev, reply];
          if (autoSpeak && reply?.content) {
            const idx = next.length - 1;
            speakText(reply.content, {
              onStart: () => setSpeakingMsgIdx(idx),
              onEnd: () => setSpeakingMsgIdx(null),
            });
          }
          return next;
        });
        await loadConversations();
        setBusy(false);
      }
      setAttachedDocs([]);
    } catch (err: any) {
      setError(err.message);
      setBusy(false);
    }
  };

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    await submitGoal(input);
  };

  const handleApproval = async (decision: 'approve' | 'reject') => {
    if (!activeTask) return;
    setBusy(true);
    try {
      const updated = await api.approveTask(activeTask.id, decision);
      onTaskUpdated(updated);
      if (activeConvId) await selectConversation(activeConvId);
      if (autoSpeak && updated.final_response) {
        lastSpokenTaskRef.current = updated.id;
        speakText(updated.final_response, {
          onStart: () => setSpeakingMsgIdx(-1),
          onEnd: () => setSpeakingMsgIdx(null),
        });
      }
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

  const handleEnableSimulatedAndRetry = async () => {
    if (!activeTask || busy) return;
    setBusy(true);
    setError('');
    try {
      const planToolIds = new Set(
        (activeTask.steps || []).flatMap((s) => s.selected_tools || [])
      );
      const toolsRes = await api.listTools();
      const toSimulate = (toolsRes.tools || []).filter(
        (t: any) =>
          planToolIds.has(t.id) &&
          t.integration_type !== 'BUILTIN' &&
          t.connection?.status === 'disconnected'
      );
      for (const t of toSimulate) {
        await api.connectTool({ tool_id: t.id, use_simulated: true });
      }
      setBusy(false);
      await submitGoal(activeTask.goal);
    } catch (err: any) {
      setError(err.message);
      setBusy(false);
    }
  };

  const toggleSpeakMessage = (idx: number, content: string) => {
    if (speakingMsgIdx === idx) {
      stopSpeaking();
      setSpeakingMsgIdx(null);
      return;
    }
    speakText(content, {
      onStart: () => setSpeakingMsgIdx(idx),
      onEnd: () => setSpeakingMsgIdx(null),
    });
  };

  const toggleVoiceInput = () => {
    const Rec = getSpeechRecognitionCtor();
    if (!Rec) return;
    if (listening) {
      recognitionRef.current?.stop?.();
      setListening(false);
      return;
    }
    const rec = new Rec();
    rec.lang = 'en-US';
    rec.interimResults = false;
    rec.onresult = (ev: any) => {
      const transcript = ev.results?.[0]?.[0]?.transcript || '';
      if (transcript) {
        setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const chartsToRender =
    activeTask?.steps?.flatMap((s) => (s.result?.charts as any[]) || []) || [];
  const runningStep = activeTask?.steps?.find((s) => s.status === 'RUNNING');
  const stageIdx = getPipelineStageIndex(activeTask);
  const isTaskActive =
    activeTask != null &&
    ['PENDING', 'PLANNING', 'RUNNING', 'VERIFYING', 'AWAITING_APPROVAL'].includes(
      activeTask.status
    );
  const latestTaskEvent =
    activeTask && liveEvents.find((e) => e.payload?.task_id === activeTask.id);
  const hasDisconnectedFailure = Boolean(
    activeTask &&
      !isTaskActive &&
      ((activeTask.steps || []).some((s) => s.result?.disconnected) ||
        (activeTask.incomplete_items || []).some((item) =>
          String(item).toLowerCase().includes('disconnected')
        ))
  );
  const micSupported = Boolean(getSpeechRecognitionCtor());
  const ttsSupported = isTtsSupported();

  return (
    <div
      className="flex flex-col h-[calc(100vh-7.5rem)] max-w-5xl mx-auto relative"
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
    >
      {dragging && (
        <div className="absolute inset-0 z-30 rounded-2xl border-2 border-dashed border-zinc-900 dark:border-zinc-100 bg-white/90 dark:bg-zinc-950/90 flex flex-col items-center justify-center gap-2 pointer-events-none">
          <Paperclip className="h-8 w-8 text-zinc-700 dark:text-zinc-200" />
          <div className="text-sm font-semibold">Drop files here to attach</div>
          <div className="text-xs text-zinc-500">PDF, DOCX, CSV, Excel, JSON, PNG, JPG, TXT</div>
        </div>
      )}

      <div className="flex-1 flex gap-3 min-h-0">
        {/* Collapsible History Drawer */}
        {showHistory && (
          <div className="w-64 shrink-0 rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/80 p-3 flex flex-col">
            <div className="flex items-center justify-between mb-2">
              <span className="text-xs font-semibold">Conversations</span>
              <button
                type="button"
                onClick={() => setShowHistory(false)}
                className="text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-100"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
            <button
              type="button"
              onClick={() => {
                setActiveConvId(null);
                setMessages([]);
                onTaskUpdated(null);
                setPlanPreview(null);
              }}
              className="w-full flex items-center justify-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-700 py-1.5 text-xs font-medium hover:bg-zinc-100 dark:hover:bg-zinc-800 mb-2"
            >
              <MessageSquarePlus className="h-3.5 w-3.5" /> New Chat
            </button>
            <div className="flex-1 overflow-y-auto space-y-1">
              {conversations.length === 0 && (
                <p className="text-xs text-zinc-500 px-2 py-4">No past chats yet.</p>
              )}
              {conversations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => selectConversation(c.id)}
                  className={`w-full text-left px-2.5 py-2 rounded-lg text-xs truncate ${
                    activeConvId === c.id
                      ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950 font-medium'
                      : 'text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800'
                  }`}
                >
                  {c.title}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* Main Simple Chatbox */}
        <div className="flex-1 flex flex-col rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 overflow-hidden shadow-sm">
          {/* Clean Header */}
          <div className="px-4 py-2.5 border-b border-zinc-200 dark:border-zinc-800 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowHistory((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-200 dark:border-zinc-800 px-2.5 py-1 text-xs text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                <History className="h-3.5 w-3.5" /> History
              </button>
              <button
                type="button"
                onClick={() => {
                  setActiveConvId(null);
                  setMessages([]);
                  onTaskUpdated(null);
                  setPlanPreview(null);
                }}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 dark:border-zinc-800 px-2.5 py-1 text-xs text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" /> New
              </button>
              {isTaskActive && (
                <span className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-700 dark:text-zinc-200 ml-1">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  {runningStep ? `${runningStep.selected_agent} working...` : activeTask?.status}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              {ttsSupported && (
                <button
                  type="button"
                  onClick={() => setAutoSpeak((v) => !v)}
                  aria-label="Toggle Speak Answers"
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors ${
                    autoSpeak
                      ? 'bg-zinc-900 text-white border-zinc-900 dark:bg-zinc-100 dark:text-zinc-950 dark:border-zinc-100'
                      : 'border-zinc-200 dark:border-zinc-800 text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800'
                  }`}
                >
                  {autoSpeak ? (
                    <Volume2 className="h-3.5 w-3.5" />
                  ) : (
                    <VolumeX className="h-3.5 w-3.5" />
                  )}
                  {autoSpeak ? 'Speak Answers: ON' : 'Speak Answers: OFF'}
                </button>
              )}

              {speakingMsgIdx !== null && (
                <button
                  type="button"
                  onClick={() => {
                    stopSpeaking();
                    setSpeakingMsgIdx(null);
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-zinc-300 dark:border-zinc-700 px-2.5 py-1 text-xs"
                >
                  <Square className="h-3 w-3" /> Mute
                </button>
              )}

              <button
                type="button"
                onClick={() => setShowOptions((v) => !v)}
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-200 dark:border-zinc-800 px-2.5 py-1 text-xs text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" /> Options
              </button>
            </div>
          </div>

          {/* Collapsible Options Bar */}
          {showOptions && (
            <div className="px-4 py-2 bg-zinc-50 dark:bg-zinc-950 border-b border-zinc-200 dark:border-zinc-800 flex flex-wrap items-center gap-4 text-xs">
              <label className="flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={agentMode}
                  onChange={(e) => setAgentMode(e.target.checked)}
                />
                <span>Autonomous Step-by-Step Agent Mode</span>
              </label>
              {agentMode && (
                <label className="flex items-center gap-2">
                  <span className="text-zinc-500">Execution:</span>
                  <select
                    value={executionMode}
                    onChange={(e) => setExecutionMode(e.target.value as any)}
                    className="rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-2 py-0.5 text-xs"
                  >
                    <option value="adaptive">Adaptive (Smart)</option>
                    <option value="sequential">One Step at a Time</option>
                    <option value="parallel">Parallel Where Safe</option>
                  </select>
                </label>
              )}
            </div>
          )}

          {/* Chat Feed */}
          <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-4">
            {messages.length === 0 && !activeTask && (
              <div className="h-full flex flex-col items-center justify-center text-center py-6 space-y-5">
                <div className="space-y-1.5 max-w-lg">
                  <div className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 dark:border-zinc-800 px-3 py-1 text-[11px] font-mono text-zinc-500 mb-1">
                    <Sparkles className="h-3 w-3" /> Understand · Plan · Execute · Verify
                  </div>
                  <h2 className="text-xl font-semibold text-zinc-900 dark:text-zinc-100">
                    What would you like ZENITH AI to do?
                  </h2>
                  <p className="text-xs text-zinc-500 dark:text-zinc-400">
                    Ask anything, attach files (PDF, CSV, Excel, DOCX, JSON), watch live progress step-by-step, and optionally listen to answers spoken aloud.
                  </p>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full max-w-xl text-left">
                  {STARTER_PROMPTS.map((item) => (
                    <button
                      key={item.title}
                      type="button"
                      onClick={() => submitGoal(item.prompt)}
                      className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950/60 p-3 hover:border-zinc-400 dark:hover:border-zinc-600 transition-colors"
                    >
                      <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                        {item.title}
                      </div>
                      <div className="text-[11px] text-zinc-500 mt-0.5 line-clamp-2">
                        {item.prompt}
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, idx) => (
              <div
                key={m.id || `m-${idx}`}
                className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${
                    m.role === 'user'
                      ? 'bg-zinc-900 text-zinc-100 dark:bg-zinc-100 dark:text-zinc-950'
                      : 'bg-zinc-100 dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800 text-zinc-800 dark:text-zinc-200'
                  }`}
                >
                  {m.content}
                  {m.role === 'assistant' && (
                    <div className="mt-2.5 pt-2 border-t border-zinc-300/40 dark:border-zinc-800 flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-500">
                      <span className="font-mono">
                        {m.meta?.provider_used
                          ? `${m.meta.provider_used} · ${m.meta.model_used}`
                          : 'ZENITH AI'}
                      </span>
                      {ttsSupported && (
                        <button
                          type="button"
                          onClick={() => toggleSpeakMessage(idx, m.content)}
                          className="inline-flex items-center gap-1 rounded-md border border-zinc-300 dark:border-zinc-700 px-2 py-0.5 text-[11px] hover:bg-zinc-200 dark:hover:bg-zinc-800 text-zinc-700 dark:text-zinc-200"
                        >
                          {speakingMsgIdx === idx ? (
                            <>
                              <Square className="h-2.5 w-2.5" /> Stop
                            </>
                          ) : (
                            <>
                              <Volume2 className="h-3 w-3" /> Read Aloud
                            </>
                          )}
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Real-Time Live Work Tracker */}
            {activeTask && (
              <div className="rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950/80 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                    {isTaskActive ? (
                      <Loader2 className="h-4 w-4 animate-spin text-zinc-700 dark:text-zinc-200" />
                    ) : (
                      <Bot className="h-4 w-4 text-zinc-500" />
                    )}
                    <span>
                      {isTaskActive
                        ? runningStep
                          ? `Working: ${runningStep.selected_agent}`
                          : `Stage: ${activeTask.status}`
                        : `Task ${activeTask.status}`}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    {isTaskActive && (
                      <button
                        type="button"
                        onClick={handleCancel}
                        className="inline-flex items-center gap-1 rounded-md border border-red-500/40 px-2 py-0.5 text-[11px] text-red-600 dark:text-red-300 hover:bg-red-500/10"
                      >
                        <Square className="h-2.5 w-2.5" /> Stop
                      </button>
                    )}
                    {activeTask.verification_report?.status && (
                      <StatusBadge value={activeTask.verification_report.status} />
                    )}
                    <StatusBadge value={activeTask.status} />
                    <button
                      type="button"
                      onClick={() => setShowStepsDetail((v) => !v)}
                      className="text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
                    >
                      {showStepsDetail ? (
                        <ChevronUp className="h-4 w-4" />
                      ) : (
                        <ChevronDown className="h-4 w-4" />
                      )}
                    </button>
                  </div>
                </div>

                {/* 4-Step Real-Time Stage Bar */}
                <div className="grid grid-cols-4 gap-1.5 text-[11px]">
                  {['1. Understand', '2. Plan', '3. Work', '4. Verify'].map((label, idx) => {
                    const reached = stageIdx >= idx + 1;
                    const current = stageIdx === idx + 1 && isTaskActive;
                    return (
                      <div
                        key={label}
                        className={`rounded-md px-2 py-1 text-center font-medium border transition-colors ${
                          current
                            ? 'bg-zinc-900 text-white border-zinc-900 dark:bg-zinc-100 dark:text-zinc-950 animate-pulse'
                            : reached
                            ? 'bg-zinc-200 dark:bg-zinc-800 border-zinc-300 dark:border-zinc-700 text-zinc-900 dark:text-zinc-100'
                            : 'border-zinc-200 dark:border-zinc-800 text-zinc-400'
                        }`}
                      >
                        {label}
                      </div>
                    );
                  })}
                </div>

                {/* Live SSE telemetry status line */}
                {latestTaskEvent && isTaskActive && (
                  <div className="text-[11px] font-mono text-zinc-500 truncate">
                    Live: {latestTaskEvent.payload?.message || latestTaskEvent.type}
                  </div>
                )}

                {showStepsDetail && activeTask.steps && activeTask.steps.length > 0 && (
                  <div className="space-y-2">
                    {activeTask.steps.map((s) => (
                      <div
                        key={s.id}
                        className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-3 text-xs space-y-1.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2 min-w-0">
                            {s.status === 'RUNNING' ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0 text-zinc-700 dark:text-zinc-200" />
                            ) : s.status === 'COMPLETED' ? (
                              <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-zinc-800 dark:text-zinc-200" />
                            ) : (
                              <CircleDashed className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                            )}
                            <span className="font-medium text-zinc-900 dark:text-zinc-100">
                              {s.selected_agent}
                            </span>
                            <span className="text-zinc-500">{s.description}</span>
                          </div>
                          <div className="flex items-center gap-1.5">
                            {s.selected_tools.map((t) => (
                              <span
                                key={t}
                                className="px-1.5 py-0.5 rounded bg-zinc-100 dark:bg-zinc-800 font-mono text-[10px]"
                              >
                                {t}
                              </span>
                            ))}
                            <StatusBadge value={s.status} />
                          </div>
                        </div>
                        {s.result?.summary && (
                          <div className="rounded-lg bg-zinc-50 dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800 px-2.5 py-2 text-[11px] text-zinc-700 dark:text-zinc-300 whitespace-pre-wrap">
                            <span className="font-mono text-[10px] uppercase text-zinc-400 mr-1.5">
                              Output:
                            </span>
                            {s.result.summary}
                          </div>
                        )}
                        {s.result?.workflow_graph && (
                          <div className="rounded-lg border border-violet-500/30 bg-violet-500/5 p-2.5 text-[11px] space-y-1.5">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-violet-500">
                                Generated Workflow: {s.result.workflow_graph.name} ({(s.result.workflow_graph.nodes || []).length} nodes)
                              </span>
                              {(s.result.workflow_id || s.result.workflow_graph.id) && onOpenWorkflow && (
                                <button
                                  type="button"
                                  onClick={() => onOpenWorkflow(s.result.workflow_id || s.result.workflow_graph.id)}
                                  className="rounded-md bg-violet-600 text-white px-2.5 py-1 text-[11px] font-medium hover:bg-violet-500"
                                >
                                  Open in Workflow Studio
                                </button>
                              )}
                            </div>
                            <div className="flex flex-wrap gap-1 font-mono text-[10px] text-zinc-500">
                              {(s.result.workflow_graph.nodes || []).map((n: any, idx: number) => (
                                <span key={n.id || idx}>
                                  [{n.label}]{idx < (s.result.workflow_graph.nodes || []).length - 1 ? ' → ' : ''}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                {chartsToRender.map((ch, idx) => (
                  <DataChart key={idx} chart={ch} />
                ))}

                {!isTaskActive && activeTask.final_response && (
                  <div className="rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 p-4 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                        Final Output
                      </span>
                      {ttsSupported && (
                        <button
                          type="button"
                          onClick={() => toggleSpeakMessage(-2, activeTask.final_response!)}
                          className="inline-flex items-center gap-1 rounded-md border border-zinc-300 dark:border-zinc-700 px-2 py-0.5 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-800"
                        >
                          {speakingMsgIdx === -2 ? (
                            <>
                              <Square className="h-2.5 w-2.5" /> Stop
                            </>
                          ) : (
                            <>
                              <Volume2 className="h-3 w-3" /> Read Aloud
                            </>
                          )}
                        </button>
                      )}
                    </div>
                    <div className="text-sm text-zinc-800 dark:text-zinc-200 whitespace-pre-wrap">
                      {activeTask.final_response}
                    </div>
                  </div>
                )}

                {activeTask.status === 'AWAITING_APPROVAL' && (
                  <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs text-amber-800 dark:text-amber-200">
                      <ShieldAlert className="h-4 w-4 shrink-0" />
                      <span>
                        {activeTask.approvals?.find((a) => a.status === 'PENDING')
                          ?.action_summary ||
                          'Approval required before continuing this external or restricted action.'}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleApproval('approve')}
                        disabled={busy}
                        className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1 text-xs font-medium"
                      >
                        <Check className="h-3.5 w-3.5" /> Approve
                      </button>
                      <button
                        type="button"
                        onClick={() => handleApproval('reject')}
                        disabled={busy}
                        className="inline-flex items-center gap-1 rounded-lg border border-zinc-400 dark:border-zinc-700 px-3 py-1 text-xs"
                      >
                        <X className="h-3.5 w-3.5" /> Reject
                      </button>
                    </div>
                  </div>
                )}

                {hasDisconnectedFailure && (
                  <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 p-3 flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-xs text-amber-800 dark:text-amber-200">
                      <ShieldAlert className="h-4 w-4 shrink-0" />
                      <span>
                        External integration(s) are disconnected (no live API/OAuth keys in .env). Enable Simulated Mode to test this full workflow end-to-end.
                      </span>
                    </div>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={handleEnableSimulatedAndRetry}
                      className="rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1.5 text-xs font-medium hover:opacity-90"
                    >
                      Enable Simulated Mode & Retry
                    </button>
                  </div>
                )}
              </div>
            )}

            {/* Plan Preview */}
            {planPreview && (
              <div className="rounded-xl border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-zinc-900 dark:text-zinc-100">
                    Plan Preview ({planPreview.intent_category} · {planPreview.steps.length} steps)
                  </span>
                  <button
                    type="button"
                    onClick={() => setPlanPreview(null)}
                    className="text-xs text-zinc-500 hover:text-zinc-900"
                  >
                    Dismiss
                  </button>
                </div>
                <div className="space-y-1">
                  {planPreview.steps.map((s: any) => (
                    <div
                      key={s.step_order}
                      className="text-xs text-zinc-700 dark:text-zinc-300 flex items-center gap-2"
                    >
                      <span className="font-mono text-zinc-400">{s.step_order}.</span>
                      <span className="font-medium">{s.selected_agent}</span>
                      <span>— {s.description}</span>
                      <StatusBadge value={s.permission_level} />
                    </div>
                  ))}
                </div>
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-300">
                {error}
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Simple Input Bar with Visible Add File + Optional Mic */}
          <form
            onSubmit={handleSend}
            className="p-3 border-t border-zinc-200 dark:border-zinc-800 bg-zinc-50/70 dark:bg-zinc-950/60 space-y-2"
          >
            {attachedDocs.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {attachedDocs.map((d) => (
                  <span
                    key={d.id}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-2.5 py-1 text-xs"
                  >
                    <Paperclip className="h-3 w-3 text-zinc-400" />
                    <span>{d.filename}</span>
                    {d.injection_warnings?.length > 0 && (
                      <span className="text-[10px] text-amber-600 dark:text-amber-300">
                        (safe-filtered)
                      </span>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        setAttachedDocs((prev) => prev.filter((x) => x.id !== d.id))
                      }
                      className="text-zinc-400 hover:text-zinc-900 dark:hover:text-zinc-100"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </span>
                ))}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <input
                ref={fileRef}
                type="file"
                multiple
                onChange={handleUpload}
                className="hidden"
              />
              <button
                type="button"
                title="Upload Document or Dataset"
                onClick={() => fileRef.current?.click()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2.5 text-xs font-medium text-zinc-700 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                <Paperclip className="h-3.5 w-3.5" /> Add File
              </button>

              {micSupported && (
                <button
                  type="button"
                  title="Speak your prompt"
                  onClick={toggleVoiceInput}
                  className={`rounded-xl border p-2.5 transition-colors ${
                    listening
                      ? 'bg-red-500/15 border-red-500/50 text-red-600 dark:text-red-300 animate-pulse'
                      : 'border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 text-zinc-600 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-zinc-800'
                  }`}
                >
                  {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                </button>
              )}

              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask anything or drop a file (PDF, CSV, Excel, DOCX, PNG/JPG)..."
                className="flex-1 min-w-[200px] rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3.5 py-2.5 text-sm text-zinc-900 dark:text-zinc-100 focus:outline-none focus:ring-1 focus:ring-zinc-500"
              />

              {isTaskActive && (
                <button
                  type="button"
                  onClick={handleCancel}
                  className="inline-flex items-center gap-1 rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2.5 text-xs font-medium text-red-500 hover:bg-red-500/20"
                >
                  <Square className="h-3 w-3" /> Stop
                </button>
              )}

              {agentMode && (
                <button
                  type="button"
                  onClick={handlePreviewPlan}
                  disabled={busy || !input.trim()}
                  className="inline-flex items-center gap-1 rounded-xl border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-3 py-2.5 text-xs font-medium hover:bg-zinc-100 dark:hover:bg-zinc-800 disabled:opacity-40"
                >
                  <ListChecks className="h-3.5 w-3.5" /> Plan
                </button>
              )}

              <button
                type="submit"
                disabled={busy || !input.trim()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-4 py-2.5 text-sm font-medium hover:opacity-90 disabled:opacity-40"
              >
                <Send className="h-3.5 w-3.5" /> {busy ? 'Working' : 'Send'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};
