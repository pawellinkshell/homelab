#!/bin/bash
# Interactive setup of the mail archive secrets (HOM-123), run by the owner as root in CT 101:
#   pct enter 101      (on pve), then:   /usr/local/sbin/poczta-konfiguruj
# Installed root-owned as /usr/local/sbin/poczta-konfiguruj: /opt/poczta is writable by uid 1000
# (the agent), so a script there could be swapped before root runs it.
# Asks for logins, the WP password, the Gmail app passwords (extra Gmail accounts only when set) and the Microsoft client ID,
# writes them to /opt/poczta/.env and /opt/poczta/sekrety/ (600, uid 1000), recreates the
# container and optionally runs the Microsoft device-code login. Passwords are read with
# `read -rs`: never echoed, never in shell history. Enter on an empty prompt keeps the old value.
# Started as root, it first drops to uid 1000 (setpriv, with the docker group): every file in
# the uid-1000 directory is read and written with uid 1000's own rights, so a symlink planted
# there cannot make root read or write anything. As extra hygiene it refuses symlinked .env,
# sekrety and stan, writes new files in a temp dir and renames them into place, and never
# reads .env.example (built-in template). Owner-facing text is Polish.
set -euo pipefail

DIR="${POCZTA_DIR:-/opt/poczta}"
ENV="$DIR/.env"
SEK="$DIR/sekrety"
OWNER="${POCZTA_OWNER:-1000:1000}"  # overridable only for tests

if [[ $EUID -eq 0 ]]; then
  home=$(getent passwd "${OWNER%%:*}" | cut -d: -f6)
  exec setpriv --reuid="${OWNER%%:*}" --regid="${OWNER##*:}" --init-groups \
    env HOME="${home:-/tmp}" bash "$0" "$@"
fi
cd "$DIR"

for p in "$ENV" "$SEK" "$DIR/stan"; do
  if [[ -L "$p" ]]; then
    echo "BŁĄD: $p jest dowiązaniem symbolicznym; przerywam (usuń je i uruchom ponownie)." >&2
    exit 1
  fi
done
umask 077
WORK=$(mktemp -d "$DIR/.poczta-konf.XXXXXX")  # 700, same filesystem as the targets
trap 'rm -rf "$WORK"' EXIT

put() {  # put DEST: move $WORK/new to DEST by rename (600, OWNER)
  chown -h "$OWNER" "$WORK/new"
  mv -fT "$WORK/new" "$1"
}
if [[ ! -f "$ENV" ]]; then
  # Built-in template (same keys as .env.example): nothing is read from the uid-1000 directory.
  cat > "$WORK/new" <<'EOF'
# Archiwum poczty (HOM-123), utworzone przez poczta-konfiguruj. Bez haseł: te są w sekrety/.
POCZTA_WP_LOGIN=
POCZTA_GMAIL_LOGIN=
POCZTA_GMAIL2_LOGIN=
POCZTA_GMAIL3_LOGIN=
POCZTA_OUTLOOK_LOGIN=
POCZTA_HOTMAIL_LOGIN=
POCZTA_MS_CLIENT_ID=
POCZTA_CO_ILE=300
ODSIEW_CO_ILE=600
ODSIEW_LIMIT_DZIENNY=1000
ODSIEW_RAPORT_GODZINA=07:00
ODSIEW_TRESC_MAX=1500
TS_AUTHKEY=
EOF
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
ask_login POCZTA_GMAIL2_LOGIN  "Adres Gmail 2 (puste = nieużywane)"
ask_login POCZTA_GMAIL3_LOGIN  "Adres Gmail 3 (puste = nieużywane)"
ask_login POCZTA_OUTLOOK_LOGIN "Adres Outlook"
ask_login POCZTA_HOTMAIL_LOGIN "Adres Hotmail"
echo
echo "-- Hasła (nie widać ich przy wpisywaniu) --"
ask_secret wp.haslo    "Hasło do poczty WP" 0
ask_secret gmail.haslo "Hasło aplikacji Gmail (16 znaków)" 1
[[ -n "$(get POCZTA_GMAIL2_LOGIN)" ]] && ask_secret gmail2.haslo "Hasło aplikacji Gmail 2 (16 znaków)" 1
[[ -n "$(get POCZTA_GMAIL3_LOGIN)" ]] && ask_secret gmail3.haslo "Hasło aplikacji Gmail 3 (16 znaków)" 1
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
for k in wp gmail gmail2 gmail3 outlook hotmail; do
  f="$DIR/stan/$k.json"
  [[ -L "$f" ]] && f=/dev/null
  w=$(sed -n 's/.*"wynik": "\([^"]*\)".*/\1/p' "$f" 2>/dev/null | head -1 || true)
  b=$(sed -n 's/.*"blad": "\(.*\)".*/\1/p' "$f" 2>/dev/null | head -1 || true)
  case "$w" in
    ok) echo "  $k: ✅ OK" ;;
    w-toku) echo "  $k: 🔄 pobiera (pierwsza synchronizacja może trwać godziny)" ;;
    brak-sekretu) echo "  $k: ⚪ brak hasła lub logowania" ;;
    nieuzywane) echo "  $k: — nieużywane (brak adresu)" ;;
    blad) echo "  $k: ❌ $b" ;;
    *) echo "  $k: ? (sprawdź kafelek za kilka minut)" ;;
  esac
done
