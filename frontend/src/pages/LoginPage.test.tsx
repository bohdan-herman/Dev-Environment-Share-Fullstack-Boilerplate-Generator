import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../api/client'
import { AuthProvider } from '../features/auth/AuthProvider'
import { ProtectedRoute } from '../features/auth/ProtectedRoute'
import {
  apiError,
  fetchCall,
  mockFetch,
  renderRoute,
  TEST_USER,
  tokenResponse,
} from '../test/utils'
import { LoginPage } from './LoginPage'

const ANONYMOUS = { 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') }

// Malá aplikace jen se stránkami potřebnými pro test.
function renderLogin(path = '/login') {
  return renderRoute(path, [
    {
      element: (
        <AuthProvider>
          <ProtectedRoute />
        </AuthProvider>
      ),
      children: [
        { path: '/projekty', element: <p>Moje projekty</p> },
        { path: '/projects', element: <p>Seznam projektů</p> },
      ],
    },
    {
      path: '/login',
      element: (
        <AuthProvider>
          <LoginPage />
        </AuthProvider>
      ),
    },
    { path: '/', element: <p>Úvodní stránka</p> },
    { path: '/register', element: <p>Registrace</p> },
  ])
}

async function fillAndSubmit(email: string, password: string) {
  const user = userEvent.setup()
  if (email) await user.type(screen.getByLabelText('E-mail'), email)
  if (password) await user.type(screen.getByLabelText('Heslo'), password)
  await user.click(screen.getByRole('button', { name: 'Přihlásit se' }))
}

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('LoginPage', () => {
  it('prázdný formulář ukáže chyby a nic neodešle', async () => {
    const fetchMock = mockFetch(ANONYMOUS)
    renderLogin()
    await screen.findByRole('heading', { name: 'Přihlášení' })

    await fillAndSubmit('', '')

    expect(screen.getByText('Zadejte e-mail.')).toBeInTheDocument()
    expect(screen.getByText('Zadejte heslo.')).toBeInTheDocument()
    expect(screen.getByLabelText('E-mail')).toHaveAttribute('aria-invalid', 'true')
    const loginCalls = fetchMock.mock.calls.filter(([url]) => url === '/api/auth/login')
    expect(loginCalls).toHaveLength(0)
  })

  it('neplatný e-mail ukáže chybu u pole', async () => {
    mockFetch(ANONYMOUS)
    renderLogin()
    await screen.findByRole('heading', { name: 'Přihlášení' })

    await fillAndSubmit('jan', 'Heslo123')

    expect(screen.getByText(/Zadejte platný e-mail/)).toBeInTheDocument()
  })

  it('úspěšné přihlášení odešle údaje a přesměruje na moje projekty', async () => {
    const fetchMock = mockFetch({
      ...ANONYMOUS,
      'POST /api/auth/login': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })
    renderLogin()
    await screen.findByRole('heading', { name: 'Přihlášení' })

    await fillAndSubmit(' jan@example.cz ', 'Heslo123')

    expect(await screen.findByText('Seznam projektů')).toBeInTheDocument()
    const index = fetchMock.mock.calls.findIndex(([url]) => url === '/api/auth/login')
    expect(fetchCall(fetchMock, index).body).toEqual({
      email: 'jan@example.cz',
      password: 'Heslo123',
    })
  })

  it('po přihlášení se vrátí na stránku, kam uživatel chtěl', async () => {
    mockFetch({
      ...ANONYMOUS,
      'POST /api/auth/login': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })
    const { router } = renderLogin('/projekty')
    await screen.findByRole('heading', { name: 'Přihlášení' })
    expect(router.state.location.pathname).toBe('/login')

    await fillAndSubmit('jan@example.cz', 'Heslo123')

    await waitFor(() => expect(router.state.location.pathname).toBe('/projekty'))
  })

  it('špatné údaje ukáže jako chybu formuláře', async () => {
    mockFetch({
      ...ANONYMOUS,
      'POST /api/auth/login': apiError(401, 'invalid_credentials', 'Nesprávný e-mail nebo heslo.'),
    })
    renderLogin()
    await screen.findByRole('heading', { name: 'Přihlášení' })

    await fillAndSubmit('jan@example.cz', 'Spatne123')

    expect(await screen.findByRole('alert')).toHaveTextContent('Nesprávný e-mail nebo heslo.')
    expect(screen.getByRole('button', { name: 'Přihlásit se' })).toBeEnabled()
  })

  it('výpadek serveru ukáže srozumitelnou zprávu', async () => {
    mockFetch({ ...ANONYMOUS, 'POST /api/auth/login': new TypeError('Failed to fetch') })
    renderLogin()
    await screen.findByRole('heading', { name: 'Přihlášení' })

    await fillAndSubmit('jan@example.cz', 'Heslo123')

    expect(await screen.findByRole('alert')).toHaveTextContent('Server je nedostupný')
  })

  it('během odesílání je tlačítko zablokované', async () => {
    mockFetch(ANONYMOUS)
    renderLogin()
    await screen.findByRole('heading', { name: 'Přihlášení' })
    vi.stubGlobal(
      'fetch',
      vi.fn(() => new Promise(() => {})),
    )

    await fillAndSubmit('jan@example.cz', 'Heslo123')

    expect(screen.getByRole('button', { name: 'Přihlašuji…' })).toBeDisabled()
  })

  it('přihlášeného uživatele přesměruje na jeho projekty', async () => {
    mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })

    renderLogin()

    expect(await screen.findByText('Seznam projektů')).toBeInTheDocument()
  })

  it('obsahuje odkaz na registraci', async () => {
    mockFetch(ANONYMOUS)
    renderLogin()

    expect(await screen.findByRole('link', { name: 'Zaregistrujte se' })).toHaveAttribute(
      'href',
      '/register',
    )
  })
})

