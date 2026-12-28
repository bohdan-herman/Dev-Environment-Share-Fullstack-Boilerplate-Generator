import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../../api/client'
import { AI_SUMMARY, makeAiStatus, makeAnalysis } from '../../test/ai'
import { makeProject } from '../../test/projects'
import {
  apiError,
  mockFetch,
  renderRoute,
  TEST_USER,
  tokenResponse,
  type MockResponse,
} from '../../test/utils'
import { POLL_INTERVAL_MS } from './useAnalysis'

const PROJECT = makeProject({ next_sync_at: null })
const ANALYSED = { ...PROJECT, ai_summary: AI_SUMMARY }
const DETAIL = `/api/projects/${PROJECT.id}`
const LIST = `GET ${DETAIL}/analyses`
const START = `POST ${DETAIL}/analyses`
const STATUS = '/api/ai/status'
const PENDING = makeAnalysis({ status: 'pending', started_at: null, finished_at: null })
const RUNNING = makeAnalysis({ status: 'running', finished_at: null })
const DONE = makeAnalysis()
const FAILED = makeAnalysis({
  status: 'failed',
  created_at: '2026-12-21T10:00:00Z',
  error: { code: 'ai_overloaded', message: 'AI je momentálně přetížená.' },
})
const POLL = `${DETAIL}/analyses/${DONE.id}`

const ok = (body: unknown): MockResponse => ({ status: 200, body })
const accepted = (body: unknown): MockResponse => ({ status: 202, body })

/** Otevře detail projektu; bez dalšího nastavení projekt ještě nemá žádnou analýzu. */
async function openPanel(responses: Record<string, MockResponse | MockResponse[]> = {}) {
  const fetchMock = mockFetch({
    'POST /api/auth/refresh': tokenResponse(),
    '/api/auth/me': ok(TEST_USER),
    [DETAIL]: ok(PROJECT),
    [STATUS]: ok(makeAiStatus()),
    [LIST]: ok([]),
    ...responses,
  })
  const view = renderRoute(`/projects/${PROJECT.id}`)
  const panel = await screen.findByRole('region', { name: 'AI analýza' })
  await waitFor(() => expect(panel).not.toHaveTextContent('Načítání stavu analýzy…'))
  return { ...view, fetchMock, panel: within(panel), element: panel }
}

const button = (panel: Awaited<ReturnType<typeof openPanel>>['panel'], name: string) =>
  panel.getByRole('button', { name })

/** Posune čas o daný počet dotazů na stav analýzy. */
async function polls(count = 1) {
  for (let done = 0; done < count; done++) {
    await act(() => vi.advanceTimersByTimeAsync(POLL_INTERVAL_MS))
  }
}

function calls(fetchMock: ReturnType<typeof mockFetch>, method: string, url: string) {
  return fetchMock.mock.calls.filter(
    ([input, init]) => input.toString() === url && (init?.method ?? 'GET') === method,
  ).length
}

