import React from 'react';

interface ChartProps {
  chart: {
    type: string;
    title: string;
    labels: string[];
    series_name: string;
    values: number[];
  };
}

export const DataChart: React.FC<ChartProps> = ({ chart }) => {
  const maxVal = Math.max(...chart.values.map((v) => Math.abs(v)), 1);
  return (
    <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-zinc-50 dark:bg-zinc-950/60 p-3 mt-2">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs font-medium text-zinc-800 dark:text-zinc-200">{chart.title}</span>
        <span className="text-[11px] font-mono text-zinc-500">{chart.series_name}</span>
      </div>
      <div className="space-y-1.5">
        {chart.labels.slice(0, 12).map((lbl, idx) => {
          const val = chart.values[idx] ?? 0;
          const pct = Math.max(4, Math.round((Math.abs(val) / maxVal) * 100));
          return (
            <div key={`${lbl}-${idx}`} className="flex items-center gap-2 text-xs">
              <span className="w-24 truncate font-mono text-[11px] text-zinc-500 dark:text-zinc-400">
                {lbl}
              </span>
              <div className="flex-1 h-4 bg-zinc-200 dark:bg-zinc-900 rounded overflow-hidden">
                <div
                  className="h-full bg-zinc-900 dark:bg-zinc-200 transition-all duration-300"
                  style={{ width: `${pct}%` }}
                />
              </div>
              <span className="w-16 text-right font-mono text-[11px] text-zinc-700 dark:text-zinc-300">
                {val}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};
