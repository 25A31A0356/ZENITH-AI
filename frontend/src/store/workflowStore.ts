import { create } from 'zustand';
import {
  addEdge,
  Connection,
  Edge,
  EdgeChangeset,
  Node,
  NodeChangeset,
} from '@xyflow/react';
import {
  CanonicalWorkflowEdge,
  CanonicalWorkflowNode,
  WorkflowCategory,
  WorkflowRun,
} from '../types/zenith';

interface Snapshot {
  nodes: Node[];
  edges: Edge[];
}

interface WorkflowState {
  workflowId: string | null;
  name: string;
  description: string;
  triggerType: 'manual' | 'schedule' | 'webhook';
  scheduleCron: string;
  scheduleIntervalMinutes: number | null;
  aiRationale: string;
  createdByMode: 'builder' | 'ai' | 'template';
  nodes: Node[];
  edges: Edge[];
  selectedNodeId: string | null;
  past: Snapshot[];
  future: Snapshot[];
  activeRun: WorkflowRun | null;

  setMeta: (patch: Partial<Pick<WorkflowState, 'workflowId' | 'name' | 'description' | 'triggerType' | 'scheduleCron' | 'scheduleIntervalMinutes' | 'aiRationale' | 'createdByMode'>>) => void;
  setSelectedNodeId: (id: string | null) => void;
  setActiveRun: (run: WorkflowRun | null) => void;
  onNodesChange: (changes: NodeChangeset<Node>) => void;
  onEdgesChange: (changes: EdgeChangeset<Edge>) => void;
  onConnect: (conn: Connection) => void;
  addPaletteNode: (
    item: {
      category: WorkflowCategory;
      node_type: string;
      label: string;
      tool_id?: string;
      permission_level?: string;
    },
    position?: { x: number; y: number }
  ) => void;
  updateNodeData: (nodeId: string, patch: { label?: string; config?: Record<string, any> }) => void;
  deleteNode: (nodeId: string) => void;
  loadCanonicalGraph: (payload: {
    id?: string | null;
    name: string;
    description?: string;
    trigger_type?: 'manual' | 'schedule' | 'webhook';
    schedule_cron?: string | null;
    schedule_interval_minutes?: number | null;
    ai_rationale?: string;
    created_by_mode?: 'builder' | 'ai' | 'template';
    nodes: CanonicalWorkflowNode[];
    edges: CanonicalWorkflowEdge[];
  }) => void;
  exportCanonicalGraph: () => {
    nodes: CanonicalWorkflowNode[];
    edges: CanonicalWorkflowEdge[];
  };
  undo: () => void;
  redo: () => void;
}

const DEFAULT_NODES: Node[] = [
  {
    id: 'n1',
    type: 'zenithNode',
    position: { x: 80, y: 140 },
    data: {
      category: 'trigger',
      node_type: 'manual_trigger',
      label: 'Manual Trigger',
      config: {},
    },
  },
];

