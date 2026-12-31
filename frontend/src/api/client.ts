/**
 * Fetch-based API client. Uses relative URLs only (Vite dev proxy -> backend).
 * Attaches Authorization header from the persisted auth store; on 401 the
 * stored credentials are cleared and a global event is emitted so the app can
 * redirect to /login.
 */
import type {
  AIModelInput,
  AnalyticsDefects,
  AnalyticsSummary,
  CameraStatus,
  DashboardOverview,
  HealthResponse,
  InspectionEvent,
  InspectionImageResult,
  InspectionsQuery,
  LineStatus,
  ModelsResponse,
  Page,
  Product,
  ProductInput,
  ProductType,
  ProductTypeInput,
  ReportFormat,
  SettingsResponse,
  SimulatorStatus,
  SystemInfo,
  TokenResponse,
  VideoInspectionSummary,
} from './types';

export const AUTH_STORAGE_KEY = 'factoryvision_auth';
export const UNAUTHORIZED_EVENT = 'factoryvision:unauthorized';

export interface StoredAuth {
  token: string;
  username: string;
  role: string;
}

export function readStoredAuth(): StoredAuth | null {
  try {
    const raw = localStorage.getItem(AUTH_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredAuth>;
    if (typeof parsed.token === 'string' && parsed.token.length > 0) {
      return {
        token: parsed.token,
        username: typeof parsed.username === 'string' ? parsed.username : '',
        role: typeof parsed.role === 'string' ? parsed.role : 'viewer',
      };
    }
    return null;
  } catch {
    return null;
  }
}

export function writeStoredAuth(auth: StoredAuth): void {
  localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(auth));
}

export function clearStoredAuth(): void {
  localStorage.removeItem(AUTH_STORAGE_KEY);
}

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

interface RequestOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
  signal?: AbortSignal;
}

function authHeaders(): Record<string, string> {
  const auth = readStoredAuth();
  return auth ? { Authorization: `Bearer ${auth.token}` } : {};
}

function extractDetail(body: unknown): string | null {
  if (body && typeof body === 'object' && 'detail' in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === 'string') return d;
    try {
      return JSON.stringify(d);
    } catch {
      return null;
    }
  }
  if (typeof body === 'string' && body.length > 0) return body;
  return null;
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { ...authHeaders() };
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json';

  let res: Response;
  try {
    res = await fetch(path, {
      method: opts.method ?? 'GET',
      headers,
      body: opts.formData ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined),
      signal: opts.signal,
    });
  } catch {
    throw new ApiError(0, 'Network error: cannot reach the FactoryVision backend.');
  }

  if (res.status === 401) {
    clearStoredAuth();
    window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    throw new ApiError(401, 'Session expired. Please sign in again.');
  }

  if (!res.ok) {
    let detail: unknown = null;
    try {
      detail = await res.json();
    } catch {
      /* non-JSON error body */
    }
    const msg = extractDetail(detail) ?? `Request failed (${res.status} ${res.statusText}).`;
    throw new ApiError(res.status, msg, detail);
  }

  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

async function requestBlob(path: string): Promise<Blob> {
  const headers: Record<string, string> = { ...authHeaders() };
  let res: Response;
  try {
    res = await fetch(path, { headers });
  } catch {
    throw new ApiError(0, 'Network error: cannot reach the FactoryVision backend.');
  }
  if (res.status === 401) {
    clearStoredAuth();
    window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT));
    throw new ApiError(401, 'Session expired. Please sign in again.');
  }
  if (!res.ok) throw new ApiError(res.status, `Image request failed (${res.status}).`);
  return await res.blob();
}

function qs(params: Record<string, string | number | undefined>): string {
  const parts: string[] = [];
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === '' || v === 'all') continue;
    parts.push(`${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`);
  }
  return parts.length > 0 ? `?${parts.join('&')}` : '';
}

// ---- auth ----
export async function login(username: string, password: string): Promise<TokenResponse> {
  return request<TokenResponse>('/api/auth/login', {
    method: 'POST',
    body: { username, password },
  });
}

export async function getMe(): Promise<import('./types').UserOut> {
  return request<import('./types').UserOut>('/api/auth/me');
}

// ---- system ----
export async function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/api/health');
}

export async function getSystemInfo(): Promise<SystemInfo> {
  return request<SystemInfo>('/api/system/info');
}

export async function getDashboardOverview(): Promise<DashboardOverview> {
  return request<DashboardOverview>('/api/dashboard/overview');
}

// ---- inspections ----
export async function getInspections(query: InspectionsQuery): Promise<Page<InspectionEvent>> {
  return request<Page<InspectionEvent>>(
    `/api/inspections${qs({
      page: query.page,
      page_size: query.page_size,
      result: query.result,
      product_type: query.product_type,
      defect_class: query.defect_class,
      line_code: query.line_code,
      hours: query.hours,
    })}`,
  );
}

export async function getInspection(uid: string): Promise<InspectionEvent> {
  return request<InspectionEvent>(`/api/inspections/${encodeURIComponent(uid)}`);
}

