# Ověření na skutečných repozitářích

Zadání výstupu 2 požaduje, aby se vygenerovaná konfigurace dala spustit. Cílem bylo, aby bez
ručních úprav běžely alespoň **3 z 5** skutečných veřejných projektů.

**Výsledek:** v prvním měření 2 z 5, po opravách aplikace 5 z 5.

## Jak se měřilo

- 28. 12. 2026, macOS 27.2 (Apple Silicon), Docker 29.8 a Compose 5.6, model `claude-sonnet-5-6`
  s důkladností `medium`.
- Každý projekt prošel celou aplikací: přidání odkazem, placená analýza, stažení balíčku ZIP
  a `sh start.sh`. Balíček ani repozitář se nijak neupravoval.
- Za spuštěný se počítá projekt, u kterého se v prohlížeči otevřela funkční stránka. Nestačí, že
  skript skončil bez chyby.
- Obě měření použila stejných pět projektů ve stejných commitech:

| Projekt | Commit | Co v něm je |
|---|---|---|
| [heroku/node-js-getting-started](https://github.com/heroku/node-js-getting-started) | `8225dc9` | Node.js, Express |
| [heroku/python-getting-started](https://github.com/heroku/python-getting-started) | `e6575ed` | Python, Django |
| [satnaing/shadcn-admin](https://github.com/satnaing/shadcn-admin) | `c69e365` | React, Vite, pnpm |
| [fastapi/full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template) | `7578e89` | monorepo: FastAPI, React, PostgreSQL |
| [miguelgrinberg/microblog](https://github.com/miguelgrinberg/microblog) | `a975ef6` | Flask, PostgreSQL, Redis, úlohy na pozadí |

## První měření: 2 z 5

| Projekt | Bez úprav | Co se stalo |
|---|---|---|
| node-js-getting-started | ano | běží za 15 s |
| shadcn-admin | ano | běží za 28 s |
| python-getting-started | **ne** | kontejner běží, ale stránka vrací chybu 500 |
| full-stack-fastapi-template | **ne** | skript se zastavil a chtěl doplnit tajné hodnoty; po vyplnění hesla správce běželo vše |
| microblog | **ne** | port 5000 má na macOS obsazený systém; na jiném portu selhala instalace balíčků |

## Příčiny a opravy

Opravy jsou obecná pravidla aplikace, žádná se neřídí názvem projektu.

| Příčina | Oprava |
|---|---|
| Claude neviděl `settings.py`, takže nepoznal, že projekt bez `ENVIRONMENT=development` běží v produkčním režimu. | Mezi klíčové soubory patří i `Procfile` a nejvýše čtyři soubory s kódem (`settings.py`, `config.py`, `server.js`…). Zadání pro AI žádá hodnotu pro vývojový režim. |
| Skript napsal „Projekt běží“, i když aplikace odpovídala chybou 500. | Při chybě serveru (HTTP 5xx) to skript oznámí a ukáže konec výpisu aplikace. |
| Skript chtěl vyplnit i hodnoty, bez kterých se projekt spustí (SMTP, Sentry). | AI u každé proměnné určí, zda je povinná. Volitelné skript nevyžaduje a místní heslo správce doplní sám. |
| Porty 5000 a 7000 používá na macOS přijímač AirPlay. | Na počítači se nabídne sousední port, uvnitř kontejneru zůstává původní. |
| Balíčky z roku 2023 nemají hotové sestavení pro Python 3.12. | Zadání pro AI žádá verzi Pythonu z doby, kdy balíčky vyšly. |

## Druhé měření: 5 z 5

Zadání pro AI se změnilo (verze 2), proto se znovu analyzovalo všech pět projektů.

| Projekt | Bez úprav | Start | Co se ověřilo |
|---|---|---|---|
| node-js-getting-started | ano | 15 s | úvodní stránka |
| python-getting-started | ano | 55 s | úvodní stránka |
| shadcn-admin | ano | 48 s | přehled administrace |
| microblog | ano | 100 s | registrace, přihlášení a uložení příspěvku do databáze |
| full-stack-fastapi-template | ano | 33 s | přihlášení správce a uložení položky do databáze |

Časy nejdou přímo srovnat s prvním měřením. První čtyři projekty se spouštěly současně a u posledního
měl Docker část sestavení uloženou z dřívějška.

## Náklady

| | Analýz | Cena |
|---|---|---|
| První měření | 5 | 0,20 $ |
| Druhé měření | 5 | 0,23 $ |
| Další zkoušky (`fastapi/typer`, `pingdotgg/t3code`) | 2 | 0,14 $ |

- `fastapi/typer` je knihovna. Claude správně určil, že v ní není co spouštět.
- `pingdotgg/t3code` je velké monorepo. Výsledek měl nízkou jistotu a projekt se nespouštěl.

## Co z měření neplyne

- Opravy vznikly podle těchto pěti projektů. Na jiných repozitářích může být úspěšnost nižší.
- Claude může při další analýze odpovědět jinak, i když se projekt nezmění.
- Skript `start.ps1` testy spouští v PowerShellu 7 na macOS a Linuxu. Na počítači s Windows
  zatím vyzkoušený není.
