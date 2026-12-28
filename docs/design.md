# Návrh designu

Dokument popisuje vizuální styl aplikace **Dev Environment Share**: barvy, typografii,
rozestupy, komponenty a rozvržení hlavních obrazovek. Cílem je rozhraní, které zvládne
bez návodu i začínající programátor (kvalitativní cíl ze specifikace).

## 1. Zásady

1. **Přehlednost před efekty** – jedna hlavní akce na obrazovce, zbytek ustupuje do pozadí.
2. **Čitelnost** – veškerý text splňuje kontrast WCAG 2.1 úrovně AA (alespoň 4,5 : 1).
3. **Světlý i tmavý režim** – vývojáři často pracují v tmavém prostředí. Výchozí režim
   se řídí nastavením systému, uživatel ho může přepnout.
4. **Jednotnost** – barvy se nepoužívají přímo (`blue-600`), ale přes sémantické tokeny
   (`primary`, `fg-muted`…). Změna barvy na jednom místě se projeví všude.
5. **Přístupnost** – vše jde ovládat klávesnicí, viditelný fokus, chyby formulářů jsou
   propojené s poli pro čtečky obrazovky.
6. **Mobil od začátku** – rozvržení funguje od šířky 360 px.

## 2. Barvy

Tokeny jsou definované v [`frontend/src/index.css`](../frontend/src/index.css) jako CSS
proměnné a v Tailwindu dostupné jako třídy (`bg-surface`, `text-fg-muted`, `border-border`…).

| Token | Použití | Světlý | Tmavý |
|---|---|---|---|
| `bg` | pozadí stránky | `#ffffff` | `#0b1120` |
| `surface` | zvýrazněné plochy (hover, patička) | `#f8fafc` | `#111827` |
| `surface-raised` | karty, dialogy | `#ffffff` | `#1e293b` |
| `border` | ohraničení, oddělovače | `#e2e8f0` | `#334155` |
| `fg` | hlavní text | `#0f172a` | `#e2e8f0` |
| `fg-muted` | vedlejší text, popisy | `#475569` | `#a3b1c6` |
| `fg-subtle` | nápovědy, metadata | `#64748b` | `#8b9bb4` |
| `link` | odkazy | `#1d4ed8` | `#7cb3ff` |
| `primary` | hlavní tlačítko | `#2563eb` | `#2563eb` |
| `primary-hover` | hlavní tlačítko po najetí | `#1d4ed8` | `#1d4ed8` |
| `on-primary` | text na hlavním tlačítku | `#ffffff` | `#ffffff` |
| `danger` | chyby, mazání | `#b91c1c` | `#fca5a5` |
| `danger-bg` | pozadí chybové hlášky | `#fef2f2` | `#3b1219` |
| `success` | úspěch, „v pořádku“ | `#15803d` | `#86efac` |
| `success-bg` | pozadí úspěšné hlášky | `#f0fdf4` | `#0f2a1c` |
| `focus` | obrys fokusu | `#2563eb` | `#7cb3ff` |

### Kontrast (WCAG 2.1, požadavek AA ≥ 4,5 : 1)

Kontrast se ověřuje automaticky testem
[`design/contrast.test.ts`](../frontend/src/design/contrast.test.ts), který načte barvy přímo
z `index.css` – při změně barvy na nevyhovující hodnotu test selže.

| Text / pozadí | Světlý | Tmavý |
|---|---|---|
| `fg` / `bg` | 17,85 | 15,27 |
| `fg` / `surface-raised` | 17,85 | 11,87 |
| `fg-muted` / `bg` | 7,58 | 8,66 |
| `fg-muted` / `surface-raised` | 7,58 | 6,73 |
| `fg-subtle` / `surface` (nejhorší dvojice) | 4,55 | 6,29 |
| `link` / `bg` | 6,70 | 8,74 |
| `on-primary` / `primary` | 5,17 | 5,17 |
| `danger` / `danger-bg` | 5,91 | 8,60 |
| `success` / `success-bg` | 4,79 | 10,93 |

Nejnižší hodnota je 4,55 : 1 (světlý režim, `fg-subtle` na `surface`) – požadavek je splněn
u všech dvojic.

## 3. Typografie

Text používá písmo **Inter**, kód, cesty k souborům a odkazy na repozitáře neproporcionální
**JetBrains Mono**. Obě písma jsou součástí balíčku aplikace (`@fontsource-variable/*`), takže
se nestahují z cizích serverů (žádné sledování přes Google Fonts). Dokud se nenačtou, zobrazí
se systémové písmo (`system-ui`, `ui-monospace`).

