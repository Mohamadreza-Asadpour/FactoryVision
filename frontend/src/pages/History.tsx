/**
 * Inspection History — filterable, paged table with a full detail modal:
 * annotated image (auth blob fetch with fallback), defects, measurements,
 * rule reasons, timing breakdown and raw metadata.
 */
import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  ChevronDown,
  Clock,
  History,
  ImageOff,
  Ruler,
  TriangleAlert,
} from 'lucide-react';
import { fetchInspectionImage, getInspection, getInspections, getProductTypes } from '@/api/client';
import { ApiError } from '@/api/client';
import { DEFECT_CLASSES, type InspectionEvent, type Page, type ProductType } from '@/api/types';
import { PageContainer } from '@/components/Layout';
import { Panel } from '@/components/Panel';
import { Badge, EngineBadge, ResultBadge } from '@/components/Badge';
import { BBoxOverlay } from '@/components/BBoxOverlay';
import { SeverityChip } from '@/components/SeverityChip';
import { DataTable } from '@/components/DataTable';
import { Modal } from '@/components/Modal';
import { PaginationControls, TableSkeleton } from '@/components/PaginationControls';
import { EmptyState } from '@/components/EmptyState';
import { Spinner } from '@/components/Spinner';
import { fmtConfidence, fmtDateTime, fmtMs, shortId } from '@/utils/format';

const PAGE_SIZE = 20;

const TIME_RANGES: Array<{ id: string; label: string; hours?: number }> = [
  { id: '1h', label: 'Last hour', hours: 1 },
  { id: '8h', label: 'Last 8h', hours: 8 },
  { id: '24h', label: 'Last 24h', hours: 24 },
  { id: '7d', label: 'Last 7d', hours: 168 },
  { id: 'all', label: 'All time' },
];

interface Filters {
  result: 'all' | 'PASS' | 'FAIL';
  productType: string;
  defectClass: string;
  line: string;
  range: string;
}

const DEFAULT_FILTERS: Filters = {
  result: 'all',
  productType: 'all',
  defectClass: 'all',
  line: 'all',
  range: '24h',
};

