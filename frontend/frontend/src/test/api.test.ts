import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, buildQuery, clearToken, getToken, setToken } from '../services/api'
import { formatNumber, humanise, JOB_STATUS_LABEL } from '../lib/format'

describe('buildQuery', () => {
  it('skips empty values and encodes the rest', () => {
    expect(buildQuery({ q: 'a b', status: '', page: 2, x: null, y: undefined })).toBe('?q=a+b&page=2')
    expect(buildQuery()).toBe('')
  })
})

describe('token storage', () => {
  beforeEach(() => { sessionStorage.clear(); localStorage.clear() })
  it('keeps the token in sessionStorage only', () => {
    setToken('abc')
    expect(getToken()).toBe('abc')
    expect(localStorage.length).toBe(0)
    clearToken()
    expect(getToken()).toBeNull()
  })
})

describe('api client', () => {
  beforeEach(() => { sessionStorage.clear() })
  afterEach(() => { vi.restoreAllMocks() })

  it('sends the bearer token and parses JSON', async () => {
    setToken('tok')
    const f = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200 }))
    const r = await api.get<{ ok: number }>('/x', { a: 1 })
    expect(r.ok).toBe(1)
    const [url, init] = f.mock.calls[0]
    expect(String(url)).toBe('/api/v1/x?a=1')
    expect((init!.headers as Record<string, string>).Authorization).toBe('Bearer tok')
  })

  it('maps validation errors to fields', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ detail: 'Invalid', errors: [{ field: 'email', message: 'bad' }] }), { status: 422 }))
    await expect(api.post('/x', {})).rejects.toMatchObject({ status: 422, fields: { email: 'bad' } })
  })

  it('reports a friendly message when the server is unreachable', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('fail'))
    const err = (await api.get('/x').catch((e: unknown) => e)) as ApiError
    expect(err).toBeInstanceOf(ApiError)
    expect(err.message).toMatch(/cannot reach the server/i)
  })

  it('clears the token on 401 (but not for login)', async () => {
    setToken('tok')
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ detail: 'nope' }), { status: 401 }))
    await api.post('/auth/login', {}).catch(() => {})
    expect(getToken()).toBe('tok')
    await api.get('/auth/me').catch(() => {})
    expect(getToken()).toBeNull()
  })
})

describe('format helpers', () => {
  it('formats', () => {
    expect(formatNumber(null)).toBe('—')
    expect(humanise('hard_bounce')).toBe('Hard bounce')
  })
  it('never claims inbox delivery', () => {
    expect(JOB_STATUS_LABEL.sent).toBe('Sent / Accepted by SMTP server')
    expect(Object.values(JOB_STATUS_LABEL).join(' ').toLowerCase()).not.toContain('delivered')
  })
})
