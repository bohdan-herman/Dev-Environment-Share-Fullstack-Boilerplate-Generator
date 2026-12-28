/** Stažení balíčku pro lokální spuštění (/api/projects/{id}/run-package). */

import { apiDownload } from './client'

/** ZIP s konfigurací, skripty a návodem. Soubory projektu stáhne až skript. */
export function downloadRunPackage(projectId: string): Promise<Blob> {
  return apiDownload(`/api/projects/${encodeURIComponent(projectId)}/run-package`)
}
