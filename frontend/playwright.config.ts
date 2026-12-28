import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end testy – skutečný prohlížeč proti skutečnému backendu a databázi.
 *
 * Playwright sám spustí backend (s falešným GitHubem, falešnou AI, falešnými poskytovateli
 * přihlášení a vlastní databází devshare_e2e) i frontend. Porty jsou zvolené tak, aby nekolidovaly
 * s běžným vývojem (8000/5173).
 * Spuštění: npm run test:e2e
 */

const BACKEND_PORT = Number(process.env.E2E_BACKEND_PORT ?? 18010)
// Backend poslouchá jen na IPv4; "localhost" by se mohl přeložit na IPv6 (::1).
const BACKEND_URL = `http://127.0.0.1:${BACKEND_PORT}`
const FRONTEND_PORT = Number(process.env.E2E_FRONTEND_PORT ?? 15190)
const DATABASE_URL =
  process.env.E2E_DATABASE_URL ??
  'postgresql+psycopg://devshare:devshare@localhost:5432/devshare_e2e'

// Lokálně je Python v backend/.venv, v CI v aktivovaném prostředí (PATH).
const PY = 'if [ -x .venv/bin/python ]; then B=.venv/bin/; else B=; fi'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['github'], ['list']] : 'list',
  use: {
    baseURL: `http://localhost:${FRONTEND_PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    locale: 'cs-CZ',
  },
  projects: [
    {
      name: 'chromium',
      // Plný Chromium v novém headless režimu – stačí "playwright install chromium".
      use: { ...devices['Desktop Chrome'], channel: 'chromium' },
    },
  ],
  webServer: [
    {
      cwd: '../backend',
      command:
        `sh -c '${PY}; ` +
        `\${B}python scripts/ensure_database.py && ` +
        `\${B}alembic upgrade head && ` +
        `exec \${B}uvicorn app.main:app --host 127.0.0.1 --port ${BACKEND_PORT}'`,
      url: `${BACKEND_URL}/api/health/db`,
      env: {
        DATABASE_URL,
        ENVIRONMENT: 'test',
        GITHUB_FAKE: 'true',
        // Falešná AI: testy nic nestojí a skutečný klíč z .env se nepoužije.
        AI_FAKE: 'true',
        ANTHROPIC_API_KEY: '',
        // Přihlášení přes GitHub/Google bez skutečných poskytovatelů (falešní poskytovatelé).
        OAUTH_FAKE: 'true',
        FRONTEND_URL: `http://localhost:${FRONTEND_PORT}`,
        OAUTH_REDIRECT_BASE_URL: `http://localhost:${FRONTEND_PORT}`,
        CORS_ORIGINS: `["http://localhost:${FRONTEND_PORT}"]`,
      },
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      command: `npm run dev -- --port ${FRONTEND_PORT} --strictPort`,
      url: `http://localhost:${FRONTEND_PORT}`,
      env: { VITE_BACKEND_URL: BACKEND_URL },
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
  ],
})
