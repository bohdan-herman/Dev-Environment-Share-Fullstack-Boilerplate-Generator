/** Volání endpointů přihlášení (/api/auth). */

import { API_BASE_URL, apiFetch, setAccessToken } from './client'

export interface User {
  id: string
  email: string
  username: string
  is_active: boolean
  created_at: string
}

export interface RegisterData {
  email: string
  username: string
  password: string
}

export interface LoginData {
  email: string
  password: string
}

interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
}

export function register(data: RegisterData): Promise<User> {
  return apiFetch<User>('/api/auth/register', { method: 'POST', body: data, auth: false })
}

/** Přihlásí uživatele a uloží access token. Refresh token nastaví backend do cookie. */
export async function login(data: LoginData): Promise<void> {
  const response = await apiFetch<TokenResponse>('/api/auth/login', {
    method: 'POST',
    body: data,
    auth: false,
  })
  setAccessToken(response.access_token)
}

/** Odhlásí uživatele. Token v paměti se smaže i v případě, že backend není dostupný. */
export async function logout(): Promise<void> {
  try {
    await apiFetch<void>('/api/auth/logout', { method: 'POST', auth: false })
  } finally {
    setAccessToken(null)
  }
}

export function fetchCurrentUser(): Promise<User> {
  return apiFetch<User>('/api/auth/me')
}

export interface OAuthProvider {
  id: 'github' | 'google'
  name: string
}

/** Poskytovatelé, přes které se lze přihlásit (na serveru mají nastavené klíče). */
export function listOAuthProviders(signal?: AbortSignal): Promise<OAuthProvider[]> {
  return apiFetch<OAuthProvider[]>('/api/auth/oauth/providers', { auth: false, signal })
}

/**
 * Adresa, na kterou prohlížeč přejde, aby se přihlásil přes poskytovatele.
 * `next` = kam se po přihlášení vrátit (cesta v aplikaci).
 */
export function oauthStartUrl(provider: OAuthProvider['id'], next: string): string {
  return `${API_BASE_URL}/api/auth/oauth/${provider}/start?${new URLSearchParams({ next })}`
}
