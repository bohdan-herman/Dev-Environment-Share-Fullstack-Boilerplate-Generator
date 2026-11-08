import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { fetchBackendStatus } from '../api/health'
import { mockFetch } from '../test/utils'
import { BackendStatus } from './BackendStatus'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('BackendStatus', () => {
  it('během ověřování zobrazí stav načítání', () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise(() => {})),
    )

    render(<BackendStatus />)

    expect(screen.getByTestId('status-backend')).toHaveTextContent('ověřuji…')
    expect(screen.getByTestId('status-databáze')).toHaveTextContent('ověřuji…')
  })

  it('zobrazí, že backend i databáze jsou v pořádku', async () => {
    mockFetch({ '/api/health': { status: 200 }, '/api/health/db': { status: 200 } })

    render(<BackendStatus />)

    expect(await screen.findAllByText('v pořádku')).toHaveLength(2)
  })

  it('zobrazí nedostupnou databázi, když vrací 503', async () => {
    mockFetch({ '/api/health': { status: 200 }, '/api/health/db': { status: 503 } })

    render(<BackendStatus />)

    expect(await screen.findByText('nedostupný')).toBeInTheDocument()
    expect(screen.getByTestId('status-backend')).toHaveTextContent('v pořádku')
    expect(screen.getByTestId('status-databáze')).toHaveTextContent('nedostupný')
  })

  it('zobrazí nedostupný backend při chybě sítě', async () => {
    mockFetch({ '/api/health': new TypeError('Failed to fetch') })

    render(<BackendStatus />)

    expect(await screen.findAllByText('nedostupný')).toHaveLength(2)
  })
})

describe('fetchBackendStatus', () => {
  it('databázi neověřuje, když neodpovídá backend', async () => {
    const fetchMock = mockFetch({ '/api/health': { status: 500 } })

    await expect(fetchBackendStatus()).resolves.toEqual({ server: 'error', database: 'error' })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('zrušení požadavku předá dál a stav nenastaví', async () => {
    const controller = new AbortController()
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => {
        throw new DOMException('Zrušeno', 'AbortError')
      }),
    )
    controller.abort()

    await expect(fetchBackendStatus(controller.signal)).rejects.toThrow('Zrušeno')
  })
})
