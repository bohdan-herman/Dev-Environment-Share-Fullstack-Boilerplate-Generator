import { execFileSync } from 'node:child_process'

import { expect, test, type Page } from '@playwright/test'

import { addProject, header, logIn, makeUser, registerUser, type TestUser } from './helpers.ts'

/**
 * Hlavní cesta výstupu 2: přidání projektu → AI analýza → úprava konfigurace → stažení balíčku.
 *
 * Backend běží s falešnou AI (AI_FAKE=true), takže test nepotřebuje klíč a nic nestojí.
 */

let user: TestUser

// Každý test má vlastního uživatele, a tedy i vlastní měsíční limit analýz.
test.beforeEach(async ({ page, request }) => {
  user = makeUser('e2e_ai')
  await registerUser(request, user)
  await logIn(page, user)
})

const aiPanel = (page: Page) => page.getByRole('region', { name: 'AI analýza' })
const configSection = (page: Page) => page.getByRole('region', { name: 'Popis a konfigurace' })
const runPanel = (page: Page) => page.getByRole('region', { name: 'Spustit lokálně' })

const openProjects = (page: Page) =>
  header(page).getByRole('link', { name: 'Moje projekty' }).click()

test('analýza, úprava konfigurace a stažení balíčku ke spuštění', async ({ page }) => {
  // --- Projekt bez analýzy ---
  await addProject(page, 'e2e-test/ukazka')
  await expect(runPanel(page)).toBeHidden()
  await expect(aiPanel(page)).toContainText('Zbývá analýz: 5 z 5')
  await openProjects(page)
  const card = page.getByRole('list', { name: 'Seznam projektů' }).getByRole('listitem')
  await expect(card).toContainText('Bez AI analýzy')
  await card.getByRole('link', { name: 'e2e-test/ukazka' }).click()

  // --- Analýza ---
  await aiPanel(page).getByRole('button', { name: 'Analyzovat' }).click()
  await expect(aiPanel(page)).toContainText('Analýza je hotová')
  await expect(aiPanel(page)).toContainText('Zbývá analýz: 4 z 5')
  await expect(configSection(page)).toContainText('postavené na frameworku FastAPI')
  await expect(runPanel(page).getByRole('link', { name: 'http://localhost:8000' })).toBeVisible()

  // --- Úprava: nebezpečná změna neprojde, jiný port ano ---
  await configSection(page).getByRole('button', { name: 'Upravit' }).click()
  await configSection(page).getByLabel('Popis projektu').fill('Moje úkoly ve FastAPI.')
  const compose = configSection(page).getByRole('textbox', {
    name: 'Obsah souboru docker-compose.yml',
  })
  const original = await compose.inputValue()
  await compose.fill(original.replace('    init: true\n', '    init: true\n    privileged: true\n'))
  await configSection(page).getByRole('button', { name: 'Uložit' }).click()
  await expect(
    configSection(page)
      .getByText(/privileged/)
      .last(),
  ).toBeVisible()
  await expect(compose).toBeVisible()

  await compose.fill(original.replace(':-8000}', ':-8123}'))
  await configSection(page).getByRole('button', { name: 'Uložit' }).click()
  await expect(configSection(page).getByText('Upraveno ručně')).toBeVisible()
  await expect(configSection(page)).toContainText('Moje úkoly ve FastAPI.')
  await expect(runPanel(page).getByRole('link', { name: 'http://localhost:8123' })).toBeVisible()

  // --- Úprava zůstane i po novém načtení stránky ---
  await page.reload()
  await expect(configSection(page)).toContainText('Moje úkoly ve FastAPI.')

  // --- Stažení: nejdřív upozornění na cizí kód ---
  await runPanel(page).getByRole('button', { name: 'Stáhnout balíček' }).click()
  const warning = page.getByRole('alertdialog', { name: 'Spouštíte cizí kód' })
  const downloading = page.waitForEvent('download')
  await warning.getByRole('button', { name: 'Rozumím, stáhnout' }).click()
  const download = await downloading
  expect(download.suggestedFilename()).toBe('devshare-e2e-test-ukazka.zip')

  const archive = await download.path()
  const read = (name: string) =>
    execFileSync('unzip', ['-p', archive, `devshare-e2e-test-ukazka/${name}`], {
      encoding: 'utf-8',
    })
  expect(read('docker-compose.yml')).toContain(':-8123}')
  expect(read('start.sh')).toContain('https://github.com/e2e-test/ukazka')
  expect(read('NAVOD.txt')).toContain('http://localhost:8123')

  // --- Podruhé už bez upozornění ---
  const again = page.waitForEvent('download')
  await runPanel(page).getByRole('button', { name: 'Stáhnout balíček' }).click()
  await again
  await expect(warning).toBeHidden()

  await openProjects(page)
  await expect(card).toContainText('Připraveno ke spuštění')
})

test('po chybě AI jde analýzu zopakovat a chyba se do limitu nepočítá', async ({ page }) => {
  // Falešná AI u tohoto názvu selže jen napoprvé.
  await addProject(page, `e2e-test/ai-chyba-poprve-${user.username.replaceAll('_', '-')}`)
  await aiPanel(page).getByRole('button', { name: 'Analyzovat' }).click()

  const alert = aiPanel(page).getByRole('alert')
  await expect(alert).toContainText('Analýza se nepovedla')
  await expect(alert).toContainText('Neúspěšná analýza se do limitu nepočítá.')
  await expect(aiPanel(page)).toContainText('Zbývá analýz: 5 z 5')
  await expect(configSection(page)).toBeHidden()

  await aiPanel(page).getByRole('button', { name: 'Zkusit znovu' }).click()

  await expect(aiPanel(page)).toContainText('Analýza je hotová')
  await expect(alert).toBeHidden()
  await expect(aiPanel(page)).toContainText('Zbývá analýz: 4 z 5')
  await expect(runPanel(page)).toBeVisible()
})
