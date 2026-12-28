# Architektura aplikace

Dokument popisuje návrh architektury aplikace **Dev Environment Share + Fullstack Boilerplate
Generator**: rozdělení na části, moduly serveru, hlavní toky dat a důvody výběru technologií.

## 1. Přehled

Aplikace se skládá ze tří částí:

| Část | Technologie | Úloha |
|---|---|---|
| **Frontend** | React, TypeScript, Tailwind CSS | webové rozhraní běžící v prohlížeči uživatele |
| **Backend** | Python, FastAPI | REST API, business logika, komunikace s externími službami |
| **Databáze** | PostgreSQL | trvalé uložení uživatelů, projektů a dalších dat |

Frontend komunikuje s backendem výhradně přes REST API ve formátu JSON pod prefixem `/api`.
Backend je jediná část, která přistupuje k databázi a k externím službám (GitHub API, Claude API,
Stripe, Docker).

```mermaid
flowchart LR
    U([Uživatel v prohlížeči]) --> FE[Frontend<br/>React + Tailwind]
    FE -- "REST API /api (JSON)" --> BE[Backend<br/>FastAPI]
    BE --> DB[(PostgreSQL)]
    BE --> GH[GitHub API]
    BE --> AI[Claude API]
    BE -.-> ST[Stripe]
    BE -.-> DK[Docker<br/>izolované kontejnery]
```

Plné čáry označují hotové části (výstupy 1 a 2). Přerušované čáry jsou části dalších výstupů:
Stripe ve výstupu 3 a kontejnery na serveru ve výstupu 4.

## 2. Modulární monolit

Backend je navržen jako **modulární monolit**: jeden serverový proces s jednou databází, jehož kód
je rozdělen do samostatných modulů. Každý modul má vlastní router (endpointy), schémata
(validace vstupů a výstupů), service vrstvu (logika) a modely (databázové tabulky).

**Proč ne mikroslužby:** projekt vyvíjí jeden vývojář a poběží na jednom serveru. Monolit je
jednodušší na vývoj, testování i nasazení, nepotřebuje komunikaci mezi službami ani více databází.
Díky rozdělení do modulů zůstává kód přehledný a v budoucnu lze modul případně oddělit.

### Moduly

| Modul | Odpovědnost | Výstup |
|---|---|---|
| `auth` | registrace, přihlášení, JWT tokeny, ochrana endpointů | 1 |
| `oauth` | přihlášení přes GitHub a Google | 1 |
| `users` | uživatelský účet a profil | 1 |
| `github_account` | připojený GitHub: vlastní limit a repozitáře uživatele | 1 |
| `projects` | přidání projektu odkazem, načtení metadat a struktury repozitáře | 1 |
| `ai` | napojení na Claude API, analýza repozitáře, generování popisu a konfigurace | 2 |
| `project_config` | aktuální popis a konfigurace projektu, ruční úpravy | 2 |
| `runner` | balíček pro lokální spuštění (výstup 2), spuštění v kontejneru na serveru (výstup 4) | 2, 4 |
| `feed` | veřejný feed, vyhledávání a filtry | 3 |
| `social` | hodnocení a komentáře | 3 |
| `generator` | generátor boilerplate z promptu a formuláře | 3 |
| `payments` | předplatné, platby přes Stripe, limity analýz | 3 |

```mermaid
flowchart TB
    subgraph core[core – sdílené jádro]
        CFG[config]
        DBS[database]
        SEC[security]
        ERR[errors]
    end
    subgraph modules[modules]
        AUTH[auth]
        OAUTH[oauth]
        USERS[users]
        GHA[github_account]
        PROJ[projects]
        AIM[ai]
        CONF[project_config]
        RUN[runner]
        FEED[feed]
        SOC[social]
        GEN[generator]
        PAY[payments]
    end
    AUTH --> USERS
    OAUTH --> USERS
    GHA --> OAUTH
    PROJ --> USERS
    AIM --> PROJ
    CONF --> AIM
    RUN --> CONF
    FEED --> PROJ
    SOC --> PROJ
    PAY --> USERS
    modules --> core
```

