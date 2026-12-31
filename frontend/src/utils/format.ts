/**
 * Formatting helpers: UTC times, durations, percentages, uptime.
 * Backend timestamps are naive UTC strings ("2026-12-22T08:53:44.054429").
 */

/** Parse a naive (or ISO) datetime string as UTC. */
export function parseUtc(value: string): Date {
  if (!value) return new Date(NaN);
  const needsZ = !/[zZ]|[+-]\d{2}:?\d{2}$/.test(value);
  return new Date(needsZ ? `${value}Z` : value);
}

const pad2 = (n: number): string => String(n).padStart(2, '0');

/** "2026-12-22 08:53:44" (UTC). */
export function fmtDateTime(value: string): string {
  const d = parseUtc(value);
  if (Number.isNaN(d.getTime())) return '—';
  return (
    `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())} ` +
    `${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())}`
  );
}

/** "08:53:44" (UTC). */
export function fmtTime(value: string): string {
  const d = parseUtc(value);
  if (Number.isNaN(d.getTime())) return '—';
  return `${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())}`;
}

/** "2m ago" / "just now" / "3h ago". */
export function fmtRelative(value: string): string {
  const d = parseUtc(value);
  if (Number.isNaN(d.getTime())) return '—';
  const diffMs = Date.now() - d.getTime();
  const s = Math.floor(diffMs / 1000);
  if (s < 5) return 'just now';
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ${m % 60}m ago`;
  const days = Math.floor(h / 24);
  return `${days}d ${h % 24}h ago`;
}

/** "21.4 ms" / "1.23 s". */
export function fmtMs(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  if (value >= 1000) return `${(value / 1000).toFixed(2)} s`;
  return `${value.toFixed(value >= 100 ? 0 : 1)} ms`;
}

/** 0.5758 -> "57.6%". */
export function fmtPct(fraction: number | null | undefined, digits = 1): string {
  if (fraction === null || fraction === undefined || Number.isNaN(fraction)) return '—';
  return `${(fraction * 100).toFixed(digits)}%`;
}

/** 0.97 -> "97%". */
export function fmtConfidence(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return `${Math.round(value * 100)}%`;
}

/** 3725 -> "1h 02m 05s". */
export function fmtUptime(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || Number.isNaN(seconds) || seconds < 0) return '—';
  const s = Math.floor(seconds);
  const days = Math.floor(s / 86400);
  const hours = Math.floor((s % 86400) / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const secs = s % 60;
  if (days > 0) return `${days}d ${pad2(hours)}h ${pad2(mins)}m`;
  if (hours > 0) return `${hours}h ${pad2(mins)}m ${pad2(secs)}s`;
  if (mins > 0) return `${mins}m ${pad2(secs)}s`;
  return `${secs}s`;
}

/** 36.483 -> "36.5". */
export function fmtNum(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return value.toFixed(digits);
}

/** Truncate long ids: "45a3d539…" */
export function shortId(value: string | null | undefined, len = 8): string {
  if (!value) return '—';
  return value.length > len ? `${value.slice(0, len)}…` : value;
}

/** "classical-cv-demo" -> true */
export function isDemoEngine(engine: string | null | undefined): boolean {
  if (!engine) return false;
  return engine.toLowerCase().includes('demo');
}

/** Humanize a defect class: "surface_scratch" -> "Surface Scratch" */
export function humanizeClass(cls: string): string {
  return cls
    .split('_')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');
}

/** Now as "HH:MM:SS" UTC (for the live clock). */
export function nowUtcClock(): string {
  const d = new Date();
  return `${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())}`;
}

export function nowUtcDate(): string {
  const d = new Date();
  return `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())}`;
}
