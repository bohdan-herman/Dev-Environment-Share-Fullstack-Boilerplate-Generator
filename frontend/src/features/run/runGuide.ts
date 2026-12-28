/** Co uživatel udělá na svém počítači, a zapamatování souhlasu s upozorněním. */

export type RunSystem = 'unix' | 'windows'

export const SYSTEM_LABELS: Record<RunSystem, string> = {
  unix: 'macOS a Linux',
  windows: 'Windows',
}

export const COMMANDS: Record<RunSystem, { start: string; stop: string }> = {
  unix: { start: 'sh start.sh', stop: 'sh stop.sh' },
  // Windows bez této volby stažené skripty nespustí.
  windows: {
    start: 'powershell -ExecutionPolicy Bypass -File start.ps1',
    stop: 'powershell -ExecutionPolicy Bypass -File stop.ps1',
  },
}

export function detectSystem(userAgent = navigator.userAgent): RunSystem {
  return userAgent.includes('Windows') ? 'windows' : 'unix'
}

const storageKey = (projectId: string) => `run-confirmed:${projectId}`

/** Souhlasil uživatel v tomto prohlížeči s tím, že u projektu spouští cizí kód? */
export function isRunConfirmed(projectId: string): boolean {
  try {
    return localStorage.getItem(storageKey(projectId)) !== null
  } catch {
    return false
  }
}

export function rememberRunConfirmed(projectId: string): void {
  try {
    localStorage.setItem(storageKey(projectId), 'ano')
  } catch {
    // Bez úložiště (soukromý režim) se aplikace příště zeptá znovu.
  }
}
