/** Připojený GitHub (/api/github). */

import { apiFetch } from './client'

export interface RateLimit {
  limit: number
  remaining: number
  reset_at: string
}

export interface GitHubStatus {
  connected: boolean
  /** Přezdívka na GitHubu (jen připojený GitHub). */
  login: string | null
  connected_at: string | null
  /** Limit, ze kterého jdou požadavky uživatele (vlastní, nebo sdílený serveru). */
  rate_limit: RateLimit | null
}

export interface GitHubRepository {
  full_name: string
  html_url: string
  description: string | null
  language: string | null
  stars: number
  updated_at: string | null
  fork: boolean
  /** Uživatel už repozitář přidal jako projekt. */
  already_added: boolean
}

export function getGitHubStatus(signal?: AbortSignal): Promise<GitHubStatus> {
  return apiFetch<GitHubStatus>('/api/github/status', { signal })
}

/** Zahájí připojení GitHubu – vrátí adresu, kam má prohlížeč přejít. */
export async function startGitHubConnect(next?: string): Promise<string> {
  const response = await apiFetch<{ authorize_url: string }>('/api/github/connect', {
    method: 'POST',
    body: next ? { next } : {},
  })
  return response.authorize_url
}

export function disconnectGitHub(): Promise<void> {
  return apiFetch<void>('/api/github/connection', { method: 'DELETE' })
}

export function listMyGitHubRepositories(signal?: AbortSignal): Promise<GitHubRepository[]> {
  return apiFetch<GitHubRepository[]>('/api/github/repos', { signal })
}
