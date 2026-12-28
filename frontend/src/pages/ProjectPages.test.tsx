import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../api/client'
import { makeAiStatus } from '../test/ai'
import { makeMyProject, makeProject } from '../test/projects'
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
const MY_PROJECT = makeMyProject('ready')
const LOGGED_IN = {
  'POST /api/auth/refresh': tokenResponse(),
  '/api/auth/me': { status: 200, body: TEST_USER },
}

// Detail vlastního projektu načítá i stav AI analýzy (vlastní testy má AiPanel.test.tsx).
const AI_PANEL = {
  '/api/ai/status': { status: 200, body: makeAiStatus() },
  [`/api/projects/${PROJECT.id}/analyses`]: { status: 200, body: [] },
}

function mockApi(responses: Record<string, MockResponse | MockResponse[]>) {
  return mockFetch({ ...LOGGED_IN, ...AI_PANEL, ...responses })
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
    const other = makeMyProject('none', {
      id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
      full_name: 'octocat/Hello-World',
      description: null,
      primary_language: null,
      license_spdx: null,
      stars: 4073,
    })
    mockApi({ '/api/projects/mine': { status: 200, body: [MY_PROJECT, other] } })

    renderRoute('/projects')

    const list = await screen.findByRole('list', { name: 'Seznam projektů' })
    const cards = within(list).getAllByRole('listitem')
    expect(cards).toHaveLength(2)
    expect(cards[0]).toHaveTextContent('fastapi/typer')
    expect(cards[0]).toHaveTextContent('Python')
    expect(cards[0]).toHaveTextContent('MIT')
    expect(cards[0]).toHaveTextContent(/★ 20\s511/)
    expect(cards[0]).toHaveTextContent('Připraveno ke spuštění')
    expect(cards[1]).toHaveTextContent('licence neuvedena')
    expect(cards[1]).toHaveTextContent('Bez AI analýzy')
    expect(within(cards[0]).getByRole('link')).toHaveAttribute('href', `/projects/${PROJECT.id}`)
  })

  it('dokud analýza běží, stav na kartě se sám obnovuje', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const fetchMock = mockApi({
        '/api/projects/mine': [
          { status: 200, body: [makeMyProject('running')] },
          new TypeError('Failed to fetch'),
          { status: 200, body: [MY_PROJECT] },
        ],
      })
      const loads = () =>
        fetchMock.mock.calls.filter(([input]) => input.toString() === '/api/projects/mine').length
      renderRoute('/projects')
      expect(await screen.findByText('AI analýza probíhá…')).toBeInTheDocument()

      // Výpadek sítě seznam neschová, zkusí se to znovu.
      await act(() => vi.advanceTimersByTimeAsync(5_000))
      expect(loads()).toBe(2)
      expect(screen.getByText('AI analýza probíhá…')).toBeInTheDocument()

      await act(() => vi.advanceTimersByTimeAsync(5_000))
      expect(screen.getByText('Připraveno ke spuštění')).toBeInTheDocument()

      // Hotovo – dál se už server nezatěžuje.
      await act(() => vi.advanceTimersByTimeAsync(30_000))
      expect(loads()).toBe(3)
    } finally {
      vi.useRealTimers()
    }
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
      '/api/projects/mine': [new TypeError('Failed to fetch'), { status: 200, body: [MY_PROJECT] }],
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

// --- Verze kódu: větev, commit a aktualizace ------------------------------------------

