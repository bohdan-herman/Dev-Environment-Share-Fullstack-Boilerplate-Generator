#!/bin/sh
# Stáhne projekt z GitHubu do složky repo a spustí ho v Dockeru (macOS, Linux).
# Projekt ukončíte skriptem stop.sh.
set -eu

ADRESA=https://github.com/jan/ukazka
COMMIT=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa

konec() {
  printf '\n%s\n' "$1" >&2
  exit 1
}

# Repozitář je veřejný: Git nemá posílat uložené přihlašovací údaje ani se na ně ptát.
v_repozitari() {
  git -c credential.helper= -c core.askPass= -C repo "$@"
}

CDPATH='' cd -- "$(dirname -- "$0")"
export GIT_TERMINAL_PROMPT=0
# S těmito proměnnými by Git pracoval s jiným repozitářem než ve složce repo nebo se ptal
# na heslo v okně editoru.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_ASKPASS

if [ -e repo ] && [ ! -e repo/.git ]; then
  konec 'Složka repo už existuje, ale není stažená z GitHubu. Přejmenujte ji nebo smažte.'
fi
stazeno=''
if [ -e repo ]; then
  stazeno=$(v_repozitari rev-parse --quiet --verify HEAD) || stazeno=''
fi

if [ "$stazeno" != "$COMMIT" ]; then
  printf 'Stahuji %s (commit %s)\n' "$ADRESA" "$COMMIT"
  git init --quiet repo
  # Konce řádků zůstanou jako v repozitáři, jinak by v kontejneru nešly spustit skripty.
  v_repozitari config core.autocrlf false
  v_repozitari fetch --depth 1 --no-tags "$ADRESA" "$COMMIT" ||
    konec 'Projekt se nepodařilo stáhnout. Zkontrolujte připojení k internetu a zda repozitář na GitHubu stále existuje.'
  # Přerušené první stažení se přepíše. Vaše pozdější úpravy ve složce repo ne.
  if [ -z "$stazeno" ]; then
    v_repozitari checkout --quiet --force --detach "$COMMIT" ||
      konec 'Soubory projektu se nepodařilo uložit do složky repo.'
  else
    v_repozitari checkout --quiet --detach "$COMMIT" ||
      konec 'Ve složce repo jsou změny, které by stažení přepsalo. Složku přejmenujte nebo smažte a spusťte skript znovu.'
  fi
fi

# Odkaz na místě složky by do kontejneru dostal soubory odjinud z tohoto počítače.
for slozka in packages packages/web; do
  if [ -L "repo/$slozka" ] || [ ! -d "repo/$slozka" ]; then
    konec 'Složka, ze které se má projekt sestavit, v repozitáři chybí nebo je to odkaz jinam. Projekt se nespustí.'
  fi
done

if [ ! -e .env ] && [ -f .env.example ]; then
  cp .env.example .env
fi

# Soubor je uvedený výslovně, aby ho nenahradila proměnná COMPOSE_FILE z vašeho počítače.
docker compose -f docker-compose.yml up --build --detach --remove-orphans ||
  konec 'Projekt se nepodařilo spustit. Důvod je ve výpisu výše.'

printf '\nProjekt běží. Výpis aplikace: docker compose logs --follow\nUkončení: sh stop.sh\n'
