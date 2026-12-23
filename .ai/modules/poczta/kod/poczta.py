#!/usr/bin/env python3
"""Mail archive (HOM-123): run mbsync per account in a loop and record the result.

Commands (run inside the container, see README.md):
  loop             one thread per account: mbsync, status file, sleep; default command
  token <account>  print a fresh OAuth2 access token (mbsync PassCmd for Outlook/Hotmail)
  login <account>  one-time Microsoft sign-in (device code); stores the refresh token
  status           print the status files

Status of each account: /stan/<account>.json, private to this module. For the Homepage tile the loop
publishes a summary of them and of the triage in /pub/summary.json every minute (HOM-1995). Secrets: /sekrety/<account>.haslo (IMAP password)
or /sekrety/<account>.oauth.json (refresh token, written by `login`). Secret values are
never printed, logged or put in a status file.
"""
import datetime
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# Account -> kind of secret. Work mailboxes are out of scope (HOM-122) and must not be added.
ACCOUNTS = {"wp": "haslo", "gmail": "haslo", "gmail2": "haslo", "gmail3": "haslo",
            "outlook": "oauth", "hotmail": "oauth"}
# Extra accounts (HOM-139): with an empty POCZTA_<KONTO>_LOGIN they are "nieuzywane", not an error.
OPCJONALNE = ("gmail2", "gmail3")

SEKRETY = os.environ.get("POCZTA_SEKRETY", "/sekrety")
STAN = os.environ.get("POCZTA_STAN", "/stan")
POCZTA = os.environ.get("POCZTA_DANE", "/poczta")
MBSYNCRC = os.environ.get("POCZTA_MBSYNCRC", "/app/mbsyncrc")
MBSYNC = os.environ.get("POCZTA_MBSYNC", "mbsync")
CO_ILE = int(os.environ.get("POCZTA_CO_ILE", "300"))            # s between syncs of one account
LIMIT = int(os.environ.get("POCZTA_LIMIT_CZASU", str(12 * 3600)))  # s; the first full sync is long
MAX_PRZERWA = 6 * 3600                                            # s; longest wait after errors
PUB_DIR = os.environ.get("POCZTA_PUB", "/pub")
PUBLISH_EVERY = 60                                                # s between summaries
TITLES = {"wp": "WP", "gmail": "Gmail", "gmail2": "Gmail 2", "gmail3": "Gmail 3",
          "outlook": "Outlook", "hotmail": "Hotmail"}
# Triage labels on the tile, in two rows: one text of a published file has at most 120 characters.
TRIAGE_FIRST = (("do-zrobienia", "do zrobienia"), ("wazne", "ważne"), ("podejrzane", "podejrzane"),
                ("ludzie", "od ludzi"), ("rachunki", "rachunki"), ("urzedy", "urzędy"),
                ("podroze", "podróże"), ("okazja", "okazje"))
TRIAGE_REST = (("niepewne", "niepewne"), ("alert", "alerty kont"), ("praca", "oferty pracy"),
               ("informacja", "informacje"), ("paragon", "paragony"), ("szum", "szum"),
               ("bez-oceny", "bez oceny"))

# Microsoft identity platform, personal accounts (Outlook.com, Hotmail).
MS_TENANT = os.environ.get("POCZTA_MS_TENANT", "consumers")
MS_AUTH = f"https://login.microsoftonline.com/{MS_TENANT}/oauth2/v2.0"
MS_SCOPE = "https://outlook.office.com/IMAP.AccessAsUser.All offline_access"
TOKEN_ZAPAS = 300  # s; refresh the access token this long before it expires


class BladTokenu(Exception):
    pass


# --- files ------------------------------------------------------------------------

def zapisz_json(path, data, mode=0o644):
    """Write JSON atomically (temp file + rename) with the given mode."""
    tmp = f"{path}.tmp{os.getpid()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def wczytaj_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def plik_sekretu(konto):
    ext = "haslo" if ACCOUNTS[konto] == "haslo" else "oauth.json"
    return os.path.join(SEKRETY, f"{konto}.{ext}")


