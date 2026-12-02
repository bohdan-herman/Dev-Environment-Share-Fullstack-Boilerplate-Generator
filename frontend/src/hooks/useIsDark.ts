import { useSyncExternalStore } from 'react'

function subscribe(onChange: () => void) {
  // Režim mění třída "dark" na <html> – sledujeme změny jejího atributu class.
  const observer = new MutationObserver(onChange)
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
  return () => observer.disconnect()
}

const isDark = () => document.documentElement.classList.contains('dark')

/** Vrátí true, když je zapnutý tmavý režim, a překreslí komponentu při jeho přepnutí. */
export function useIsDark(): boolean {
  return useSyncExternalStore(subscribe, isDark, () => false)
}