| Úroveň | Třída | Velikost | Použití |
|---|---|---|---|
| Nadpis stránky | `text-3xl font-bold` (úvod `text-4xl` až `text-6xl`) | 30 px | jeden na stránku (`h1`) |
| Nadpis sekce | `text-lg font-semibold` | 18 px | sekce detailu (`h2`) |
| Nadpis karty | `font-semibold` | 16 px | název projektu v kartě |
| Text | `text-base` | 16 px | odstavce, formuláře |
| Malý text | `text-sm` | 14 px | metadata, hlášky |
| Nápověda | `text-xs` | 12 px | nápověda pod polem, velikost souboru |

## 4. Rozestupy, zaoblení, stíny

- **Rozestupy** – stupnice Tailwindu po 4 px. Uvnitř komponent `gap-2`–`gap-4`,
  mezi sekcemi `gap-6`, okraje stránky `px-4` (mobil) a `py-12`.
- **Šířka obsahu** – formuláře `max-w-sm`, detail `max-w-3xl`, seznamy `max-w-5xl`.
- **Zaoblení** – tlačítka a pole `rounded-lg` (8 px), karty `rounded-xl` (12 px).
- **Stíny** – jen jemný stín karet po najetí myší (`hover:shadow-sm`), jinak se
  plochy oddělují ohraničením.
- **Fokus** – obrys 2 px v barvě `focus` s odsazením 2 px (`focus-visible`).

## 5. Animace a 3D

Animace mají rozhraní oživit, ne zdržovat: jsou krátké (0,3–0,7 s), používají jednotný
dojezd `EASE_OUT` a nikdy neblokují ovládání.

| Prvek | Animace | Kde |
|---|---|---|
| Přechod mezi stránkami | obsah vyjede o 10 px a prolne se | `PageTransition` v `RootLayout` |
| Nadpis úvodu | „píše se“ znak po znaku s kurzorem jako v editoru kódu | `TypewriterHeading` |
| Nadpisy a sekce | vyjetí zespodu s rozostřením, při dorolování na obrazovku | `Reveal` |
| Seznam projektů | karty se objevují postupně jedna po druhé | `Stagger`, `StaggerItem` |
| Jak to funguje | kroky se objevují při rolování jeden po druhém; vpravo zůstává na místě ukázka, která přehraje, co aktivní krok udělá (vložení odkazu, AI konfigurace, spuštění) | `HowItWorks`, `StepVisuals` |
| Spojovací čára | čára spojuje bloky úvodní stránky (`data-flow-stop`); při rolování se shora dolů vykresluje barevným přechodem a uzly u bloků se rozsvěcují (jen široké obrazovky) | `FlowLine` |
| Karty | při najetí se zvednou a pod kurzorem se rozsvítí „reflektor“ | `Card interactive` |
| Hlavní tlačítko | záře pod tlačítkem, při najetí přes něj přejede odlesk, stisk tlačítko zmenší | `buttonClasses` |
| Hlavička | nahoře průhledná, po odrolování poloprůhledná s rozostřením | `Header` |
| Navigace | podklad aktivní položky se plynule přesune | `Header` |
| Průběh AI analýzy | barevný úsek přejíždí přes lištu, dokud analýza neskončí | `AiPanel` |
| Přepínač režimu | ikona slunce/měsíce se otočí | `ThemeToggle` |
| Pozadí úvodu a přihlášení | mřížka a pomalu plující barevné záře | `Backdrop` |