export const useWorkflowStore = create<WorkflowState>((set, get) => ({
  workflowId: null,
  name: 'Untitled Workflow',
  description: '',
  triggerType: 'manual',
  scheduleCron: '',
  scheduleIntervalMinutes: null,
  aiRationale: '',
  createdByMode: 'builder',
  nodes: DEFAULT_NODES,
  edges: [],
  selectedNodeId: null,
  past: [],
  future: [],
  activeRun: null,

  setMeta: (patch) => set((s) => ({ ...s, ...patch })),
  setSelectedNodeId: (id) => set({ selectedNodeId: id }),
  setActiveRun: (run) => set({ activeRun: run }),

  onNodesChange: (changes) =>
    set((s) => ({
      nodes: changes.applyTo(s.nodes),
    })),

  onEdgesChange: (changes) =>
    set((s) => ({
      edges: changes.applyTo(s.edges),
    })),

  onConnect: (conn) =>
    set((s) => {
      const snapshot = { nodes: s.nodes, edges: s.edges };
      const label = conn.sourceHandle === 'true' || conn.sourceHandle === 'false' ? conn.sourceHandle : undefined;
      return {
        past: [...s.past.slice(-19), snapshot],
        future: [],
        edges: addEdge({ ...conn, label, animated: true }, s.edges),
      };
    }),

  addPaletteNode: (item, position) =>
    set((s) => {
      const snapshot = { nodes: s.nodes, edges: s.edges };
      const idx = s.nodes.length + 1;
      const newId = `n_${Date.now().toString(36)}_${idx}`;
      const pos = position || { x: 100 + idx * 45, y: 100 + (idx % 3) * 60 };
      const cfg: Record<string, any> = {
        permission_level: item.permission_level || 'READ',
      };
      if (item.tool_id) cfg.tool_id = item.tool_id;
      if (item.category === 'ai') cfg.agent_name = 'ResearchAgent';
      if (item.node_type === 'condition') {
        cfg.field = 'ok';
        cfg.operator = 'truthy';
      }
      const newNode: Node = {
        id: newId,
        type: 'zenithNode',
        position: pos,
        data: {
          category: item.category,
          node_type: item.node_type,
          label: item.label,
          config: cfg,
        },
      };
      const triggerUpdate =
        item.node_type === 'schedule_trigger'
          ? { triggerType: 'schedule' as const, scheduleIntervalMinutes: s.scheduleIntervalMinutes || 60 }
          : item.node_type === 'webhook_trigger'
          ? { triggerType: 'webhook' as const }
          : {};
      return {
        ...triggerUpdate,
        past: [...s.past.slice(-19), snapshot],
        future: [],
        nodes: [...s.nodes, newNode],
        selectedNodeId: newId,
      };
    }),

  updateNodeData: (nodeId, patch) =>
    set((s) => ({
      nodes: s.nodes.map((n) => {
        if (n.id !== nodeId) return n;
        const prevData = (n.data || {}) as Record<string, any>;
        return {
          ...n,
          data: {
            ...prevData,
            ...(patch.label !== undefined ? { label: patch.label } : {}),
            ...(patch.config !== undefined ? { config: { ...(prevData.config || {}), ...patch.config } } : {}),
          },
        };
      }),
    })),

  deleteNode: (nodeId) =>
    set((s) => ({
      past: [...s.past.slice(-19), { nodes: s.nodes, edges: s.edges }],
      future: [],
      nodes: s.nodes.filter((n) => n.id !== nodeId),
      edges: s.edges.filter((e) => e.source !== nodeId && e.target !== nodeId),
      selectedNodeId: s.selectedNodeId === nodeId ? null : s.selectedNodeId,
    })),

  loadCanonicalGraph: (payload) =>
    set(() => {
      const rfNodes: Node[] = (payload.nodes || []).map((n) => ({
        id: n.id,
        type: 'zenithNode',
        position: n.position || { x: 100, y: 120 },
        data: {
          category: n.category,
          node_type: n.node_type,
          label: n.label,
          config: n.config || {},
        },
      }));
      const rfEdges: Edge[] = (payload.edges || []).map((e) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        sourceHandle: e.sourceHandle || undefined,
        label: e.label || undefined,
        animated: true,
      }));
      return {
        workflowId: payload.id ?? null,
        name: payload.name || 'Generated Workflow',
        description: payload.description || '',
        triggerType: payload.trigger_type || 'manual',
        scheduleCron: payload.schedule_cron || '',
        scheduleIntervalMinutes: payload.schedule_interval_minutes ?? null,
        aiRationale: payload.ai_rationale || '',
        createdByMode: payload.created_by_mode || 'builder',
        nodes: rfNodes,
        edges: rfEdges,
        selectedNodeId: rfNodes[0]?.id || null,
        past: [],
        future: [],
        activeRun: null,
      };
    }),

  exportCanonicalGraph: () => {
    const s = get();
    const nodes: CanonicalWorkflowNode[] = s.nodes.map((n) => {
      const d = (n.data || {}) as Record<string, any>;
      return {
        id: n.id,
        category: (d.category || 'ai') as WorkflowCategory,
        node_type: String(d.node_type || 'ai_agent'),
        label: String(d.label || n.id),
        position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
        config: (d.config || {}) as Record<string, any>,
      };
    });
    const edges: CanonicalWorkflowEdge[] = s.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      sourceHandle: e.sourceHandle || null,
      label: typeof e.label === 'string' ? e.label : null,
    }));
    return { nodes, edges };
  },

  undo: () =>
    set((s) => {
      if (s.past.length === 0) return s;
      const prev = s.past[s.past.length - 1];
      return {
        past: s.past.slice(0, -1),
        future: [{ nodes: s.nodes, edges: s.edges }, ...s.future],
        nodes: prev.nodes,
        edges: prev.edges,
      };
    }),

  redo: () =>
    set((s) => {
      if (s.future.length === 0) return s;
      const next = s.future[0];
      return {
        past: [...s.past, { nodes: s.nodes, edges: s.edges }],
        future: s.future.slice(1),
        nodes: next.nodes,
        edges: next.edges,
      };
    }),
}));

