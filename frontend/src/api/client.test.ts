import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError, beginBackgroundActivity, endBackgroundActivity, login, logout, scheduleSessionTouch, takeSessionEndedNote } from './client';

function jsonResponse(body: unknown, init: { status?: number; contentType?: string } = {}) {
  const { status = 200, contentType = 'application/json' } = init;
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'content-type': contentType },
  });
}

describe('api()', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('resolves with the parsed JSON body on success', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ id: 1, name: 'Dell' }));
    await expect(api('/api/vendors/1')).resolves.toEqual({ id: 1, name: 'Dell' });
  });

  it('attaches a bearer token from localStorage when present', async () => {
    localStorage.setItem('token', 'abc123');
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ ok: true }));
    await api('/api/assets');
    const [, requestInit] = vi.mocked(fetch).mock.calls[0];
    const headers = new Headers(requestInit?.headers);
    expect(headers.get('Authorization')).toBe('Bearer abc123');
  });

  it('does not send an Authorization header when there is no token', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ ok: true }));
    await api('/api/assets');
    const [, requestInit] = vi.mocked(fetch).mock.calls[0];
    const headers = new Headers(requestInit?.headers);
    expect(headers.has('Authorization')).toBe(false);
  });

  it('raises a network ApiError (status 0) when fetch itself throws', async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError('network down'));
    await expect(api('/api/assets')).rejects.toMatchObject({ status: 0 } satisfies Partial<ApiError>);
  });

  it('raises an ApiError with the server-provided detail message on failure', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ detail: 'Serial number already exists' }, { status: 400 }));
    await expect(api('/api/assets')).rejects.toMatchObject({
      status: 400,
      message: 'Serial number already exists',
    });
  });

  it('joins FastAPI validation-error arrays into one readable message', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      jsonResponse(
        { detail: [{ loc: ['body', 'email'], msg: 'value is not a valid email address' }] },
        { status: 422 },
      ),
    );
    await expect(api('/api/employees')).rejects.toMatchObject({
      message: 'email: value is not a valid email address',
    });
  });

  it('clears the stored token and redirects to /login on a 401', async () => {
    localStorage.setItem('token', 'stale-token');
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 401 }));
    await expect(api('/api/assets')).rejects.toMatchObject({ status: 401 });
    expect(localStorage.getItem('token')).toBeNull();
  });

  it('leaves a one-time note for the login page when a signed-in session ends', async () => {
    sessionStorage.clear();
    localStorage.setItem('token', 'stale-token');
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 401 }));
    await expect(api('/api/assets')).rejects.toMatchObject({ status: 401 });
    expect(takeSessionEndedNote()).toBe('ended');
    expect(takeSessionEndedNote()).toBeNull();
  });

  it('leaves no note when nobody was signed in', async () => {
    sessionStorage.clear();
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 401 }));
    await expect(api('/api/assets')).rejects.toMatchObject({ status: 401 });
    expect(takeSessionEndedNote()).toBeNull();
  });

  it('returns undefined for a 204 No Content response', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(api('/api/assets/1')).resolves.toBeUndefined();
  });

  it('marks a background reload so it does not count as activity', async () => {
    localStorage.setItem('token', 'abc123');
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ ok: true }));
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ ok: true }));
    beginBackgroundActivity();
    try {
      await api('/api/auth/me');
    } finally {
      endBackgroundActivity();
    }
    const during = new Headers(vi.mocked(fetch).mock.calls[0][1]?.headers);
    expect(during.get('X-Session-Activity')).toBe('background');

    await api('/api/auth/me');
    const after = new Headers(vi.mocked(fetch).mock.calls[1][1]?.headers);
    expect(after.has('X-Session-Activity')).toBe(false);
  });

  it('does not tell the server about activity when nobody is signed in', () => {
    scheduleSessionTouch();
    expect(fetch).not.toHaveBeenCalled();
  });

  it('sends one activity touch and then waits a minute before another', async () => {
    localStorage.setItem('token', 'abc123');
    vi.mocked(fetch).mockResolvedValue(new Response(null, { status: 204 }));
    scheduleSessionTouch();
    scheduleSessionTouch();
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(String(vi.mocked(fetch).mock.calls[0][0])).toContain('/api/auth/session/touch');
    const headers = new Headers(vi.mocked(fetch).mock.calls[0][1]?.headers);
    expect(headers.get('Authorization')).toBe('Bearer abc123');
    expect(headers.has('X-Session-Activity')).toBe(false);
    await logout();
  });

  it('returns a Blob for file-download content types instead of parsing JSON', async () => {
    const csvResponse = new Response('a,b,c', { status: 200, headers: { 'content-type': 'text/csv' } });
    vi.mocked(fetch).mockResolvedValueOnce(csvResponse);
    const result = await api('/api/reports/assets?format=csv');
    expect(result).toMatchObject({
      size: 5,
      type: 'text/csv',
    });
    expect(typeof (result as Blob).arrayBuffer).toBe('function');
  });
});

describe('login()', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal('fetch', vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('stores the access token on success and returns it', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ access_token: 'the-token' }));
    const token = await login('user@example.com', 'hunter2');
    expect(token).toBe('the-token');
    expect(localStorage.getItem('token')).toBe('the-token');
  });

  it('raises a friendly error on incorrect credentials', async () => {
    vi.mocked(fetch).mockResolvedValueOnce(jsonResponse({ detail: 'Incorrect email or password' }, { status: 401 }));
    await expect(login('user@example.com', 'wrong')).rejects.toMatchObject({
      status: 401,
      message: 'Incorrect email or password',
    });
  });
});

describe('logout()', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('removes the stored token at once', () => {
    localStorage.setItem('token', 'abc123');
    void logout();
    expect(localStorage.getItem('token')).toBeNull();
  });

  it('ends the session on the server with the old token', async () => {
    localStorage.setItem('token', 'abc123');
    await logout();
    const [url, init] = vi.mocked(fetch).mock.calls[0];
    expect(String(url)).toMatch(/\/api\/auth\/logout$/);
    expect(init?.method).toBe('POST');
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer abc123');
  });

  it('still signs out locally when the server cannot be reached', async () => {
    vi.mocked(fetch).mockRejectedValueOnce(new TypeError('offline'));
    localStorage.setItem('token', 'abc123');
    await expect(logout()).resolves.toBeUndefined();
    expect(localStorage.getItem('token')).toBeNull();
  });

  it('does not call the server when nobody is signed in', async () => {
    await logout();
    expect(fetch).not.toHaveBeenCalled();
  });
});
