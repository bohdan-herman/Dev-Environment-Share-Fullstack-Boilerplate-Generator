import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'

import { routes } from '../routes'

/** Vykreslí aplikaci na zadané adrese (bez skutečného prohlížeče). */
export function renderRoute(path = '/') {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  return render(<RouterProvider router={router} />)
}

type MockResponse = { status: number; body?: unknown } | Error

/** Nahradí fetch odpověďmi podle adresy, např. { '/api/health': { status: 200 } }. */
export function mockFetch(responses: Record<string, MockResponse>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = input.toString()
    const response = responses[url]
    if (response === undefined) throw new Error(`Neočekávaný požadavek: ${url}`)
    if (response instanceof Error) throw response
    return new Response(JSON.stringify(response.body ?? {}), {
      status: response.status,
      headers: { 'Content-Type': 'application/json' },
    })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