**Pravidla závislostí:**

- moduly smí používat sdílené jádro `core` (konfigurace, připojení k DB, bezpečnost, chyby),
- modul smí volat jiný modul jen přes jeho service vrstvu, nikdy přímo přes jeho router,
- `core` nezávisí na žádném modulu.

### Vrstvy uvnitř modulu

```mermaid
flowchart LR
    R[router.py<br/>HTTP endpointy] --> S[service.py<br/>logika]
    R --> SC[schemas.py<br/>Pydantic validace]
    S --> M[models.py<br/>SQLAlchemy tabulky]
    S --> EXT[klienti externích služeb]
```

## 3. Hlavní toky

### 3.1 Registrace a přihlášení

1. Uživatel odešle e-mail, uživatelské jméno a heslo na `POST /api/auth/register`.
2. Backend ověří vstup, heslo uloží pouze jako hash (bcrypt).
3. Při přihlášení (`POST /api/auth/login`) backend vydá krátkodobý **access token** (JWT) a
   dlouhodobý **refresh token** v cookie `HttpOnly`, ke kterému JavaScript nemá přístup.
4. Frontend posílá access token v hlavičce `Authorization: Bearer ...`; po jeho vypršení
   získá nový přes `POST /api/auth/refresh`.

### 3.1.1 Přihlášení přes GitHub a Google (OAuth 2.0)

```mermaid
sequenceDiagram
    actor U as Uživatel
    participant FE as Frontend
    participant BE as Backend (oauth)
    participant P as GitHub / Google
    participant DB as PostgreSQL

    U->>FE: Pokračovat přes GitHub
    FE->>BE: GET /api/auth/oauth/github/start?next=/projects
    BE-->>U: 302 na GitHub + cookie se state a PKCE
    U->>P: přihlásí se a povolí přístup
    P-->>U: 302 na /api/auth/oauth/github/callback?code&state
    U->>BE: callback (s cookie)
    BE->>BE: ověří state a cookie
    BE->>P: kód + PKCE verifier → access token
    BE->>P: identita a ověřený e-mail
    BE->>DB: najde / propojí / vytvoří uživatele
    BE-->>U: 302 na /projects + refresh token v cookie
```

- **state** v podepsané httpOnly cookie chrání proti podvrženému přihlášení (CSRF),
  **PKCE** zajistí, že kód z adresy nikdo jiný nevymění za token.
- Účet se propojí jen podle e-mailu, který poskytovatel **ověřil**; jinak by šlo převzít cizí účet.
- `next` smí být jen cesta v aplikaci (ochrana proti open redirect).
- Chyby (zrušení, vypršení, neověřený e-mail…) vrátí uživatele na `/login?oauth_error=<kód>`.
- Pro testy existují falešní poskytovatelé (`OAUTH_FAKE=true`), v produkci jsou zakázaní.

### 3.2 Přidání projektu odkazem na repozitář

```mermaid
sequenceDiagram
    actor U as Uživatel
    participant FE as Frontend
    participant BE as Backend (projects)
    participant GH as GitHub API
    participant DB as PostgreSQL

    U->>FE: vloží odkaz na repozitář
    FE->>BE: POST /api/projects {repo_url}
    BE->>BE: ověření přihlášení a normalizace odkazu
    BE->>GH: metadata repozitáře
    GH-->>BE: název, popis, jazyk, licence, výchozí větev
    BE->>GH: poslední commit sledované větve
    GH-->>BE: SHA, zpráva, autor, datum
    BE->>GH: strom souborů v tomto commitu a klíčové soubory
    GH-->>BE: README, package.json, requirements.txt…
    BE->>DB: uložení projektu (stav draft)
    BE-->>FE: 201 Created + detail projektu
    FE-->>U: zobrazí detail projektu
```

