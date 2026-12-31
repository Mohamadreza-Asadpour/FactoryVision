/**
 * AI Model Management — registry cards, backend availability with honest
 * install hints, activation (admin) and model registration (admin).
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { CheckCircle2, CircleDashed, Cpu, Loader2, PackageOpen, Plus, TriangleAlert, XCircle } from 'lucide-react';
import { activateModel, getModels, registerModel } from '@/api/client';
import { ApiError } from '@/api/client';
import type { AIModel, AIModelInput, BackendAvailability, ModelFormat, ModelsResponse } from '@/api/types';
import { PageContainer } from '@/components/Layout';
import { Panel } from '@/components/Panel';
import { Badge } from '@/components/Badge';
import { ConfirmDialog, Modal } from '@/components/Modal';
import { EmptyState } from '@/components/EmptyState';
import { LoadingBlock } from '@/components/Spinner';
import { useToast } from '@/components/Toast';
import { fmtDateTime, humanizeClass } from '@/utils/format';
import { useAuth } from '@/store/auth';

const FORMAT_BADGE: Record<ModelFormat, { variant: 'info' | 'accent' | 'warn'; label: string }> = {
  builtin: { variant: 'warn', label: 'builtin' },
  onnx: { variant: 'accent', label: 'onnx' },
  pt: { variant: 'info', label: 'pytorch' },
};

export function ModelsPage(): JSX.Element {
  const { hasRole } = useAuth();
  const { toast } = useToast();
  const [data, setData] = useState<ModelsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activating, setActivating] = useState<AIModel | null>(null);
  const [activateBusy, setActivateBusy] = useState(false);
  const [registerOpen, setRegisterOpen] = useState(false);
  const [regBusy, setRegBusy] = useState(false);
  const [regError, setRegError] = useState<string | null>(null);
  const [regForm, setRegForm] = useState({
    name: '',
    version: '1.0.0',
    format: 'onnx' as ModelFormat,
    path: '',
    input_size: '640',
    class_names: '',
    confidence_threshold: '0.45',
    iou_threshold: '0.45',
    notes: '',
  });

  const load = useCallback(async (silent: boolean) => {
    if (!silent) setLoading(true);
    try {
      const d = await getModels();
      setData(d);
      setError(null);
    } catch (err) {
      if (!silent) setError(err instanceof ApiError ? err.message : 'Failed to load model registry.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(false);
  }, [load]);

  const doActivate = async (): Promise<void> => {
    if (activating === null) return;
    setActivateBusy(true);
    try {
      await activateModel(activating.id);
      toast('success', 'Model activated', `${activating.name}@${activating.version} is now serving the pipeline.`);
      setActivating(null);
      void load(true);
    } catch (err) {
      toast('error', 'Activation failed', err instanceof ApiError ? err.message : 'Unknown error.');
    } finally {
      setActivateBusy(false);
    }
  };

  const submitRegister = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setRegError(null);
    const classList = regForm.class_names
      .split(',')
      .map((s) => s.trim())
      .filter((s) => s.length > 0);
    const payload: AIModelInput = {
      name: regForm.name.trim(),
      version: regForm.version.trim(),
      format: regForm.format,
      path: regForm.path.trim(),
      input_size: Number(regForm.input_size) || 640,
      class_names: classList,
      confidence_threshold: Number(regForm.confidence_threshold) || 0.45,
      iou_threshold: Number(regForm.iou_threshold) || 0.45,
      notes: regForm.notes.trim(),
    };
    if (payload.name.length === 0 || payload.version.length === 0) {
      setRegError('Name and version are required.');
      return;
    }
    setRegBusy(true);
    try {
      await registerModel(payload);
      toast('success', 'Model registered', `${payload.name}@${payload.version}`);
      setRegisterOpen(false);
      void load(true);
    } catch (err) {
      setRegError(err instanceof ApiError ? err.message : 'Registration failed.');
    } finally {
      setRegBusy(false);
    }
  };

  if (loading && data === null) {
    return (
      <PageContainer>
        <LoadingBlock label="Loading model registry…" />
      </PageContainer>
    );
  }

  if (error !== null || data === null) {
    return (
      <PageContainer>
        <Panel title="AI Models">
          <EmptyState icon={TriangleAlert} title="Could not load models" message={error ?? 'No data.'} />
        </Panel>
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <Panel
        title={`Registered models — ${data.models.length}`}
        subtitle="The active model serves every inspection immediately after activation"
        actions={
          hasRole('admin') && (
            <button
              type="button"
              onClick={() => {
                setRegError(null);
                setRegisterOpen(true);
              }}
              className="flex items-center gap-1.5 px-2.5 py-1.5 bg-accent/10 border border-accent/40 text-accent rounded text-xs font-medium hover:bg-accent/20 transition-colors"
            >
              <Plus size={13} aria-hidden /> Register model
            </button>
          )
        }
        bodyClassName="p-4"
      >
        {data.models.length === 0 ? (
          <EmptyState icon={PackageOpen} title="No models registered" />
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {data.models.map((m) => (
              <ModelCard
                key={m.id}
                model={m}
                canActivate={hasRole('admin') && m.status !== 'active'}
                onActivate={() => setActivating(m)}
              />
            ))}
          </div>
        )}
      </Panel>

      <Panel title="Detector backend availability" subtitle="What the inference layer can currently load" bodyClassName="p-4">
        <BackendRows backends={data.backends} />
      </Panel>

      <ConfirmDialog
        open={activating !== null}
        title="Activate model"
        message={
          <>
            Activate <span className="font-mono text-ink">{activating?.name}@{activating?.version}</span>? The
            inspection pipeline switches to this model <strong className="text-ink">instantly</strong> — new
            frames are analyzed by it immediately. The previous model stays registered but inactive.
            {activating?.is_demo === true && (
              <div className="mt-2 text-warn text-xs">
                This is the demo CV engine (rule-based classical vision, not a trained neural network).
              </div>
            )}
          </>
        }
        confirmLabel="Activate"
        busy={activateBusy}
        onConfirm={() => void doActivate()}
        onCancel={() => setActivating(null)}
      />

      {/* register modal */}
      <Modal
        open={registerOpen}
        onClose={() => setRegisterOpen(false)}
        title="Register model"
        width="max-w-2xl"
        footer={
          <>
            <button
              type="button"
              onClick={() => setRegisterOpen(false)}
              className="px-3 py-1.5 text-xs border border-edge rounded text-dim hover:text-ink hover:border-mute transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              form="model-form"
              disabled={regBusy}
              className="px-3 py-1.5 text-xs font-semibold bg-accent text-navy rounded hover:bg-accent/85 transition-colors disabled:opacity-60 flex items-center gap-1.5"
            >
              {regBusy && <Loader2 size={12} className="animate-spin" />}
              Register
            </button>
          </>
        }
      >
        <form id="model-form" onSubmit={(e) => void submitRegister(e)} className="space-y-3">
          {regError !== null && (
            <div className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2" role="alert">
              {regError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Field label="Name">
              <input type="text" value={regForm.name} onChange={(e) => setRegForm((f) => ({ ...f, name: e.target.value }))} required placeholder="yolo-v8-parts" className={inputCls} />
            </Field>
            <Field label="Version">
              <input type="text" value={regForm.version} onChange={(e) => setRegForm((f) => ({ ...f, version: e.target.value }))} required className={inputCls} />
            </Field>
            <Field label="Format">
              <select value={regForm.format} onChange={(e) => setRegForm((f) => ({ ...f, format: e.target.value as ModelFormat }))} className={inputCls}>
                <option value="onnx">onnx</option>
                <option value="pt">pt (PyTorch / Ultralytics)</option>
                <option value="builtin">builtin</option>
              </select>
            </Field>
          </div>
          <Field label="Weights path" hint="path under storage/models/ or absolute">
            <input type="text" value={regForm.path} onChange={(e) => setRegForm((f) => ({ ...f, path: e.target.value }))} placeholder="models/yolo-v8-parts.onnx" className={inputCls} />
          </Field>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <Field label="Input size">
              <input type="number" min="32" max="2048" value={regForm.input_size} onChange={(e) => setRegForm((f) => ({ ...f, input_size: e.target.value }))} className={inputCls} />
            </Field>
            <Field label="Conf threshold">
              <input type="number" step="0.05" min="0" max="1" value={regForm.confidence_threshold} onChange={(e) => setRegForm((f) => ({ ...f, confidence_threshold: e.target.value }))} className={inputCls} />
            </Field>
            <Field label="IoU threshold">
              <input type="number" step="0.05" min="0" max="1" value={regForm.iou_threshold} onChange={(e) => setRegForm((f) => ({ ...f, iou_threshold: e.target.value }))} className={inputCls} />
            </Field>
            <Field label="Class names" hint="comma separated">
              <input type="text" value={regForm.class_names} onChange={(e) => setRegForm((f) => ({ ...f, class_names: e.target.value }))} placeholder="surface_scratch, crack" className={inputCls} />
            </Field>
          </div>
          <Field label="Notes">
            <textarea value={regForm.notes} onChange={(e) => setRegForm((f) => ({ ...f, notes: e.target.value }))} rows={2} className={inputCls} />
          </Field>
        </form>
      </Modal>
    </PageContainer>
  );
}

const inputCls =
  'w-full bg-navy border border-edge rounded px-2.5 py-2 text-xs text-ink placeholder:text-mute focus:outline-none focus:border-accent transition-colors';

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }): JSX.Element {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] font-semibold uppercase tracking-wider text-mute">
        {label}
        {hint !== undefined && <span className="text-[9px] text-mute normal-case font-normal ml-1">{hint}</span>}
      </span>
      {children}
    </label>
  );
}

