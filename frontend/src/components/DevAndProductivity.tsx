import React, { useEffect, useState } from 'react';
import {
  Calendar,
  CheckCircle2,
  Code2,
  FileCode2,
  FolderGit2,
  ListTodo,
  Play,
  Plus,
  Save,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { api } from '../api/client';
import { ProductivityItem } from '../types/zenith';
import { StatusBadge } from './StatusBadge';

export const DeveloperStudioView: React.FC = () => {
  const [mode, setMode] = useState<'sandbox' | 'snippet' | 'github'>('sandbox');
  const [sandboxFiles, setSandboxFiles] = useState<string[]>([]);
  const [filePath, setFilePath] = useState('example_service.py');
  const [code, setCode] = useState(
    'def normalize_scores(values: list[float]) -> list[float]:\n    """Normalize positive metrics into 0..1 range."""\n    top = max(values) if values else 1.0\n    return [round(v / top, 4) for v in values]\n'
  );
  const [writeApproved, setWriteApproved] = useState(false);
  const [audit, setAudit] = useState<any | null>(null);
  const [ghRepo, setGhRepo] = useState('25A31A0356/ZENITH-AI');
  const [ghBranch, setGhBranch] = useState('main');
  const [ghAction, setGhAction] = useState<'get_tree' | 'get_repo' | 'get_file' | 'list_commits' | 'list_issues' | 'list_pulls'>('get_tree');
  const [ghPath, setGhPath] = useState('README.md');
  const [ghData, setGhData] = useState<any | null>(null);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const refreshFiles = () => {
    api
      .listSandboxFiles()
      .then((res) => setSandboxFiles(res.files || []))
      .catch(() => {});
  };

  useEffect(() => {
    refreshFiles();
  }, []);

  const openFile = async (p: string) => {
    setError('');
    setMessage('');
    try {
      const res = await api.listSandboxFiles(p);
      setFilePath(res.path);
      setCode(res.content);
      setMode('sandbox');
    } catch (err: any) {
      setError(err?.message || 'Failed to read file');
    }
  };

  const saveSandbox = async () => {
    setError('');
    setMessage('');
    try {
      const res = await api.writeSandboxFile(filePath, code, writeApproved);
      setMessage(`Saved ${res.path} (${res.bytes} bytes) inside approved workspace sandbox.`);
      refreshFiles();
    } catch (err: any) {
      setError(err?.message || 'Failed to save file');
    }
  };

  const runAnalysis = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await api.analyzeCode(
        mode === 'github'
          ? { source: 'github', repo: ghRepo, branch: ghBranch, path: ghPath }
          : { source: 'snippet', path: filePath || 'snippet.py', code }
      );
      setAudit(res);
    } catch (err: any) {
      setError(err?.message || 'Code analysis failed');
    } finally {
      setBusy(false);
    }
  };

  const runGitHub = async () => {
    setBusy(true);
    setError('');
    try {
      const res = await api.inspectGitHub({
        repo: ghRepo.trim(),
        branch: ghBranch.trim() || 'main',
        action: ghAction,
        path: ghAction === 'get_file' ? ghPath.trim() : undefined,
      });
      setGhData(res);
      if (res.decoded_content) {
        setCode(res.decoded_content);
        setFilePath(ghPath);
      }
    } catch (err: any) {
      setError(err?.message || 'GitHub inspection failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <Code2 className="h-4 w-4 text-violet-500" /> ZENITH Developer Studio
          </h2>
          <p className="text-xs text-zinc-500">
            Inspect workspace sandbox files and GitHub repositories, detect AST/security bugs, and generate tests & documentation.
          </p>
        </div>
        <div className="flex gap-1 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-1 text-xs">
          {(['sandbox', 'snippet', 'github'] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={`rounded-lg px-3 py-1 capitalize ${
                mode === m ? 'bg-zinc-900 text-white dark:bg-violet-600' : 'text-zinc-500'
              }`}
            >
              {m === 'github' ? 'GitHub Inspector' : m}
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-400">
          {message}
        </div>
      )}

      {mode === 'github' && (
        <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3 text-xs">
          <div className="grid grid-cols-1 md:grid-cols-12 gap-2">
            <input
              value={ghRepo}
              onChange={(e) => setGhRepo(e.target.value)}
              placeholder="owner/repo"
              className="md:col-span-4 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5"
            />
            <input
              value={ghBranch}
              onChange={(e) => setGhBranch(e.target.value)}
              placeholder="branch"
              className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5"
            />
            <select
              value={ghAction}
              onChange={(e) => setGhAction(e.target.value as any)}
              className="md:col-span-3 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-1.5"
            >
              <option value="get_tree">File Tree</option>
              <option value="get_repo">Repo Metadata</option>
              <option value="get_file">Read File Content</option>
              <option value="list_commits">Recent Commits</option>
              <option value="list_issues">Issues</option>
              <option value="list_pulls">Pull Requests</option>
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={runGitHub}
              className="md:col-span-3 inline-flex items-center justify-center gap-1.5 rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-3 py-1.5 font-medium"
            >
              <FolderGit2 className="h-3.5 w-3.5" /> {busy ? 'Querying...' : 'Inspect Repo'}
            </button>
          </div>
          {ghAction === 'get_file' && (
            <input
              value={ghPath}
              onChange={(e) => setGhPath(e.target.value)}
              placeholder="Path inside repo (e.g., backend/app/main.py)"
              className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5"
            />
          )}
          {ghData && (
            <div className="space-y-2">
              <div className="text-[11px] font-mono text-zinc-500">
                Auth mode: {ghData.authenticated ? 'Authenticated GITHUB_TOKEN' : 'Public Read-Only API'} · Never pushes commits without approval.
              </div>
              <pre className="whitespace-pre-wrap text-[11px] font-mono bg-zinc-50 dark:bg-zinc-950 rounded-lg p-3 border border-zinc-200 dark:border-zinc-800 max-h-52 overflow-y-auto">
                {ghData.decoded_content || JSON.stringify(ghData.data, null, 2).slice(0, 6000)}
              </pre>
            </div>
          )}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* File Explorer + Code Editor */}
        <div className="lg:col-span-7 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3">
          {sandboxFiles.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {sandboxFiles.slice(0, 12).map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => openFile(f)}
                  className={`rounded-md px-2 py-0.5 text-[11px] font-mono border ${
                    filePath === f
                      ? 'border-violet-500 bg-violet-500/15 text-violet-300'
                      : 'border-zinc-300 dark:border-zinc-700 text-zinc-500'
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <input
              value={filePath}
              onChange={(e) => setFilePath(e.target.value)}
              placeholder="Relative path in workspace_sandbox (e.g., utils/math.py)"
              className="flex-1 min-w-[200px] rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5 font-mono text-xs"
            />
            <button
              type="button"
              disabled={busy}
              onClick={runAnalysis}
              className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-3 py-1.5 font-medium"
            >
              <Play className="h-3.5 w-3.5" /> Inspect & Gen Tests
            </button>
          </div>

          <textarea
            value={code}
            onChange={(e) => setCode(e.target.value)}
            rows={13}
            className="w-full rounded-xl border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 p-3 font-mono text-xs"
          />

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <label className="inline-flex items-center gap-1.5 text-amber-500 cursor-pointer">
              <input
                type="checkbox"
                checked={writeApproved}
                onChange={(e) => setWriteApproved(e.target.checked)}
              />
              Explicitly approve writing this file into workspace_sandbox
            </label>
            <button
              type="button"
              onClick={saveSandbox}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 hover:bg-zinc-100 dark:hover:bg-zinc-800"
            >
              <Save className="h-3.5 w-3.5" /> Save to Sandbox
            </button>
          </div>
        </div>

        {/* Audit Findings, Generated Tests & Docs */}
        <div className="lg:col-span-5 space-y-3">
          {!audit ? (
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-6 text-xs text-zinc-500 text-center">
              <FileCode2 className="h-6 w-6 mx-auto mb-2 text-violet-500 opacity-70" />
              Click <strong>Inspect & Gen Tests</strong> to run static AST bug/security checks, dependency audit, and starter test generation.
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">Audit: {audit.filename}</span>
                  <span className="font-mono text-[11px] text-zinc-500">{audit.lines} lines</span>
                </div>
                <div className="text-[11px] text-zinc-600 dark:text-zinc-300">{audit.ai_review}</div>
                <div className="space-y-1">
                  {(audit.findings || []).length === 0 ? (
                    <div className="text-emerald-500 text-[11px]">No static warnings flagged.</div>
                  ) : (
                    audit.findings.map((f: any, idx: number) => (
                      <div
                        key={idx}
                        className="rounded-md border border-amber-500/30 bg-amber-500/5 px-2.5 py-1 text-[11px] flex items-center justify-between gap-2"
                      >
                        <span>{f.message}</span>
                        <StatusBadge value={f.severity.toUpperCase()} />
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-1.5">
                <div className="font-semibold">Generated Unit Tests</div>
                <pre className="whitespace-pre-wrap font-mono text-[11px] bg-zinc-50 dark:bg-zinc-950 rounded-lg p-2.5 border border-zinc-200 dark:border-zinc-800 max-h-40 overflow-y-auto">
                  {audit.generated_tests}
                </pre>
              </div>

              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-1.5">
                <div className="font-semibold">Generated Docs</div>
                <pre className="whitespace-pre-wrap font-mono text-[11px] bg-zinc-50 dark:bg-zinc-950 rounded-lg p-2.5 border border-zinc-200 dark:border-zinc-800 max-h-32 overflow-y-auto">
                  {audit.generated_docs}
                </pre>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export const ProductivityHubView: React.FC = () => {
  const [items, setItems] = useState<ProductivityItem[]>([]);
  const [summary, setSummary] = useState<any | null>(null);
  const [typeFilter, setTypeFilter] = useState('');
  const [form, setForm] = useState({
    item_type: 'task',
    title: '',
    description: '',
    priority: 'medium',
    project_name: '',
  });
  const [meetingTitle, setMeetingTitle] = useState('Weekly Engineering Sync');
  const [transcript, setTranscript] = useState('');
  const [meetingResult, setMeetingResult] = useState<any | null>(null);
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const [listRes, sumRes] = await Promise.all([
        api.listProductivity(typeFilter || undefined),
        api.getProductivitySummary(),
      ]);
      setItems(listRes.items || []);
      setSummary(sumRes);
    } catch (err: any) {
      setError(err?.message || 'Failed to load productivity items');
    }
  };

  useEffect(() => {
    load();
  }, [typeFilter]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.title.trim()) return;
    setError('');
    try {
      await api.createProductivity({
        ...form,
        project_name: form.project_name.trim() || null,
      });
      setForm({ item_type: form.item_type, title: '', description: '', priority: 'medium', project_name: '' });
      await load();
    } catch (err: any) {
      setError(err?.message || 'Create failed');
    }
  };

  const cycleStatus = async (item: ProductivityItem) => {
    const next = item.status === 'todo' ? 'in_progress' : item.status === 'in_progress' ? 'done' : 'todo';
    await api.updateProductivity(item.id, { status: next });
    await load();
  };

  const removeItem = async (id: string) => {
    await api.deleteProductivity(id);
    await load();
  };

  const extractMeeting = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!transcript.trim()) return;
    setError('');
    try {
      const res = await api.extractMeetingActions({
        title: meetingTitle.trim() || 'Meeting Notes',
        transcript: transcript.trim(),
        create_tasks: true,
      });
      setMeetingResult(res);
      setTranscript('');
      await load();
    } catch (err: any) {
      setError(err?.message || 'Meeting extraction failed');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <ListTodo className="h-4 w-4 text-violet-500" /> Productivity Hub
          </h2>
          <p className="text-xs text-zinc-500">
            Task management, project tracking, study plans, reminders, and meeting action-item extraction.
          </p>
        </div>
        {summary && (
          <div className="flex flex-wrap gap-2 text-[11px] font-mono">
            <span className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-2.5 py-1">
              Todo: {summary.todo_count} · In Progress: {summary.in_progress_count} · Done: {summary.done_count}
            </span>
            <span className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-2.5 py-1">
              Calendar: {summary.integrations?.google_calendar || 'disconnected'}
            </span>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          {error}
        </div>
      )}

      {/* Filter & Quick Create */}
      <div className="flex flex-wrap gap-1.5 text-xs">
        {[
          { k: '', label: 'All Items' },
          { k: 'task', label: 'Tasks' },
          { k: 'project', label: 'Projects' },
          { k: 'study_plan', label: 'Study Plans' },
          { k: 'reminder', label: 'Reminders' },
          { k: 'meeting_note', label: 'Meetings' },
        ].map((tab) => (
          <button
            key={tab.k || 'all'}
            type="button"
            onClick={() => setTypeFilter(tab.k)}
            className={`rounded-lg px-3 py-1.5 border ${
              typeFilter === tab.k
                ? 'bg-zinc-900 text-white border-zinc-900 dark:bg-violet-600 dark:border-violet-600'
                : 'border-zinc-300 dark:border-zinc-700 text-zinc-600 dark:text-zinc-300'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <form
        onSubmit={handleCreate}
        className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3.5 grid grid-cols-1 md:grid-cols-12 gap-2 text-xs"
      >
        <select
          value={form.item_type}
          onChange={(e) => setForm({ ...form, item_type: e.target.value })}
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-1.5"
        >
          <option value="task">Task</option>
          <option value="project">Project</option>
          <option value="study_plan">Study Plan</option>
          <option value="reminder">Reminder</option>
        </select>
        <input
          required
          value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
          placeholder="Title..."
          className="md:col-span-4 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5"
        />
        <input
          value={form.project_name}
          onChange={(e) => setForm({ ...form, project_name: e.target.value })}
          placeholder="Project tag (optional)"
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5"
        />
        <select
          value={form.priority}
          onChange={(e) => setForm({ ...form, priority: e.target.value })}
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-1.5"
        >
          <option value="low">Low Priority</option>
          <option value="medium">Medium</option>
          <option value="high">High Priority</option>
        </select>
        <button
          type="submit"
          className="md:col-span-2 inline-flex items-center justify-center gap-1 rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-3 py-1.5 font-medium"
        >
          <Plus className="h-3.5 w-3.5" /> Add Item
        </button>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div className="lg:col-span-7 space-y-2">
          {items.length === 0 ? (
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-6 text-xs text-zinc-500 text-center">
              No items in this view yet. Add a task/study plan above or extract actions from a meeting transcript.
            </div>
          ) : (
            items.map((it) => (
              <div
                key={it.id}
                className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3 text-xs flex items-start justify-between gap-3"
              >
                <div className="space-y-1 min-w-0">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <StatusBadge value={it.item_type.toUpperCase()} />
                    <StatusBadge value={it.priority.toUpperCase()} />
                    {it.project_name && (
                      <span className="font-mono text-[10px] text-violet-400">#{it.project_name}</span>
                    )}
                  </div>
                  <div className={`font-semibold ${it.status === 'done' ? 'line-through text-zinc-500' : ''}`}>
                    {it.title}
                  </div>
                  {it.description && <p className="text-[11px] text-zinc-500">{it.description}</p>}
                  {it.action_items?.length > 0 && (
                    <ul className="text-[11px] text-zinc-400 list-disc pl-4 space-y-0.5">
                      {it.action_items.slice(0, 4).map((a, idx) => (
                        <li key={idx}>{a}</li>
                      ))}
                    </ul>
                  )}
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => cycleStatus(it)}
                    className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-2.5 py-1 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-800"
                  >
                    {it.status}
                  </button>
                  <button
                    type="button"
                    onClick={() => removeItem(it.id)}
                    className="rounded-lg p-1 text-red-500 hover:bg-red-500/10"
                    title="Delete item"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>

        {/* Meeting Transcript Extractor */}
        <form
          onSubmit={extractMeeting}
          className="lg:col-span-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2.5 text-xs h-fit"
        >
          <div className="font-semibold flex items-center gap-1.5">
            <Calendar className="h-3.5 w-3.5 text-violet-500" /> Meeting Intelligence Extractor
          </div>
          <input
            value={meetingTitle}
            onChange={(e) => setMeetingTitle(e.target.value)}
            placeholder="Meeting title"
            className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5"
          />
          <textarea
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            rows={6}
            placeholder="Paste meeting notes or transcript (lines starting with TODO:, Action:, or containing deadlines)..."
            className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 p-2.5"
          />
          <button
            type="submit"
            className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-3 py-2 font-medium"
          >
            <Sparkles className="h-3.5 w-3.5" /> Extract & Create Tasks
          </button>
          {meetingResult && (
            <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-[11px] text-emerald-400">
              <CheckCircle2 className="h-3.5 w-3.5 inline mr-1" />
              Extracted {meetingResult.extracted_action_items?.length || 0} action item(s) and added{' '}
              {meetingResult.created_tasks?.length || 0} task(s).
            </div>
          )}
        </form>
      </div>
    </div>
  );
};
