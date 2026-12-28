import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setAccessToken } from '../../api/client'
import type { ProjectConfig } from '../../api/config'
import { AI_SUMMARY, makeAiStatus, makeAnalysis } from '../../test/ai'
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

const PROJECT = makeProject({ next_sync_at: null, ai_summary: AI_SUMMARY })
const DETAIL = `/api/projects/${PROJECT.id}`
const CONFIG_URL = `${DETAIL}/config`
const ANALYSIS = makeAnalysis()
const CONFIG: ProjectConfig = {
  description: 'Knihovna pro příkazovou řádku.\n\nJe pro vývojáře v Pythonu.',
  files: [
    { path: 'docker-compose.yml', content: 'services:\n  api:\n    build: .\n' },
    { path: 'Dockerfile', content: 'FROM python:3.12-slim\n' },
    { path: '.env.example', content: 'PORT=8000\n' },
  ],
  is_edited: false,
  analysis_id: ANALYSIS.id,
  commit_sha: '3f2a9c1e7b4d5a6f8e9d0c1b2a3f4e5d6c7b8a90',
  updated_at: '2026-12-20T10:00:30.123456Z',
  can_run: true,
  addresses: [{ service: 'api', url: 'http://localhost:8000' }],
}
const EDITED: ProjectConfig = {
  ...CONFIG,
  description: 'Můj popis.',
  is_edited: true,
  updated_at: '2026-12-21T08:00:00Z',
}
const RESULT = {
  warnings: ['Repozitář neobsahuje testy.'],
  confidence: 'medium',
  input_notes: ['počet skrytých tajných hodnot: 2'],
}

const ok = (body: unknown): MockResponse => ({ status: 200, body })

/** Otevře detail analyzovaného projektu a počká na načtení konfigurace. */
async function openConfig(responses: Record<string, MockResponse | MockResponse[]> = {}) {
  const user = userEvent.setup()
  const fetchMock = mockFetch({
    'POST /api/auth/refresh': tokenResponse(),
    '/api/auth/me': ok(TEST_USER),
    [DETAIL]: ok(PROJECT),
    '/api/ai/status': ok(makeAiStatus()),
    [`${DETAIL}/analyses`]: ok([ANALYSIS]),
    [`${DETAIL}/analyses/${ANALYSIS.id}`]: ok({ ...ANALYSIS, result: RESULT }),
    [CONFIG_URL]: ok(CONFIG),
    ...responses,
  })
  const view = renderRoute(`/projects/${PROJECT.id}`)
  const element = await screen.findByRole('region', { name: 'Popis a konfigurace' })
  await waitFor(() => expect(element).not.toHaveTextContent('Načítání konfigurace…'))
  return { ...view, user, fetchMock, element, section: within(element) }
}

async function openEditor(responses: Record<string, MockResponse | MockResponse[]> = {}) {
  const view = await openConfig(responses)
  await view.user.click(view.section.getByRole('button', { name: 'Upravit' }))
  return {
    ...view,
    description: view.section.getByLabelText('Popis projektu'),
    file: (path: string) => view.section.getByRole('textbox', { name: `Obsah souboru ${path}` }),
    save: () => view.user.click(view.section.getByRole('button', { name: 'Uložit' })),
  }
}

function requests(fetchMock: ReturnType<typeof mockFetch>, method: string, url: string) {
  return fetchMock.mock.calls.flatMap(([input, init], index) =>
    input.toString() === url && (init?.method ?? 'GET') === method
      ? [fetchCall(fetchMock, index)]
      : [],
  )
}