describe('ProjectDetailPage – verze kódu', () => {
  const DETAIL = `/api/projects/${PROJECT.id}`
  const SYNC = `POST /api/projects/${PROJECT.id}/sync`
  const NEW_SHA = '9b8a7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b'

  async function openVersion() {
    renderRoute(`/projects/${PROJECT.id}`)
    return screen.findByRole('region', { name: 'Verze kódu' })
  }

  it('ukáže sledovanou větev a poslední commit s odkazem na GitHub', async () => {
    mockApi({ [DETAIL]: { status: 200, body: PROJECT } })

    const version = await openVersion()

    expect(version).toHaveTextContent('master')
    expect(version).toHaveTextContent('výchozí')
    expect(
      within(version).getByRole('link', { name: 'Commit 3f2a9c1 na GitHubu' }),
    ).toHaveAttribute('href', PROJECT.commit_url)
    expect(version).toHaveTextContent('Oprava nápovědy příkazů')
    expect(version).toHaveTextContent('Sebastián Ramírez')
    expect(version).toHaveTextContent(/Zkontrolováno/)
  })

  it('projekt bez známého commitu vyzve k aktualizaci', async () => {
    mockApi({ [DETAIL]: { status: 200, body: { ...PROJECT, commit_sha: null, commit_url: null } } })

    const version = await openVersion()

    expect(version).toHaveTextContent('Commit zatím není známý')
  })

  it('aktualizace bez nového commitu oznámí, že je projekt aktuální', async () => {
    const fetchMock = mockApi({
      [DETAIL]: { status: 200, body: PROJECT },
      [SYNC]: { status: 200, body: { project: PROJECT, changed: false } },
    })
    const version = await openVersion()

    await userEvent.click(within(version).getByRole('button', { name: 'Aktualizovat' }))

    expect(await screen.findByText('Projekt je aktuální.')).toBeInTheDocument()
    const index = fetchMock.mock.calls.findIndex(([url]) => url === `${DETAIL}/sync`)
    expect(fetchCall(fetchMock, index).body).toEqual({})
  })

  it('aktualizace s novým commitem ukáže novou verzi', async () => {
    const updated = { ...PROJECT, commit_sha: NEW_SHA, commit_message: 'Nová funkce' }
    mockApi({
      [DETAIL]: { status: 200, body: PROJECT },
      [SYNC]: { status: 200, body: { project: updated, changed: true } },
    })
    const version = await openVersion()

    await userEvent.click(within(version).getByRole('button', { name: 'Aktualizovat' }))

    expect(await screen.findByText('Načtena nová verze – commit 9b8a7c6.')).toBeInTheDocument()
    expect(version).toHaveTextContent('Nová funkce')
  })

  it('přepne sledovanou větev', async () => {
    const switched = { ...PROJECT, branch: 'dev', commit_sha: NEW_SHA }
    const fetchMock = mockApi({
      [DETAIL]: { status: 200, body: PROJECT },
      [`${DETAIL}/branches`]: {
        status: 200,
        body: [
          { name: 'master', sha: PROJECT.commit_sha, is_default: true, is_current: true },
          { name: 'dev', sha: NEW_SHA, is_default: false, is_current: false },
        ],
      },
      [SYNC]: { status: 200, body: { project: switched, changed: true } },
    })
    const user = userEvent.setup()
    const version = await openVersion()

    await user.click(within(version).getByRole('button', { name: 'Změnit větev' }))
    const list = await within(version).findByRole('listbox', { name: 'Větve' })
    expect(within(list).getByRole('option', { name: /master/ })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    await user.click(within(list).getByRole('option', { name: /dev/ }))

    expect(await screen.findByText('Projekt teď sleduje větev dev.')).toBeInTheDocument()
    const index = fetchMock.mock.calls.findIndex(([url]) => url === `${DETAIL}/sync`)
    expect(fetchCall(fetchMock, index).body).toEqual({ branch: 'dev' })
    expect(within(version).queryByRole('listbox')).not.toBeInTheDocument()
    expect(version).not.toHaveTextContent('výchozí')
  })

  it('chybu GitHubu při aktualizaci ukáže v kartě', async () => {
    mockApi({
      [DETAIL]: { status: 200, body: PROJECT },
      [SYNC]: apiError(503, 'github_rate_limited', 'GitHub dočasně omezil počet požadavků.'),
    })
    const version = await openVersion()

    await userEvent.click(within(version).getByRole('button', { name: 'Aktualizovat' }))

    expect(await within(version).findByRole('alert')).toHaveTextContent('GitHub dočasně omezil')
  })

  it('seznam větví se zavře klávesou Escape bez přepnutí', async () => {
    const fetchMock = mockApi({
      [DETAIL]: { status: 200, body: PROJECT },
      [`${DETAIL}/branches`]: {
        status: 200,
        body: [{ name: 'master', sha: PROJECT.commit_sha, is_default: true, is_current: true }],
      },
    })
    const user = userEvent.setup()
    const version = await openVersion()

    await user.click(within(version).getByRole('button', { name: 'Změnit větev' }))
    await within(version).findByRole('listbox', { name: 'Větve' })
    await user.keyboard('{Escape}')

    expect(within(version).queryByRole('listbox')).not.toBeInTheDocument()
    expect(fetchMock.mock.calls.some(([url]) => url === `${DETAIL}/sync`)).toBe(false)
  })

  it('cizí zveřejněný projekt nejde aktualizovat ani přepnout', async () => {
    const other = {
      ...PROJECT,
      owner_id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
      status: 'published',
    }
    mockApi({ [DETAIL]: { status: 200, body: other } })

    const version = await openVersion()

    expect(within(version).queryByRole('button', { name: 'Aktualizovat' })).not.toBeInTheDocument()
    expect(within(version).queryByRole('button', { name: 'Změnit větev' })).not.toBeInTheDocument()
  })
})

// --- Limit projektů -------------------------------------------------------------------

describe('limit projektů na účet', () => {
  const quota = (used: number, limit = 20) => ({
    status: 200,
    body: { used, limit, remaining: Math.max(limit - used, 0) },
  })

  it('seznam ukáže počet projektů z limitu', async () => {
    mockApi({
      '/api/projects/mine': { status: 200, body: [MY_PROJECT] },
      '/api/projects/quota': quota(3),
    })

    renderRoute('/projects')

    expect(await screen.findByText('Projekty: 3 z 20')).toBeInTheDocument()
    expect(screen.getByRole('meter', { name: 'Využití limitu projektů' })).toHaveAttribute(
      'aria-valuenow',
      '3',
    )
    expect(screen.getByRole('link', { name: '+ Přidat projekt' })).toBeInTheDocument()
  })

  it('při plném limitu seznam nenabídne přidání', async () => {
    mockApi({
      '/api/projects/mine': { status: 200, body: [MY_PROJECT] },
      '/api/projects/quota': quota(20),
    })

    renderRoute('/projects')

    expect(await screen.findByText(/Máte maximum 20 projektů/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: '+ Přidat projekt' })).not.toBeInTheDocument()
  })

  it('při plném limitu formulář vysvětlí proč a nejde odeslat', async () => {
    mockApi({ '/api/projects/quota': quota(20) })

    renderRoute('/projects/new')

    expect(await screen.findByText('Dosáhli jste limitu projektů')).toBeInTheDocument()
    expect(screen.getByLabelText('Odkaz na repozitář')).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Přidat projekt' })).toBeDisabled()
  })

  it('odmítnutí serverem kvůli limitu ukáže jeho zprávu', async () => {
    mockApi({
      '/api/projects/quota': quota(19),
      'POST /api/projects': apiError(
        403,
        'project_limit_reached',
        'Můžete mít nejvýše 20 projektů. Smažte některý, chcete-li přidat další.',
        { limit: 20 },
      ),
    })
    const user = userEvent.setup()
    renderRoute('/projects/new')

    await user.type(await screen.findByLabelText('Odkaz na repozitář'), 'https://github.com/a/b')
    await user.click(screen.getByRole('button', { name: 'Přidat projekt' }))

    expect(await screen.findByText(/Můžete mít nejvýše 20 projektů/)).toBeInTheDocument()
  })
})