function ModelCard({
  model,
  canActivate,
  onActivate,
}: {
  model: AIModel;
  canActivate: boolean;
  onActivate: () => void;
}): JSX.Element {
  const fmt = FORMAT_BADGE[model.format];
  const available = model.availability.available;
  const active = model.status === 'active';
  const metrics = model.metrics;
  const metricEntries = Object.entries(metrics).slice(0, 6);

  return (
    <article
      className={`border rounded-md p-4 flex flex-col gap-3 ${
        active ? 'border-pass/40 bg-pass/5' : 'border-edge bg-navy/40'
      }`}
    >
      <header className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="font-mono text-sm text-ink">
              {model.name}<span className="text-mute">@{model.version}</span>
            </span>
            <Badge variant={fmt.variant} mono>{fmt.label}</Badge>
            {model.is_demo && (
              <Badge variant="demo" title="Rule-based demo engine — not a trained neural network">
                Demo CV
              </Badge>
            )}
          </div>
          <div className="text-[11px] text-mute mt-1 flex items-center gap-2">
            {active ? (
              <span className="flex items-center gap-1.5 text-pass">
                <span className="w-2 h-2 rounded-full bg-pass dot-pulse" aria-hidden />
                active — serving pipeline
              </span>
            ) : (
              <span className="flex items-center gap-1.5 text-mute">
                <CircleDashed size={11} aria-hidden />
                {model.status}
              </span>
            )}
            <span>· input {model.input_size}px</span>
            <span>· conf {model.confidence_threshold.toFixed(2)} / iou {model.iou_threshold.toFixed(2)}</span>
          </div>
        </div>
        {canActivate && (
          <button
            type="button"
            onClick={onActivate}
            className="shrink-0 px-2.5 py-1.5 bg-accent/10 border border-accent/40 text-accent rounded text-xs font-medium hover:bg-accent/20 transition-colors"
          >
            Activate
          </button>
        )}
      </header>

      <div className="flex flex-wrap gap-1">
        {model.class_names.map((c) => (
          <span key={c} className="px-1.5 py-0.5 bg-edge/50 border border-edge rounded text-[10px] font-mono text-dim" title={humanizeClass(c)}>
            {c}
          </span>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-2 text-[11px]">
        <div className="border border-edge rounded p-2">
          <div className="text-mute uppercase tracking-wider text-[9px] mb-1">Availability</div>
          {available ? (
            <span className="flex items-center gap-1.5 text-pass">
              <CheckCircle2 size={12} aria-hidden /> loadable
            </span>
          ) : (
            <span className="flex items-start gap-1.5 text-warn">
              <XCircle size={12} className="mt-0.5 shrink-0" aria-hidden />
              <span className="min-w-0 break-words">{model.availability.reason ?? 'unavailable'}</span>
            </span>
          )}
        </div>
        <div className="border border-edge rounded p-2">
          <div className="text-mute uppercase tracking-wider text-[9px] mb-1">Registered</div>
          <div className="font-mono text-dim tabular">{fmtDateTime(model.created_at)}</div>
        </div>
      </div>

      {metricEntries.length > 0 && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] font-mono text-dim border-t border-edge pt-2">
          {metricEntries.map(([k, v]) => (
            <span key={k}>
              {k}: <span className="text-ink">{String(v)}</span>
            </span>
          ))}
        </div>
      )}

      {model.notes !== '' && (
        <p className="text-[11px] leading-relaxed text-mute border-t border-edge pt-2">
          {model.notes}
        </p>
      )}
    </article>
  );
}

function BackendRows({ backends }: { backends: Record<string, BackendAvailability> }): JSX.Element {
  const order = ['builtin', 'onnx', 'pt'] as const;
  return (
    <div className="space-y-2">
      {order.map((key) => {
        const b = backends[key];
        if (b === undefined) {
          return (
            <div key={key} className="border border-edge rounded p-3 flex items-center gap-3 text-xs text-mute">
              <Cpu size={14} className="text-mute shrink-0" aria-hidden />
              <span className="font-mono">{key}</span>
              <span>not reported by backend</span>
            </div>
          );
        }
        return (
          <div key={key} className="border border-edge rounded p-3 flex flex-wrap items-start gap-3">
            <div className="flex items-center gap-2 w-24 shrink-0 pt-0.5">
              <span
                className={`w-2 h-2 rounded-full ${b.available ? 'bg-pass' : 'bg-warn'}`}
                aria-hidden
              />
              <span className="font-mono text-xs text-ink">{key}</span>
            </div>
            <div className="flex-1 min-w-0 text-xs">
              {b.available ? (
                <span className="text-pass">available</span>
              ) : (
                <span className="text-warn">unavailable — {b.reason}</span>
              )}
              {b.available && key === 'pt' && (
                <p className="text-mute mt-1">
                  Install the optional AI stack to enable YOLO .pt inference:
                  <span className="font-mono text-accent"> pip install -r backend/requirements-ai.txt</span>
                </p>
              )}
              {b.note !== undefined && <p className="text-mute mt-1">{b.note}</p>}
              {b.providers !== undefined && b.providers.length > 0 && (
                <div className="flex flex-wrap gap-1 mt-1.5">
                  {b.providers.map((p) => (
                    <Badge key={p} variant="neutral" mono>
                      {p}
                    </Badge>
                  ))}
                </div>
              )}
              <div className="flex flex-wrap gap-x-4 mt-1.5 text-[11px] font-mono text-mute">
                {b.engine !== undefined && <span>engine: <span className="text-dim">{b.engine}</span></span>}
                {b.cpp_core === true && <span className="text-accent">C++ core: linked</span>}
                {b.cuda === true && <span className="text-pass">CUDA: yes</span>}
                {b.cuda === false && <span>CUDA: no</span>}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
