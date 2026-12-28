# Ukončí projekt spuštěný skriptem start.ps1 (Windows).
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

Push-Location -LiteralPath $PSScriptRoot
try {
    docker compose -f docker-compose.yml down --remove-orphans
    if ($LASTEXITCODE -ne 0) {
        Write-Host ''
        Write-Host 'Projekt se nepodařilo ukončit. Důvod je ve výpisu výše.' -ForegroundColor Red
        exit 1
    }
    Write-Host ''
    Write-Host 'Projekt je ukončený, data databáze zůstala.'
    Write-Host 'I s daty ho smažete příkazem: docker compose down --volumes'
} finally {
    Pop-Location
}