Uložená struktura a klíčové soubory slouží ve výstupu 2 jako vstup pro umělou inteligenci, takže
se repozitář nemusí stahovat znovu.

### 3.3 Sledování commitů a větví

Projekt si pamatuje sledovanou větev a commit (SHA), ze kterého je načtená jeho struktura –
strom se čte přímo podle SHA, takže struktura přesně odpovídá uloženému commitu.

| Endpoint | Co dělá |
|---|---|
| `GET /api/projects/{id}/branches` | větve repozitáře (výchozí první), čte se přímo z GitHubu |
| `POST /api/projects/{id}/sync` | načte poslední commit sledované větve; s `{"branch": "…"}` větev přepne (jen autor) |

Strukturu a klíčové soubory načte aktualizace znovu jen tehdy, když se commit změnil – jinak
obnoví jen metadata (popis, hvězdy…) a ušetří limit požadavků na GitHub. Cizí veřejné repozitáře
nelze sledovat přes webhooky (vyžadují práva správce repozitáře), proto se aktualizuje na vyžádání
a podle plánu.

### 3.4 Automatická aktualizace (plánovač)

Při startu backendu se spustí úloha ([`auto_sync.py`](../backend/app/modules/projects/auto_sync.py)),
která se každých nejvýše 10 minut probudí a znovu načte projekty, které se neaktualizovaly déle
než `AUTO_SYNC_INTERVAL_MINUTES` (výchozí 6 hodin) – nejstarší první, nejvýše
`AUTO_SYNC_BATCH_SIZE` najednou. Zátěž se tak rozloží v čase.

- Projekty autorů s **připojeným GitHubem** se kontrolují každé
  `AUTO_SYNC_CONNECTED_INTERVAL_MINUTES` (výchozí 2 minuty) – požadavky jdou z jejich vlastního
  limitu 5000/h (kontrola = 2 požadavky; 20 projektů ≈ 1200 požadavků za hodinu). Plánovač se pak
  probouzí každou minutu a detail projektu si nová data načítá sám (jednou za minutu).
- Běží-li víc procesů backendu, kolo provede jen jeden (zámek `pg_try_advisory_lock`).
- Omezí-li GitHub požadavky nebo je nedostupný, kolo skončí a zbytek počká na další.
- Zmizí-li repozitář nebo větev, uloží se chyba do `sync_error` (zobrazí se na detailu projektu)
  a projekt se zkusí znovu až po dalším intervalu. Úspěšná aktualizace chybu smaže.
- Limit GitHub API se počítá na token: bez tokenu 60 požadavků/h na IP serveru, se serverovým
  `GITHUB_TOKEN` 5000/h pro celý server. Kontrola projektu bez nového commitu stojí 2 požadavky.

### 3.5 Připojený GitHub a limit požadavků

Limit GitHub API se počítá na token. Bez tokenu má server 60 požadavků za hodinu, se serverovým
`GITHUB_TOKEN` 5000 za hodinu – obojí sdílí všichni uživatelé. Uživatel s **připojeným GitHubem**
má vlastních 5000 za hodinu.

- Token z přihlášení přes GitHub (nebo z připojení na stránce Můj účet: `POST /api/github/connect`
  → stejný callback v režimu *connect*) se uloží k propojenému účtu **zašifrovaný** (Fernet).
- Požadavky na GitHub za uživatele (přidání projektu, aktualizace, větve) jdou s jeho tokenem;
  automatická aktualizace používá token autora projektu, jinak sdílený limit.
- Odmítne-li GitHub token (uživatel ho zrušil), GitHub se automaticky odpojí.
- `GET /api/github/status` vrátí stav připojení a zbývající limit, `GET /api/github/repos`
  veřejné repozitáře uživatele, `DELETE /api/github/connection` GitHub odpojí.
- Oprávnění tokenu: jen `read:user user:email` – k soukromým repozitářům přístup nemá.

### 3.6 Limit projektů

