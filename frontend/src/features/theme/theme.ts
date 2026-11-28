/**
 * Světlý / tmavý režim. Režim určuje třída "dark" na <html>; při startu ji nastaví skript
 * v index.html (podle uložené volby, jinak podle systému), přepínač ji pak mění.
 */

export type Theme = 'light' | 'dark'

export const THEME_STORAGE_KEY = 'theme'

export function getTheme(): Theme {
  return document.documentElement.classList.contains('dark') ? 'dark' : 'light'
}

/** Nastaví režim a uloží volbu (localStorage nemusí být dostupný – pak se jen neuloží). */
export function applyTheme(theme: Theme): void {
  document.documentElement.classList.toggle('dark', theme === 'dark')
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme)
  } catch {
    // Soukromý režim prohlížeče apod. – volba platí jen do obnovení stránky.
  }
}
