# Stáhne projekt z GitHubu do složky repo a spustí ho v Dockeru (Windows).
# Projekt ukončíte skriptem stop.ps1.
$ErrorActionPreference = 'Stop'
# Neúspěch programů git a docker se pozná podle $LASTEXITCODE.
$PSNativeCommandUseErrorActionPreference = $false

$Adresa = 'https://github.com/jan/ukazka'
$Commit = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
# Kolikrát po dvou sekundách zkusit, jestli aplikace odpovídá.
$Attempts = 30

function Stop-WithMessage([string]$Message) {
    Write-Host ''
    Write-Host $Message -ForegroundColor Red
    exit 1
}

# Repozitář je veřejný: Git nemá posílat uložené přihlašovací údaje ani se na ně ptát.
function Invoke-RepoGit {
    git -c credential.helper= -c core.askPass= -C repo @args
}

# Soubor je uvedený výslovně, aby ho nenahradila proměnná COMPOSE_FILE z vašeho počítače.
function Invoke-Compose {
    docker compose -f docker-compose.yml @args
}

# Zjistí, jestli program skončí úspěšně, bez výpisu na obrazovku.
function Test-Program([string]$Name, [string[]]$Arguments) {
    # V PowerShellu 5.1 by skrytý chybový výpis jinak ukončil celý skript.
    $ErrorActionPreference = 'Continue'
    if (-not (Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue)) {
        return $false
    }
    & $Name @Arguments 2>$null | Out-Null
    return $LASTEXITCODE -eq 0
}

