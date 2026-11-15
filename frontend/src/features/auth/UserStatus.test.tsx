import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getAccessToken, setAccessToken } from '../../api/client'
import { apiError, mockFetch, renderRoute, TEST_USER, tokenResponse } from '../../test/utils'

const HEALTH = { '/api/health': { status: 200 }, '/api/health/db': { status: 200 } }

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('UserStatus na úvodní stránce', () => {
  it('nepřihlášenému nabídne přihlášení a registraci', async () => {
    mockFetch({ ...HEALTH, 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })

    renderRoute('/')

    expect(await screen.findByRole('link', { name: 'Přihlásit se' })).toHaveAttribute(
      'href',
      '/login',
    )
    expect(screen.getByRole('link', { name: 'Registrace' })).toHaveAttribute('href', '/register')
  })

  it('přihlášenému ukáže jméno a tlačítko Odhlásit, které ho odhlásí', async () => {
    const fetchMock = mockFetch({
      ...HEALTH,
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
      'POST /api/auth/logout': { status: 204 },
    })
    renderRoute('/')
    expect(await screen.findByText('jan')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Odhlásit' }))

    expect(await screen.findByRole('link', { name: 'Přihlásit se' })).toBeInTheDocument()
    await waitFor(() => expect(getAccessToken()).toBeNull())
    expect(fetchMock.mock.calls.some(([url]) => url === '/api/auth/logout')).toBe(true)
  })
})