Animace zajišťuje knihovna [Motion](https://motion.dev).

**3D scéna** ([`features/three`](../frontend/src/features/three)) je postavená na three.js
a React Three Fiber. Zobrazuje symbol aplikace: skleněný kontejner (izolované prostředí)
se zářícím jádrem, kolem kterého na dvou drahách obíhají moduly projektu, v pozadí plují
částice. Scéna se natáčí za kurzorem a barvy se řídí světlým či tmavým režimem. Je na úvodní
stránce a na širokých obrazovkách u přihlášení a registrace.

- Vše je složené z geometrie three.js, žádné modely ani textury se nestahují. Odlesky dává
  vygenerovaná „místnost“ (`RoomEnvironment`).
- three.js se načítá líně jako samostatný soubor, takže nezdržuje první načtení stránky.
  Než scéna vykreslí první snímek, je vidět statická náhrada a pak se scéna plynule prolne.
- Mimo obrazovku se vykreslování pozastaví (šetří procesor i baterii). Na úzkém displeji
  kamera ustoupí, aby se dráhy vešly.
- Bez WebGL zůstane statická náhrada. Pro čtečky obrazovky je scéna skrytá (`aria-hidden`).

**Omezení pohybu:** když má uživatel v systému zapnuté „Omezit pohyb“
(`prefers-reduced-motion`), animace pohybu se vypnou (`MotionConfig reducedMotion="user"`,
CSS pravidlo v `index.css`), 3D scéna vykreslí jen jeden statický snímek, nadpis se zobrazí
celý najednou, ukázky kroků ukážou rovnou výsledek a spojovací čára je vykreslená celá.

## 6. Komponenty

| Komponenta | Varianty / stavy | Etapa |
|---|---|---|
| `Button` | primární, sekundární, nebezpečná; velikosti sm/md; `loading`, `disabled` | 24 |
| `Input` / `FormField` | popisek, nápověda, chyba (`aria-invalid`, `aria-describedby`) | 24 |
| `Textarea` | víceřádkové pole, vzhled a chyba jako `Input` | výstup 2, 17 |
| `Card` | ohraničená plocha, volitelně odkaz | 24 |
| `Alert` | chyba, úspěch, informace (`role="alert"` / `status`) | 24 |
| `Spinner` | načítání s textem pro čtečky | 24 |
| `Badge` | jazyk, licence, stav projektu | 24 |
| `EmptyState` | prázdný seznam s výzvou k akci | 24 |
| `ConfirmDialog` | potvrzení smazání | 27 |
| `Toast` | krátké oznámení po akci | 28 |

## 7. Wireframy hlavních obrazovek

### 7.1 Rozvržení (všechny stránky)

```
┌──────────────────────────────────────────────────────────────┐
│ ▣ Dev Env Share     Moje projekty   Přidat projekt   ☾  jan ▾│  hlavička
├──────────────────────────────────────────────────────────────┤
│                                                              │
│                        obsah stránky                         │
│                                                              │
├──────────────────────────────────────────────────────────────┤
│ © 2026 Dev Environment Share · STP projekt · GitHub          │  patička
└──────────────────────────────────────────────────────────────┘
Mobil: navigace se schová do tlačítka ☰, které otevře menu pod hlavičkou.
```

### 7.2 Úvodní stránka

```
┌──────────────────────────────────────────────────────────────┐
│  Spusťte cizí projekt          │                              │
│  bez zdlouhavého               │      3D scéna (kontejner     │  h1 se „píše“
│  nastavování▌                  │      s obíhajícími moduly)   │
│  Vložte odkaz na repozitář…    │                              │
│  [ Začít zdarma → ] [ Mám účet ]                              │
├──────────────────────────────────────────────────────────────┤
│  Repozitář přečteme za vás     │  ┌ terminál ───────────────┐ │  ukázka
│  popis toho, co se z odkazu    │  │ ✓ Repozitář ověřen …    │ │
│  zjistí                        │  └─────────────────────────┘ │
├──────────────────────────────────────────────────────────────┤
│                     Jak to funguje                            │
│  01 Vložte odkaz               │  ┌ ukázka aktivního kroku ─┐ │  kroky se objevují
│  (při rolování další kroky)    │  │ (zůstává na místě)      │ │  při rolování
│  02 AI připraví konfiguraci    │  └─────────────────────────┘ │
│  03 Spusťte u sebe             │                              │
└──────────────────────────────────────────────────────────────┘
Bloky spojuje čára s uzly, která se při rolování vykresluje (jen široké obrazovky).
Mobil: vše pod sebou, ukázka každého kroku je přímo pod jeho textem.
```

### 7.3 Přihlášení a registrace

```
            ┌──────────────────────────────┐
            │ Přihlášení                   │
            │ ┌──────────────────────────┐ │
            │ │ ! Nesprávný e-mail…      │ │  chybová hláška (jen při chybě)
            │ └──────────────────────────┘ │
            │ [ Pokračovat přes GitHub ]   │  jen poskytovatelé s nastavenými klíči
            │ [ Pokračovat přes Google ]   │
            │ ──────── nebo e-mailem ───── │
            │ E-mail                       │
            │ [__________________________] │
            │ Heslo                        │
            │ [__________________________] │
            │ [      Přihlásit se        ] │
            │ Nemáte účet? Zaregistrujte se│
            └──────────────────────────────┘
Registrace navíc: Uživatelské jméno, Heslo znovu, nápovědy pod poli.
Na širokých obrazovkách vpravo 3D scéna. Po přihlášení i registraci → Moje projekty.
```

### 7.4 Přidání projektu

```
← Moje projekty
Přidat projekt
Vložte odkaz na veřejný repozitář na GitHubu…
Odkaz na repozitář
[ https://github.com/vlastnik/repozitar                     ]
Stačí odkaz z adresního řádku nebo z tlačítka Code.
[            Přidat projekt            ]   → při odesílání: ◌ Načítám repozitář z GitHubu…

┌ Vaše repozitáře  @octocat ─────────────────────────┐   jen s připojeným GitHubem
│ [ Hledat podle názvu nebo popisu…               ]  │   (bez něj odkaz „Připojte GitHub“)
│ octocat/todo-api   Python ☆ 12  REST API…  [Přidat]│
│ octocat/portfolio  TypeScript ☆ 4          Přidáno │
└────────────────────────────────────────────────────┘
Plný limit (20 projektů): hláška a formulář nejde odeslat.
```

### 7.5 Moje projekty

```
Moje projekty                                   [ + Přidat projekt ]
Projekty: 4 z 20  ▰▰▱▱▱▱
┌─────────────────────────────┐ ┌─────────────────────────────┐
│ fastapi/typer               │ │ octocat/Hello-World         │
│ Typer, build great CLIs…    │ │ My first repository…        │
│ [Python] [MIT]   ★ 20 511   │ │ [licence neuvedena] ★ 4 073 │
│ ✦ Připraveno ke spuštění    │ │ ✦ Bez AI analýzy            │
└─────────────────────────────┘ └─────────────────────────────┘
Prázdný stav: ilustrace + „Zatím nemáte žádný projekt“ + [ Přidat první projekt ]
Načítání: tři šedé zástupné karty (skeleton).
```

Spodní řádek karty říká, jak je na tom AI analýza: **Bez AI analýzy**, **AI analýza probíhá…**,
**AI analýza se nepovedla**, **Popis od AI, bez spuštění**, **Konfigurace pro jinou verzi kódu**
nebo **Připraveno ke spuštění**. Dokud některá analýza běží, seznam se obnovuje každých 5 s.
Neúspěšná analýza nezakryje starší použitelnou konfiguraci.

### 7.6 Detail projektu (dashboard)

```
← Moje projekty
[TY] fastapi/typer [Rozpracovaný]                  [Otevřít na GitHubu ↗] [Smazat projekt]
     Typer, build great CLIs. · Přidáno 3. 12. 2026
┌ Jazyk ──────┐┌ Licence ────┐┌ Hvězdy ─────┐┌ Výchozí větev ┐
│ </> Python  ││ ⚖ MIT       ││ ☆ 20 520    ││ ⑂ master      │
└─────────────┘└─────────────┘└─────────────┘└───────────────┘
┌──────────────────────────────────────────────────────────────────────────────────┐
│ ✦ AI analýza [Python]                       Zbývá analýz: 4 z 5 [Analyzovat znovu]│
│   Analýza je hotová · před 5 minutami · commit ee53314                           │
└──────────────────────────────────────────────────────────────────────────────────┘
┌──────────────────────────────────────────────────────────────────────────────────┐
│ ▷ Spustit lokálně                                      ( macOS a Linux | Windows )│
│   Projekt poběží v Dockeru na vašem počítači, z commitu ee53314.                 │
│ (1) Připravte si Docker a Git           (2) Stáhněte a rozbalte balíček          │
│                                             [Stáhnout balíček]                   │
│ (3) Spusťte skript                      (4) Otevřete aplikaci                    │
│     sh start.sh            [Kopírovat]      http://localhost:8000                │
│                                             sh stop.sh             [Kopírovat]   │
└──────────────────────────────────────────────────────────────────────────────────┘
┌ Popis a konfigurace [Upraveno ručně]               [Vrátit verzi od AI] [Upravit]┐
│ Knihovna pro příkazovou řádku…  ┌ docker-compose.yml │ Dockerfile │ .env.example┐│
│ (Python) (Click) (Rich)         │ services:                         [Kopírovat] ││
│ ┌ Upozornění ─────────────────┐ │   api:                                        ││
│ │ • Repozitář neobsahuje testy│ │     build: …                                  ││
│ └─────────────────────────────┘ └───────────────────────────────────────────────┘│
└──────────────────────────────────────────────────────────────────────────────────┘
┌ Verze kódu   [⑂ master výchozí ▾] [⟳] ┐┌ Struktura      739 souborů, 138 složek ┐
│ (SR) docs: release notes…             ││ ▸ .github/                             │
│      Sebastián · před 2 dny  ee53314↗ ││ ▸ docs/                                │
│ ● Zkontrolováno před 1 min ·          ││   README.md                    14,0 kB │
│   další kontrola za 2 minuty          ││   pyproject.toml                6,8 kB │
└───────────────────────────────────────┘│   …  (posouvá se uvnitř panelu)        │
┌ Klíčové soubory                     5 ┐│                                        │
│ README.md                     14,0 kB ││                                        │
│ pyproject.toml                 6,8 kB ││                                        │
└───────────────────────────────────────┘└────────────────────────────────────────┘
Na mobilu vše pod sebou. Výběr větve otevře seznam větví z GitHubu (výběrem se rovnou přepne).
```

Panel **AI analýza** vidí jen autor projektu. Jeho stavy:

| Stav | Co uživatel vidí |
|---|---|
| projekt bez analýzy | k čemu analýza slouží, tlačítko **Analyzovat** a zbývající počet analýz |
| čeká / běží | lišta průběhu, zablokované tlačítko; stav se obnovuje každé 2 s, i po novém otevření stránky |
| hotovo | typ projektu, kdy a ze kterého commitu výsledek vznikl, **Analyzovat znovu** |
| zastaralá konfigurace | po novém commitu nebo přepnutí větve: který commit AI viděla a na kterém je projekt teď, výzva k nové analýze (sama se nespustí) |
| chyba | důvod a **Zkusit znovu**; předchozí výsledek zůstává v platnosti |
| nejde spustit | vysvětlení: AI není na serveru zapnutá, prázdný repozitář, vyčerpaný limit (a od kdy půjde dál) |
| výpadek spojení | upozornění po třech neúspěšných dotazech, stránka se ptá dál |

Panel **Spustit lokálně** se ukáže, když má projekt soubory ke spuštění:

- Vidí ho každý, kdo vidí projekt. Systém se předvybere podle prohlížeče a mění příkazy v krocích.
- Před prvním stažením se aplikace zeptá, protože uživatel bude spouštět cizí kód. Souhlas si
  prohlížeč pamatuje pro každý projekt zvlášť, zrušení dialogu souhlas není.
- Adresy aplikace počítá server z `docker-compose.yml`, po úpravě konfigurace se hned změní.
  Projekt bez webové adresy má místo odkazu vysvětlení.
- Chyba stažení se ukáže přímo pod tlačítkem a stažení jde zopakovat.

Sekce **Popis a konfigurace** se ukáže po první úspěšné analýze:

- Vidí ji každý, kdo vidí projekt. Upozornění a jistotu AI vidí jen autor, ten může i upravovat.
- Soubory jsou v záložkách, přechází se mezi nimi i šipkami, klávesami Home a End.
- **Upravit** otevře popis a soubory najednou. Tečka u záložky značí neuloženou změnu (modrá)
  nebo chybu (červená). Když úprava neprojde bezpečnostní kontrolou, otevře se soubor
  s chybou a důvod je pod ním.
- Rozepsaná úprava se neztratí výpadkem ani omylem: před zrušením, odchodem ze stránky
  a zavřením karty se aplikace zeptá. Změnu uloženou v jiné kartě úprava nepřepíše.
- Štítek **Pro jinou verzi kódu** označuje konfiguraci, která neodpovídá aktuálnímu commitu.
- Nová analýza ruční úpravy nepřepíše. Sekce její výsledek nabídne tlačítkem **Použít novější
  verzi** a úpravy zahodí až po potvrzení.

### 7.7 Můj účet

```
Můj účet
┌ Uživatelské jméno ┬ E-mail ─────────────┬ Členem od ┐
│ octocat           │ octo@example.cz     │ 3. 12. 2026│
└───────────────────┴─────────────────────┴────────────┘
┌ [GitHub] GitHub · Připojeno ─────────────────────────────┐
│ Připojeno jako @octocat od 3. 12. 2026.                  │
│ Váš limit požadavků na GitHub        zbývá 4 990 z 5 000 │
│ ▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▰▱                                     │
│ [ Odpojit GitHub ]                (nepřipojeno: [Připojit GitHub]) │
└──────────────────────────────────────────────────────────┘
```

## 8. Uživatelská cesta

```mermaid
flowchart LR
    A[Úvodní stránka] -->|Začít zdarma| B[Registrace]
    A -->|Přihlásit se| C[Přihlášení]
    B --> D[Moje projekty]
    C --> D
    D -->|Přidat projekt| E[Přidání odkazem]
    E -->|úspěch| F[Detail projektu]
    E -->|duplicita| F
    D --> F
    F -->|Smazat| D
```
