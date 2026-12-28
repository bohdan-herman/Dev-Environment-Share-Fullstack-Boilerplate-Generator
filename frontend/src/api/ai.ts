/** Volání endpointů AI analýzy (/api/ai a /api/projects/{id}/analyses). */

import { apiFetch } from './client'

export type AnalysisStatus = 'pending' | 'running' | 'succeeded' | 'failed'

export type ProjectType = 'nodejs' | 'react' | 'python' | 'other'

export interface AnalysisSummary {
  id: string
  status: AnalysisStatus
  /** Commit, který AI analyzovala. */
  commit_sha: string | null
  model: string
  /** Proč analýza selhala (jen u stavu failed). */
  error: { code: string; message: string } | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

/** Část výsledku analýzy, kterou stránka zobrazuje autorovi. */
export interface AnalysisResult {
  /** Na co si dát pozor, co je nejisté nebo se musí udělat ručně. */
  warnings: string[]
  /** Jak jisté je, že se projekt spustí. */
  confidence: 'high' | 'medium' | 'low'
  /** Co AI nedostala celé (vynechané soubory, skryté tajné hodnoty). */
  input_notes: string[]
}

export interface AnalysisDetail extends AnalysisSummary {
  /** Jen u úspěšné analýzy. */
  result: AnalysisResult | null
}

/** Shrnutí poslední úspěšné analýzy – součást detailu projektu. */
export interface AiSummary {
  project_type: ProjectType
  description: string
  technologies: string[]
  commit_sha: string | null
  created_at: string
  /** Projekt je teď na jiném commitu (nový commit nebo přepnutá větev). */
  is_outdated: boolean
  /** Novější výsledek, který kvůli ručním úpravám neplatí. Vidí ho jen autor. */
  newer_analysis: {
    commit_sha: string | null
    created_at: string
    is_outdated: boolean
  } | null
}

export interface AnalysisQuota {
  used: number
  limit: number
  remaining: number
  /** Kdy se měsíční limit obnoví. */
  resets_at: string
}

export interface AiStatus {
  /** Je na serveru AI zapnutá (má klíč)? */
  available: boolean
  quota: AnalysisQuota
}

const analysesPath = (projectId: string) =>
  `/api/projects/${encodeURIComponent(projectId)}/analyses`

export function getAiStatus(signal?: AbortSignal): Promise<AiStatus> {
  return apiFetch<AiStatus>('/api/ai/status', { signal })
}

/** Spustí analýzu na pozadí. Její stav se pak zjišťuje přes getAnalysis. */
export function startAnalysis(projectId: string): Promise<AnalysisSummary> {
  return apiFetch<AnalysisSummary>(analysesPath(projectId), { method: 'POST' })
}

/** Poslední analýzy projektu, nejnovější první. */
export function listAnalyses(projectId: string, signal?: AbortSignal): Promise<AnalysisSummary[]> {
  return apiFetch<AnalysisSummary[]>(analysesPath(projectId), { signal })
}

export function getAnalysis(
  projectId: string,
  analysisId: string,
  signal?: AbortSignal,
): Promise<AnalysisDetail> {
  return apiFetch<AnalysisDetail>(`${analysesPath(projectId)}/${encodeURIComponent(analysisId)}`, {
    signal,
  })
}
