import React, { useEffect, useState } from 'react';
import { Globe, Plug, Plus, RefreshCw, Wrench } from 'lucide-react';
import { api } from '../api/client';
import { ToolItem } from '../types/zenith';
import { StatusBadge } from './StatusBadge';

export const ToolsAndIntegrationsView: React.FC = () => {
  const [tools, setTools] = useState<ToolItem[]>([]);
  const [mcpUrl, setMcpUrl] = useState('');
  const [mcpResult, setMcpResult] = useState<string>('');
  const [newTool, setNewTool] = useState({
    id: '',
    name: '',
    description: '',
    integration_type: 'REST',
    permission_level: 'READ',
    endpoint_url: '',
  });
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const load = async () => {
    try {
      const res = await api.listTools();
      setTools(res.tools);
    } catch (err: any) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const toggleSimulated = async (tool: ToolItem) => {
    setError('');
    setMessage('');
    const enableSim = tool.connection.status !== 'simulated';
    try {
      await api.connectTool({ tool_id: tool.id, use_simulated: enableSim });
      setMessage(
        `${tool.name} switched to ${enableSim ? 'Simulated Mode' : 'Disconnected / Real Config'}.`
      );
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const setEndpoint = async (toolId: string) => {
    const url = window.prompt('Enter REST or MCP endpoint URL:');
    if (!url) return;
    try {
      await api.connectTool({ tool_id: toolId, endpoint_url: url, use_simulated: false });
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const connectGoogleOAuth = async (toolId: string) => {
    const service = toolId.startsWith('youtube')
      ? 'youtube'
      : toolId.startsWith('gmail')
      ? 'gmail'
      : 'calendar';
    setError('');
    try {
      const res = await api.startGoogleOAuth(service);
      window.open(res.auth_url, '_blank', 'noopener,noreferrer');
      setMessage(`Opened Google OAuth window. Ensure Redirect URI is set to: ${res.redirect_uri}`);
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setMessage('');
    try {
      await api.registerTool(newTool);
      setMessage(`Registered tool '${newTool.id}'.`);
      setNewTool({
        id: '',
        name: '',
        description: '',
        integration_type: 'REST',
        permission_level: 'READ',
        endpoint_url: '',
      });
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  const handleDiscoverMcp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mcpUrl.trim()) return;
    setError('');
    setMcpResult('');
    try {
      const res = await api.discoverMcp(mcpUrl.trim(), true);
      setMcpResult(`Discovered ${res.discovered.length} tool(s); registered ${res.registered.length}.`);
      await load();
    } catch (err: any) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-zinc-900 dark:text-zinc-100">
            Tool Connections & Registry
          </h2>
          <p className="text-xs text-zinc-500">
            External adapters remain explicitly disconnected until configured or toggled to Simulated Mode.
          </p>
        </div>
        <button
          type="button"
          onClick={load}
          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-300 dark:border-zinc-700 px-3 py-1.5 text-xs"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {message && (
        <div className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-900 px-3 py-2 text-xs">
          {message}
        </div>
      )}
      {error && (
        <div className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-300">
          {error}
        </div>
      )}

      {/* Tool Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
        {tools.map((t) => (
          <div
            key={t.id}
            className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 flex flex-col justify-between gap-3"
          >
            <div className="space-y-1.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-xs font-semibold text-zinc-900 dark:text-zinc-100 flex items-center gap-1.5">
                    <Wrench className="h-3.5 w-3.5 text-zinc-400" /> {t.name}
                  </div>
                  <div className="font-mono text-[11px] text-zinc-500">
                    {t.id} · {t.integration_type}
                  </div>
                </div>
                <StatusBadge value={t.connection.status} />
              </div>
              <p className="text-xs text-zinc-600 dark:text-zinc-400">{t.description}</p>
            </div>

            <div className="pt-2 border-t border-zinc-200 dark:border-zinc-800 flex flex-wrap items-center justify-between gap-2">
              <StatusBadge value={t.permission_level} />
              <div className="flex items-center gap-1.5">
                {t.integration_type !== 'BUILTIN' && (
                  <>
                    <button
                      type="button"
                      onClick={() => toggleSimulated(t)}
                      className="rounded-md border border-zinc-300 dark:border-zinc-700 px-2.5 py-1 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-800"
                    >
                      {t.connection.status === 'simulated' ? 'Disable Sim' : 'Enable Sim'}
                    </button>
                    <button
                      type="button"
                      onClick={() => setEndpoint(t.id)}
                      className="rounded-md border border-zinc-300 dark:border-zinc-700 px-2.5 py-1 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-800"
                    >
                      Endpoint
                    </button>
                    {['youtube_upload', 'youtube_studio_analytics', 'gmail_draft', 'gmail_send', 'google_calendar'].includes(t.id) && (
                      <button
                        type="button"
                        onClick={() => connectGoogleOAuth(t.id)}
                        className="rounded-md border border-zinc-300 dark:border-zinc-700 px-2.5 py-1 text-[11px] hover:bg-zinc-100 dark:hover:bg-zinc-800"
                      >
                        OAuth
                      </button>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
        ))}
      </div>

      {/* MCP Discovery & Dynamic Registration */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <form
          onSubmit={handleDiscoverMcp}
          className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-3"
        >
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-900 dark:text-zinc-100">
            <Plug className="h-4 w-4" /> MCP Server Discovery
          </div>
          <div className="flex gap-2">
            <input
              type="url"
              value={mcpUrl}
              onChange={(e) => setMcpUrl(e.target.value)}
              placeholder="https://your-mcp-server.example/mcp"
              className="flex-1 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-1.5 text-xs"
            />
            <button
              type="submit"
              className="rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1.5 text-xs font-medium"
            >
              Discover & Register
            </button>
          </div>
          {mcpResult && <div className="text-xs text-zinc-500">{mcpResult}</div>}
        </form>

        <form
          onSubmit={handleRegister}
          className="rounded-xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/70 p-4 space-y-2.5"
        >
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-900 dark:text-zinc-100">
            <Globe className="h-4 w-4" /> Register Custom Tool
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              required
              value={newTool.id}
              onChange={(e) => setNewTool({ ...newTool, id: e.target.value })}
              placeholder="tool_id"
              className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-2.5 py-1.5 text-xs"
            />
            <input
              required
              value={newTool.name}
              onChange={(e) => setNewTool({ ...newTool, name: e.target.value })}
              placeholder="Display Name"
              className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-2.5 py-1.5 text-xs"
            />
          </div>
          <input
            required
            value={newTool.description}
            onChange={(e) => setNewTool({ ...newTool, description: e.target.value })}
            placeholder="Tool description (min 5 chars)"
            className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-2.5 py-1.5 text-xs"
          />
          <div className="flex flex-wrap gap-2">
            <select
              value={newTool.integration_type}
              onChange={(e) => setNewTool({ ...newTool, integration_type: e.target.value })}
              className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-1.5 text-xs"
            >
              <option value="REST">REST</option>
              <option value="MCP">MCP</option>
              <option value="SIMULATED">SIMULATED</option>
            </select>
            <select
              value={newTool.permission_level}
              onChange={(e) => setNewTool({ ...newTool, permission_level: e.target.value })}
              className="rounded-lg border border-zinc-300 dark:border-zinc-700 bg-zinc-50 dark:bg-zinc-950 px-2.5 py-1.5 text-xs"
            >
              <option value="READ">READ</option>
              <option value="WRITE">WRITE</option>
              <option value="EXTERNAL_ACTION">EXTERNAL_ACTION</option>
              <option value="RESTRICTED">RESTRICTED</option>
            </select>
            <input
              value={newTool.endpoint_url}
              onChange={(e) => setNewTool({ ...newTool, endpoint_url: e.target.value })}
              placeholder="Endpoint URL (optional)"
              className="flex-1 rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-2.5 py-1.5 text-xs"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-3 py-1.5 text-xs font-medium"
            >
              <Plus className="h-3.5 w-3.5" /> Register
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
