import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../api/client'
import {
  apiError,
  fetchCall,
  mockFetch,
  renderRoute,
  TEST_USER,
  tokenResponse,
} from '../test/utils'

const ANONYMOUS = { 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') }

interface Form {
  email?: string
  username?: string
  password?: string
  passwordConfirm?: string
}

const VALID: Required<Form> = {
  email: 'jan@example.cz',
  username: 'jan',
  password: 'Heslo123',
  passwordConfirm: 'Heslo123',
}

async function openRegister() {
  const view = renderRoute('/register')
  await screen.findByRole('heading', { name: 'Registrace' })
  return view
}

async function fillAndSubmit(form: Form) {
  const user = userEvent.setup()
  if (form.email) await user.type(screen.getByLabelText('E-mail'), form.email)
  if (form.username) await user.type(screen.getByLabelText('Uživatelské jméno'), form.username)
  if (form.password) await user.type(screen.getByLabelText('Heslo'), form.password)
  if (form.passwordConfirm) {
    await user.type(screen.getByLabelText('Heslo znovu'), form.passwordConfirm)
  }
  await user.click(screen.getByRole('button', { name: 'Vytvořit účet' }))
}

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('RegisterPage – kontrola v prohlížeči', () => {
  it('prázdný formulář ukáže chyby u všech povinných polí', async () => {
    const fetchMock = mockFetch(ANONYMOUS)
    await openRegister()

    await fillAndSubmit({})

    expect(screen.getByText('Zadejte e-mail.')).toBeInTheDocument()
    expect(screen.getByText('Zadejte uživatelské jméno.')).toBeInTheDocument()
    expect(screen.getByText('Zadejte heslo.')).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => url === '/api/auth/register')).toBe(false)
  })

  it('slabé heslo, krátké jméno a neshodná hesla ukáže u polí', async () => {
    mockFetch(ANONYMOUS)
    await openRegister()

    await fillAndSubmit({ ...VALID, username: 'ab', password: 'heslo', passwordConfirm: 'jine' })

    expect(screen.getByText('Jméno musí mít 3 až 30 znaků.')).toBeInTheDocument()
    expect(screen.getByText('Heslo musí mít alespoň 8 znaků.')).toBeInTheDocument()
    expect(screen.getByText('Hesla se neshodují.')).toBeInTheDocument()
  })

  it('chyba je s polem propojená pro čtečky obrazovky', async () => {
    mockFetch(ANONYMOUS)
    await openRegister()

    await fillAndSubmit({ ...VALID, email: 'neplatny' })

    const input = screen.getByLabelText('E-mail')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription(/Zadejte platný e-mail/)
  })
})

describe('RegisterPage – odeslání', () => {
  it('úspěšná registrace přihlásí uživatele a přesměruje na moje projekty', async () => {
    const fetchMock = mockFetch({
      ...ANONYMOUS,
      'POST /api/auth/register': { status: 201, body: TEST_USER },
      'POST /api/auth/login': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
      '/api/projects/mine': { status: 200, body: [] },
    })
    const { router } = await openRegister()

    await fillAndSubmit(VALID)

    expect(await screen.findByText(/Přihlášen jako/)).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/projects')
    expect(await screen.findByRole('heading', { name: 'Moje projekty' })).toBeInTheDocument()
    const index = fetchMock.mock.calls.findIndex(([url]) => url === '/api/auth/register')
    expect(fetchCall(fetchMock, index).body).toEqual({
      email: 'jan@example.cz',
      username: 'jan',
      password: 'Heslo123',
    })
  })

  it('obsazený e-mail ukáže u pole E-mail', async () => {
    mockFetch({
      ...ANONYMOUS,
      'POST /api/auth/register': apiError(
        409,
        'email_taken',
        'Účet s tímto e-mailem již existuje.',
        {
          field: 'email',
        },
      ),
    })
    await openRegister()

    await fillAndSubmit(VALID)

    expect(await screen.findByText('Účet s tímto e-mailem již existuje.')).toBeInTheDocument()
    expect(screen.getByLabelText('E-mail')).toHaveAttribute('aria-invalid', 'true')
  })

  it('obsazené jméno ukáže u pole Uživatelské jméno', async () => {
    mockFetch({
      ...ANONYMOUS,
      'POST /api/auth/register': apiError(409, 'username_taken', 'Jméno je obsazené.', {
        field: 'username',
      }),
    })
    await openRegister()

    await fillAndSubmit(VALID)

    expect(await screen.findByText('Jméno je obsazené.')).toBeInTheDocument()
    expect(screen.getByLabelText('Uživatelské jméno')).toHaveAttribute('aria-invalid', 'true')
  })

  it('validační chybu ze serveru ukáže u příslušného pole', async () => {
    mockFetch({
      ...ANONYMOUS,
      'POST /api/auth/register': apiError(422, 'validation_error', 'Neplatná data', [
        { field: 'body.email', message: 'value is not a valid email address' },
      ]),
    })
    await openRegister()

    await fillAndSubmit(VALID)

    expect(await screen.findByText('value is not a valid email address')).toBeInTheDocument()
  })

  it('výpadek serveru ukáže jako chybu formuláře', async () => {
    mockFetch({ ...ANONYMOUS, 'POST /api/auth/register': new TypeError('Failed to fetch') })
    await openRegister()

    await fillAndSubmit(VALID)

    expect(await screen.findByRole('alert')).toHaveTextContent('Server je nedostupný')
    expect(screen.getByRole('button', { name: 'Vytvořit účet' })).toBeEnabled()
  })
})

describe('RegisterPage – registrace přes GitHub a Google', () => {
  it('nabídne registraci přes poskytovatele s návratem na moje projekty', async () => {
    mockFetch({
      ...ANONYMOUS,
      '/api/auth/oauth/providers': { status: 200, body: [{ id: 'github', name: 'GitHub' }] },
    })
    await openRegister()

    expect(await screen.findByRole('link', { name: 'Pokračovat přes GitHub' })).toHaveAttribute(
      'href',
      '/api/auth/oauth/github/start?next=%2Fprojects',
    )
  })
})
