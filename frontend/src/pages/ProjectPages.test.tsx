import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../api/client'
import { makeProject } from '../test/projects'
import {
  apiError,
  fetchCall,
  mockFetch,
  renderRoute,
  TEST_USER,
  tokenResponse,
  type MockResponse,
} from '../test/utils'

const PROJECT = makeProject()
const LOGGED_IN = {
  'POST /api/auth/refresh': tokenResponse(),
  '/api/auth/me': { status: 200, body: TEST_USER },
}

function mockApi(responses: Record<string, MockResponse | MockResponse[]>) {
  return mockFetch({ ...LOGGED_IN, ...responses })
}

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

// --- Přístup ----------------------------------------------------------------------

describe('stránky projektů jsou jen pro přihlášené', () => {
  it.each(['/projects', '/projects/new', `/projects/${PROJECT.id}`])(
    '%s přesměruje nepřihlášeného na přihlášení',
    async (path) => {
      mockFetch({ 'POST /api/auth/refresh': apiError(401, 'invalid_refresh_token') })

      const { router } = renderRoute(path)

      await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    },
  )
})

// --- Přidat projekt -----------------------------------------------------------------

describe('NewProjectPage', () => {
  async function submit(url: string) {
    const user = userEvent.setup()
    const input = await screen.findByLabelText('Odkaz na repozitář')
    if (url) await user.type(input, url)
    await user.click(screen.getByRole('button', { name: 'Přidat projekt' }))
  }

  it('prázdný a neplatný odkaz odmítne bez volání serveru', async () => {
    const fetchMock = mockApi({})
    renderRoute('/projects/new')

    await submit('')
    expect(screen.getByText('Vložte odkaz na repozitář.')).toBeInTheDocument()

    await submit('https://gitlab.com/a/b')
    expect(screen.getByText(/Vložte odkaz na repozitář na GitHubu/)).toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => url === '/api/projects')).toBe(false)
  })

  it('úspěšně přidá projekt a otevře jeho detail', async () => {
    const fetchMock = mockApi({
      'POST /api/projects': { status: 201, body: PROJECT },
      [`/api/projects/${PROJECT.id}`]: { status: 200, body: PROJECT },
    })
    const { router } = renderRoute('/projects/new')

    await submit('  github.com/fastapi/typer  ')

    await waitFor(() => expect(router.state.location.pathname).toBe(`/projects/${PROJECT.id}`))
    expect(await screen.findByRole('heading', { name: 'fastapi/typer' })).toBeInTheDocument()
    const index = fetchMock.mock.calls.findIndex(([url]) => url === '/api/projects')
    expect(fetchCall(fetchMock, index).body).toEqual({ repo_url: 'github.com/fastapi/typer' })
  })

  it('během načítání z GitHubu zablokuje formulář', async () => {
    mockApi({})
    renderRoute('/projects/new')
    await screen.findByLabelText('Odkaz na repozitář')
    const pending = vi.fn(() => new Promise<Response>(() => {}))
    vi.stubGlobal('fetch', pending)

    await submit('https://github.com/fastapi/typer')

    expect(screen.getByRole('button', { name: 'Načítám repozitář z GitHubu…' })).toBeDisabled()
    expect(screen.getByLabelText('Odkaz na repozitář')).toBeDisabled()
  })

  it('duplicitu ukáže u pole s odkazem na existující projekt', async () => {
    mockApi({
      'POST /api/projects': apiError(409, 'project_exists', 'Tento repozitář už máte přidaný.', {
        field: 'repo_url',
        project_id: PROJECT.id,
      }),
    })
    renderRoute('/projects/new')

    await submit('https://github.com/fastapi/typer')

    expect(await screen.findByText('Tento repozitář už máte přidaný.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Zobrazit existující projekt/ })).toHaveAttribute(
      'href',
      `/projects/${PROJECT.id}`,
    )
  })

  it('validační chybu serveru ukáže u pole', async () => {
    mockApi({
      'POST /api/projects': apiError(422, 'validation_error', 'Neplatná data', [
        { field: 'body.repo_url', message: 'Neplatný vlastník repozitáře.' },
      ]),
    })
    renderRoute('/projects/new')

    await submit('https://github.com/-x/y')

    expect(await screen.findByText('Neplatný vlastník repozitáře.')).toBeInTheDocument()
  })

  it.each([
    [404, 'repository_not_found', 'Repozitář neexistuje nebo není veřejný.'],
    [503, 'github_rate_limited', 'GitHub dočasně omezil počet požadavků.'],
    [502, 'github_unavailable', 'GitHub je momentálně nedostupný.'],
  ])('chybu %i ukáže jako hlášku formuláře', async (status, code, message) => {
    mockApi({ 'POST /api/projects': apiError(status, code, message) })
    renderRoute('/projects/new')

    await submit('https://github.com/fastapi/typer')

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(screen.getByRole('button', { name: 'Přidat projekt' })).toBeEnabled()
  })
})

