import { expect, test, type Page } from '@playwright/test'

/**
 * Hlavní uživatelská cesta výstupu 1:
 * registrace → odhlášení → přihlášení → přidání projektu → detail → smazání → odhlášení.
 *
 * Backend běží s falešným GitHubem (GITHUB_FAKE=true), takže test nepotřebuje internet.
 */

// Jedineční uživatelé pro každý běh – testy nemusí databázi uklízet.
const RUN = `${Date.now()}${Math.floor(Math.random() * 1000)}`
const NEW_USER = { email: `e2e-${RUN}@example.cz`, username: `e2e_${RUN}`, password: 'Heslo123' }
const USER = { email: `e2e-u-${RUN}@example.cz`, username: `e2e_u_${RUN}`, password: 'Heslo123' }
const BACKEND_URL = `http://127.0.0.1:${process.env.E2E_BACKEND_PORT ?? 18010}`

// Uživatel pro testy přihlášení vznikne přímo přes API – testy na sobě nezávisí.
test.beforeAll(async ({ request }) => {
  const response = await request.post(`${BACKEND_URL}/api/auth/register`, { data: USER })
  expect(response.status()).toBe(201)
})
const REPO_URL = 'https://github.com/e2e-test/ukazkovy-projekt'
const FULL_NAME = 'e2e-test/ukazkovy-projekt'

const header = (page: Page) => page.getByRole('banner', { name: 'Hlavička webu' })

test('hlavní cesta: registrace, přihlášení, přidání, detail a smazání projektu', async ({
  page,
}) => {
  // --- Registrace ---
  await page.goto('/')
  await expect(
    page.getByRole('heading', { name: 'Spusťte cizí projekt bez zdlouhavého nastavování' }),
  ).toBeVisible()
  await page.getByRole('main').getByRole('link', { name: 'Začít zdarma' }).click()

  await expect(page.getByRole('heading', { name: 'Registrace' })).toBeVisible()
  await page.getByLabel('E-mail').fill(NEW_USER.email)
  await page.getByLabel('Uživatelské jméno').fill(NEW_USER.username)
  await page.getByLabel('Heslo', { exact: true }).fill(NEW_USER.password)
  await page.getByLabel('Heslo znovu').fill(NEW_USER.password)
  await page.getByRole('button', { name: 'Vytvořit účet' }).click()

  // Po registraci jde uživatel rovnou na své projekty.
  await expect(page).toHaveURL('/projects')
  await expect(page.getByText('Účet byl vytvořen. Vítejte!')).toBeVisible()
  await expect(header(page).getByText(NEW_USER.username)).toBeVisible()

  // --- Odhlášení a přihlášení ---
  await header(page).getByRole('button', { name: 'Odhlásit' }).click()
  await expect(header(page).getByRole('link', { name: 'Přihlásit se' })).toBeVisible()

  await header(page).getByRole('link', { name: 'Přihlásit se' }).click()
  await page.getByLabel('E-mail').fill(NEW_USER.email)
  await page.getByLabel('Heslo').fill('SpatneHeslo1')
  await page.getByRole('button', { name: 'Přihlásit se' }).click()
  await expect(page.getByRole('alert')).toContainText('Nesprávný e-mail nebo heslo.')

  await page.getByLabel('Heslo').fill(NEW_USER.password)
  await page.getByRole('button', { name: 'Přihlásit se' }).click()
  await expect(header(page).getByText(NEW_USER.username)).toBeVisible()
  await expect(page).toHaveURL('/projects')

  // --- Přihlášení přežije obnovení stránky (refresh token v cookie) ---
  await page.reload()
  await expect(header(page).getByText(NEW_USER.username)).toBeVisible()

  // --- Přidání projektu ---
  await header(page).getByRole('link', { name: 'Moje projekty' }).click()
  await expect(page.getByRole('heading', { name: 'Zatím nemáte žádný projekt' })).toBeVisible()
  await page.getByRole('link', { name: 'Přidat první projekt' }).click()

  await page.getByLabel('Odkaz na repozitář').fill('https://gitlab.com/a/b')
  await page.getByRole('button', { name: 'Přidat projekt' }).click()
  await expect(page.getByText(/Vložte odkaz na repozitář na GitHubu/)).toBeVisible()

  await page.getByLabel('Odkaz na repozitář').fill(REPO_URL)
  await page.getByRole('button', { name: 'Přidat projekt' }).click()

  // --- Detail ---
  await expect(page.getByRole('heading', { level: 1, name: FULL_NAME })).toBeVisible()
  await expect(page.getByText(`Projekt ${FULL_NAME} byl přidán.`)).toBeVisible()
  const facts = page.getByRole('region', { name: 'Údaje o repozitáři' })
  await expect(facts).toContainText('Python')
  await expect(facts).toContainText('MIT')
  await expect(page.getByText('requirements.txt').first()).toBeVisible()

  // --- Verze kódu: commit, aktualizace a přepnutí větve ---
  const version = page.getByRole('region', { name: 'Verze kódu' })
  await expect(version).toContainText('main')
  await expect(version).toContainText('Ukázkový commit ve větvi main')
  await version.getByRole('button', { name: 'Aktualizovat' }).click()
  await expect(page.getByText('Projekt je aktuální.')).toBeVisible()

  await version.getByRole('button', { name: 'Změnit větev' }).click()
  await version.getByLabel('Větev').selectOption('vyvoj')
  await version.getByRole('button', { name: 'Přepnout' }).click()
  await expect(page.getByText('Projekt teď sleduje větev vyvoj.')).toBeVisible()
  await expect(version).toContainText('Ukázkový commit ve větvi vyvoj')

  // --- Duplicita ---
  await header(page).getByRole('link', { name: 'Přidat projekt' }).click()
  await page.getByLabel('Odkaz na repozitář').fill(`${REPO_URL}.git`)
  await page.getByRole('button', { name: 'Přidat projekt' }).click()
  await expect(page.getByText('Tento repozitář už máte přidaný.')).toBeVisible()
  await page.getByRole('link', { name: /Zobrazit existující projekt/ }).click()
  await expect(page.getByRole('heading', { level: 1, name: FULL_NAME })).toBeVisible()

  // --- Smazání (nejdřív zrušit, pak potvrdit) ---
  await page.getByRole('button', { name: 'Smazat projekt' }).click()
  const dialog = page.getByRole('alertdialog', { name: 'Smazat projekt?' })
  await expect(dialog).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()

  await page.getByRole('button', { name: 'Smazat projekt' }).click()
  await dialog.getByRole('button', { name: 'Smazat' }).click()
  await expect(page).toHaveURL('/projects')
  await expect(page.getByText(`Projekt ${FULL_NAME} byl smazán.`)).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Zatím nemáte žádný projekt' })).toBeVisible()

  // --- Odhlášení ---
  await header(page).getByRole('button', { name: 'Odhlásit' }).click()
  await expect(page).toHaveURL('/')
  await expect(page.getByText('Byli jste odhlášeni.')).toBeVisible()
})

