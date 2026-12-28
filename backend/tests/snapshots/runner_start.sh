#!/bin/sh
# Stáhne projekt z GitHubu do složky repo a spustí ho v Dockeru (macOS, Linux).
# Projekt ukončíte skriptem stop.sh.
set -eu

ADRESA=https://github.com/jan/ukazka
COMMIT=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
# Kolikrát po dvou sekundách zkusit, jestli aplikace odpovídá.
POKUSY=30

konec() {
  printf '\n%s\n' "$1" >&2
  exit 1
}

# Repozitář je veřejný: Git nemá posílat uložené přihlašovací údaje ani se na ně ptát.
v_repozitari() {
  git -c credential.helper= -c core.askPass= -C repo "$@"
}

# Soubor je uvedený výslovně, aby ho nenahradila proměnná COMPOSE_FILE z vašeho počítače.
compose() {
  docker compose -f docker-compose.yml "$@"
}

# Položka má tvar port:proměnná:služba. Proměnná z terminálu má stejně jako u Dockeru
# přednost před souborem .env.
port_polozky() {
  zbytek=${1#*:}
  promenna=${zbytek%%:*}
  port=''
  if [ -n "$promenna" ]; then
    port=$(printenv "$promenna") ||
      port=$(sed -n "s/^[[:space:]]*$promenna[[:space:]]*=[[:space:]\"']*\([0-9][0-9]*\).*/\1/p" .env 2>/dev/null | tail -n 1)
  fi
  printf '%s' "${port:-${1%%:*}}"
}

# Vrátí kód programu curl: 0 = přišla odpověď HTTP, 7 = na portu nic neběží.
zkus_port() {
  curl -q --silent --output /dev/null --noproxy '*' --max-time 3 "http://localhost:$1"
}

# Vypíše stav odpovědi HTTP, např. 200. Neúspěch = aplikace neodpověděla.
stav_odpovedi() {
  curl -q --silent --output /dev/null --write-out '%{http_code}' --noproxy '*' --max-time 3 "http://localhost:$1"
}

CDPATH='' cd -- "$(dirname -- "$0")"
export GIT_TERMINAL_PROMPT=0
# S těmito proměnnými by Git pracoval s jiným repozitářem než ve složce repo nebo se ptal
# na heslo v okně editoru.
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_ASKPASS

# Na macOS příkaz git existuje, i když Git nainstalovaný není. Proto se zkouší spustit.
git --version >/dev/null 2>&1 ||
  konec 'Chybí Git. Nainstalujte ho z https://git-scm.com/downloads a spusťte skript znovu.'
command -v docker >/dev/null 2>&1 ||
  konec 'Chybí Docker. Nainstalujte ho z https://docs.docker.com/get-started/get-docker/ a spusťte skript znovu.'
verze=$(docker compose version --short 2>/dev/null) ||
  konec 'Chybí Docker Compose. Nainstalujte ho podle https://docs.docker.com/compose/install/ a spusťte skript znovu.'
hlavni=${verze#v}
vedlejsi=${hlavni#*.}
hlavni=${hlavni%%.*}
vedlejsi=${vedlejsi%%.*}
case "$hlavni$vedlejsi" in
  '' | *[!0-9]*) ;; # neznámý tvar verze, rozhodne až samotné spuštění
  *)
    if [ "$hlavni" -lt 2 ] || { [ "$hlavni" -eq 2 ] && [ "$vedlejsi" -lt 24 ]; }; then
      konec "Docker Compose $verze je příliš starý, potřeba je alespoň 2.24. Aktualizujte Docker."
    fi
    ;;
esac
if ! chyba=$(docker info 2>&1); then
  case "$chyba" in
    *'permission denied'*)
      konec 'K Dockeru nemáte oprávnění. Přidejte svého uživatele do skupiny docker: https://docs.docker.com/engine/install/linux-postinstall/'
      ;;
  esac
  konec 'Docker neběží. Spusťte ho, počkejte, až naběhne, a spusťte skript znovu.'
