#!/usr/bin/env python3
"""merge-guard-rundy (HOM-1011): the owner adds fix rounds of a PR from the merge-guard panel.

    merge-guard-rundy.py              # the server (merge-guard-rundy.service, root, CT 103)
    merge-guard-rundy.py --nowy-sekret [--nadpisz]   # the owner, once: TOTP secret + otpauth URI

POST /dodaj  JSON {"pr": 123, "n": 3, "hom": "HOM-45", "kod": "123456"} -> appends one line
             `<pr> <n> HOM-xx panel <UTC>` to the rounds file merge-guard reads
             (scripts/agent/merge_guard/sources.extra_rounds: the largest n of a PR counts).
GET  /zdrowie  200 "ok"

Why a separate root service (HOM-865 A3): the rounds file belongs to root, so an agent cannot grant
itself rounds. The panel and every agent run as `claude` on a LAN without logins, so a request
proves nothing by itself. Only a TOTP code from the owner's phone does: its secret is a root-only
file (0600) that no agent can read. One effect only (policy clean-workflow): append one line.

Rules: a code of the current 30 s step or one step either side, never a step used before (replay);
5 bad codes in 15 min close the door for 15 min (whoever sent them); n must be 1..9 and above the
grant in the file; the rounds file must stay a regular root file not writable by group or others,
else nothing is written. Standard library only; installed from origin/main by `zainstaluj`, never
run from a working tree that `claude` can change.

Environment: MERGE_GUARD_RUNDY_PORT (8091), MERGE_GUARD_RUNDY_HOST (0.0.0.0),
MERGE_GUARD_RUNDY_ORIGIN (http://192.168.51.15:8090, the panel, for CORS),
MERGE_GUARD_RUNDY_FILE, MERGE_GUARD_RUNDY_SECRET, MERGE_GUARD_RUNDY_STATE (paths below).
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import struct
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

ROUNDS_FILE = "/etc/homelab/merge-guard-rundy"
SECRET_FILE = "/etc/homelab/merge-guard-rundy.totp"
STATE_FILE = "/var/lib/merge-guard-rundy/stan.json"
ORIGIN = "http://192.168.51.15:8090"
STEP = 30                     # RFC 6238 defaults: 30 s, 6 digits, HMAC-SHA1
DIGITS = 6
DRIFT = 1                     # steps accepted either side of now
MAX_BAD = 5                   # bad codes ...
BAD_WINDOW = 15 * 60          # ... within this window close the door ...
LOCKOUT = 15 * 60             # ... for this long
MAX_N = 9                     # the reader skips a longer number; past 9 only closing is left
MAX_BODY = 1024
OWNER = 0                     # uid of the rounds and secret files (tests patch it)
# the reader's line (sources.ROUNDS_LINE): `<PR> <N> HOM-xx [reason]`
ROUNDS_LINE = re.compile(r"(\d{1,9})\s+([1-9])\s+HOM-\d+(?:\s.*)?")
HOM_RE = re.compile(r"HOM-[1-9]\d{0,5}")
CODE_RE = re.compile(r"\d{6}")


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

def parse_request(body):
    try:
        data = json.loads(body)
    except ValueError:
        raise Refused(400, "zapytanie nie jest JSON-em")
    if not isinstance(data, dict):
        raise Refused(400, "zapytanie nie jest obiektem")
    pr, n, hom, code = data.get("pr"), data.get("n"), data.get("hom"), data.get("kod")
    if not isinstance(pr, int) or isinstance(pr, bool) or not 1 <= pr <= 999999:
        raise Refused(400, "zły numer PR-a")
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= MAX_N:
        raise Refused(400, "liczba rund poza 1..%d" % MAX_N)
    if not isinstance(hom, str) or not HOM_RE.fullmatch(hom):
        raise Refused(400, "zły numer zadania (HOM-xx)")
    if not isinstance(code, str) or not CODE_RE.fullmatch(code):
        raise Refused(400, "kod TOTP to 6 cyfr")
    return pr, n, hom, code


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

class Handler(BaseHTTPRequestHandler):
    server_version = "merge-guard-rundy"
    sys_version = ""

    def _reply(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        for name, value in (("Content-Type", "application/json; charset=utf-8"),
                            ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                            ("X-Content-Type-Options", "nosniff"),
                            ("Access-Control-Allow-Origin", self.server.origin),
                            ("Access-Control-Allow-Methods", "POST"),
                            ("Access-Control-Allow-Headers", "Content-Type"), ("Vary", "Origin")):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_OPTIONS(self):
        self._reply(204 if self.path == "/dodaj" else 404, {})

    def do_GET(self):
        if self.path == "/zdrowie":
            self._reply(200, {"ok": True})
        else:
            self._reply(404, {"ok": False, "blad": "nie ma takiej ścieżki"})

    def do_POST(self):
        if self.path != "/dodaj":
            self._reply(404, {"ok": False, "blad": "nie ma takiej ścieżki"})
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            self._reply(413, {"ok": False, "blad": "zapytanie za duże albo puste"})
            return
        body = self.rfile.read(length)
        try:
            reply = grant(body, time.time(), self.server.rounds_file, self.server.secret_file,
                          self.server.state_file)
        except Refused as e:
            self.log_message("odmowa %d: %s", e.code, e.text)
            self._reply(e.code, {"ok": False, "blad": e.text})
            return
        except Exception as e:  # noqa: BLE001 - the type only, never a secret or file text
            self.log_message("błąd: %s", type(e).__name__)
            self._reply(500, {"ok": False, "blad": "błąd usługi"})
            return
        self.log_message("dopisano: %s", reply["linia"])
        self._reply(200, reply)


def make_server(host, port, origin=ORIGIN, rounds_file=ROUNDS_FILE, secret_file=SECRET_FILE,
                state_file=STATE_FILE):
    # one request at a time (no threads): the state file and the rounds file need no lock
    server = HTTPServer((host, port), Handler)
    server.origin, server.rounds_file = origin, rounds_file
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
                         env.get("MERGE_GUARD_RUNDY_ORIGIN", ORIGIN),
                         env.get("MERGE_GUARD_RUNDY_FILE", ROUNDS_FILE), secret_file,
                         env.get("MERGE_GUARD_RUNDY_STATE", STATE_FILE))
    print("merge-guard-rundy: port %d" % port, flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
