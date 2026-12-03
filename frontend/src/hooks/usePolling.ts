import { useEffect, useRef } from 'react'

/**
 * Volá `callback` každých `intervalMs` milisekund, dokud je `enabled`.
 * Když je karta prohlížeče skrytá, nevolá nic (šetří server i baterii) a po návratu
 * na kartu zavolá hned.
 */
export function usePolling(callback: () => void, intervalMs: number, enabled = true): void {
  const latest = useRef(callback)

  useEffect(() => {
    latest.current = callback
  }, [callback])

  useEffect(() => {
    if (!enabled) return
    const tick = () => {
      if (document.visibilityState !== 'hidden') latest.current()
    }
    const timer = setInterval(tick, intervalMs)
    const onVisible = () => {
      if (document.visibilityState === 'visible') latest.current()
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [intervalMs, enabled])
}
