/**
 * Production Lines — per-line cards with camera, throughput, PLC counters,
 * belt slot visualization, rejector state and MQTT connection panel.
 * Plus a simulator status strip. Auto-refresh every 5s.
 */
import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  Camera,
  CheckCircle2,
  CircleDot,
  Cpu,
  Factory,
  Gauge,
  Radio,
  RefreshCw,
  ShieldOff,
  ShieldCheck,
  TriangleAlert,
  XCircle,
  Zap,
} from 'lucide-react';
import { getLines, getSimulatorStatus } from '@/api/client';
import { ApiError } from '@/api/client';
import type { BeltSlot, LineStatus, SimulatorStatus } from '@/api/types';
import { PageContainer } from '@/components/Layout';
import { Panel } from '@/components/Panel';
import { Badge, StatusDot } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { LoadingBlock } from '@/components/Spinner';
import { fmtPct } from '@/utils/format';

const REFRESH_MS = 5000;

export function LinesPage(): JSX.Element {
  const [lines, setLines] = useState<LineStatus[] | null>(null);
  const [sim, setSim] = useState<SimulatorStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdate, setLastUpdate] = useState<string>('—');

  const fetchAll = useCallback(async (silent: boolean) => {
    if (!silent) setLoading(true);
    try {
      const [l, s] = await Promise.all([getLines(), getSimulatorStatus()]);
      setLines(l);
      setSim(s);
      setError(null);
      setLastUpdate(new Date().toISOString().slice(11, 19));
    } catch (err) {
      if (!silent) setError(err instanceof ApiError ? err.message : 'Failed to load production lines.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchAll(false);
    const t = window.setInterval(() => void fetchAll(true), REFRESH_MS);
    return () => window.clearInterval(t);
  }, [fetchAll]);

  if (loading && lines === null) {
    return (
      <PageContainer>
        <LoadingBlock label="Reading shopfloor status…" />
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      {error !== null && (
        <div className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2" role="alert">
          {error}
        </div>
      )}

      {/* Simulator status strip */}
      {sim !== null && (
        <Panel
          title="Simulator status"
          subtitle="Demo mode — simulated camera feeding the inspection worker"
          actions={
            <span className="text-[11px] font-mono text-mute" title="Last refresh (UTC)">
              {lastUpdate}
            </span>
          }
          bodyClassName="p-4"
        >
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
            <StripStat label="Camera" value={sim.camera.type} sub={sim.camera.product_type_code} />
            <StripStat label="Scenarios" value={String(sim.camera.scenario_count)} sub="defect scripts" />
            <StripStat label="Frames served" value={String(sim.camera.frames_served)} sub="since boot" />
            <StripStat label="Worker processed" value={String(sim.worker.processed)} accent="text-pass" sub={`dropped ${sim.worker.dropped}`} />
            <StripStat label="Queued" value={String(sim.worker.queued)} accent={sim.worker.queued > 5 ? 'text-warn' : 'text-ink'} sub="in-flight frames" />
            <StripStat
              label="MQTT"
              value={sim.mqtt.connected ? 'connected' : 'down'}
              accent={sim.mqtt.connected ? 'text-pass' : 'text-fail'}
              sub={`${sim.mqtt.mode} · ${sim.mqtt.prefix}`}
            />
          </div>
        </Panel>
      )}

      {/* Line cards */}
      {(lines ?? []).length === 0 ? (
        <Panel title="Production lines">
          <EmptyState icon={Factory} title="No lines configured" />
        </Panel>
      ) : (
        <div className="grid grid-cols-1 2xl:grid-cols-2 gap-5">
          {(lines ?? []).map((line) => (
            <LineCard key={line.code} line={line} />
          ))}
        </div>
      )}
    </PageContainer>
  );
}

function StripStat({
  label,
  value,
  sub,
  accent = 'text-ink',
}: {
  label: string;
  value: string;
  sub?: string;
  accent?: string;
}): JSX.Element {
  return (
    <div className="border border-edge rounded p-2.5 bg-navy/40">
      <div className="text-[10px] uppercase tracking-wider text-mute mb-1">{label}</div>
      <div className={`font-mono text-sm tabular capitalize ${accent}`}>{value}</div>
      {sub !== undefined && <div className="text-[10px] text-mute mt-0.5 font-mono">{sub}</div>}
    </div>
  );
}

function LineCard({ line }: { line: LineStatus }): JSX.Element {
  const running = line.status === 'running';
  return (
    <Panel
      title={
        <span className="flex items-center gap-2">
          <Factory size={13} aria-hidden />
          {line.name}
          <span className="font-mono text-mute">({line.code})</span>
        </span>
      }
      actions={
        <span
          className={`flex items-center gap-1.5 text-[11px] uppercase tracking-wider ${
            running ? 'text-pass' : 'text-mute'
          }`}
        >
          <StatusDot status={running ? 'ok' : 'idle'} pulse={running} />
          {line.status}
        </span>
      }
      bodyClassName="p-4 space-y-4"
    >
      {/* camera + throughput */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="border border-edge rounded p-2.5">
          <div className="text-[10px] uppercase tracking-wider text-mute mb-1 flex items-center gap-1.5">
            <Camera size={11} aria-hidden /> Camera
          </div>
          <div className="font-mono text-sm text-ink">{line.camera_code}</div>
          <div className="flex items-center gap-1.5 text-[11px] mt-1">
            <StatusDot status={line.camera_online ? 'ok' : 'error'} pulse={line.camera_online} />
            <span className={line.camera_online ? 'text-pass' : 'text-fail'}>
              {line.camera_online ? 'online' : 'offline'}
            </span>
          </div>
        </div>
        <div className="border border-edge rounded p-2.5">
          <div className="text-[10px] uppercase tracking-wider text-mute mb-1 flex items-center gap-1.5">
            <Gauge size={11} aria-hidden /> Throughput / h
          </div>
          <div className="font-mono text-sm text-ink tabular">{line.throughput_last_hour}</div>
          <div className="text-[10px] text-mute mt-1">parts inspected</div>
        </div>
        <div className="border border-edge rounded p-2.5">
          <div className="text-[10px] uppercase tracking-wider text-mute mb-1 flex items-center gap-1.5">
            <Activity size={11} aria-hidden /> Pass rate / h
          </div>
          <div className="font-mono text-sm tabular">
            <span className={line.pass_rate_last_hour !== null && line.pass_rate_last_hour >= 0.9 ? 'text-pass' : line.pass_rate_last_hour !== null && line.pass_rate_last_hour < 0.7 ? 'text-fail' : 'text-warn'}>
              {fmtPct(line.pass_rate_last_hour, 1)}
            </span>
          </div>
          <div className="text-[10px] text-mute mt-1">last 60 min</div>
        </div>
        <div className="border border-edge rounded p-2.5">
          <div className="text-[10px] uppercase tracking-wider text-mute mb-1 flex items-center gap-1.5">
            <Radio size={11} aria-hidden /> MQTT
          </div>
          <div className="flex items-center gap-1.5 text-sm">
            <StatusDot status={line.mqtt.connected ? 'ok' : 'error'} pulse={line.mqtt.connected} />
            <span className="font-mono text-xs text-ink">{line.mqtt.mode}</span>
          </div>
          <div className="text-[10px] text-mute mt-1 font-mono">
            {line.mqtt.host !== null && line.mqtt.port !== null ? `${line.mqtt.host}:${line.mqtt.port}` : 'internal bus'} · {line.mqtt.prefix}
          </div>
        </div>
      </div>

      {/* PLC panel */}
      {Object.keys(line.plc).length > 0 ? (
        <section aria-label={`PLC state for ${line.code}`} className="border border-edge rounded p-3 space-y-3 bg-navy/40">
          <header className="flex items-center justify-between gap-2 flex-wrap">
            <h3 className="text-[10px] font-semibold uppercase tracking-wider text-dim flex items-center gap-1.5">
              <Cpu size={12} aria-hidden /> PLC — {line.plc.line_id ?? line.code}
            </h3>
            <div className="flex items-center gap-2 flex-wrap text-[11px]">
              <Badge variant={line.plc.running === true ? 'pass' : 'warn'}>
                {line.plc.running === true ? 'running' : 'stopped'}
              </Badge>
              <Badge variant="neutral" mono>mode: {line.plc.mode ?? '—'}</Badge>
              {line.plc.tags?.estop === true && <Badge variant="fail">E-STOP</Badge>}
            </div>
          </header>

          {/* counters */}
          <div className="grid grid-cols-3 md:grid-cols-5 gap-2">
            <CounterChip label="Passed" value={line.plc.counters?.passed ?? 0} icon={CheckCircle2} tone="text-pass" />
            <CounterChip label="Failed" value={line.plc.counters?.failed ?? 0} icon={XCircle} tone="text-fail" />
            <CounterChip label="Rejected" value={line.plc.counters?.rejected ?? 0} icon={ShieldOff} tone="text-warn" />
            <CounterChip label="Invalid events" value={line.plc.counters?.invalid_events ?? 0} icon={TriangleAlert} tone="text-mute" />
            <CounterChip label="Cycles" value={line.plc.counters?.cycles ?? 0} icon={RefreshCw} tone="text-accent" />
          </div>

          {/* rejector */}
          <div className="flex flex-wrap items-center gap-4 text-xs">
            <span className="flex items-center gap-1.5">
              {line.plc.rejector?.armed === true ? (
                <>
                  <ShieldCheck size={14} className="text-pass" aria-hidden />
                  <span className="text-pass">rejector armed</span>
                </>
              ) : (
                <>
                  <ShieldOff size={14} className="text-fail" aria-hidden />
                  <span className="text-fail">rejector disarmed</span>
                </>
              )}
            </span>
            <span className="text-dim">
              actuations <span className="font-mono text-ink tabular">{line.plc.rejector?.actuations ?? 0}</span>
            </span>
            <span className="text-dim">
              last{' '}
              <span className="font-mono text-ink">
                {line.plc.rejector?.last !== null && line.plc.rejector?.last !== undefined
                  ? JSON.stringify(line.plc.rejector.last)
                  : '—'}
              </span>
            </span>
          </div>

          {/* belt visualization */}
          <div>
            <div className="text-[10px] uppercase tracking-wider text-mute mb-1.5">Belt snapshot</div>
            <div className="flex items-stretch gap-1.5 overflow-x-auto pb-1">
              {(line.plc.belt ?? []).map((slot) => (
                <BeltSlotView key={slot.slot} slot={slot} />
              ))}
              {(line.plc.belt ?? []).length === 0 && (
                <span className="text-xs text-mute">No belt data reported.</span>
              )}
            </div>
          </div>

          {/* last events */}
          <div>
            <div className="text-[10px] uppercase tracking-wider text-mute mb-1.5">Last PLC events</div>
            {(line.plc.last_events ?? []).length === 0 ? (
              <p className="text-xs text-mute">No events in the recent window.</p>
            ) : (
              <ul className="space-y-1 max-h-32 overflow-y-auto pr-1">
                {(line.plc.last_events ?? []).slice(-12).map((ev, i) => (
                  <li key={i} className="text-[11px] font-mono text-dim flex items-center gap-2">
                    <Zap size={10} className="text-warn shrink-0" aria-hidden />
                    <span className="text-ink">{String(ev.event ?? ev.type ?? 'event')}</span>
                    {ev.product_uid !== undefined && <span>{String(ev.product_uid).slice(0, 8)}</span>}
                    {ev.result !== undefined && (
                      <span className={String(ev.result) === 'PASS' ? 'text-pass' : 'text-fail'}>
                        {String(ev.result)}
                      </span>
                    )}
                    {ev.ts !== undefined && <span className="text-mute ml-auto">{String(ev.ts)}</span>}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      ) : (
        <div className="border border-edge rounded p-3 text-xs text-mute flex items-center gap-2 bg-navy/40">
          <CircleDot size={13} aria-hidden />
          PLC not reporting for this line (line idle / no embedded controller).
        </div>
      )}
    </Panel>
  );
}

function CounterChip({
  label,
  value,
  icon: Icon,
  tone,
}: {
  label: string;
  value: number;
  icon: typeof CheckCircle2;
  tone: string;
}): JSX.Element {
  return (
    <div className="border border-edge rounded p-2 flex items-center gap-2 bg-panel/60">
      <Icon size={13} className={`${tone} shrink-0`} aria-hidden />
      <div className="min-w-0">
        <div className="text-[9px] uppercase tracking-wider text-mute truncate">{label}</div>
        <div className={`font-mono text-sm tabular ${tone}`}>{value}</div>
      </div>
    </div>
  );
}

function BeltSlotView({ slot }: { slot: BeltSlot }): JSX.Element {
  const empty = slot.product_uid === null;
  const rejected = slot.rejected;
  const result = slot.result;
  let border = 'border-edge';
  let bg = 'bg-panel/40';
  let text = 'text-mute';
  if (rejected) {
    border = 'border-fail/60';
    bg = 'bg-fail/10';
    text = 'text-fail';
  } else if (result === 'PASS') {
    border = 'border-pass/50';
    bg = 'bg-pass/10';
    text = 'text-pass';
  } else if (result === 'FAIL') {
    border = 'border-fail/50';
    bg = 'bg-fail/10';
    text = 'text-fail';
  } else if (!empty) {
    border = 'border-warn/40';
    bg = 'bg-warn/10';
    text = 'text-warn';
  }
  return (
    <div
      className={`relative w-16 h-16 border rounded-md ${border} ${bg} flex flex-col items-center justify-center gap-0.5 shrink-0`}
      title={`slot ${slot.slot} — ${empty ? 'empty' : `${slot.type ?? 'product'} (${result ?? 'pending'})`}`}
    >
      <span className="absolute top-0.5 left-1 text-[9px] font-mono text-mute">{slot.slot}</span>
      {rejected && <ShieldOff size={11} className="text-fail absolute top-1 right-1" aria-hidden />}
      {empty ? (
        <span className="text-[10px] text-mute">empty</span>
      ) : (
        <>
          <span className={`text-[9px] font-mono ${text}`}>{(slot.type ?? 'part').slice(0, 8)}</span>
          <span className={`text-[9px] font-bold uppercase ${text}`}>{result ?? 'pending'}</span>
          <span className="text-[8px] font-mono text-mute">{slot.product_uid?.slice(0, 6) ?? ''}</span>
        </>
      )}
    </div>
  );
}

