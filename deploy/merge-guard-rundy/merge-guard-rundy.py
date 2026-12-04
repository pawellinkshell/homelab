#!/usr/bin/env python3
"""merge-guard-rundy (HOM-1011): the owner adds fix rounds of a PR, from a page of this service.

    merge-guard-rundy.py              # the server (merge-guard-rundy.service, root, CT 103)
    merge-guard-rundy.py --nowy-sekret [--nadpisz]   # the owner, once: TOTP secret + otpauth URI

GET  /?pr=N&od=K&hom=HOM-xx  the form (plain HTML, no script): PR, the grant in the rounds file, a
             choice of the new grant, HOM-xx, the TOTP code. `od` and `hom` only preselect; the
             merge-guard panel links here for a PR with used-up rounds.
POST /dodaj  form fields pr, n, hom, kod -> appends one line `<pr> <n> HOM-xx panel <UTC>` to the
             rounds file merge-guard reads (scripts/agent/merge_guard/sources.extra_rounds: the
             largest n of a PR counts) and shows the line written.
GET  /zdrowie  200 {"ok": true}

Why a separate root service with its own page (HOM-865 A3): the rounds file belongs to root, so an
agent cannot grant itself rounds. The panel and every agent run as `claude` on a LAN without
logins, so a request proves nothing by itself. Only a TOTP code from the owner's phone does: its
secret is a root-only file (0600) that no agent can read. The code is typed only into this page,
served from root-owned files: a page that `claude` serves (the panel) could send the code into
another request. One effect only (policy clean-workflow): append one line.

Rules: a code of the current 30 s step or one step either side, never a step used before (replay);
5 bad codes in 15 min close the door for 15 min (whoever sent them: an agent can keep the owner
out, the shell path stays); n must be 1..9 and above the grant in the file; the rounds file must
stay a regular root file not writable by group or others, else nothing is written. A request has
10 s. Standard library only; installed from origin/main by `zainstaluj`, never run from a working
tree that `claude` can change.

Environment: MERGE_GUARD_RUNDY_PORT (8091), MERGE_GUARD_RUNDY_HOST (0.0.0.0),
MERGE_GUARD_RUNDY_FILE, MERGE_GUARD_RUNDY_SECRET, MERGE_GUARD_RUNDY_STATE (paths below).
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import stat
import struct
import sys
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

ROUNDS_FILE = "/etc/homelab/merge-guard-rundy"
SECRET_FILE = "/etc/homelab/merge-guard-rundy.totp"
STATE_FILE = "/var/lib/merge-guard-rundy/stan.json"
STEP = 30                     # RFC 6238 defaults: 30 s, 6 digits, HMAC-SHA1
DIGITS = 6
DRIFT = 1                     # steps accepted either side of now
MAX_BAD = 5                   # bad codes ...
BAD_WINDOW = 15 * 60          # ... within this window close the door ...
LOCKOUT = 15 * 60             # ... for this long
BASE_ROUNDS = 2               # engine.MAX_ROUNDS, only to show the limit (a test compares)
MAX_N = 9                     # the reader skips a longer number; past 9 only closing is left
MAX_BODY = 1024
OWNER = 0                     # uid of the rounds and secret files (tests patch it)
# the reader's line (sources.ROUNDS_LINE): `<PR> <N> HOM-xx [reason]`
ROUNDS_LINE = re.compile(r"(\d{1,9})\s+([1-9])\s+HOM-\d+(?:\s.*)?")
HOM_RE = re.compile(r"HOM-[1-9]\d{0,5}")
CODE_RE = re.compile(r"\d{6}")
NUMBER_RE = re.compile(r"[1-9]\d{0,5}")
TIMEOUT = 10                  # s per request: a slow client must not block the one thread
# the page is the service's own: no script, posts only to itself, never inside another page
CSP = ("default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; "
       "frame-ancestors 'none'")


class Refused(Exception):
    """A request the service turns down: the HTTP code and a Polish text for the page."""

    def __init__(self, code, text):
        super().__init__(text)
        self.code = code
        self.text = text


# --- TOTP (RFC 4226 / RFC 6238) -------------------------------------------------------------

def hotp(key, counter, digits=DIGITS):
    mac = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack(">I", mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return "%0*d" % (digits, value % 10 ** digits)


def decode_secret(text):
    clean = re.sub(r"\s", "", text).upper().rstrip("=")
    if not clean or not re.fullmatch(r"[A-Z2-7]+", clean):
        raise ValueError("not base32")
    return base64.b32decode(clean + "=" * (-len(clean) % 8))


def matching_step(key, code, now, last):
    """The step of `code` within DRIFT of now and after `last`, else None (wrong or replayed)."""
    current = int(now) // STEP
    for counter in range(current - DRIFT, current + DRIFT + 1):
        if counter > last and hmac.compare_digest(hotp(key, counter), code):
            return counter
    return None


# --- files ----------------------------------------------------------------------------------

def read_root_file(path, private=False):
    """Text of a regular file owned by root, not writable by group or others (and, `private`,
    not readable by them either); anything else raises Refused (fail closed)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        raise Refused(503, "brak pliku %s: uruchom zainstaluj" % os.path.basename(path))
    except OSError:  # a symlink (O_NOFOLLOW) or no access: fail closed
        raise Refused(503, "pliku %s nie da się bezpiecznie otworzyć" % os.path.basename(path))
    with open(fd, encoding="utf-8") as f:
        st = os.fstat(f.fileno())
        bad = 0o077 if private else 0o022
        if not stat.S_ISREG(st.st_mode) or st.st_uid != OWNER or st.st_mode & bad:
            raise Refused(503, "plik %s ma złego właściciela albo prawa" % os.path.basename(path))
        return f.read()


