import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'

import { MoonIcon, SunIcon } from '../../components/icons'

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
      className="text-fg-muted hover:bg-surface hover:text-fg relative grid size-9 place-items-center overflow-hidden rounded-lg"
    >
      {/* Ikona se při přepnutí otočí a vymění. */}
      <AnimatePresence mode="wait" initial={false}>
        <motion.span
          key={theme}
          initial={{ rotate: -90, scale: 0.5, opacity: 0 }}
          animate={{ rotate: 0, scale: 1, opacity: 1 }}
          exit={{ rotate: 90, scale: 0.5, opacity: 0 }}
          transition={{ duration: 0.25 }}
          className="block"
        >
          {theme === 'dark' ? <SunIcon className="size-5" /> : <MoonIcon className="size-5" />}
        </motion.span>
      </AnimatePresence>
    </button>
  )
}
