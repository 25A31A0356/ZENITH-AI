import React, { useState } from 'react';
import { ShieldCheck, ArrowRight, Server } from 'lucide-react';
import { api, getApiBase, isStaticPagesHost, setApiBase, setToken } from '../api/client';
import { User } from '../types/zenith';

interface AuthScreenProps {
  onAuthenticated: (user: User) => void;
}

export const AuthScreen: React.FC<AuthScreenProps> = ({ onAuthenticated }) => {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const needsRemoteBackend = isStaticPagesHost() && !getApiBase();
  const [showBackendConfig, setShowBackendConfig] = useState(needsRemoteBackend);
  const [backendUrlInput, setBackendUrlInput] = useState(() => getApiBase());
  const [backendNotice, setBackendNotice] = useState('');

  const handleSaveBackendUrl = async () => {
    setError('');
    setBackendNotice('');
    try {
      const saved = setApiBase(backendUrlInput);
      setBackendUrlInput(saved);
      if (!saved) {
        setBackendNotice('Using same-origin /api proxy.');
        return;
      }
      const h = await api.getHealth();
      setBackendNotice(`Connected to ${h.app_name} (${h.status}).`);
    } catch (err: any) {
      setError(err?.message || 'Failed to connect to backend URL');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await api.login(email, password)
          : await api.register(email, fullName, password);
      setToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err: any) {
      setError(err?.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  const fillDemo = () => {
    setMode('login');
    setEmail('demo@zenith.ai');
    setPassword('ZenithDemo2026!');
    setError('');
  };

  const quickDemoLogin = async () => {
    setMode('login');
    setEmail('demo@zenith.ai');
    setPassword('ZenithDemo2026!');
    setError('');
    setLoading(true);
    try {
      const res = await api.login('demo@zenith.ai', 'ZenithDemo2026!');
      setToken(res.access_token);
      onAuthenticated(res.user);
    } catch (err: any) {
      setError(err?.message || 'Demo login failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-zinc-50 dark:bg-zinc-950 zenith-surface px-4">
      <div className="w-full max-w-md rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900/90 p-8 shadow-sm">
        <div className="flex items-center gap-3 mb-6">
          <div className="h-10 w-10 rounded-xl bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 flex items-center justify-center font-mono font-bold">
            ZN
          </div>
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-zinc-900 dark:text-zinc-100">
              ZENITH AI
            </h1>
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              Understand. Plan. Execute. Verify.
            </p>
          </div>
        </div>

        <div className="flex rounded-lg bg-zinc-100 dark:bg-zinc-950 p-1 mb-5 border border-zinc-200 dark:border-zinc-800">
          {(['login', 'register'] as const).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setMode(tab)}
              className={`flex-1 py-1.5 text-xs font-medium rounded-md transition-colors ${
                mode === tab
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-zinc-100 shadow-sm'
                  : 'text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-200'
              }`}
            >
              {tab === 'login' ? 'Sign In' : 'Create Account'}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === 'register' && (
            <div>
              <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300 mb-1">
                Full Name
              </label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Alex Rivera"
                className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 focus:outline-none focus:ring-1 focus:ring-zinc-500"
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300 mb-1">
              Email
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="operator@zenith.ai"
              className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 focus:outline-none focus:ring-1 focus:ring-zinc-500"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-700 dark:text-zinc-300 mb-1">
              Password
            </label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 px-3 py-2 text-sm text-zinc-900 dark:text-zinc-100 focus:outline-none focus:ring-1 focus:ring-zinc-500"
            />
          </div>

          {error && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-600 dark:text-red-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full flex items-center justify-center gap-2 rounded-lg bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 py-2.5 text-sm font-medium hover:opacity-90 transition-opacity disabled:opacity-50"
          >
            <span>{loading ? 'Authenticating...' : mode === 'login' ? 'Sign In' : 'Register & Enter'}</span>
            <ArrowRight className="h-4 w-4" />
          </button>
        </form>

        <div className="mt-5 pt-4 border-t border-zinc-200 dark:border-zinc-800 space-y-2.5">
          <button
            type="button"
            disabled={loading}
            onClick={quickDemoLogin}
            className="w-full rounded-lg border border-zinc-300 dark:border-zinc-700 py-2 text-xs font-medium text-zinc-800 dark:text-zinc-200 hover:bg-zinc-100 dark:hover:bg-zinc-800 transition-colors"
          >
            Quick Start Demo (1-Click Enter)
          </button>
          <div className="flex items-center justify-between text-xs text-zinc-500">
            <span className="flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5" /> JWT Session Protected
            </span>
              <button
                type="button"
                onClick={fillDemo}
                className="underline hover:text-zinc-900 dark:hover:text-zinc-200"
              >
                Fill Demo Operator
              </button>
            </div>
            <div className="pt-1 flex items-center justify-between text-[11px] text-zinc-500">
              <button
                type="button"
                onClick={() => setShowBackendConfig((v) => !v)}
                className="inline-flex items-center gap-1 underline hover:text-zinc-900 dark:hover:text-zinc-200"
              >
                <Server className="h-3 w-3" />
                {getApiBase() ? `Backend: ${getApiBase()}` : 'Backend Server URL'}
              </button>
              {isStaticPagesHost() && (
                <a
                  href="https://codespaces.new/25A31A0356/ZENITH-AI"
                  target="_blank"
                  rel="noreferrer"
                  className="underline hover:text-zinc-900 dark:hover:text-zinc-200"
                >
                  Open Full-Stack Codespace
                </a>
              )}
            </div>
            {showBackendConfig && (
              <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950 p-2.5 space-y-2 text-[11px]">
                <div className="text-zinc-600 dark:text-zinc-400">
                  {isStaticPagesHost()
                    ? 'GitHub Pages serves static UI only. Paste a live ZENITH AI backend URL (Render or Cloudflare Tunnel) to sign in and run agents:'
                    : 'Optional: override backend API URL (leave blank for same-origin /api proxy).'}
                </div>
                <div className="flex gap-1.5">
                  <input
                    type="url"
                    value={backendUrlInput}
                    onChange={(e) => setBackendUrlInput(e.target.value)}
                    placeholder="https://zenith-ai.onrender.com or https://xxx.trycloudflare.com"
                    className="flex-1 rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900 px-2 py-1 text-xs"
                  />
                  <button
                    type="button"
                    onClick={handleSaveBackendUrl}
                    className="rounded bg-zinc-900 dark:bg-zinc-100 text-white dark:text-zinc-950 px-2.5 py-1 font-medium"
                  >
                    Connect
                  </button>
                </div>
                {backendNotice && (
                  <div className="text-emerald-600 dark:text-emerald-400">{backendNotice}</div>
                )}
              </div>
            )}
        </div>
      </div>
    </div>
  );
};
