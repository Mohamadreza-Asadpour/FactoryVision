/**
 * Defect Analytics — defect frequency, trend, severity distribution,
 * by-line breakdown and a summary KPI row. Days selector 1/7/30.
 */
import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Factory,
  Gauge,
  Timer,
  Zap,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { getAnalyticsDefects, getAnalyticsSummary } from '@/api/client';
import { ApiError } from '@/api/client';
import type { AnalyticsDefects, AnalyticsSummary } from '@/api/types';
import { PageContainer } from '@/components/Layout';
import { Panel, ChartCard } from '@/components/Panel';
import { StatCard } from '@/components/StatCard';
import { EmptyState } from '@/components/EmptyState';
import { LoadingBlock } from '@/components/Spinner';
import { fmtMs, fmtPct, humanizeClass } from '@/utils/format';

const AXIS_STYLE = { stroke: '#55677D', fontSize: 10, fontFamily: 'ui-monospace, monospace' };
const GRID_COLOR = '#1C2A3A';
const SEVERITY_COLORS: Record<string, string> = {
  critical: '#F87171',
  major: '#FBBF24',
  minor: '#22D3EE',
};

function DarkTooltip(props: {
  active?: boolean;
  payload?: Array<{ name?: string; value?: number | string; fill?: string }>;
  label?: string | number;
}) {
  const { active, payload, label } = props;
  if (!active || payload === undefined || payload.length === 0) return null;
  return (
    <div className="bg-navy border border-edge rounded px-2.5 py-1.5 text-xs">
      {label !== undefined && <div className="text-mute mb-0.5 font-mono">{String(label)}</div>}
      {payload.map((p, i) => (
        <div key={i} className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-sm" style={{ backgroundColor: p.fill ?? '#22D3EE' }} />
          <span className="text-dim">{p.name}</span>
          <span className="text-ink tabular font-mono ml-auto">{String(p.value)}</span>
        </div>
      ))}
    </div>
  );
}

