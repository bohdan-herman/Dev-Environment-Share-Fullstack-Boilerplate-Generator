# Dev Environment Share + Fullstack Boilerplate Generator

[![CI](https://github.com/bohdan-herman/Dev-Environment-Share-Fullstack-Boilerplate-Generator/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/bohdan-herman/Dev-Environment-Share-Fullstack-Boilerplate-Generator/actions/workflows/ci.yml)

Webová aplikace, která vývojářům usnadní přípravu, spuštění a sdílení vývojových prostředí.
Uživatel vloží odkaz na veřejný repozitář, aplikace načte jeho popis, licenci, strukturu
a soubory potřebné ke spuštění a (v dalších výstupech) z nich umělá inteligence vygeneruje
konfiguraci. Součástí bude i generátor nových projektů dostupný bez registrace.

Studentský projekt předmětu STP, Smíchovská střední škola, školní rok 2026/2027.

## Stav projektu

| Výstup | Obsah | Termín | Stav |
|---|---|---|---|
| **1 – základ aplikace** | architektura, databáze, registrace a přihlášení, přidání projektu odkazem, design a UI | 6. 12. 2026 | ✅ hotovo |
| 2 – AI jádro | napojení na Claude API, generování popisu a konfigurace, lokální spuštění | 3. 1. 2027 | připravuje se |
| 3 – komunita, generátor, předplatné | feed, hodnocení, komentáře, generátor boilerplate, Stripe | 21. 2. 2027 | připravuje se |
| 4 – spouštění na serveru a nasazení | izolované kontejnery, nasazení na Netlify a VPS | 4. 4. 2027 | připravuje se |

Změny jednotlivých výstupů popisuje [CHANGELOG.md](CHANGELOG.md).

### Co umí výstup 1

- **Registrace a přihlášení** – bezpečné ukládání hesel (bcrypt), krátkodobý JWT access token,
  refresh token v httpOnly cookie s rotací a odhalením zneužití, odhlášení.
- **Přidání projektu odkazem** – přijme odkaz v různých tvarech (i SSH nebo odkaz na soubor),
  ověří repozitář přes GitHub API, uloží metadata (jazyk, licence, hvězdy), strukturu a obsah
  klíčových souborů (README, `package.json`, `requirements.txt`, Dockerfile…).
- **Moje projekty** – seznam, detail s rozbalovacím stromem souborů, smazání s potvrzením.
- **Uživatelské rozhraní** – vlastní design systém, světlý a tmavý režim, mobilní zobrazení,
  ovládání klávesnicí, kontrast textu podle WCAG AA.

## Technologie

| Část | Technologie |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic |
| Databáze | PostgreSQL 16 (Docker) |
| Testy | pytest, Vitest + Testing Library, Playwright (end-to-end) |
| Kvalita | Ruff, oxlint, Prettier, GitHub Actions |

Podrobný návrh je v [docs/architektura.md](docs/architektura.md),
[docs/databaze.md](docs/databaze.md) a [docs/design.md](docs/design.md).

## Struktura repozitáře

```
backend/             serverová část (FastAPI)
  app/core/          konfigurace, databáze, bezpečnost, chyby
  app/modules/       moduly: auth, users, projects, health
  alembic/           migrace databáze
  scripts/           pomocné skripty (ukázková data, vytvoření databáze)
  tests/             testy (pytest)
frontend/            webové rozhraní (React)
  src/components/ui/ knihovna UI komponent
  src/features/      funkční celky (auth, projects, theme, toast)
  src/pages/         stránky
  e2e/               end-to-end testy (Playwright)
docs/                technická dokumentace
docker-compose.yml   PostgreSQL pro vývoj
```

## Spuštění lokálně

### Požadavky

- [Docker](https://www.docker.com/) (pro PostgreSQL)
- Python 3.12+ a [uv](https://docs.astral.sh/uv/) (`pip install uv` nebo `brew install uv`)
- Node.js 24+

### 1. Konfigurace a databáze

```bash
cp .env.example .env
docker compose up -d db
```

Výchozí hodnoty v `.env` fungují bez úprav. Databáze `devshare` i testovací `devshare_test`
vzniknou automaticky.

### 2. Backend

```bash
cd backend
uv venv --python 3.12
uv pip install -r pyproject.toml --extra dev
source .venv/bin/activate
alembic upgrade head
python scripts/seed.py          # volitelně: ukázkový uživatel a projekty
uvicorn app.main:app --reload
```

Backend běží na <http://localhost:8000>, dokumentace API (Swagger) na
<http://localhost:8000/api/docs>.

### 3. Frontend

V novém terminálu:

```bash
cd frontend
npm ci
npm run dev
```

Aplikace běží na <http://localhost:5173>. Požadavky na `/api` přesměruje Vite na backend.

**Ukázkový účet** (po spuštění `scripts/seed.py`): `demo@example.cz` / `Demo1234`.

## Testy

```bash
# backend (běžící databáze z docker compose)
cd backend && pytest

# frontend – jednotkové testy, lint, typy
cd frontend && npm test && npm run lint && npm run typecheck

# end-to-end testy ve skutečném prohlížeči (spustí si backend i frontend samy)
cd frontend && npx playwright install chromium && npm run test:e2e
```

End-to-end testy používají vlastní databázi `devshare_e2e` a falešný GitHub, takže nepotřebují
internet. Stejné kontroly spouští GitHub Actions při každém pushi.

## Konfigurace

Všechny hodnoty se nastavují v souboru `.env` (vzor v [.env.example](.env.example)).

| Proměnná | Výchozí hodnota | Popis |
|---|---|---|
| `DATABASE_URL` | `…/devshare` | připojení k databázi |
| `TEST_DATABASE_URL` | `…/devshare_test` | databáze pro testy |
| `JWT_SECRET_KEY` | vývojový klíč | tajný klíč pro tokeny – **v produkci povinný vlastní** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `15` | platnost access tokenu |
| `REFRESH_TOKEN_EXPIRE_DAYS` | `14` | platnost přihlášení |
| `REFRESH_COOKIE_SECURE` | `false` | cookie jen přes HTTPS – **v produkci `true`** |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | adresy frontendu |
| `GITHUB_TOKEN` | prázdné | volitelný token, zvýší limit GitHub API z 60 na 5000 požadavků/h |
| `GITHUB_FAKE` | `false` | falešný GitHub pro testy (v produkci zakázán) |
| `GITHUB_OAUTH_CLIENT_ID` / `_SECRET` | prázdné | klíče pro přihlášení přes GitHub |
| `GOOGLE_OAUTH_CLIENT_ID` / `_SECRET` | prázdné | klíče pro přihlášení přes Google |
| `OAUTH_REDIRECT_BASE_URL` | `http://localhost:5173` | adresa, na které prohlížeč dosáhne na `/api` (z ní je callback) |
| `FRONTEND_URL` | `http://localhost:5173` | kam se uživatel vrátí po přihlášení |
| `OAUTH_FAKE` | `false` | falešní poskytovatelé přihlášení pro vývoj a testy (v produkci zakázán) |
| `TOKEN_ENCRYPTION_KEY` | odvozen z `JWT_SECRET_KEY` | klíč pro šifrování tokenů připojeného GitHubu v databázi |
| `MAX_PROJECTS_PER_USER` | `20` | kolik projektů smí mít jeden uživatel |
| `AUTO_SYNC_ENABLED` | `true` | automatická aktualizace projektů z GitHubu (v testech vždy vypnutá) |
| `AUTO_SYNC_INTERVAL_MINUTES` | `360` | po kolika minutách se projekt znovu načte |
| `AUTO_SYNC_CONNECTED_INTERVAL_MINUTES` | `2` | totéž pro projekty autorů s připojeným GitHubem (jejich vlastní limit) |
| `AUTO_SYNC_BATCH_SIZE` | `25` | nejvýše tolik projektů v jednom kole plánovače |

## Přihlášení přes GitHub a Google

Tlačítka „Pokračovat přes GitHub / Google“ se zobrazí, jen když má server nastavené klíče.
Lokálně lze vše vyzkoušet i bez klíčů s `OAUTH_FAKE=true` (přihlásí ukázkového uživatele).

**GitHub** – <https://github.com/settings/developers> → *OAuth Apps* → *New OAuth App*:

| Pole | Hodnota (lokálně) |
|---|---|
| Homepage URL | `http://localhost:5173` |
| Authorization callback URL | `http://localhost:5173/api/auth/oauth/github/callback` |

Client ID a vygenerovaný Client secret vložte do `GITHUB_OAUTH_CLIENT_ID` a `GITHUB_OAUTH_CLIENT_SECRET`.

**Google** – <https://console.cloud.google.com/apis/credentials> → *Create credentials* →
*OAuth client ID* → typ *Web application* (nejdřív je potřeba nastavit *OAuth consent screen*):

| Pole | Hodnota (lokálně) |
|---|---|
| Authorized redirect URIs | `http://localhost:5173/api/auth/oauth/google/callback` |

Client ID a secret vložte do `GOOGLE_OAUTH_CLIENT_ID` a `GOOGLE_OAUTH_CLIENT_SECRET`. V produkci
se místo `http://localhost:5173` použije adresa nasazené aplikace (`OAUTH_REDIRECT_BASE_URL`).

Aplikace žádá jen o identitu a e-mail. Účet se propojí podle **ověřeného** e-mailu: kdo už má účet
se stejným e-mailem, přihlásí se do něj; jinak vznikne nový účet bez hesla.

### Připojený GitHub

Na stránce **Můj účet** lze připojit GitHub (při přihlášení přes GitHub se připojí sám).
Požadavky uživatele na GitHub pak jdou z jeho vlastního limitu 5000 za hodinu místo
sdíleného limitu serveru (bez `GITHUB_TOKEN` jen 60 za hodinu) a při přidání projektu
lze vybrat z vlastních veřejných repozitářů. Token má jen oprávnění ke čtení profilu
a e-mailu, v databázi je zašifrovaný a odpojením se smaže. Používá stejnou OAuth App jako
přihlášení přes GitHub.

## Řešení problémů

- **GitHub vrací „omezil počet požadavků“** – bez tokenu povoluje GitHub 60 požadavků za hodinu.
  Vytvořte si token na <https://github.com/settings/tokens> (bez oprávnění) a vložte ho do
  `GITHUB_TOKEN` v `.env`.
- **Automatickou aktualizaci chci spustit hned** – `python scripts/auto_sync.py` ve složce
  `backend` provede jedno kolo (jinak běží samo každých pár minut po startu backendu).
- **Port 8000 nebo 5173 je obsazený** – backend spusťte na jiném portu
  (`uvicorn app.main:app --port 8001`) a frontend s `VITE_BACKEND_URL=http://localhost:8001 npm run dev`.
- **Testy backendu hlásí chybu připojení** – zkontrolujte, že běží databáze: `docker compose ps`.

## Autor

Bohdan Herman, 3. A · konzultant Ing. Matěj Cajthaml · vedoucí práce Bc. Jan Tesař

## Licence

Projekt je zveřejněn pod licencí [MIT](LICENSE).
