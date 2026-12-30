// Thin typed wrapper around fetch. The login token lives in sessionStorage (cleared when the
// tab closes), never in localStorage, and no password is ever stored in the browser.

const BASE = ((import.meta.env.VITE_API_URL as string | undefined) ?? '').replace(/\/$/, '') + '/api/v1'
const TOKEN_KEY = 'es_token'

export class ApiError extends Error {
  status: number
  code?: string
  fields: Record<string, string>
  constructor(message: string, status: number, code?: string, fields: Record<string, string> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

export const getToken = (): string | null => sessionStorage.getItem(TOKEN_KEY)
export const setToken = (t: string): void => sessionStorage.setItem(TOKEN_KEY, t)
export const clearToken = (): void => sessionStorage.removeItem(TOKEN_KEY)

let onUnauthorized: (() => void) | null = null
export const setUnauthorizedHandler = (fn: (() => void) | null): void => { onUnauthorized = fn }

type Query = Record<string, string | number | boolean | null | undefined>

export function buildQuery(query?: Query): string {
  if (!query) return ''
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== '') p.set(k, String(v))
  }
  const s = p.toString()
  return s ? `?${s}` : ''
}

export async function parseError(res: Response): Promise<ApiError> {
  let detail = `Request failed (${res.status})`
  let code: string | undefined
  const fields: Record<string, string> = {}
  try {
    const data = await res.json()
    if (typeof data?.detail === 'string') detail = data.detail
    if (typeof data?.code === 'string') code = data.code
    if (Array.isArray(data?.errors)) for (const e of data.errors) if (e.field) fields[e.field] = e.message
    if (Array.isArray(data?.errors) && data.errors.length && !fields[''] ) {
      const first = data.errors[0]
      detail = first.field ? `${detail} (${first.field}: ${first.message})` : first.message
    }
  } catch {
    if (res.status === 429) detail = 'Too many requests. Please wait a moment.'
    if (res.status >= 500) detail = 'The server had a problem. Please try again.'
  }
  return new ApiError(detail, res.status, code, fields)
}

async function request<T>(method: string, path: string, opts: { body?: unknown; query?: Query; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let body: BodyInit | undefined
  if (opts.form) body = opts.form
  else if (opts.body !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(opts.body) }

  let res: Response
  try {
    res = await fetch(BASE + path + buildQuery(opts.query), { method, headers, body })
  } catch {
    throw new ApiError('Cannot reach the server. Check your internet connection and that the API is running.', 0)
  }
  if (res.status === 401 && !path.startsWith('/auth/login')) {
    clearToken()
    onUnauthorized?.()
  }
  if (!res.ok) throw await parseError(res)
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>('GET', path, { query }),
  post: <T>(path: string, body?: unknown, query?: Query) => request<T>('POST', path, { body, query }),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, { body }),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, { body }),
  del: <T = void>(path: string) => request<T>('DELETE', path),
  upload: <T>(path: string, form: FormData) => request<T>('POST', path, { form }),
}