fi

nove_env=''
if [ ! -e .env ] && [ -f .env.example ]; then
  cp .env.example .env
  nove_env=ano
fi
chybi=''
for promenna in STRIPE_KEY OPENAI_API_KEY; do
  grep -Eq "^[[:space:]]*$promenna[[:space:]]*=[[:space:]]*[\"']?[^[:space:]\"'#]" .env 2>/dev/null ||
    chybi="$chybi $promenna"
done
if [ -n "$chybi" ] && [ -n "$nove_env" ]; then
  konec "V souboru .env doplňte hodnoty:$chybi
Co projekt nepotřebuje, nechte prázdné. Pak spusťte skript znovu."
elif [ -n "$chybi" ]; then
  printf 'Upozornění: v souboru .env nejsou vyplněné hodnoty:%s\n' "$chybi"
fi

# Porty běžícího projektu jsou obsazené jím samotným.
if [ -z "$(compose ps --quiet)" ]; then
  for polozka in 8000:HOST_PORT_API:api 3000::web; do
    port=$(port_polozky "$polozka")
    kod=0
    zkus_port "$port" || kod=$?
    # 127 = program curl chybí, obsazený port pak ohlásí až Docker.
    if [ "$kod" -ne 7 ] && [ "$kod" -ne 127 ]; then
      zbytek=${polozka#*:}
      promenna=${zbytek%%:*}
      if [ -n "$promenna" ]; then
        konec "Port $port používá jiný program. Ukončete ho, nebo do souboru .env přidejte řádek s jiným portem, například $promenna=8123."
      fi
      konec "Port $port používá jiný program. Ukončete ho a spusťte skript znovu."
    fi
  done
fi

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
  v_repozitari config core.eol lf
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

compose up --build --detach --remove-orphans ||
  konec 'Projekt se nepodařilo spustit. Důvod je ve výpisu výše.'

printf '\nČekám, až aplikace odpoví…\n'
command -v curl >/dev/null 2>&1 || POKUSY=1
pokus=0
while :; do
  sleep 2
  spadlo=$(compose ps --all --status exited --format '{{.Service}} {{.ExitCode}}' | grep -v ' 0$') || spadlo=''
  if [ -n "$spadlo" ]; then
    compose logs --tail 30
    konec 'Projekt se spustil, ale hned skončil. Důvod je ve výpisu výše.'
  fi
  neodpovida=''
  chyba=''
  for polozka in 8000:HOST_PORT_API:api 3000::web; do
    stav=$(stav_odpovedi "$(port_polozky "$polozka")" 2>/dev/null) || neodpovida=ano
    case $stav in 5??) chyba=$stav ;; esac
  done
  pokus=$((pokus + 1))
  if [ -z "$neodpovida$chyba" ] || [ "$pokus" -ge "$POKUSY" ]; then
    break
  fi
  # Chyba serveru při startu bývá dočasná, ale celou minutu na ni čekat nemá smysl.
  if [ -z "$neodpovida" ] && [ "$pokus" -ge 10 ]; then
    break
  fi
done

if [ -n "$neodpovida" ]; then
  printf '\nProjekt je spuštěný, ale zatím neodpovídá. Zkuste ho otevřít za chvíli.\n'
elif [ -n "$chyba" ]; then
  compose logs --tail 30
  printf '\nProjekt je spuštěný, ale odpovídá chybou (HTTP %s). Důvod bývá ve výpisu výše.\n' "$chyba"
else
  printf '\nProjekt běží.\n'
fi
for polozka in 8000:HOST_PORT_API:api 3000::web; do
  zbytek=${polozka#*:}
  printf '  %s: http://localhost:%s\n' "${zbytek#*:}" "$(port_polozky "$polozka")"
done
printf 'Výpis aplikace: docker compose logs --follow\nUkončení: sh stop.sh\n'