def policz_wiadomosci(konto):
    """Count messages in the account's Maildir (files in every cur/ and new/)."""
    n = 0
    for root, dirs, files in os.walk(os.path.join(POCZTA, konto)):
        if os.path.basename(root) in ("cur", "new"):
            n += len(files)
            dirs[:] = []
    return n


# --- OAuth2 (Microsoft) -------------------------------------------------------------

def _post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
        except ValueError:
            body = {}
        body.setdefault("error", f"HTTP {e.code}")
        return body


def client_id():
    cid = os.environ.get("POCZTA_MS_CLIENT_ID", "").strip()
    if not cid:
        raise BladTokenu("brak POCZTA_MS_CLIENT_ID w .env (rejestracja aplikacji Microsoft)")
    return cid


def token(konto, now=None):
    """Return a valid access token; refresh it (and store the rotated refresh token)."""
    now = time.time() if now is None else now
    path = plik_sekretu(konto)
    dane = wczytaj_json(path)
    if not dane or not dane.get("refresh_token"):
        raise BladTokenu(f"brak tokenu w {path}: uruchom logowanie (poczta.py login {konto})")
    if dane.get("access_token") and dane.get("wygasa", 0) - TOKEN_ZAPAS > now:
        return dane["access_token"]
    odp = _post(f"{MS_AUTH}/token", {
        "client_id": client_id(), "grant_type": "refresh_token",
        "refresh_token": dane["refresh_token"], "scope": MS_SCOPE})
    if "access_token" not in odp:
        # Only the error code and Microsoft's description, never the request body.
        opis = (odp.get("error_description") or "").splitlines()[0][:200] if odp.get("error_description") else ""
        raise BladTokenu(f"odświeżenie tokenu nie powiodło się: {odp.get('error')} {opis}".strip()
                         + (f"; zaloguj ponownie (poczta.py login {konto})"
                            if odp.get("error") == "invalid_grant" else ""))
    dane["access_token"] = odp["access_token"]
    dane["wygasa"] = now + int(odp.get("expires_in", 3600))
    if odp.get("refresh_token"):
        dane["refresh_token"] = odp["refresh_token"]  # Microsoft rotates refresh tokens
    dane["odswiezono"] = now
    zapisz_json(path, dane, 0o600)
    return dane["access_token"]


