import { expect, type APIRequestContext, type Page } from '@playwright/test'

export const BACKEND_URL = `http://127.0.0.1:${process.env.E2E_BACKEND_PORT ?? 18010}`

export interface TestUser {
  email: string
  username: string
  password: string
}

/** Jedinečný uživatel pro každý běh – testy nemusí databázi uklízet. */
export function makeUser(prefix: string): TestUser {
  const id = `${prefix}_${Date.now()}${Math.floor(Math.random() * 1000)}`
  return { email: `${id}@example.cz`, username: id, password: 'Heslo123' }
}

export const header = (page: Page) => page.getByRole('banner', { name: 'Hlavička webu' })

/** Založí uživatele přímo přes API. */
export async function registerUser(request: APIRequestContext, user: TestUser) {
  const response = await request.post(`${BACKEND_URL}/api/auth/register`, { data: user })
  expect(response.status()).toBe(201)
}

/** Vyplní a odešle přihlašovací formulář na otevřené stránce. */
export async function submitLogin(page: Page, user: TestUser) {
  await page.getByLabel('E-mail').fill(user.email)
  await page.getByLabel('Heslo').fill(user.password)
  await page.getByRole('button', { name: 'Přihlásit se' }).click()
}

export async function logIn(page: Page, user: TestUser) {
  await page.goto('/login')
  await submitLogin(page, user)
  await expect(header(page).getByText(user.username)).toBeVisible()
}

export async function addProject(page: Page, fullName: string) {
  await page.goto('/projects/new')
  await page.getByLabel('Odkaz na repozitář').fill(`https://github.com/${fullName}`)
  await page.getByRole('button', { name: 'Přidat projekt' }).click()
  await expect(page.getByRole('heading', { level: 1, name: fullName })).toBeVisible()
}