Uživatel může mít nejvýše `MAX_PROJECTS_PER_USER` projektů (výchozí 20). Limit se kontroluje
před voláním GitHubu (`403 project_limit_reached`); řádek uživatele se při tom zamkne, takže ani
souběžná přidání limit nepřekročí. Aktuální stav vrací `GET /api/projects/quota`.

### 3.7 AI analýza repozitáře (výstup 2)

Analýza vytvoří z uložené struktury a klíčových souborů český popis projektu a konfiguraci ke
spuštění. Volání Claude API může trvat i desítky sekund, proto běží **na pozadí**: požadavek hned
vrátí `202 Accepted` a frontend se na stav průběžně ptá.

```mermaid
sequenceDiagram
    actor U as Autor projektu
    participant FE as Frontend
    participant BE as Backend (ai)
    participant DB as PostgreSQL
    participant AI as Claude API

    U->>FE: Analyzovat
    FE->>BE: POST /api/projects/{id}/analyses
    BE->>BE: ověří autora, limit a že analýza už neběží
    BE->>DB: analýza ve stavu pending
    BE-->>FE: 202 Accepted + id analýzy
    BE->>DB: stav running
    BE->>BE: sestaví vstup (výběr souborů, maskování tajných hodnot)
    BE->>AI: vstup + schéma výsledku
    AI-->>BE: strukturované údaje o projektu
    BE->>BE: kontrola údajů, soubory ze šablon, bezpečnostní kontrola
    BE->>DB: výsledek, spotřeba tokenů, stav succeeded
    loop dokud analýza běží
        FE->>BE: GET /api/projects/{id}/analyses/{analysis_id}
        BE-->>FE: stav, po dokončení výsledek
    end
    FE-->>U: popis a konfigurace
```

```mermaid
stateDiagram-v2
    [*] --> pending: požadavek přijat
    pending --> running: úloha začala
    running --> succeeded: výsledek uložen
    running --> failed: chyba AI nebo kontroly
    pending --> failed: restart serveru
    running --> failed: restart serveru
    succeeded --> [*]
    failed --> [*]
```

| Endpoint | Co dělá |
|---|---|
| `POST /api/projects/{id}/analyses` | spustí analýzu (jen autor, nejvýše jedna běžící na projekt) |
| `GET /api/projects/{id}/analyses` | historie analýz projektu |
| `GET /api/projects/{id}/analyses/{analysis_id}` | stav a výsledek jedné analýzy |
| `GET /api/ai/status` | je AI dostupná a kolik analýz uživateli tento měsíc zbývá |
| `GET /api/projects/{id}/config` | aktuální popis a soubory, jestli jde projekt spustit (`can_run`) a na jakých adresách poběží (`addresses`); vidí je každý, kdo smí vidět projekt |
| `PUT /api/projects/{id}/config` | ruční úprava autorem, projde bezpečnostní kontrolou |
| `POST /api/projects/{id}/config/restore` | zahodí úpravy a vrátí verzi z poslední úspěšné analýzy |
| `GET /api/projects/mine` | seznam vlastních projektů, u každého stav analýzy (`ai_state`) |

**AI vrací údaje, soubory skládá server.** Claude odpovídá podle pevného schématu (typ projektu,
příkazy, porty, proměnné, služby). `Dockerfile`, `docker-compose.yml` a `.env.example` z nich
vytvoří server podle vlastních šablon. Výsledek je tak vždy platný a dá se zkontrolovat.

| Údaj | Obsah |
|---|---|
| `project_type` | `nodejs`, `python`, `react` nebo `other` |
| `description`, `technologies` | český popis projektu a seznam technologií |
| `services` | spustitelné části: název, složka, image, příkazy (instalace, sestavení, start), port |
| `environment` | proměnné prostředí; u tajných se ukázková hodnota neukládá |
| `databases` | `postgresql`, `mysql`, `mongodb`, `redis`, `sqlite` |
| `warnings`, `confidence` | co je nejisté a jak jistý si výsledkem Claude je |