describe('LoginPage – přihlášení přes GitHub a Google', () => {
  const PROVIDERS = {
    status: 200,
    body: [
      { id: 'github', name: 'GitHub' },
      { id: 'google', name: 'Google' },
    ],
  }

  it('nabídne poskytovatele, které má server nastavené', async () => {
    mockFetch({ ...ANONYMOUS, '/api/auth/oauth/providers': PROVIDERS })
    renderLogin()

    const github = await screen.findByRole('link', { name: 'Pokračovat přes GitHub' })
    expect(github).toHaveAttribute('href', '/api/auth/oauth/github/start?next=%2Fprojects')
    expect(screen.getByRole('link', { name: 'Pokračovat přes Google' })).toHaveAttribute(
      'href',
      '/api/auth/oauth/google/start?next=%2Fprojects',
    )
    expect(screen.getByText('nebo e-mailem')).toBeInTheDocument()
  })

  it('po přihlášení přes poskytovatele vrátí uživatele tam, kam chtěl', async () => {
    mockFetch({ ...ANONYMOUS, '/api/auth/oauth/providers': PROVIDERS })
    renderLogin('/projekty')

    expect(await screen.findByRole('link', { name: 'Pokračovat přes GitHub' })).toHaveAttribute(
      'href',
      '/api/auth/oauth/github/start?next=%2Fprojekty',
    )
  })

  it('bez nastavených poskytovatelů tlačítka nezobrazí', async () => {
    mockFetch({ ...ANONYMOUS, '/api/auth/oauth/providers': { status: 200, body: [] } })
    renderLogin()

    await screen.findByRole('heading', { name: 'Přihlášení' })
    expect(screen.queryByText('nebo e-mailem')).not.toBeInTheDocument()
  })

  it.each([
    ['cancelled', 'Přihlášení bylo zrušeno.'],
    ['invalid_state', 'Platnost přihlášení vypršela'],
    ['email_unverified', 'nemá ověřený e-mail'],
    ['neznamy_kod', 'Přihlášení se nepodařilo dokončit'],
  ])('chybu z návratu (%s) ukáže srozumitelně', async (code, message) => {
    mockFetch(ANONYMOUS)
    renderLogin(`/login?oauth_error=${code}`)

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })
})
