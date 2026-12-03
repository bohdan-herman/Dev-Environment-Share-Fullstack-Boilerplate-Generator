import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../api/client'
import { browser } from '../lib/navigation'
import {
  apiError,
  fetchCall,
  mockFetch,
  renderRoute,
  TEST_USER,
  tokenResponse,
  type MockResponse,
} from '../test/utils'

const LOGGED_IN = {
  'POST /api/auth/refresh': tokenResponse(),
  '/api/auth/me': { status: 200, body: TEST_USER },
}
const LIMIT = { limit: 5000, remaining: 4321, reset_at: '2026-12-03T12:00:00Z' }
const NOT_CONNECTED = {
  status: 200,
  body: {
    connected: false,
    login: null,
    connected_at: null,
    rate_limit: { ...LIMIT, limit: 60, remaining: 42 },
  },
}
const CONNECTED = {
  status: 200,
  body: {
    connected: true,
    login: 'octocat',
    connected_at: '2026-12-01T10:00:00Z',
    rate_limit: LIMIT,
  },
}

function mockApi(responses: Record<string, MockResponse | MockResponse[]>) {
  return mockFetch({ ...LOGGED_IN, ...responses })
}

async function openAccount(path = '/account') {
  const view = renderRoute(path)
  const card = await screen.findByRole('region', { name: 'GitHub' })
  return { ...view, card }
}

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('AccountPage', () => {
  it('ukáže profil uživatele', async () => {
    mockApi({ '/api/github/status': NOT_CONNECTED })
    await openAccount()

    const profile = screen.getByRole('region', { name: 'Profil' })
    expect(profile).toHaveTextContent('jan')
    expect(profile).toHaveTextContent('jan@example.cz')
  })

  it('bez připojení vysvětlí výhody a ukáže sdílený limit', async () => {
    mockApi({ '/api/github/status': NOT_CONNECTED })
    const { card } = await openAccount()

    expect(await within(card).findByText(/Vlastní limit 5 000 požadavků/)).toBeInTheDocument()
    expect(
      within(card).getByRole('meter', { name: 'Sdílený limit serveru (bez připojení)' }),
    ).toHaveAttribute('aria-valuenow', '42')
    expect(card).toHaveTextContent('zbývá 42 z 60')
  })

  it('Připojit GitHub přesměruje prohlížeč na GitHub', async () => {
    const fetchMock = mockApi({
      '/api/github/status': NOT_CONNECTED,
      'POST /api/github/connect': {
        status: 200,
        body: { authorize_url: 'https://github.com/login/oauth/authorize?state=x' },
      },
    })
    const goTo = vi.spyOn(browser, 'goTo').mockImplementation(() => {})
    const { card } = await openAccount()

    await userEvent.click(await within(card).findByRole('button', { name: 'Připojit GitHub' }))

    await waitFor(() =>
      expect(goTo).toHaveBeenCalledWith('https://github.com/login/oauth/authorize?state=x'),
    )
    const index = fetchMock.mock.calls.findIndex(([url]) => url === '/api/github/connect')
    expect(fetchCall(fetchMock, index).method).toBe('POST')
  })

  it('nenastavené připojení na serveru ukáže hlášku', async () => {
    mockApi({
      '/api/github/status': NOT_CONNECTED,
      'POST /api/github/connect': apiError(
        409,
        'github_not_configured',
        'Připojení GitHubu není na serveru nastavené.',
      ),
    })
    const { card } = await openAccount()

    await userEvent.click(await within(card).findByRole('button', { name: 'Připojit GitHub' }))

    expect(await within(card).findByRole('alert')).toHaveTextContent('není na serveru nastavené')
  })

  it('připojený GitHub ukáže účet a vlastní limit a jde odpojit', async () => {
    const fetchMock = mockApi({
      '/api/github/status': [CONNECTED, NOT_CONNECTED],
      'DELETE /api/github/connection': { status: 204 },
    })
    const { card } = await openAccount()

    expect(await within(card).findByText('@octocat')).toBeInTheDocument()
    expect(
      within(card).getByRole('meter', { name: 'Váš limit požadavků na GitHub' }),
    ).toHaveAttribute('aria-valuenow', '4321')

    await userEvent.click(within(card).getByRole('button', { name: 'Odpojit GitHub' }))

    expect(await screen.findByText('GitHub byl odpojen.')).toBeInTheDocument()
    expect(await within(card).findByRole('button', { name: 'Připojit GitHub' })).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => url === '/api/github/connection')).toBe(true)
  })

  it('po návratu z GitHubu oznámí připojení a uklidí adresu', async () => {
    mockApi({ '/api/github/status': CONNECTED })
    const { router } = await openAccount('/account?github=connected')

    expect(await screen.findByText('GitHub je připojený.')).toBeInTheDocument()
    await waitFor(() => expect(router.state.location.search).toBe(''))
  })

  it.each([
    ['github_linked_elsewhere', 'propojený s jiným uživatelem'],
    ['cancelled', 'bylo zrušeno'],
    ['neznamy', 'nepodařilo připojit'],
  ])('chybu připojení (%s) vysvětlí', async (code, message) => {
    mockApi({ '/api/github/status': NOT_CONNECTED })
    const { card } = await openAccount(`/account?github_error=${code}`)

    expect(within(card).getByRole('alert')).toHaveTextContent(message)
  })

  it('jméno v hlavičce vede na Můj účet', async () => {
    mockApi({
      '/api/github/status': NOT_CONNECTED,
      '/api/projects/mine': { status: 200, body: [] },
    })
    renderRoute('/projects')

    const header = screen.getByRole('banner', { name: 'Hlavička webu' })
    expect(await within(header).findByRole('link', { name: 'jan' })).toHaveAttribute(
      'href',
      '/account',
    )
  })
})
