/**
 * System Settings — grouped key/value configuration read from
 * GET /api/settings. Controls adapt to the value type (bool toggle,
 * number input, text input). Admin saves only changed keys via PUT.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { Loader2, Lock, Save, Settings as SettingsIcon, TriangleAlert } from 'lucide-react';
import { getSettings, updateSettings } from '@/api/client';
import { ApiError } from '@/api/client';
import type { SettingItem, SettingsResponse } from '@/api/types';
import { PageContainer } from '@/components/Layout';
import { Panel } from '@/components/Panel';
import { Badge } from '@/components/Badge';
import { EmptyState } from '@/components/EmptyState';
import { LoadingBlock } from '@/components/Spinner';
import { useToast } from '@/components/Toast';
import { fmtDateTime } from '@/utils/format';
import { useAuth } from '@/store/auth';

const GROUP_ORDER = ['inspection', 'camera', 'storage', 'mqtt', 'system'];
const GROUP_TITLES: Record<string, string> = {
  inspection: 'Inspection pipeline',
  camera: 'Camera & acquisition',
  storage: 'Storage',
  mqtt: 'MQTT / industrial bus',
  system: 'System',
};

export function SettingsPage(): JSX.Element {
  const { hasRole } = useAuth();
  const { toast } = useToast();
  const isAdmin = hasRole('admin');

  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [values, setValues] = useState<Record<string, unknown>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    void (async () => {
      try {
        const s = await getSettings();
        setSettings(s);
        const init: Record<string, unknown> = {};
        for (const items of Object.values(s.groups)) {
          for (const item of items) init[item.key] = item.value;
        }
        setValues(init);
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Failed to load settings.');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const changedKeys = useMemo(() => {
    if (settings === null) return [];
    const changed: string[] = [];
    for (const items of Object.values(settings.groups)) {
      for (const item of items) {
        if (!Object.is(item.value, values[item.key])) changed.push(item.key);
      }
    }
    return changed;
  }, [settings, values]);

  const setValue = (key: string, value: unknown): void => {
    setValues((v) => ({ ...v, [key]: value }));
  };

  const save = useCallback(async () => {
    if (settings === null || changedKeys.length === 0) return;
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {};
      for (const key of changedKeys) payload[key] = values[key];
      await updateSettings(payload);
      toast('success', 'Settings saved', `${changedKeys.length} key(s) applied live.`);
      // refresh to pick up updated_at / re-validation
      const s = await getSettings();
      setSettings(s);
      const init: Record<string, unknown> = {};
      for (const items of Object.values(s.groups)) {
        for (const item of items) init[item.key] = item.value;
      }
      setValues(init);
    } catch (err) {
      toast('error', 'Save failed', err instanceof ApiError ? err.message : 'Unknown error.');
    } finally {
      setSaving(false);
    }
  }, [settings, changedKeys, values, toast]);

  if (loading) {
    return (
      <PageContainer>
        <LoadingBlock label="Loading settings…" />
      </PageContainer>
    );
  }

  if (error !== null || settings === null) {
    return (
      <PageContainer>
        <Panel title="Settings">
          <EmptyState icon={TriangleAlert} title="Could not load settings" message={error ?? 'No data.'} />
        </Panel>
      </PageContainer>
    );
  }

  const groups = Object.keys(settings.groups)
    .sort((a, b) => {
      const ia = GROUP_ORDER.indexOf(a);
      const ib = GROUP_ORDER.indexOf(b);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    })
    .filter((g) => settings.groups[g].length > 0);

  return (
    <PageContainer>
      {!isAdmin && (
        <div className="bg-warn/10 border border-warn/40 text-warn text-xs rounded px-3 py-2 flex items-center gap-2">
          <Lock size={13} className="shrink-0" aria-hidden />
          Read-only view — changes require the admin role.
        </div>
      )}

      <Panel
        title="Configuration"
        subtitle={`${changedKeys.length} unsaved change${changedKeys.length === 1 ? '' : 's'}`}
        bodyClassName="p-4 space-y-5"
        actions={
          isAdmin && (
            <button
              type="button"
              onClick={() => void save()}
              disabled={saving || changedKeys.length === 0}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-accent/10 border border-accent/40 text-accent rounded text-xs font-semibold hover:bg-accent/20 transition-colors disabled:opacity-40 disabled:pointer-events-none"
            >
              {saving ? <Loader2 size={13} className="animate-spin" /> : <Save size={13} aria-hidden />}
              Save changes
            </button>
          )
        }
      >
        {groups.map((group) => (
          <section key={group} aria-label={GROUP_TITLES[group] ?? group} className="border border-edge rounded-md overflow-hidden">
            <header className="flex items-center justify-between px-3 py-2 bg-edge/30 border-b border-edge">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-dim flex items-center gap-1.5">
                <SettingsIcon size={12} aria-hidden />
                {GROUP_TITLES[group] ?? group}
              </h3>
              <Badge variant="neutral" mono>
                {settings.groups[group].length} setting{settings.groups[group].length === 1 ? '' : 's'}
              </Badge>
            </header>
            <ul className="divide-y divide-edge/60">
              {settings.groups[group].map((item) => (
                <SettingRow
                  key={item.key}
                  item={item}
                  value={values[item.key]}
                  disabled={!isAdmin}
                  onChange={(v) => setValue(item.key, v)}
                />
              ))}
            </ul>
          </section>
        ))}

        {groups.length === 0 && <EmptyState icon={SettingsIcon} title="No settings reported" />}
      </Panel>
    </PageContainer>
  );
}

function SettingRow({
  item,
  value,
  disabled,
  onChange,
}: {
  item: SettingItem;
  value: unknown;
  disabled: boolean;
  onChange: (v: unknown) => void;
}): JSX.Element {
  const changed = !Object.is(item.value, value);
  const isBool = typeof item.value === 'boolean';
  const isNumber = typeof item.value === 'number';

  const parseValue = (raw: string): unknown => {
    if (isNumber) {
      const n = Number(raw);
      return Number.isNaN(n) ? raw : n;
    }
    return raw;
  };

  return (
    <li className="flex flex-col sm:flex-row sm:items-center gap-2 sm:gap-4 px-3 py-2.5">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-mono text-xs text-ink">{item.key}</span>
          {changed && <Badge variant="warn">modified</Badge>}
          {item.key === 'system.demo_mode' && item.value === true && <Badge variant="demo">demo</Badge>}
        </div>
        <p className="text-[11px] text-mute mt-0.5">{item.description}</p>
        {item.updated_at !== undefined && (
          <p className="text-[10px] text-mute/70 mt-0.5 font-mono">updated {fmtDateTime(item.updated_at)} UTC</p>
        )}
      </div>

      <div className="sm:w-64 shrink-0">
        {isBool ? (
          <button
            type="button"
            disabled={disabled}
            onClick={() => onChange(!value)}
            aria-pressed={value === true}
            className={`flex items-center gap-2 px-2 py-1.5 border rounded text-xs w-full sm:w-40 transition-colors ${
              value === true ? 'bg-pass/10 border-pass/40 text-pass' : 'bg-navy border-edge text-mute'
            } ${disabled ? 'opacity-60' : ''}`}
          >
            <span className={`w-8 h-[18px] rounded-full p-0.5 transition-colors ${value === true ? 'bg-pass' : 'bg-edge'}`}>
              <span className={`block w-3.5 h-3.5 rounded-full bg-navy transition-transform ${value === true ? 'translate-x-[18px]' : ''}`} />
            </span>
            {value === true ? 'enabled' : 'disabled'}
          </button>
        ) : (
          <input
            type={isNumber ? 'number' : 'text'}
            value={String(value ?? '')}
            disabled={disabled}
            step={isNumber ? 'any' : undefined}
            onChange={(e) => onChange(parseValue(e.target.value))}
            className="w-full bg-navy border border-edge rounded px-2.5 py-2 text-xs font-mono text-ink focus:outline-none focus:border-accent transition-colors disabled:opacity-60"
          />
        )}
      </div>
    </li>
  );
}