beforeEach(() => {
  setAccessToken(null)
  vi.useFakeTimers({ shouldAdvanceTime: true })
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('AiPanel – před analýzou', () => {
  it('nabídne analýzu a ukáže, kolik jich zbývá', async () => {
    const { panel, element } = await openPanel()

    expect(button(panel, 'Analyzovat')).toBeEnabled()
    expect(element).toHaveTextContent('Zbývá analýz: 4 z 5')
    expect(panel.getByRole('status')).toHaveTextContent('AI pozná technologie projektu')
    expect(panel.queryByRole('progressbar')).not.toBeInTheDocument()
  })

  it('během načítání stavu ukáže zástupný obsah bez tlačítka', async () => {
    const respond = mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': ok(TEST_USER),
      [DETAIL]: ok(PROJECT),
      [LIST]: ok([]),
    })
    vi.stubGlobal(
      'fetch',
      vi.fn((input: RequestInfo | URL, init?: RequestInit) =>
        input.toString() === STATUS ? new Promise<Response>(() => {}) : respond(input, init),
      ),
    )
    renderRoute(`/projects/${PROJECT.id}`)

    const panel = await screen.findByRole('region', { name: 'AI analýza' })

    expect(panel).toHaveTextContent('Načítání stavu analýzy…')
    expect(within(panel).queryByRole('button')).not.toBeInTheDocument()
  })

  it('chybu při načítání stavu ukáže a jde to zkusit znovu', async () => {
    const { panel } = await openPanel({
      [STATUS]: [apiError(500, 'internal_error', 'Chyba serveru.'), ok(makeAiStatus())],
    })
    expect(panel.getByRole('alert')).toHaveTextContent('Chyba serveru.')

    fireEvent.click(button(panel, 'Načíst znovu'))

    expect(await panel.findByRole('button', { name: 'Analyzovat' })).toBeEnabled()
    expect(panel.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('bez zapnuté AI na serveru vysvětlí proč a tlačítko nenabídne', async () => {
    const { panel, element } = await openPanel({
      [STATUS]: ok(makeAiStatus(0, { available: false })),
    })

    expect(element).toHaveTextContent('AI analýza není na tomto serveru zapnutá.')
    expect(panel.queryByRole('button')).not.toBeInTheDocument()
    expect(element).not.toHaveTextContent('Zbývá analýz')
  })

  it('prázdný repozitář nejde analyzovat', async () => {
    const { panel, element } = await openPanel({
      [DETAIL]: ok({ ...PROJECT, file_tree: [], key_files: [] }),
    })

    expect(button(panel, 'Analyzovat')).toBeDisabled()
    expect(element).toHaveTextContent('Repozitář je prázdný, není co analyzovat.')
  })

  it('po vyčerpání limitu ukáže, od kdy půjde analyzovat', async () => {
    const { panel, element } = await openPanel({ [STATUS]: ok(makeAiStatus(5)) })

    expect(button(panel, 'Analyzovat')).toBeDisabled()
    expect(element).toHaveTextContent('Zbývá analýz: 0 z 5')
    expect(element).toHaveTextContent(
      'Limit analýz na tento měsíc je vyčerpaný. Další půjde spustit od 1. 1. 2027.',
    )
  })

  it('po mnoha neúspěšných pokusech neslibuje, že se do limitu nepočítají', async () => {
    const quota = { ...makeAiStatus(2).quota, remaining: 0 }
    const { panel, element } = await openPanel({
      [STATUS]: ok({ available: true, quota }),
      [LIST]: ok([FAILED]),
    })

    expect(button(panel, 'Zkusit znovu')).toBeDisabled()
    expect(element).toHaveTextContent('příliš mnoho neúspěšných analýz')
    expect(element).not.toHaveTextContent('se do limitu nepočítá')
  })

  it('u cizího projektu panel není a na analýzy se neptá', async () => {
    const fetchMock = mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': ok(TEST_USER),
      [DETAIL]: ok({ ...ANALYSED, owner_id: '99999999-9999-9999-9999-999999999999' }),
    })
    renderRoute(`/projects/${PROJECT.id}`)

    await screen.findByRole('heading', { name: 'fastapi/typer' })

    expect(screen.queryByRole('region', { name: 'AI analýza' })).not.toBeInTheDocument()
    expect(calls(fetchMock, 'GET', STATUS)).toBe(0)
  })
})

describe('AiPanel – průběh', () => {
  it('spustí analýzu, sleduje ji a po úspěchu načte projekt znovu', async () => {
    const { panel, element, fetchMock } = await openPanel({
      [DETAIL]: [ok(PROJECT), ok(ANALYSED)],
      [START]: accepted(PENDING),
      [POLL]: [ok(PENDING), ok(RUNNING), ok(DONE)],
      [STATUS]: [ok(makeAiStatus(1)), ok(makeAiStatus(2))],
    })

    fireEvent.click(button(panel, 'Analyzovat'))

    expect(await panel.findByRole('progressbar')).toBeInTheDocument()
    expect(panel.getByRole('status')).toHaveTextContent('Analýza čeká')
    expect(button(panel, 'Analyzuji…')).toBeDisabled()
    // Spuštěná analýza se do limitu počítá hned.
    expect(element).toHaveTextContent('Zbývá analýz: 3 z 5')

    await polls(2)
    expect(panel.getByRole('status')).toHaveTextContent('AI prochází repozitář')

    await polls()
    expect(await panel.findByText('Python')).toBeInTheDocument()
    expect(panel.getByRole('status')).toHaveTextContent(/Analýza je hotová · .* · commit 3f2a9c1/)
    expect(panel.queryByRole('progressbar')).not.toBeInTheDocument()
    expect(button(panel, 'Analyzovat znovu')).toBeEnabled()

    // Hotová analýza se dál nesleduje.
    const before = calls(fetchMock, 'GET', POLL)
    expect(before).toBe(3)
    await polls(5)
    expect(calls(fetchMock, 'GET', POLL)).toBe(before)
    expect(calls(fetchMock, 'GET', DETAIL)).toBe(2)
  })

  it('běžící analýzu sleduje i po novém otevření stránky', async () => {
    const { panel } = await openPanel({
      [DETAIL]: [ok(PROJECT), ok(ANALYSED)],
      [LIST]: ok([RUNNING, FAILED]),
      [POLL]: ok(DONE),
    })
    expect(panel.getByRole('progressbar')).toBeInTheDocument()

    await polls()

    expect(await panel.findByRole('button', { name: 'Analyzovat znovu' })).toBeEnabled()
  })

  it('další dotaz na stav nepošle, dokud nepřijde odpověď na předchozí', async () => {
    const { fetchMock } = await openPanel({ [LIST]: ok([RUNNING]) })
    const slow = vi.fn(() => new Promise<Response>(() => {}))
    vi.stubGlobal('fetch', slow)

    await polls(5)

    expect(slow).toHaveBeenCalledTimes(1)
    expect(calls(fetchMock, 'GET', POLL)).toBe(0)
  })

  it('po odchodu ze stránky se přestane ptát', async () => {
    const { fetchMock, unmount } = await openPanel({ [LIST]: ok([RUNNING]), [POLL]: ok(RUNNING) })
    await polls()
    expect(calls(fetchMock, 'GET', POLL)).toBe(1)

    unmount()
    await polls(3)

    expect(calls(fetchMock, 'GET', POLL)).toBe(1)
  })

  it('výpadek spojení ukáže až po několika pokusech a sám se zotaví', async () => {
    const offline = new Error('offline')
    const { panel, element } = await openPanel({
      [LIST]: ok([RUNNING]),
      [POLL]: [offline, offline, offline, ok(RUNNING)],
    })

    await polls(2)
    expect(element).not.toHaveTextContent('Spojení se serverem vypadlo')
    await polls()
    expect(element).toHaveTextContent('Spojení se serverem vypadlo, zkoušíme to dál.')
    expect(panel.getByRole('progressbar')).toBeInTheDocument()

    await polls()
    expect(element).not.toHaveTextContent('Spojení se serverem vypadlo')
  })

  it('projekt smazaný jinde se přestane sledovat', async () => {
    const { panel, fetchMock } = await openPanel({
      [LIST]: ok([RUNNING]),
      [POLL]: apiError(404, 'project_not_found', 'Projekt nebyl nalezen.'),
    })

    await polls(4)

    expect(panel.getByRole('alert')).toHaveTextContent('Projekt nebyl nalezen.')
    expect(calls(fetchMock, 'GET', POLL)).toBe(1)
  })
})

describe('AiPanel – chyby', () => {
  it('neúspěšnou analýzu vysvětlí, vrátí ji do limitu a jde ji zopakovat', async () => {
    const { panel, element } = await openPanel({
      [START]: [accepted(PENDING), accepted(RUNNING)],
      [POLL]: ok(FAILED),
    })
    fireEvent.click(button(panel, 'Analyzovat'))
    await panel.findByRole('progressbar')
    expect(element).toHaveTextContent('Zbývá analýz: 3 z 5')

    await polls()

    const alert = await panel.findByRole('alert')
    expect(alert).toHaveTextContent('Analýza se nepovedla')
    expect(alert).toHaveTextContent(
      'AI je momentálně přetížená. Neúspěšná analýza se do limitu nepočítá.',
    )
    await waitFor(() => expect(element).toHaveTextContent('Zbývá analýz: 4 z 5'))

    fireEvent.click(button(panel, 'Zkusit znovu'))
    expect(await panel.findByRole('progressbar')).toBeInTheDocument()
    expect(panel.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('neúspěch nové analýzy neskryje předchozí výsledek', async () => {
    const { panel } = await openPanel({ [DETAIL]: ok(ANALYSED), [LIST]: ok([FAILED, DONE]) })

    expect(panel.getByRole('status')).toHaveTextContent('Platí předchozí výsledek')
    expect(panel.getByText('Python')).toBeInTheDocument()
    expect(panel.getByRole('alert')).toHaveTextContent('Analýza se nepovedla')
  })

  it('neúspěch starší než výsledek (nová analýza v jiné kartě) už nehlásí', async () => {
    const { panel } = await openPanel({
      [DETAIL]: ok(ANALYSED),
      [LIST]: ok([{ ...FAILED, created_at: '2026-12-19T10:00:00Z' }]),
    })

    expect(panel.getByRole('status')).toHaveTextContent('Analýza je hotová')
    expect(panel.queryByRole('alert')).not.toBeInTheDocument()
    expect(button(panel, 'Analyzovat znovu')).toBeEnabled()
  })

  it('po analýze načítá projekt, dokud se to nepovede', async () => {
    const { panel, fetchMock } = await openPanel({
      [DETAIL]: [ok(PROJECT), new TypeError('Failed to fetch'), ok(ANALYSED)],
      [LIST]: ok([makeAnalysis({ status: 'running' })]),
      [POLL]: ok(DONE),
    })
    await polls()
    expect(calls(fetchMock, 'GET', DETAIL)).toBe(2)
    expect(panel.queryByText('Python')).not.toBeInTheDocument()

    await act(() => vi.advanceTimersByTimeAsync(5_000))
    expect(panel.getByText('Python')).toBeInTheDocument()

    // Data jsou nová – projekt bez automatické aktualizace se dál nenačítá.
    await act(() => vi.advanceTimersByTimeAsync(120_000))
    expect(calls(fetchMock, 'GET', DETAIL)).toBe(3)
  })

  it('odmítnuté spuštění ukáže zprávu serveru a načte skutečný limit', async () => {
    const { panel, element } = await openPanel({
      [START]: apiError(429, 'analysis_limit_reached', 'Vyčerpali jste měsíční limit analýz (5).'),
      [STATUS]: [ok(makeAiStatus(4)), ok(makeAiStatus(5))],
    })

    fireEvent.click(button(panel, 'Analyzovat'))

    expect(await panel.findByRole('alert')).toHaveTextContent(
      'Vyčerpali jste měsíční limit analýz (5).',
    )
    expect(element).toHaveTextContent('Zbývá analýz: 0 z 5')
    expect(button(panel, 'Analyzovat')).toBeDisabled()
  })

  it('analýzu spuštěnou v jiné kartě začne sledovat místo chyby', async () => {
    const { panel } = await openPanel({
      [START]: apiError(409, 'analysis_already_running', 'Analýza tohoto projektu už probíhá.'),
      [LIST]: [ok([]), ok([RUNNING])],
    })

    fireEvent.click(button(panel, 'Analyzovat'))

    expect(await panel.findByRole('progressbar')).toBeInTheDocument()
    expect(panel.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('analýza z jiné karty, která mezitím skončila, načte nový výsledek', async () => {
    const { panel } = await openPanel({
      [DETAIL]: [ok(PROJECT), ok(ANALYSED)],
      [START]: apiError(409, 'analysis_already_running', 'Analýza tohoto projektu už probíhá.'),
      [LIST]: [ok([]), ok([DONE])],
    })

    fireEvent.click(button(panel, 'Analyzovat'))

    expect(await panel.findByText('Python')).toBeInTheDocument()
    expect(panel.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('ztracená odpověď při spuštění nevadí, když analýza na serveru běží', async () => {
    const { panel } = await openPanel({
      [START]: new Error('offline'),
      [LIST]: [ok([]), ok([PENDING])],
      [POLL]: ok(DONE),
    })

    fireEvent.click(button(panel, 'Analyzovat'))

    expect(await panel.findByRole('progressbar')).toBeInTheDocument()
    // Stará chyba se nesmí objevit ani po dokončení.
    await polls()
    expect(panel.getByRole('status')).toHaveTextContent('Analýza je hotová')
    expect(panel.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('výpadek sítě při spuštění ukáže chybu a tlačítko zůstane použitelné', async () => {
    const { panel } = await openPanel({ [START]: new Error('offline') })

    fireEvent.click(button(panel, 'Analyzovat'))

    expect(await panel.findByRole('alert')).toHaveTextContent('Server je nedostupný.')
    expect(button(panel, 'Analyzovat')).toBeEnabled()
  })
})

describe('AiPanel – zastaralá konfigurace', () => {
  const NEW_SHA = '9b8a7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b'
  const NOTICE = 'Konfigurace neodpovídá aktuálnímu kódu'
  const OUTDATED = {
    ...PROJECT,
    commit_sha: NEW_SHA,
    branch: 'dev',
    ai_summary: { ...AI_SUMMARY, is_outdated: true },
  }
  const newer = (is_outdated: boolean) => ({
    ...OUTDATED,
    ai_summary: {
      ...OUTDATED.ai_summary,
      newer_analysis: {
        commit_sha: is_outdated ? 'c'.repeat(40) : NEW_SHA,
        created_at: '2026-12-22T09:00:00Z',
        is_outdated,
      },
    },
  })

  it('u aktuální konfigurace nic nehlásí', async () => {
    const { element } = await openPanel({ [DETAIL]: ok(ANALYSED), [LIST]: ok([DONE]) })

    expect(element).not.toHaveTextContent(NOTICE)
  })

  it('porovná commity, ale novou analýzu sám nespustí', async () => {
    const { panel, element, fetchMock } = await openPanel({
      [DETAIL]: ok(OUTDATED),
      [LIST]: ok([DONE]),
    })
    await polls(3)

    expect(element).toHaveTextContent(NOTICE)
    expect(element).toHaveTextContent(
      'AI naposledy analyzovala commit 3f2a9c1, projekt je teď na commitu 9b8a7c6 ve větvi dev.',
    )
    expect(element).toHaveTextContent('Ručně upravenou konfiguraci sama nepřepíše.')
    expect(button(panel, 'Analyzovat znovu')).toBeEnabled()
    expect(calls(fetchMock, 'POST', `${DETAIL}/analyses`)).toBe(0)
  })

  it('objeví se hned po přepnutí větve a po analýze zmizí', async () => {
    const { panel, element } = await openPanel({
      [DETAIL]: [ok(ANALYSED), ok({ ...OUTDATED, ai_summary: AI_SUMMARY })],
      [LIST]: ok([DONE]),
      [`POST ${DETAIL}/sync`]: ok({ project: OUTDATED, changed: true }),
      [START]: accepted(RUNNING),
      [POLL]: ok(DONE),
    })
    expect(element).not.toHaveTextContent(NOTICE)

    fireEvent.click(screen.getByRole('button', { name: 'Aktualizovat' }))
    await waitFor(() => expect(element).toHaveTextContent(NOTICE))

    fireEvent.click(button(panel, 'Analyzovat znovu'))
    await panel.findByRole('progressbar')
    expect(element).not.toHaveTextContent(NOTICE)
    await polls()
    expect(button(panel, 'Analyzovat znovu')).toBeEnabled()
    expect(element).not.toHaveTextContent(NOTICE)
  })

  it('když novou analýzu nejde spustit, nevyzývá k ní', async () => {
    const { element } = await openPanel({
      [DETAIL]: ok(OUTDATED),
      [LIST]: ok([DONE]),
      [STATUS]: ok(makeAiStatus(5)),
    })

    expect(element).toHaveTextContent(NOTICE)
    expect(element).not.toHaveTextContent('spusťte novou analýzu')
    expect(element).toHaveTextContent('Limit analýz na tento měsíc je vyčerpaný.')
  })

  it('čekající výsledek pro aktuální kód další analýzu nenabízí', async () => {
    const { panel, element } = await openPanel({ [DETAIL]: ok(newer(false)), [LIST]: ok([DONE]) })

    expect(element).not.toHaveTextContent(NOTICE)
    // Stav popisuje poslední analýzu, ne tu, ze které je upravená konfigurace.
    expect(panel.getByRole('status')).toHaveTextContent('commit 9b8a7c6')
  })

  it('i čekající výsledek může být zastaralý', async () => {
    const { element } = await openPanel({ [DETAIL]: ok(newer(true)), [LIST]: ok([DONE]) })

    expect(element).toHaveTextContent('AI naposledy analyzovala commit ccccccc')
  })
})
