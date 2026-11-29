import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router'
import { vi } from 'vitest'

import { ToastProvider } from '../features/toast/ToastProvider'
import { routes } from '../routes'

/**
 * Vykreslí aplikaci na zadané adrese (bez skutečného prohlížeče).
 * ToastProvider je kolem celé aplikace, aby fungovaly i testovací trasy bez RootLayout.
 */
export function renderRoute(path = '/', routeList: RouteObject[] = routes) {
  const router = createMemoryRouter(routeList, { initialEntries: [path] })
  return {
    router,
    ...render(
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>,
    ),
  }
}

export type MockResponse = { status: number; body?: unknown } | Error

/**
 * Nahradí fetch odpověďmi podle adresy.
 *
 * Klíč je adresa ('/api/health') nebo metoda s adresou ('POST /api/auth/login').
 * Hodnota je jedna odpověď, nebo seznam odpovědí pro postupná volání
 * (poslední se opakuje).
 */
export function mockFetch(responses: Record<string, MockResponse | MockResponse[]>) {
  const counters = new Map<string, number>()

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = input.toString()
    const method = (init?.method ?? 'GET').toUpperCase()
    const key = `${method} ${url}` in responses ? `${method} ${url}` : url
    const entry = responses[key]
    if (entry === undefined) throw new Error(`Neočekávaný požadavek: ${method} ${url}`)

    const index = counters.get(key) ?? 0
    counters.set(key, index + 1)
    const response = Array.isArray(entry) ? entry[Math.min(index, entry.length - 1)] : entry

    if (response instanceof Error) throw response
    const body = response.status === 204 ? null : JSON.stringify(response.body ?? {})
    return new Response(body, {
      status: response.status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** Vrátí hlavičky a tělo n-tého volání fetch. */
export function fetchCall(fetchMock: ReturnType<typeof mockFetch>, index: number) {
  const [input, init] = fetchMock.mock.calls[index]
  return {
    url: input.toString(),
    method: init?.method ?? 'GET',
    headers: (init?.headers ?? {}) as Record<string, string>,
    body: init?.body ? JSON.parse(init.body as string) : undefined,
    credentials: init?.credentials,
  }
}

/** Chybová odpověď ve formátu backendu. */
export function apiError(status: number, code: string, message = 'Chyba', details: unknown = null) {
  return { status, body: { error: { code, message, details } } }
}

export const TEST_USER = {
  id: '11111111-1111-1111-1111-111111111111',
  email: 'jan@example.cz',
  username: 'jan',
  is_active: true,
  created_at: '2026-11-15T10:00:00Z',
}

export function tokenResponse(token = 'access-1') {
  return { status: 200, body: { access_token: token, token_type: 'bearer', expires_in: 900 } }
}
