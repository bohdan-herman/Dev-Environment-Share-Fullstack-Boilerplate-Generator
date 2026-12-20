# Návrh databáze

Aplikace používá jednu relační databázi **PostgreSQL**. K datům přistupuje backend přes
**SQLAlchemy 2.0** a změny schématu se provádějí verzovanými migracemi **Alembic**.

Dokument popisuje návrh celé databáze. Tabulky jsou vytvářeny postupně podle výstupů –
u každé je uvedeno, ve kterém výstupu vzniká.

## 1. ER diagram

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "má"
    users ||--o{ oauth_accounts : "přihlašuje se přes"
    users ||--o{ projects : "přidává"
    users ||--o{ analyses : "spouští"
    users ||--o{ ratings : "hodnotí"
    users ||--o{ comments : "píše"
    users ||--o| subscriptions : "platí"
    users ||--o{ runs : "spouští"
    projects |o--o{ analyses : "má"
    projects ||--o| project_configs : "má"
    analyses |o--o| project_configs : "vytvořila"
    projects ||--o{ ratings : "má"
    projects ||--o{ comments : "má"
    projects ||--o{ runs : "má"

    users {
        uuid id PK
        varchar email UK "unikátní bez ohledu na velikost písmen"
        varchar username UK "unikátní bez ohledu na velikost písmen"
        varchar password_hash "pouze hash; null = jen GitHub/Google"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }
    oauth_accounts {
        uuid id PK
        uuid user_id FK
        varchar provider "github / google"
        varchar provider_user_id "UK spolu s provider"
        varchar email
        varchar login
        timestamptz last_login_at
        text access_token_encrypted "token GitHubu (zašifrovaný)"
        varchar token_scope
        timestamptz token_updated_at
        timestamptz created_at
    }
    refresh_tokens {
        uuid id PK
        uuid user_id FK
        varchar token_hash UK
        timestamptz expires_at
        timestamptz revoked_at "null = platný"
        timestamptz created_at
    }
    projects {
        uuid id PK
        uuid owner_id FK
        varchar repo_url "kanonický odkaz na repozitář"
        varchar repo_owner
        varchar repo_name
        varchar default_branch
        varchar branch "sledovaná větev"
        varchar commit_sha "commit načtené struktury"
        varchar commit_message
        varchar commit_author
        timestamptz commit_date
        timestamptz synced_at "poslední načtení z GitHubu"
        varchar sync_error "chyba automatické aktualizace"
        text description
        varchar primary_language
        varchar license_spdx "např. MIT, null = neuvedena"
        int stars
        jsonb file_tree "struktura repozitáře"
        jsonb key_files "obsah klíčových souborů"
        boolean tree_truncated "strom je neúplný"
        varchar status "draft / published"
        timestamptz created_at
        timestamptz updated_at
    }
    analyses {
        uuid id PK
        uuid project_id FK "null = projekt byl smazán"
        uuid user_id FK
        varchar status "pending / running / succeeded / failed"
        varchar commit_sha "commit, ze kterého analýza vznikla"
        varchar model
        varchar prompt_version
        jsonb result "popis a údaje pro konfiguraci"
        varchar error_code
        int input_tokens
        int output_tokens
        timestamptz created_at
        timestamptz started_at
        timestamptz finished_at
    }
    project_configs {
        uuid id PK
        uuid project_id FK, UK
        uuid analysis_id FK "analýza, ze které vznikla"
        varchar commit_sha
        text description
        jsonb files "Dockerfile, docker-compose.yml…"
        boolean is_edited "autor ji ručně upravil"
        timestamptz created_at
        timestamptz updated_at
    }
    ratings {
        uuid user_id PK, FK
        uuid project_id PK, FK
        smallint value "1 až 5"
        timestamptz created_at
    }
    comments {
        uuid id PK
        uuid project_id FK
        uuid user_id FK
        text body
        timestamptz created_at
    }
    subscriptions {
        uuid id PK
        uuid user_id FK, UK
        varchar stripe_customer_id
        varchar stripe_subscription_id
        varchar status
        timestamptz current_period_end
    }
    runs {
        uuid id PK
        uuid project_id FK
        uuid user_id FK
        varchar container_id
        varchar status
        timestamptz started_at
        timestamptz expires_at
    }
```

## 2. Přehled tabulek

| Tabulka | Obsah | Výstup | Etapa |
|---|---|---|---|
| `users` | uživatelské účty | 1 | 6 |
| `projects` | projekty přidané odkazem na repozitář | 1 | 6 (základ), 20 (metadata, migrace 0003) |
| `refresh_tokens` | refresh tokeny pro obnovení přihlášení | 1 | 14 (migrace 0002) |
| `analyses` | běh a výsledek AI analýzy, počítají se do měsíčního limitu | 2 | 5 (migrace 0008) |
| `project_configs` | aktuální popis a konfigurace projektu, včetně ručních úprav | 2 | 15 (migrace 0009) |
| `ratings` | hodnocení projektu 1–5 hvězdičkami | 3 | – |
| `comments` | komentáře k projektům | 3 | – |
| `subscriptions` | předplatné přes Stripe | 3 | – |
| `runs` | spuštění projektu v kontejneru na serveru | 4 | – |

## 3. Tabulky výstupu 1

### `users`

| Sloupec | Typ | Omezení | Popis |
|---|---|---|---|
| `id` | `uuid` | PK | identifikátor uživatele |
| `email` | `varchar(255)` | NOT NULL, unikátní index na `lower(email)` | přihlašovací e-mail |
| `username` | `varchar(50)` | NOT NULL, unikátní index na `lower(username)` | veřejné jméno |
| `password_hash` | `varchar(255)` | | hash hesla (bcrypt); `NULL` = účet jen přes GitHub/Google |
| `is_active` | `boolean` | NOT NULL, výchozí `true` | zablokovaný účet se nemůže přihlásit |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas registrace |
| `updated_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas poslední změny |

### `projects`

| Sloupec | Typ | Omezení | Popis |
|---|---|---|---|
| `id` | `uuid` | PK | identifikátor projektu |
| `owner_id` | `uuid` | NOT NULL, FK → `users.id`, `ON DELETE CASCADE` | autor projektu |
| `repo_url` | `varchar(500)` | NOT NULL | kanonický odkaz `https://github.com/vlastnik/repozitar` |
| `repo_owner` | `varchar(100)` | NOT NULL | vlastník repozitáře na GitHubu |
| `repo_name` | `varchar(100)` | NOT NULL | název repozitáře |
| `default_branch` | `varchar(255)` | NOT NULL | výchozí větev repozitáře na GitHubu |
| `branch` | `varchar(255)` | NOT NULL, výchozí = `default_branch` | větev, kterou projekt sleduje |
| `commit_sha` | `varchar(40)` | | commit, ze kterého je načtená struktura; `NULL` = prázdný repozitář nebo zatím neznámý |
| `commit_message` | `varchar(500)` | | první řádek zprávy commitu |
| `commit_author` | `varchar(255)` | | autor commitu |
| `commit_date` | `timestamptz` | | datum commitu |
| `synced_at` | `timestamptz` | NOT NULL, výchozí `now()` | kdy se projekt naposledy načetl z GitHubu |
| `sync_error` | `varchar(255)` | | proč selhala poslední automatická aktualizace; `NULL` = v pořádku |
| `description` | `text` | | popis z GitHubu |
| `primary_language` | `varchar(100)` | | hlavní jazyk podle GitHubu |
| `license_spdx` | `varchar(100)` | | licence (např. `MIT`), `NULL` = neuvedena |
| `stars` | `integer` | NOT NULL, výchozí `0`, `CHECK stars >= 0` | počet hvězd na GitHubu |
| `file_tree` | `jsonb` | NOT NULL, výchozí `[]` | struktura repozitáře (max. 2000 položek) |
| `key_files` | `jsonb` | NOT NULL, výchozí `[]` | obsah klíčových souborů (README, package.json…) |
| `tree_truncated` | `boolean` | NOT NULL, výchozí `false` | strom je neúplný (velký repozitář) |
| `status` | `varchar(20)` | NOT NULL, výchozí `draft`, `CHECK IN ('draft', 'published')` | `draft` vidí jen autor, `published` je ve feedu |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas přidání |
| `updated_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas poslední změny |

Unikátní index `uq_projects_owner_repo_url` na (`owner_id`, `lower(repo_url)`) – jeden uživatel
nemůže přidat stejný repozitář dvakrát. Různí uživatelé ho přidat mohou.

Tvar položek v `file_tree` a `key_files`:

```json
{"path": "backend/Dockerfile", "type": "file", "size": 1771}
{"path": "README.md", "size": 3193, "content": "# …", "truncated": false, "skipped": null}
```

### `oauth_accounts`

Propojení uživatele s účtem na GitHubu nebo Googlu. Jeden uživatel může mít oba.

| Sloupec | Typ | Omezení | Popis |
|---|---|---|---|
| `id` | `uuid` | PK | identifikátor |
| `user_id` | `uuid` | NOT NULL, FK → `users.id`, `ON DELETE CASCADE`, index | uživatel |
| `provider` | `varchar(20)` | NOT NULL, `CHECK IN ('github', 'google')` | poskytovatel |
| `provider_user_id` | `varchar(255)` | NOT NULL | stálé ID účtu u poskytovatele |
| `email` | `varchar(255)` | | ověřený e-mail u poskytovatele (při posledním přihlášení) |
| `login` | `varchar(255)` | | přezdívka u poskytovatele |
| `last_login_at` | `timestamptz` | | poslední přihlášení tímto účtem |
| `access_token_encrypted` | `text` | | přístupový token připojeného GitHubu, zašifrovaný (Fernet); `NULL` = nepřipojeno |
| `token_scope` | `varchar(255)` | | oprávnění tokenu (`read:user,user:email`) |
| `token_updated_at` | `timestamptz` | | kdy byl GitHub připojen |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas propojení |

Unikátní dvojice (`provider`, `provider_user_id`). Uživatel vytvořený přes OAuth nemá heslo
(`users.password_hash` je `NULL`) a heslem se přihlásit nemůže.

### `refresh_tokens`

| Sloupec | Typ | Omezení | Popis |
|---|---|---|---|
| `id` | `uuid` | PK | identifikátor tokenu |
| `user_id` | `uuid` | NOT NULL, FK → `users.id`, `ON DELETE CASCADE` | vlastník tokenu |
| `token_hash` | `varchar(64)` | NOT NULL, unikátní | SHA-256 hash tokenu (samotný token se neukládá) |
| `expires_at` | `timestamptz` | NOT NULL | konec platnosti (14 dní) |
| `revoked_at` | `timestamptz` | | čas zneplatnění (rotace, odhlášení), `NULL` = platný |
| `replaced_by_id` | `uuid` | FK → `refresh_tokens.id`, `ON DELETE SET NULL` | nástupce po rotaci |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas vydání |

## 4. Tabulky výstupu 2 (návrh)

### `analyses`

| Sloupec | Typ | Omezení | Popis |
|---|---|---|---|
| `id` | `uuid` | PK | identifikátor analýzy |
| `project_id` | `uuid` | FK → `projects.id`, `ON DELETE SET NULL`, index | projekt; `NULL` = už smazaný |
| `user_id` | `uuid` | NOT NULL, FK → `users.id`, `ON DELETE CASCADE` | kdo analýzu spustil |
| `status` | `varchar(20)` | NOT NULL, výchozí `pending`, `CHECK` na čtyři stavy | `pending`, `running`, `succeeded`, `failed` |
| `commit_sha` | `varchar(40)` | | commit, ze kterého analýza vznikla |
| `model` | `varchar(100)` | NOT NULL | použitý model Claude |
| `prompt_version` | `varchar(20)` | NOT NULL | verze promptu (pro porovnání výsledků) |
| `result` | `jsonb` | `CHECK`: vyplněný právě u `succeeded` | popis a údaje pro konfiguraci |
| `error_code` | `varchar(50)` | `CHECK`: vyplněný právě u `failed` | důvod neúspěchu, např. `ai_timeout` |
| `input_tokens` | `integer` | NOT NULL, výchozí `0`, `CHECK (>= 0)` | spotřeba na vstupu |
| `output_tokens` | `integer` | NOT NULL, výchozí `0`, `CHECK (>= 0)` | spotřeba na výstupu |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas požadavku |
| `started_at` | `timestamptz` | | začátek zpracování |
| `finished_at` | `timestamptz` | `CHECK`: vyplněný právě u `succeeded` a `failed` | konec zpracování |

Index na (`user_id`, `created_at`) slouží k počítání měsíčního limitu.

### `project_configs`

| Sloupec | Typ | Omezení | Popis |
|---|---|---|---|
| `id` | `uuid` | PK | identifikátor |
| `project_id` | `uuid` | NOT NULL, unikátní, FK → `projects.id`, `ON DELETE CASCADE` | projekt (nejvýše jedna konfigurace) |
| `analysis_id` | `uuid` | FK → `analyses.id`, `ON DELETE SET NULL` | analýza, ze které konfigurace vznikla |
| `commit_sha` | `varchar(40)` | | commit, pro který konfigurace platí |
| `description` | `text` | NOT NULL | popis projektu v češtině |
| `files` | `jsonb` | NOT NULL, výchozí `[]` | soubory konfigurace, prázdné = projekt nejde spustit |
| `is_edited` | `boolean` | NOT NULL, výchozí `false` | autor konfiguraci ručně upravil |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas vytvoření |
| `updated_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas poslední změny |

Tvar položek v `files`:

```json
{"path": "docker-compose.yml", "content": "services:\n  app:\n    build: .\n"}
```

## 5. Rozhodnutí

- **UUID jako primární klíč** – identifikátory v adresách (`/projects/{id}`) nejdou uhodnout
  postupným zvyšováním čísla.
- **Unikátnost e-mailu bez ohledu na velikost písmen** – funkční unikátní index na `lower(email)`
  zajistí, že `Jan@Example.cz` a `jan@example.cz` nemohou být dva různé účty, i kdyby aplikace
  e-mail zapomněla normalizovat.
- **`ON DELETE CASCADE`** – se smazáním účtu se smažou i jeho projekty (právo na výmaz podle GDPR).
- **`timestamptz`** – všechny časy se ukládají včetně časového pásma (v UTC).
- **JSONB pro strukturu repozitáře** – strom souborů má proměnlivý tvar a čte se vždy celý, není
  potřeba ho rozkládat do samostatných tabulek.
- **Jednotné pojmenování omezení** (`pk_`, `fk_`, `uq_`, `ix_`) – nastavené v `Base.metadata`,
  migrace jsou díky tomu předvídatelné.
- **Limit analýz** se nepočítá zvláštním sloupcem – počet záznamů v `analyses` za aktuální měsíc
  se porovná s limitem (5 zdarma, od výstupu 3 25 s předplatným). Neúspěšné analýzy se nepočítají.
- **Smazání projektu analýzy nesmaže** (`ON DELETE SET NULL`) – jinak by šlo limit obejít smazáním
  a novým přidáním projektu. Se smazáním účtu zmizí i analýzy.
- **Jedna běžící analýza na projekt** – hlídá ji částečný unikátní index na `project_id` pro stavy
  `pending` a `running`, takže ji neobejdou ani souběžné požadavky.
- **Výsledek AI a konfigurace jsou oddělené** – `analyses.result` se nemění, ruční úpravy jdou do
  `project_configs`. Autor se tak může vždy vrátit k verzi od AI. Nová analýza ručně upravenou
  konfiguraci (`is_edited`) nepřepíše.

## 6. Migrace

| Migrace | Obsah |
|---|---|
| `0001` | uživatelé a projekty (základ) |
| `0002` | refresh tokeny |
| `0003` | metadata projektu, struktura a klíčové soubory, stav |
| `0004` | sledovaná větev a commit projektu, čas poslední aktualizace |
| `0005` | chyba poslední automatické aktualizace |
| `0006` | přihlášení přes OAuth: tabulka `oauth_accounts`, účty bez hesla |
| `0007` | připojený GitHub: zašifrovaný token u propojeného účtu |
| `0008` | AI analýzy: tabulka `analyses` |
| `0009` | konfigurace projektu: tabulka `project_configs` |

```bash
cd backend
alembic upgrade head          # aplikace všech migrací
alembic downgrade -1          # vrácení poslední migrace
alembic revision --autogenerate -m "popis"   # nová migrace podle změn v modelech
```
