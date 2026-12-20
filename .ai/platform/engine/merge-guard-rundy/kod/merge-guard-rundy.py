#!/usr/bin/env python3
"""merge-guard-rundy (HOM-1011): the owner adds fix rounds of a PR, from a page of this service.

    merge-guard-rundy.py              # the server (merge-guard-rundy.service, root, CT 103)
    merge-guard-rundy.py --nowy-sekret [--nadpisz]   # the owner, once: TOTP secret + otpauth URI

GET  /?pr=N&od=K&hom=HOM-xx  the form (plain HTML, no script): PR, the grant in the rounds file, a
             choice of the new grant, HOM-xx, the TOTP code. `od` and `hom` only preselect; the
             merge-guard panel links here for a PR with used-up rounds.
POST /dodaj  form fields pr, n, hom, kod -> appends one line `<pr> <n> HOM-xx panel <UTC>` to the
             rounds file merge-guard reads (.ai/platform/engine/merge-guard/kod/merge_guard/sources.extra_rounds: the
             largest n of a PR counts) and shows the line written.
GET  /b?pr=N&sha=S&hom=HOM-xx  HOM-1251: the form to dismiss the review B (Codex) findings of the
             head S (40 hex); the panel links here for a class B PR with a Codex FAIL.
POST /odrzuc-b  form fields pr, sha, hom, kod -> appends `<pr> B <sha> HOM-xx panel <UTC>`
             (sources.b_dismissed, automerge.b_dismissed_for): only that SHA passes review B.
GET  /zdrowie  200 {"ok": true}

Why a separate root service with its own page (HOM-865 A3): the rounds file belongs to root, so an
agent cannot grant itself rounds. The panel and every agent run as `claude` on a LAN without
logins, so a request proves nothing by itself. Only a TOTP code from the owner's phone does: its
secret is a root-only file (0600) that no agent can read. The code is typed only into this page,
served from root-owned files: a page that `claude` serves (the panel) could send the code into
another request. One effect only (policy clean-workflow): append one line.

Rules: a code of the current 30 s step or one step either side, never a step used before (replay);
5 bad codes in 15 min close the door for 15 min (whoever sent them: an agent can keep the owner
out, the shell path stays); n must be 1..MAX_N and above the grant in the file; the rounds file must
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
import socket
import stat
import struct
import sys
import threading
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
BASE_ROUNDS = 6               # engine.MAX_ROUNDS, only to show the limit (a test compares)
MAX_N = 5                     # engine.MAX_EXTRA (cap 11, HOM-1252): past it only closing is left
MAX_BODY = 1024
OWNER = 0                     # uid of the rounds and secret files (tests patch it)
# the reader's line (sources.ROUNDS_LINE): `<PR> <N> HOM-xx [reason]`
ROUNDS_LINE = re.compile(r"(\d{1,9})\s+([1-9])\s+HOM-\d+(?:\s.*)?")
# HOM-1251, the reader's line (sources.B_LINE): `<PR> B <sha40> HOM-xx [reason]`
B_LINE = re.compile(r"(\d{1,9})\s+B\s+([0-9a-f]{40})\s+HOM-\d+(?:\s.*)?")
SHA_RE = re.compile(r"[0-9a-f]{40}")
HOM_RE = re.compile(r"HOM-[1-9]\d{0,5}")
CODE_RE = re.compile(r"\d{6}")
NUMBER_RE = re.compile(r"[1-9]\d{0,5}")
TIMEOUT = 10                  # s per socket read, and ...
DEADLINE = 15                 # ... s per connection in all: then the socket is shut (C2 of review)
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

def form_fields(body, names=("pr", "n", "hom", "kod")):
    """The named fields of a form body, each exactly once, else Refused."""
    try:
        data = urllib.parse.parse_qs(body.decode("ascii"), keep_blank_values=True,
                                     max_num_fields=8)
    except (UnicodeDecodeError, ValueError):
        raise Refused(400, "zapytanie nie jest formularzem")
    fields = {}
    for name in names:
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


def open_door(state_file, now):
    """The service state, unless bad codes closed the door (Refused 429)."""
    state = load_state(state_file)
    state["bledy"] = [t for t in state["bledy"] if now - t < max(BAD_WINDOW, LOCKOUT)]
    recent = [t for t in state["bledy"] if now - t < BAD_WINDOW]
    if len(recent) >= MAX_BAD and now - max(recent) < LOCKOUT:
        raise Refused(429, "za dużo złych kodów: spróbuj za %d min"
                      % ((LOCKOUT - (now - max(recent))) // 60 + 1))
    return state


def spend_code(state, code, now, secret_file, state_file):
    """Accepts the TOTP code once (its step is used up), else counts a bad code and refuses."""
    key = decode_secret(read_root_file(secret_file, private=True))
    step = matching_step(key, code, now, state["ostatni_krok"])
    if step is None:
        state["bledy"].append(now)
        save_state(state_file, state)
        raise Refused(403, "zły albo już użyty kod TOTP")
    state["ostatni_krok"] = step  # used up, also when the request is refused after this
    state["bledy"] = []
    save_state(state_file, state)


def grant(body, now, rounds_file=ROUNDS_FILE, secret_file=SECRET_FILE, state_file=STATE_FILE):
    """Checks one request and appends its line. Returns the reply dict; raises Refused."""
    state = open_door(state_file, now)
    pr, n, hom, code = parse_request(body)
    spend_code(state, code, now, secret_file, state_file)
    before = current_grant(read_root_file(rounds_file), pr)
    if n <= before:
        raise Refused(409, "PR #%d ma już przydział %d (nowy musi być większy)" % (pr, before))
    line = "%d %d %s panel %s" % (pr, n, hom, time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(now)))
    append_line(rounds_file, line)
    return {"ok": True, "pr": pr, "przydzial": n, "poprzedni": before, "linia": line}


def dismiss_b(body, now, rounds_file=ROUNDS_FILE, secret_file=SECRET_FILE, state_file=STATE_FILE):
    """HOM-1251: the owner dismisses the review B (Codex) findings of one head SHA; appends
    `<pr> B <sha40> HOM-xx panel <UTC>` (sources.b_dismissed). Returns the reply; raises Refused."""
    state = open_door(state_file, now)
    f = form_fields(body, ("pr", "sha", "hom", "kod"))
    if not NUMBER_RE.fullmatch(f["pr"]):
        raise Refused(400, "zły numer PR-a")
    if not SHA_RE.fullmatch(f["sha"]):
        raise Refused(400, "SHA to pełne 40 znaków 0-9a-f")
    if not HOM_RE.fullmatch(f["hom"]):
        raise Refused(400, "zły numer zadania (HOM-xx)")
    if not CODE_RE.fullmatch(f["kod"]):
        raise Refused(400, "kod TOTP to 6 cyfr")
    spend_code(state, f["kod"], now, secret_file, state_file)
    pr = int(f["pr"])
    line = "%d B %s %s panel %s" % (pr, f["sha"], f["hom"], time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(now)))
    append_line(rounds_file, line)
    return {"ok": True, "pr": pr, "sha": f["sha"], "linia": line}


# --- HTTP -----------------------------------------------------------------------------------

# The merge-guard panel's signal-box palette: a round is a lamp. Grey = the base limit, white =
# rounds the owner added before, amber (the panel's owner colour) = the rounds added now.
STYLE = """
:root{color-scheme:dark;--panel:#142421;--tile:#1b302c;--seam:#2c4640;--rail:#557069;--ink:#eaf2ee;
--muted:#a3bab2;--fail:#ff6257;--pass:#46d58a;--owner:#ffb627;
--sign:Bahnschrift,"DIN Alternate","Roboto Condensed","Archivo Narrow","Arial Narrow",sans-serif;
--text:system-ui,"Segoe UI",Roboto,sans-serif}
*{box-sizing:border-box}
body{margin:0;padding:28px 16px 48px;background:var(--panel);color:var(--ink);font:16px/1.55 var(--text);
font-variant-numeric:tabular-nums}
main{max-width:36rem;margin:0 auto;display:grid;gap:22px}
p{margin:0;max-width:62ch}
a{color:var(--ink);text-underline-offset:3px}
:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
.head{display:flex;flex-wrap:wrap;align-items:center;gap:12px 20px}
.plate{font:600 52px/1 var(--sign);border:3px solid var(--ink);border-radius:6px;padding:8px 14px 4px}
h1{font:600 28px/1.15 var(--sign);margin:0}
.muted{color:var(--muted)}
.check{border-left:4px solid var(--owner);background:var(--tile);padding:10px 14px;border-radius:0 4px 4px 0}
.lamps{border:0;margin:0;padding:16px 16px 14px;background:var(--tile);border-radius:4px;display:grid;gap:12px;
min-width:0}
.lamps legend{float:left;font:600 18px var(--sign);padding:0}
.row{display:flex;flex-wrap:wrap;gap:8px 6px;align-items:flex-end;clear:both}
.lamp{display:grid;justify-items:center;gap:4px;min-width:26px;font:14px/1 var(--sign);color:var(--muted)}
.lamp i{display:block;width:22px;height:34px;border-radius:3px;border:2px solid var(--rail)}
.lamp.base i{background:var(--rail)}
.lamp.held i{background:var(--ink);border-color:var(--ink)}
.row input{position:absolute;opacity:0;width:1px;height:1px;margin:0}
.row label{cursor:pointer}
.row label i{border-style:dashed}
.row label:hover i{border-color:var(--owner)}
.row label:has(~ input:checked) i,.row input:checked+label i{background:var(--owner);border:2px solid var(--owner)}
.row input:checked+label{color:var(--ink);font-weight:600}
.row input:focus-visible+label i{outline:2px solid var(--ink);outline-offset:3px}
.key{font-size:14px}
.key b{display:inline-block;width:10px;height:14px;border-radius:2px;vertical-align:-2px;margin-right:4px}
.fields{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px}
@media (max-width:480px){.fields{grid-template-columns:minmax(0,1fr)}.plate{font-size:40px}}
.field{display:grid;gap:4px;font:16px var(--sign);color:var(--muted)}
.field input{font:600 22px/1.2 var(--sign);color:var(--ink);background:var(--panel);border:2px solid var(--rail);
border-radius:3px;padding:9px 10px 7px;width:100%;min-width:0}
.field input:focus{border-color:var(--ink);outline:none}
#kod{letter-spacing:.32em}
button{justify-self:start;font:600 19px/1 var(--sign);background:var(--owner);color:#2a1c00;border:0;
border-radius:3px;padding:13px 20px 11px;cursor:pointer}
button:hover{background:#ffc95a}
.bad{color:var(--fail)}
.ok{color:var(--pass)}
form{display:grid;gap:18px}
code{font-family:ui-monospace,"Cascadia Mono",Consolas,monospace;font-size:14px;background:var(--tile);
padding:2px 6px;border-radius:3px;overflow-wrap:anywhere}
"""
HOST_RE = re.compile(r"[A-Za-z0-9.-]{1,253}")
PANEL_PORT = 8090


def rounds_word(n):
    """Polish plural after a number: 1 rundę, 2-4 rundy (not 12-14), else rund."""
    if n == 1:
        return "rundę"
    return "rundy" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "rund"


def page(title, *parts, plate=None):
    head = ('<div class="head">%s<h1>%s</h1></div>'
            % ('<span class="plate">#%d</span>' % plate if plate is not None else "",
               html.escape(title)))
    return ("<!doctype html><html lang=\"pl\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            "<title>%s</title><style>%s</style></head><body><main>%s%s</main></body></html>"
            % (html.escape(title), STYLE, head, "".join(parts))).encode("utf-8")


def panel_link(host, pr=None):
    """The merge-guard panel on the same host as this page (Host header checked, never echoed raw)."""
    name = (host or "").rsplit(":", 1)[0] if (host or "").count(":") <= 1 else ""
    name = name if HOST_RE.fullmatch(name or "") else "192.168.51.15"
    href = "http://%s:%d/%s" % (name, PANEL_PORT, "#pr=%d" % pr if pr is not None else "")
    return '<p><a href="%s">Wróć do panelu merge-guard</a></p>' % html.escape(href)


def static_lamps(current, added=0):
    """The lamps of a limit: the base, the grant in the file, and `added` amber ones."""
    lamps = ['<span class="lamp base"><i></i>%d</span>' % (i + 1) for i in range(BASE_ROUNDS)]
    lamps += ['<span class="lamp held"><i></i>%d</span>' % (BASE_ROUNDS + g + 1) for g in range(current)]
    lamps += ['<span class="lamp"><i style="background:var(--owner);border-color:var(--owner)"></i>%d</span>'
              % (BASE_ROUNDS + current + i + 1) for i in range(added)]
    return '<div class="row" aria-hidden="true">%s</div>' % "".join(lamps)


KEY = ('<p class="key muted"><b style="background:var(--rail)"></b>limit bazowy, '
       '<b style="background:var(--ink)"></b>dodane wcześniej, '
       '<b style="background:var(--owner)"></b>dodajesz teraz</p>')


def form_page(query, rounds_file, host=None):
    """The form for `?pr=N&od=K&n=G&hom=HOM-xx`; every value is checked and escaped. `od` is the
    smallest grant the panel suggests, `n` the grant chosen there: both only preselect."""
    q = urllib.parse.parse_qs(query, max_num_fields=8)
    one = lambda name: (q.get(name) or [""])[0].strip()  # noqa: E731
    pr = int(one("pr")) if NUMBER_RE.fullmatch(one("pr")) else None
    od = int(one("od")) if re.fullmatch(r"[1-9]", one("od")) else 1
    wanted = int(one("n")) if re.fullmatch(r"[1-9]", one("n")) else 0
    hom = one("hom") if HOM_RE.fullmatch(one("hom")) else ""
    parts = []
    current = 0
    if pr is not None:
        try:
            current = current_grant(read_root_file(rounds_file), pr)
        except Refused as e:
            parts.append('<p class="bad">%s.</p>' % html.escape(e.text))
        parts.append("<p>Limit rund poprawek: %d (bazowe %d, dodane wcześniej %d). Wybierz nowy limit "
                     "i potwierdź kodem z aplikacji.</p>"
                     % (BASE_ROUNDS + current, BASE_ROUNDS, current))
    else:
        parts.append("<p>Wpisz numer PR-a, wybierz nowy limit rund i potwierdź kodem z aplikacji.</p>")
    first = max(current + 1, od)
    if first > MAX_N:
        parts.append(static_lamps(current))
        parts.append('<p class="bad">Limit doszedł do %d. Więcej rund się nie da: zamknij PR.</p>'
                     % (BASE_ROUNDS + MAX_N))
        parts.append(panel_link(host, pr))
        return page("Dodaj rundy", *parts, plate=pr)
    chosen = wanted if first <= wanted <= MAX_N else first
    lamps = ['<span class="lamp base"><i></i>%d</span>' % (i + 1) for i in range(BASE_ROUNDS)]
    lamps += ['<span class="lamp held"><i></i>%d</span>' % (BASE_ROUNDS + g) for g in range(1, current + 1)]
    for g in range(current + 1, MAX_N + 1):
        limit = BASE_ROUNDS + g
        if g < first:  # needed below the smallest useful grant: comes with any choice
            lamps.append('<span class="lamp"><i style="background:var(--owner);border-color:var(--owner)"></i>%d</span>' % limit)
            continue
        added = g - current
        lamps.append('<input type="radio" name="n" id="n%d" value="%d"%s>'
                     '<label class="lamp" for="n%d" title="limit %d: +%d %s"><i></i>%d</label>'
                     % (g, g, " checked" if g == chosen else "", g, limit, added,
                        rounds_word(added), limit))
    pr_field = ('<input type="hidden" name="pr" value="%d">' % pr if pr is not None else
                '<label class="field">Numer PR-a<input name="pr" required inputmode="numeric" '
                'pattern="[1-9][0-9]{0,5}" autocomplete="off"></label>')
    parts.append(
        '<form method="post" action="/dodaj">%s'
        '<fieldset class="lamps"><legend>Nowy limit rund</legend>'
        '<div class="row">%s</div>%s</fieldset>'
        '<div class="fields">'
        '<label class="field">Zadanie<input name="hom" required pattern="HOM-[1-9][0-9]{0,5}" '
        'placeholder="HOM-xx" value="%s" autocomplete="off"></label>'
        '<label class="field">Kod z aplikacji<input id="kod" name="kod" required maxlength="6" '
        'pattern="[0-9]{6}" inputmode="numeric" autocomplete="one-time-code" placeholder="······">'
        '</label></div>'
        '<p class="check">Kod wpisuj tylko tutaj, gdy pasek adresu pokazuje port 8091, nigdy w panelu.</p>'
        '<button type="submit">Dodaj rundy</button></form>'
        % (pr_field, "".join(lamps), KEY, html.escape(hom)))
    parts.append(panel_link(host, pr))
    return page("Dodaj rundy", *parts, plate=pr)


def b_page(query, host=None):
    """HOM-1251: the form for `?pr=N&sha=<40 hex>&hom=HOM-xx`; without a valid PR and full SHA
    there is nothing to dismiss, so no form. The SHA is shown whole: the owner dismisses one head."""
    q = urllib.parse.parse_qs(query, max_num_fields=8)
    one = lambda name: (q.get(name) or [""])[0].strip()  # noqa: E731
    pr = int(one("pr")) if NUMBER_RE.fullmatch(one("pr")) else None
    sha = one("sha") if SHA_RE.fullmatch(one("sha")) else ""
    hom = one("hom") if HOM_RE.fullmatch(one("hom")) else ""
    if pr is None or not sha:
        return page("Odrzuć uwagi recenzji B",
                    '<p class="bad">Brak numeru PR-a albo pełnego SHA: otwórz tę stronę z linku '
                    'w panelu merge-guard.</p>', panel_link(host, pr), plate=pr)
    return page(
        "Odrzuć uwagi recenzji B",
        "<p>Recenzja Codex (B) dała FAIL dla commita <code>%s</code>. Odrzucenie przepuszcza "
        "tylko ten commit: nowy commit dostaje nową recenzję. Recenzja A, CI, run_checks, "
        "ewaluacja i K1–K3 dalej muszą przejść.</p>" % sha,
        '<form method="post" action="/odrzuc-b">'
        '<input type="hidden" name="pr" value="%d"><input type="hidden" name="sha" value="%s">'
        '<div class="fields">'
        '<label class="field">Zadanie<input name="hom" required pattern="HOM-[1-9][0-9]{0,5}" '
        'placeholder="HOM-xx" value="%s" autocomplete="off"></label>'
        '<label class="field">Kod z aplikacji<input id="kod" name="kod" required maxlength="6" '
        'pattern="[0-9]{6}" inputmode="numeric" autocomplete="one-time-code" placeholder="······">'
        '</label></div>'
        '<p class="check">Kod wpisuj tylko tutaj, gdy pasek adresu pokazuje port 8091, nigdy w panelu.</p>'
        '<button type="submit">Odrzuć uwagi B</button></form>' % (pr, sha, html.escape(hom)),
        panel_link(host, pr), plate=pr)


class Handler(BaseHTTPRequestHandler):
    server_version = "merge-guard-rundy"
    sys_version = ""
    timeout = TIMEOUT

    def setup(self):
        # a client that trickles a byte now and then never trips the per-read TIMEOUT: a timer
        # shuts the socket DEADLINE s after the connection opened, so the one thread gets free
        super().setup()
        self._deadline = threading.Timer(DEADLINE, self._cut)
        self._deadline.daemon = True
        self._deadline.start()

    def _cut(self):
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def finish(self):
        self._deadline.cancel()
        try:
            super().finish()
        except OSError:  # the socket was shut by the deadline
            pass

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
            self._html(200, form_page(query, self.server.rounds_file, self.headers.get("Host")))
        elif path == "/b":
            self._html(200, b_page(query, self.headers.get("Host")))
        else:
            self._html(404, page("Nie ma takiej strony", panel_link(self.headers.get("Host"))))

    def do_POST(self):
        if self.path not in ("/dodaj", "/odrzuc-b"):
            self._html(404, page("Nie ma takiej strony", panel_link(self.headers.get("Host"))))
            return
        b = self.path == "/odrzuc-b"
        failed = "Nie odrzucono uwag B" if b else "Nie dodano rund"
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = -1
        if not 0 < length <= MAX_BODY:
            self._html(413, page(failed, '<p class="bad">Zapytanie za duże albo puste.</p>'))
            return
        body = self.rfile.read(length)
        try:
            reply = (dismiss_b if b else grant)(body, time.time(), self.server.rounds_file,
                                                self.server.secret_file, self.server.state_file)
        except Refused as e:
            self.log_message("odmowa %d: %s", e.code, e.text)
            self._html(e.code, page(failed, '<p class="bad">%s.</p>' % html.escape(e.text),
                                    "" if b else '<p><a href="/">Spróbuj jeszcze raz</a></p>',
                                    panel_link(self.headers.get("Host"))))
            return
        except Exception as e:  # noqa: BLE001 - the type only, never a secret or file text
            self.log_message("błąd: %s", type(e).__name__)
            self._html(500, page("Błąd usługi", "<p>Szczegóły w dzienniku usługi.</p>"))
            return
        self.log_message("dopisano: %s", reply["linia"])
        if b:
            self._html(200, page("Uwagi recenzji B odrzucone",
                                 '<p class="ok">Commit <code>%s</code>: recenzja Codex odrzucona '
                                 'przez właściciela.</p>' % reply["sha"],
                                 "<p>Dopisana linia: <code>%s</code></p>" % html.escape(reply["linia"]),
                                 "<p>merge-guard podejmie PR w następnym przebiegu, do minuty.</p>",
                                 panel_link(self.headers.get("Host"), reply["pr"]), plate=reply["pr"]))
            return
        added =reply["przydzial"] - reply["poprzedni"]
        self._html(200, page("Dodano %d %s" % (added, rounds_word(added)),
                             static_lamps(reply["poprzedni"], added),
                             '<p class="ok">Nowy limit: %d (przydział %d, był %d).</p>'
                             % (BASE_ROUNDS + reply["przydzial"], reply["przydzial"],
                                reply["poprzedni"]),
                             "<p>Dopisana linia: <code>%s</code></p>" % html.escape(reply["linia"]),
                             "<p>merge-guard podejmie PR w następnym przebiegu, do minuty.</p>",
                             panel_link(self.headers.get("Host"), reply["pr"]), plate=reply["pr"]))


def make_server(host, port, rounds_file=ROUNDS_FILE, secret_file=SECRET_FILE,
                state_file=STATE_FILE):
    # one request at a time (no threads, DEADLINE each): the state and rounds files need no lock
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