// --- Moje projekty ------------------------------------------------------------------

describe('MyProjectsPage', () => {
  it('zobrazí karty projektů s jazykem, licencí a hvězdami', async () => {
    const other = makeProject({
      id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
      full_name: 'octocat/Hello-World',
      description: null,
      primary_language: null,
      license_spdx: null,
      stars: 4073,
    })
    mockApi({ '/api/projects/mine': { status: 200, body: [PROJECT, other] } })

    renderRoute('/projects')

    const list = await screen.findByRole('list', { name: 'Seznam projektů' })
    const cards = within(list).getAllByRole('listitem')
    expect(cards).toHaveLength(2)
    expect(cards[0]).toHaveTextContent('fastapi/typer')
    expect(cards[0]).toHaveTextContent('Python')
    expect(cards[0]).toHaveTextContent('MIT')
    expect(cards[0]).toHaveTextContent(/★ 20\s511/)
    expect(cards[1]).toHaveTextContent('licence neuvedena')
    expect(within(cards[0]).getByRole('link')).toHaveAttribute('href', `/projects/${PROJECT.id}`)
  })

  it('bez projektů ukáže prázdný stav s odkazem na přidání', async () => {
    mockApi({ '/api/projects/mine': { status: 200, body: [] } })

    renderRoute('/projects')

    expect(await screen.findByText(/Zatím nemáte žádný projekt/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Přidat první projekt' })).toHaveAttribute(
      'href',
      '/projects/new',
    )
  })

  it('během načítání ukáže stav načítání', async () => {
    const respond = mockApi({})
    // Přihlášení odpoví hned, seznam projektů se nenačte nikdy.
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) =>
        input.toString() === '/api/projects/mine'
          ? new Promise<Response>(() => {})
          : respond(input, init),
      ),
    )

    renderRoute('/projects')

    const loading = await screen.findByText('Načítání projektů…')
    expect(loading.closest('[role="status"]')).not.toBeNull()
  })

  it('po chybě jde načtení zopakovat', async () => {
    mockApi({
      '/api/projects/mine': [new TypeError('Failed to fetch'), { status: 200, body: [PROJECT] }],
    })
    renderRoute('/projects')

    await userEvent.click(await screen.findByRole('button', { name: 'Zkusit znovu' }))

    expect(await screen.findByRole('link', { name: 'fastapi/typer' })).toBeInTheDocument()
    expect(screen.getByText('Počet projektů: 1')).toBeInTheDocument()
  })

  it('chybu serveru ukáže jako hlášku', async () => {
    mockApi({ '/api/projects/mine': new TypeError('Failed to fetch') })

    renderRoute('/projects')

    expect(await screen.findByRole('alert')).toHaveTextContent('Server je nedostupný')
  })
})

// --- Detail projektu ----------------------------------------------------------------

