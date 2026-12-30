import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../services/api'

export interface FetchState<T> {
  data: T | null
  loading: boolean
  error: string | null
  reload: () => Promise<void>
}

/** Loads data on mount and whenever `deps` change. `reload` refetches without flashing the spinner. */
export function useFetch<T>(fn: () => Promise<T>, deps: unknown[], pollMs?: number): FetchState<T> {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const seq = useRef(0)

  const run = useCallback(async (silent: boolean) => {
    const my = ++seq.current
    if (!silent) setLoading(true)
    try {
      const result = await fnRef.current()
      if (my === seq.current) { setData(result); setError(null) }
    } catch (e) {
      if (my === seq.current) setError(e instanceof ApiError ? e.message : 'Something went wrong')
    } finally {
      if (my === seq.current) setLoading(false)
    }
  }, [])

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { void run(false) }, deps)

  useEffect(() => {
    if (!pollMs) return
    const id = window.setInterval(() => { if (!document.hidden) void run(true) }, pollMs)
    return () => window.clearInterval(id)
  }, [pollMs, run])

  const reload = useCallback(() => run(true), [run])
  return { data, loading, error, reload }
}

export function useDebounced<T>(value: T, ms = 350): T {
  const [v, setV] = useState(value)
  useEffect(() => {
    const id = window.setTimeout(() => setV(value), ms)
    return () => window.clearTimeout(id)
  }, [value, ms])
  return v
}