def current_grant(text, pr):
    """The grant the reader sees for `pr`: the largest N of its lines, 0 without one."""
    found = [int(m.group(2)) for m in map(ROUNDS_LINE.fullmatch, (x.strip() for x in text.splitlines()))
             if m and int(m.group(1)) == pr]
    return max(found, default=0)


def append_line(path, line):
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != OWNER or st.st_mode & 0o022:
            raise Refused(503, "plik rund ma złego właściciela albo prawa")
        os.write(fd, (line + "\n").encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)


def load_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        last = data.get("ostatni_krok")
        bad = data.get("bledy")
        return {"ostatni_krok": last if isinstance(last, int) else 0,
                "bledy": [t for t in bad if isinstance(t, (int, float))] if isinstance(bad, list) else []}
    except FileNotFoundError:
        return {"ostatni_krok": 0, "bledy": []}
    except (OSError, ValueError):
        # an unreadable state would forget the used steps: refuse until the owner looks
        raise Refused(503, "stan usługi nieczytelny")


def save_state(path, state):
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with open(fd, "w", encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# --- the one action -------------------------------------------------------------------------

def form_fields(body):
    """The four fields of a form body, each exactly once, else Refused."""
    try:
        data = urllib.parse.parse_qs(body.decode("ascii"), keep_blank_values=True,
                                     max_num_fields=8)
    except (UnicodeDecodeError, ValueError):
        raise Refused(400, "zapytanie nie jest formularzem")
    fields = {}
    for name in ("pr", "n", "hom", "kod"):
        values = data.get(name) or []
        if len(values) != 1:
            raise Refused(400, "brak pola %s albo podane kilka razy" % name)
        fields[name] = values[0].strip()
    return fields


def parse_request(body):
    f = form_fields(body)
    if not NUMBER_RE.fullmatch(f["pr"]):
        raise Refused(400, "zły numer PR-a")
    if not re.fullmatch(r"[1-9]", f["n"]) or int(f["n"]) > MAX_N:
        raise Refused(400, "przydział poza 1..%d" % MAX_N)
    if not HOM_RE.fullmatch(f["hom"]):
        raise Refused(400, "zły numer zadania (HOM-xx)")
    if not CODE_RE.fullmatch(f["kod"]):
        raise Refused(400, "kod TOTP to 6 cyfr")
    return int(f["pr"]), int(f["n"]), f["hom"], f["kod"]


def grant(body, now, rounds_file=ROUNDS_FILE, secret_file=SECRET_FILE, state_file=STATE_FILE):
    """Checks one request and appends its line. Returns the reply dict; raises Refused."""
    state = load_state(state_file)
    state["bledy"] = [t for t in state["bledy"] if now - t < max(BAD_WINDOW, LOCKOUT)]
    recent = [t for t in state["bledy"] if now - t < BAD_WINDOW]
    if len(recent) >= MAX_BAD and now - max(recent) < LOCKOUT:
        raise Refused(429, "za dużo złych kodów: spróbuj za %d min"
                      % ((LOCKOUT - (now - max(recent))) // 60 + 1))
    pr, n, hom, code = parse_request(body)
    key = decode_secret(read_root_file(secret_file, private=True))
    step = matching_step(key, code, now, state["ostatni_krok"])
    if step is None:
        state["bledy"].append(now)
        save_state(state_file, state)
        raise Refused(403, "zły albo już użyty kod TOTP")
    state["ostatni_krok"] = step  # used up, also when the request is refused below
    state["bledy"] = []
    save_state(state_file, state)
    before = current_grant(read_root_file(rounds_file), pr)
    if n <= before:
        raise Refused(409, "PR #%d ma już przydział %d (nowy musi być większy)" % (pr, before))
    line = "%d %d %s panel %s" % (pr, n, hom, time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(now)))
    append_line(rounds_file, line)
    return {"ok": True, "pr": pr, "przydzial": n, "poprzedni": before, "linia": line}


# --- HTTP -----------------------------------------------------------------------------------

STYLE = ("body{font:16px/1.5 system-ui,sans-serif;max-width:34em;margin:24px auto;padding:0 16px;"
         "color:#1d1d1b;background:#f6f4ef}h1{font-size:22px}label{display:block;margin:12px 0 4px}"
         "input,select,button{font:inherit;padding:6px 8px}button{margin-top:16px}"
         ".bad{color:#a8321c}.ok{color:#2f6b2f}code{background:#e9e5dc;padding:1px 4px}"
         "@media (prefers-color-scheme:dark){body{color:#ece9e2;background:#1d1d1b}"
         "code{background:#33322e}}")


def page(title, *parts):
    return ("<!doctype html><html lang=\"pl\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>%s</title><style>%s</style></head><body><h1>%s</h1>%s</body></html>"
            % (html.escape(title), STYLE, html.escape(title), "".join(parts))).encode("utf-8")


def form_page(query, rounds_file):
    """The form for `?pr=N&od=K&hom=HOM-xx`; every value is checked and escaped."""
    q = urllib.parse.parse_qs(query, max_num_fields=8)
    one = lambda name: (q.get(name) or [""])[0].strip()  # noqa: E731
    pr = int(one("pr")) if NUMBER_RE.fullmatch(one("pr")) else None
    od = int(one("od")) if re.fullmatch(r"[1-9]", one("od")) else 1
    hom = one("hom") if HOM_RE.fullmatch(one("hom")) else ""
    parts = ["<p>Rundy poprawek ponad limit %d. Kod wpisuj tylko na tej stronie, gdy pasek adresu "
             "pokazuje port <code>:8091</code>.</p>" % BASE_ROUNDS]
    current = 0
    if pr is not None:
        try:
            current = current_grant(read_root_file(rounds_file), pr)
        except Refused as e:
            parts.append('<p class="bad">%s</p>' % html.escape(e.text))
        parts.append("<p>PR <strong>#%d</strong>: obecny przydział %d (limit %d).</p>"
                     % (pr, current, BASE_ROUNDS + current))
    first = max(current + 1, od)
    if first > MAX_N:
        parts.append('<p class="bad">Przydział doszedł do %d: zostaje zamknięcie PR-a.</p>' % MAX_N)
        return page("Dodaj rundy", *parts)
    options = "".join('<option value="%d">+%d (przydział %d, limit %d)</option>'
                      % (g, g - current, g, BASE_ROUNDS + g) for g in range(first, MAX_N + 1))
    pr_field = ('<input type="hidden" name="pr" value="%d">' % pr if pr is not None else
                '<label for="pr">Numer PR-a</label><input id="pr" name="pr" required '
                'inputmode="numeric" pattern="[1-9][0-9]{0,5}">')
    parts.append('<form method="post" action="/dodaj">%s'
                 '<label for="n">Ile rund dodać</label><select id="n" name="n">%s</select>'
                 '<label for="hom">Zadanie</label><input id="hom" name="hom" required size="10" '
                 'pattern="HOM-[1-9][0-9]{0,5}" placeholder="HOM-xx" value="%s">'
                 '<label for="kod">Kod TOTP</label><input id="kod" name="kod" required size="7" '
                 'maxlength="6" pattern="[0-9]{6}" inputmode="numeric" autocomplete="one-time-code">'
                 '<br><button type="submit">Dodaj rundy</button></form>'
                 % (pr_field, options, html.escape(hom)))
    return page("Dodaj rundy", *parts)


class Handler(BaseHTTPRequestHandler):
    server_version = "merge-guard-rundy"
    sys_version = ""
    timeout = TIMEOUT

    def _send(self, code, kind, body):
        self.send_response(code)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))),
                            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                            ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", CSP)):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _html(self, code, body):
        self._send(code, "text/html; charset=utf-8", body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        if path == "/zdrowie":
            self._send(200, "application/json", b'{"ok": true}')
        elif path == "/":
            self._html(200, form_page(query, self.server.rounds_file))
        else:
            self._html(404, page("Nie ma takiej strony"))

    def do_POST(self):
        if self.path != "/dodaj":
            self._html(404, page("Nie ma takiej strony"))
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            self._html(413, page("Odmowa", '<p class="bad">Zapytanie za duże albo puste.</p>'))
            return
        body = self.rfile.read(length)
        try:
            reply = grant(body, time.time(), self.server.rounds_file, self.server.secret_file,
                          self.server.state_file)
        except Refused as e:
            self.log_message("odmowa %d: %s", e.code, e.text)
            self._html(e.code, page("Odmowa", '<p class="bad">%s.</p><p><a href="/">Wróć</a></p>'
                                    % html.escape(e.text)))
            return
        except Exception as e:  # noqa: BLE001 - the type only, never a secret or file text
            self.log_message("błąd: %s", type(e).__name__)
            self._html(500, page("Błąd usługi", "<p>Szczegóły w dzienniku usługi.</p>"))
            return
        self.log_message("dopisano: %s", reply["linia"])
        self._html(200, page("Dodano rundy",
                             '<p class="ok">PR #%d: przydział %d (był %d), limit %d.</p>'
                             % (reply["pr"], reply["przydzial"], reply["poprzedni"],
                                BASE_ROUNDS + reply["przydzial"]),
                             "<p>Dopisana linia: <code>%s</code></p>" % html.escape(reply["linia"]),
                             "<p>merge-guard podejmie PR w następnym przebiegu (do minuty).</p>"))


def make_server(host, port, rounds_file=ROUNDS_FILE, secret_file=SECRET_FILE,
                state_file=STATE_FILE):
    # one request at a time (no threads, TIMEOUT each): the state and rounds files need no lock
    server = HTTPServer((host, port), Handler)
    server.rounds_file = rounds_file
    server.secret_file, server.state_file = secret_file, state_file
    return server


def new_secret(path, overwrite=False):
    """Writes a fresh TOTP secret (root, 0600) and returns the otpauth URI for the phone."""
    if os.path.exists(path) and not overwrite:
        raise SystemExit("%s już istnieje; nowy sekret tylko z --nadpisz" % path)
    text = base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with open(fd, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    os.replace(tmp, path)
    return "otpauth://totp/homelab:merge-guard-rundy?secret=%s&issuer=homelab" % text


def main(argv=None, env=None):
    argv = sys.argv[1:] if argv is None else argv
    env = os.environ if env is None else env
    secret_file = env.get("MERGE_GUARD_RUNDY_SECRET", SECRET_FILE)
    if argv[:1] == ["--nowy-sekret"]:
        print(new_secret(secret_file, overwrite="--nadpisz" in argv))
        return 0
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        port = int(env.get("MERGE_GUARD_RUNDY_PORT", "8091"))
    except ValueError:
        port = 0
    if not 1 <= port <= 65535:
        print("merge-guard-rundy: zły MERGE_GUARD_RUNDY_PORT", file=sys.stderr)
        return 2
    server = make_server(env.get("MERGE_GUARD_RUNDY_HOST", "0.0.0.0"), port,
                         env.get("MERGE_GUARD_RUNDY_FILE", ROUNDS_FILE), secret_file,
                         env.get("MERGE_GUARD_RUNDY_STATE", STATE_FILE))
    print("merge-guard-rundy: port %d" % port, flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
