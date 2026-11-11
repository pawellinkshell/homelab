#!/bin/bash
# Interactive setup of the mail archive secrets (HOM-123), run by the owner as root in CT 101:
#   pct enter 101      (on pve), then:   /opt/poczta/konfiguruj.sh
# Asks for logins, the WP password, the Gmail app password and the Microsoft client ID,
# writes them to /opt/poczta/.env and /opt/poczta/sekrety/ (600, uid 1000), recreates the
# container and optionally runs the Microsoft device-code login. Passwords are read with
# `read -rs`: never echoed, never in shell history. Enter on an empty prompt keeps the old value.
# Owner-facing text is Polish.
set -euo pipefail

DIR="${POCZTA_DIR:-/opt/poczta}"
ENV="$DIR/.env"
SEK="$DIR/sekrety"
OWNER="${POCZTA_OWNER:-1000:1000}"  # overridable only for tests
cd "$DIR"

[[ -f "$ENV" ]] || install -m 600 .env.example "$ENV"
install -d -m 700 "$SEK"
chown "$OWNER" "$ENV" "$SEK"
chmod 600 "$ENV"

get() { sed -n "s/^$1=//p" "$ENV" | tail -1; }
set_env() {  # set_env KEY VALUE: replace the line or append it
  local tmp
  tmp=$(mktemp "$DIR/.env.XXXXXX")
  awk -v k="$1" -v v="$2" 'BEGIN{done=0} index($0, k"=")==1 {print k"="v; done=1; next} {print} END{if(!done) print k"="v}' "$ENV" > "$tmp"
  chmod 600 "$tmp"; chown "$OWNER" "$tmp"; mv "$tmp" "$ENV"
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
  local state="brak"; [[ -s "$f" ]] && state="zapisane"
  read -rs -p "$2 [$state, Enter = bez zmian]: " val; echo
  [[ "$3" == 1 ]] && val="${val// /}"
  if [[ -n "$val" ]]; then
    ( umask 077; printf '%s' "$val" > "$f" ); chown "$OWNER" "$f"; chmod 600 "$f"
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
    state="brak"; [[ -s "$SEK/$k.oauth.json" ]] && state="już zalogowane"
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
