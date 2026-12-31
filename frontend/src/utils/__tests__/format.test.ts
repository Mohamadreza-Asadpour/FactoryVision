import { describe, it, expect } from 'vitest';
import {
  parseUtc,
  fmtDateTime,
  fmtTime,
  fmtMs,
  fmtPct,
  fmtConfidence,
  fmtUptime,
  isDemoEngine,
  humanizeClass,
} from '../format';

describe('parseUtc', () => {
  it('treats naive backend timestamps as UTC', () => {
    const d = parseUtc('2026-12-22T08:53:44.054429');
    expect(d.toISOString()).toBe('2026-12-22T08:53:44.054Z');
  });

  it('keeps explicit-offset timestamps unchanged', () => {
    const d = parseUtc('2026-12-22T08:53:44+02:00');
    expect(d.toISOString()).toBe('2026-12-22T06:53:44.000Z');
  });

  it('returns an invalid date for empty input', () => {
    expect(Number.isNaN(parseUtc('').getTime())).toBe(true);
  });
});

describe('fmtDateTime / fmtTime', () => {
  it('formats a naive timestamp as readable UTC', () => {
    expect(fmtDateTime('2026-12-22T08:53:44')).toBe('2026-12-22 08:53:44');
    expect(fmtTime('2026-12-22T08:53:44')).toBe('08:53:44');
  });

  it('uses an em-dash for invalid input', () => {
    expect(fmtDateTime('')).toBe('—');
    expect(fmtTime('')).toBe('—');
  });
});

describe('fmtMs', () => {
  it('formats milliseconds with one decimal', () => {
    expect(fmtMs(24.916)).toBe('24.9 ms');
    expect(fmtMs(0)).toBe('0.0 ms');
  });

  it('handles null/undefined', () => {
    expect(fmtMs(null)).toBe('—');
    expect(fmtMs(undefined)).toBe('—');
  });
});

describe('fmtPct / fmtConfidence', () => {
  it('converts 0..1 ratios to percentages', () => {
    expect(fmtPct(0.504)).toBe('50.4%');
    expect(fmtPct(1)).toBe('100.0%');
    expect(fmtPct(null)).toBe('—');
  });

  it('formats confidence values', () => {
    expect(fmtConfidence(0.97)).toBe('97%');
    expect(fmtConfidence(null)).toBe('—');
  });
});

describe('fmtUptime', () => {
  it('builds human-readable uptime strings', () => {
    expect(fmtUptime(59)).toBe('59s');
    expect(fmtUptime(90)).toBe('1m 30s');
    expect(fmtUptime(3725)).toBe('1h 02m 05s');
    expect(fmtUptime(null)).toBe('—');
  });
});

describe('isDemoEngine / humanizeClass', () => {
  it('flags the classical demo engine only', () => {
    expect(isDemoEngine('classical-cv-demo')).toBe(true);
    expect(isDemoEngine('onnx-yolo')).toBe(false);
    expect(isDemoEngine(null)).toBe(false);
  });

  it('humanizes snake_case defect classes', () => {
    expect(humanizeClass('surface_scratch')).toBe('Surface Scratch');
    expect(humanizeClass('missing_component')).toBe('Missing Component');
  });
});
