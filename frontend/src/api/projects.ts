/** Volání endpointů projektů (/api/projects). */

import type { AiSummary } from './ai'
import { apiFetch } from './client'

export type ProjectStatus = 'draft' | 'published'

export interface ProjectSummary {
  id: string
  owner_id: string
  repo_url: string
  repo_owner: string
  repo_name: string
  full_name: string
  description: string | null
  primary_language: string | null
  license_spdx: string | null
  stars: number
  status: ProjectStatus
  created_at: string
  updated_at: string
}

/** Stav AI analýzy: `not_runnable` = je jen popis, `outdated` = konfigurace pro jiný commit. */
export type AiState = 'none' | 'running' | 'failed' | 'not_runnable' | 'outdated' | 'ready'

/** Vlastní projekt v seznamu. */
export interface MyProject extends ProjectSummary {
  ai_state: AiState
}

export interface TreeItem {
  path: string
  type: 'file' | 'dir'
  size: number | null
}

export interface KeyFileInfo {
  path: string
  size: number
  truncated: boolean
  skipped: 'too_large' | 'binary' | null
}

export interface ProjectDetail extends ProjectSummary {
  default_branch: string
  /** Větev, kterou projekt sleduje. */
  branch: string
  /** Commit, ze kterého je načtená struktura (null = prázdný repozitář nebo zatím neznámý). */
  commit_sha: string | null
  commit_message: string | null
  commit_author: string | null
  commit_date: string | null
  commit_url: string | null
  /** Kdy se projekt naposledy načetl z GitHubu. */
  synced_at: string
  /** Proč selhala poslední automatická aktualizace (null = v pořádku). */
  sync_error: string | null
  /** Kdy nejdřív proběhne automatická aktualizace (null = na serveru je vypnutá). */
  next_sync_at: string | null
  file_tree: TreeItem[]
  key_files: KeyFileInfo[]
  tree_truncated: boolean
  /** Výsledek poslední úspěšné AI analýzy (null = projekt se ještě neanalyzoval). */
  ai_summary: AiSummary | null
}

export function createProject(repoUrl: string): Promise<ProjectDetail> {
  return apiFetch<ProjectDetail>('/api/projects', { method: 'POST', body: { repo_url: repoUrl } })
}

export function listMyProjects(signal?: AbortSignal): Promise<MyProject[]> {
  return apiFetch<MyProject[]>('/api/projects/mine', { signal })
}

export function getProject(id: string, signal?: AbortSignal): Promise<ProjectDetail> {
  return apiFetch<ProjectDetail>(`/api/projects/${encodeURIComponent(id)}`, { signal })
}

export function deleteProject(id: string): Promise<void> {
  return apiFetch<void>(`/api/projects/${encodeURIComponent(id)}`, { method: 'DELETE' })
}

export interface BranchInfo {
  name: string
  sha: string
  is_default: boolean
  /** Tuto větev projekt právě sleduje. */
  is_current: boolean
}

export interface SyncResult {
  project: ProjectDetail
  /** Načetl se novější commit nebo jiná větev. */
  changed: boolean
}

export function listBranches(id: string, signal?: AbortSignal): Promise<BranchInfo[]> {
  return apiFetch<BranchInfo[]>(`/api/projects/${encodeURIComponent(id)}/branches`, { signal })
}

/** Načte projekt znovu z GitHubu; s `branch` přepne sledovanou větev. */
export function syncProject(id: string, branch?: string): Promise<SyncResult> {
  return apiFetch<SyncResult>(`/api/projects/${encodeURIComponent(id)}/sync`, {
    method: 'POST',
    body: branch ? { branch } : {},
  })
}

export interface ProjectQuota {
  used: number
  limit: number
  remaining: number
}

/** Kolik projektů uživatel má a kolik jich smí mít. */
export function getProjectQuota(signal?: AbortSignal): Promise<ProjectQuota> {
  return apiFetch<ProjectQuota>('/api/projects/quota', { signal })
}
