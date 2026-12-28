import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../../api/client'
import type { ProjectConfig } from '../../api/config'
import { AI_SUMMARY } from '../../test/ai'
import { makeProject } from '../../test/projects'
import {
  apiError,
  fetchCall,
  mockFetch,
  renderRoute,
  TEST_USER,
  tokenResponse,
  type MockResponse,
} from '../../test/utils'
import { detectSystem } from './runGuide'

// Projekt někoho jiného: spustit ho smí každý, kdo ho vidí.
const PROJECT = makeProject({
  next_sync_at: null,
  ai_summary: AI_SUMMARY,
  status: 'published',
  owner_id: '99999999-9999-9999-9999-999999999999',
})
const DETAIL = `/api/projects/${PROJECT.id}`
const PACKAGE = `${DETAIL}/run-package`
const CONFIG: ProjectConfig = {
  description: 'Knihovna pro příkazovou řádku.',
  files: [{ path: 'docker-compose.yml', content: 'services: {}\n' }],
  is_edited: false,
  analysis_id: null,
  // Konfigurace platí pro jiný commit, než na kterém je projekt teď.
  commit_sha: '9b8a7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b',
  updated_at: '2026-12-20T10:00:30.123456Z',
  can_run: true,
  addresses: [{ service: 'api', url: 'http://localhost:8000' }],
}

const ok = (body: unknown): MockResponse => ({ status: 200, body })

function mockPage(responses: Record<string, MockResponse | MockResponse[]> = {}) {
  return mockFetch({
    'POST /api/auth/refresh': tokenResponse(),
    '/api/auth/me': ok(TEST_USER),
    [DETAIL]: ok(PROJECT),
    [`${DETAIL}/config`]: ok(CONFIG),
    [PACKAGE]: ok({ zip: 'obsah' }),
    ...responses,
  })
}

async function openPanel(responses: Record<string, MockResponse | MockResponse[]> = {}) {
  const user = userEvent.setup()
  const fetchMock = mockPage(responses)
  const view = renderRoute(`/projects/${PROJECT.id}`)
  const element = await screen.findByRole('region', { name: 'Spustit lokálně' })
  const panel = within(element)
  return {
    ...view,
    user,
    fetchMock,
    element,
    panel,
    downloads: () => fetchMock.mock.calls.filter(([input]) => input.toString() === PACKAGE).length,
    clickDownload: () => user.click(panel.getByRole('button', { name: 'Stáhnout balíček' })),
    dialog: () => within(screen.getByRole('alertdialog', { name: 'Spouštíte cizí kód' })),
  }
}

/** Soubory, které aplikace nabídla k uložení. */
let saved: string[]

