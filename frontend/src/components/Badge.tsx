import { ScanLine } from 'lucide-react';
import { isDemoEngine } from '@/utils/format';

export type BadgeVariant = 'pass' | 'fail' | 'warn' | 'info' | 'demo' | 'neutral' | 'accent';

const VARIANT_CLASS: Record<BadgeVariant, string> = {
  pass: 'bg-pass/10 text-pass border-pass/40',
  fail: 'bg-fail/10 text-fail border-fail/40',
  warn: 'bg-warn/10 text-warn border-warn/40',
  info: 'bg-accent/10 text-accent border-accent/40',
  demo: 'bg-warn/15 text-warn border-warn/50',
  neutral: 'bg-edge/60 text-dim border-edge',
  accent: 'bg-accent/15 text-accent border-accent/50',
};

interface BadgeProps {
  variant?: BadgeVariant;
  children: React.ReactNode;
  className?: string;
  mono?: boolean;
  title?: string;
}

export function Badge({
  variant = 'neutral',
  children,
  className = '',
  mono = false,
  title,
}: BadgeProps): JSX.Element {
  return (
    <span
      title={title}
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 border rounded text-[10px] font-semibold uppercase tracking-wide whitespace-nowrap ${
        VARIANT_CLASS[variant]
      } ${mono ? 'font-mono' : ''} ${className}`}
    >
      {children}
    </span>
  );
}

/** PASS / FAIL result badge. */
export function ResultBadge({ result }: { result: string }): JSX.Element {
  return (
    <Badge variant={result === 'PASS' ? 'pass' : 'fail'}>
      {result === 'PASS' ? 'PASS' : 'FAIL'}
    </Badge>
  );
}

/** Engine badge — honest "Demo CV" labeling for the classical-cv-demo engine. */
export function EngineBadge({
  engine,
  isDemo,
}: {
  engine: string;
  isDemo?: boolean;
}): JSX.Element {
  if (isDemo || isDemoEngine(engine)) {
    return (
      <Badge variant="demo" title={`${engine} — rule-based demo engine, not a neural model`}>
        <ScanLine size={10} aria-hidden /> Demo CV
      </Badge>
    );
  }
  return (
    <Badge variant="info" mono title={engine}>
      {engine}
    </Badge>
  );
}

/** Status chip with live pulse dot (used for lines, cameras, models). */
export function StatusDot({
  status,
  pulse = false,
}: {
  status: 'ok' | 'idle' | 'error' | 'warn';
  pulse?: boolean;
}): JSX.Element {
  const color =
    status === 'ok'
      ? 'bg-pass'
      : status === 'error'
        ? 'bg-fail'
        : status === 'warn'
          ? 'bg-warn'
          : 'bg-mute';
  return (
    <span className={`inline-block w-2 h-2 rounded-full ${color} ${pulse ? 'dot-pulse' : ''}`} />
  );
}
