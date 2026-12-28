# Dev Environment Share + Fullstack Boilerplate Generator

[![CI](https://github.com/bohdan-herman/Dev-Environment-Share-Fullstack-Boilerplate-Generator/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/bohdan-herman/Dev-Environment-Share-Fullstack-Boilerplate-Generator/actions/workflows/ci.yml)

Webová aplikace, která vývojářům usnadní přípravu, spuštění a sdílení vývojových prostředí.
Uživatel vloží odkaz na veřejný repozitář, aplikace načte jeho popis, licenci, strukturu
a soubory potřebné ke spuštění a umělá inteligence (Claude) z nich připraví český popis
a konfiguraci pro Docker. Projekt pak jde na vlastním počítači spustit jedním příkazem.
V dalších výstupech přibude komunita a generátor nových projektů dostupný bez registrace.

Studentský projekt předmětu STP, Smíchovská střední škola, školní rok 2026/2027.

## Stav projektu

| Výstup | Obsah | Termín | Stav |
|---|---|---|---|
| **1 – základ aplikace** | architektura, databáze, registrace a přihlášení, přidání projektu odkazem, design a UI | 6. 12. 2026 | ✅ hotovo |
| 2 – AI jádro | napojení na Claude API, generování popisu a konfigurace, lokální spuštění | 3. 1. 2027 | ✅ hotovo |
| 3 – komunita, generátor, předplatné | feed, hodnocení, komentáře, generátor boilerplate, Stripe | 21. 2. 2027 | připravuje se |
| 4 – spouštění na serveru a nasazení | izolované kontejnery, nasazení na Netlify a VPS | 4. 4. 2027 | připravuje se |

Změny jednotlivých výstupů popisuje [CHANGELOG.md](CHANGELOG.md).

### Co umí výstup 2

- **AI analýza projektu** – Claude přečte strukturu a klíčové soubory repozitáře a připraví český
  popis, seznam technologií a konfiguraci. Běží na pozadí, stránka ukazuje průběh. Podporuje
  projekty v Node.js, Pythonu a Reactu, i s databází nebo více částmi.
- **Konfigurace ke spuštění** – `Dockerfile`, `docker-compose.yml` a `.env.example` skládá server
  z vlastních šablon podle údajů od AI. Autor je může upravit a kdykoli se vrátit k verzi od AI.
- **Spuštění jedním příkazem** – balíček ZIP se skripty pro macOS, Linux i Windows zkontroluje
  prostředí, stáhne přesně tu verzi kódu, pro kterou konfigurace vznikla, a spustí ji v Dockeru.
- **Bezpečnost** – tajné hodnoty se před odesláním do AI zamaskují. Konfigurace smí obsahovat jen
  povolená nastavení, takže se kontejner nedostane k souborům ani síti počítače.
- **Hlídání nákladů a verzí** – 5 analýz za měsíc na uživatele, upozornění na konfiguraci pro
  starší verzi kódu.

### Co umí výstup 1

- **Registrace a přihlášení** – e-mailem a heslem (bcrypt, krátkodobý JWT access token, refresh
  token v httpOnly cookie s rotací a odhalením zneužití) nebo **přes GitHub či Google**
  (OAuth 2.0 s PKCE). Účty se propojí podle ověřeného e-mailu. Po přihlášení rovnou Moje projekty.
- **Přidání projektu odkazem** – přijme odkaz v různých tvarech (i SSH nebo odkaz na soubor),
  ověří repozitář přes GitHub API, uloží metadata (jazyk, licence, hvězdy), strukturu a obsah
  klíčových souborů (README, `package.json`, `requirements.txt`, Dockerfile…). S připojeným
  GitHubem lze vybrat z vlastních repozitářů. Nejvýše 20 projektů na účet.
- **Verze kódu** – projekt sleduje větev a její commit (SHA, zpráva, autor, datum), větev jde
  přepnout a projekt aktualizovat z GitHubu. **Automatická aktualizace** na serveru: s připojeným
  GitHubem každé 2 minuty, jinak každých 6 hodin; chyba (např. smazaný repozitář) se ukáže.
- **Detail projektu jako dashboard** – údaje, verze kódu, klíčové soubory a strom souborů na
  jedné obrazovce; stránka si nová data načítá sama.
- **Můj účet** – profil a připojení GitHubu: požadavky jdou z vlastního limitu 5000/h (token
  uložený zašifrovaný), ukazuje zbývající limit.
- **Uživatelské rozhraní** – vlastní design systém, světlý a tmavý režim, 3D scéna (three.js),
  animace, mobilní zobrazení, ovládání klávesnicí, kontrast textu podle WCAG AA, respektuje
  „Omezit pohyb“.

## Technologie

| Část | Technologie |
|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, React Router, Motion (animace), three.js + React Three Fiber (3D) |
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic, httpx (GitHub API, OAuth), cryptography (šifrování tokenů) |
| Umělá inteligence | Claude API (`claude-sonnet-5-6`), oficiální knihovna `anthropic` |
| Databáze | PostgreSQL 16 (Docker) |
| Testy | pytest, Vitest + Testing Library, Playwright (end-to-end) |
| Kvalita | Ruff, oxlint, Prettier, GitHub Actions |

Podrobný návrh je v [docs/architektura.md](docs/architektura.md),
[docs/databaze.md](docs/databaze.md) a [docs/design.md](docs/design.md). Jak dopadlo spuštění
pěti skutečných projektů, popisuje [docs/overeni-spusteni.md](docs/overeni-spusteni.md).

## Struktura repozitáře

```
backend/             serverová část (FastAPI)
  app/core/          konfigurace, databáze, bezpečnost, chyby
  app/modules/       moduly: auth, oauth, github_account, users, projects, ai, project_config,
                     runner, health
  alembic/           migrace databáze
  scripts/           pomocné skripty (ukázková data, vytvoření databáze, ruční aktualizace)
  tests/             testy (pytest)
frontend/            webové rozhraní (React)
  src/components/ui/ knihovna UI komponent
  src/features/      funkční celky (auth, projects, ai, config, run, github, home…)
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
python scripts/seed.py          # volitelně: ukázkový uživatel, projekty a hotové AI analýzy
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
Přihlášení přes GitHub a Google i AI analýza jsou popsané níže (lze je vyzkoušet i bez klíčů
s `OAUTH_FAKE=true` a `AI_FAKE=true`).

## Testy

```bash
# backend (běžící databáze z docker compose)
cd backend && pytest

# skutečné spuštění tří ukázkových projektů (běžící Docker a internet, několik minut)
cd backend && pytest -m docker

# frontend – jednotkové testy, lint, typy
cd frontend && npm test && npm run lint && npm run typecheck

# end-to-end testy ve skutečném prohlížeči (spustí si backend i frontend samy)
cd frontend && npx playwright install chromium && npm run test:e2e
```

End-to-end testy používají vlastní databázi `devshare_e2e`, falešný GitHub, falešnou AI a falešné
poskytovatele přihlášení, takže nepotřebují internet ani klíče. Stejné kontroly spouští
GitHub Actions při každém pushi, jen skutečné spouštění v Dockeru se pouští ručně.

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
| `ANTHROPIC_API_KEY` | prázdné | klíč ke Claude API pro AI analýzu; bez něj zbytek aplikace běží |
| `AI_MODEL` | `claude-sonnet-5-6` | model Claude (určuje kvalitu a cenu analýzy) |
| `AI_EFFORT` | `medium` | jak důkladně model přemýšlí: `low`, `medium`, `high`, `xhigh`, `max` |
| `AI_MAX_OUTPUT_TOKENS` | `16000` | strop délky jedné odpovědi (chrání před náklady) |
| `AI_TIMEOUT_SECONDS` | `180` | nejdelší čekání na Claude při jedné analýze, včetně opakovaných pokusů |
| `AI_MAX_ANALYSES_PER_MONTH` | `5` | kolik analýz smí uživatel spustit za měsíc (neúspěšné se nepočítají) |
| `AI_FAKE` | `false` | falešná AI pro vývoj a testy (v produkci zakázaná) |

## AI analýza a spuštění projektu

**Klíč:** v [Claude Console](https://platform.claude.com/settings/keys) vytvořte API klíč, vložte
ho do `ANTHROPIC_API_KEY` v `.env` a restartujte backend. Volání jsou placená, potřebujete tedy
kredit. Bez klíče běží zbytek aplikace beze změny. S `AI_FAKE=true` jde celý postup vyzkoušet
zdarma, výsledkem jsou ale předem připravená data.

**Náklady** určuje model (`AI_MODEL`), důkladnost (`AI_EFFORT`) a velikost repozitáře. Claude
Sonnet 5.6 stojí 2 $ za milion vstupních a 10 $ za milion výstupních tokenů. Jedna analýza vyšla
při měření na 0,02 $ (malý projekt) až 0,09 $ (velké monorepo) a trvala 7 až 23 sekund. Útratu
omezuje délka vstupu i odpovědi, limit analýz na uživatele a nejvýše tři analýzy najednou.
Celkový strop útraty nastavte v Claude Console.

**Postup:**

1. V detailu vlastního projektu klikněte na **Analyzovat**.
2. Zkontrolujte popis a konfiguraci, případně je upravte.
3. V části **Spustit lokálně** stáhněte balíček a rozbalte ho.
4. Ve složce balíčku spusťte `sh start.sh` (macOS, Linux) nebo
   `powershell -ExecutionPolicy Bypass -File start.ps1` (Windows).
5. Otevřete adresu, kterou skript vypíše. Projekt ukončí `stop.sh` nebo `stop.ps1`.

Ke spuštění je potřeba Docker (Compose alespoň 2.24) a Git. Spouštíte cizí kód: běží v Dockeru
odděleně od vašich souborů, přesto spouštějte jen projekty, kterým věříte.

## Přihlášení přes GitHub a Google

Tlačítka „Pokračovat přes GitHub / Google“ se zobrazí, jen když má server nastavené klíče.
Lokálně lze vše vyzkoušet i bez klíčů s `OAUTH_FAKE=true` (přihlásí ukázkového uživatele).

**GitHub** – <https://github.com/settings/developers> → *OAuth Apps* → *New OAuth App*:

| Pole | Hodnota (lokálně) |
|---|---|
| Application name | např. `Dev Env Share (lokálně)` |
| Homepage URL | `http://localhost:5173` |
| Redirect URI (dříve *Authorization callback URL*) | `http://localhost:5173/api/auth/oauth/github/callback` |
| Expire user access tokens | **vypnout** (aplikace zatím tokeny neobnovuje – po 8 h by se GitHub odpojil) |

Po *Register application* zkopírujte Client ID, vygenerujte Client secret (GitHub ho ukáže jen
jednou) a vložte je do `GITHUB_OAUTH_CLIENT_ID` a `GITHUB_OAUTH_CLIENT_SECRET`.

**Google** – v <https://console.cloud.google.com> vytvořte projekt, pak v
[Google Auth Platform](https://console.cloud.google.com/auth/overview):

1. *Get started* – název aplikace, e-mail podpory, *Audience: External*, kontaktní e-mail.
2. *Audience → Test users* – přidejte e-maily, které se smí přihlásit (v režimu *Testing* jen ty).
3. *Clients → Create client* – typ *Web application*, *Authorized redirect URIs*:
   `http://localhost:5173/api/auth/oauth/google/callback`.

Client ID (`….apps.googleusercontent.com`) a secret (`GOCSPX-…`) vložte do
`GOOGLE_OAUTH_CLIENT_ID` a `GOOGLE_OAUTH_CLIENT_SECRET`. Nakonec `OAUTH_FAKE=false` a restart
backendu. V produkci se místo `http://localhost:5173` použije adresa nasazené aplikace
(`OAUTH_REDIRECT_BASE_URL`).

Aplikace žádá jen o identitu a e-mail. Účet se propojí podle **ověřeného** e-mailu: kdo už má účet
se stejným e-mailem, přihlásí se do něj; jinak vznikne nový účet bez hesla.

### Připojený GitHub

Na stránce **Můj účet** lze připojit GitHub (při přihlášení přes GitHub se připojí sám).
Požadavky uživatele na GitHub pak jdou z jeho vlastního limitu 5000 za hodinu místo
sdíleného limitu serveru (bez `GITHUB_TOKEN` jen 60 za hodinu), jeho projekty se automaticky
kontrolují každé 2 minuty a při přidání projektu lze vybrat z vlastních veřejných repozitářů.
Token má jen oprávnění ke čtení profilu
a e-mailu, v databázi je zašifrovaný a odpojením se smaže. Používá stejnou OAuth App jako
přihlášení přes GitHub.

## Řešení problémů

- **GitHub vrací „omezil počet požadavků“** – bez tokenu povoluje GitHub 60 požadavků za hodinu
  pro celý server. Připojte GitHub na stránce Můj účet (vlastní limit), nebo vytvořte token na
  <https://github.com/settings/personal-access-tokens> (*Public repositories*, bez oprávnění)
  a vložte ho do `GITHUB_TOKEN` v `.env`.
- **Ukázkové projekty `demo/*` hlásí chybu automatické aktualizace** – skript `seed.py` je vytváří
  s falešným GitHubem, skutečné repozitáře s těmito názvy neexistují. Je to v pořádku; přidejte
  vlastní projekt nebo nastavte `AUTO_SYNC_ENABLED=false`. Ze stejného důvodu jejich balíček
  ke spuštění nestáhne žádný kód; spuštění si vyzkoušejte na vlastním projektu.
- **Automatickou aktualizaci chci spustit hned** – `python scripts/auto_sync.py` ve složce
  `backend` provede jedno kolo (jinak běží samo každých pár minut po startu backendu).
- **Analýzu nejde spustit, „AI analýza není na tomto serveru zapnutá“** – chybí
  `ANTHROPIC_API_KEY`, nebo se backend po změně `.env` nerestartoval.
- **„Server vyčerpal kredit“** – doplňte kredit v Claude Console, klíč se nemění.
- **Spuštěný projekt hlásí obsazený port** – do souboru `.env` vedle skriptu přidejte jiný port,
  přesný název proměnné vypíše skript i `NAVOD.txt`.
- **Port 8000 nebo 5173 je obsazený** – backend spusťte na jiném portu
  (`uvicorn app.main:app --port 8001`) a frontend s `VITE_BACKEND_URL=http://localhost:8001 npm run dev`.
- **Testy backendu hlásí chybu připojení** – zkontrolujte, že běží databáze: `docker compose ps`.

## Autor

Bohdan Herman, 3. A · konzultant Ing. Matěj Cajthaml · vedoucí práce Bc. Jan Tesař

## Licence

Projekt je zveřejněn pod licencí [MIT](LICENSE).
