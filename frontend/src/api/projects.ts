/** Volání endpointů projektů (/api/projects). */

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
  file_tree: TreeItem[]
  key_files: KeyFileInfo[]
  tree_truncated: boolean
}

export function createProject(repoUrl: string): Promise<ProjectDetail> {
  return apiFetch<ProjectDetail>('/api/projects', { method: 'POST', body: { repo_url: repoUrl } })
}

export function listMyProjects(signal?: AbortSignal): Promise<ProjectSummary[]> {
  return apiFetch<ProjectSummary[]>('/api/projects/mine', { signal })
}

export function getProject(id: string, signal?: AbortSignal): Promise<ProjectDetail> {
  return apiFetch<ProjectDetail>(`/api/projects/${encodeURIComponent(id)}`, { signal })
}

export function deleteProject(id: string): Promise<void> {
  return apiFetch<void>(`/api/projects/${encodeURIComponent(id)}`, { method: 'DELETE' })
}