beforeEach(() => {
  setAccessToken(null)
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('zobrazení konfigurace', () => {
  it('ukáže popis, technologie, upozornění a první soubor', async () => {
    const { section, element } = await openConfig()

    expect(element).toHaveTextContent('Knihovna pro příkazovou řádku.')
    expect(section.getByRole('list', { name: 'Technologie' })).toHaveTextContent('PythonClick')
    expect(section.getByRole('region', { name: 'Upozornění' })).toHaveTextContent(
      'Repozitář neobsahuje testy.',
    )
    expect(element).toHaveTextContent('počet skrytých tajných hodnot: 2')
    expect(element).toHaveTextContent('Jistota AI, že se projekt spustí: střední')
    expect(element).toHaveTextContent('Pro commit 3f2a9c1')
    expect(section.getAllByRole('tab').map((tab) => tab.textContent)).toEqual([
      'docker-compose.yml',
      'Dockerfile',
      '.env.example',
    ])
    expect(section.getByLabelText('Obsah souboru docker-compose.yml')).toHaveTextContent(
      'services:',
    )
    expect(section.queryByText('Upraveno ručně')).not.toBeInTheDocument()
    expect(section.queryByRole('button', { name: 'Vrátit verzi od AI' })).not.toBeInTheDocument()
  })

  it('projekt bez analýzy sekci nemá', async () => {
    const fetchMock = mockFetch({
      'POST /api/auth/refresh': tokenResponse(),
      '/api/auth/me': ok(TEST_USER),
      [DETAIL]: ok({ ...PROJECT, ai_summary: null }),
      '/api/ai/status': ok(makeAiStatus()),
      [`${DETAIL}/analyses`]: ok([]),
    })
    renderRoute(`/projects/${PROJECT.id}`)

    await screen.findByRole('heading', { name: 'fastapi/typer' })

    expect(screen.queryByRole('region', { name: 'Popis a konfigurace' })).not.toBeInTheDocument()
    expect(requests(fetchMock, 'GET', CONFIG_URL)).toHaveLength(0)
  })

  it('záložky jdou přepínat myší i klávesnicí', async () => {
    const { section, user } = await openConfig()
    const tab = (name: string) => section.getByRole('tab', { name })

    await user.click(tab('Dockerfile'))
    expect(tab('Dockerfile')).toHaveAttribute('aria-selected', 'true')
    expect(section.getByRole('tabpanel', { name: 'Dockerfile' })).toHaveTextContent(
      'FROM python:3.12-slim',
    )

    await user.keyboard('{ArrowRight}')
    expect(tab('.env.example')).toHaveFocus()
    expect(section.getByRole('tabpanel')).toHaveTextContent('PORT=8000')
    await user.keyboard('{ArrowRight}')
    expect(tab('docker-compose.yml')).toHaveFocus()
    await user.keyboard('{ArrowLeft}')
    expect(tab('.env.example')).toHaveFocus()
    await user.keyboard('{Home}')
    expect(tab('docker-compose.yml')).toHaveFocus()
    await user.keyboard('{End}')
    expect(tab('.env.example')).toHaveFocus()

    // Klávesou Tab se ze záložek odchází rovnou na obsah, ne přes další záložky.
    await user.tab()
    expect(section.getByRole('button', { name: 'Kopírovat .env.example' })).toHaveFocus()
    await user.tab({ shift: true })
    expect(tab('.env.example')).toHaveFocus()
    await user.tab({ shift: true })
    expect(section.getByText('Co AI neviděla celé')).toHaveFocus()
  })

  it('zkopíruje vybraný soubor beze změny', async () => {
    const { section, user } = await openConfig()

    await user.click(section.getByRole('tab', { name: 'Dockerfile' }))
    await user.click(section.getByRole('button', { name: 'Kopírovat Dockerfile' }))

    expect(await screen.findByText('Soubor Dockerfile je zkopírovaný.')).toBeInTheDocument()
    expect(await navigator.clipboard.readText()).toBe('FROM python:3.12-slim\n')
  })

  it('když prohlížeč kopírování nedovolí, poradí jiný způsob', async () => {
    const { section, user } = await openConfig()
    vi.spyOn(navigator.clipboard, 'writeText').mockRejectedValue(new Error('NotAllowedError'))

    await user.click(section.getByRole('button', { name: /^Kopírovat/ }))

    expect(await screen.findByText(/Kopírování se nepovedlo/)).toBeInTheDocument()
  })

  it('projekt, který nejde spustit, ukáže jen popis s vysvětlením', async () => {
    const { section, element } = await openConfig({ [CONFIG_URL]: ok({ ...CONFIG, files: [] }) })

    expect(element).toHaveTextContent('Knihovna pro příkazovou řádku.')
    expect(element).toHaveTextContent('Bez souborů ke spuštění')
    expect(section.queryByRole('tablist')).not.toBeInTheDocument()
  })

  it('bez upozornění z analýzy ukáže konfiguraci stejně', async () => {
    const { section, element } = await openConfig({
      [`${DETAIL}/analyses/${ANALYSIS.id}`]: apiError(500, 'internal_error'),
    })

    expect(section.getAllByRole('tab')).toHaveLength(3)
    expect(element).not.toHaveTextContent('Upozornění')
  })

  it('chybu načtení ukáže a jde to zkusit znovu', async () => {
    const { section, user } = await openConfig({
      [CONFIG_URL]: [apiError(500, 'internal_error', 'Chyba serveru.'), ok(CONFIG)],
    })
    expect(await section.findByRole('alert')).toHaveTextContent('Chyba serveru.')

    await user.click(section.getByRole('button', { name: 'Načíst znovu' }))

    expect(await section.findByRole('tab', { name: 'Dockerfile' })).toBeInTheDocument()
    expect(section.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('cizí projekt jde jen číst a na analýzu se stránka neptá', async () => {
    const { section, fetchMock } = await openConfig({
      [DETAIL]: ok({ ...PROJECT, owner_id: '99999999-9999-9999-9999-999999999999' }),
      [CONFIG_URL]: ok(EDITED),
    })

    expect(await section.findByText('Můj popis.')).toBeInTheDocument()
    expect(section.queryByRole('button', { name: 'Upravit' })).not.toBeInTheDocument()
    expect(section.queryByRole('button', { name: 'Vrátit verzi od AI' })).not.toBeInTheDocument()
    expect(requests(fetchMock, 'GET', `${DETAIL}/analyses/${ANALYSIS.id}`)).toHaveLength(0)
  })
})

describe('úprava konfigurace', () => {
  it('uloží popis i soubory a vrátí fokus na Upravit', async () => {
    const saved = { ...EDITED, files: [{ ...CONFIG.files[0] }, { ...CONFIG.files[1] }] }
    const { section, user, description, file, save, fetchMock } = await openEditor({
      [CONFIG_URL]: [ok(CONFIG), ok(saved)],
      [`PUT ${CONFIG_URL}`]: ok(saved),
    })
    expect(description).toHaveFocus()
    expect(section.getByRole('button', { name: 'Uložit' })).toBeDisabled()

    await user.clear(description)
    await user.type(description, 'Můj popis.')
    await user.click(section.getByRole('tab', { name: 'Dockerfile' }))
    await user.type(file('Dockerfile'), 'USER app')
    expect(section.getByRole('tab', { name: 'Dockerfile (upraveno)' })).toBeInTheDocument()
    await save()

    expect(await screen.findByText('Konfigurace je uložená.')).toBeInTheDocument()
    expect(requests(fetchMock, 'PUT', CONFIG_URL)[0].body).toEqual({
      description: 'Můj popis.',
      files: [
        CONFIG.files[0],
        { path: 'Dockerfile', content: 'FROM python:3.12-slim\nUSER app' },
        CONFIG.files[2],
      ],
      updated_at: CONFIG.updated_at,
    })
    expect(section.getByText('Upraveno ručně')).toBeInTheDocument()
    expect(section.getByText('Můj popis.')).toBeInTheDocument()
    expect(section.getByRole('button', { name: 'Upravit' })).toHaveFocus()
  })

  it('chybu kontroly ukáže u souboru, kterého se týká', async () => {
    const { section, user, file, save } = await openEditor({
      [`PUT ${CONFIG_URL}`]: apiError(
        422,
        'unsafe_config',
        'Konfigurace neprošla bezpečnostní kontrolou.',
        [
          { path: 'Dockerfile', message: 'Image „evil“ není povolený.' },
          { path: 'Dockerfile', message: 'Instrukce ONBUILD není povolená.' },
          { path: '', message: 'Konfigurace smí mít nejvýše 10 souborů.' },
        ],
      ),
    })
    await user.type(file('docker-compose.yml'), '# x')
    await save()

    const alert = await section.findByRole('alert')
    expect(alert).toHaveTextContent('Konfigurace neprošla bezpečnostní kontrolou.')
    // Problém celé konfigurace je v hlášce, problémy souboru jen u něj.
    expect(alert).toHaveTextContent('Konfigurace smí mít nejvýše 10 souborů.')
    expect(alert).not.toHaveTextContent('evil')

    // Otevřel se soubor s chybou, i když uživatel upravoval jiný.
    expect(section.getByRole('tab', { name: 'Dockerfile (chyba)' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    expect(file('Dockerfile')).toHaveFocus()
    expect(file('Dockerfile')).toBeInvalid()
    expect(file('Dockerfile')).toHaveAccessibleDescription(
      'Image „evil“ není povolený. Instrukce ONBUILD není povolená.',
    )

    // Rozepsaná úprava zůstala a ostatní soubory chybu nemají.
    await user.click(section.getByRole('tab', { name: 'docker-compose.yml (upraveno)' }))
    expect(file('docker-compose.yml')).toHaveValue(`${CONFIG.files[0].content}# x`)
    expect(file('docker-compose.yml')).toBeValid()
  })

  it('při chybě ve více souborech zůstane u otevřeného a po opravě uloží', async () => {
    const { section, user, file, save } = await openEditor({
      [`PUT ${CONFIG_URL}`]: [
        apiError(422, 'unsafe_config', 'Neprošla.', [
          { path: 'docker-compose.yml', message: 'První.' },
          { path: '.env.example', message: 'Druhá.' },
        ]),
        ok(EDITED),
      ],
    })
    await user.click(section.getByRole('tab', { name: '.env.example' }))
    await user.type(file('.env.example'), 'A=1')
    await save()

    expect(await section.findByText('Druhá.')).toBeInTheDocument()
    expect(section.queryByText('První.')).not.toBeInTheDocument()

    await save()
    expect(await screen.findByText('Konfigurace je uložená.')).toBeInTheDocument()
    expect(section.queryByRole('form')).not.toBeInTheDocument()
  })

  it('prázdný popis odmítne bez volání serveru', async () => {
    const { user, description, save, fetchMock } = await openEditor()

    await user.clear(description)
    await user.type(description, '  ')
    await save()

    expect(description).toHaveAccessibleDescription('Popis nesmí být prázdný.')
    expect(description).toBeInvalid()
    expect(description).toHaveFocus()
    expect(requests(fetchMock, 'PUT', CONFIG_URL)).toHaveLength(0)
  })

  it('chybu popisu ze serveru ukáže u popisu', async () => {
    const { user, description, save } = await openEditor({
      [`PUT ${CONFIG_URL}`]: apiError(422, 'validation_error', 'Neplatná vstupní data.', [
        { field: 'body.description', message: 'Popis je příliš dlouhý.' },
      ]),
    })

    await user.type(description, 'x')
    await save()

    await waitFor(() => expect(description).toHaveAccessibleDescription('Popis je příliš dlouhý.'))
  })

  it('výpadek při ukládání rozepsaný text nezahodí', async () => {
    const { section, user, description, save } = await openEditor({
      [`PUT ${CONFIG_URL}`]: new Error('offline'),
    })

    await user.type(description, ' Dodatek.')
    await save()

    expect(await section.findByRole('alert')).toHaveTextContent('Server je nedostupný.')
    expect(description).toHaveValue(`${CONFIG.description} Dodatek.`)
    expect(section.getByRole('button', { name: 'Uložit' })).toBeEnabled()
  })

  it('změnu z jiné karty nepřepíše a nabídne načtení nové verze', async () => {
    const { section, user, description, save } = await openEditor({
      [CONFIG_URL]: [ok(CONFIG), ok(EDITED)],
      [`PUT ${CONFIG_URL}`]: apiError(409, 'config_changed', 'Konfigurace se mezitím změnila.'),
    })
    await user.type(description, 'x')
    await save()
    expect(await section.findByRole('alert')).toHaveTextContent('Konfigurace se mezitím změnila.')

    await user.click(section.getByRole('button', { name: 'Zahodit úpravy a načíst novou verzi' }))

    expect(await section.findByText('Můj popis.')).toBeInTheDocument()
    expect(section.queryByRole('form')).not.toBeInTheDocument()
    expect(section.getByRole('button', { name: 'Upravit' })).toHaveFocus()
  })

  it('když se nová verze nenačte, starou neukáže a jde to zkusit znovu', async () => {
    const { section, user, description, save } = await openEditor({
      [CONFIG_URL]: [ok(CONFIG), new Error('offline'), ok(EDITED)],
      [`PUT ${CONFIG_URL}`]: apiError(409, 'config_changed', 'Konfigurace se mezitím změnila.'),
    })
    await user.type(description, 'x')
    await save()
    await user.click(
      await section.findByRole('button', { name: 'Zahodit úpravy a načíst novou verzi' }),
    )

    expect(await section.findByRole('alert')).toHaveTextContent('Server je nedostupný.')
    expect(section.queryByRole('button', { name: 'Upravit' })).not.toBeInTheDocument()

    await user.click(section.getByRole('button', { name: 'Načíst znovu' }))
    expect(await section.findByText('Můj popis.')).toBeInTheDocument()
  })

  it('neúspěšné načtení ohlásí i u už zobrazené konfigurace', async () => {
    const { section, user } = await openEditor({
      [CONFIG_URL]: [ok(CONFIG), new Error('offline'), ok(CONFIG)],
    })
    await user.click(section.getByRole('button', { name: 'Zrušit' }))

    expect(await section.findByRole('alert')).toHaveTextContent('nemusí být aktuální')

    await user.click(section.getByRole('button', { name: 'Načíst znovu' }))
    await waitFor(() => expect(section.queryByRole('alert')).not.toBeInTheDocument())
  })

  it('výpadek při obnovení přihlášení rozepsaný text nezahodí', async () => {
    const { router, section, user, description, save } = await openEditor({
      'POST /api/auth/refresh': [tokenResponse(), { status: 502 }],
      [`PUT ${CONFIG_URL}`]: apiError(401, 'invalid_token'),
    })
    await user.type(description, ' Dodatek.')
    await save()

    expect(await section.findByRole('alert')).toBeInTheDocument()
    expect(description).toHaveValue(`${CONFIG.description} Dodatek.`)
    expect(router.state.location.pathname).toBe(`/projects/${PROJECT.id}`)
  })

  it('zrušení beze změny editor hned zavře, se změnou se nejdřív zeptá', async () => {
    const { section, user } = await openEditor()
    await user.click(section.getByRole('button', { name: 'Zrušit' }))
    expect(section.queryByRole('form')).not.toBeInTheDocument()

    await user.click(section.getByRole('button', { name: 'Upravit' }))
    await user.type(section.getByLabelText('Popis projektu'), 'x')
    await user.click(section.getByRole('button', { name: 'Zrušit' }))
    const dialog = within(screen.getByRole('alertdialog', { name: 'Zahodit neuložené úpravy?' }))
    await user.click(dialog.getByRole('button', { name: 'Pokračovat v úpravách' }))
    expect(section.getByLabelText('Popis projektu')).toHaveValue(`${CONFIG.description}x`)

    await user.click(section.getByRole('button', { name: 'Zrušit' }))
    await user.click(screen.getByRole('button', { name: 'Zahodit' }))
    expect(section.queryByRole('form')).not.toBeInTheDocument()
    expect(section.getByText(/Je pro vývojáře v Pythonu\.$/)).toBeInTheDocument()
  })

  it('odchod odkazem s neuloženou úpravou se nejdřív zeptá', async () => {
    const { user, description, router } = await openEditor({
      '/api/projects/mine': ok([]),
      '/api/projects/quota': ok({ used: 0, limit: 5, remaining: 5 }),
    })
    const link = screen.getByRole('link', { name: '← Moje projekty' })
    await user.type(description, 'x')

    await user.click(link)
    await user.click(await screen.findByRole('button', { name: 'Pokračovat v úpravách' }))
    expect(router.state.location.pathname).toBe(`/projects/${PROJECT.id}`)
    expect(description).toHaveValue(`${CONFIG.description}x`)

    await user.click(link)
    await user.click(await screen.findByRole('button', { name: 'Zahodit' }))
    await waitFor(() => expect(router.state.location.pathname).toBe('/projects'))
  })

  it('odchod bez úprav se na nic neptá', async () => {
    const { user, router } = await openEditor({
      '/api/projects/mine': ok([]),
      '/api/projects/quota': ok({ used: 0, limit: 5, remaining: 5 }),
    })

    await user.click(screen.getByRole('link', { name: '← Moje projekty' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/projects'))
  })

  it('zavření karty hlídá jen s neuloženou úpravou', async () => {
    const { user, description } = await openEditor()
    const leave = () => {
      const event = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(event)
      return event.defaultPrevented
    }
    expect(leave()).toBe(false)

    await user.type(description, 'x')

    expect(leave()).toBe(true)
  })

  it('odhlášení neuložená úprava nezdrží', async () => {
    const { user, description, router } = await openEditor({
      'POST /api/auth/logout': { status: 204 },
    })
    await user.type(description, 'x')

    await user.click(screen.getAllByRole('button', { name: 'Odhlásit' })[0])

    await waitFor(() => expect(router.state.location.pathname).toBe('/'))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
  })
})

describe('návrat k verzi od AI', () => {
  it('po potvrzení zahodí úpravy a načte projekt znovu', async () => {
    const { section, user, fetchMock } = await openConfig({
      [CONFIG_URL]: ok(EDITED),
      [`POST ${CONFIG_URL}/restore`]: ok(CONFIG),
    })

    await user.click(section.getByRole('button', { name: 'Vrátit verzi od AI' }))
    await user.click(screen.getByRole('button', { name: 'Zrušit' }))
    expect(requests(fetchMock, 'POST', `${CONFIG_URL}/restore`)).toHaveLength(0)

    await user.click(section.getByRole('button', { name: 'Vrátit verzi od AI' }))
    const dialog = within(screen.getByRole('alertdialog', { name: 'Vrátit verzi od AI?' }))
    await user.click(dialog.getByRole('button', { name: 'Vrátit verzi od AI' }))

    expect(await screen.findByText('Platí poslední verze od AI.')).toBeInTheDocument()
    expect(section.getByText(/Knihovna pro příkazovou řádku/)).toBeInTheDocument()
    expect(section.queryByText('Upraveno ručně')).not.toBeInTheDocument()
    expect(section.getByRole('button', { name: 'Upravit' })).toHaveFocus()
    expect(requests(fetchMock, 'GET', DETAIL)).toHaveLength(2)
  })

  it('chybu ukáže a úpravy zůstanou', async () => {
    const { section, user } = await openConfig({
      [CONFIG_URL]: ok(EDITED),
      [`POST ${CONFIG_URL}/restore`]: apiError(500, 'internal_error', 'Chyba serveru.'),
    })

    await user.click(section.getByRole('button', { name: 'Vrátit verzi od AI' }))
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Vrátit verzi od AI' }),
    )

    expect(await section.findByRole('alert')).toHaveTextContent('Chyba serveru.')
    expect(section.getByText('Můj popis.')).toBeInTheDocument()
  })
})

describe('zastaralá konfigurace', () => {
  const NEWER = {
    commit_sha: '9b8a7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b',
    created_at: '2026-12-22T09:00:00Z',
    is_outdated: false,
  }
  const withSummary = (changes: object, project: object = {}) =>
    ok({ ...PROJECT, ...project, ai_summary: { ...AI_SUMMARY, ...changes } })

  it('štítek ukáže jen u konfigurace pro jinou verzi kódu', async () => {
    const current = await openConfig()
    expect(current.section.queryByText('Pro jinou verzi kódu')).not.toBeInTheDocument()
    current.unmount()

    // Vidí ho i ostatní u zveřejněného projektu.
    const { section } = await openConfig({
      [DETAIL]: withSummary(
        { is_outdated: true },
        { owner_id: '99999999-9999-9999-9999-999999999999' },
      ),
    })
    expect(section.getByText('Pro jinou verzi kódu')).toBeInTheDocument()
  })

  it('novější verze od AI přepíše ruční úpravy až po potvrzení', async () => {
    const { section, user, fetchMock } = await openConfig({
      [DETAIL]: [
        withSummary({ is_outdated: true, newer_analysis: NEWER }),
        withSummary({ commit_sha: NEWER.commit_sha, created_at: NEWER.created_at }),
      ],
      [CONFIG_URL]: [ok(EDITED), ok(CONFIG)],
      [`POST ${CONFIG_URL}/restore`]: ok(CONFIG),
    })
    expect(section.getByText('Je k dispozici novější verze od AI')).toBeInTheDocument()
    expect(section.getByText('9b8a7c6')).toBeInTheDocument()
    expect(section.getByText('Můj popis.')).toBeInTheDocument()
    // Obě tlačítka by dělala totéž.
    expect(section.queryByRole('button', { name: 'Vrátit verzi od AI' })).not.toBeInTheDocument()

    await user.click(section.getByRole('button', { name: 'Použít novější verzi' }))
    const dialog = within(screen.getByRole('alertdialog', { name: 'Použít novější verzi od AI?' }))
    await user.click(dialog.getByRole('button', { name: 'Zrušit' }))
    expect(requests(fetchMock, 'POST', `${CONFIG_URL}/restore`)).toHaveLength(0)
    expect(section.getByText('Můj popis.')).toBeInTheDocument()

    await user.click(section.getByRole('button', { name: 'Použít novější verzi' }))
    await user.click(
      within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Použít novější verzi' }),
    )

    expect(await section.findByText(/Knihovna pro příkazovou řádku/)).toBeInTheDocument()
    await waitFor(() =>
      expect(section.queryByText('Je k dispozici novější verze od AI')).not.toBeInTheDocument(),
    )
    expect(section.queryByText('Pro jinou verzi kódu')).not.toBeInTheDocument()
    expect(requests(fetchMock, 'POST', `${CONFIG_URL}/restore`)).toHaveLength(1)
  })

  it('při úpravách se novější verze nenabízí', async () => {
    const { section } = await openEditor({ [DETAIL]: withSummary({ newer_analysis: NEWER }) })

    expect(section.queryByRole('button', { name: 'Použít novější verzi' })).not.toBeInTheDocument()
  })
})