export function HistoryPage(): JSX.Element {
  const [searchParams, setSearchParams] = useSearchParams();
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page<InspectionEvent> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [productTypes, setProductTypes] = useState<ProductType[]>([]);
  const [detailUid, setDetailUid] = useState<string | null>(
    searchParams.get('uid'),
  );

  useEffect(() => {
    void (async () => {
      try {
        setProductTypes(await getProductTypes());
      } catch {
        /* select falls back to text options */
      }
    })();
  }, []);

  const loadPage = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const range = TIME_RANGES.find((r) => r.id === filters.range);
      const data = await getInspections({
        page,
        page_size: PAGE_SIZE,
        result: filters.result,
        product_type: filters.productType !== 'all' ? filters.productType : undefined,
        defect_class: filters.defectClass !== 'all' ? filters.defectClass : undefined,
        line_code: filters.line !== 'all' ? filters.line : undefined,
        hours: range?.hours,
      });
      setData(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to load inspection history.');
    } finally {
      setLoading(false);
    }
  }, [filters, page]);

  useEffect(() => {
    void loadPage();
  }, [loadPage]);

  const closeDetail = (): void => {
    setDetailUid(null);
    if (searchParams.get('uid') !== null) {
      const next = new URLSearchParams(searchParams);
      next.delete('uid');
      setSearchParams(next, { replace: true });
    }
  };

  return (
    <PageContainer>
      <Panel title="Filters" bodyClassName="p-4">
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          <FilterSelect
            label="Result"
            value={filters.result}
            onChange={(v) => {
              setFilters((f) => ({ ...f, result: v as Filters['result'] }));
              setPage(1);
            }}
            options={[
              { value: 'all', label: 'All results' },
              { value: 'PASS', label: 'PASS only' },
              { value: 'FAIL', label: 'FAIL only' },
            ]}
          />
          <FilterSelect
            label="Product type"
            value={filters.productType}
            onChange={(v) => {
              setFilters((f) => ({ ...f, productType: v }));
              setPage(1);
            }}
            options={[
              { value: 'all', label: 'All products' },
              ...productTypes.map((t) => ({ value: t.code, label: `${t.code} — ${t.name}` })),
            ]}
          />
          <FilterSelect
            label="Defect class"
            value={filters.defectClass}
            onChange={(v) => {
              setFilters((f) => ({ ...f, defectClass: v }));
              setPage(1);
            }}
            options={[
              { value: 'all', label: 'All classes' },
              ...DEFECT_CLASSES.map((c) => ({ value: c, label: c })),
            ]}
          />
          <FilterSelect
            label="Production line"
            value={filters.line}
            onChange={(v) => {
              setFilters((f) => ({ ...f, line: v }));
              setPage(1);
            }}
            options={[
              { value: 'all', label: 'All lines' },
              { value: 'line01', label: 'line01 — Assembly Line 01' },
              { value: 'line02', label: 'line02 — Assembly Line 02' },
            ]}
          />
          <FilterSelect
            label="Time range"
            value={filters.range}
            onChange={(v) => {
              setFilters((f) => ({ ...f, range: v }));
              setPage(1);
            }}
            options={TIME_RANGES.map((r) => ({ value: r.id, label: r.label }))}
          />
        </div>
      </Panel>

      <Panel
        title={`Inspection records${data !== null ? ` — ${data.total} total` : ''}`}
        bodyClassName="p-0"
        actions={
          <button
            type="button"
            onClick={() => void loadPage()}
            className="text-[11px] text-accent hover:underline"
          >
            Refresh
          </button>
        }
      >
        {error !== null ? (
          <EmptyState icon={AlertTriangle} title="Could not load history" message={error} />
        ) : loading && data === null ? (
          <div className="px-4"><TableSkeleton rows={8} cols={6} /></div>
        ) : (
          <>
            <DataTable
              columns={[
                { key: 'time', header: 'Time (UTC)', render: (r) => <span className="font-mono text-xs tabular">{fmtDateTime(r.inspected_at)}</span> },
                { key: 'result', header: 'Result', render: (r) => <ResultBadge result={r.result} /> },
                { key: 'product', header: 'Product type', render: (r) => <span className="font-mono text-xs">{r.product_type_code}</span> },
                {
                  key: 'defects',
                  header: 'Defects',
                  render: (r) => (
                    <span className={`tabular ${r.defect_count > 0 ? 'text-fail font-semibold' : 'text-dim'}`}>
                      {r.defect_count}
                    </span>
                  ),
                },
                { key: 'engine', header: 'Engine', render: (r) => <EngineBadge engine={r.engine} isDemo={r.is_demo} /> },
                { key: 'duration', header: 'Duration', render: (r) => <span className="font-mono text-xs text-dim tabular">{fmtMs(r.processing_duration_ms)}</span> },
              ]}
              rows={data?.items ?? []}
              rowKey={(r) => r.inspection_uid}
              onRowClick={(r) => setDetailUid(r.inspection_uid)}
              maxHeight="max-h-[560px]"
              emptyState={
                <EmptyState
                  icon={History}
                  title="No inspections match these filters"
                  message="Adjust the filters or widen the time range."
                />
              }
            />
            {data !== null && (
              <div className="px-4 py-3 border-t border-edge">
                <PaginationControls
                  page={data.page}
                  pages={data.pages}
                  total={data.total}
                  pageSize={data.page_size}
                  onPageChange={setPage}
                />
              </div>
            )}
          </>
        )}
      </Panel>

      {detailUid !== null && (
        <InspectionDetailModal uid={detailUid} onClose={closeDetail} />
      )}
    </PageContainer>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  options: Array<{ value: string; label: string }>;
}): JSX.Element {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[10px] font-semibold uppercase tracking-wider text-mute">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="bg-navy border border-edge rounded px-2.5 py-2 text-xs text-ink focus:outline-none focus:border-accent transition-colors"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  );
}

/* ---------------- detail modal ---------------- */

interface TimingStage {
  key: string;
  label: string;
  ms: number;
}