describe('ProjectDetailPage', () => {
  it('zobrazí metadata, klíčové soubory a strukturu', async () => {
    mockApi({ [`/api/projects/${PROJECT.id}`]: { status: 200, body: PROJECT } })

    renderRoute(`/projects/${PROJECT.id}`)

    expect(await screen.findByRole('heading', { name: 'fastapi/typer' })).toBeInTheDocument()
    expect(screen.getByText('Typer, build great CLIs.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Otevřít na GitHubu/ })).toHaveAttribute(
      'href',
      'https://github.com/fastapi/typer',
    )
    const facts = screen.getByRole('region', { name: 'Údaje o repozitáři' })
    expect(facts).toHaveTextContent('MIT')
    expect(facts).toHaveTextContent('master')
    expect(screen.getAllByText('README.md').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('oříznuto')).toBeInTheDocument()
    expect(screen.getByText('příliš velký')).toBeInTheDocument()
    expect(screen.getByText('2 souborů, 1 složek')).toBeInTheDocument()
  })

  it('během načítání detailu ukáže zástupný obsah', async () => {
    const respond = mockApi({})
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) =>
        input.toString() === `/api/projects/${PROJECT.id}`
          ? new Promise<Response>(() => {})
          : respond(input, init),
      ),
    )

    renderRoute(`/projects/${PROJECT.id}`)

    expect(await screen.findByText('Načítání projektu…')).toBeInTheDocument()
  })

  it('velký repozitář upozorní na neúplnou strukturu a strom jde rozbalit', async () => {
    mockApi({
      [`/api/projects/${PROJECT.id}`]: { status: 200, body: makeProject({ tree_truncated: true }) },
    })
    renderRoute(`/projects/${PROJECT.id}`)

    expect(await screen.findByText(/uložena je jen část struktury/)).toBeInTheDocument()
    const tree = screen.getByRole('list', { name: 'Struktura repozitáře' })
    await userEvent.click(within(tree).getByText('typer/'))
    // Sekce se objevuje animací (prolnutí), proto se na viditelnost čeká.
    await waitFor(() => expect(within(tree).getByText('main.py')).toBeVisible())
  })

  it('projekt bez licence a jazyka ukáže "neuvedena"', async () => {
    const project = makeProject({ license_spdx: null, primary_language: null, key_files: [] })
    mockApi({ [`/api/projects/${PROJECT.id}`]: { status: 200, body: project } })

    renderRoute(`/projects/${PROJECT.id}`)

    expect(await screen.findByText('licence neuvedena')).toBeInTheDocument()
    expect(screen.getByText('neuveden')).toBeInTheDocument()
    expect(screen.getByText(/nenašli žádné klíčové soubory/)).toBeInTheDocument()
  })

  it('neexistující projekt ukáže srozumitelnou hlášku', async () => {
    mockApi({ [`/api/projects/${PROJECT.id}`]: apiError(404, 'project_not_found') })

    renderRoute(`/projects/${PROJECT.id}`)

    expect(
      await screen.findByRole('heading', { name: 'Projekt nebyl nalezen' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Zpět na moje projekty' })).toHaveAttribute(
      'href',
      '/projects',
    )
  })

  it('cizí projekt nenabízí smazání', async () => {
    const foreign = makeProject({ owner_id: '99999999-9999-9999-9999-999999999999' })
    mockApi({ [`/api/projects/${PROJECT.id}`]: { status: 200, body: foreign } })

    renderRoute(`/projects/${PROJECT.id}`)

    await screen.findByRole('heading', { name: 'fastapi/typer' })
    expect(screen.queryByRole('button', { name: 'Smazat projekt' })).not.toBeInTheDocument()
  })

  it('smaže projekt až po potvrzení v dialogu a vrátí se na seznam', async () => {
    const fetchMock = mockApi({
      [`/api/projects/${PROJECT.id}`]: { status: 200, body: PROJECT },
      [`DELETE /api/projects/${PROJECT.id}`]: { status: 204 },
      '/api/projects/mine': { status: 200, body: [] },
    })
    const { router } = renderRoute(`/projects/${PROJECT.id}`)
    const deleted = () =>
      fetchMock.mock.calls.some(
        ([, init]) => (init as RequestInit | undefined)?.method === 'DELETE',
      )

    // Zrušení v dialogu nic nesmaže.
    await userEvent.click(await screen.findByRole('button', { name: 'Smazat projekt' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Smazat projekt?' })
    expect(dialog).toHaveTextContent('fastapi/typer')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Zrušit' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(deleted()).toBe(false)

    // Potvrzení smaže a vrátí na seznam.
    await userEvent.click(screen.getByRole('button', { name: 'Smazat projekt' }))
    await userEvent.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Smazat' }),
    )

    await waitFor(() => expect(router.state.location.pathname).toBe('/projects'))
    expect(deleted()).toBe(true)
  })

  it('chybu při mazání ukáže a projekt nechá zobrazený', async () => {
    mockApi({
      [`/api/projects/${PROJECT.id}`]: { status: 200, body: PROJECT },
      [`DELETE /api/projects/${PROJECT.id}`]: apiError(
        403,
        'not_project_owner',
        'Smazat projekt může jen jeho autor.',
      ),
    })
    renderRoute(`/projects/${PROJECT.id}`)

    await userEvent.click(await screen.findByRole('button', { name: 'Smazat projekt' }))
    await userEvent.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Smazat' }),
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Smazat projekt může jen jeho autor.',
    )
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'fastapi/typer' })).toBeInTheDocument()
  })
})
