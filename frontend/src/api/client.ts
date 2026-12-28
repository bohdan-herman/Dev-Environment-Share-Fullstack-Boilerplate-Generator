/**
 * Klient pro volání backendu.
 *
 * - posílá a přijímá JSON,
 * - k požadavkům přidá access token (hlavička Authorization),
 * - když backend vrátí 401, jednou zkusí obnovit přihlášení přes refresh token
 *   (httpOnly cookie) a požadavek zopakuje,
 * - chyby převádí na ApiError s jednotným formátem backendu.
 *
 * Access token je uložen jen v paměti (ne v localStorage), aby ho nemohl ukrást
 * cizí skript. Po obnovení stránky se získá znovu z refresh cookie.
 */

/** Adresa backendu. Lokálně prázdná – požadavky jdou přes proxy Vite na /api. */
export const API_BASE_URL: string = import.meta.env.VITE_API_URL ?? ''

const REFRESH_PATH = '/api/auth/refresh'

export interface ErrorDetail {
  field: string
  message: string
}

/** Chyba vrácená z API (nebo chyba sítě se status 0). */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown

  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }

  /** Chyby jednotlivých polí formuláře (u validační chyby 422). */
  get fieldErrors(): ErrorDetail[] {
    return Array.isArray(this.details) ? (this.details as ErrorDetail[]) : []
  }
}

// --- Access token v paměti -------------------------------------------------

let accessToken: string | null = null
let onSessionExpired: (() => void) | null = null

export function getAccessToken(): string | null {
  return accessToken
}

export function setAccessToken(token: string | null): void {
  accessToken = token
}

/** Funkce, která se zavolá, když přihlášení definitivně vyprší (např. odhlášení v UI). */
export function setSessionExpiredHandler(handler: (() => void) | null): void {
  onSessionExpired = handler
}

// --- Požadavky -------------------------------------------------------------

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  /** false = nepřidávat token a při 401 nezkoušet obnovení (přihlášení, registrace). */
  auth?: boolean
  signal?: AbortSignal
}

interface TokenResponse {
  access_token: string
  token_type: string
  expires_in: number
}

async function parseError(response: Response): Promise<ApiError> {
  try {
    const body = await response.json()
    if (body?.error) {
      return new ApiError(response.status, body.error.code, body.error.message, body.error.details)
    }
  } catch {
    // Odpověď není JSON – použije se obecná zpráva níže.
  }
  return new ApiError(response.status, 'http_error', 'Požadavek se nezdařil.')
}

async function send(path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (options.auth !== false && accessToken) headers.Authorization = `Bearer ${accessToken}`

  try {
    return await fetch(`${API_BASE_URL}${path}`, {
      method: options.method ?? 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      // Posílat cookie (refresh token) i když backend běží na jiné doméně.
      credentials: 'include',
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, 'network_error', 'Server je nedostupný. Zkuste to prosím později.')
  }
}

// Probíhající obnovení – souběžné požadavky s 401 počkají na jedno společné obnovení.
let refreshInProgress: Promise<boolean> | null = null

/**
 * Získá nový access token z refresh cookie. Vrací false, když přihlášení vypršelo.
 *
 * Výpadek sítě nebo serveru vyhodí ApiError: přihlášení nejspíš platí dál, a uživatel by
 * kvůli odhlášení přišel o rozepsanou práci.
 */
export function refreshAccessToken(): Promise<boolean> {
  refreshInProgress ??= oneTabAtATime(async () => {
    const response = await send(REFRESH_PATH, { method: 'POST', auth: false })
    if (response.status === 401) {
      setAccessToken(null)
      return false
    }
    if (!response.ok) throw await parseError(response)
    const data = (await response.json()) as TokenResponse
    setAccessToken(data.access_token)
    return true
  }).finally(() => {
    refreshInProgress = null
  })
  return refreshInProgress
}

/**
 * Refresh token platí jen na jedno použití. Kdyby ho dvě karty poslaly najednou, server by
 * to považoval za krádež a uživatele odhlásil.
 */
async function oneTabAtATime<T>(action: () => Promise<T>): Promise<T> {
  return navigator.locks ? navigator.locks.request('obnoveni-prihlaseni', action) : action()
}

/** Požadavek s obnovením přihlášení. Při chybě vyhodí ApiError. */
async function request(path: string, options: RequestOptions): Promise<Response> {
  let response = await send(path, options)

  if (response.status === 401 && options.auth !== false) {
    if (await refreshAccessToken()) {
      response = await send(path, options)
    } else {
      onSessionExpired?.()
    }
  }

  if (!response.ok) throw await parseError(response)
  return response
}

/** Zavolá API a vrátí data z odpovědi. Při chybě vyhodí ApiError. */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await request(path, options)
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

/**
 * Stáhne soubor z API. Obyčejný odkaz nestačí, protože požadavek potřebuje přihlášení
 * v hlavičce.
 */
export async function apiDownload(path: string): Promise<Blob> {
  return (await request(path, {})).blob()
}