test('chráněná stránka přesměruje na přihlášení a po něm se vrátí zpět', async ({ page }) => {
  await page.goto('/projects/new')

  await expect(page).toHaveURL('/login')
  await page.getByLabel('E-mail').fill(USER.email)
  await page.getByLabel('Heslo').fill(USER.password)
  await page.getByRole('button', { name: 'Přihlásit se' }).click()

  await expect(page).toHaveURL('/projects/new')
  await expect(page.getByRole('heading', { name: 'Přidat projekt' })).toBeVisible()
})

test('neexistující repozitář ukáže srozumitelnou chybu', async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('E-mail').fill(USER.email)
  await page.getByLabel('Heslo').fill(USER.password)
  await page.getByRole('button', { name: 'Přihlásit se' }).click()
  await expect(header(page).getByText(USER.username)).toBeVisible()

  await page.goto('/projects/new')
  await page.getByLabel('Odkaz na repozitář').fill('https://github.com/nikdo/neexistuje')
  await page.getByRole('button', { name: 'Přidat projekt' }).click()

  await expect(page.getByRole('alert')).toContainText('Repozitář neexistuje nebo není veřejný.')
})

test('přihlášení přes GitHub založí účet a vrátí uživatele na jeho projekty', async ({ page }) => {
  await page.goto('/login')
  await page.getByRole('link', { name: 'Pokračovat přes GitHub' }).click()

  // Falešný GitHub vrátí uživatele rovnou zpět; server ho přihlásí a přesměruje.
  await expect(page).toHaveURL('/projects')
  await expect(header(page).getByText('github-uzivatel')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Moje projekty' })).toBeVisible()

  // Přihlášení přes GitHub zároveň připojilo GitHub – vlastní limit požadavků.
  await header(page).getByRole('link', { name: 'github-uzivatel' }).click()
  const github = page.getByRole('region', { name: 'GitHub' })
  await expect(github).toContainText('@github-uzivatel')
  await expect(github.getByRole('meter', { name: 'Váš limit požadavků na GitHub' })).toBeVisible()

  // Projekt z vlastních repozitářů.
  await header(page).getByRole('link', { name: 'Přidat projekt' }).click()
  const picker = page.getByRole('region', { name: 'Vaše repozitáře na GitHubu' })
  await picker.getByRole('button', { name: 'Přidat e2e-uzivatel/todo-api' }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'e2e-uzivatel/todo-api' })).toBeVisible()

  // Úklid, aby šel test spustit znovu.
  await page.getByRole('button', { name: 'Smazat projekt' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Smazat' }).click()
  await expect(page).toHaveURL('/projects')
})
