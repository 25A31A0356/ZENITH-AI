import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Background,
  Controls,
  Handle,
  MiniMap,
  NodeProps,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Check,
  Copy,
  Download,
  Play,
  Plus,
  Redo2,
  Save,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  Undo2,
  Upload,
  Wand2,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { useWorkflowStore } from '../store/workflowStore';
import { ToolItem, UploadedDoc, WorkflowDefinition, WorkflowPaletteItem } from '../types/zenith';
import { StatusBadge } from './StatusBadge';
import { DataChart } from './DataChart';

const CATEGORY_ACCENT: Record<string, string> = {
  trigger: 'text-violet-400 border-violet-500/40 bg-violet-500/10',
  ai: 'text-violet-300 border-violet-500/50 bg-violet-500/15',
  application: 'text-zinc-200 border-zinc-600 bg-zinc-800/60',
  data: 'text-zinc-300 border-zinc-600 bg-zinc-800/40',
  logic: 'text-amber-300 border-amber-500/40 bg-amber-500/10',
  output: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10',
};

const ZenithFlowNode: React.FC<NodeProps> = ({ id, data, selected }) => {
  const activeRun = useWorkflowStore((s) => s.activeRun);
  const d = (data || {}) as Record<string, any>;
  const category = String(d.category || 'ai');
  const nodeResult = activeRun?.node_results?.[id];
  const isCurrent = activeRun?.current_node_id === id && activeRun?.status === 'RUNNING';
  const status = nodeResult?.status || (isCurrent ? 'RUNNING' : null);

  return (
    <div
      className={`min-w-[195px] max-w-[235px] rounded-xl border bg-white dark:bg-zinc-950 px-3 py-2.5 shadow-sm transition-all ${
        selected
          ? 'border-violet-500 ring-2 ring-violet-500/25'
          : status === 'FAILED'
          ? 'border-red-500/60'
          : status === 'COMPLETED'
          ? 'border-emerald-500/50'
          : 'border-zinc-300 dark:border-zinc-800'
      }`}
    >
      {category !== 'trigger' && (
        <Handle
          type="target"
          position={Position.Left}
          className="!h-2.5 !w-2.5 !bg-violet-500 !border-zinc-950"
        />
      )}

      <div className="flex items-center justify-between gap-2 mb-1">
        <span
          className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-mono uppercase border ${
            CATEGORY_ACCENT[category] || CATEGORY_ACCENT.ai
          }`}
        >
          {category}
        </span>
        {status && <StatusBadge value={status} />}
      </div>

      <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100 truncate">
        {String(d.label || id)}
      </div>

      <div className="mt-1 flex items-center justify-between text-[10px] font-mono text-zinc-500">
        <span className="truncate">{String(d.config?.tool_id || d.config?.agent_name || d.node_type)}</span>
        {d.config?.permission_level && d.config.permission_level !== 'READ' && (
          <span className="text-amber-500">{d.config.permission_level}</span>
        )}
      </div>

      {d.node_type === 'condition' ? (
        <>
          <Handle
            type="source"
            id="true"
            position={Position.Right}
            style={{ top: '34%' }}
            className="!h-2.5 !w-2.5 !bg-emerald-500 !border-zinc-950"
          />
          <Handle
            type="source"
            id="false"
            position={Position.Right}
            style={{ top: '72%' }}
            className="!h-2.5 !w-2.5 !bg-amber-500 !border-zinc-950"
          />
        </>
      ) : d.node_type === 'end' ? null : (
        <Handle
          type="source"
          position={Position.Right}
          className="!h-2.5 !w-2.5 !bg-violet-500 !border-zinc-950"
        />
      )}
    </div>
  );
};

const NODE_TYPES = { zenithNode: ZenithFlowNode };

const WorkflowBuilderInner: React.FC<{ initialWorkflowId?: string | null }> = ({
  initialWorkflowId,
}) => {
  const store = useWorkflowStore();
  const { screenToFlowPosition } = useReactFlow();

  const [palette, setPalette] = useState<WorkflowPaletteItem[]>([]);
  const [templates, setTemplates] = useState<any[]>([]);
  const [savedWorkflows, setSavedWorkflows] = useState<WorkflowDefinition[]>([]);
  const [tools, setTools] = useState<ToolItem[]>([]);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedDoc[]>([]);
  const [selectedDocId, setSelectedDocId] = useState('');
  const [paletteSearch, setPaletteSearch] = useState('');
  const [aiPrompt, setAiPrompt] = useState('');
  const [bottomTab, setBottomTab] = useState<'output' | 'nodes' | 'logs'>('output');
  const [validation, setValidation] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const importRef = useRef<HTMLInputElement | null>(null);

  const loadWorkspaceData = async () => {
    try {
      const [catRes, listRes, toolsRes, filesRes] = await Promise.all([
        api.getWorkflowCatalog(),
        api.listWorkflows(),
        api.listTools(),
        api.listFiles().catch(() => ({ files: [] })),
      ]);
      setPalette(catRes.node_palette || []);
      setTemplates(catRes.templates || []);
      setSavedWorkflows(listRes.workflows || []);
      setTools(toolsRes.tools || []);
      setUploadedFiles(filesRes.files || []);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    loadWorkspaceData();
  }, []);

  useEffect(() => {
    if (!initialWorkflowId) return;
    api
      .getWorkflow(initialWorkflowId)
      .then((wf) => {
        store.loadCanonicalGraph(wf);
        setValidation(wf.validation || null);
        if (wf.runs?.length) store.setActiveRun(wf.runs[0]);
        setNotice(`Loaded workflow '${wf.name}' in Workflow Studio.`);
      })
      .catch((err: any) => setError(err?.message || 'Failed to load workflow'));
  }, [initialWorkflowId]);

  const selectedNode = useMemo(
    () => store.nodes.find((n) => n.id === store.selectedNodeId) || null,
    [store.nodes, store.selectedNodeId]
  );

  const filteredPalette = useMemo(() => {
    const q = paletteSearch.trim().toLowerCase();
    return palette.filter(
      (p) =>
        !q ||
        p.label.toLowerCase().includes(q) ||
        p.category.toLowerCase().includes(q) ||
        (p.tool_id || '').toLowerCase().includes(q)
    );
  }, [palette, paletteSearch]);

  const handleGenerateFromAI = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!aiPrompt.trim() || busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const gen = await api.generateWorkflow(aiPrompt.trim(), false);
      store.loadCanonicalGraph({
        id: null,
        name: gen.name,
        description: gen.description,
        trigger_type: gen.trigger_type,
        schedule_cron: gen.schedule_cron,
        schedule_interval_minutes: gen.schedule_interval_minutes,
        ai_rationale: gen.ai_rationale,
        created_by_mode: 'ai',
        nodes: gen.nodes,
        edges: gen.edges,
      });
      setValidation(gen.validation);
      setNotice(`Generated ${gen.nodes.length}-node workflow from prompt (${gen.generator_source}).`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const ensureSavedWorkflowId = async (): Promise<string> => {
    const { nodes, edges } = store.exportCanonicalGraph();
    const payload = {
      name: store.name.trim() || 'Untitled Workflow',
      description: store.description,
      trigger_type: store.triggerType,
      schedule_cron: store.scheduleCron || null,
      schedule_interval_minutes: store.scheduleIntervalMinutes,
      is_active: true,
      nodes,
      edges,
      ai_rationale: store.aiRationale,
      created_by_mode: store.createdByMode,
    };

    if (store.workflowId) {
      const updated = await api.updateWorkflow(store.workflowId, payload);
      setValidation(updated.validation || null);
      await loadWorkspaceData();
      return updated.id;
    }
    const created = await api.createWorkflow(payload);
    store.setMeta({ workflowId: created.id });
    setValidation(created.validation || null);
    await loadWorkspaceData();
    return created.id;
  };

  const handleSave = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const id = await ensureSavedWorkflowId();
      setNotice(`Saved workflow (${id}).`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleValidate = async () => {
    setBusy(true);
    setError('');
    try {
      const id = await ensureSavedWorkflowId();
      const res = await api.validateWorkflow(id);
      setValidation(res);
      setNotice(res.valid ? 'Workflow graph is valid (DAG verified).' : 'Validation errors found.');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRun = async () => {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const id = await ensureSavedWorkflowId();
      const inputPayload = selectedDocId ? { document_ids: [selectedDocId] } : {};
      const run = await api.runWorkflow(id, inputPayload, false);
      store.setActiveRun(run);
      setBottomTab('output');
      setNotice(`Workflow run ${run.id} finished with status ${run.status}.`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteWorkflow = async () => {
    if (!store.workflowId) return;
    setBusy(true);
    setError('');
    try {
      await api.deleteWorkflow(store.workflowId);
      store.setMeta({ workflowId: null, name: 'Untitled Workflow' });
      store.setActiveRun(null);
      await loadWorkspaceData();
      setNotice('Workflow deleted.');
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleApproveRun = async (decision: 'approve' | 'reject') => {
    if (!store.activeRun) return;
    setBusy(true);
    setError('');
    try {
      const updated = await api.approveWorkflowRun(store.activeRun.id, decision);
      store.setActiveRun(updated);
      setNotice(`Approval ${decision}d; run status is now ${updated.status}.`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRunControl = async (action: 'cancel' | 'pause' | 'retry') => {
    if (!store.activeRun) return;
    setBusy(true);
    setError('');
    try {
      const updated =
        action === 'cancel'
          ? await api.cancelWorkflowRun(store.activeRun.id)
          : action === 'pause'
          ? await api.pauseWorkflowRun(store.activeRun.id)
          : await api.retryWorkflowRun(store.activeRun.id);
      store.setActiveRun(updated);
      setNotice(`Run ${action} executed; status is now ${updated.status}.`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDuplicate = async () => {
    if (!store.workflowId) return;
    setBusy(true);
    try {
      const copy = await api.duplicateWorkflow(store.workflowId);
      store.loadCanonicalGraph(copy);
      await loadWorkspaceData();
      setNotice(`Duplicated as '${copy.name}'.`);
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleExportJson = () => {
    const graph = store.exportCanonicalGraph();
    const blob = new Blob(
      [
        JSON.stringify(
          {
            name: store.name,
            description: store.description,
            trigger_type: store.triggerType,
            schedule_cron: store.scheduleCron,
            ...graph,
          },
          null,
          2
        ),
      ],
      { type: 'application/json' }
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${store.name.toLowerCase().replace(/[^a-z0-9]+/g, '_') || 'workflow'}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportJson = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      store.loadCanonicalGraph({
        id: null,
        name: parsed.name || 'Imported Workflow',
        description: parsed.description || '',
        trigger_type: parsed.trigger_type || 'manual',
        schedule_cron: parsed.schedule_cron || '',
        nodes: parsed.nodes || [],
        edges: parsed.edges || [],
        created_by_mode: 'builder',
      });
      setNotice(`Imported '${parsed.name || file.name}'.`);
    } catch {
      setError('Invalid workflow JSON file.');
    } finally {
      if (importRef.current) importRef.current.value = '';
    }
  };

  const onDragStart = (e: React.DragEvent, item: WorkflowPaletteItem) => {
    e.dataTransfer.setData('application/zenith-node', JSON.stringify(item));
    e.dataTransfer.effectAllowed = 'move';
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const raw = e.dataTransfer.getData('application/zenith-node');
    if (!raw) return;
    try {
      const item = JSON.parse(raw) as WorkflowPaletteItem;
      const pos = screenToFlowPosition({ x: e.clientX, y: e.clientY });
      store.addPaletteNode(item, pos);
    } catch {
      // ignore invalid drop payload
    }
  };

  const selectedData = (selectedNode?.data || {}) as Record<string, any>;
  const charts = Object.values(store.activeRun?.node_results || {}).flatMap(
    (r: any) => r?.charts || []
  );

  return (
    <div className="space-y-3 h-[calc(100vh-7.5rem)] flex flex-col">
      {/* Top AI Generator + Toolbar */}
      <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950/90 p-3 space-y-2.5">
        <form onSubmit={handleGenerateFromAI} className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 text-xs font-medium text-violet-500">
            <Wand2 className="h-4 w-4" /> AI Builder
          </div>
          <input
            type="text"
            value={aiPrompt}
            onChange={(e) => setAiPrompt(e.target.value)}
            placeholder="Describe a workflow (e.g., Every morning collect AI research papers, summarize, find datasets, create report, and email me)..."
            className="flex-1 min-w-[240px] rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-3 py-1.5 text-xs"
          />
          <button
            type="submit"
            disabled={busy || !aiPrompt.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600 text-white px-3 py-1.5 text-xs font-medium hover:bg-violet-500 disabled:opacity-40"
          >
            <Sparkles className="h-3.5 w-3.5" /> Generate Graph
          </button>
        </form>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-zinc-200 dark:border-zinc-800">
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={store.name}
              onChange={(e) => store.setMeta({ name: e.target.value })}
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 bg-white dark:bg-zinc-900 px-2.5 py-1 text-xs font-semibold w-52"
            />
            <select
              value=""
              onChange={(e) => {
                const tpl = templates.find((t) => t.id === e.target.value);
                if (tpl) store.loadCanonicalGraph({ ...tpl, id: null, created_by_mode: 'template' });
              }}
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2 py-1 text-xs"
            >
              <option value="">Load Template...</option>
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
            <select
              value={store.workflowId || ''}
              onChange={async (e) => {
                const wfId = e.target.value;
                if (!wfId) return;
                const full = await api.getWorkflow(wfId);
                store.loadCanonicalGraph(full);
                if (full.runs?.[0]) store.setActiveRun(full.runs[0]);
              }}
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2 py-1 text-xs"
            >
              <option value="">Saved Workflows ({savedWorkflows.length})</option>
              {savedWorkflows.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.name}
                </option>
              ))}
            </select>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={store.undo}
              disabled={store.past.length === 0}
              title="Undo"
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 p-1.5 text-xs disabled:opacity-40"
            >
              <Undo2 className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={store.redo}
              disabled={store.future.length === 0}
              title="Redo"
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 p-1.5 text-xs disabled:opacity-40"
            >
              <Redo2 className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={handleValidate}
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 px-2.5 py-1 text-xs"
            >
              Validate
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={busy}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-300 dark:border-zinc-800 px-2.5 py-1 text-xs"
            >
              <Save className="h-3.5 w-3.5" /> Save
            </button>
            {store.workflowId && (
              <>
                <button
                  type="button"
                  onClick={handleDuplicate}
                  title="Duplicate Workflow"
                  className="rounded-lg border border-zinc-300 dark:border-zinc-800 p-1.5 text-xs"
                >
                  <Copy className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={handleDeleteWorkflow}
                  title="Delete Saved Workflow"
                  className="rounded-lg border border-red-500/40 text-red-500 p-1.5 text-xs hover:bg-red-500/10"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </>
            )}
            <button
              type="button"
              onClick={handleExportJson}
              title="Export JSON"
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 p-1.5 text-xs"
            >
              <Download className="h-3.5 w-3.5" />
            </button>
            <input ref={importRef} type="file" accept=".json" onChange={handleImportJson} className="hidden" />
            <button
              type="button"
              onClick={() => importRef.current?.click()}
              title="Import JSON"
              className="rounded-lg border border-zinc-300 dark:border-zinc-800 p-1.5 text-xs"
            >
              <Upload className="h-3.5 w-3.5" />
            </button>
            {uploadedFiles.length > 0 && (
              <select
                aria-label="Input Dataset or Document"
                value={selectedDocId}
                onChange={(e) => setSelectedDocId(e.target.value)}
                className="rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2 py-1 text-xs max-w-[165px]"
              >
                <option value="">All/Default Input Docs</option>
                {uploadedFiles.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.filename}
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={handleRun}
              disabled={busy}
              className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1 text-xs font-semibold"
            >
              <Play className="h-3.5 w-3.5" /> Run Workflow
            </button>
          </div>
        </div>

        {(notice || error || store.aiRationale || (validation && validation.warnings?.length > 0)) && (
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {notice && <span className="text-emerald-600 dark:text-emerald-400">{notice}</span>}
            {error && <span className="text-red-500">{error}</span>}
            {store.aiRationale && (
              <span className="text-zinc-500">AI Rationale: {store.aiRationale}</span>
            )}
            {validation?.warnings?.map((w: string, i: number) => (
              <span key={i} className="text-amber-500">
                Warning: {w}
              </span>
            ))}
          </div>
        )}
      </div>

      {/* 4-Area Visual Workflow Builder Workspace */}
      <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 gap-3 min-h-0">
        {/* 1. Left Sidebar: Searchable Node & Tool Library */}
        <div className="lg:col-span-3 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950/90 p-3 flex flex-col min-h-[260px] overflow-hidden">
          <div className="flex items-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1.5 mb-2.5">
            <Search className="h-3.5 w-3.5 text-zinc-400" />
            <input
              value={paletteSearch}
              onChange={(e) => setPaletteSearch(e.target.value)}
              placeholder="Search nodes & tools..."
              className="bg-transparent text-xs w-full focus:outline-none"
            />
          </div>
          <div className="flex-1 overflow-y-auto space-y-1.5 pr-1">
            {filteredPalette.map((item, idx) => (
              <div
                key={`${item.node_type}-${item.tool_id || idx}`}
                draggable
                onDragStart={(e) => onDragStart(e, item)}
                className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900/70 p-2 flex items-center justify-between gap-2 cursor-grab hover:border-violet-500/60"
              >
                <div className="min-w-0">
                  <div className="text-xs font-medium text-zinc-900 dark:text-zinc-100 truncate">
                    {item.label}
                  </div>
                  <div className="text-[10px] font-mono text-zinc-500 truncate">
                    {item.category} · {item.tool_id || item.node_type}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => store.addPaletteNode(item)}
                  title="Add Node to Canvas"
                  className="rounded border border-zinc-300 dark:border-zinc-700 p-1 hover:bg-violet-600 hover:text-white hover:border-violet-600"
                >
                  <Plus className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* 2. Center Canvas: React Flow Drag-and-Drop Editor */}
        <div
          className="lg:col-span-6 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-950 overflow-hidden min-h-[340px]"
          onDragOver={(e) => {
            e.preventDefault();
            e.dataTransfer.dropEffect = 'move';
          }}
          onDrop={onDrop}
        >
          <ReactFlow
            nodes={store.nodes}
            edges={store.edges}
            nodeTypes={NODE_TYPES}
            onNodesChange={store.onNodesChange}
            onEdgesChange={store.onEdgesChange}
            onConnect={store.onConnect}
            onNodeClick={(_e, node) => store.setSelectedNodeId(node.id)}
            fitView
          >
            <Background gap={18} size={1} color="#27272a" />
            <MiniMap
              nodeColor={() => '#8b5cf6'}
              maskColor="rgba(9,9,11,0.75)"
              className="!bg-zinc-900 !border-zinc-800"
            />
            <Controls className="!bg-zinc-900 !border-zinc-800 !text-zinc-100" />
          </ReactFlow>
        </div>

        {/* 3. Right Inspector: Selected Node Configuration */}
        <div className="lg:col-span-3 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950/90 p-3 flex flex-col overflow-y-auto">
          <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100 mb-2">
            Node Inspector
          </div>
          {selectedNode ? (
            <div className="space-y-3 text-xs">
              <div>
                <label className="block text-[11px] text-zinc-500 mb-1">Label</label>
                <input
                  value={String(selectedData.label || '')}
                  onChange={(e) => store.updateNodeData(selectedNode.id, { label: e.target.value })}
                  className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1.5 text-xs"
                />
              </div>

              <div className="flex items-center justify-between text-[11px] font-mono text-zinc-500">
                <span>Type: {String(selectedData.node_type)}</span>
                <StatusBadge value={String(selectedData.config?.permission_level || 'READ')} />
              </div>

              {selectedData.category === 'ai' && (
                <>
                  <div>
                    <label className="block text-[11px] text-zinc-500 mb-1">AI Agent</label>
                    <select
                      value={String(selectedData.config?.agent_name || 'ResearchAgent')}
                      onChange={(e) =>
                        store.updateNodeData(selectedNode.id, {
                          config: { agent_name: e.target.value },
                        })
                      }
                      className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1.5 text-xs"
                    >
                      {[
                        'ResearchAgent',
                        'CodingAgent',
                        'EducationAgent',
                        'DataAgent',
                        'DocumentAgent',
                        'ProductivityAgent',
                        'PlanningAgent',
                        'VisionAgent',
                        'WorkflowAutomationAgent',
                        'SecurityAgent',
                        'KnowledgeManagementAgent',
                        'ContentStrategistAgent',
                        'VerificationAgent',
                        'GeneralAssistant',
                      ].map((a) => (
                        <option key={a} value={a}>
                          {a}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] text-zinc-500 mb-1">Instructions / Prompt</label>
                    <textarea
                      rows={3}
                      value={String(selectedData.config?.prompt || '')}
                      onChange={(e) =>
                        store.updateNodeData(selectedNode.id, { config: { prompt: e.target.value } })
                      }
                      className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </>
              )}

              {(selectedData.category === 'application' || selectedData.category === 'data') && (
                <>
                  <div>
                    <label className="block text-[11px] text-zinc-500 mb-1">Connected Tool</label>
                    <select
                      value={String(selectedData.config?.tool_id || '')}
                      onChange={(e) => {
                        const t = tools.find((x) => x.id === e.target.value);
                        store.updateNodeData(selectedNode.id, {
                          config: {
                            tool_id: e.target.value,
                            permission_level: t?.permission_level || 'READ',
                          },
                        });
                      }}
                      className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1.5 text-xs"
                    >
                      <option value="">Select tool...</option>
                      {tools.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name} ({t.connection.status})
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] text-zinc-500 mb-1">Query / Payload Note</label>
                    <input
                      value={String(selectedData.config?.query || selectedData.config?.subject || '')}
                      onChange={(e) =>
                        store.updateNodeData(selectedNode.id, { config: { query: e.target.value } })
                      }
                      className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1.5 text-xs"
                    />
                  </div>
                </>
              )}

              {selectedData.node_type === 'condition' && (
                <div className="space-y-2">
                  <label className="block text-[11px] text-zinc-500">Condition (field / op / value)</label>
                  <input
                    value={String(selectedData.config?.field || 'ok')}
                    onChange={(e) =>
                      store.updateNodeData(selectedNode.id, { config: { field: e.target.value } })
                    }
                    placeholder="field (e.g., hits_count or ok)"
                    className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2 py-1 text-xs"
                  />
                  <div className="flex gap-1.5">
                    <select
                      value={String(selectedData.config?.operator || 'truthy')}
                      onChange={(e) =>
                        store.updateNodeData(selectedNode.id, { config: { operator: e.target.value } })
                      }
                      className="rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2 py-1 text-xs"
                    >
                      <option value="truthy">truthy</option>
                      <option value="gt">&gt;</option>
                      <option value="lt">&lt;</option>
                      <option value="equals">equals</option>
                      <option value="contains">contains</option>
                    </select>
                    <input
                      value={String(selectedData.config?.value ?? '')}
                      onChange={(e) =>
                        store.updateNodeData(selectedNode.id, { config: { value: e.target.value } })
                      }
                      placeholder="value"
                      className="flex-1 rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2 py-1 text-xs"
                    />
                  </div>
                </div>
              )}

              {selectedData.node_type === 'schedule_trigger' && (
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Interval (minutes)</label>
                  <input
                    type="number"
                    min={1}
                    value={store.scheduleIntervalMinutes || 60}
                    onChange={(e) =>
                      store.setMeta({
                        triggerType: 'schedule',
                        scheduleIntervalMinutes: Number(e.target.value) || 60,
                      })
                    }
                    className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1 text-xs"
                  />
                </div>
              )}

              {selectedData.node_type === 'webhook_trigger' && (
                <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 p-2 text-[10px] font-mono break-all">
                  Endpoint: /api/workflows/{store.workflowId || '<save-workflow-first>'}/webhook
                </div>
              )}

              {selectedData.node_type === 'loop' && (
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Loop Iterations (1–10)</label>
                  <input
                    type="number"
                    min={1}
                    max={10}
                    value={Number(selectedData.config?.iterations || 3)}
                    onChange={(e) =>
                      store.updateNodeData(selectedNode.id, { config: { iterations: Number(e.target.value) || 3 } })
                    }
                    className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1 text-xs"
                  />
                </div>
              )}

              {selectedData.node_type === 'filter' && (
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Filter Keyword</label>
                  <input
                    value={String(selectedData.config?.keyword || '')}
                    onChange={(e) =>
                      store.updateNodeData(selectedNode.id, { config: { keyword: e.target.value } })
                    }
                    placeholder="Keep items matching keyword..."
                    className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1 text-xs"
                  />
                </div>
              )}

              {selectedData.node_type === 'delay' && (
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Delay (seconds, max 3s)</label>
                  <input
                    type="number"
                    step={0.1}
                    min={0.1}
                    max={3}
                    value={Number(selectedData.config?.seconds || 0.2)}
                    onChange={(e) =>
                      store.updateNodeData(selectedNode.id, { config: { seconds: Number(e.target.value) || 0.2 } })
                    }
                    className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1 text-xs"
                  />
                </div>
              )}

              {selectedData.node_type === 'file_generation' && (
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Output Filename (in sandbox/generated/)</label>
                  <input
                    value={String(selectedData.config?.filename || 'workflow_output.md')}
                    onChange={(e) =>
                      store.updateNodeData(selectedNode.id, { config: { filename: e.target.value } })
                    }
                    className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1 text-xs font-mono"
                  />
                </div>
              )}

              {selectedData.category === 'output' && selectedData.node_type !== 'file_generation' && (
                <div>
                  <label className="block text-[11px] text-zinc-500 mb-1">Fallback Output Message</label>
                  <input
                    value={String(selectedData.config?.message || '')}
                    onChange={(e) =>
                      store.updateNodeData(selectedNode.id, { config: { message: e.target.value } })
                    }
                    placeholder="Optional default output message..."
                    className="w-full rounded-lg border border-zinc-300 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 px-2.5 py-1 text-xs"
                  />
                </div>
              )}

              <button
                type="button"
                onClick={() => store.deleteNode(selectedNode.id)}
                className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg border border-red-500/40 py-1.5 text-xs text-red-500 hover:bg-red-500/10"
              >
                <Trash2 className="h-3.5 w-3.5" /> Remove Node
              </button>
            </div>
          ) : (
            <p className="text-xs text-zinc-500">
              Select a node on the canvas to configure its tool, agent, prompt, or branch rule.
            </p>
          )}
        </div>
      </div>

      {/* 4. Bottom Panel: Execution Logs, Node I/O & Outputs */}
      <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-950/90 p-3 max-h-56 overflow-y-auto space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs">
            {(['output', 'nodes', 'logs'] as const).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setBottomTab(tab)}
                className={`rounded-md px-2.5 py-1 capitalize font-medium ${
                  bottomTab === tab
                    ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-950'
                    : 'text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100'
                }`}
              >
                {tab === 'nodes' ? 'Node I/O' : tab}
              </button>
            ))}
          </div>
          {store.activeRun && (
            <div className="flex flex-wrap items-center gap-2">
              {['PENDING', 'RUNNING', 'AWAITING_APPROVAL'].includes(store.activeRun.status) && (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRunControl('pause')}
                    className="rounded-md border border-zinc-300 dark:border-zinc-700 px-2 py-0.5 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-800"
                  >
                    Pause
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleRunControl('cancel')}
                    className="rounded-md border border-red-500/40 px-2 py-0.5 text-[11px] text-red-500 hover:bg-red-500/10"
                  >
                    Cancel
                  </button>
                </>
              )}
              {['FAILED', 'CANCELLED', 'PAUSED'].includes(store.activeRun.status) && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleRunControl('retry')}
                  className="rounded-md border border-violet-500/40 px-2 py-0.5 text-[11px] text-violet-400 hover:bg-violet-500/10"
                >
                  Retry Run
                </button>
              )}
              <StatusBadge value={store.activeRun.status} />
            </div>
          )}
        </div>

        {store.activeRun?.status === 'AWAITING_APPROVAL' && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="flex items-center gap-1.5 text-amber-800 dark:text-amber-200">
              <ShieldAlert className="h-4 w-4" />
              {store.activeRun.pending_approval?.action_summary}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => handleApproveRun('approve')}
                className="inline-flex items-center gap-1 rounded bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-2.5 py-1 text-xs"
              >
                <Check className="h-3 w-3" /> Approve
              </button>
              <button
                type="button"
                onClick={() => handleApproveRun('reject')}
                className="inline-flex items-center gap-1 rounded border border-zinc-400 px-2.5 py-1 text-xs"
              >
                <X className="h-3 w-3" /> Reject
              </button>
            </div>
          </div>
        )}

        {!store.activeRun && (
          <p className="text-xs text-zinc-500">
            Click <b>Run Workflow</b> to execute the graph and inspect node outputs, charts, and logs here.
          </p>
        )}

        {store.activeRun && bottomTab === 'output' && (
          <div className="space-y-2 text-xs whitespace-pre-wrap text-zinc-700 dark:text-zinc-300">
            <div>{store.activeRun.final_output || store.activeRun.error_message || 'Running...'}</div>
            {charts.map((ch: any, i: number) => (
              <DataChart key={i} chart={ch} />
            ))}
          </div>
        )}

        {store.activeRun && bottomTab === 'nodes' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
            {Object.entries(store.activeRun.node_results || {}).map(([nid, res]: [string, any]) => (
              <div
                key={nid}
                className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-900 p-2"
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold">{res.label || nid}</span>
                  <StatusBadge value={res.status || 'PENDING'} />
                </div>
                <div className="text-[11px] text-zinc-500">
                  {res.summary || res.error || JSON.stringify(res).slice(0, 140)}
                </div>
              </div>
            ))}
          </div>
        )}

        {store.activeRun && bottomTab === 'logs' && (
          <div className="space-y-1 font-mono text-[11px] text-zinc-500">
            {(store.activeRun.execution_logs || []).map((lg, i) => (
              <div key={i}>
                [{lg.status}] ({lg.node_id}) {lg.message}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

export const WorkflowBuilderView: React.FC<{ initialWorkflowId?: string | null }> = ({
  initialWorkflowId,
}) => (
  <ReactFlowProvider>
    <WorkflowBuilderInner initialWorkflowId={initialWorkflowId} />
  </ReactFlowProvider>
);
