import { screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../api/client'
import { apiError, mockFetch, renderRoute, TEST_USER, tokenResponse } from '../test/utils'

const HEALTH = { '/api/health': { status: 200 }, '/api/health/db': { status: 200 } }

const main = () => screen.getByRole('main')

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('úvodní stránka', () => {
  it('nepřihlášenému nabídne registraci a přihlášení', async () => {
    mockFetch({ ...HEALTH, 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })
    renderRoute('/')

    expect(await within(main()).findByRole('link', { name: 'Začít zdarma' })).toHaveAttribute(
      'href',
      '/register',
    )
    expect(within(main()).getByRole('link', { name: 'Mám účet' })).toHaveAttribute('href', '/login')
  })

  it('přihlášenému nabídne přidání projektu a jeho projekty', async () => {
    mockFetch({
      ...HEALTH,
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': { status: 200, body: TEST_USER },
    })
    renderRoute('/')

    expect(await within(main()).findByRole('link', { name: 'Přidat projekt' })).toHaveAttribute(
      'href',
      '/projects/new',
    )
    expect(within(main()).getByRole('link', { name: 'Moje projekty' })).toHaveAttribute(
      'href',
      '/projects',
    )
    expect(within(main()).queryByRole('link', { name: 'Začít zdarma' })).not.toBeInTheDocument()
  })

  it('popíše tři kroky a označí ty, které se připravují', async () => {
    mockFetch({ ...HEALTH, 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })
    renderRoute('/')

    const section = await screen.findByRole('region', { name: 'Jak to funguje' })
    const steps = within(section).getAllByRole('listitem')
    expect(steps).toHaveLength(3)
    expect(steps[0]).toHaveTextContent('Vložte odkaz')
    expect(steps[0]).not.toHaveTextContent('Připravujeme')
    expect(steps[1]).toHaveTextContent('Připravujeme')
    expect(steps[2]).toHaveTextContent('Připravujeme')
  })

  it('zobrazí stav služeb', async () => {
    mockFetch({ ...HEALTH, 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })
    renderRoute('/')

    expect(await screen.findByRole('region', { name: 'Stav služeb' })).toBeInTheDocument()
  })
})

describe('přihlášení a registrace v novém vzhledu', () => {
  it.each([
    ['/login', 'Přihlášení', 'Zaregistrujte se', '/register'],
    ['/register', 'Registrace', 'Přihlaste se', '/login'],
  ])(
    '%s má nadpis, kartu s formulářem a odkaz na druhou stránku',
    async (path, title, link, href) => {
      mockFetch({ 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })
      renderRoute(path)

      expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument()
      expect(within(main()).getByRole('link', { name: link })).toHaveAttribute('href', href)
      expect(
        within(main()).getByRole('button', { name: /Přihlásit se|Vytvořit účet/ }),
      ).toHaveClass('w-full')
    },
  )
})
