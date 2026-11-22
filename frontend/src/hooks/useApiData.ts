import { useCallback, useEffect, useState } from 'react'

type Loader<T> = (signal: AbortSignal) => Promise<T>

interface LoadResult<T> {
  load: Loader<T> | null
  version: number
  data: T | null
  error: unknown
}

/**
 * Načte data z API při zobrazení komponenty a znovu, když se změní funkce `load`.
 *
 * `load` musí být stabilní (useCallback) – např.
 *   const load = useCallback((signal) => getProject(id, signal), [id])
 *
 * Když komponenta zmizí nebo se změní `load` dřív, než data dorazí, požadavek se zruší.
 * Stav načítání se odvozuje: výsledek patří k aktuální funkci a verzi, jinak se načítá.
 */
export function useApiData<T>(load: Loader<T>) {
  const [version, setVersion] = useState(0)
  const [result, setResult] = useState<LoadResult<T>>({
    load: null,
    version: 0,
    data: null,
    error: null,
  })

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal)
      .then((data) => setResult({ load, version, data, error: null }))
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setResult({ load, version, data: null, error })
      })
    return () => controller.abort()
  }, [load, version])

  const reload = useCallback(() => setVersion((value) => value + 1), [])
  const isCurrent = result.load === load && result.version === version

  return {
    data: isCurrent ? result.data : null,
    error: isCurrent ? result.error : null,
    loading: !isCurrent,
    reload,
  }
}
