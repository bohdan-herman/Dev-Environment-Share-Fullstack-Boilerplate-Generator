// Společné nastavení testů: matchery jako toBeInTheDocument() a úklid DOM po každém testu.
import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { MotionGlobalConfig } from 'motion/react'
import { afterEach } from 'vitest'

// Animace v testech přeskočit – prvky jsou hned ve výsledném stavu.
MotionGlobalConfig.skipAnimations = true

// jsdom nezná IntersectionObserver (animace při dorolování) – prvek je vždy „vidět“.
class VisibleIntersectionObserver {
  readonly root = null
  readonly rootMargin = '0px'
  readonly thresholds = [0]
  private readonly callback: IntersectionObserverCallback
  constructor(callback: IntersectionObserverCallback) {
    this.callback = callback
  }
  observe(target: Element) {
    const entry = {
      isIntersecting: true,
      intersectionRatio: 1,
      target,
    } as IntersectionObserverEntry
    this.callback([entry], this as unknown as IntersectionObserver)
  }
  unobserve() {}
  disconnect() {}
  takeRecords() {
    return []
  }
}
if (!('IntersectionObserver' in globalThis)) {
  Object.assign(globalThis, { IntersectionObserver: VisibleIntersectionObserver })
}

afterEach(() => {
  cleanup()
})
