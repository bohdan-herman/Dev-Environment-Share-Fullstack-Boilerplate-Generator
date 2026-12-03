import { describe, expect, it } from 'vitest'

import {
  formatNumber,
  formatRelative,
  formatSize,
  initials,
  licenseLabel,
  validateRepoUrl,
} from './format'

describe('formátování', () => {
  it.each([
    [null, ''],
    [0, '0 B'],
    [1023, '1023 B'],
    [1536, '1,5 kB'],
    [5 * 1024 * 1024, '5,0 MB'],
  ])('formatSize(%s) = %s', (bytes, expected) => {
    expect(formatSize(bytes)).toBe(expected)
  })

  it('formatNumber používá české oddělení tisíců', () => {
    expect(formatNumber(105175).replace(/\s/g, ' ')).toBe('105 175')
  })

  it('licenseLabel', () => {
    expect(licenseLabel('MIT')).toBe('MIT')
    expect(licenseLabel(null)).toBe('licence neuvedena')
  })
})

describe('validateRepoUrl', () => {
  it.each([
    'https://github.com/fastapi/fastapi',
    'github.com/fastapi/fastapi',
    'http://www.github.com/a/b/tree/main',
    'git@github.com:fastapi/fastapi.git',
    '  https://GitHub.com/a/b  ',
  ])('přijme %s', (url) => {
    expect(validateRepoUrl(url)).toBeUndefined()
  })

  it.each([
    ['', 'Vložte odkaz na repozitář.'],
    ['   ', 'Vložte odkaz na repozitář.'],
    ['https://gitlab.com/a/b', 'na GitHubu'],
    ['https://github.com/fastapi', 'na GitHubu'],
    ['fastapi/fastapi', 'na GitHubu'],
  ])('odmítne "%s"', (url, message) => {
    expect(validateRepoUrl(url)).toContain(message)
  })
})

describe('relativní čas a iniciály', () => {
  const NOW = new Date('2026-12-03T12:00:00Z').getTime()
  const at = (offsetSeconds: number) => new Date(NOW + offsetSeconds * 1000).toISOString()

  it.each([
    [-20, 'právě teď'],
    [-5 * 60, 'před 5 minutami'],
    [-3 * 3600, 'před 3 hodinami'],
    [-24 * 3600, 'včera'],
    [-10 * 24 * 3600, 'minulý týden'],
    [-20 * 24 * 3600, 'před 3 týdny'],
    [6 * 3600, 'za 6 hodin'],
    [30, 'za chvíli'],
  ])('%i s → %s', (offset, expected) => {
    expect(formatRelative(at(offset), NOW)).toBe(expected)
  })

  it.each([
    ['Denis Řezníček', 'DŘ'],
    ['octocat', 'O'],
    ['  Jan  Novák  Starší ', 'JS'],
    [null, '?'],
    ['', '?'],
  ])('%s → %s', (name, expected) => {
    expect(initials(name)).toBe(expected)
  })
})