def login(konto, wypisz=print, czekaj=time.sleep):
    """Device code sign-in: the owner opens the link on any device and enters the code."""
    if ACCOUNTS.get(konto) != "oauth":
        raise BladTokenu(f"{konto} nie używa OAuth2")
    cid = client_id()
    kod = _post(f"{MS_AUTH}/devicecode", {"client_id": cid, "scope": MS_SCOPE})
    if "device_code" not in kod:
        raise BladTokenu(f"Microsoft odrzucił prośbę o kod: {kod.get('error')} "
                         f"{(kod.get('error_description') or '')[:300]}")
    wypisz(f"Konto {konto}: otwórz {kod['verification_uri']} i wpisz kod {kod['user_code']}.")
    wypisz("Zaloguj się na właściwe konto i zgódź się na dostęp do poczty (IMAP). Czekam…")
    odstep = int(kod.get("interval", 5))
    koniec = time.time() + int(kod.get("expires_in", 900))
    while time.time() < koniec:
        czekaj(odstep)
        odp = _post(f"{MS_AUTH}/token", {
            "client_id": cid, "device_code": kod["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        if "refresh_token" in odp:
            now = time.time()
            zapisz_json(plik_sekretu(konto), {
                "refresh_token": odp["refresh_token"],
                "access_token": odp.get("access_token", ""),
                "wygasa": now + int(odp.get("expires_in", 0)),
                "zalogowano": now}, 0o600)
            wypisz(f"Gotowe: token zapisany w {plik_sekretu(konto)}.")
            return 0
        err = odp.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            odstep += 5
            continue
        raise BladTokenu(f"logowanie przerwane: {err} {(odp.get('error_description') or '')[:300]}")
    raise BladTokenu("kod wygasł, uruchom logowanie jeszcze raz")


# --- sync loop ----------------------------------------------------------------------

def skroc_blad(tekst):
    """Last meaningful lines of mbsync output, short enough for the tile."""
    linie = [l.strip() for l in (tekst or "").splitlines() if l.strip()]
    return " · ".join(linie[-2:])[:300] or "nieznany błąd"


def synchronizuj(konto, now=time.time, run=subprocess.run):
    """Run one mbsync pass for the account and write its status file. Return True on success."""
    path = os.path.join(STAN, f"{konto}.json")
    stan = wczytaj_json(path) or {"konto": konto}
    stan["ostatnia_proba"] = now()
    if konto in OPCJONALNE and not os.environ.get(f"POCZTA_{konto.upper()}_LOGIN", "").strip():
        stan.update(wynik="nieuzywane")
        stan.pop("blad", None)
        zapisz_json(path, stan)
        return False
    if not os.path.exists(plik_sekretu(konto)):
        stan.update(wynik="brak-sekretu", blad=f"brak pliku {plik_sekretu(konto)}")
        zapisz_json(path, stan)
        return False
    stan.update(wynik="w-toku", start=stan["ostatnia_proba"])
    zapisz_json(path, stan)
    os.makedirs(os.path.join(POCZTA, konto), exist_ok=True)  # mbsync needs the store root
    try:
        r = run([MBSYNC, "-c", MBSYNCRC, "-q", konto], capture_output=True, text=True,
                timeout=LIMIT, stdin=subprocess.DEVNULL)
        ok, blad = r.returncode == 0, skroc_blad(r.stderr or r.stdout)
    except subprocess.TimeoutExpired:
        ok, blad = False, f"przekroczony limit czasu ({LIMIT // 3600} h)"
    except OSError as e:
        ok, blad = False, f"nie uruchomiono mbsync: {e}"
    koniec = now()
    stan["czas_s"] = round(koniec - stan.pop("start"))
    stan["wiadomosci"] = policz_wiadomosci(konto)
    if ok:
        stan.update(wynik="ok", ostatni_sukces=koniec, bledy_z_rzedu=0)
        stan.pop("blad", None)
    else:
        stan.update(wynik="blad", blad=blad, bledy_z_rzedu=stan.get("bledy_z_rzedu", 0) + 1)
    zapisz_json(path, stan)
    print(f"{konto}: {'ok' if ok else 'BŁĄD ' + blad} ({stan['czas_s']} s, {stan['wiadomosci']} wiad.)",
          flush=True)
    return ok


def przerwa(bledy_z_rzedu):
    """Wait before the next pass: normal interval, doubled after each error (max 6 h).
    Repeated failed logins could get an account blocked at the provider."""
    return min(CO_ILE * (2 ** min(bledy_z_rzedu, 10)), MAX_PRZERWA)


def watek_konta(konto):
    while True:
        try:
            synchronizuj(konto)
        except Exception as e:  # keep the thread alive; the error lands in the status file
            print(f"{konto}: nieoczekiwany błąd {type(e).__name__}: {e}", flush=True)
            zapisz_json(os.path.join(STAN, f"{konto}.json"),
                        {**(wczytaj_json(os.path.join(STAN, f"{konto}.json")) or {}),
                         "konto": konto, "wynik": "blad", "blad": f"{type(e).__name__}: {e}"[:300],
                         "bledy_z_rzedu": (wczytaj_json(os.path.join(STAN, f"{konto}.json")) or {})
                         .get("bledy_z_rzedu", 0) + 1})
        time.sleep(przerwa((wczytaj_json(os.path.join(STAN, f"{konto}.json")) or {}).get("bledy_z_rzedu", 0)))


# --- published summary (HOM-1995) ---------------------------------------------------

def stamp(ts):
    return time.strftime("%d.%m %H:%M", time.localtime(ts))


def failing(s):
    """A failed account stays failed while the next try runs, until a pass succeeds."""
    state = s.get("wynik")
    return state == "blad" or (state == "w-toku" and bool(s.get("bledy_z_rzedu"))) \
        or (state == "brak-sekretu" and bool(s.get("ostatni_sukces")))


def account_line(s):
    if not s:
        return "brak stanu"
    last = s.get("ostatni_sukces")
    if s.get("wynik") == "nieuzywane":
        return "nieużywane"
    if failing(s):
        return "błąd, " + (f"ostatnio OK {stamp(last)}" if last else "jeszcze bez udanej synchronizacji")
    if s.get("wynik") == "brak-sekretu":
        return "czeka na konfigurację"
    if not last:
        return "pierwsza synchronizacja"
    n = s.get("wiadomosci")
    return f"OK {stamp(last)}" + (f" · {n:,} wiad.".replace(",", " ") if isinstance(n, int) else "")


def triage_line(s, now):
    if not s or not s.get("ts"):
        return "nie wdrożony"
    if now - s["ts"] > max(3 * s.get("co_ile", 600), 600):
        return f"❌ nie działa, ostatnio {stamp(s['ts'])}"
    blad = s.get("blad")
    known = {"brak-klucza": "czeka na klucz Jev", "limit-dzienny": "⚠️ limit dzienny Jev"}
    return known.get(blad, "❌ błąd oceny") if blad else f"OK {stamp(s['ts'])}"


def report_line(rap):
    if rap.get("wyslany"):
        return "wysłany" + (f" {stamp(rap['ts'])}" if rap.get("ts") else "")
    if rap.get("blad") == "brak-webhooka":
        return "tylko w pliku"
    return "⚠️ błąd wysyłki" if rap.get("blad") else "jeszcze nie wysłany"


def counts_line(counts, labels):
    return ", ".join(f"{min(counts[key], 9999)} {name}" for key, name in labels
                     if isinstance(counts.get(key), int) and counts[key] > 0) or "brak"


def summary(accounts, triage, now):
    """The published file. Only fixed texts, times and counts: error texts of mbsync, Jev and the
    report may quote an address, so they stay in the private state files."""
    triage = triage or {}
    counts = triage.get("dzis") or {}
    out = {"schema": 1, "pairs": [[TITLES[k], account_line(accounts.get(k))] for k in ACCOUNTS] + [
        ["Odsiew", triage_line(triage, now)],
        ["Dziś, ważniejsze", counts_line(counts, TRIAGE_FIRST)],
        ["Dziś, pozostałe", counts_line(counts, TRIAGE_REST)],
        ["Raport", report_line(triage.get("raport") or {})]]}
    used = [accounts.get(k) or {} for k in ACCOUNTS if (accounts.get(k) or {}).get("wynik") != "nieuzywane"]
    times = [s["ostatni_sukces"] for s in used if s.get("ostatni_sukces")]
    # An account without any state makes the freshness unknown: no date, and the tile warns.
    if times and all(used):
        out["generated_at"] = datetime.datetime.fromtimestamp(
            min(times), datetime.timezone.utc).isoformat(timespec="seconds")
    failed = [TITLES[k] for k in ACCOUNTS if failing(accounts.get(k) or {})]
    if failed:
        out["error"] = "błąd synchronizacji: " + ", ".join(failed)
    return out


def publish(now=time.time):
    """A failure is only logged: this thread keeps the sync threads alive, and the reader sees the
    old file age."""
    try:
        zapisz_json(os.path.join(PUB_DIR, "summary.json"), summary(
            {k: wczytaj_json(os.path.join(STAN, f"{k}.json")) for k in ACCOUNTS},
            wczytaj_json(os.path.join(STAN, "odsiew.json")), now()))
    except Exception as e:
        print(f"summary.json: BŁĄD {type(e).__name__}", flush=True)


def petla():
    os.makedirs(STAN, exist_ok=True)
    for i, konto in enumerate(ACCOUNTS):
        threading.Thread(target=watek_konta, args=(konto,), daemon=True, name=konto).start()
        time.sleep(2 if i < len(ACCOUNTS) - 1 else 0)
    while True:
        publish()
        time.sleep(PUBLISH_EVERY)


def main(argv):
    if not argv or argv[0] == "loop":
        petla()
        return 0
    cmd, konto = argv[0], (argv[1] if len(argv) > 1 else "")
    if cmd == "status":
        for k in ACCOUNTS:
            print(k, json.dumps(wczytaj_json(os.path.join(STAN, f"{k}.json")), ensure_ascii=False))
        return 0
    if cmd in ("token", "login") and konto in ACCOUNTS:
        try:
            if cmd == "token":
                sys.stdout.write(token(konto))
                return 0
            return login(konto)
        except BladTokenu as e:
            print(f"{konto}: {e}", file=sys.stderr)
            return 1
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
