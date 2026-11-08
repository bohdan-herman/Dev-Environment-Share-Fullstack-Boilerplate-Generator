# Návrh databáze

Aplikace používá jednu relační databázi **PostgreSQL**. K datům přistupuje backend přes
**SQLAlchemy 2.0** a změny schématu se provádějí verzovanými migracemi **Alembic**.

Dokument popisuje návrh celé databáze. Tabulky jsou vytvářeny postupně podle výstupů –
u každé je uvedeno, ve kterém výstupu vzniká.

## 1. ER diagram

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "má"
    users ||--o{ projects : "přidává"
    users ||--o{ analyses : "spouští"
    users ||--o{ ratings : "hodnotí"
    users ||--o{ comments : "píše"
    users ||--o| subscriptions : "platí"
    users ||--o{ runs : "spouští"
    projects ||--o{ analyses : "má"
    projects ||--o{ ratings : "má"
    projects ||--o{ comments : "má"
    projects ||--o{ runs : "má"

    users {
        uuid id PK
        varchar email UK "unikátní bez ohledu na velikost písmen"
        varchar username UK "unikátní bez ohledu na velikost písmen"
        varchar password_hash "pouze hash, nikdy heslo"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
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
        text description
        varchar primary_language
        varchar license_spdx "např. MIT, null = neuvedena"
        int stars
        jsonb file_tree "struktura repozitáře"
        jsonb key_files "obsah klíčových souborů"
        varchar status "draft / published"
        timestamptz created_at
        timestamptz updated_at
    }
    analyses {
        uuid id PK
        uuid project_id FK
        uuid user_id FK
        varchar model
        text generated_description
        jsonb generated_config
        int tokens_used
        timestamptz created_at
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
| `projects` | projekty přidané odkazem na repozitář | 1 | 6 (základ), 20 (metadata) |
| `refresh_tokens` | refresh tokeny pro obnovení přihlášení | 1 | 14 |
| `analyses` | výsledky AI analýzy – popis a konfigurace, počítají se do měsíčního limitu | 2 | – |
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
| `password_hash` | `varchar(255)` | NOT NULL | hash hesla (bcrypt) |
| `is_active` | `boolean` | NOT NULL, výchozí `true` | zablokovaný účet se nemůže přihlásit |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas registrace |
| `updated_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas poslední změny |

### `projects`

| Sloupec | Typ | Omezení | Popis |
|---|---|---|---|
| `id` | `uuid` | PK | identifikátor projektu |
| `owner_id` | `uuid` | NOT NULL, FK → `users.id`, `ON DELETE CASCADE` | autor projektu |
| `repo_url` | `varchar(500)` | NOT NULL | odkaz na veřejný repozitář |
| `created_at` | `timestamptz` | NOT NULL, výchozí `now()` | čas přidání |

Další sloupce `projects` (metadata repozitáře, struktura souborů, stav) přidá migrace v etapě 20.

## 4. Rozhodnutí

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
  se porovná s limitem podle předplatného (5 zdarma, 25 s předplatným).

## 5. Migrace

```bash
cd backend
alembic upgrade head          # aplikace všech migrací
alembic downgrade -1          # vrácení poslední migrace
alembic revision --autogenerate -m "popis"   # nová migrace podle změn v modelech
```
