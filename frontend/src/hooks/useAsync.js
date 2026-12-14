import { useCallback, useEffect, useRef, useState } from 'react'

/** Load data with loading/error state. `interval` (ms) enables background polling. */
export function useAsync(fn, deps = [], { interval = 0, enabled = true } = {}) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(enabled)
  const fnRef = useRef(fn)
  fnRef.current = fn

  const reload = useCallback(async ({ silent = false } = {}) => {
    if (!silent) setLoading(true)
    try {
      const result = await fnRef.current()
      setData(result)
      setError(null)
      return result
    } catch (e) {
      setError(e)
      return null
    } finally {
      if (!silent) setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!enabled) return
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled, ...deps])

  useEffect(() => {
    if (!interval || !enabled) return
    const id = setInterval(() => { if (!document.hidden) reload({ silent: true }) }, interval)
    return () => clearInterval(id)
  }, [interval, enabled, reload])

  return { data, error, loading, reload, setData }
}

export function useDebounced(value, delay = 300) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return v
}
