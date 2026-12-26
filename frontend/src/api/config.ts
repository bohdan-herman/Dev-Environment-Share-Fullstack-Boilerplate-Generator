/** Volání endpointů konfigurace projektu (/api/projects/{id}/config). */

import { apiFetch } from './client'

export interface ConfigFile {
  path: string
  content: string
}

/** Popis projektu a soubory k jeho spuštění. */
export interface ProjectConfig {
  description: string
  files: ConfigFile[]
  /** Autor konfiguraci ručně upravil (liší se od verze od AI). */
  is_edited: boolean
  /** Analýza, ze které konfigurace vznikla. */
  analysis_id: string | null
  commit_sha: string | null
  updated_at: string
  /** Jde stáhnout balíček pro lokální spuštění? */
  can_run: boolean
  /** Kde projekt po spuštění na počítači uživatele poběží. */
  addresses: { service: string; url: string }[]
}

/** Problém nalezený bezpečnostní kontrolou (`details` chyby unsafe_config). */
export interface ConfigProblem {
  /** Soubor, kterého se problém týká (prázdný = celé konfigurace). */
  path: string
  message: string
}

const configPath = (projectId: string) => `/api/projects/${encodeURIComponent(projectId)}/config`

export function getConfig(projectId: string, signal?: AbortSignal): Promise<ProjectConfig> {
  return apiFetch<ProjectConfig>(configPath(projectId), { signal })
}

/** Uloží ruční úpravu. `updated_at` je z upravované verze – novější změnu server nepřepíše. */
export function updateConfig(
  projectId: string,
  data: Pick<ProjectConfig, 'description' | 'files' | 'updated_at'>,
): Promise<ProjectConfig> {
  return apiFetch<ProjectConfig>(configPath(projectId), { method: 'PUT', body: data })
}

/** Zahodí ruční úpravy a vrátí verzi od AI. */
export function restoreConfig(projectId: string): Promise<ProjectConfig> {
  return apiFetch<ProjectConfig>(`${configPath(projectId)}/restore`, { method: 'POST' })
}
