import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../../api/client'
import { ErrorBoundary } from '../../components/ErrorBoundary'
import { makeProject } from '../../test/projects'
import { apiError, mockFetch, renderRoute, TEST_USER, tokenResponse } from '../../test/utils'
import { TOAST_DURATION_MS } from './toastContext'
import { ToastProvider } from './ToastProvider'
import { useToast } from './useToast'

function ToastButtons() {
  const { showToast } = useToast()
  return (
    <>
      <button onClick={() => showToast('Uloženo.')}>úspěch</button>
      <button onClick={() => showToast('Nepovedlo se.', 'error')}>chyba</button>
      <button onClick={() => showToast('Informace.', 'info')}>info</button>
    </>
  )
}

function renderToasts() {
  return render(
    <ToastProvider>
      <ToastButtons />
    </ToastProvider>,
  )
}

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('oznámení (toast)', () => {
  it('zobrazí oznámení v oblasti, kterou přečte čtečka', async () => {
    renderToasts()

    await userEvent.click(screen.getByRole('button', { name: 'úspěch' }))

    const region = screen.getByRole('region', { name: 'Oznámení' })
    expect(region).toHaveAttribute('aria-live', 'polite')
    expect(within(region).getByRole('status')).toHaveTextContent('Uloženo.')
  })

  it('chybové oznámení má role="alert"', async () => {
    renderToasts()

    await userEvent.click(screen.getByRole('button', { name: 'chyba' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Nepovedlo se.')
  })

  it('oznámení jde zavřít tlačítkem', async () => {
    renderToasts()
    await userEvent.click(screen.getByRole('button', { name: 'info' }))

    await userEvent.click(screen.getByRole('button', { name: 'Zavřít oznámení' }))

    expect(screen.queryByText('Informace.')).not.toBeInTheDocument()
  })

  it('oznámení samo zmizí po nastavené době', () => {
    vi.useFakeTimers()
    renderToasts()

    act(() => screen.getByRole('button', { name: 'úspěch' }).click())
    expect(screen.getByText('Uloženo.')).toBeInTheDocument()

    act(() => vi.advanceTimersByTime(TOAST_DURATION_MS - 1))
    expect(screen.getByText('Uloženo.')).toBeInTheDocument()
    act(() => vi.advanceTimersByTime(1))
    expect(screen.queryByText('Uloženo.')).not.toBeInTheDocument()
  })

  it('najednou jsou vidět nejvýše tři oznámení', async () => {
    renderToasts()
    const button = screen.getByRole('button', { name: 'úspěch' })

    for (let i = 0; i < 5; i++) await userEvent.click(button)

    expect(screen.getAllByText('Uloženo.')).toHaveLength(3)
  })

  it('useToast mimo ToastProvider vyhodí srozumitelnou chybu', () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})

    expect(() => render(<ToastButtons />)).toThrow('useToast() lze použít jen uvnitř')
  })
})

describe('oznámení po akcích v aplikaci', () => {
  const LOGGED_IN = {
    'POST /api/auth/refresh': tokenResponse(),
    '/api/auth/me': { status: 200, body: TEST_USER },
    '/api/health': { status: 200 },
    '/api/health/db': { status: 200 },
  }

  it('po přidání projektu', async () => {
    const project = makeProject()
    mockFetch({
      ...LOGGED_IN,
      'POST /api/projects': { status: 201, body: project },
      [`/api/projects/${project.id}`]: { status: 200, body: project },
    })
    renderRoute('/projects/new')

    await userEvent.type(
      await screen.findByLabelText('Odkaz na repozitář'),
      'https://github.com/fastapi/typer',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Přidat projekt' }))

    expect(await screen.findByText('Projekt fastapi/typer byl přidán.')).toBeInTheDocument()
  })

  it('po smazání projektu', async () => {
    const project = makeProject()
    mockFetch({
      ...LOGGED_IN,
      [`/api/projects/${project.id}`]: { status: 200, body: project },
      [`DELETE /api/projects/${project.id}`]: { status: 204 },
      '/api/projects/mine': { status: 200, body: [] },
    })
    renderRoute(`/projects/${project.id}`)

    await userEvent.click(await screen.findByRole('button', { name: 'Smazat projekt' }))
    await userEvent.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Smazat' }),
    )

    expect(await screen.findByText('Projekt fastapi/typer byl smazán.')).toBeInTheDocument()
  })

  it('po odhlášení', async () => {
    mockFetch({ ...LOGGED_IN, 'POST /api/auth/logout': { status: 204 } })
    renderRoute('/')

    await userEvent.click(await screen.findByRole('button', { name: 'Odhlásit' }))

    expect(await screen.findByText('Byli jste odhlášeni.')).toBeInTheDocument()
  })

  it('po přihlášení', async () => {
    mockFetch({
      ...LOGGED_IN,
      'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token'),
      'POST /api/auth/login': tokenResponse(),
    })
    renderRoute('/login')

    await userEvent.type(await screen.findByLabelText('E-mail'), 'jan@example.cz')
    await userEvent.type(screen.getByLabelText('Heslo'), 'Heslo123')
    await userEvent.click(screen.getByRole('button', { name: 'Přihlásit se' }))

    expect(await screen.findByText('Přihlášení proběhlo úspěšně.')).toBeInTheDocument()
  })
})

describe('ErrorBoundary', () => {
  function Broken(): never {
    throw new Error('Chyba při vykreslení')
  }

  it('místo pádu aplikace ukáže srozumitelnou hlášku', () => {
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {})

    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    )

    expect(screen.getByRole('heading', { name: 'Něco se pokazilo' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Načíst znovu' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Zpět na úvod' })).toHaveAttribute('href', '/')
    expect(screen.queryByText('Chyba při vykreslení')).not.toBeInTheDocument()
    expect(consoleError).toHaveBeenCalled()
  })

  it('bez chyby vykreslí obsah', () => {
    render(
      <ErrorBoundary>
        <p>Obsah stránky</p>
      </ErrorBoundary>,
    )

    expect(screen.getByText('Obsah stránky')).toBeInTheDocument()
  })

  it('tlačítko Načíst znovu obnoví stránku', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    const reload = vi.fn()
    vi.stubGlobal('location', { ...window.location, reload })
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Načíst znovu' }))

    expect(reload).toHaveBeenCalledOnce()
  })
})
