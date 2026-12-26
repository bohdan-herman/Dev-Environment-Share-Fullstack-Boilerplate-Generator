# Stáhne projekt z GitHubu do složky repo a spustí ho v Dockeru (Windows).
# Projekt ukončíte skriptem stop.ps1.
$ErrorActionPreference = 'Stop'
# Neúspěch programů git a docker se pozná podle $LASTEXITCODE.
$PSNativeCommandUseErrorActionPreference = $false

$Adresa = 'https://github.com/jan/ukazka'
$Commit = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'

function Stop-WithMessage([string]$Message) {
    Write-Host ''
    Write-Host $Message -ForegroundColor Red
    exit 1
}

# Repozitář je veřejný: Git nemá posílat uložené přihlašovací údaje ani se na ně ptát.
function Invoke-RepoGit {
    git -c credential.helper= -c core.askPass= -C repo @args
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

    if (-not (Test-Path -LiteralPath '.env') -and (Test-Path -LiteralPath '.env.example')) {
        Copy-Item -LiteralPath '.env.example' -Destination '.env'
    }

    # Soubor je uvedený výslovně, aby ho nenahradila proměnná COMPOSE_FILE z vašeho počítače.
    docker compose -f docker-compose.yml up --build --detach --remove-orphans
    if ($LASTEXITCODE -ne 0) {
        Stop-WithMessage 'Projekt se nepodařilo spustit. Důvod je ve výpisu výše.'
    }

    Write-Host ''
    Write-Host 'Projekt běží. Výpis aplikace: docker compose logs --follow'
    Write-Host 'Ukončení: powershell -ExecutionPolicy Bypass -File stop.ps1'
} finally {
    Pop-Location
    Remove-Item -LiteralPath 'Env:GIT_TERMINAL_PROMPT' -ErrorAction SilentlyContinue
    foreach ($Name in $Original.Keys) {
        Set-Item -LiteralPath "Env:$Name" -Value $Original[$Name]
    }
}
