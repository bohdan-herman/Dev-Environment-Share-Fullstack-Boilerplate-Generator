import { describe, expect, it } from 'vitest'

import { formatNumber, formatSize, licenseLabel, validateRepoUrl } from './format'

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