export async function fetchInspectionImage(
  uid: string,
  variant: 'original' | 'annotated',
): Promise<Blob> {
  return requestBlob(
    `/api/inspections/${encodeURIComponent(uid)}/image/${variant}`,
  );
}

export async function inspectImage(
  file: Blob,
  filename: string,
  options: { productTypeCode?: string; lineCode?: string; saveImages?: boolean } = {},
): Promise<InspectionImageResult> {
  const fd = new FormData();
  fd.append('file', file, filename);
  if (options.productTypeCode) fd.append('product_type_code', options.productTypeCode);
  if (options.lineCode) fd.append('line_code', options.lineCode);
  if (options.saveImages !== undefined) fd.append('save_images', String(options.saveImages));
  return request<InspectionImageResult>('/api/inspections/image', { method: 'POST', formData: fd });
}

export async function inspectVideo(
  file: Blob,
  filename: string,
  maxFrames: number,
): Promise<VideoInspectionSummary> {
  const fd = new FormData();
  fd.append('file', file, filename);
  fd.append('max_frames', String(maxFrames));
  return request<VideoInspectionSummary>('/api/inspections/video', { method: 'POST', formData: fd });
}

// ---- simulated camera ----
export async function getCameraStatus(): Promise<CameraStatus> {
  return request<CameraStatus>('/api/camera/status');
}

export interface NextFrameResult {
  blob: Blob;
  frameId: string;
  defectPlan: string;
}

export async function getNextFrame(): Promise<NextFrameResult> {
  let res: Response;
  try {
    res = await fetch('/api/camera/next-frame', { headers: authHeaders() });
  } catch {
    throw new ApiError(0, 'Network error: cannot reach the simulated camera.');
  }
  if (!res.ok) throw new ApiError(res.status, `Camera frame request failed (${res.status}).`);
  const blob = await res.blob();
  return {
    blob,
    frameId: res.headers.get('X-Frame-Id') ?? '',
    defectPlan: res.headers.get('X-Defect-Plan') ?? '',
  };
}

export async function inspectFrame(
  productTypeCode: string,
  lineCode: string,
): Promise<{ frame_id: string; queued: boolean; frame_number: number; defect_plan: string[] }> {
  const fd = new FormData();
  fd.append('product_type_code', productTypeCode);
  fd.append('line_code', lineCode);
  return request('/api/camera/inspect-frame', { method: 'POST', formData: fd });
}

// ---- products ----
export async function getProductTypes(): Promise<ProductType[]> {
  return request<ProductType[]>('/api/products/types');
}

export async function createProductType(body: ProductTypeInput): Promise<ProductType> {
  return request<ProductType>('/api/products/types', { method: 'POST', body });
}

export async function updateProductType(code: string, body: ProductTypeInput): Promise<ProductType> {
  return request<ProductType>(`/api/products/types/${encodeURIComponent(code)}`, {
    method: 'PUT',
    body,
  });
}

export async function deleteProductType(code: string): Promise<void> {
  return request<void>(`/api/products/types/${encodeURIComponent(code)}`, { method: 'DELETE' });
}

export async function getProducts(page: number, pageSize: number): Promise<Page<Product>> {
  return request<Page<Product>>(`/api/products${qs({ page, page_size: pageSize })}`);
}

export async function createProduct(body: ProductInput): Promise<Product> {
  return request<Product>('/api/products', { method: 'POST', body });
}

// ---- AI models ----
export async function getModels(): Promise<ModelsResponse> {
  return request<ModelsResponse>('/api/models');
}

export async function registerModel(body: AIModelInput): Promise<import('./types').AIModel> {
  return request<import('./types').AIModel>('/api/models', { method: 'POST', body });
}

export async function activateModel(id: number): Promise<{ status: string; message?: string }> {
  return request(`/api/models/${id}/activate`, { method: 'POST' });
}

// ---- analytics ----
export async function getAnalyticsSummary(days: number): Promise<AnalyticsSummary> {
  return request<AnalyticsSummary>(`/api/analytics/summary${qs({ days })}`);
}

export async function getAnalyticsDefects(days: number): Promise<AnalyticsDefects> {
  return request<AnalyticsDefects>(`/api/analytics/defects${qs({ days })}`);
}

// ---- reports ----
export async function exportReport(format: ReportFormat, days: number): Promise<Blob> {
  return requestBlob(`/api/reports/export${qs({ format, days })}`);
}

// ---- settings ----
export async function getSettings(): Promise<SettingsResponse> {
  return request<SettingsResponse>('/api/settings');
}

export async function updateSettings(values: Record<string, unknown>): Promise<void> {
  return request<void>('/api/settings', { method: 'PUT', body: { values } });
}

// ---- lines ----
export async function getLines(): Promise<LineStatus[]> {
  return request<LineStatus[]>('/api/lines');
}

export async function getSimulatorStatus(): Promise<SimulatorStatus> {
  return request<SimulatorStatus>('/api/lines/simulator/status');
}
