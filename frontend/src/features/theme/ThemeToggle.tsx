import { useState } from 'react'

import { applyTheme, getTheme, type Theme } from './theme'

/** Tlačítko pro přepnutí mezi světlým a tmavým režimem. */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(getTheme)
  const next: Theme = theme === 'dark' ? 'light' : 'dark'
  const label = next === 'dark' ? 'Zapnout tmavý režim' : 'Zapnout světlý režim'

  function toggle() {
    applyTheme(next)
    setTheme(next)
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className="text-fg-muted hover:bg-surface hover:text-fg rounded-lg p-2"
    >
      <span aria-hidden="true" className="block size-5 text-center leading-5">
        {theme === 'dark' ? '☀' : '☾'}
      </span>
    </button>
  )
}