export function AnalyticsPage(): JSX.Element {
  const [days, setDays] = useState<1 | 7 | 30>(7);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [defects, setDefects] = useState<AnalyticsDefects | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async (d: number, silent: boolean) => {
    if (!silent) setLoading(true);
    try {
      const [s, a] = await Promise.all([getAnalyticsSummary(d), getAnalyticsDefects(d)]);
      setSummary(s);
      setDefects(a);
      setError(null);
    } catch (err) {
      if (!silent) {
        setError(err instanceof ApiError ? err.message : 'Failed to load analytics data.');
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchData(days, false);
  }, [days, fetchData]);

  if (loading && summary === null) {
    return (
      <PageContainer>
        <LoadingBlock label="Computing analytics…" />
      </PageContainer>
    );
  }

  const frequency = (defects?.distribution ?? [])
    .slice()
    .sort((a, b) => b.count - a.count)
    .map((d) => ({ name: humanizeClass(d.defect_class), count: d.count }));

  const severityData = (defects?.distribution ?? [])
    .slice()
    .sort((a, b) => b.count - a.count)
    .map((d) => ({
      name: humanizeClass(d.defect_class),
      critical: d.severity_counts.critical ?? 0,
      major: d.severity_counts.major ?? 0,
      minor: d.severity_counts.minor ?? 0,
    }));

  const volume = (defects?.volume ?? []).map((v) => ({ date: v.date.slice(5), Total: v.total, Passed: v.passed }));
  const hourly = (defects?.hourly ?? []).slice(-48).map((h) => ({
    hour: h.hour.slice(5),
    Total: h.total,
    Failed: h.failed,
    'Avg inference': h.avg_inference_ms,
  }));

  return (
    <PageContainer>
      {/* header with days selector */}
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-2" role="radiogroup" aria-label="Time window">
          {([1, 7, 30] as const).map((d) => (
            <button
              key={d}
              type="button"
              role="radio"
              aria-checked={days === d}
              onClick={() => setDays(d)}
              className={`px-3 py-1.5 rounded-md border text-xs font-medium transition-colors ${
                days === d
                  ? 'bg-accent/10 border-accent/50 text-accent'
                  : 'bg-edge/30 border-edge text-dim hover:text-ink hover:border-mute'
              }`}
            >
              {d === 1 ? '24h' : `${d} days`}
            </button>
          ))}
        </div>
        <span className="text-[11px] text-mute">Analytics window: last {days} day{days > 1 ? 's' : ''} of inspections</span>
      </div>

      {error !== null && (
        <div className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2" role="alert">
          {error}
        </div>
      )}

      {/* summary KPIs */}
      {summary !== null && (
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
          <StatCard label="Inspections" value={String(summary.total)} icon={Gauge} accent="accent" />
          <StatCard label="Passed" value={String(summary.passed)} icon={Activity} accent="pass" />
          <StatCard label="Failed" value={String(summary.failed)} icon={AlertTriangle} accent="fail" />
          <StatCard label="Pass rate" value={fmtPct(summary.pass_rate)} icon={Activity} accent="pass" />
          <StatCard label="Avg inference" value={fmtMs(summary.avg_inference_ms)} icon={Zap} accent="accent" />
          <StatCard label="Avg pipeline" value={fmtMs(summary.avg_processing_ms)} icon={Timer} accent="neutral" />
        </div>
      )}

      {/* frequency + severity */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <ChartCard title="Most frequent defect classes" height={320}>
          {frequency.length === 0 ? (
            <EmptyState icon={BarChart3} title="No defect data" message="Nothing recorded in this window." />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={frequency} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
                <CartesianGrid stroke={GRID_COLOR} strokeDasharray="2 4" horizontal={false} />
                <XAxis type="number" tick={AXIS_STYLE} allowDecimals={false} />
                <YAxis type="category" dataKey="name" tick={AXIS_STYLE} width={150} />
                <Tooltip content={<DarkTooltip />} cursor={{ fill: 'rgba(34,211,238,0.06)' }} />
                <Bar dataKey="count" name="occurrences" fill="#22D3EE" radius={[0, 2, 2, 0]} maxBarSize={18}>
                  {frequency.map((_, i) => (
                    <Cell key={i} fill={i === 0 ? '#FBBF24' : '#22D3EE'} fillOpacity={i === 0 ? 0.9 : 0.55 + 0.45 * (1 - i / frequency.length)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>

        <ChartCard title="Severity distribution by class" height={320}>
          {severityData.length === 0 ? (
            <EmptyState icon={BarChart3} title="No severity data" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={severityData} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
                <CartesianGrid stroke={GRID_COLOR} strokeDasharray="2 4" horizontal={false} />
                <XAxis type="number" tick={AXIS_STYLE} allowDecimals={false} />
                <YAxis type="category" dataKey="name" tick={AXIS_STYLE} width={150} />
                <Tooltip content={<DarkTooltip />} cursor={{ fill: 'rgba(34,211,238,0.06)' }} />
                <Bar dataKey="critical" name="Critical" stackId="sev" fill={SEVERITY_COLORS.critical} maxBarSize={18} />
                <Bar dataKey="major" name="Major" stackId="sev" fill={SEVERITY_COLORS.major} maxBarSize={18} />
                <Bar dataKey="minor" name="Minor" stackId="sev" fill={SEVERITY_COLORS.minor} maxBarSize={18} />
                <Legend
                  wrapperStyle={{ fontSize: 11, color: '#8CA3BF' }}
                  iconType="square"
                  iconSize={8}
                />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
      </div>

      {/* trends */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <ChartCard title="Inspection volume per day" height={260}>
          {volume.length === 0 ? (
            <EmptyState icon={BarChart3} title="No volume data" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={volume} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={GRID_COLOR} strokeDasharray="2 4" vertical={false} />
                <XAxis dataKey="date" tick={AXIS_STYLE} />
                <YAxis tick={AXIS_STYLE} allowDecimals={false} width={36} />
                <Tooltip content={<DarkTooltip />} cursor={{ fill: 'rgba(34,211,238,0.06)' }} />
                <Legend wrapperStyle={{ fontSize: 11, color: '#8CA3BF' }} iconType="square" iconSize={8} />
                <Bar dataKey="Total" fill="#22D3EE" fillOpacity={0.7} radius={[2, 2, 0, 0]} maxBarSize={26} />
                <Bar dataKey="Passed" fill="#34D399" fillOpacity={0.7} radius={[2, 2, 0, 0]} maxBarSize={26} />
              </ComposedChart>
            </ResponsiveContainer>
          )}
        </ChartCard>

        <ChartCard title="Hourly trend — volume, failures, inference" height={260}>
          {hourly.length === 0 ? (
            <EmptyState icon={Timer} title="No hourly data" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={hourly} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={GRID_COLOR} strokeDasharray="2 4" vertical={false} />
                <XAxis dataKey="hour" tick={AXIS_STYLE} interval={7} />
                <YAxis yAxisId="count" tick={AXIS_STYLE} allowDecimals={false} width={36} />
                <YAxis yAxisId="ms" orientation="right" tick={AXIS_STYLE} width={44} />
                <Tooltip content={<DarkTooltip />} cursor={{ fill: 'rgba(34,211,238,0.06)' }} />
                <Legend wrapperStyle={{ fontSize: 11, color: '#8CA3BF' }} iconType="square" iconSize={8} />
                <Bar yAxisId="count" dataKey="Total" name="inspected" fill="#22D3EE" fillOpacity={0.65} maxBarSize={12} />
                <Bar yAxisId="count" dataKey="Failed" name="failed" fill="#F87171" fillOpacity={0.8} maxBarSize={12} />
                <Line yAxisId="ms" type="monotone" dataKey="Avg inference" stroke="#34D399" strokeWidth={2} dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
      </div>

      {/* by production line */}
      <Panel title="Defects by production line">
        {(defects?.by_line ?? []).length === 0 ? (
          <EmptyState icon={Factory} title="No per-line data" />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {(defects?.by_line ?? []).map((line) => {
              const items = Object.entries(line.defects)
                .map(([cls, count]) => ({ name: humanizeClass(cls), count: count as number }))
                .sort((a, b) => b.count - a.count);
              return (
                <div key={line.line} className="border border-edge rounded-md bg-navy/40 p-4">
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-sm text-ink flex items-center gap-2">
                      <Factory size={14} className="text-dim" aria-hidden />
                      {line.line === 'line01' ? 'Assembly Line 01' : line.line}
                    </span>
                    <span className="font-mono text-xs text-mute">{line.line}</span>
                  </div>
                  {items.length === 0 ? (
                    <p className="text-xs text-dim">No defects recorded.</p>
                  ) : (
                    <ul className="space-y-2">
                      {items.map((item) => {
                        const max = items[0].count;
                        return (
                          <li key={item.name} className="flex items-center gap-2 text-xs">
                            <span className="w-40 shrink-0 truncate text-dim">{item.name}</span>
                            <div className="flex-1 h-2 bg-edge/60 rounded overflow-hidden">
                              <div
                                className="h-full bg-accent"
                                style={{ width: `${(item.count / max) * 100}%` }}
                              />
                            </div>
                            <span className="font-mono tabular text-dim w-10 text-right">{item.count}</span>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Panel>
    </PageContainer>
  );
}
