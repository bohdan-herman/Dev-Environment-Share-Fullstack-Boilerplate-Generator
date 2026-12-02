# Changelog

Přehled změn podle výstupů projektu. Formát vychází z [Keep a Changelog](https://keepachangelog.com/cs/1.1.0/).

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

### Kvalita

- 348 testů backendu (pytest), 258 testů frontendu (Vitest), 3 end-to-end scénáře (Playwright).
- GitHub Actions: lint, typy, testy, migrace a end-to-end testy při každém pushi.
- Skript s ukázkovými daty (`backend/scripts/seed.py`).
