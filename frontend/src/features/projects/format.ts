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
