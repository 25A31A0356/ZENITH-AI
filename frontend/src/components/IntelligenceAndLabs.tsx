import React, { useEffect, useState } from 'react';
import {
  BookmarkPlus,
  CheckCircle2,
  Database,
  Download,
  FileSearch,
  GitCompare,
  Globe,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
  Upload,
} from 'lucide-react';
import { api, getToken } from '../api/client';
import { UploadedDoc } from '../types/zenith';
import { DataChart } from './DataChart';
import { StatusBadge } from './StatusBadge';

async function downloadWithAuth(url: string, fallbackName: string) {
  const token = getToken();
  const resp = await fetch(url, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!resp.ok) {
    throw new Error(`Export failed (${resp.status})`);
  }
  const blob = await resp.blob();
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = objUrl;
  a.download = fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(objUrl);
}

export const ResearchIntelligenceView: React.FC = () => {
  const [query, setQuery] = useState('');
  const [providers, setProviders] = useState<string[]>(['wikipedia', 'arxiv', 'duckduckgo']);
  const [allowSimulated, setAllowSimulated] = useState(false);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<any | null>(null);
  const [savedMsg, setSavedMsg] = useState('');
  const [error, setError] = useState('');

  const toggleProvider = (p: string) => {
    setProviders((prev) => (prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p]));
  };

  const runSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;
    setLoading(true);
    setError('');
    setSavedMsg('');
    try {
      const res = await api.queryResearch({
        query: query.trim(),
        providers: providers.length ? providers : ['wikipedia'],
        max_per_provider: 3,
        allow_simulated_fallback: allowSimulated,
      });
      setResult(res);
    } catch (err: any) {
      setError(err?.message || 'Research query failed');
    } finally {
      setLoading(false);
    }
  };

  const saveReport = async () => {
    if (!result) return;
    setSavedMsg('');
    try {
      const saved = await api.saveResearch({
        title: `Research: ${result.query.slice(0, 80)}`,
        content: result.report_markdown,
        source_url: result.sources?.[0]?.url || 'research_intelligence',
        tags: ['research', ...providers],
      });
      setSavedMsg(`Saved to Knowledge Memory (${saved.id})`);
    } catch (err: any) {
      setError(err?.message || 'Failed to save research');
    }
  };

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
          <Globe className="h-4 w-4 text-violet-500" /> Research Intelligence
        </h2>
        <p className="text-xs text-zinc-500">
          Multi-provider evidence retrieval across Wikipedia, arXiv, and DuckDuckGo with cross-source verification and citations.
        </p>
      </div>

      <form
        onSubmit={runSearch}
        className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3"
      >
        <div className="flex flex-wrap gap-2">
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Enter research topic (e.g., Retrieval Augmented Generation benchmarks 2025)..."
            className="flex-1 min-w-[240px] rounded-xl border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-2 text-xs"
          />
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 text-white dark:bg-violet-600 px-4 py-2 text-xs font-medium disabled:opacity-50"
          >
            <Search className="h-3.5 w-3.5" /> {loading ? 'Investigating...' : 'Run Research'}
          </button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-[11px] font-mono text-zinc-500">Sources:</span>
            {['wikipedia', 'arxiv', 'duckduckgo'].map((p) => (
              <label key={p} className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={providers.includes(p)}
                  onChange={() => toggleProvider(p)}
                />
                <span className="capitalize">{p}</span>
              </label>
            ))}
          </div>
          <label className="inline-flex items-center gap-1.5 text-[11px] text-zinc-500 cursor-pointer">
            <input
              type="checkbox"
              checked={allowSimulated}
              onChange={(e) => setAllowSimulated(e.target.checked)}
            />
            Allow Simulated Fallback if offline
          </label>
        </div>
      </form>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          {error}
        </div>
      )}

      {result && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3 text-xs">
            <div className="flex flex-wrap gap-2">
              {(result.provider_status || []).map((ps: any) => (
                <span
                  key={ps.provider}
                  className={`rounded-md px-2 py-0.5 font-mono text-[11px] border ${
                    ps.ok
                      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-500'
                      : 'border-amber-500/40 bg-amber-500/10 text-amber-400'
                  }`}
                >
                  {ps.provider}: {ps.count} source(s) {ps.error ? `· ${ps.error}` : ''}
                </span>
              ))}
            </div>
            <button
              type="button"
              onClick={saveReport}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800"
            >
              <BookmarkPlus className="h-3.5 w-3.5" /> Save to Knowledge Memory
            </button>
          </div>

          {savedMsg && <div className="text-xs text-emerald-500">{savedMsg}</div>}

          {(result.comparison_notes || []).length > 0 && (
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-3 text-xs space-y-1">
              <div className="font-semibold text-[11px] font-mono uppercase text-zinc-500">
                Cross-Source Verification
              </div>
              {result.comparison_notes.map((n: string, idx: number) => (
                <div key={idx}>• {n}</div>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-5 space-y-2">
              <div className="text-xs font-semibold">Retrieved Citations ({(result.sources || []).length})</div>
              {(result.sources || []).map((s: any, idx: number) => (
                <div
                  key={idx}
                  className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3 text-xs space-y-1"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-zinc-900 dark:text-zinc-100">{s.title}</span>
                    <StatusBadge value={s.provider} />
                  </div>
                  <p className="text-[11px] text-zinc-600 dark:text-zinc-400">{s.snippet}</p>
                  {s.url && (
                    <a
                      href={s.url}
                      target="_blank"
                      rel="noreferrer"
                      className="block truncate font-mono text-[10px] text-violet-500 hover:underline"
                    >
                      {s.url}
                    </a>
                  )}
                  <div className="text-[10px] font-mono text-zinc-500">
                    Retrieved: {s.retrieved_at} · {s.reliability}
                  </div>
                </div>
              ))}
            </div>

            <div className="lg:col-span-7 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold">Synthesized Report</span>
                <span className="text-[10px] font-mono text-zinc-500">Model: {result.provider_used}</span>
              </div>
              <pre className="whitespace-pre-wrap text-xs font-sans text-zinc-800 dark:text-zinc-200 leading-relaxed max-h-[60vh] overflow-y-auto">
                {result.report_markdown}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const DataLabView: React.FC = () => {
  const [docs, setDocs] = useState<UploadedDoc[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [profile, setProfile] = useState<any | null>(null);
  const [cleanOpts, setCleanOpts] = useState({
    drop_duplicates: true,
    fill_missing: 'median' as 'none' | 'mean' | 'median' | 'zero' | 'drop_rows',
    trim_whitespace: true,
    save_as_new_document: true,
  });
  const [cleanResult, setCleanResult] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const loadFiles = async (selectId?: string) => {
    const res = await api.listFiles();
    const tabular = (res.files || []).filter((f: UploadedDoc) =>
      ['csv', 'xlsx', 'xls', 'json'].includes(String(f.file_type).toLowerCase())
    );
    setDocs(tabular);
    const target = selectId || selectedId || tabular[0]?.id || '';
    if (target) setSelectedId(target);
  };

  useEffect(() => {
    loadFiles().catch(() => {});
  }, []);

  const inspect = async (id: string) => {
    if (!id) return;
    setBusy(true);
    setError('');
    setCleanResult(null);
    try {
      const p = await api.profileDataset(id);
      setProfile(p);
    } catch (err: any) {
      setError(err?.message || 'Failed to profile dataset');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (selectedId) inspect(selectedId);
  }, [selectedId]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setError('');
    try {
      const res = await api.uploadFile(f);
      await loadFiles(res.document.id);
    } catch (err: any) {
      setError(err?.message || 'Upload failed');
    }
  };

  const runClean = async () => {
    if (!selectedId) return;
    setBusy(true);
    setError('');
    try {
      const res = await api.cleanDataset(selectedId, cleanOpts);
      setCleanResult(res);
      if (cleanOpts.save_as_new_document) await loadFiles();
    } catch (err: any) {
      setError(err?.message || 'Dataset cleaning failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <Database className="h-4 w-4 text-violet-500" /> ZENITH Data Lab
          </h2>
          <p className="text-xs text-zinc-500">
            CSV, Excel, and JSON profiling, quality scoring, Z-score anomaly detection, charts, and non-destructive cleaning.
          </p>
        </div>
        <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 text-white dark:bg-violet-600 px-3.5 py-2 text-xs font-medium">
          <Upload className="h-3.5 w-3.5" /> Upload CSV / Excel / JSON
          <input type="file" accept=".csv,.xlsx,.xls,.json" className="hidden" onChange={handleUpload} />
        </label>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          {error}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3 text-xs">
        <span className="text-[11px] font-mono text-zinc-500">Dataset:</span>
        <select
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="flex-1 min-w-[220px] rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5 text-xs"
        >
          <option value="">-- Select uploaded tabular dataset --</option>
          {docs.map((d) => (
            <option key={d.id} value={d.id}>
              {d.filename} ({d.file_type.toUpperCase()})
            </option>
          ))}
        </select>
        {selectedId && (
          <div className="flex flex-wrap gap-1.5">
            {(['markdown', 'json', 'csv'] as const).map((fmt) => (
              <button
                key={fmt}
                type="button"
                onClick={() =>
                  downloadWithAuth(api.exportDatasetUrl(selectedId, fmt), `datalab_${selectedId}.${fmt === 'markdown' ? 'md' : fmt}`)
                }
                className="inline-flex items-center gap-1 rounded-lg border border-zinc-300 dark:border-zinc-700 px-2.5 py-1.5 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-800"
              >
                <Download className="h-3 w-3" /> Export {fmt.toUpperCase()}
              </button>
            ))}
          </div>
        )}
      </div>

      {profile && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3">
              <div className="text-[11px] text-zinc-500">Quality Score</div>
              <div className="text-xl font-bold text-emerald-500">{profile.quality_score}/100</div>
            </div>
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3">
              <div className="text-[11px] text-zinc-500">Shape</div>
              <div className="text-lg font-bold">
                {profile.document.rows} × {profile.document.columns}
              </div>
            </div>
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3">
              <div className="text-[11px] text-zinc-500">Missing Values</div>
              <div className="text-lg font-bold">{profile.missing_values_total}</div>
            </div>
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3">
              <div className="text-[11px] text-zinc-500">Duplicate Rows</div>
              <div className="text-lg font-bold">{profile.duplicate_rows}</div>
            </div>
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3">
              <div className="text-[11px] text-zinc-500">Z-Score Anomalies</div>
              <div className="text-lg font-bold text-amber-500">{profile.anomaly_count}</div>
            </div>
          </div>

          {/* Non-Destructive Cleaning Controls */}
          <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-violet-500" /> Safe Non-Destructive Cleaning Copy
              </span>
              <span className="text-[10px] font-mono text-emerald-500">
                Original dataset remains unmodified
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-4">
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={cleanOpts.drop_duplicates}
                  onChange={(e) => setCleanOpts({ ...cleanOpts, drop_duplicates: e.target.checked })}
                />
                Drop Duplicates
              </label>
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={cleanOpts.trim_whitespace}
                  onChange={(e) => setCleanOpts({ ...cleanOpts, trim_whitespace: e.target.checked })}
                />
                Trim Strings
              </label>
              <label className="inline-flex items-center gap-1.5">
                <span>Fill Missing:</span>
                <select
                  value={cleanOpts.fill_missing}
                  onChange={(e) => setCleanOpts({ ...cleanOpts, fill_missing: e.target.value as any })}
                  className="rounded border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2 py-1"
                >
                  <option value="median">Median</option>
                  <option value="mean">Mean</option>
                  <option value="zero">Zero</option>
                  <option value="drop_rows">Drop Rows</option>
                  <option value="none">Leave Nulls</option>
                </select>
              </label>
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={cleanOpts.save_as_new_document}
                  onChange={(e) => setCleanOpts({ ...cleanOpts, save_as_new_document: e.target.checked })}
                />
                Save as Cleaned Copy
              </label>
              <button
                type="button"
                disabled={busy}
                onClick={runClean}
                className="ml-auto rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-3 py-1.5 font-medium"
              >
                {busy ? 'Cleaning...' : 'Run Clean Copy'}
              </button>
            </div>
            {cleanResult && (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-2.5 text-[11px] text-emerald-400 flex flex-wrap items-center gap-3">
                <CheckCircle2 className="h-4 w-4" />
                <span>
                  Quality improved: {cleanResult.before.quality_score} → {cleanResult.after.quality_score}/100 · Nulls{' '}
                  {cleanResult.before.missing_values_total} → {cleanResult.after.missing_values_total}
                </span>
                {cleanResult.saved_document && (
                  <span className="font-mono">Saved copy: {cleanResult.saved_document.filename}</span>
                )}
              </div>
            )}
          </div>

          {(profile.charts || []).length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {profile.charts.map((c: any, i: number) => (
                <DataChart key={i} chart={c} />
              ))}
            </div>
          )}

          {/* Column Profiles & Anomalies */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            <div className="lg:col-span-7 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 overflow-x-auto">
              <div className="text-xs font-semibold mb-2">Column Profiles</div>
              <table className="w-full text-left text-xs">
                <thead className="border-b border-zinc-200 dark:border-zinc-800 text-[11px] font-mono text-zinc-500">
                  <tr>
                    <th className="py-1.5 pr-3">Column</th>
                    <th className="py-1.5 pr-3">Type</th>
                    <th className="py-1.5 pr-3">Nulls</th>
                    <th className="py-1.5 pr-3">Unique</th>
                    <th className="py-1.5">Stats / Mean</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                  {profile.columns_profile.map((col: any) => (
                    <tr key={col.name}>
                      <td className="py-1.5 pr-3 font-medium">{col.name}</td>
                      <td className="py-1.5 pr-3 font-mono text-[11px] text-zinc-500">{col.dtype}</td>
                      <td className="py-1.5 pr-3">{col.null_count} ({col.null_pct}%)</td>
                      <td className="py-1.5 pr-3">{col.unique_count}</td>
                      <td className="py-1.5 font-mono text-[11px]">
                        {col.stats ? `mean=${col.stats.mean} [${col.stats.min}..${col.stats.max}]` : 'categorical'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="lg:col-span-5 rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
              <div className="text-xs font-semibold">Anomaly Table ({profile.anomaly_count})</div>
              {profile.anomalies.length === 0 ? (
                <div className="text-xs text-zinc-500 py-4">No statistical anomalies flagged.</div>
              ) : (
                <div className="space-y-1.5 max-h-56 overflow-y-auto text-[11px]">
                  {profile.anomalies.map((a: any, i: number) => (
                    <div key={i} className="rounded-lg border border-amber-500/20 bg-amber-500/5 px-2.5 py-1.5">
                      Row <span className="font-mono">{a.row_index}</span> · <strong>{a.column}</strong> ={' '}
                      <span className="font-mono">{a.value}</span> (z={a.z_score})
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export const DocumentIntelligenceView: React.FC = () => {
  const [docs, setDocs] = useState<UploadedDoc[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [compareId, setCompareId] = useState('');
  const [analysis, setAnalysis] = useState<any | null>(null);
  const [diffRes, setDiffRes] = useState<any | null>(null);
  const [error, setError] = useState('');

  const loadFiles = async (selectId?: string) => {
    const res = await api.listFiles();
    const all = res.files || [];
    setDocs(all);
    const id = selectId || selectedId || all[0]?.id || '';
    if (id) setSelectedId(id);
    if (!compareId && all.length > 1) setCompareId(all[1].id);
  };

  useEffect(() => {
    loadFiles().catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setError('');
    api
      .analyzeDocument(selectedId)
      .then(setAnalysis)
      .catch((err: any) => setError(err?.message || 'Document analysis failed'));
  }, [selectedId]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setError('');
    try {
      const res = await api.uploadFile(f);
      await loadFiles(res.document.id);
    } catch (err: any) {
      setError(err?.message || 'Upload failed');
    }
  };

  const runCompare = async () => {
    if (!selectedId || !compareId) return;
    setError('');
    try {
      const res = await api.compareDocuments(selectedId, compareId);
      setDiffRes(res);
    } catch (err: any) {
      setError(err?.message || 'Comparison failed');
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-2">
            <FileSearch className="h-4 w-4 text-violet-500" /> Document Intelligence
          </h2>
          <p className="text-xs text-zinc-500">
            Deep inspection of PDF, DOCX, text, spreadsheets, and images: OCR checks, table extraction, diff comparison & export.
          </p>
        </div>
        <label className="cursor-pointer inline-flex items-center gap-1.5 rounded-xl bg-zinc-900 text-white dark:bg-violet-600 px-3.5 py-2 text-xs font-medium">
          <Upload className="h-3.5 w-3.5" /> Upload Document
          <input
            type="file"
            accept=".pdf,.docx,.txt,.md,.csv,.xlsx,.png,.jpg,.jpeg,.webp"
            className="hidden"
            onChange={handleUpload}
          />
        </label>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-400">
          {error}
        </div>
      )}

      <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-3 flex flex-wrap items-center gap-2 text-xs">
        <select
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="flex-1 min-w-[200px] rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-3 py-1.5 text-xs"
        >
          <option value="">-- Select document to inspect --</option>
          {docs.map((d) => (
            <option key={d.id} value={d.id}>
              {d.filename} ({d.file_type.toUpperCase()})
            </option>
          ))}
        </select>
        {selectedId && (
          <>
            <button
              type="button"
              onClick={() => downloadWithAuth(api.exportDocumentUrl(selectedId, 'markdown'), `doc_${selectedId}.md`)}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-300 dark:border-zinc-700 px-2.5 py-1.5 text-[11px]"
            >
              <Download className="h-3 w-3" /> Export MD
            </button>
            <button
              type="button"
              onClick={() => downloadWithAuth(api.exportDocumentUrl(selectedId, 'json'), `doc_${selectedId}.json`)}
              className="inline-flex items-center gap-1 rounded-lg border border-zinc-300 dark:border-zinc-700 px-2.5 py-1.5 text-[11px]"
            >
              <Download className="h-3 w-3" /> Export JSON
            </button>
          </>
        )}
      </div>

      {analysis && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-5 space-y-3">
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold truncate">{analysis.document.filename}</span>
                <StatusBadge value={analysis.ocr_status} />
              </div>
              <div className="text-[11px] text-zinc-500">{analysis.ocr_note}</div>
              {analysis.document.injection_warnings?.length > 0 && (
                <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-2 text-[11px] text-amber-400 flex items-center gap-1.5">
                  <ShieldAlert className="h-3.5 w-3.5 shrink-0" />
                  {analysis.document.injection_warnings.length} prompt-injection pattern(s) neutralized (treated strictly as data)
                </div>
              )}
              <div className="font-semibold pt-1">Summary</div>
              <p className="text-zinc-700 dark:text-zinc-300 leading-relaxed">{analysis.document.summary}</p>
            </div>

            {analysis.tables?.length > 0 && (
              <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2 text-xs overflow-x-auto">
                <div className="font-semibold">Extracted Tables ({analysis.tables.length})</div>
                {analysis.tables.map((t: any, idx: number) => (
                  <div key={idx} className="space-y-1">
                    <div className="text-[10px] font-mono text-zinc-500">{t.source}</div>
                    <table className="w-full text-left border border-zinc-200 dark:border-zinc-800 text-[11px]">
                      <tbody>
                        {(t.rows || []).slice(0, 8).map((r: any[], rIdx: number) => (
                          <tr key={rIdx} className="border-b border-zinc-200 dark:border-zinc-800">
                            {r.map((cell, cIdx) => (
                              <td key={cIdx} className="px-2 py-1">
                                {String(cell)}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="lg:col-span-7 space-y-3">
            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2">
              <div className="text-xs font-semibold">Extracted Content</div>
              <pre className="whitespace-pre-wrap text-[11px] font-mono text-zinc-700 dark:text-zinc-300 max-h-64 overflow-y-auto bg-zinc-50 dark:bg-zinc-950 rounded-lg p-3 border border-zinc-200 dark:border-zinc-800">
                {analysis.extracted_text || 'No text content extracted.'}
              </pre>
            </div>

            <div className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold flex items-center gap-1.5">
                  <GitCompare className="h-3.5 w-3.5 text-violet-500" /> Document Comparison
                </span>
                <div className="flex items-center gap-2">
                  <select
                    value={compareId}
                    onChange={(e) => setCompareId(e.target.value)}
                    className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-1 text-xs"
                  >
                    <option value="">-- Compare with --</option>
                    {docs.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.filename}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={runCompare}
                    className="rounded-lg bg-zinc-900 text-white dark:bg-violet-600 px-3 py-1 text-xs font-medium"
                  >
                    Compare
                  </button>
                </div>
              </div>
              {diffRes && (
                <div className="space-y-2 pt-2">
                  <div className="text-xs font-mono">
                    Similarity: <strong>{diffRes.similarity_percent}%</strong> · Shared terms:{' '}
                    {diffRes.shared_terms.slice(0, 8).join(', ')}
                  </div>
                  <pre className="whitespace-pre-wrap font-mono text-[11px] bg-zinc-50 dark:bg-zinc-950 rounded-lg p-2.5 border border-zinc-200 dark:border-zinc-800 max-h-40 overflow-y-auto">
                    {(diffRes.diff_preview || []).join('\n') || 'Documents are textually identical.'}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