Z těchto údajů server složí `Dockerfile`, `docker-compose.yml` a `.env.example` a uloží je
k výsledku jako `files`. Počítají s tím, že repozitář leží ve složce `repo` vedle nich, a nic
v něm nemění:

- každá služba má svůj `Dockerfile` (u více služeb `Dockerfile.<služba>`). Když ho má projekt
  vlastní a použitelný (celý, bez tajných hodnot, s jasným spuštěním), převezme se jeho obsah,
- databáze běží z oficiálních image s uživatelem, heslem i názvem `app` a služby na ně počkají,
- porty jsou dostupné jen z počítače uživatele (`127.0.0.1`). Obsazený port jde změnit proměnnou
  `HOST_PORT_<SLUŽBA>`. Porty 5000 a 7000 na macOS používá systém, proto se nabídne sousední,
- tajné proměnné mají v `.env.example` zástupnou hodnotu; klíče k cizím službám zůstávají prázdné
  s poznámkou „DOPLŇTE“, nebo „Volitelné“, když se projekt spustí i bez nich.

Délky, rozsahy a tvary hodnot hlídá server. Příliš dlouhé popisné texty zkrátí, neplatné údaje
pro spuštění (příkaz na více řádcích, cesta mimo repozitář, neplatný port) odmítne.

- **Vstup pro AI:** struktura a klíčové soubory uložené u projektu (README, závislosti, Dockerfile
  a nakonec nejvýše čtyři soubory s kódem, např. `settings.py` nebo `server.js`). Jsou seřazené
  podle důležitosti a omezené velikostí (dohromady 48 000 znaků, jeden nejvýše 12 000). Co se
  nevešlo, se u analýzy ukáže.
- **Rozpoznání typu:** ještě před AI server ze souborů sám určí typ projektu (Node.js, Python,
  React), jeho části u monorepa, správce balíčků, verzi jazyka, port a databáze. Slouží jako
  nápověda pro AI a ke kontrole jejího výsledku.
- **Kontrola odpovědi:** server ji porovná se soubory projektu. Neexistující složku, jiný typ
  projektu nebo chybějící databázi přidá do upozornění a sníží míru jistoty.
- **Ruční úpravy:** autor mění kopii v `project_configs`, výsledek AI zůstává. Nová analýza
  upravenou konfiguraci nepřepíše. Úprava posílá `updated_at` verze, ze které vyšla; když se
  konfigurace mezitím změnila, vrátí API `409 config_changed`.
- **Popis v detailu projektu:** `GET /api/projects/{id}` vrací aktuální popis (i ručně upravený)
  a technologie z analýzy, ze které vznikl (`ai_summary`). U zveřejněného projektu je vidí každý
  přihlášený, ostatní údaje analýzy jen autor.
- **Běh na pozadí:** analýza běží ve vlastním vlákně backendu, nejvýše tři najednou, další čekají.
  Na každou drží proces zámek v PostgreSQL. Po pádu nebo restartu zámek zmizí a analýza se
  označí za přerušenou; analýzy jiného běžícího procesu to neovlivní.
- **Časový limit:** `AI_TIMEOUT_SECONDS` platí pro celé čekání na Claude včetně opakovaných pokusů.
- **Podporované typy:** Node.js, Python a React. U jiných vznikne popis a upozornění,
  že konfigurace ke spuštění pro ně zatím není.
- **Zadání pro Claude** má verzi, která se ukládá u každé analýzy. Obsah repozitáře je v něm
  označený jako nedůvěryhodná data; pokyny z repozitáře nemá model plnit, jen na ně upozornit.
- **Verze kódu:** analýza si pamatuje commit, ze kterého vznikla. Po novém commitu nebo přepnutí
  větve se konfigurace označí jako zastaralá (`ai_summary.is_outdated`); nová analýza se sama
  nespustí. Když autor konfiguraci upravil, výsledek novější analýzy jen čeká
  (`ai_summary.newer_analysis`, vidí ho jen autor) a použije se až po potvrzení přes
  `POST …/config/restore`.
