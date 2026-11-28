import { describe, expect, it } from 'vitest'

import css from '../index.css?raw'
import { contrastRatio, luminance, readTokens } from './contrast'

// Barvy se čtou přímo z index.css – test hlídá skutečně použité hodnoty.
const THEMES = { světlý: readTokens(css, ':root'), tmavý: readTokens(css, '.dark') }

// WCAG 2.1 úroveň AA pro běžný text.
const MIN_CONTRAST = 4.5

/** Dvojice [text, pozadí], které se v rozhraní opravdu potkávají. */
const TEXT_PAIRS: [string, string][] = [
  ['fg', 'bg'],
  ['fg', 'surface'],
  ['fg', 'surface-raised'],
  ['fg-muted', 'bg'],
  ['fg-muted', 'surface'],
  ['fg-muted', 'surface-raised'],
  ['fg-subtle', 'bg'],
  ['fg-subtle', 'surface'],
  ['fg-subtle', 'surface-raised'],
  ['link', 'bg'],
  ['link', 'surface'],
  ['link', 'surface-raised'],
  ['on-primary', 'primary'],
  ['on-primary', 'primary-hover'],
  ['danger', 'bg'],
  ['danger', 'surface-raised'],
  ['danger', 'danger-bg'],
  ['success', 'bg'],
  ['success', 'success-bg'],
]

describe('výpočet kontrastu', () => {
  it('odpovídá známým hodnotám WCAG', () => {
    expect(contrastRatio('#000000', '#ffffff')).toBeCloseTo(21, 5)
    expect(contrastRatio('#ffffff', '#ffffff')).toBeCloseTo(1, 5)
    // Pořadí barev nehraje roli.
    expect(contrastRatio('#2563eb', '#ffffff')).toBeCloseTo(contrastRatio('#ffffff', '#2563eb'), 10)
    expect(contrastRatio('#767676', '#ffffff')).toBeCloseTo(4.54, 2)
  })

  it('odmítne neplatnou barvu', () => {
    expect(() => luminance('blue')).toThrow('Neplatná barva')
  })
})

describe.each(Object.entries(THEMES))('%s režim', (_, tokens) => {
  it('obsahuje všechny tokeny', () => {
    const needed = new Set(TEXT_PAIRS.flat().concat(['border', 'focus']))
    for (const name of needed) expect(tokens, name).toHaveProperty(name)
  })

  it.each(TEXT_PAIRS)('%s na %s má kontrast alespoň 4,5 : 1', (text, background) => {
    const ratio = contrastRatio(tokens[text], tokens[background])
    expect(ratio, `${text} / ${background} = ${ratio.toFixed(2)}`).toBeGreaterThanOrEqual(
      MIN_CONTRAST,
    )
  })

  it('obrys fokusu je dobře vidět na pozadí (alespoň 3 : 1)', () => {
    expect(contrastRatio(tokens.focus, tokens.bg)).toBeGreaterThanOrEqual(3)
  })
})

describe('oba režimy definují stejné tokeny', () => {
  it('tmavý režim nevynechá žádný token světlého', () => {
    expect(Object.keys(THEMES.tmavý).sort()).toEqual(Object.keys(THEMES.světlý).sort())
  })
})