# Položka má tvar port:proměnná:služba. Proměnná z okna PowerShellu má stejně jako
# u Dockeru přednost před souborem .env.
function Get-ItemPort([string]$Item) {
    $Default, $Variable, $null = $Item -split ':', 3
    $Port = ''
    if ($Variable -and (Test-Path -LiteralPath "Env:$Variable")) {
        $Port = (Get-Item -LiteralPath "Env:$Variable").Value
    } elseif ($Variable -and (Test-Path -LiteralPath '.env')) {
        foreach ($Line in (Get-Content -LiteralPath '.env' -Encoding UTF8)) {
            if ($Line -cmatch "^\s*$Variable\s*=[\s`"']*([0-9]+)") { $Port = $Matches[1] }
        }
    }
    if ($Port) { return $Port }
    return $Default
}

$Curl = Get-Command 'curl.exe', 'curl' -CommandType Application -ErrorAction SilentlyContinue |
    Select-Object -First 1

# Vrátí kód programu curl: 0 = přišla odpověď HTTP, 7 = na portu nic neběží. -1 = curl chybí.
function Test-Port([string]$Port) {
    if (-not $Curl) { return -1 }
    & $Curl.Source -q --silent --noproxy '*' --max-time 3 "http://localhost:$Port" | Out-Null
    return $LASTEXITCODE
}

# Vrátí stav odpovědi HTTP, např. 200. 0 = aplikace neodpověděla.
function Get-HttpStatus([string]$Port) {
    if (-not $Curl) { return 0 }
    $Output = & $Curl.Source -q --silent --write-out '\n%{http_code}' --noproxy '*' --max-time 3 "http://localhost:$Port"
    if ($LASTEXITCODE -ne 0) { return 0 }
    return [int]@($Output)[-1]
}

# S těmito proměnnými by Git pracoval s jiným repozitářem než ve složce repo nebo se ptal
# na heslo v okně editoru.
# Po skončení se vrátí, v otevřeném okně PowerShellu by jinak zůstaly změněné.
$Variables = 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_ASKPASS', 'GIT_TERMINAL_PROMPT'
$Original = @{}
foreach ($Name in $Variables) {
    if (Test-Path -LiteralPath "Env:$Name") {
        $Original[$Name] = (Get-Item -LiteralPath "Env:$Name").Value
        Remove-Item -LiteralPath "Env:$Name"
    }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $env:GIT_TERMINAL_PROMPT = '0'

    if (-not (Test-Program 'git' '--version')) {
        Stop-WithMessage 'Chybí Git. Nainstalujte ho z https://git-scm.com/downloads a spusťte skript znovu.'
    }
    if (-not (Get-Command 'docker' -CommandType Application -ErrorAction SilentlyContinue)) {
        Stop-WithMessage 'Chybí Docker. Nainstalujte ho z https://docs.docker.com/get-started/get-docker/ a spusťte skript znovu.'
    }
    if (-not (Test-Program 'docker' 'compose', 'version')) {
        Stop-WithMessage 'Chybí Docker Compose. Nainstalujte ho podle https://docs.docker.com/compose/install/ a spusťte skript znovu.'
    }
    $Version = "$(docker compose version --short)"
    if ($Version -match '^v?(\d+)\.(\d+)' -and ([int]$Matches[1] * 1000 + [int]$Matches[2]) -lt 2024) {
        Stop-WithMessage "Docker Compose $Version je příliš starý, potřeba je alespoň 2.24. Aktualizujte Docker."
    }
    if (-not (Test-Program 'docker' 'info')) {
        Stop-WithMessage 'Docker neběží. Spusťte ho, počkejte, až naběhne, a spusťte skript znovu.'
    }

    $IsNewEnv = $false
    if (-not (Test-Path -LiteralPath '.env') -and (Test-Path -LiteralPath '.env.example')) {
        Copy-Item -LiteralPath '.env.example' -Destination '.env'
        $IsNewEnv = $true
    }
    $EnvLines = @()
    if (Test-Path -LiteralPath '.env') {
        $EnvLines = @(Get-Content -LiteralPath '.env' -Encoding UTF8)
    }
    $Missing = @()
    foreach ($Name in @('STRIPE_KEY', 'OPENAI_API_KEY')) {
        if (-not ($EnvLines -cmatch "^\s*$Name\s*=\s*[`"']?[^\s`"'#]")) { $Missing += $Name }
    }
    if ($Missing -and $IsNewEnv) {
        Stop-WithMessage "V souboru .env doplňte hodnoty: $Missing`nCo projekt nepotřebuje, nechte prázdné. Pak spusťte skript znovu."
    } elseif ($Missing) {
        Write-Host "Upozornění: v souboru .env nejsou vyplněné hodnoty: $Missing"
    }

    # Porty běžícího projektu jsou obsazené jím samotným.
    if (-not (Invoke-Compose ps --quiet)) {
        foreach ($Item in @('8000:HOST_PORT_API:api', '3000::web')) {
            $Port = Get-ItemPort $Item
            # Když curl chybí, obsazený port ohlásí až Docker.
            if ((Test-Port $Port) -notin 7, -1) {
                $Variable = ($Item -split ':', 3)[1]
                if ($Variable) {
                    Stop-WithMessage "Port $Port používá jiný program. Ukončete ho, nebo do souboru .env přidejte řádek s jiným portem, například $Variable=8123."
                }
                Stop-WithMessage "Port $Port používá jiný program. Ukončete ho a spusťte skript znovu."
            }
        }
    }

    $Exists = Test-Path -LiteralPath 'repo'
    if ($Exists -and -not (Test-Path -LiteralPath 'repo/.git')) {
        Stop-WithMessage 'Složka repo už existuje, ale není stažená z GitHubu. Přejmenujte ji nebo smažte.'
    }
    $Downloaded = ''
    if ($Exists) {
        $Downloaded = "$(Invoke-RepoGit rev-parse --quiet --verify HEAD)"
    }

    if ($Downloaded -ne $Commit) {
        Write-Host "Stahuji $Adresa (commit $Commit)"
        git init --quiet repo
        if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Složku repo se nepodařilo vytvořit.' }
        # Konce řádků zůstanou jako v repozitáři, jinak by v kontejneru nešly spustit skripty.
        Invoke-RepoGit config core.autocrlf false
        Invoke-RepoGit config core.eol lf
        Invoke-RepoGit config core.longpaths true
        Invoke-RepoGit fetch --depth 1 --no-tags $Adresa $Commit
        if ($LASTEXITCODE -ne 0) {
            Stop-WithMessage 'Projekt se nepodařilo stáhnout. Zkontrolujte připojení k internetu a zda repozitář na GitHubu stále existuje.'
        }
        # Přerušené první stažení se přepíše. Vaše pozdější úpravy ve složce repo ne.
        if ($Downloaded -eq '') {
            Invoke-RepoGit checkout --quiet --force --detach $Commit
            if ($LASTEXITCODE -ne 0) {
                Stop-WithMessage 'Soubory projektu se nepodařilo uložit do složky repo.'
            }
        } else {
            Invoke-RepoGit checkout --quiet --detach $Commit
            if ($LASTEXITCODE -ne 0) {
                Stop-WithMessage 'Ve složce repo jsou změny, které by stažení přepsalo. Složku přejmenujte nebo smažte a spusťte skript znovu.'
            }
        }
    }

    # Odkaz na místě složky by do kontejneru dostal soubory odjinud z tohoto počítače.
    foreach ($Folder in @('packages', 'packages/web')) {
        $Path = "repo/$Folder"
        if (-not (Test-Path -LiteralPath $Path -PathType Container) -or (Get-Item -LiteralPath $Path -Force).LinkType) {
            Stop-WithMessage 'Složka, ze které se má projekt sestavit, v repozitáři chybí nebo je to odkaz jinam. Projekt se nespustí.'
        }
    }

    Invoke-Compose up --build --detach --remove-orphans
    if ($LASTEXITCODE -ne 0) {
        Stop-WithMessage 'Projekt se nepodařilo spustit. Důvod je ve výpisu výše.'
    }

    Write-Host ''
    Write-Host 'Čekám, až aplikace odpoví…'
    if (-not $Curl) { $Attempts = 1 }
    for ($Attempt = 1; $Attempt -le $Attempts; $Attempt++) {
        Start-Sleep -Seconds 2
        $Exited = @(Invoke-Compose ps --all --status exited --format '{{.Service}} {{.ExitCode}}')
        if ($Exited -notmatch ' 0$') {
            Invoke-Compose logs --tail 30
            Stop-WithMessage 'Projekt se spustil, ale hned skončil. Důvod je ve výpisu výše.'
        }
        $Silent = $false
        $Failure = 0
        foreach ($Item in @('8000:HOST_PORT_API:api', '3000::web')) {
            $Status = Get-HttpStatus (Get-ItemPort $Item)
            if ($Status -eq 0) { $Silent = $true }
            if ($Status -ge 500) { $Failure = $Status }
        }
        if (-not $Silent -and $Failure -eq 0) { break }
        # Chyba serveru při startu bývá dočasná, ale celou minutu na ni čekat nemá smysl.
        if (-not $Silent -and $Attempt -ge 10) { break }
    }

    Write-Host ''
    if ($Silent) {
        Write-Host 'Projekt je spuštěný, ale zatím neodpovídá. Zkuste ho otevřít za chvíli.'
    } elseif ($Failure -ne 0) {
        Invoke-Compose logs --tail 30
        Write-Host "Projekt je spuštěný, ale odpovídá chybou (HTTP $Failure). Důvod bývá ve výpisu výše."
    } else {
        Write-Host 'Projekt běží.'
    }
    foreach ($Item in @('8000:HOST_PORT_API:api', '3000::web')) {
        Write-Host "  $(($Item -split ':', 3)[2]): http://localhost:$(Get-ItemPort $Item)"
    }
    Write-Host 'Výpis aplikace: docker compose logs --follow'
    Write-Host 'Ukončení: powershell -ExecutionPolicy Bypass -File stop.ps1'
} finally {
    Pop-Location
    Remove-Item -LiteralPath 'Env:GIT_TERMINAL_PROMPT' -ErrorAction SilentlyContinue
    foreach ($Name in $Original.Keys) {
        Set-Item -LiteralPath "Env:$Name" -Value $Original[$Name]
    }
}
