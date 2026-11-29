import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiFetch, getAccessToken, setAccessToken } from '../../api/client'
import {
  apiError,
  fetchCall,
  mockFetch,
  renderRoute,
  TEST_USER,
  tokenResponse,
} from '../../test/utils'
import { ToastProvider } from '../toast/ToastProvider'
import { AuthProvider } from './AuthProvider'
import { ProtectedRoute } from './ProtectedRoute'
import { useAuth } from './useAuth'

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

/** Testovací komponenta, která zobrazí stav přihlášení a nabídne akce. */
function AuthStatus() {
  const { status, user, login, register, logout } = useAuth()
  return (
    <div>
      <p data-testid="status">{status}</p>
      <p data-testid="user">{user?.username ?? '-'}</p>
      <button onClick={() => login({ email: 'jan@example.cz', password: 'Heslo123' })}>
        login
      </button>
      <button
        onClick={() => register({ email: 'jan@example.cz', username: 'jan', password: 'Heslo123' })}
      >
        register
      </button>
      <button onClick={() => logout()}>logout</button>
    </div>
  )
}

function renderAuth() {
  return render(
    <ToastProvider>
      <AuthProvider>
        <AuthStatus />
      </AuthProvider>
    </ToastProvider>,
  )
}

const status = () => screen.getByTestId('status')

describe('AuthProvider – start aplikace', () => {
  it('s platnou refresh cookie je uživatel přihlášený', async () => {
    mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })

    renderAuth()

    expect(status()).toHaveTextContent('loading')
    await waitFor(() => expect(status()).toHaveTextContent('authenticated'))
    expect(screen.getByTestId('user')).toHaveTextContent('jan')
  })

  it('bez platné refresh cookie je uživatel nepřihlášený', async () => {
    mockFetch({ 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })

    renderAuth()

    await waitFor(() => expect(status()).toHaveTextContent('anonymous'))
  })

  it('při nedostupném serveru je uživatel nepřihlášený', async () => {
    mockFetch({ 'POST /api/auth/refresh': new TypeError('Failed to fetch') })

    renderAuth()

    await waitFor(() => expect(status()).toHaveTextContent('anonymous'))
  })
})

describe('AuthProvider – akce', () => {
  it('login přihlásí uživatele', async () => {
    const fetchMock = mockFetch({
      'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token'),
      'POST /api/auth/login': tokenResponse('token-po-prihlaseni'),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })
    renderAuth()
    await waitFor(() => expect(status()).toHaveTextContent('anonymous'))

    await userEvent.click(screen.getByText('login'))

    await waitFor(() => expect(status()).toHaveTextContent('authenticated'))
    expect(getAccessToken()).toBe('token-po-prihlaseni')
    const meCall = fetchMock.mock.calls.findIndex(([url]) => url === '/api/auth/me')
    expect(fetchCall(fetchMock, meCall).headers.Authorization).toBe('Bearer token-po-prihlaseni')
  })

  it('register vytvoří účet a rovnou přihlásí', async () => {
    const fetchMock = mockFetch({
      'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token'),
      'POST /api/auth/register': { status: 201, body: TEST_USER },
      'POST /api/auth/login': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })
    renderAuth()
    await waitFor(() => expect(status()).toHaveTextContent('anonymous'))

    await userEvent.click(screen.getByText('register'))

    await waitFor(() => expect(status()).toHaveTextContent('authenticated'))
    const urls = fetchMock.mock.calls.map(([url]) => url)
    expect(urls).toContain('/api/auth/register')
    expect(urls).toContain('/api/auth/login')
  })

  it('logout odhlásí uživatele a smaže token', async () => {
    mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
      'POST /api/auth/logout': { status: 204 },
    })
    renderAuth()
    await waitFor(() => expect(status()).toHaveTextContent('authenticated'))

    await userEvent.click(screen.getByText('logout'))

    await waitFor(() => expect(status()).toHaveTextContent('anonymous'))
    expect(getAccessToken()).toBeNull()
  })

  it('logout odhlásí i když server neodpovídá', async () => {
    mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
      'POST /api/auth/logout': new TypeError('Failed to fetch'),
    })
    renderAuth()
    await waitFor(() => expect(status()).toHaveTextContent('authenticated'))

    await userEvent.click(screen.getByText('logout'))

    await waitFor(() => expect(status()).toHaveTextContent('anonymous'))
  })

  it('když přihlášení vyprší během práce, přepne se na nepřihlášeného', async () => {
    mockFetch({
      'POST /api/auth/refresh': [tokenResponse(), apiError(401, 'invalid_refresh_token')],
      '/api/auth/me': { status: 200, body: TEST_USER },
      '/api/projekty': apiError(401, 'invalid_token'),
    })
    renderAuth()
    await waitFor(() => expect(status()).toHaveTextContent('authenticated'))

    await act(() => apiFetch('/api/projekty').catch(() => {}))

    expect(status()).toHaveTextContent('anonymous')
  })

  it('useAuth mimo AuthProvider vyhodí srozumitelnou chybu', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})

    expect(() => render(<AuthStatus />)).toThrow('useAuth() lze použít jen uvnitř <AuthProvider>.')
  })
})

describe('ProtectedRoute', () => {
  const routes = [
    {
      element: (
        <AuthProvider>
          <ProtectedRoute />
        </AuthProvider>
      ),
      children: [{ path: '/tajne', element: <p>Chráněný obsah</p> }],
    },
    { path: '/login', element: <p>Přihlašovací stránka</p> },
  ]

  it('během ověřování zobrazí načítání', async () => {
    let failRequest: (error: Error) => void = () => {}
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise((_, reject) => (failRequest = reject))),
    )

    renderRoute('/tajne', routes)

    expect(screen.getByRole('status')).toHaveTextContent('Načítání…')
    // Dokončit požadavek, aby neovlivnil další testy.
    failRequest(new TypeError('Failed to fetch'))
    expect(await screen.findByText('Přihlašovací stránka')).toBeInTheDocument()
  })

  it('nepřihlášeného přesměruje na /login a zapamatuje si cíl', async () => {
    mockFetch({ 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })

    const { router } = renderRoute('/tajne', routes)

    expect(await screen.findByText('Přihlašovací stránka')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(router.state.location.state).toMatchObject({ from: { pathname: '/tajne' } })
  })

  it('přihlášenému zobrazí chráněný obsah', async () => {
    mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })

    renderRoute('/tajne', routes)

    expect(await screen.findByText('Chráněný obsah')).toBeInTheDocument()
  })
})
