import { screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { mockFetch, renderRoute } from './test/utils'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('aplikace', () => {
  it('vykreslí úvodní stránku s názvem a stavem služeb', async () => {
    mockFetch({ '/api/health': { status: 200 }, '/api/health/db': { status: 200 } })

    renderRoute('/')

    expect(
      screen.getByRole('heading', { level: 1, name: 'Dev Environment Share' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Stav služeb' })).toBeInTheDocument()
    expect(await screen.findAllByText('v pořádku')).toHaveLength(2)
  })
})