beforeEach(() => {
  setAccessToken(null)
  localStorage.clear()
  saved = []
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:zip'), revokeObjectURL: vi.fn() }),
  )
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    saved.push(`${this.download} ${this.href}`)
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('RunPanel', () => {
  it('ukáže commit konfigurace, složku a adresu aplikace', async () => {
    const { element, panel } = await openPanel()

    expect(element).toHaveTextContent('z commitu 9b8a7c6')
    expect(element).toHaveTextContent('devshare-fastapi-typer')
    expect(panel.getByRole('link', { name: 'http://localhost:8000' })).toHaveAttribute(
      'href',
      'http://localhost:8000',
    )
  })

  it('u více částí projektu napíše, která adresa je která', async () => {
    const { element } = await openPanel({
      [`${DETAIL}/config`]: ok({
        ...CONFIG,
        addresses: [
          { service: 'web', url: 'http://localhost:3000' },
          { service: 'api', url: 'http://localhost:8000' },
        ],
      }),
    })

    expect(element).toHaveTextContent('web: http://localhost:3000')
    expect(element).toHaveTextContent('api: http://localhost:8000')
  })

  it('projekt bez webové adresy nabídne výpis v terminálu', async () => {
    const { element } = await openPanel({
      [`${DETAIL}/config`]: ok({ ...CONFIG, addresses: [] }),
    })

    expect(element).toHaveTextContent('Projekt nemá webovou adresu')
  })

  it.each([
    ['Mozilla/5.0 (Windows NT 10.0; Win64; x64)', 'windows'],
    ['Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', 'unix'],
    ['Mozilla/5.0 (X11; Linux x86_64)', 'unix'],
  ])('pozná systém: %s', (userAgent, system) => {
    expect(detectSystem(userAgent)).toBe(system)
  })

  it('podle systému změní příkazy a zkopíruje je', async () => {
    const { panel, element, user } = await openPanel()
    expect(panel.getByRole('radio', { name: 'macOS a Linux' })).toBeChecked()
    expect(element).toHaveTextContent('sh start.sh')

    await user.click(panel.getByRole('radio', { name: 'Windows' }))

    expect(element).not.toHaveTextContent('sh start.sh')
    await user.click(panel.getByRole('button', { name: 'Kopírovat příkaz ke spuštění' }))
    expect(await navigator.clipboard.readText()).toBe(
      'powershell -ExecutionPolicy Bypass -File start.ps1',
    )
    await user.click(panel.getByRole('button', { name: 'Kopírovat příkaz k ukončení' }))
    expect(await navigator.clipboard.readText()).toBe(
      'powershell -ExecutionPolicy Bypass -File stop.ps1',
    )
    expect(await screen.findAllByText('Příkaz je zkopírovaný.')).not.toHaveLength(0)
  })

  it('před prvním stažením upozorní na cizí kód', async () => {
    const { clickDownload, dialog, downloads, user, fetchMock, panel } = await openPanel()

    await clickDownload()
    expect(dialog().getByText(/nikdo nekontroluje/)).toHaveTextContent('fastapi/typer')
    await user.click(dialog().getByRole('button', { name: 'Zrušit' }))
    expect(downloads()).toBe(0)

    // Zrušení není souhlas, aplikace se zeptá znovu.
    await clickDownload()
    await user.click(dialog().getByRole('button', { name: 'Rozumím, stáhnout' }))

    await waitFor(() => expect(saved).toEqual(['devshare-fastapi-typer.zip blob:zip']))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    const index = fetchMock.mock.calls.findIndex(([input]) => input.toString() === PACKAGE)
    expect(fetchCall(fetchMock, index).headers.Authorization).toBe('Bearer access-1')
    expect(await screen.findByText(/Balíček se stahuje/)).toBeInTheDocument()
    // Uživatel s klávesnicí pokračuje tam, kde byl.
    expect(panel.getByRole('button', { name: 'Stáhnout balíček' })).toHaveFocus()
  })

  it('podruhé se už neptá, u jiného projektu ano', async () => {
    localStorage.setItem('run-confirmed:jiny-projekt', 'ano')
    const { clickDownload, dialog, user } = await openPanel()

    await clickDownload()
    await user.click(dialog().getByRole('button', { name: 'Rozumím, stáhnout' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    await clickDownload()

    await waitFor(() => expect(saved).toHaveLength(2))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })

  it('stáhne balíček, i když prohlížeč nedovolí nic uložit', async () => {
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('zakázáno')
    })
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('zakázáno')
    })
    const { clickDownload, dialog, user } = await openPanel()

    await clickDownload()
    await user.click(dialog().getByRole('button', { name: 'Rozumím, stáhnout' }))

    await waitFor(() => expect(saved).toHaveLength(1))
  })

  it('chybu ukáže v panelu a stažení jde zopakovat', async () => {
    localStorage.setItem(`run-confirmed:${PROJECT.id}`, 'ano')
    const { clickDownload, panel } = await openPanel({
      [PACKAGE]: [
        apiError(409, 'run_not_available', 'Projekt ještě nemá konfiguraci ke spuštění.'),
        ok({}),
      ],
    })

    await clickDownload()
    expect(await panel.findByRole('alert')).toHaveTextContent('nemá konfiguraci ke spuštění')
    expect(saved).toEqual([])

    await clickDownload()
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(panel.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('po vypršení přihlášení si ho obnoví a balíček stáhne', async () => {
    localStorage.setItem(`run-confirmed:${PROJECT.id}`, 'ano')
    const { clickDownload, downloads } = await openPanel({
      [PACKAGE]: [apiError(401, 'unauthorized'), ok({})],
    })

    await clickDownload()

    await waitFor(() => expect(saved).toHaveLength(1))
    expect(downloads()).toBe(2)
  })

  it('projekt, který neumíme spustit, panel nemá', async () => {
    mockPage({ [`${DETAIL}/config`]: ok({ ...CONFIG, files: [], can_run: false, addresses: [] }) })
    renderRoute(`/projects/${PROJECT.id}`)

    expect(await screen.findByText('Bez souborů ke spuštění')).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Spustit lokálně' })).not.toBeInTheDocument()
  })
})
