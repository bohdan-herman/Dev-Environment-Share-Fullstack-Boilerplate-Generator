#!/bin/sh
# Ukončí projekt spuštěný skriptem start.sh (macOS, Linux).
set -eu

CDPATH='' cd -- "$(dirname -- "$0")"
if ! docker compose -f docker-compose.yml down --remove-orphans; then
  printf '\nProjekt se nepodařilo ukončit. Důvod je ve výpisu výše.\n' >&2
  exit 1
fi

printf '\nProjekt je ukončený, data databáze zůstala.\nI s daty ho smažete příkazem: docker compose down --volumes\n'