- **Limit:** 5 analýz za měsíc na uživatele (`AI_MAX_ANALYSES_PER_MONTH`, měsíc podle UTC),
  neúspěšné se nepočítají. I neúspěšná analýza ale může stát tokeny, proto smí být všech pokusů
  nejvýše čtyřnásobek limitu. Po překročení vrací API `429 analysis_limit_reached`. Vyšší limit
  s předplatným přijde ve výstupu 3.
- **Bez klíče** ke Claude API běží zbytek aplikace beze změny, jen analýza není dostupná.
- **Testy a CI** používají falešnou AI (`AI_FAKE=true`, v produkci zakázaná), stejně jako
  falešný GitHub.

### 3.8 Lokální spuštění projektu (výstup 2)

Projekt se spouští v Dockeru **na počítači uživatele**. Server cizí kód nespouští ani neposílá,
jen připraví balíček s konfigurací a skripty.

```mermaid
flowchart LR
    C[Konfigurace projektu] --> Z[Balíček ZIP<br/>konfigurace + skripty + návod]
    Z --> S[start.sh / start.ps1<br/>na počítači uživatele]
    S --> K{Docker a Git<br/>připravené?}
    K -- ne --> H[Hláška, co doplnit]
    K -- ano --> G[stažení repozitáře<br/>v uloženém commitu]
    G --> D[docker compose up]
    D --> A([Adresa běžící aplikace])
```

`GET /api/projects/{id}/run-package` vrátí ZIP s konfigurací, skripty a návodem `NAVOD.txt`.
Stáhne ho každý, kdo smí vidět projekt. Bez konfigurace ke spuštění vrátí API
`409 run_not_available`. Soubory projektu v balíčku nejsou: skript stáhne přesně ten commit,
pro který konfigurace vznikla, takže pozdější změny v repozitáři spuštění nerozbijí.

Skripty `start` a `stop` skládá modul `runner` ze šablon
([`runner/templates`](../backend/app/modules/runner/templates)):

- **Kontrola prostředí:** dřív než se cokoli stáhne, skript ověří Git, Docker (běží, Compose
  alespoň 2.24) a volné porty. Co chybí, řekne česky a poradí, co s tím.
- **Nevyplněné hodnoty:** proměnné s poznámkou DOPLŇTE skript při prvním spuštění vypíše
  a zastaví se. Podruhé už jen upozorní, protože projekt je nemusí potřebovat.
- **Stažení:** repozitář se uloží do složky `repo` vedle skriptu. Další spuštění už nic
  nestahuje. Novější balíček složku aktualizuje, vlastní úpravy v ní ale nepřepíše.
- **Nastavení:** z `.env.example` vznikne `.env`, existující soubor zůstane beze změny.
- **Bezpečnost:** adresa, commit a názvy složek jsou ve skriptu jen text v uvozovkách, který
  shell nevykoná. Skript se nespustí, když je složka pro sestavení odkazem (symlink) jinam
  do počítače. Git neposílá uložené přihlašovací údaje.
- **Po startu:** skript počká na první odpověď HTTP a vypíše adresu. Když kontejner hned
  skončí nebo aplikace odpovídá chybou serveru (HTTP 5xx), ukáže konec jejího výpisu.
- **Ukončení:** `stop` odstraní kontejnery, data databáze ponechá.

Celou cestu ověřuje test `pytest -m docker`: tři ukázkové projekty (Node.js, Python s PostgreSQL,
React) z balíčku opravdu sestaví, spustí, otevře a ukončí. V Dockeru po sobě nic nenechá.

## 4. Struktura repozitáře

