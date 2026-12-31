import type { LucideIcon } from 'lucide-react';

type Accent = 'accent' | 'pass' | 'fail' | 'warn' | 'neutral';

const ACCENT_TEXT: Record<Accent, string> = {
  accent: 'text-accent',
  pass: 'text-pass',
  fail: 'text-fail',
  warn: 'text-warn',
  neutral: 'text-ink',
};

const ACCENT_BAR: Record<Accent, string> = {
  accent: 'bg-accent',
  pass: 'bg-pass',
  fail: 'bg-fail',
  warn: 'bg-warn',
  neutral: 'bg-mute',
};

interface StatCardProps {
  label: string;
  value: string;
  sub?: string;
  icon?: LucideIcon;
  accent?: Accent;
  mono?: boolean;
}

export function StatCard({
  label,
  value,
  sub,
  icon: Icon,
  accent = 'neutral',
  mono = true,
}: StatCardProps): JSX.Element {
  return (
    <div className="bg-panel border border-edge rounded-md p-4 flex flex-col gap-1.5 relative overflow-hidden">
      <div className={`absolute left-0 top-0 bottom-0 w-0.5 ${ACCENT_BAR[accent]}`} />
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-dim">{label}</span>
        {Icon !== undefined && <Icon size={14} className="text-mute shrink-0" aria-hidden />}
      </div>
      <div
        className={`text-2xl leading-tight tabular ${mono ? 'font-mono' : 'font-semibold'} ${ACCENT_TEXT[accent]}`}
      >
        {value}
      </div>
      {sub !== undefined && <div className="text-xs text-mute">{sub}</div>}
    </div>
  );
}
