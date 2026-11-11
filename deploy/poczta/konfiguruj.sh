#!/bin/bash
# Interactive setup of the mail archive secrets (HOM-123), run by the owner as root in CT 101:
#   pct enter 101      (on pve), then:   poczta-konfiguruj
# Installed root-owned as /usr/local/sbin/poczta-konfiguruj: /opt/poczta is writable by uid 1000
# (the agent), so a script there could be swapped before root runs it.
# Asks for logins, the WP password, the Gmail app password and the Microsoft client ID,
# writes them to /opt/poczta/.env and /opt/poczta/sekrety/ (600, uid 1000), recreates the
# container and optionally runs the Microsoft device-code login. Passwords are read with
# `read -rs`: never echoed, never in shell history. Enter on an empty prompt keeps the old value.
# Runs as root over directories owned by uid 1000, so it never follows symlinks there: new files
# are written in a root-only temp dir next to /opt/poczta and renamed into place (a rename
# replaces a symlink instead of writing through it). Owner-facing text is Polish.
set -euo pipefail

DIR="${POCZTA_DIR:-/opt/poczta}"
ENV="$DIR/.env"
SEK="$DIR/sekrety"
OWNER="${POCZTA_OWNER:-1000:1000}"  # overridable only for tests
cd "$DIR"

for p in "$ENV" "$SEK" "$DIR/stan"; do
  if [[ -L "$p" ]]; then
    echo "BŁĄD: $p jest dowiązaniem symbolicznym; przerywam (usuń je i uruchom ponownie)." >&2
    exit 1
  fi
done
umask 077
WORK=$(mktemp -d "$(dirname "$DIR")/.poczta-konf.XXXXXX")  # root-only, same filesystem
trap 'rm -rf "$WORK"' EXIT

put() {  # put DEST: move $WORK/new to DEST by rename (600, OWNER)
  chown -h "$OWNER" "$WORK/new"
  mv -fT "$WORK/new" "$1"
}
if [[ ! -f "$ENV" ]]; then
  cat .env.example > "$WORK/new"
  put "$ENV"
fi
[[ -d "$SEK" ]] || install -d -m 700 "$SEK"
chown -h "$OWNER" "$ENV" "$SEK"

get() { sed -n "s/^$1=//p" "$ENV" | tail -1; }
set_env() {  # set_env KEY VALUE: replace the line or append it
  awk -v k="$1" -v v="$2" 'BEGIN{done=0} index($0, k"=")==1 {print k"="v; done=1; next} {print} END{if(!done) print k"="v}' "$ENV" > "$WORK/new"
  put "$ENV"
}
ask_login() {  # ask_login KEY "Opis"
  local cur val
  cur=$(get "$1")
  read -r -p "$2 [${cur:-brak}]: " val
  val="${val// /}"
  [[ -n "$val" ]] && set_env "$1" "$val"
  return 0
}
ask_secret() {  # ask_secret FILE "Opis" STRIP_SPACES
  local val f="$SEK/$1"
  local state="brak"
  [[ -s "$f" && ! -L "$f" ]] && state="zapisane"
  read -rs -p "$2 [$state, Enter = bez zmian]: " val; echo
  [[ "$3" == 1 ]] && val="${val// /}"
  if [[ -n "$val" ]]; then
    printf '%s' "$val" > "$WORK/new"
    put "$f"
    echo "  zapisane w $f"
  fi
  unset val
}

echo "== Archiwum poczty: konfiguracja (Enter = zostaw bez zmian) =="
echo
echo "-- Adresy e-mail --"
ask_login POCZTA_WP_LOGIN      "Adres WP (np. jan@wp.pl)"
ask_login POCZTA_GMAIL_LOGIN   "Adres Gmail"
ask_login POCZTA_OUTLOOK_LOGIN "Adres Outlook"
ask_login POCZTA_HOTMAIL_LOGIN "Adres Hotmail"
echo
echo "-- Hasła (nie widać ich przy wpisywaniu) --"
ask_secret wp.haslo    "Hasło do poczty WP" 0
ask_secret gmail.haslo "Hasło aplikacji Gmail (16 znaków)" 1
echo
echo "-- Microsoft (Outlook, Hotmail) --"
ask_login POCZTA_MS_CLIENT_ID "Identyfikator aplikacji (klienta) z Entra"

echo
echo "Uruchamiam kontener z nowymi ustawieniami…"
docker compose up -d --force-recreate >/dev/null 2>&1 && echo "  gotowe"

if [[ -n "$(get POCZTA_MS_CLIENT_ID)" ]]; then
  for k in outlook hotmail; do
    echo
    state="brak"
    [[ -s "$SEK/$k.oauth.json" ]] && state="już zalogowane"
    read -r -p "Zalogować konto $k teraz? ($state) [t/N]: " yn
    if [[ "$yn" =~ ^[tTyY] ]]; then
      [[ "$k" == hotmail ]] && echo "Wskazówka: otwórz link w oknie prywatnym, żeby nie trafić na konto Outlook."
      docker compose run --rm poczta login "$k" || echo "  logowanie $k nie powiodło się; możesz uruchomić skrypt jeszcze raz"
    fi
  done
else
  echo
  echo "Bez identyfikatora aplikacji Microsoft pomijam Outlook i Hotmail (uruchom skrypt ponownie, gdy go będziesz mieć)."
fi

echo
echo "Restart, żeby konta spróbowały od razu…"
docker restart poczta >/dev/null && sleep 30
echo
echo "== Stan (pełny także na kafelku Homepage „Poczta (archiwum)”) =="
for k in wp gmail outlook hotmail; do
  f="$DIR/stan/$k.json"
  [[ -L "$f" ]] && f=/dev/null
  w=$(sed -n 's/.*"wynik": "\([^"]*\)".*/\1/p' "$f" 2>/dev/null | head -1 || true)
  b=$(sed -n 's/.*"blad": "\(.*\)".*/\1/p' "$f" 2>/dev/null | head -1 || true)
  case "$w" in
    ok) echo "  $k: ✅ OK" ;;
    w-toku) echo "  $k: 🔄 pobiera (pierwsza synchronizacja może trwać godziny)" ;;
    brak-sekretu) echo "  $k: ⚪ brak hasła lub logowania" ;;
    blad) echo "  $k: ❌ $b" ;;
    *) echo "  $k: ? (sprawdź kafelek za kilka minut)" ;;
  esac
done
