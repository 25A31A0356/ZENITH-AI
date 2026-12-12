import React, { useEffect, useRef, useState } from 'react';
import { Database, FileUp, Search, ShieldAlert, Trash2 } from 'lucide-react';
import { api } from '../api/client';
import { KnowledgeHit, MemoryRecord, UploadedDoc } from '../types/zenith';

export const MemoryManagerView: React.FC = () => {
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [layerFilter, setLayerFilter] = useState<string>('');
  const [scopeFilter, setScopeFilter] = useState<string>('');
  const [search, setSearch] = useState('');
  const [form, setForm] = useState({
    layer: 'long_term',
    scope: 'user',
    project_name: '',
    retention_days: '',
    key: '',
    content: '',
    approved_by_user: true,
  });
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const res = await api.listMemory(
        layerFilter || undefined,
        search || undefined,
        scopeFilter || undefined
      );
      setMemories(res.memories);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, [layerFilter, scopeFilter]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    try {
      await api.createMemory({
        layer: form.layer,
        scope: form.scope,
        project_name: form.project_name.trim() || null,
        retention_days: form.retention_days ? Number(form.retention_days) : null,
        key: form.key,
        content: form.content,
        approved_by_user: form.approved_by_user,
      });
      setForm({
        layer: form.layer,
        scope: form.scope,
        project_name: '',
        retention_days: '',
        key: '',
        content: '',
        approved_by_user: true,
      });
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const toggleConsent = async (m: MemoryRecord) => {
    await api.updateMemory(m.id, { approved_by_user: !m.approved_by_user });
    await load();
  };

  const remove = async (id: string) => {
    await api.deleteMemory(id);
    await load();
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
          Memory Manager (3 Layers)
        </h2>
        <p className="text-xs text-zinc-500">
          Inspect, approve, or delete Short-Term, Long-Term, and Knowledge memories. Secrets and API keys are automatically blocked.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {['', 'short_term', 'long_term', 'knowledge'].map((lyr) => (
          <button
            key={lyr || 'all'}
            type="button"
            onClick={() => setLayerFilter(lyr)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium border transition-colors ${
              layerFilter === lyr
                ? 'bg-zinc-900 text-white border-zinc-900 dark:bg-zinc-100 dark:text-zinc-950 dark:border-zinc-100'
                : 'border-zinc-300 dark:border-zinc-700 text-zinc-600 dark:text-zinc-300'
            }`}
          >
            {lyr || 'All Layers'}
          </button>
        ))}
        <select
          value={scopeFilter}
          onChange={(e) => setScopeFilter(e.target.value)}
          className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-2.5 py-1.5 text-xs"
        >
          <option value="">All Scopes</option>
          <option value="user">user</option>
          <option value="project">project</option>
          <option value="workflow">workflow</option>
        </select>
        <div className="flex-1 flex gap-2 min-w-[200px]">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter memories..."
            className="flex-1 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-1.5 text-xs"
          />
          <button
            type="button"
            onClick={load}
            className="rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 text-xs"
          >
            Search
          </button>
        </div>
      </div>

      <form
        onSubmit={handleCreate}
        className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 grid grid-cols-1 md:grid-cols-12 gap-2"
      >
        <select
          value={form.layer}
          onChange={(e) => setForm({ ...form, layer: e.target.value })}
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-2 text-xs"
        >
          <option value="long_term">long_term</option>
          <option value="short_term">short_term</option>
          <option value="knowledge">knowledge</option>
        </select>
        <select
          value={form.scope}
          onChange={(e) => setForm({ ...form, scope: e.target.value })}
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-2 text-xs"
        >
          <option value="user">scope: user</option>
          <option value="project">scope: project</option>
          <option value="workflow">scope: workflow</option>
        </select>
        <input
          value={form.project_name}
          onChange={(e) => setForm({ ...form, project_name: e.target.value })}
          placeholder="Project name (optional)"
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-xs"
        />
        <input
          type="number"
          min={1}
          value={form.retention_days}
          onChange={(e) => setForm({ ...form, retention_days: e.target.value })}
          placeholder="Retention days"
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-xs"
        />
        <input
          required
          value={form.key}
          onChange={(e) => setForm({ ...form, key: e.target.value })}
          placeholder="Memory key (e.g., preferred_stack)"
          className="md:col-span-2 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-xs"
        />
        <input
          required
          value={form.content}
          onChange={(e) => setForm({ ...form, content: e.target.value })}
          placeholder="Context value (never enter API keys or passwords)"
          className="md:col-span-4 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-xs"
        />
        <button
          type="submit"
          className="md:col-span-2 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-2 text-xs font-medium"
        >
          Save Memory
        </button>
      </form>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-300">
          {error}
        </div>
      )}

      <div className="space-y-2">
        {memories.length === 0 && (
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 p-6 text-center text-xs text-zinc-500">
            No memory entries in this layer yet.
          </div>
        )}
        {memories.map((m) => (
          <div
            key={m.id}
            className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3.5 flex flex-wrap items-center justify-between gap-3"
          >
            <div className="space-y-1 min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-mono px-1.5 py-0.5 rounded bg-zinc-100 dark:bg-zinc-800 text-[10px]">
                  {m.layer}
                </span>
                {m.scope && (
                  <span className="font-mono px-1.5 py-0.5 rounded bg-violet-500/10 text-violet-400 text-[10px]">
                    {m.scope}
                    {m.project_name ? `:${m.project_name}` : ''}
                  </span>
                )}
                <span className="font-semibold text-zinc-900 dark:text-zinc-100">{m.key}</span>
                <span className="text-[11px] font-mono text-zinc-400">src: {m.source}</span>
                {m.retention_days && (
                  <span className="text-[10px] font-mono text-zinc-400">TTL: {m.retention_days}d</span>
                )}
              </div>
              <p className="text-xs text-zinc-600 dark:text-zinc-300">{m.content}</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => toggleConsent(m)}
                className="rounded-md border border-zinc-300 dark:border-zinc-700 px-2.5 py-1 text-[11px]"
              >
                {m.approved_by_user ? 'Approved' : 'Unapproved'}
              </button>
              <button
                type="button"
                onClick={() => remove(m.id)}
                className="rounded-md border border-red-500/30 p-1.5 text-red-500 hover:bg-red-500/10"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export const KnowledgeBaseView: React.FC = () => {
  const [files, setFiles] = useState<UploadedDoc[]>([]);
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<KnowledgeHit[]>([]);
  const [securityNote, setSecurityNote] = useState('');
  const [error, setError] = useState('');
  const fileRef = useRef<HTMLInputElement | null>(null);

  const loadFiles = async () => {
    const res = await api.listFiles();
    setFiles(res.files);
  };

  useEffect(() => {
    loadFiles().catch(() => {});
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setError('');
    try {
      await api.uploadFile(f);
      await loadFiles();
    } catch (err: any) {
      setError(err.message);
    } finally {
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setError('');
    try {
      const res = await api.searchKnowledge(query.trim());
      setHits(res.results);
      setSecurityNote(res.security_note);
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
            Knowledge Base & Documents
          </h2>
          <p className="text-xs text-zinc-500">
            Upload PDF, DOCX, CSV, XLSX, JSON, or TXT files. Chunks are indexed for semantic retrieval and scanned for prompt injection.
          </p>
        </div>
        <div>
          <input ref={fileRef} type="file" onChange={handleUpload} className="hidden" />
          <button
            type="button"
            onClick={() => fileRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3.5 py-2 text-xs font-medium"
          >
            <FileUp className="h-3.5 w-3.5" /> Upload Document
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-300">
          {error}
        </div>
      )}

      <form
        onSubmit={handleSearch}
        className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3 flex gap-2"
      >
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Semantic search across uploaded knowledge chunks..."
          className="flex-1 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-xs"
        />
        <button
          type="submit"
          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-700 px-3.5 py-2 text-xs font-medium hover:bg-zinc-100 dark:hover:bg-zinc-800"
        >
          <Search className="h-3.5 w-3.5" /> Search Chunks
        </button>
      </form>

      {hits.length > 0 && (
        <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
          <div className="flex items-center justify-between text-xs">
            <span className="font-semibold">Semantic Matches ({hits.length})</span>
            <span className="text-[11px] text-zinc-500">{securityNote}</span>
          </div>
          {hits.map((h) => (
            <div
              key={h.chunk_id}
              className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3 text-xs space-y-1"
            >
              <div className="flex items-center justify-between font-mono text-[11px] text-zinc-500">
                <span>
                  {h.filename} (chunk {h.chunk_index})
                </span>
                <span>score: {h.score}</span>
              </div>
              <p className="text-zinc-700 dark:text-zinc-300">{h.content}</p>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {files.map((f) => (
          <div
            key={f.id}
            className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2"
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-1.5">
                  <Database className="h-3.5 w-3.5 text-zinc-400" /> {f.filename}
                </div>
                <div className="font-mono text-[11px] text-zinc-500">
                  {f.file_type.toUpperCase()} · {Math.max(1, Math.round(f.file_size / 1024))} KB
                </div>
              </div>
              <button
                type="button"
                onClick={async () => {
                  await api.deleteFile(f.id);
                  await loadFiles();
                }}
                className="rounded-md border border-red-500/30 p-1.5 text-red-500 hover:bg-red-500/10"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
            <p className="text-xs text-zinc-600 dark:text-zinc-400 line-clamp-2">{f.summary}</p>
            {f.injection_warnings && f.injection_warnings.length > 0 && (
              <div className="flex items-center gap-1.5 text-[11px] text-amber-700 dark:text-amber-300">
                <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                {f.injection_warnings.length} prompt-injection pattern(s) flagged & neutralized
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

export const MemoryKnowledgeHubView: React.FC = () => {
  const [tab, setTab] = useState<'memory' | 'knowledge'>('memory');
  return (
    <div className="space-y-4">
      <div className="flex gap-1 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 p-1 text-xs w-fit">
        <button
          type="button"
          onClick={() => setTab('memory')}
          className={`rounded-lg px-3 py-1 ${
            tab === 'memory' ? 'bg-zinc-900 text-white dark:bg-violet-600' : 'text-zinc-500'
          }`}
        >
          Scoped Memory Manager
        </button>
        <button
          type="button"
          onClick={() => setTab('knowledge')}
          className={`rounded-lg px-3 py-1 ${
            tab === 'knowledge' ? 'bg-zinc-900 text-white dark:bg-violet-600' : 'text-zinc-500'
          }`}
        >
          Semantic Knowledge Search
        </button>
      </div>
      {tab === 'memory' ? <MemoryManagerView /> : <KnowledgeBaseView />}
    </div>
  );
};
