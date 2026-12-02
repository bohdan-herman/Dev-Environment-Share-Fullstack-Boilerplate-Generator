import { useSyncExternalStore } from 'react'

const THRESHOLD = 8

function subscribe(onChange: () => void) {
  window.addEventListener('scroll', onChange, { passive: true })
  return () => window.removeEventListener('scroll', onChange)
}

const isScrolled = () => window.scrollY > THRESHOLD

/** Je stránka odrolovaná dolů? (Hlavička pak dostane podklad, aby byla čitelná.) */
export function useScrolled(): boolean {
  return useSyncExternalStore(subscribe, isScrolled, () => false)
}
