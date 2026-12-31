import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {
  getHealth,
  getDashboardOverview,
  inspectImage,
  ApiError,
  AUTH_STORAGE_KEY,
  UNAUTHORIZED_EVENT,
  clearStoredAuth,
} from '../client';

// API integration contract tests against a mocked fetch: auth header
// injection, JSON parsing, error envelopes and 401 session handling - the
// exact behavior the dashboard depends on.
const AUTH = {
  token: 'jwt-token',
  user: { username: 'admin', role: 'admin' },
};

describe('API client', () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    localStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(AUTH));
    fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
  });

  afterEach(() => {
    clearStoredAuth();
    vi.unstubAllGlobals();
  });

  it('attaches the Authorization header from stored auth', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ status: 'ok' }), { status: 200 }),
    );
    await getHealth();
    const [, init] = fetchMock.mock.calls[0];
    expect(init.headers['Authorization']).toBe('Bearer jwt-token');
  });

  it('parses JSON responses into typed data', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ total_inspections: 42, passed: 30 }), {
        status: 200,
      }),
    );
    const data = await getDashboardOverview();
    expect(data.total_inspections).toBe(42);
  });

  it('raises ApiError carrying the server detail on error status', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'unknown product type: ghost' }), {
        status: 404,
      }),
    );
    await expect(getDashboardOverview()).rejects.toMatchObject({
      status: 404,
      message: 'unknown product type: ghost',
    });
  });

  it('wraps network failures in a friendly ApiError', async () => {
    fetchMock.mockRejectedValueOnce(new TypeError('fetch failed'));
    await expect(getHealth()).rejects.toMatchObject({ status: 0 });
  });

  it('clears stored auth and broadcasts on 401 (session expiry)', async () => {
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'token expired' }), { status: 401 }),
    );
    await expect(getHealth()).rejects.toBeInstanceOf(ApiError);
    expect(localStorage.getItem(AUTH_STORAGE_KEY)).toBeNull();
    expect(listener).toHaveBeenCalledTimes(1);
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
  });

  it('sends multipart bodies without overriding content-type', async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ result: 'PASS' }), { status: 200 }),
    );
    const blob = new Blob(['jpeg-bytes'], { type: 'image/jpeg' });
    await inspectImage(blob, 'part.jpg', { productTypeCode: 'flange-m8' });
    const [path, init] = fetchMock.mock.calls[0];
    expect(path).toBe('/api/inspections/image');
    expect(init.body).toBeInstanceOf(FormData);
    expect(init.headers['Content-Type']).toBeUndefined();
    expect(init.method).toBe('POST');
  });
});
