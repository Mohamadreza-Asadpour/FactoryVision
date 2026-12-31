/**
 * Product Management — product type catalog (CRUD, operator+) and the
 * registered product instances. Viewer sees a read-only catalog.
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { Loader2, Package, Pencil, Plus, Trash2, TriangleAlert } from 'lucide-react';
import {
  createProduct,
  createProductType,
  deleteProductType,
  getProducts,
  getProductTypes,
  updateProductType,
} from '@/api/client';
import { ApiError } from '@/api/client';
import { DEFECT_CLASSES, type Page, type Product, type ProductType, type ProductTypeInput } from '@/api/types';
import { PageContainer } from '@/components/Layout';
import { Panel } from '@/components/Panel';
import { Badge } from '@/components/Badge';
import { DataTable } from '@/components/DataTable';
import { ConfirmDialog, Modal } from '@/components/Modal';
import { PaginationControls } from '@/components/PaginationControls';
import { EmptyState } from '@/components/EmptyState';
import { LoadingBlock } from '@/components/Spinner';
import { useToast } from '@/components/Toast';
import { fmtDateTime, humanizeClass } from '@/utils/format';
import { useAuth } from '@/store/auth';

interface TypeFormState {
  code: string;
  name: string;
  description: string;
  shape: 'circular' | 'rectangular';
  px_per_mm: string;
  expected_diameter_mm: string;
  expected_width_mm: string;
  expected_height_mm: string;
  diameter_tolerance_mm: string;
  width_tolerance_mm: string;
  height_tolerance_mm: string;
  expected_holes: string;
  painted: boolean;
  max_defects: string;
  min_confidence: string;
  critical_defect_classes: string[];
}

function formFromType(t: ProductType | null): TypeFormState {
  return {
    code: t?.code ?? '',
    name: t?.name ?? '',
    description: t?.description ?? '',
    shape: t?.shape ?? 'circular',
    px_per_mm: String(t?.px_per_mm ?? 8),
    expected_diameter_mm: t?.expected_diameter_mm !== null && t?.expected_diameter_mm !== undefined ? String(t.expected_diameter_mm) : '',
    expected_width_mm: t?.expected_width_mm !== null && t?.expected_width_mm !== undefined ? String(t.expected_width_mm) : '',
    expected_height_mm: t?.expected_height_mm !== null && t?.expected_height_mm !== undefined ? String(t.expected_height_mm) : '',
    diameter_tolerance_mm: String(t?.diameter_tolerance_mm ?? 0.6),
    width_tolerance_mm: String(t?.width_tolerance_mm ?? 0.8),
    height_tolerance_mm: String(t?.height_tolerance_mm ?? 0.8),
    expected_holes: String(t?.expected_holes ?? 0),
    painted: t?.painted ?? false,
    max_defects: String(t?.max_defects ?? 0),
    min_confidence: String(t?.min_confidence ?? 0.45),
    critical_defect_classes: t?.critical_defect_classes ?? [],
  };
}

function buildPayload(f: TypeFormState, dims: { num: (v: string) => number | null }): ProductTypeInput {
  return {
    code: f.code.trim(),
    name: f.name.trim(),
    description: f.description.trim(),
    shape: f.shape,
    px_per_mm: Number(f.px_per_mm),
    expected_diameter_mm: dims.num(f.expected_diameter_mm),
    expected_width_mm: dims.num(f.expected_width_mm),
    expected_height_mm: dims.num(f.expected_height_mm),
    diameter_tolerance_mm: Number(f.diameter_tolerance_mm),
    width_tolerance_mm: Number(f.width_tolerance_mm),
    height_tolerance_mm: Number(f.height_tolerance_mm),
    expected_holes: Number(f.expected_holes),
    painted: f.painted,
    max_defects: Number(f.max_defects),
    min_confidence: Number(f.min_confidence),
    critical_defect_classes: f.critical_defect_classes,
  };
}

export function ProductsPage(): JSX.Element {
  const { canManage } = useAuth();
  const { toast } = useToast();
  const [types, setTypes] = useState<ProductType[] | null>(null);
  const [products, setProducts] = useState<Page<Product> | null>(null);
  const [productsPage, setProductsPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // type editor
  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<ProductType | null>(null);
  const [form, setForm] = useState<TypeFormState>(formFromType(null));
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // delete confirm
  const [deleting, setDeleting] = useState<ProductType | null>(null);
  const [deleteBusy, setDeleteBusy] = useState(false);

  // product create
  const [productModalOpen, setProductModalOpen] = useState(false);
  const [serialNumber, setSerialNumber] = useState('');
  const [batchNumber, setBatchNumber] = useState('');
  const [newProductType, setNewProductType] = useState('');
  const [productSaving, setProductSaving] = useState(false);
  const [productFormError, setProductFormError] = useState<string | null>(null);

  const load = useCallback(async (silent: boolean) => {
    if (!silent) setLoading(true);
    try {
      const [t, p] = await Promise.all([getProductTypes(), getProducts(productsPage, 10)]);
      setTypes(t);
      setProducts(p);
      setError(null);
    } catch (err) {
      if (!silent) setError(err instanceof ApiError ? err.message : 'Failed to load products.');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [productsPage]);

  useEffect(() => {
    void load(false);
  }, [load]);

  const openCreate = (): void => {
    setEditing(null);
    setForm(formFromType(null));
    setFormError(null);
    setEditorOpen(true);
  };

  const openEdit = (t: ProductType): void => {
    setEditing(t);
    setForm(formFromType(t));
    setFormError(null);
    setEditorOpen(true);
  };

  const submitType = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setFormError(null);
    const num = (v: string): number | null => {
      const s = v.trim();
      if (s === '') return null;
      const n = Number(s);
      return Number.isNaN(n) ? null : n;
    };
    const numOr = (v: string, fallback: number): number => {
      const n = num(v);
      return n === null ? fallback : n;
    };
    const payload: ProductTypeInput = {
      ...buildPayload(form, { num }),
      px_per_mm: numOr(form.px_per_mm, 8),
      diameter_tolerance_mm: numOr(form.diameter_tolerance_mm, 0.6),
      width_tolerance_mm: numOr(form.width_tolerance_mm, 0.8),
      height_tolerance_mm: numOr(form.height_tolerance_mm, 0.8),
      expected_holes: numOr(form.expected_holes, 0),
      max_defects: numOr(form.max_defects, 0),
      min_confidence: numOr(form.min_confidence, 0.45),
    };
    if (payload.code.length < 2) {
      setFormError('Code must be at least 2 characters.');
      return;
    }
    if (payload.name.length < 1) {
      setFormError('Name is required.');
      return;
    }
    if (payload.px_per_mm <= 0) {
      setFormError('px_per_mm must be greater than 0.');
      return;
    }
    if (payload.min_confidence < 0 || payload.min_confidence > 1) {
      setFormError('min_confidence must be between 0 and 1.');
      return;
    }
    setSaving(true);
    try {
      if (editing !== null) {
        await updateProductType(editing.code, payload);
        toast('success', 'Product type updated', payload.name);
      } else {
        await createProductType(payload);
        toast('success', 'Product type created', payload.name);
      }
      setEditorOpen(false);
      void load(true);
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : 'Save failed.');
    } finally {
      setSaving(false);
    }
  };

  const confirmDelete = async (): Promise<void> => {
    if (deleting === null) return;
    setDeleteBusy(true);
    try {
      await deleteProductType(deleting.code);
      toast('success', 'Product type deleted', deleting.code);
      setDeleting(null);
      void load(true);
    } catch (err) {
      toast('error', 'Delete failed', err instanceof ApiError ? err.message : 'Unknown error.');
    } finally {
      setDeleteBusy(false);
    }
  };

  const submitProduct = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setProductFormError(null);
    if (serialNumber.trim().length === 0) {
      setProductFormError('Serial number is required.');
      return;
    }
    if (newProductType === '') {
      setProductFormError('Choose a product type.');
      return;
    }
    setProductSaving(true);
    try {
      await createProduct({
        serial_number: serialNumber.trim(),
        batch_number: batchNumber.trim(),
        product_type_code: newProductType,
      });
      toast('success', 'Product registered', serialNumber.trim());
      setProductModalOpen(false);
      setSerialNumber('');
      setBatchNumber('');
      void load(true);
    } catch (err) {
      setProductFormError(err instanceof ApiError ? err.message : 'Create failed.');
    } finally {
      setProductSaving(false);
    }
  };

  if (loading && types === null) {
    return (
      <PageContainer>
        <LoadingBlock label="Loading product catalog…" />
      </PageContainer>
    );
  }

  if (error !== null) {
    return (
      <PageContainer>
        <Panel title="Products">
          <EmptyState icon={TriangleAlert} title="Could not load products" message={error} />
        </Panel>
      </PageContainer>
    );
  }

  return (
    <PageContainer>
      <Panel
        title="Product types"
        subtitle="Inspection rules, tolerances and critical defect classes per part"
        bodyClassName="p-0"
        actions={
          canManage() && (
            <button
              type="button"
              onClick={openCreate}
              className="flex items-center gap-1.5 px-2.5 py-1.5 bg-accent/10 border border-accent/40 text-accent rounded text-xs font-medium hover:bg-accent/20 transition-colors"
            >
              <Plus size={13} aria-hidden /> New type
            </button>
          )
        }
      >
        <DataTable
          columns={[
            { key: 'code', header: 'Code', render: (t) => <span className="font-mono text-xs text-accent">{t.code}</span> },
            {
              key: 'name',
              header: 'Name',
              render: (t) => (
                <div className="min-w-0">
                  <div className="text-sm truncate">{t.name}</div>
                  {t.description !== '' && <div className="text-[11px] text-mute truncate max-w-xs">{t.description}</div>}
                </div>
              ),
            },
            {
              key: 'shape',
              header: 'Shape',
              render: (t) => (
                <Badge variant="neutral">{t.shape}</Badge>
              ),
            },
            {
              key: 'dims',
              header: 'Expected dims ± tol',
              render: (t) => (
                <span className="font-mono text-xs text-dim whitespace-nowrap">
                  {t.expected_diameter_mm !== null ? `Ø ${t.expected_diameter_mm}±${t.diameter_tolerance_mm}` : ''}
                  {t.expected_width_mm !== null ? ` W ${t.expected_width_mm}±${t.width_tolerance_mm}` : ''}
                  {t.expected_height_mm !== null ? ` H ${t.expected_height_mm}±${t.height_tolerance_mm}` : ''}
                  {t.expected_diameter_mm === null && t.expected_width_mm === null && t.expected_height_mm === null ? '—' : ' mm'}
                </span>
              ),
            },
            { key: 'holes', header: 'Holes', render: (t) => <span className="tabular text-dim">{t.expected_holes}</span> },
            { key: 'painted', header: 'Painted', render: (t) => <Badge variant={t.painted ? 'info' : 'neutral'}>{t.painted ? 'yes' : 'no'}</Badge> },
            { key: 'maxDef', header: 'Max defects', render: (t) => <span className="tabular text-dim">{t.max_defects}</span> },
            { key: 'minConf', header: 'Min conf', render: (t) => <span className="font-mono text-xs text-dim tabular">{t.min_confidence.toFixed(2)}</span> },
            {
              key: 'critical',
              header: 'Critical classes',
              render: (t) => (
                <div className="flex flex-wrap gap-1 max-w-56">
                  {t.critical_defect_classes.length === 0 ? (
                    <span className="text-mute text-xs">—</span>
                  ) : (
                    t.critical_defect_classes.map((c) => (
                      <Badge key={c} variant="fail" title={humanizeClass(c)}>
                        {c}
                      </Badge>
                    ))
                  )}
                </div>
              ),
            },
            ...(canManage()
              ? [
                  {
                    key: 'actions',
                    header: '',
                    render: (t: ProductType) => (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            openEdit(t);
                          }}
                          className="p-1.5 text-mute hover:text-accent transition-colors"
                          aria-label={`Edit ${t.code}`}
                        >
                          <Pencil size={14} />
                        </button>
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            setDeleting(t);
                          }}
                          className="p-1.5 text-mute hover:text-fail transition-colors"
                          aria-label={`Delete ${t.code}`}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    ),
                  } as const,
                ]
              : []),
          ]}
          rows={types ?? []}
          rowKey={(t) => t.code}
          emptyState={<EmptyState icon={Package} title="No product types" message="Create a product type to define inspection rules." />}
        />
      </Panel>

      <Panel
        title="Registered products"
        bodyClassName="p-0"
        actions={
          canManage() && (
            <button
              type="button"
              onClick={() => {
                setNewProductType((types ?? [])[0]?.code ?? '');
                setProductModalOpen(true);
              }}
              className="flex items-center gap-1.5 px-2.5 py-1.5 bg-accent/10 border border-accent/40 text-accent rounded text-xs font-medium hover:bg-accent/20 transition-colors"
            >
              <Plus size={13} aria-hidden /> Register product
            </button>
          )
        }
      >
        <DataTable
          columns={[
            { key: 'serial', header: 'Serial number', render: (p) => <span className="font-mono text-xs">{p.serial_number}</span> },
            { key: 'batch', header: 'Batch', render: (p) => <span className="font-mono text-xs text-dim">{p.batch_number === '' ? '—' : p.batch_number}</span> },
            { key: 'type', header: 'Type', render: (p) => <span className="font-mono text-xs text-accent">{p.product_type_code}</span> },
            { key: 'created', header: 'Created (UTC)', render: (p) => <span className="font-mono text-xs text-dim tabular">{fmtDateTime(p.created_at)}</span> },
          ]}
          rows={products?.items ?? []}
          rowKey={(p) => String(p.id)}
          maxHeight="max-h-96"
          emptyState={<EmptyState icon={Package} title="No products registered" />}
        />
        {products !== null && (
          <div className="px-4 py-3 border-t border-edge">
            <PaginationControls
              page={products.page}
              pages={products.pages}
              total={products.total}
              pageSize={products.page_size}
              onPageChange={setProductsPage}
            />
          </div>
        )}
      </Panel>

      {/* type editor modal */}
      <Modal
        open={editorOpen}
        onClose={() => setEditorOpen(false)}
        title={editing !== null ? `Edit product type — ${editing.code}` : 'New product type'}
        width="max-w-3xl"
        footer={
          <>
            <button
              type="button"
              onClick={() => setEditorOpen(false)}
              className="px-3 py-1.5 text-xs border border-edge rounded text-dim hover:text-ink hover:border-mute transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              form="product-type-form"
              disabled={saving}
              className="px-3 py-1.5 text-xs font-semibold bg-accent text-navy rounded hover:bg-accent/85 transition-colors disabled:opacity-60 flex items-center gap-1.5"
            >
              {saving && <Loader2 size={12} className="animate-spin" />}
              {editing !== null ? 'Save changes' : 'Create type'}
            </button>
          </>
        }
      >
        <form id="product-type-form" onSubmit={(e) => void submitType(e)} className="space-y-4">
          {formError !== null && (
            <div className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2" role="alert">
              {formError}
            </div>
          )}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <FormField label="Code" hint="unique id">
              <input
                type="text"
                value={form.code}
                onChange={(e) => setForm((f) => ({ ...f, code: e.target.value }))}
                disabled={editing !== null}
                required
                placeholder="flange-m8"
                className={inputCls}
              />
            </FormField>
            <FormField label="Name">
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
                required
                placeholder="M8 Bolt Flange"
                className={inputCls}
              />
            </FormField>
            <FormField label="Shape">
              <select
                value={form.shape}
                onChange={(e) => setForm((f) => ({ ...f, shape: e.target.value as 'circular' | 'rectangular' }))}
                className={inputCls}
              >
                <option value="circular">circular</option>
                <option value="rectangular">rectangular</option>
              </select>
            </FormField>
          </div>

          <FormField label="Description">
            <input
              type="text"
              value={form.description}
              onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              placeholder="Optional description"
              className={inputCls}
            />
          </FormField>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <FormField label="px per mm" hint="camera calibration">
              <input type="number" step="0.1" min="0.1" value={form.px_per_mm} onChange={(e) => setForm((f) => ({ ...f, px_per_mm: e.target.value }))} className={inputCls} />
            </FormField>
            <FormField label="Expected Ø mm">
              <input type="number" step="0.1" value={form.expected_diameter_mm} onChange={(e) => setForm((f) => ({ ...f, expected_diameter_mm: e.target.value }))} placeholder="—" className={inputCls} />
            </FormField>
            <FormField label="Expected W mm">
              <input type="number" step="0.1" value={form.expected_width_mm} onChange={(e) => setForm((f) => ({ ...f, expected_width_mm: e.target.value }))} placeholder="—" className={inputCls} />
            </FormField>
            <FormField label="Expected H mm">
              <input type="number" step="0.1" value={form.expected_height_mm} onChange={(e) => setForm((f) => ({ ...f, expected_height_mm: e.target.value }))} placeholder="—" className={inputCls} />
            </FormField>
            <FormField label="Ø tolerance mm">
              <input type="number" step="0.1" min="0" value={form.diameter_tolerance_mm} onChange={(e) => setForm((f) => ({ ...f, diameter_tolerance_mm: e.target.value }))} className={inputCls} />
            </FormField>
            <FormField label="W tolerance mm">
              <input type="number" step="0.1" min="0" value={form.width_tolerance_mm} onChange={(e) => setForm((f) => ({ ...f, width_tolerance_mm: e.target.value }))} className={inputCls} />
            </FormField>
            <FormField label="H tolerance mm">
              <input type="number" step="0.1" min="0" value={form.height_tolerance_mm} onChange={(e) => setForm((f) => ({ ...f, height_tolerance_mm: e.target.value }))} className={inputCls} />
            </FormField>
            <FormField label="Expected holes" hint="0–24">
              <input type="number" min="0" max="24" value={form.expected_holes} onChange={(e) => setForm((f) => ({ ...f, expected_holes: e.target.value }))} className={inputCls} />
            </FormField>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
            <FormField label="Max defects" hint="0 = zero tolerance">
              <input type="number" min="0" value={form.max_defects} onChange={(e) => setForm((f) => ({ ...f, max_defects: e.target.value }))} className={inputCls} />
            </FormField>
            <FormField label="Min confidence" hint="0–1">
              <input type="number" step="0.05" min="0" max="1" value={form.min_confidence} onChange={(e) => setForm((f) => ({ ...f, min_confidence: e.target.value }))} className={inputCls} />
            </FormField>
            <div className="pb-1">
              <button
                type="button"
                onClick={() => setForm((f) => ({ ...f, painted: !f.painted }))}
                className={`flex items-center gap-2 text-xs px-2.5 py-2 border rounded transition-colors ${
                  form.painted ? 'bg-accent/10 border-accent/40 text-accent' : 'bg-navy border-edge text-dim'
                }`}
                aria-pressed={form.painted}
              >
                <span className={`w-7 h-4 rounded-full p-0.5 transition-colors ${form.painted ? 'bg-accent' : 'bg-edge'}`}>
                  <span className={`block w-3 h-3 rounded-full bg-navy transition-transform ${form.painted ? 'translate-x-3' : ''}`} />
                </span>
                Painted part
              </button>
            </div>
          </div>

          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-mute mb-2">
              Critical defect classes — any hit fails the part instantly
            </div>
            <div className="flex flex-wrap gap-1.5">
              {DEFECT_CLASSES.map((c) => {
                const active = form.critical_defect_classes.includes(c);
                return (
                  <button
                    key={c}
                    type="button"
                    onClick={() =>
                      setForm((f) => ({
                        ...f,
                        critical_defect_classes: active
                          ? f.critical_defect_classes.filter((x) => x !== c)
                          : [...f.critical_defect_classes, c],
                      }))
                    }
                    className={`px-2 py-1 border rounded text-[11px] font-mono transition-colors ${
                      active ? 'bg-fail/15 border-fail/50 text-fail' : 'bg-navy border-edge text-mute hover:text-dim hover:border-mute'
                    }`}
                    aria-pressed={active}
                  >
                    {c}
                  </button>
                );
              })}
            </div>
          </div>
        </form>
      </Modal>

      {/* delete confirm */}
      <ConfirmDialog
        open={deleting !== null}
        title="Delete product type"
        message={
          <>
            Delete <span className="font-mono text-ink">{deleting?.code}</span> ({deleting?.name})? Inspections
            referencing this type keep their records, but new inspections can no longer use it.
          </>
        }
        confirmLabel="Delete"
        danger
        busy={deleteBusy}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
      />

      {/* register product modal */}
      <Modal
        open={productModalOpen}
        onClose={() => setProductModalOpen(false)}
        title="Register product"
        width="max-w-md"
        footer={
          <>
            <button
              type="button"
              onClick={() => setProductModalOpen(false)}
              className="px-3 py-1.5 text-xs border border-edge rounded text-dim hover:text-ink hover:border-mute transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              form="product-form"
              disabled={productSaving}
              className="px-3 py-1.5 text-xs font-semibold bg-accent text-navy rounded hover:bg-accent/85 transition-colors disabled:opacity-60 flex items-center gap-1.5"
            >
              {productSaving && <Loader2 size={12} className="animate-spin" />}
              Register
            </button>
          </>
        }
      >
        <form id="product-form" onSubmit={(e) => void submitProduct(e)} className="space-y-3">
          {productFormError !== null && (
            <div className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2" role="alert">
              {productFormError}
            </div>
          )}
          <FormField label="Serial number">
            <input type="text" value={serialNumber} onChange={(e) => setSerialNumber(e.target.value)} required placeholder="flange-m8-2026-001" className={inputCls} />
          </FormField>
          <FormField label="Batch number" hint="optional">
            <input type="text" value={batchNumber} onChange={(e) => setBatchNumber(e.target.value)} placeholder="B-2026-0001" className={inputCls} />
          </FormField>
          <FormField label="Product type">
            <select value={newProductType} onChange={(e) => setNewProductType(e.target.value)} className={inputCls}>
              {(types ?? []).map((t) => (
                <option key={t.code} value={t.code}>
                  {t.code} — {t.name}
                </option>
              ))}
            </select>
          </FormField>
        </form>
      </Modal>
    </PageContainer>
  );
}

const inputCls =
  'w-full bg-navy border border-edge rounded px-2.5 py-2 text-xs text-ink placeholder:text-mute focus:outline-none focus:border-accent transition-colors disabled:opacity-50';

function FormField({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: React.ReactNode;
}): JSX.Element {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] font-semibold uppercase tracking-wider text-mute flex items-baseline justify-between">
        {label}
        {hint !== undefined && <span className="text-[9px] text-mute normal-case font-normal ml-1">{hint}</span>}
      </span>
      {children}
    </label>
  );
}