function InspectionDetailModal({ uid, onClose }: { uid: string; onClose: () => void }): JSX.Element {
  const [detail, setDetail] = useState<InspectionEvent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [imgBroken, setImgBroken] = useState(false);
  const [imgDims, setImgDims] = useState({ w: 0, h: 0 });
  const [imgBusy, setImgBusy] = useState(true);
  const [showMetadata, setShowMetadata] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let blobUrl: string | null = null;
    setImgUrl(null);
    setImgBroken(false);
    setImgBusy(true);
    void (async () => {
      try {
        const d = await getInspection(uid);
        if (cancelled) return;
        setDetail(d);
      } catch (err) {
        if (!cancelled) setError(err instanceof ApiError ? err.message : 'Failed to load inspection detail.');
      }
    })();
    void (async () => {
      try {
        const blob = await fetchInspectionImage(uid, 'annotated');
        if (cancelled) return;
        blobUrl = URL.createObjectURL(blob);
        setImgUrl(blobUrl);
      } catch {
        if (!cancelled && detail !== null) {
          setImgUrl(`/media/${detail.image_path}`);
        }
        // detail may not be loaded yet; the img src falls back below once detail arrives
      } finally {
        if (!cancelled) setImgBusy(false);
      }
    })();
    return () => {
      cancelled = true;
      if (blobUrl !== null) URL.revokeObjectURL(blobUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [uid]);

  // If blob fetch failed before detail arrived, fall back to /media once we have it.
  useEffect(() => {
    if (!imgBusy && imgUrl === null && detail !== null && !imgBroken) {
      setImgUrl(`/media/${detail.image_path}`);
    }
  }, [imgBusy, imgUrl, detail, imgBroken]);

  const timings: TimingStage[] = [];
  const t = detail?.metadata_json?.timings_ms;
  if (t !== undefined) {
    timings.push(
      { key: 'validate', label: 'Validate', ms: t.validate_ms },
      { key: 'preprocess', label: 'Preprocess', ms: t.preprocess_ms },
      { key: 'localize', label: 'Localize', ms: t.localize_ms },
      { key: 'inference', label: 'Inference', ms: t.inference_ms },
    );
  }
  const timingsTotal = timings.reduce((acc, s) => acc + s.ms, 0);

  const decision = detail?.metadata_json?.decision;
  const measurements = detail?.metadata_json?.measurements;

  return (
    <Modal
      open
      onClose={onClose}
      title={
        detail !== null ? (
          <span className="flex items-center gap-2">
            Inspection <span className="font-mono text-accent">{shortId(detail.inspection_uid, 13)}</span>
            <ResultBadge result={detail.result} />
            <EngineBadge engine={detail.engine} isDemo={detail.is_demo} />
          </span>
        ) : (
          'Inspection detail'
        )
      }
      width="max-w-4xl"
    >
      {error !== null && (
        <div className="bg-fail/10 border border-fail/40 text-fail text-xs rounded px-3 py-2" role="alert">
          {error}
        </div>
      )}

      {detail === null && error === null && (
        <div className="flex items-center justify-center py-10">
          <Spinner size={22} />
        </div>
      )}

      {detail !== null && (
        <div className="space-y-4">
          {/* summary strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <MiniStat label="Inspected at" value={fmtDateTime(detail.inspected_at)} />
            <MiniStat label="Product" value={detail.product_type_code} />
            <MiniStat label="Defects" value={String(detail.defect_count)} accent={detail.defect_count > 0 ? 'fail' : 'pass'} />
            <MiniStat label="Pipeline" value={fmtMs(detail.processing_duration_ms)} />
          </div>

          {/* annotated image */}
          <div className="relative bg-black rounded-md overflow-hidden" style={{ minHeight: 240 }}>
            {imgBusy && (
              <div className="absolute inset-0 flex items-center justify-center">
                <Spinner size={22} />
              </div>
            )}
            {imgUrl !== null && !imgBroken ? (
              <img
                src={imgUrl}
                alt={`Annotated inspection ${shortId(detail.inspection_uid)}`}
                className="max-h-[360px] w-auto mx-auto"
                onError={() => setImgBroken(true)}
                onLoad={(e) => setImgDims({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
              />
            ) : (
              !imgBusy && (
                <div className="py-10 flex flex-col items-center gap-2 text-mute">
                  <ImageOff size={26} strokeWidth={1.5} aria-hidden />
                  <span className="text-xs">Stored image unavailable for this record.</span>
                </div>
              )
            )}
            {imgUrl !== null && !imgBroken && imgDims.w > 0 && (
              <BBoxOverlay
                detections={detail.defects.map((d) => ({
                  class_name: d.defect_class,
                  confidence: d.confidence,
                  bbox: d.bbox,
                  severity: d.severity,
                }))}
                frameWidth={imgDims.w}
                frameHeight={imgDims.h}
              />
            )}
          </div>

          {/* defects */}
          <section aria-label="Defects">
            <SectionTitle icon={TriangleAlert}>Defects ({detail.defects.length})</SectionTitle>
            {detail.defects.length === 0 ? (
              <p className="text-xs text-dim">No defects detected — clean part.</p>
            ) : (
              <ul className="space-y-2">
                {detail.defects.map((d, i) => (
                  <li key={i} className="border border-edge rounded p-3 flex flex-col gap-1.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <SeverityChip severity={d.severity} />
                      <span className="font-mono text-sm text-ink">{d.defect_class}</span>
                      <span className="font-mono text-[11px] text-dim">
                        bbox [{d.bbox.join(', ')}]
                      </span>
                      <EngineBadge engine={d.engine} isDemo={d.is_demo} />
                    </div>
                    <div className="flex items-center gap-2">
                      <div className="flex-1 h-1.5 bg-edge rounded overflow-hidden">
                        <div
                          className="h-full bg-accent"
                          style={{ width: `${Math.min(d.confidence * 100, 100)}%` }}
                        />
                      </div>
                      <span className="font-mono text-xs text-dim tabular w-10 text-right">
                        {fmtConfidence(d.confidence)}
                      </span>
                    </div>
                    {Object.keys(d.detail).length > 0 && (
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-mute font-mono">
                        {Object.entries(d.detail).map(([k, v]) => (
                          <span key={k}>
                            {k}: <span className="text-dim">{String(v)}</span>
                          </span>
                        ))}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>

          {/* measurements */}
          {measurements !== undefined && (
            <section aria-label="Measurements">
              <SectionTitle icon={Ruler}>Measurements</SectionTitle>
              <div className="border border-edge rounded p-3 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs">
                {measurements.width_mm !== undefined && (
                  <span className="text-dim">
                    width <span className="font-mono text-ink tabular">{measurements.width_mm.toFixed(2)} mm</span>
                  </span>
                )}
                {measurements.height_mm !== undefined && (
                  <span className="text-dim">
                    height <span className="font-mono text-ink tabular">{measurements.height_mm.toFixed(2)} mm</span>
                  </span>
                )}
                {measurements.rotation_deg !== undefined && (
                  <span className="text-dim">
                    rotation <span className="font-mono text-ink tabular">{measurements.rotation_deg.toFixed(1)}°</span>
                  </span>
                )}
                {measurements.within_tolerance !== undefined && (
                  <Badge variant={measurements.within_tolerance ? 'pass' : 'fail'}>
                    {measurements.within_tolerance ? 'within tolerance' : 'out of tolerance'}
                  </Badge>
                )}
              </div>
            </section>
          )}

          {/* rule failures */}
          {(detail.failed_rules !== undefined || decision?.failed_rules !== undefined) &&
            (detail.failed_rules ?? decision?.failed_rules ?? []).length > 0 && (
              <section aria-label="Failed rules">
                <SectionTitle icon={AlertTriangle}>Rule failures</SectionTitle>
                <ul className="space-y-1.5">
                  {(detail.reasons ?? decision?.reasons ?? []).map((r, i) => (
                    <li key={i} className="flex items-start gap-2 text-xs text-dim">
                      <span className="text-fail mt-0.5" aria-hidden>•</span>
                      <span>{r}</span>
                    </li>
                  ))}
                </ul>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {(detail.failed_rules ?? decision?.failed_rules ?? []).map((rule) => (
                    <Badge key={rule} variant="fail" mono>
                      {rule}
                    </Badge>
                  ))}
                </div>
              </section>
            )}

          {/* timing breakdown */}
          {timings.length > 0 && (
            <section aria-label="Timing breakdown">
              <SectionTitle icon={Clock}>Timing breakdown — {fmtMs(timingsTotal)}</SectionTitle>
              <ul className="space-y-1.5">
                {timings.map((stage) => (
                  <li key={stage.key} className="flex items-center gap-2 text-xs">
                    <span className="w-20 text-dim shrink-0">{stage.label}</span>
                    <div className="flex-1 h-1.5 bg-edge rounded overflow-hidden">
                      <div
                        className="h-full bg-accent"
                        style={{ width: `${timingsTotal > 0 ? (stage.ms / timingsTotal) * 100 : 0}%` }}
                      />
                    </div>
                    <span className="font-mono text-dim tabular w-16 text-right">{fmtMs(stage.ms)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* metadata */}
          {detail.metadata_json !== undefined && (
            <section aria-label="Metadata">
              <button
                type="button"
                onClick={() => setShowMetadata((v) => !v)}
                className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-dim hover:text-ink transition-colors"
                aria-expanded={showMetadata}
              >
                <ChevronDown
                  size={13}
                  className={`transition-transform ${showMetadata ? 'rotate-180' : ''}`}
                  aria-hidden
                />
                Metadata (raw JSON)
              </button>
              {showMetadata && (
                <pre className="mt-2 bg-navy border border-edge rounded p-3 text-[11px] leading-relaxed font-mono text-dim overflow-x-auto max-h-72 overflow-y-auto">
                  {JSON.stringify(detail.metadata_json, null, 2)}
                </pre>
              )}
            </section>
          )}
        </div>
      )}
    </Modal>
  );
}

function SectionTitle({ icon: Icon, children }: { icon: typeof Clock; children: React.ReactNode }): JSX.Element {
  return (
    <h3 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-dim mb-2">
      <Icon size={12} aria-hidden />
      {children}
    </h3>
  );
}

function MiniStat({
  label,
  value,
  accent = 'neutral',
}: {
  label: string;
  value: string;
  accent?: 'neutral' | 'fail' | 'pass';
}): JSX.Element {
  const color = accent === 'fail' ? 'text-fail' : accent === 'pass' ? 'text-pass' : 'text-ink';
  return (
    <div className="border border-edge rounded p-2.5">
      <div className="text-[10px] uppercase tracking-wider text-mute mb-1">{label}</div>
      <div className={`font-mono text-sm tabular truncate ${color}`}>{value}</div>
    </div>
  );
}