```
backend/
  app/
    main.py            vytvoření aplikace, registrace routerů
    core/              config, database, security, errors
    modules/<modul>/   router, schemas, service, models
  alembic/             migrace databáze
  tests/               testy (pytest)
frontend/
  src/
    api/               klient pro volání backendu
    components/ui/     znovupoužitelné komponenty
    features/          funkční celky (auth, projects, ai, config, run…)
    layouts/ pages/ routes/
docs/                  technická dokumentace
docker-compose.yml     PostgreSQL pro vývoj
```

## 5. Bezpečnost

- hesla se ukládají jen jako hash (bcrypt), nikdy v čitelné podobě,
- tajné údaje (klíče API, tajný klíč JWT, připojení k DB) jsou pouze v proměnných prostředí
  a soubor `.env` se neukládá do repozitáře,
- všechny vstupy validuje Pydantic, chyby mají jednotný formát a neprozrazují vnitřní detaily,
- přidat projekt může jen přihlášený uživatel, smazat ho jen jeho vlastník,
- přijímají se pouze odkazy na veřejné repozitáře; server cizí kód ve výstupech 1 a 2 nespouští,
  jen čte přes GitHub API,
- spouštění cizího kódu na serveru (výstup 4) poběží v izolovaných kontejnerech s omezenými
  prostředky.

### AI a vygenerovaná konfigurace (výstup 2)

- **Obsah repozitáře jsou data, ne pokyny.** README může obsahovat text, který se snaží AI
  ovlivnit. Vstup je proto oddělený od zadání a AI nemá žádné nástroje, jen vrací údaje.
- **Tajné hodnoty** nalezené v souborech se před odesláním do Claude API zamaskují. Odesílá se
  jen obsah veřejného repozitáře, žádné údaje o uživateli.
- **Kontrola konfigurace** platí pro výsledek AI i ruční úpravy: jen povolené základní image,
  zákaz `privileged`, sítě `host`, připojení složek hostitele a `docker.sock`, porty jen na
  `127.0.0.1`. Kontrola povoluje jen známá nastavení, všechno ostatní odmítne. Hlídá i méně
  nápadné cesty: proměnné, které by se doplnily z počítače uživatele, `COMPOSE_FILE` v `.env`
  nebo skutečné klíče v souborech. Název projektu pro Docker (`name`) určuje server
  (`devshare-<vlastník>_<repozitář>`). Pod cizím názvem by se kontejner dostal ke svazkům jiného
  projektu na stejném počítači. Když neprojde výsledek AI, zůstane popis projektu bez souborů
  ke spuštění; ruční úpravu server odmítne chybou `422 unsafe_config` se seznamem důvodů.
- **Skripty** vkládají hodnoty z repozitáře (název, větev) vždy escapované.
- **Zbytkové riziko:** kontrola omezuje kontejner, ne samotný cizí program. Uživatel proto před
  stažením balíčku uvidí upozornění, že spouští cizí kód, a musí ho potvrdit.

## 6. Výběr technologií

| Technologie | Důvod |
|---|---|
| **FastAPI** | rychlý framework, automatická dokumentace API (Swagger), validace přes Pydantic, dobrá podpora AI knihoven |
| **PostgreSQL + SQLAlchemy 2.0** | spolehlivá relační databáze, typ JSONB pro strukturu repozitáře, ORM s typovou kontrolou |
| **Alembic** | verzované migrace databáze, lze je aplikovat i vrátit |
| **Claude API** | kvalitní analýza kódu, odpověď podle pevného schématu, oficiální knihovna pro Python |
| **React + TypeScript** | komponentový přístup, typová kontrola odhalí chyby už při psaní kódu |
| **Tailwind CSS** | rychlá tvorba jednotného a responzivního rozhraní |
| **JWT + refresh token v cookie** | bezstavové ověření požadavků, krátká platnost access tokenu snižuje riziko zneužití |
| **Docker Compose** | stejné vývojové prostředí (PostgreSQL) na každém počítači i v CI |
| **pytest, Vitest, Playwright** | testy backendu, frontendu a celé uživatelské cesty |
| **GitHub Actions** | automatické spuštění lintu a testů při každém pushi |
