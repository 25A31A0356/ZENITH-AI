import React from 'react';

const STYLE_MAP: Record<string, string> = {
  COMPLETED: 'bg-zinc-900 text-zinc-100 border-zinc-700 dark:bg-zinc-100 dark:text-zinc-950 dark:border-zinc-200',
  VERIFIED: 'bg-zinc-900 text-zinc-100 border-zinc-700 dark:bg-zinc-100 dark:text-zinc-950 dark:border-zinc-200',
  connected: 'bg-zinc-900 text-zinc-100 border-zinc-700 dark:bg-zinc-100 dark:text-zinc-950 dark:border-zinc-200',
  RUNNING: 'bg-zinc-200 text-zinc-900 border-zinc-400 dark:bg-zinc-800 dark:text-zinc-100 dark:border-zinc-600 animate-pulse',
  PLANNING: 'bg-zinc-200 text-zinc-900 border-zinc-400 dark:bg-zinc-800 dark:text-zinc-100 dark:border-zinc-600',
  VERIFYING: 'bg-zinc-200 text-zinc-900 border-zinc-400 dark:bg-zinc-800 dark:text-zinc-100 dark:border-zinc-600',
  simulated: 'bg-zinc-100 text-zinc-800 border-zinc-300 dark:bg-zinc-800/80 dark:text-zinc-200 dark:border-zinc-600',
  AWAITING_APPROVAL: 'bg-amber-500/15 text-amber-700 border-amber-500/40 dark:text-amber-300',
  PENDING: 'bg-zinc-100 text-zinc-600 border-zinc-300 dark:bg-zinc-900 dark:text-zinc-400 dark:border-zinc-700',
  disconnected: 'bg-zinc-100 text-zinc-500 border-zinc-300 dark:bg-zinc-900 dark:text-zinc-500 dark:border-zinc-800',
  FAILED: 'bg-red-500/15 text-red-700 border-red-500/40 dark:text-red-300',
  CANCELLED: 'bg-zinc-200 text-zinc-500 border-zinc-300 dark:bg-zinc-900 dark:text-zinc-500 dark:border-zinc-800 line-through',
  RESTRICTED: 'bg-red-500/15 text-red-700 border-red-500/40 dark:text-red-300',
  EXTERNAL_ACTION: 'bg-amber-500/15 text-amber-700 border-amber-500/40 dark:text-amber-300',
  WRITE: 'bg-zinc-200 text-zinc-800 border-zinc-300 dark:bg-zinc-800 dark:text-zinc-200 dark:border-zinc-700',
  READ: 'bg-zinc-100 text-zinc-600 border-zinc-300 dark:bg-zinc-900 dark:text-zinc-400 dark:border-zinc-800',
};

export const StatusBadge: React.FC<{ value: string }> = ({ value }) => {
  const cls =
    STYLE_MAP[value] ||
    'bg-zinc-100 text-zinc-700 border-zinc-300 dark:bg-zinc-800 dark:text-zinc-300 dark:border-zinc-700';
  return (
    <span className={`inline-flex items-center px-2 py-0.5 text-[11px] font-mono font-medium rounded border ${cls}`}>
      {value}
    </span>
  );
};