describe('ProjectDetailPage – automatická aktualizace', () => {
  const DETAIL = `/api/projects/${PROJECT.id}`

  it('ukáže, kdy proběhne další automatická kontrola', async () => {
    const future = new Date(Date.now() + 3 * 3600 * 1000).toISOString()
    mockApi({ [DETAIL]: { status: 200, body: { ...PROJECT, next_sync_at: future } } })

    renderRoute(`/projects/${PROJECT.id}`)

    const version = await screen.findByRole('region', { name: 'Verze kódu' })
    expect(version).toHaveTextContent('Další automatická kontrola')
  })

  it('bez plánovače na serveru informaci o další kontrole nezobrazí', async () => {
    mockApi({ [DETAIL]: { status: 200, body: { ...PROJECT, next_sync_at: null } } })

    renderRoute(`/projects/${PROJECT.id}`)

    const version = await screen.findByRole('region', { name: 'Verze kódu' })
    expect(version).not.toHaveTextContent('automatická kontrola')
  })

  it('ukáže chybu poslední automatické aktualizace', async () => {
    mockApi({
      [DETAIL]: {
        status: 200,
        body: { ...PROJECT, sync_error: 'Repozitář neexistuje nebo není veřejný.' },
      },
    })

    renderRoute(`/projects/${PROJECT.id}`)

    const version = await screen.findByRole('region', { name: 'Verze kódu' })
    expect(within(version).getByRole('alert')).toHaveTextContent(
      'Automatická aktualizace selhalaRepozitář neexistuje nebo není veřejný.',
    )
  })
})

