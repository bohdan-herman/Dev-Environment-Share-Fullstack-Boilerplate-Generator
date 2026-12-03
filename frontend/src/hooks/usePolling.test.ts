import { renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { usePolling } from './usePolling'

function setVisibility(state: 'visible' | 'hidden') {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: state })
  document.dispatchEvent(new Event('visibilitychange'))
}

beforeEach(() => {
  vi.useFakeTimers()
  setVisibility('visible')
})

afterEach(() => {
  vi.useRealTimers()
  setVisibility('visible')
})

describe('usePolling', () => {
  it('volá funkci v daném intervalu', () => {
    const callback = vi.fn()
    renderHook(() => usePolling(callback, 60_000))

    vi.advanceTimersByTime(59_000)
    expect(callback).not.toHaveBeenCalled()
    vi.advanceTimersByTime(1_000)
    expect(callback).toHaveBeenCalledTimes(1)
    vi.advanceTimersByTime(120_000)
    expect(callback).toHaveBeenCalledTimes(3)
  })

  it('ve skryté kartě nevolá a po návratu zavolá hned', () => {
    const callback = vi.fn()
    renderHook(() => usePolling(callback, 60_000))

    setVisibility('hidden')
    vi.advanceTimersByTime(180_000)
    expect(callback).not.toHaveBeenCalled()

    setVisibility('visible')
    expect(callback).toHaveBeenCalledTimes(1)
  })

  it('vypnuté nebo odpojené nevolá', () => {
    const disabled = vi.fn()
    renderHook(() => usePolling(disabled, 1_000, false))
    const unmounted = vi.fn()
    const { unmount } = renderHook(() => usePolling(unmounted, 1_000))
    unmount()

    vi.advanceTimersByTime(10_000)

    expect(disabled).not.toHaveBeenCalled()
    expect(unmounted).not.toHaveBeenCalled()
  })
})
