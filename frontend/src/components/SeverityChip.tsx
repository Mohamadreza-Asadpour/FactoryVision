import { severityColor } from './BBoxOverlay';

interface SeverityChipProps {
  severity: string;
}

const BG_ALPHA: Record<string, string> = {
  critical: 'bg-fail/10',
  major: 'bg-warn/10',
  minor: 'bg-accent/10',
};

/** Colored severity chip: critical (red), major (amber), minor (cyan). */
export function SeverityChip({ severity }: SeverityChipProps): JSX.Element {
  const sev = severity.toLowerCase();
  const color = severityColor(sev);
  return (
    <span
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 border rounded text-[10px] font-semibold uppercase tracking-wide ${
        BG_ALPHA[sev] ?? 'bg-edge/40'
      }`}
      style={{ borderColor: `${color}66`, color }}
    >
      <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: color }} />
      {sev}
    </span>
  );
}
