/** Formátování údajů o projektu pro zobrazení. */

const numberFormat = new Intl.NumberFormat('cs-CZ')

export function formatNumber(value: number): string {
  return numberFormat.format(value)
}

export function formatSize(bytes: number | null): string {
  if (bytes === null) return ''
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1).replace('.', ',')} kB`
  return `${(bytes / 1024 / 1024).toFixed(1).replace('.', ',')} MB`
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString('cs-CZ', {
    day: 'numeric',
    month: 'numeric',
    year: 'numeric',
  })
}

export function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('cs-CZ', {
    day: 'numeric',
    month: 'numeric',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

const relativeFormat = new Intl.RelativeTimeFormat('cs', { numeric: 'auto' })

const RELATIVE_UNITS: Array<[Intl.RelativeTimeFormatUnit, number]> = [
  ['year', 365 * 24 * 3600],
  ['month', 30 * 24 * 3600],
  ['week', 7 * 24 * 3600],
  ['day', 24 * 3600],
  ['hour', 3600],
  ['minute', 60],
]

/** Relativní čas: „před 5 minutami“, „za 6 hodin“, „včera“. */
export function formatRelative(iso: string, now: number = Date.now()): string {
  const seconds = (new Date(iso).getTime() - now) / 1000
  for (const [unit, size] of RELATIVE_UNITS) {
    if (Math.abs(seconds) >= size) return relativeFormat.format(Math.round(seconds / size), unit)
  }
  return seconds <= 0 ? 'právě teď' : 'za chvíli'
}

/** Iniciály jména (pro avatar autora commitu): „Denis Řezníček“ → „DŘ“. */
export function initials(name: string | null): string {
  const parts = (name ?? '').trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase()
}

/** Zkrácené SHA commitu, jak ho ukazuje GitHub (7 znaků). */
export function shortSha(sha: string): string {
  return sha.slice(0, 7)
}

export function licenseLabel(spdx: string | null): string {
  return spdx ?? 'licence neuvedena'
}

/** Rychlá kontrola odkazu v prohlížeči. Přesnou kontrolu udělá server. */
const GITHUB_URL =
  /^(https?:\/\/)?(www\.)?github\.com\/[^/\s]+\/[^/\s]+|^git@github\.com:[^/\s]+\/[^/\s]+/i

export function validateRepoUrl(value: string): string | undefined {
  const url = value.trim()
  if (!url) return 'Vložte odkaz na repozitář.'
  if (!GITHUB_URL.test(url)) {
    return 'Vložte odkaz na repozitář na GitHubu, např. https://github.com/vlastnik/repozitar.'
  }
}
