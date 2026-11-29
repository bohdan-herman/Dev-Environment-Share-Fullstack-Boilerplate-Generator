import { screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { apiError, mockFetch, renderRoute } from './test/utils'

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('aplikace', () => {
  it('vykreslí úvodní stránku s nadpisem a postupem „Jak to funguje“', async () => {
    mockFetch({ 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })

    renderRoute('/')

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'Spusťte cizí projekt bez zdlouhavého nastavování',
      }),
    ).toBeInTheDocument()
    expect(await screen.findByRole('region', { name: 'Jak to funguje' })).toBeInTheDocument()
  })
})