// --- Výběr z vlastních repozitářů ----------------------------------------------------

describe('NewProjectPage – vlastní repozitáře z GitHubu', () => {
  const STATUS = (connected: boolean) => ({
    status: 200,
    body: { connected, login: connected ? 'octocat' : null, connected_at: null, rate_limit: null },
  })
  const REPOS = {
    status: 200,
    body: [
      {
        full_name: 'octocat/todo-api',
        html_url: 'https://github.com/octocat/todo-api',
        description: 'REST API pro úkoly',
        language: 'Python',
        stars: 12,
        updated_at: null,
        fork: false,
        already_added: false,
      },
      {
        full_name: 'octocat/portfolio',
        html_url: 'https://github.com/octocat/portfolio',
        description: 'Osobní web',
        language: 'TypeScript',
        stars: 4,
        updated_at: null,
        fork: false,
        already_added: true,
      },
    ],
  }

  it('bez připojení nabídne připojení GitHubu', async () => {
    mockApi({ '/api/github/status': STATUS(false) })
    renderRoute('/projects/new')

    expect(await screen.findByRole('link', { name: 'Připojte GitHub' })).toHaveAttribute(
      'href',
      '/account',
    )
  })

  it('s připojením vypíše repozitáře, jde v nich hledat a přidat je', async () => {
    const created = makeProject({ id: 'novy', full_name: 'octocat/todo-api' })
    const fetchMock = mockApi({
      '/api/github/status': STATUS(true),
      '/api/github/repos': REPOS,
      'POST /api/projects': { status: 201, body: created },
      '/api/projects/novy': { status: 200, body: created },
    })
    const user = userEvent.setup()
    const { router } = renderRoute('/projects/new')

    const picker = await screen.findByRole('region', { name: 'Vaše repozitáře na GitHubu' })
    expect(await within(picker).findByText('octocat/todo-api')).toBeInTheDocument()
    expect(within(picker).getByText('Přidáno')).toBeInTheDocument()

    await user.type(within(picker).getByLabelText('Hledat ve vašich repozitářích'), 'web')
    expect(within(picker).queryByText('octocat/todo-api')).not.toBeInTheDocument()
    await user.clear(within(picker).getByLabelText('Hledat ve vašich repozitářích'))

    await user.click(within(picker).getByRole('button', { name: 'Přidat octocat/todo-api' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/projects/novy'))
    const index = fetchMock.mock.calls.findIndex(
      ([url, init]) => url === '/api/projects' && init?.method === 'POST',
    )
    expect(fetchCall(fetchMock, index).body).toEqual({
      repo_url: 'https://github.com/octocat/todo-api',
    })
  })
})
