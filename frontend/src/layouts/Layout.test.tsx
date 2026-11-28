import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../api/client'
import { THEME_STORAGE_KEY } from '../features/theme/theme'
import { apiError, mockFetch, renderRoute, TEST_USER, tokenResponse } from '../test/utils'
import { REPOSITORY_URL } from './Footer'

const COMMON = {
  '/api/health': { status: 200 },
  '/api/health/db': { status: 200 },
  '/api/projects/mine': { status: 200, body: [] },
}
const ANONYMOUS = { ...COMMON, 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') }
const LOGGED_IN = {
  ...COMMON,
  'POST /api/auth/refresh': tokenResponse(),
  '/api/auth/me': { status: 200, body: TEST_USER },
  'POST /api/auth/logout': { status: 204 },
}

const header = () => screen.getByRole('banner', { name: 'Hlavička webu' })

beforeEach(() => {
  setAccessToken(null)
  document.documentElement.classList.remove('dark')
  localStorage.clear()
})

afterEach(() => {
  vi.unstubAllGlobals()
  document.documentElement.classList.remove('dark')
  localStorage.clear()
})

describe('hlavička', () => {
  it('nepřihlášenému ukáže logo, přihlášení a registraci, ale ne navigaci', async () => {
    mockFetch(ANONYMOUS)
    renderRoute('/')

    expect(await within(header()).findByRole('link', { name: 'Přihlásit se' })).toHaveAttribute(
      'href',
      '/login',
    )
    expect(within(header()).getByRole('link', { name: 'Registrace' })).toHaveAttribute(
      'href',
      '/register',
    )
    expect(within(header()).getByRole('link', { name: 'Dev Env Share' })).toHaveAttribute(
      'href',
      '/',
    )
    expect(screen.queryByRole('navigation', { name: 'Hlavní navigace' })).not.toBeInTheDocument()
  })

  it('přihlášenému ukáže navigaci a jméno', async () => {
    mockFetch(LOGGED_IN)
    renderRoute('/')

    const nav = await screen.findByRole('navigation', { name: 'Hlavní navigace' })
    expect(within(nav).getByRole('link', { name: 'Moje projekty' })).toHaveAttribute(
      'href',
      '/projects',
    )
    expect(within(nav).getByRole('link', { name: 'Přidat projekt' })).toHaveAttribute(
      'href',
      '/projects/new',
    )
    expect(within(header()).getByText('jan')).toBeInTheDocument()
    expect(within(header()).queryByRole('link', { name: 'Přihlásit se' })).not.toBeInTheDocument()
  })

  it('zvýrazní odkaz aktuální stránky', async () => {
    mockFetch(LOGGED_IN)
    renderRoute('/projects')

    const nav = await screen.findByRole('navigation', { name: 'Hlavní navigace' })
    expect(within(nav).getByRole('link', { name: 'Moje projekty' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(within(nav).getByRole('link', { name: 'Přidat projekt' })).not.toHaveAttribute(
      'aria-current',
    )
  })

  it('odhlášení vrátí na úvodní stránku', async () => {
    mockFetch(LOGGED_IN)
    const { router } = renderRoute('/projects')

    await userEvent.click(await within(header()).findByRole('button', { name: 'Odhlásit' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    expect(await within(header()).findByRole('link', { name: 'Přihlásit se' })).toBeInTheDocument()
  })
})

describe('mobilní menu', () => {
  it('se otevře, ukáže odkazy a po kliknutí na odkaz zavře', async () => {
    mockFetch(LOGGED_IN)
    const { router } = renderRoute('/')
    const toggle = await screen.findByRole('button', { name: 'Otevřít menu' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('navigation', { name: 'Mobilní navigace' })).not.toBeInTheDocument()

    await userEvent.click(toggle)

    expect(screen.getByRole('button', { name: 'Zavřít menu' })).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    const mobileNav = await screen.findByRole('navigation', { name: 'Mobilní navigace' })
    await userEvent.click(within(mobileNav).getByRole('link', { name: 'Přidat projekt' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/projects/new'))
    expect(screen.queryByRole('navigation', { name: 'Mobilní navigace' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Otevřít menu' })).toHaveAttribute(
      'aria-controls',
      'mobile-menu',
    )
  })

  it('nepřihlášenému nabídne přihlášení a registraci', async () => {
    mockFetch(ANONYMOUS)
    renderRoute('/')

    await userEvent.click(await screen.findByRole('button', { name: 'Otevřít menu' }))

    const menu = document.getElementById('mobile-menu') as HTMLElement
    expect(within(menu).getByRole('link', { name: 'Přihlásit se' })).toBeInTheDocument()
    expect(within(menu).getByRole('link', { name: 'Registrace' })).toBeInTheDocument()
  })
})

describe('přepínač režimu', () => {
  it('přepne na tmavý režim, uloží volbu a zpět', async () => {
    mockFetch(ANONYMOUS)
    renderRoute('/')

    await userEvent.click(await screen.findByRole('button', { name: 'Zapnout tmavý režim' }))

    expect(document.documentElement).toHaveClass('dark')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('dark')

    await userEvent.click(screen.getByRole('button', { name: 'Zapnout světlý režim' }))

    expect(document.documentElement).not.toHaveClass('dark')
    expect(localStorage.getItem(THEME_STORAGE_KEY)).toBe('light')
  })

  it('převezme režim nastavený při startu', async () => {
    document.documentElement.classList.add('dark')
    mockFetch(ANONYMOUS)

    renderRoute('/')

    expect(await screen.findByRole('button', { name: 'Zapnout světlý režim' })).toBeInTheDocument()
  })

  it('funguje i když localStorage není dostupný', async () => {
    mockFetch(ANONYMOUS)
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('QuotaExceededError')
    })
    renderRoute('/')

    await userEvent.click(await screen.findByRole('button', { name: 'Zapnout tmavý režim' }))

    expect(document.documentElement).toHaveClass('dark')
  })
})

describe('patička a přístupnost', () => {
  it('patička obsahuje odkaz na zdrojový kód', async () => {
    mockFetch(ANONYMOUS)
    renderRoute('/')

    const footer = await screen.findByRole('contentinfo')
    expect(within(footer).getByRole('link', { name: /Zdrojový kód/ })).toHaveAttribute(
      'href',
      REPOSITORY_URL,
    )
  })

  it('odkaz pro přeskočení na obsah', async () => {
    mockFetch(ANONYMOUS)
    renderRoute('/')

    expect(await screen.findByRole('link', { name: 'Přeskočit na obsah' })).toHaveAttribute(
      'href',
      '#obsah',
    )
    expect(document.getElementById('obsah')).toBeInTheDocument()
  })
})

describe('stránka 404', () => {
  it.each(['/neexistuje', '/projekty/abc/def'])('%s ukáže stránku nenalezena', async (path) => {
    mockFetch(ANONYMOUS)
    renderRoute(path)

    expect(await screen.findByRole('heading', { name: 'Stránka nenalezena' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Zpět na úvod' })).toHaveAttribute('href', '/')
    expect(header()).toBeInTheDocument()
  })
})
