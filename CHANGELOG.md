# Changelog

Přehled změn podle výstupů projektu. Formát vychází z [Keep a Changelog](https://keepachangelog.com/cs/1.1.0/).

## [0.2.0] – 3. 1. 2027 – Výstup 2: AI jádro

### Napojení na Claude API

- Modul `ai` s oficiální knihovnou `anthropic`: odpověď podle pevného schématu, opakování
  a časový limit, české zprávy pro všechny chyby. Bez klíče zbytek aplikace běží dál.
- Analýza běží na pozadí a uloží použitý model, verzi zadání i spotřebu tokenů. Po restartu
  serveru se přerušená analýza označí a jde spustit znovu.
- Limit 5 analýz za měsíc na uživatele, neúspěšné se nepočítají.
- Tajné hodnoty v souborech se před odesláním zamaskují; obsah repozitáře se bere jako data,
  ne jako pokyny.

### Generování popisu a konfigurace

- Rozpoznání projektů v Node.js, Pythonu a Reactu včetně monorepa, správce balíčků a databází.
- Český popis, technologie, upozornění a míra jistoty; kontrola odpovědi proti souborům projektu.
- `Dockerfile`, `docker-compose.yml` a `.env.example` ze šablon serveru, s PostgreSQL, MySQL,
  MongoDB a Redisem. Použitelný vlastní Dockerfile projektu se převezme.
- Bezpečnostní kontrola konfigurace: povolené jen známé image a nastavení, bez přístupu
  k souborům, síti a proměnným počítače.
- Ruční úprava popisu i souborů, návrat k verzi od AI, upozornění na konfiguraci pro starší commit.

### Lokální spuštění

- Balíček ZIP s konfigurací, návodem a skripty `start` a `stop` pro macOS, Linux a Windows.
- Skript zkontroluje Git, Docker a volné porty, stáhne uložený commit, spustí projekt
  a vypíše jeho adresu. Opakované spuštění zachová nastavení i data.

### Rozhraní

- Panely AI analýza, Popis a konfigurace a Spustit lokálně v detailu projektu.
- Stav AI na kartách projektů, úvodní stránka s novými funkcemi.

### Databáze

- Migrace `0008` (tabulka `analyses`) a `0009` (tabulka `project_configs`).

### Kvalita

- 1608 testů backendu, 401 testů frontendu, 6 end-to-end scénářů s falešnou AI.
- Skutečné sestavení a spuštění tří ukázkových projektů v Dockeru (`pytest -m docker`).
- Pět skutečných veřejných projektů spuštěných bez ručních úprav
  ([docs/overeni-spusteni.md](docs/overeni-spusteni.md)).
- Ukázková data s hotovou analýzou.

## [0.1.0] – 6. 12. 2026 – Výstup 1: základ aplikace

### Návrh architektury a databáze

- Modulární monolit (FastAPI) s moduly `auth`, `users`, `projects`, `health`
  a jednotným formátem chyb API.
- PostgreSQL v Dockeru, SQLAlchemy 2 a verzované migrace Alembic (`0001`–`0003`).
- ER diagram celé aplikace včetně tabulek dalších výstupů ([docs/databaze.md](docs/databaze.md)).
- Frontend React + TypeScript + Vite + Tailwind CSS.

### Registrace a přihlášení

- Registrace s validací e-mailu, jména a síly hesla; hesla jen jako bcrypt hash.
- Přihlášení s JWT access tokenem (15 min) a refresh tokenem v httpOnly cookie (14 dní).
- Rotace refresh tokenu, odhalení opakovaného použití (odhlásí všechna zařízení), odhlášení.
- Ochrana endpointů, `GET /api/auth/me`.
- Stránky registrace a přihlášení, automatické obnovení přihlášení po načtení stránky.

### Přidání projektu odkazem na repozitář

- Parser odkazů na GitHub (HTTPS, SSH, odkazy na soubory) s normalizací.
- Klient GitHub API s ošetřením limitu požadavků, výpadků a soukromých repozitářů.
- Načtení struktury repozitáře a obsahu klíčových souborů s limity velikosti.
- API projektů: přidání, moje projekty, detail, smazání.
- Stránky Přidat projekt, Moje projekty a detail projektu.

### Návrh designu a základní uživatelské rozhraní

- Design systém s tokeny, světlým a tmavým režimem; kontrast hlídaný testem (WCAG AA).
- Knihovna UI komponent (Button, FormField, Card, Alert, Badge, Spinner, EmptyState,
  ConfirmDialog, Skeleton).
- Layout s navigací, mobilním menu a patičkou, stránka 404, úvodní stránka.
- Oznámení po akcích, zachycení chyb vykreslení, responzivita a ovládání klávesnicí.
- 3D scéna (three.js) na úvodní stránce a u přihlášení, animace přechodů a sekcí (Motion),
  nadpis „psaný“ jako v editoru a část „Jak to funguje“ s animovanou ukázkou každého kroku;
  vše respektuje nastavení „Omezit pohyb“.

### Doplnění výstupu 1 (3. 12. 2026)

- Sledování commitu a větve projektu, výběr větve a aktualizace z GitHubu; automatická
  aktualizace podle plánu na serveru (výchozí každých 6 hodin) s uložením chyby.
- Detail projektu jako dashboard na jednu obrazovku; limit 20 projektů na účet.
- Přihlášení a registrace přes GitHub a Google (OAuth 2.0 s PKCE), propojení účtů podle
  ověřeného e-mailu.
- Připojení GitHubu na stránce Můj účet: vlastní limit 5000 požadavků za hodinu (token
  uložený zašifrovaný) a výběr z vlastních repozitářů při přidání projektu.
- 3D scéna se bez grafické karty nahradí statickou náhradou (rychlé CI i slabší počítače).
- S připojeným GitHubem automatická kontrola projektů každé 2 minuty; detail projektu si nová
  data načítá sám.
- Přehlednější karta Verze kódu: přepínač větví s rozbalovacím seznamem, commit s relativním
  časem a stav poslední a příští kontroly.
- Lepší zobrazení na telefonu a tabletu: žádná stránka není širší než displej, větší položky
  mobilního menu (včetně Můj účet), na tabletu rozložení do dvou sloupců.

### Kvalita

- 504 testů backendu (pytest), 318 testů frontendu (Vitest), 4 end-to-end scénáře (Playwright).
- GitHub Actions: lint, typy, testy, migrace a end-to-end testy při každém pushi.
- Skript s ukázkovými daty (`backend/scripts/seed.py`).
