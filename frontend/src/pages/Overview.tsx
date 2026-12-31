/**
 * Overview — command center KPIs, charts and the latest inspections.
 * Auto-refreshes every 10s.
 */
import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Factory,
  Gauge,
  ShieldAlert,
  Timer,
  XCircle,
  Zap,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { getAnalyticsDefects, getDashboardOverview } from '@/api/client';
import type { AnalyticsDefects, DashboardOverview } from '@/api/types';
import { PageContainer } from '@/components/Layout';
import { Panel, ChartCard } from '@/components/Panel';
import { StatCard } from '@/components/StatCard';
import { DataTable } from '@/components/DataTable';
import { EngineBadge, ResultBadge, StatusDot } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { LoadingBlock } from '@/components/Spinner';
import { fmtMs, fmtNum, fmtPct, fmtUptime, humanizeClass } from '@/utils/format';

const REFRESH_MS = 10000;

const AXIS_STYLE = { stroke: '#55677D', fontSize: 10, fontFamily: 'ui-monospace, monospace' };
const GRID_COLOR = '#1C2A3A';

function DarkTooltip(props: { active?: boolean; payload?: Array<{ name?: string; value?: number | string; fill?: string }>; label?: string | number }) {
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

export function OverviewPage(): JSX.Element {
  const navigate = useNavigate();
  const [overview, setOverview] = useState<DashboardOverview | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsDefects | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async (silent: boolean) => {
    if (!silent) setLoading(true);
    try {
      const [ov, an] = await Promise.all([getDashboardOverview(), getAnalyticsDefects(7)]);
      setOverview(ov);
      setAnalytics(an);
      setError(null);
    } catch {
      if (!silent) setError('Failed to load dashboard data. Check that the backend is reachable.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchData(false);
    const t = window.setInterval(() => void fetchData(true), REFRESH_MS);
    return () => window.clearInterval(t);
  }, [fetchData]);

  if (loading && overview === null) {
    return (
      <PageContainer>
        <LoadingBlock label="Loading command center…" />
      </PageContainer>
    );
  }

  if (error !== null || overview === null) {
    return (
      <PageContainer>
        <Panel title="Overview">
          <EmptyState
            icon={AlertTriangle}
            title="Dashboard unavailable"
            message={error ?? 'No data returned by the backend.'}
            action={
              <button
                type="button"
                onClick={() => void fetchData(false)}
                className="px-3 py-1.5 text-xs bg-accent/10 border border-accent/40 text-accent rounded hover:bg-accent/20 transition-colors"
              >
                Retry
              </button>
            }
          />
        </Panel>
      </PageContainer>
    );
  }

  const donutData = [
    { name: 'PASS', value: overview.passed, fill: '#34D399' },
    { name: 'FAIL', value: overview.failed, fill: '#F87171' },
  ];
  const distribution = (analytics?.distribution ?? []).map((d) => ({
    name: humanizeClass(d.defect_class),
    count: d.count,
  }));
  const volume = (analytics?.volume ?? []).map((v) => ({ date: v.date.slice(5), Total: v.total, Passed: v.passed }));
  const hourly = (analytics?.hourly ?? []).slice(-24).map((h) => ({
    hour: h.hour.slice(11),
    Total: h.total,
    Failed: h.failed,
  }));

  return (
    <PageContainer>
      {/* KPI row */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-4">
        <StatCard label="Inspected" value={String(overview.total_inspections)} sub="all-time total" icon={Gauge} accent="accent" />
        <StatCard label="Passed" value={String(overview.passed)} sub={fmtPct(overview.pass_rate)} icon={CheckCircle2} accent="pass" />
        <StatCard label="Failed" value={String(overview.failed)} sub={fmtPct(1 - overview.pass_rate)} icon={XCircle} accent="fail" />
        <StatCard label="Defect rate" value={fmtPct(overview.defect_rate)} sub="defects / inspections" icon={ShieldAlert} accent="warn" />
        <StatCard label="Avg inference" value={fmtMs(overview.avg_inference_ms)} sub={fmtMs(overview.avg_processing_ms) + ' pipeline'} icon={Zap} accent="accent" />
        <StatCard label="Uptime" value={fmtUptime(overview.system_uptime_s)} sub={overview.live_fps !== null ? `live ${fmtNum(overview.live_fps)} fps` : 'no live stream'} icon={Timer} accent="neutral" />
      </div>

      {/* Charts row 1: donut + distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <ChartCard title="Pass / Fail split" height={280}>
          <div className="relative h-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={donutData}
                  dataKey="value"
                  nameKey="name"
                  innerRadius="62%"
                  outerRadius="85%"
                  paddingAngle={3}
                  stroke="#101826"
                  strokeWidth={2}
                >
                  {donutData.map((d) => (
                    <Cell key={d.name} fill={d.fill} />
                  ))}
                </Pie>
                <Tooltip content={<DarkTooltip />} />
              </PieChart>
            </ResponsiveContainer>
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className="text-center">
                <div className="text-2xl font-mono tabular text-ink">{fmtPct(overview.pass_rate, 0)}</div>
                <div className="text-[10px] uppercase tracking-wider text-mute">pass rate</div>
              </div>
            </div>
            <div className="absolute bottom-0 inset-x-0 flex justify-center gap-6 pointer-events-none">
              <span className="flex items-center gap-1.5 text-xs text-dim">
                <span className="w-2 h-2 rounded-full bg-pass" /> PASS {overview.passed}
              </span>
              <span className="flex items-center gap-1.5 text-xs text-dim">
                <span className="w-2 h-2 rounded-full bg-fail" /> FAIL {overview.failed}
              </span>
            </div>
          </div>
        </ChartCard>

        <ChartCard title="Defect distribution (7d)" height={280} className="lg:col-span-2">
          {distribution.length === 0 ? (
            <EmptyState icon={CheckCircle2} title="No defects recorded" message="Zero defect detections in the selected window." />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={distribution} margin={{ top: 8, right: 8, bottom: 30, left: 0 }}>
                <CartesianGrid stroke={GRID_COLOR} strokeDasharray="2 4" vertical={false} />
                <XAxis dataKey="name" tick={AXIS_STYLE} angle={-30} textAnchor="end" interval={0} height={60} />
                <YAxis tick={AXIS_STYLE} allowDecimals={false} width={36} />
                <Tooltip content={<DarkTooltip />} cursor={{ fill: 'rgba(34,211,238,0.06)' }} />
                <Bar dataKey="count" name="defects" fill="#22D3EE" radius={[2, 2, 0, 0]} maxBarSize={34} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
      </div>

      {/* Charts row 2: volume + hourly */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <ChartCard title="Production volume (7d)" height={240}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={volume} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="volTotal" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#22D3EE" stopOpacity={0.35} />
                  <stop offset="100%" stopColor="#22D3EE" stopOpacity={0.02} />
                </linearGradient>
                <linearGradient id="volPass" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#34D399" stopOpacity={0.3} />
                  <stop offset="100%" stopColor="#34D399" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke={GRID_COLOR} strokeDasharray="2 4" vertical={false} />
              <XAxis dataKey="date" tick={AXIS_STYLE} />
              <YAxis tick={AXIS_STYLE} allowDecimals={false} width={36} />
              <Tooltip content={<DarkTooltip />} />
              <Area type="monotone" dataKey="Total" stroke="#22D3EE" fill="url(#volTotal)" strokeWidth={2} />
              <Area type="monotone" dataKey="Passed" stroke="#34D399" fill="url(#volPass)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Hourly inspection stats (last 24h)" height={240}>
          {hourly.length === 0 ? (
            <EmptyState icon={Clock} title="No hourly data" />
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={hourly} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={GRID_COLOR} strokeDasharray="2 4" vertical={false} />
                <XAxis dataKey="hour" tick={AXIS_STYLE} interval={3} />
                <YAxis tick={AXIS_STYLE} allowDecimals={false} width={36} />
                <Tooltip content={<DarkTooltip />} cursor={{ fill: 'rgba(34,211,238,0.06)' }} />
                <Bar dataKey="Total" fill="#22D3EE" radius={[2, 2, 0, 0]} maxBarSize={14} />
                <Bar dataKey="Failed" fill="#F87171" radius={[2, 2, 0, 0]} maxBarSize={14} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
      </div>

      {/* Lines + recent */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Panel title="Production lines" bodyClassName="p-4 space-y-3">
          {overview.lines.length === 0 ? (
            <EmptyState icon={Factory} title="No production lines" />
          ) : (
            overview.lines.map((line) => (
              <div key={line.code} className="border border-edge rounded p-3 flex items-center gap-3">
                <StatusDot status={line.status === 'running' ? 'ok' : 'idle'} pulse={line.status === 'running'} />
                <div className="min-w-0 flex-1">
                  <div className="text-sm text-ink truncate">{line.name}</div>
                  <div className="text-[11px] text-mute font-mono">{line.code}</div>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-sm font-mono tabular text-ink">{line.total}</div>
                  <div className="text-[11px] text-mute">pass {fmtPct(line.pass_rate, 0)}</div>
                </div>
                <span
                  className={`text-[10px] uppercase tracking-wider px-1.5 py-0.5 border rounded ${
                    line.status === 'running'
                      ? 'text-pass border-pass/40 bg-pass/10'
                      : 'text-mute border-edge bg-edge/40'
                  }`}
                >
                  {line.status}
                </span>
              </div>
            ))
          )}
        </Panel>

        <Panel
          title="Recent inspections"
          className="lg:col-span-2"
          actions={
            <button
              type="button"
              onClick={() => navigate('/history')}
              className="text-[11px] text-accent hover:underline"
            >
              View all
            </button>
          }
        >
          <DataTable
            columns={[
              {
                key: 'time',
                header: 'Time (UTC)',
                render: (r) => (
                  <span className="flex items-center gap-1.5">
                    <Activity size={12} className="text-mute" aria-hidden />
                    <RecentTime iso={r.inspected_at} />
                  </span>
                ),
              },
              { key: 'result', header: 'Result', render: (r) => <ResultBadge result={r.result} /> },
              { key: 'product', header: 'Product', render: (r) => <span className="font-mono text-xs">{r.product_type_code}</span> },
              {
                key: 'defects',
                header: 'Defects',
                className: 'tabular',
                render: (r) => (
                  <span className={r.defect_count > 0 ? 'text-fail font-semibold' : 'text-dim'}>
                    {r.defect_count}
                  </span>
                ),
              },
              { key: 'engine', header: 'Engine', render: (r) => <EngineBadge engine={r.engine} /> },
            ]}
            rows={overview.recent}
            rowKey={(r) => r.inspection_uid}
            onRowClick={(r) => navigate(`/history?uid=${r.inspection_uid}`)}
            emptyState={<EmptyState icon={Clock} title="No inspections yet" message="Run the live inspection loop to produce results." />}
          />
        </Panel>
      </div>
    </PageContainer>
  );
}

function RecentTime({ iso }: { iso: string }): JSX.Element {
  const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
  const str = Number.isNaN(d.getTime())
    ? '—'
    : d.toISOString().slice(11, 19);
  return <span className="font-mono text-xs">{str}</span>;
}
