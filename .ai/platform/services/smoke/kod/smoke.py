#!/usr/bin/env python3
"""smoke.py: tests that services work, not only that a port answers (HOM-174).

Usage (from CT 103 or any LAN host, read-only, stdlib only):
    python3 .ai/platform/services/smoke/kod/smoke.py              # every stack
    python3 .ai/platform/services/smoke/kod/smoke.py adguard bramka
    python3 .ai/platform/services/smoke/kod/smoke.py --list
    python3 .ai/platform/services/smoke/kod/smoke.py --json adguard
    python3 .ai/platform/services/smoke/kod/smoke.py --zapisz /var/lib/claude-usage/smoke.json   # Homepage tile

Every app check goes through the agent read-only gate on CT 101 (HOM-247): health paths via
port 8200 `/zdrowie/<app>` (no credentials), data reads via the per-service gate ports with the
agent token. CT 103/104 may reach apps only that way once the egress firewall is on
(.ai/platform/engine/zapora-agentow/kod). Direct exceptions: DNS (AdGuard, router), `http` checks of
a module.yaml and the stack `logowanie` (HOM-642): login tests of the agent-e2e accounts straight to the app ports
103.fw opens; a closed port or a missing password file is SKIP.

Each check is PASS, FAIL, SKIP or WARN. WARN = a state of the whole host (CT 101 disk or
memory over its threshold), not of the stack under test: shown, but never a FAIL, so it
never rolls a stack back (HOM-551). SKIP = the check needs the gate token or a known
object that is not set up yet (token file under ~/.config/homelab/, see TOKENS; known
objects in a module.yaml; a stack listed under "wylaczone" in smoke.json, e.g. one not
deployed yet, skips all its checks; a FAIL of a check listed under "oczekiwane" (stack ->
check -> reason) is shown as SKIP). The stack `przegladarka` comes from e2e.py (HOM-256). Exit code: 0 no FAIL, 1 at least one FAIL,
2 bad usage. Nothing is written to any service (the agent gate checks send write requests
that the gate must refuse, aimed at nonexistent objects; a login test only logs in, reads the
account's own page and, where that opens a session, logs out).
"""
import argparse
import base64
import datetime as dt
import functools
import json
import os
import random
import re
import shlex
import socket
import struct
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
APPS = "192.168.51.12"           # CT 101 docker
BRAMKA_HOST = "192.168.51.25"    # CT 108 bramka: agent read-only gate (HOM-309)
ADGUARD = "192.168.51.13"
ROUTER = "192.168.51.1"
ZDROWIE = f"http://{BRAMKA_HOST}:8200/zdrowie"   # gate health paths, one per app (.ai/platform/engine/bramka/kod/Caddyfile)
# CT of a check in moduly.json -> (address, ssh alias of its Docker); None = SMOKE_SSH_HOST, no alias = no shell for smoke.
CTS = {"101": (APPS, None), "109": ("192.168.51.26", "krytyczne"), "110": ("192.168.51.27", None)}
TIMEOUT = 10
TOKEN_DIR = os.path.expanduser(os.environ.get("SMOKE_TOKEN_DIR", "~/.config/homelab"))
# Agent token of the read-only gate (CLAUDE.md „Secrets”). The file holds only the token.
TOKENS = {"bramka": "bramka-token"}
UA = "homelab-smoke"


class Fail(Exception):
    pass


class NoConnection(Fail):
    """The port did not answer (refused, timeout): a login test shows it as SKIP (HOM-642 A5)."""


class Skip(Exception):
    pass


class Warn(Exception):
    """A state of the whole host, not of the stack under test: shown, never a FAIL (HOM-551)."""


# --- helpers -------------------------------------------------------------------------------

def http(url, headers=None, limit=65536, method="GET", data=None, cookies=None, show=None):
    """Request without following redirects. Returns (status, headers, body bytes up to `limit`).
    Methods other than GET are sent only to the agent gate (bramka_*), which must refuse them,
    and as the login request of a login test (logowanie_*, HOM-642). `cookies` (a dict) is sent
    and updated from every Set-Cookie of the answer. `show` stands for the URL in an error."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    h = {"User-Agent": UA, **(headers or {})}
    if cookies:
        h["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            keep_cookies(cookies, r.headers)
            return r.status, dict(r.headers), r.read(limit)
    except urllib.error.HTTPError as e:
        keep_cookies(cookies, e.headers)
        return e.code, dict(e.headers or {}), e.read(limit) if e.fp else b""
    except (OSError, ValueError) as e:
        raise NoConnection(f"{show or url}: brak połączenia ({type(e).__name__}: {str(e)[:80]})")


def keep_cookies(jar, headers):
    if jar is None or headers is None:
        return
    for c in headers.get_all("Set-Cookie") or []:
        name, _, rest = c.partition("=")
        jar[name.strip()] = rest.split(";")[0]


def expect(status, want, url):
    if status not in (want if isinstance(want, tuple) else (want,)):
        hint = " (bramka nie dostała odpowiedzi od aplikacji)" if status in (502, 504) and url.startswith(ZDROWIE) else ""
        raise Fail(f"{url}: HTTP {status}, oczekiwano {want}{hint}")


def get_json(url, headers=None, show=None):
    status, _, body = http(url, headers, limit=2_000_000, show=show)
    expect(status, 200, show or url)
    try:
        return json.loads(body)
    except ValueError:
        raise Fail(f"{show or url}: odpowiedź nie jest JSON")


def token(service):
    path = os.path.join(TOKEN_DIR, TOKENS[service])
    try:
        with open(path, encoding="utf-8") as f:
            t = f.read().strip()
    except OSError:
        raise Skip(f"brak tokenu tylko do odczytu {path}")
    if not t:
        raise Skip(f"pusty plik tokenu {path}")
    return t


def config():
    try:
        with open(os.path.join(HERE, "smoke.json"), encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        c = {}
    return c if isinstance(c, dict) else {}


def moduly():
    """The contracts of modules and platform services, generated from their module.yaml
    (.ai/platform/engine/okf/kod/module_contracts.py, HOM-1027). No fallback: a missing or broken file fails, the
    runner never runs with fewer stacks."""
    with open(os.path.join(HERE, "moduly.json"), encoding="utf-8") as f:
        return json.load(f)


MODULY = moduly()


def known(service, key):
    v = MODULY.get(service, {}).get("known", {}).get(key)
    if not v:
        raise Skip(f"brak znanego obiektu {service}.{key} w module.yaml")
    return v


def dns_query(server, name, qtype=1):
    """UDP DNS query, sent twice at most (2.5 s each); returns the list of A records (dotted strings).

    AdGuard silently drops queries above ~20/s per client (HOM-1069), so a lost packet is resent like
    a real resolver does; the same packet (same qid) keeps a late answer to the first try valid.
    """
    qid = random.randint(0, 0xFFFF)
    q = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.rstrip(".").split(".")) + b"\0"
    q += struct.pack(">HH", qtype, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(2.5)
        for attempt in (1, 2):
            try:
                s.sendto(q, (server, 53))
                data = s.recv(4096)
                break
            except OSError as e:
                if attempt == 2:
                    raise Fail(f"DNS {server}: brak odpowiedzi po 2 próbach ({type(e).__name__})")
    return parse_a(data, qid)


def _skip_name(data, i):
    while True:
        n = data[i]
        if n == 0:
            return i + 1
        if n & 0xC0 == 0xC0:
            return i + 2
        i += n + 1


def parse_a(data, qid):
    try:
        return _parse_a(data, qid)
    except (IndexError, struct.error):
        raise Fail("DNS: uszkodzona odpowiedź")


def _parse_a(data, qid):
    rid, flags, qd, an = struct.unpack(">HHHH", data[:8])
    if rid != qid:
        raise Fail("DNS: odpowiedź na inne zapytanie")
    if flags & 0x000F:
        raise Fail(f"DNS: błąd rcode={flags & 0x000F}")
    i = 12
    for _ in range(qd):
        i = _skip_name(data, i) + 4
    out = []
    for _ in range(an):
        i = _skip_name(data, i)
        rtype, _, _, rdlen = struct.unpack(">HHIH", data[i:i + 10])
        i += 10
        if rtype == 1 and rdlen == 4:
            out.append(".".join(str(b) for b in data[i:i + 4]))
        i += rdlen
    return out


# --- checks per stack ----------------------------------------------------------------------
# Each check returns a short detail string on PASS, raises Fail or Skip otherwise.

def adguard_home_name():
    """Every `smoke.dns` name of the contracts gives CT 101 in AdGuard."""
    names = [m["dns"] for m in MODULY.values() if "dns" in m]
    for name in names:
        a = dns_query(ADGUARD, name)
        if a != [APPS]:
            raise Fail(f"{name} w AdGuardzie = {a or 'brak'}, oczekiwano {APPS}")
    return f"{', '.join(names)} → {APPS}"


def adguard_external():
    a = dns_query(ADGUARD, "example.com")
    if not a:
        raise Fail("example.com: brak rekordu A")
    return f"example.com → {a[0]}"


def router_same_answer():
    a, r = dns_query(ADGUARD, "pve.home"), dns_query(ROUTER, "pve.home")
    if not a or a != r:
        raise Fail(f"pve.home: AdGuard {a or 'brak'}, router {r or 'brak'} (muszą być równe, HOM-38)")
    return f"pve.home zgodne w AdGuardzie i routerze ({a[0]})"


def pole_json(c):
    """Kind `json`: one field of a JSON health answer (`field`: `key`, or `object.key`) against one
    rule: `is` (else FAIL), `warn_from` (WARN from that value up) or `fail_above`. No field: a
    non-empty object. A missing or empty object is SKIP (an older version, or no fresh reading);
    a missing key in it is a FAIL."""
    def check():
        url = f"{ZDROWIE}/{c['path']}"
        doc = get_json(url)
        if "field" not in c:
            if not isinstance(doc, dict) or not doc:
                raise Fail(f"{url}: pusta odpowiedź albo nie obiekt JSON")
            return f"{len(doc)} pól"
        parent, _, leaf = c["field"].rpartition(".")
        if parent:
            doc = doc.get(parent) if isinstance(doc, dict) else None
            if not doc:
                raise Skip(f"{url}: brak {parent} (stara wersja albo brak świeżego odczytu)")
        value = doc.get(leaf) if isinstance(doc, dict) else None
        if "is" in c:
            if value != c["is"]:
                raise Fail(f"{url}: {c['field']} to nie „{c['is']}”")
            return f"{c['field']}: {value}"
        about = ", ".join(f"{k}: {v}" for k, v in doc.items() if not isinstance(v, (dict, list)))[:200] \
            if parent and isinstance(doc, dict) else f"{leaf}: {value}"
        hint = f" ({c['hint']})" if "hint" in c else ""
        if type(value) not in (int, float):
            raise Fail(f"{url}: {c['field']} nie jest liczbą; {about}{hint}")
        if "warn_from" in c and value >= c["warn_from"]:
            raise Warn(f"{c['field']}: {value}, próg {c['warn_from']}; {about}{hint}")
        if "fail_above" in c and value > c["fail_above"]:
            raise Fail(f"{url}: {c['field']}: {value}, limit {c['fail_above']}; {about}{hint}")
        return about
    return check


def odczyt_bramki(stack, c):
    """Kind `gate-read`: reads of known objects through the stack's gate port. `{name}` in a path is
    an object from smoke.known; an error shows the path from the contract, not the object's id."""
    def check():
        auth, out = bramka_auth(), []
        base = f"http://{BRAMKA_HOST}:{MODULY[stack]['e2e']['port']}"
        for path in c["paths"]:
            url = base + re.sub(r"\{(\w+)\}", lambda m: urllib.parse.quote(known(stack, m[1])), path)
            if "count" in c:
                n = get_json(url, auth, show=base + path).get(c["count"], 0)
                if not n:
                    raise Fail(f"{base}{path}: {c['count']} = 0")
                out.append(f"{c['count']} {n}")
                continue
            status, _, body = http(url, {**auth, "Range": f"bytes=0-{c['bytes'] - 1}"}, limit=c["bytes"], show=base + path)
            expect(status, (200, 206), base + path)
            if not body:
                raise Fail(f"{base}{path}: pusta odpowiedź")
            out.append(f"{path.rsplit('/', 1)[-1]} {len(body)} B")
        return ", ".join(out)
    return check


# Agent read-only gate (HOM-233). One port per service; the gate adds the read-only credential.
# {service: (port, read path, writes, search)}: PVE here, the rest from `smoke.gate` of the contracts.
# Write probes: a nonexistent object or an invalid body, so even a gate that let them through
# would change nothing. The gate must answer 403 itself (its text in the body).
BRAMKA = {"pve": (8203, "/api2/json/version",
                  [("DELETE", "/api2/json/nodes/pve/lxc/999999", None),
                   ("POST", "/api2/json/nodes/pve/lxc/999999/status/start", b""),
                   ("PUT", "/api2/json/nodes/pve/lxc/999999/config", b"")], None)}
for _stack, _m in MODULY.items():
    if "gate" in _m:
        _g = _m["gate"]
        BRAMKA[_stack] = (_m["e2e"]["port"], _g["read"],
                          [(w["method"], w["path"], w["body"].encode() if "body" in w else None) for w in _g["writes"]],
                          _g.get("search"))
BRAMKA = dict(sorted(BRAMKA.items(), key=lambda kv: kv[1][0]))
BRAMKA_MARK = "Bramka podglądu".encode()


def bramka_auth():
    return {"Authorization": "Bearer " + token("bramka")}


def bramka_bez_tokenu():
    port, path, *_ = next(iter(BRAMKA.values()))
    url = f"http://{BRAMKA_HOST}:{port}{path}"
    status, _, body = http(url)
    expect(status, 401, url)
    if BRAMKA_MARK not in body:
        raise Fail(f"{url}: 401 nie od bramki")
    return "bez tokenu 401"


def bramka_odczyt(service):
    def check():
        port, path, *_ = BRAMKA[service]
        url = f"http://{BRAMKA_HOST}:{port}{path}"
        status, _, body = http(url, bramka_auth())
        if status == 503 and BRAMKA_MARK in body:
            raise Skip(f"bramka nie ma jeszcze danych logowania do {service} (CT 108 /etc/bramka/bramka.env)")
        expect(status, 200, url)
        return f"GET {path.split('?')[0]}: HTTP 200"
    return check


def bramka_zapis(service):
    def check():
        port, _, zapisy, _ = BRAMKA[service]
        auth = {**bramka_auth(), "Content-Type": "application/json"}
        for method, path, data in zapisy:
            url = f"http://{BRAMKA_HOST}:{port}{path}"
            status, _, body = http(url, auth, method=method, data=data)
            if status != 403 or BRAMKA_MARK not in body:
                raise Fail(f"{method} {url}: HTTP {status}, oczekiwano 403 od bramki")
        return f"{len(zapisy)} próby zapisu → 403"
    return check


def bramka_wyszukiwanie(service):
    """A search sent as POST is a read, so the gate must let it through."""
    def check():
        port, _, _, search = BRAMKA[service]
        url = f"http://{BRAMKA_HOST}:{port}{search['path']}"
        status, _, body = http(url, {**bramka_auth(), "Content-Type": "application/json"},
                               method="POST", data=search["body"].encode())
        if status == 503 and BRAMKA_MARK in body:
            raise Skip(f"bramka nie ma jeszcze danych logowania do {service} (CT 108 /etc/bramka/bramka.env)")
        expect(status, 200, url)
        return f"POST {search['path']} przepuszczony (lista odczytów)"
    return check


# HA admin allow-list (HOM-354): the gate's only write door, :8206, CT 103 only. Smoke reads the
# area registry, checks that commands off the list (or with fields or values off the list) are
# refused by the gate itself (403, or 400 for a bad value; none of them would reach HA), and that
# an allowed light.turn_on on a nonexistent entity is not refused (HOM-663).
CT103_IP = "192.168.51.15"
HA_ADMIN = f"http://{BRAMKA_HOST}:8206/ha"
HA_ADMIN_SWIATLO = {"type": "call_service", "domain": "light", "service": "turn_on",
                    "target": {"entity_id": ["light.zz_bramka"]}}
HA_ADMIN_DOZWOLONE = {**HA_ADMIN_SWIATLO, "service_data": {"brightness_pct": 50}}
HA_ADMIN_ZAKAZANE = [{**HA_ADMIN_SWIATLO, "service_data": {"flash": "long"}},
                     {"type": "call_service", "domain": "lock", "service": "unlock",
                      "target": {"entity_id": ["lock.zz_bramka"]}, "return_response": False},
                     {"type": "config/area_registry/delete", "area_id": "zz_bramka"},
                     {"type": "config/area_registry/update", "area_id": "zz_bramka", "aliases": [],
                      "name": "zz"}]


def own_ip():
    """The LAN address this host leaves with (no packet is sent for a UDP connect)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((BRAMKA_HOST, 8206))
        return s.getsockname()[0]


def tylko_ct103():
    """HOM-1939: 104.fw refuses :8206 (HOM-354), so elsewhere a refused connection says nothing."""
    if own_ip() != CT103_IP:
        raise Skip(":8206 tylko z CT 103 (zapora, HOM-354)")


def ha_admin(cmd):
    tylko_ct103()
    return http(HA_ADMIN, {**bramka_auth(), "Content-Type": "application/json"}, limit=4_000_000,
                method="POST", data=json.dumps(cmd).encode())


def ha_admin_odczyt():
    status, _, body = ha_admin({"type": "config/area_registry/list"})
    if status == 503 and BRAMKA_MARK in body:
        raise Skip("bramka nie ma jeszcze tokenu administratora HA (HA_ADMIN_TOKEN, HOM-354)")
    expect(status, 200, HA_ADMIN)
    try:
        n = len(json.loads(body)["result"])
    except (ValueError, KeyError, TypeError):
        raise Fail(f"{HA_ADMIN}: odpowiedź bez listy obszarów")
    return f"obszary HA: {n}"


def gate_refused(status, body):
    # 401/502/503 carry the mark too, but they do not judge the command
    return status in (400, 403) and BRAMKA_MARK in body


def ha_admin_zakazane():
    for cmd in HA_ADMIN_ZAKAZANE:
        status, _, body = ha_admin(cmd)
        if not gate_refused(status, body):
            raise Fail(f"{cmd['type']}: HTTP {status}, oczekiwano odmowy bramki (400/403)")
    return f"{len(HA_ADMIN_ZAKAZANE)} polecenia spoza listy → odmowa bramki"


# HOM-1240: :8206 also forwards POST /api/webhook/<id> to HA, only for the id in CT 108 HA_WEBHOOK_PR.
# Any other HA path, or an id off that list, must get the gate's own 403 and never reach HA.
HA_WEBHOOK_ODMOWY = [f"http://{BRAMKA_HOST}:8206/api/states",
                     f"http://{BRAMKA_HOST}:8206/api/webhook/zz_bramka_spoza_listy"]


def ha_webhook_poza_lista():
    tylko_ct103()
    for url in HA_WEBHOOK_ODMOWY:
        status, _, body = http(url, {**bramka_auth(), "Content-Type": "application/json"},
                               method="POST", data=b"{}")
        if not (status == 403 and BRAMKA_MARK in body):
            raise Fail(f"{url}: HTTP {status}, oczekiwano odmowy bramki (403)")
    return f"{len(HA_WEBHOOK_ODMOWY)} ścieżki HA spoza listy → odmowa bramki"


def ha_admin_dozwolone():
    status, _, body = ha_admin(HA_ADMIN_DOZWOLONE)
    if status == 503 and BRAMKA_MARK in body:
        raise Skip("bramka nie ma jeszcze tokenu administratora HA (HA_ADMIN_TOKEN, HOM-354)")
    if gate_refused(status, body) or status == 401:
        raise Fail(f"light.turn_on brightness_pct: HTTP {status}, bramka odmówiła")
    return f"light.turn_on brightness_pct: HTTP {status}, bramka przepuściła"


def sonda(stack):
    """HOM-316, kind `probe`: a mail server without a port outside its Docker network, asked from
    inside by ct101-op (`host_ops.probe` of the module: it lists the folders of the first account).
    It always goes through ct101-op's closed list, also when SMOKE_SSH_HOST is the full key."""
    host = os.environ.get("CT101_OP_HOST", "docker-op")
    def check():
        try:
            r = subprocess.run(["ssh", host, f"sonda {stack}"], capture_output=True, text=True, timeout=TIMEOUT * 3)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise Fail(f"ssh {host}: {type(e).__name__}")
        if r.returncode != 0:
            raise Fail(f"sonda {stack} zakończona kodem {r.returncode}: {r.stderr.strip()[:120]}")
        folders = [x for x in r.stdout.splitlines() if x.strip()]
        # shortcut: `host_ops.probe` knows only dovecot; a second probe kind needs its own rule here
        if "INBOX" not in folders:
            raise Fail(f"sonda {stack}: lista folderów bez INBOX ({len(folders)} pozycji)")
        return f"serwer poczty widzi {len(folders)} folderów"
    return check


def simple(url, want_body=None, want_status=200, ignore_case=False, accept=None, want_json=False):
    """`want_body`: bytes, or a list of them (all must appear). `want_status`: one or a tuple."""
    wants = [want_body] if isinstance(want_body, bytes) else want_body or []

    def check():
        status, h, body = http(url, {"Accept": accept} if accept else None)
        expect(status, want_status, url)
        if want_json and "json" not in str(h.get("Content-Type", "")):
            raise Fail(f"{url}: odpowiedź nie jest JSON")
        seen = body.lower() if ignore_case else body
        for want in wants:
            if (want.lower() if ignore_case else want) not in seen:
                raise Fail(f"{url}: brak „{want.decode()}” w odpowiedzi")
        return f"HTTP {status}"
    return check


def pominiety(why):
    """Kind `skip`: nothing of the stack could be checked from here."""
    def check():
        raise Skip(why)
    return check


# --- login tests of the agent-e2e accounts (HOM-642, variant A) ---------------------------------
# Straight over the LAN from CT 103, not through the gate: one login and reads of the account's
# own start page, never the owner's data (owner 21.12). Password: TOKEN_DIR/e2e/<app>.haslo,
# never in a result. The stack `logowanie` is no deployable stack, so wdroz.py never runs it
# and it never rolls an app back; app health stays with each app's own stack.
E2E_KONTO = "agent-e2e@lab.home"   # apps that log in by email
E2E_UZYTKOWNIK = "agent-e2e"       # by user name (owner 21.12; a wrong name shows as FAIL)
FORM = {"Content-Type": "application/x-www-form-urlencoded"}
ZAMKNIETY = "port zamknięty zaporą CT 103 (103.fw)"


def haslo(app):
    path = os.path.join(TOKEN_DIR, "e2e", f"{app}.haslo")
    try:
        with open(path, encoding="utf-8") as f:
            pw = f.read().strip()
    except OSError:
        raise Skip(f"brak pliku hasła {path}")
    if not pw:
        raise Skip(f"pusty plik hasła {path}")
    return pw


def pierwszy(url, **kw):
    """First request of a login test. shortcut: a refused port (103.fw REJECT) and an app that is
    down both give SKIP here; the app's own stack reports it down. Upgrade if one needs telling apart."""
    try:
        return http(url, **kw)
    except NoConnection as e:
        raise Skip(f"{ZAMKNIETY} albo aplikacja nie działa: {e}")


def dane(body, url):
    try:
        return json.loads(body)
    except ValueError:
        raise Fail(f"{url}: odpowiedź nie jest JSON")


def logowanie_formularz(app, base):
    """A login form with a CSRF field (Laravel)."""
    pw, jar = haslo(app), {}
    status, _, body = pierwszy(f"{base}/login", cookies=jar)
    expect(status, 200, f"{base}/login")
    m = re.search(rb'name="_token"\s+value="([^"]+)"', body)
    if not m:
        raise Fail(f"{base}/login: brak formularza logowania")
    form = urllib.parse.urlencode({"_token": m.group(1).decode(), "email": E2E_KONTO, "password": pw})
    status, h, _ = http(f"{base}/login", FORM, method="POST", data=form.encode(), cookies=jar)
    if status != 302 or urllib.parse.urlsplit(h.get("Location", "")).path.endswith("/login"):
        raise Fail(f"{base}/login: logowanie {E2E_KONTO} odrzucone (HTTP {status})")
    url = f"{base}/"
    for _ in range(3):  # `/` → `/new-user` for the account's own empty ledger (owner 21.12, variant a)
        status, h, body = http(url, cookies=jar, limit=2_000_000)
        if status not in (301, 302, 303):
            break
        url = urllib.parse.urljoin(url, h.get("Location", ""))
    expect(status, 200, url)
    path = urllib.parse.urlsplit(url).path
    if path.endswith("/login") or E2E_KONTO.encode() not in body:
        raise Fail(f"{url}: po logowaniu brak pulpitu konta {E2E_KONTO}")
    return f"zalogowany, pulpit konta {path}"


def logowanie_nextauth(app, base):
    pw, jar = haslo(app), {}
    url = f"{base}/api/auth/csrf"
    status, _, body = pierwszy(url, cookies=jar)
    expect(status, 200, url)
    s = dane(body, url)
    csrf = s.get("csrfToken") if isinstance(s, dict) else None
    if not csrf:
        raise Fail(f"{url}: brak csrfToken")
    form = urllib.parse.urlencode({"csrfToken": csrf, "email": E2E_KONTO, "password": pw, "json": "true"})
    status, _, _ = http(f"{base}/api/auth/callback/credentials", FORM, method="POST",
                        data=form.encode(), cookies=jar)
    if not any(k.endswith("session-token") for k in jar):
        raise Fail(f"{base}: logowanie {E2E_KONTO} odrzucone (HTTP {status})")
    url = f"{base}/api/auth/session"
    status, _, body = http(url, cookies=jar)
    expect(status, 200, url)
    s = dane(body, url)
    user = (s.get("user") if isinstance(s, dict) else None) or {}
    if user.get("email") != E2E_KONTO:
        raise Fail(f"{url}: sesja bez konta {E2E_KONTO}")
    n = sum(len(o.get("projects") or []) for o in user.get("organizations") or [])
    return f"zalogowany, projekty konta: {n}"


def logowanie_basic(app, base):
    """Basic auth on one read: no session or API token is created (POST /api/token/ would make one)."""
    pw, url = haslo(app), f"{base}/api/ui_settings/"
    auth = base64.b64encode(f"{E2E_UZYTKOWNIK}:{pw}".encode()).decode()
    status, _, body = pierwszy(url, headers={"Authorization": f"Basic {auth}", "Accept": "application/json"})
    if status in (401, 403):
        raise Fail(f"{url}: logowanie {E2E_UZYTKOWNIK} odrzucone (HTTP {status})")
    expect(status, 200, url)
    s = dane(body, url)
    if ((s.get("user") if isinstance(s, dict) else None) or {}).get("username") != E2E_UZYTKOWNIK:
        raise Fail(f"{url}: ustawienia bez konta {E2E_UZYTKOWNIK}")
    return "zalogowany, ustawienia pulpitu konta"


def logowanie_json(app, base):
    """No stateless login here: the session it opens is closed again (logout). It logs in by email."""
    pw = haslo(app)
    url = f"{base}/api/auth/login"
    status, _, body = pierwszy(url, headers={"Content-Type": "application/json"}, method="POST",
                               data=json.dumps({"email": E2E_KONTO, "password": pw}).encode())
    if status in (400, 401, 403):
        raise Fail(f"{url}: logowanie {E2E_KONTO} odrzucone (HTTP {status})")
    expect(status, (200, 201), url)
    s = dane(body, url)
    tok = s.get("accessToken") if isinstance(s, dict) else None
    if not tok:
        raise Fail(f"{url}: brak tokenu sesji")
    bearer = {"Authorization": f"Bearer {tok}"}
    try:
        url = f"{base}/api/users/me"
        status, _, body = http(url, bearer)
        expect(status, 200, url)
        me = dane(body, url)
        if not isinstance(me, dict) or me.get("email") != E2E_KONTO:
            raise Fail(f"{url}: odpowiedź bez konta {E2E_KONTO}")
    finally:
        http(f"{base}/api/auth/logout", bearer, method="POST")
    return "zalogowany, własne konto, sesja zamknięta"


LOGOWANIE = {"formularz-csrf": logowanie_formularz, "nextauth": logowanie_nextauth,
             "basic": logowanie_basic, "json-post": logowanie_json}


def logowania():
    """Rows of the stack `logowanie` from `smoke.login` of the contracts: the logins, then the apps
    whose port 103.fw keeps closed for CT 103 (owner 21.12: not now), a SKIP row each."""
    login = [(m["login"].get("name", stack), m["login"]) for stack, m in MODULY.items() if "login" in m]
    login += [(app, {"none": f"{ZAMKNIETY}, decyzja właściciela 21.12 (HOM-642)"}) for app in ("pve", "beszel")]
    rows = [(app, functools.partial(LOGOWANIE[c["protocol"]], app, f"http://{CTS[c.get('ct', '101')][0]}:{c['port']}"))
            for app, c in login if "none" not in c]
    return rows + [(app, pominiety(f"bez testu logowania: {c['none']}")) for app, c in login if "none" in c]


def serwer_orca():
    """HOM-1186: /orca/zdrowie of CT 104 (no login) is 503 when orcad is down, also when the laptop
    started it, which `systemctl` would not show."""
    if in_backup_window():
        raise Skip("okno kopii zapasowej 01:55-04:47")
    return simple("http://192.168.51.16/orca/zdrowie")()


def rejestr_orca():
    """HOM-659: the Orca run registry of CT 104 (orca-rejestr.service behind Caddy), read the way
    CT 103 scripts read it (.ai/platform/engine/orca/kod/rejestr.py): URL and login from the orca-rejestr file.
    Without that login file (not CT 103) or in the backup window: SKIP."""
    if in_backup_window():
        raise Skip("okno kopii zapasowej 01:55-04:47")
    path = os.path.join(TOKEN_DIR, "orca-rejestr")
    conf = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.strip().split("=", 1)
                    conf[k.removeprefix("export ").strip()] = v.strip().strip("'\"")
    except OSError:
        raise Skip(f"brak {path} (login agenta CT 103)")
    base = conf.get("ORCA_REJESTR_URL", "").rstrip("/")
    if not base:
        raise Fail(f"{path}: brak ORCA_REJESTR_URL")
    url = base + "/runs"
    login = base64.b64encode(f"{conf.get('ORCA_REJESTR_USER', '')}:{conf.get('ORCA_REJESTR_PASS', '')}".encode())
    status, _, body = http(url, headers={"Authorization": "Basic " + login.decode()})
    expect(status, 200, url)
    if not body.lstrip().startswith(b"["):
        raise Fail(f"{url}: odpowiedź nie jest listą przebiegów")
    return f"HTTP {status}, lista przebiegów"


def wyoming(port, want):
    """Wyoming `describe` → `info` (HOM-259): a JSON header line, then `data_length` bytes of JSON.
    `want` must appear in the reply, e.g. a Polish voice or model."""
    def check():
        try:
            with socket.create_connection((APPS, port), timeout=10) as s:
                s.sendall(b'{"type": "describe", "data": {}}\n')
                f = s.makefile("rb")
                line = f.readline(65536)
                header = json.loads(line or b"{}")
                body = line + f.read(int(header.get("data_length") or 0))
        except (OSError, ValueError) as e:
            raise Fail(f"{APPS}:{port}: Wyoming nie odpowiada ({e})")
        if header.get("type") != "info":
            raise Fail(f"{APPS}:{port}: odpowiedź {header.get('type')!r} zamiast info")
        if want not in body:
            raise Fail(f"{APPS}:{port}: brak „{want.decode()}” w info")
        return "info z " + want.decode()
    return check


def ssh(host, args):
    """(rc, output) of one command over `ssh <host>`; rc 255 = no SSH access (HOM-583)."""
    try:
        r = subprocess.run(["ssh", host, shlex.join(args)], capture_output=True, text=True, timeout=TIMEOUT * 3)
    except subprocess.TimeoutExpired:
        return 124, f"brak odpowiedzi po {TIMEOUT * 3} s"
    except OSError as e:
        return 255, str(e)
    return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()


# HOM-625: CT 101 alias; "docker-op" = the closed-list key (ct101-op), "docker" = the full key.
CT101 = os.environ.get("SMOKE_SSH_HOST", "docker")


def lacze(addr, host=None):
    """True when CT 101 reaches `addr` (HOM-1625: the container's own path, not CT 103's)."""
    h = host or CT101
    if not h.endswith("-op"):
        rc, _ = ssh(h, ["timeout", str(TIMEOUT), "bash", "-c", f"exec 3<>/dev/tcp/{addr[0]}/{addr[1]}"])
        if rc != 255:
            return rc == 0
    # shortcut: ct101-op has no link probe, so `-op` (or no SSH) probes from this runner; add a ct101-op word when SMOKE_SSH_HOST=docker-op
    try:
        with socket.create_connection(addr, timeout=TIMEOUT):
            return True
    except OSError:
        return False


def obraz(container, host=None):
    """Config.Image of a container in CT 101 (or `host`), None when unreadable (HOM-1625)."""
    h = host or CT101
    if h.endswith("-op"):
        rc, out = ssh(h, ["inspect", container])
        try:
            return (json.loads(out)[0]["ConfigImage"] or None) if rc == 0 else None
        except (ValueError, IndexError, KeyError, TypeError):
            return None
    rc, out = ssh(h, ["docker", "inspect", "-f", "{{.Config.Image}}", container])
    return (out.strip() or None) if rc == 0 else None


def kontenery(stack, host=None, link=None):
    """HOM-583: containers of compose project <stack> in its CT (`ssh docker` = CT 101,
    `ssh krytyczne` = CT 109): all "Up", none "(unhealthy)" or "(health: starting)". The same rule
    as wdroz.py health(); for stacks with no page of their own (or no gate path) this is their smoke.
    `link` {service, host}: while that service alone restarts and its host is out of reach, WARN."""
    def check():
        h = host or CT101
        if h.endswith("-op"):
            rc, out = ssh(h, ["ps", stack])
        else:
            rc, out = ssh(h, ["docker", "ps", "-a", "--filter", f"label=com.docker.compose.project={stack}",
                              "--format", "{{.Names}}\t{{.Status}}"])
        if rc == 255:
            raise Skip(f"brak `ssh {h}`: {out[:100]}")
        if rc != 0:
            raise Fail(f"docker ps w `ssh {h}` (kod {rc}): {out[:150]}")
        rows = [x.split("\t", 1) for x in out.splitlines() if "\t" in x]
        bad = [f"{n} {st}" for n, st in rows
               if "unhealthy" in st or "health: starting" in st or not st.startswith("Up")]
        if bad:
            # HOM-480: with the link down such a service restarts in a loop until it returns.
            loop = link and all(b.startswith(f"{stack}-{link['service']}-1 Restarting") for b in bad)
            if loop and not lacze((link["host"], 443), host=h):
                raise Warn(f"brak łącza z {link['host']}: " + "; ".join(bad)[:150])
            raise Fail("; ".join(bad)[:200])
        if not rows:
            raise Fail(f"brak kontenerów projektu {stack} w `ssh {h}`")
        return f"{len(rows)} działa, żaden nie jest unhealthy"
    return check


def ct101_op():
    """HOM-625: the timer key reaches ct101-op in CT 101 and gets its closed list, not a shell."""
    rc, out = ssh(os.environ.get("CT101_OP_HOST", "docker-op"), ["help"])
    if rc == 255:
        raise Skip(f"brak `ssh docker-op`: {out[:100]}")
    if rc != 0 or "usun-obraz" not in out:
        raise Fail(f"ct101-op help (kod {rc}): {out[:150]}")
    return "zamknięta lista odpowiada"


def jednostka(target, unit, oneshot=False):
    """HOM-583: a host component's unit through `ssh pve-op status` (lane 0, read; the unit must be
    in the target's read_units in .ai/platform/services/pve-op/kod/policy.toml). Timers and long-running services:
    `Active: active` passes, anything else (failed, inactive) is a FAIL. `oneshot` (HOM-848): a
    oneshot service between its runs is `inactive`, so only `failed` is a FAIL. In the nightly backup
    window pve-op refuses all operations, so the check is SKIP there and does not call it."""
    def check():
        if in_backup_window():
            raise Skip(f"okno kopii {BACKUP_WINDOW[0]}–{BACKUP_WINDOW[1]}: pve-op odmawia wszystkich operacji")
        rc, out = ssh("pve-op", ["status", target, unit])
        if "backup window" in out:  # clocks differ by a minute or two at the edges
            raise Skip(f"okno kopii: pve-op odmawia ({out[:80]})")
        if rc == 255:
            raise Skip(f"brak `ssh pve-op`: {out[:100]}")
        line = next((x.strip() for x in out.splitlines() if x.strip().startswith("Active:")), "")
        if not line:
            raise Fail(f"pve-op status {target} {unit} (kod {rc}): {out[:150]}")
        state = line.split()[1] if len(line.split()) > 1 else ""
        if state != "active" and not (oneshot and state in ("inactive", "activating")):
            raise Fail(f"{target} {unit}: {line[:150]}")
        return " ".join(line.split()[1:3])
    return check


LEDGER = "~/.local/state/homelab/zdarzenia.jsonl"  # append-only, never rotated


def slad_pracy(max_days, path=LEDGER, **want):
    """HOM-2017: the newest ledger event that matches `want` (type, source, workflow) is at most
    `max_days` old: proof that a cyclic job of a unit pve-op does not deploy still runs. The limits
    outlast one missed run plus a host outage of a day or two. The ledger exists only in CT 103, so
    any other host is SKIP; there, no file and no matching event are a FAIL."""
    def check():
        if own_ip() != CT103_IP:
            raise Skip("dziennik zdarzeń jest tylko w CT 103")
        needle, newest = json.dumps(next(iter(want.values()))).encode(), None
        try:
            with open(os.path.expanduser(path), "rb") as f:
                for line in f:
                    if needle not in line:
                        continue
                    try:
                        e = json.loads(line)
                        got = {"workflow": (e.get("data") or {}).get("workflow"), **e}
                        ts = dt.datetime.fromisoformat(e["ts"])
                    except (ValueError, KeyError, TypeError, AttributeError):
                        continue  # a line cut in the middle of a write
                    if all(got.get(k) == v for k, v in want.items()) and (newest is None or ts > newest):
                        newest = ts
        except OSError as e:
            raise Fail(f"dziennik zdarzeń: {e}")
        name = ", ".join(want.values())
        if newest is None:
            raise Fail(f"brak zdarzenia w dzienniku: {name}")
        age = (dt.datetime.now(dt.timezone.utc) - newest).total_seconds() / 86400
        if age > max_days:
            raise Fail(f"ostatnie zdarzenie ({name}) sprzed {age:.1f} dnia, limit {max_days}")
        return f"ostatnie {newest:%Y-%m-%d %H:%M}, limit {max_days} dni"
    return check


BACKUP_WINDOW = ("01:55", "04:47")  # pve-op refuses every operation then (BACKUP_WINDOW in pve-op)


def in_backup_window(now=None):
    hm = (now or dt.datetime.now()).strftime("%H:%M")
    return BACKUP_WINDOW[0] <= hm < BACKUP_WINDOW[1]


def jednostki(target, units):
    return [(f"{target} {u}", jednostka(target, u)) for u in units]


def usluga_lokalna(unit, unit_dir="/etc/systemd/system"):
    """HOM-811: a long-running unit of CT 103, the host smoke runs on, that the owner installs by
    hand: no unit file (not installed yet, or another host) is SKIP; installed and not `active`
    is a FAIL. Local `systemctl is-active`: no pve-op, no root."""
    def check():
        if not os.path.exists(os.path.join(unit_dir, unit)):
            raise Skip(f"{unit} nie jest zainstalowana na tym hoście (instaluje właściciel w CT 103)")
        r = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True,
                           timeout=TIMEOUT)
        state = r.stdout.strip()
        if state != "active":
            raise Fail(f"{unit}: {state or r.stderr.strip()[:150]}")
        return state
    return check


def dowiazania_local_bin(bin_dir="~/.local/bin"):
    """HOM-1879: a symlink in ~/.local/bin of CT 103 that is broken, or points into a worktree
    other than main-ro, fails (handoff-par was dead 2.5 h and `pve-op drift` showed nothing).
    No such directory (not CT 103) is SKIP."""
    def check():
        d = os.path.expanduser(bin_dir)
        if not os.path.isdir(d):
            raise Skip(f"brak {d} (nie CT 103)")
        bad, n = [], 0
        for name in sorted(os.listdir(d)):
            p = os.path.join(d, name)
            if not os.path.islink(p):
                continue
            n += 1
            real = os.path.realpath(p)
            if not os.path.exists(real):
                bad.append(f"{name} zerwane -> {os.readlink(p)}")
            elif "/worktrees/" in real.replace(os.sep, "/") and "/worktrees/main-ro/" not in real.replace(os.sep, "/"):
                bad.append(f"{name} poza main-ro -> {real}")
        if bad:
            raise Fail("; ".join(bad))
        return f"{n} dowiązań w porządku"
    return check


# HOM-2018: units that pve-op does not deploy (their deploy-exception.yaml names these stacks).
def pve_op_pomoc():
    """`ssh pve-op help` answers with the closed list, also in the backup window. A refused key is a
    broken lane 1, so a FAIL; only an unreachable host is SKIP."""
    rc, out = ssh("pve-op", ["help"])
    if rc == 255 and "Permission denied" not in out:
        raise Skip(f"brak `ssh pve-op`: {out[:100]}")
    if rc != 0 or "Deploy components:" not in out:
        raise Fail(f"pve-op help (kod {rc}): {out[:150]}")
    return "zamknięta lista odpowiada"


CLAUDE_CODE_REPO = "~/homelab/.claude/worktrees/main-ro/.ai/platform/engine/claude-code/kod"


def ustawienia_zarzadzane(name, etc="/etc/claude-code", repo=CLAUDE_CODE_REPO):
    """The managed settings file of CT 103 equals main. Red between a merge and the owner's install."""
    def check():
        if own_ip() != CT103_IP:
            raise Skip("ustawienia zarządzane sprawdza tylko CT 103")
        both = []
        for d in (etc, os.path.expanduser(repo)):
            try:
                with open(os.path.join(d, name), "rb") as f:
                    both.append(f.read())
            except OSError as e:
                raise Fail(f"{os.path.join(d, name)}: {e.strerror}")
        if both[0] != both[1]:
            raise Fail(f"{etc}/{name} różni się od main: właściciel instaluje plik w CT 103")
        return "zgodny z main"
    return check


# shortcut: one door of 103.fw, and a stopped pveproxy would look closed; add doors from zapora.py if this one misses a hole
ZAPORA_HOST, ZAPORA_ZAMKNIETY, ZAPORA_OTWARTY = "192.168.51.10", 8006, 22


def zapora_ct103():
    """103.fw refuses a port, while an allowed port of the same host answers (else the host is down)."""
    if own_ip() != CT103_IP:
        raise Skip("zaporę 103.fw widać tylko z CT 103")

    def odpowiada(port):
        try:
            with socket.create_connection((ZAPORA_HOST, port), timeout=3):
                return True
        except OSError:
            return False
    if odpowiada(ZAPORA_ZAMKNIETY):
        raise Fail(f"{ZAPORA_HOST}:{ZAPORA_ZAMKNIETY} odpowiada z CT 103: zapora 103.fw nie działa")
    if not odpowiada(ZAPORA_OTWARTY):
        raise Skip(f"{ZAPORA_HOST}:{ZAPORA_OTWARTY} nie odpowiada: host niedostępny, wynik nic nie mówi o zaporze")
    return f":{ZAPORA_ZAMKNIETY} zamknięty, :{ZAPORA_OTWARTY} odpowiada"


# Targets of .ai/infra/updates/unattended-upgrades/kod/manifest.json (CT 106 left out until it exists, HOM-560).
UU_CTS = ["101", "102", "103", "104", "105", "107", "108", "109", "110"]


# Stacks without a module.yaml owner; every other stack comes from moduly.json (below).
STACKS = {
    "adguard": [("nazwa .home", adguard_home_name), ("domena zewnętrzna", adguard_external),
                ("router zgodny", router_same_answer)],
    "bramka": [("zdrowie", simple(f"http://{BRAMKA_HOST}:8200/zdrowie", b"ok")),
               ("bez tokenu", bramka_bez_tokenu),
               *[(f"{s} odczyt", bramka_odczyt(s)) for s in BRAMKA],
               *[(f"{s} wyszukiwanie", bramka_wyszukiwanie(s)) for s, g in BRAMKA.items() if g[3]],
               *[(f"{s} zapis zablokowany", bramka_zapis(s)) for s in BRAMKA],
               ("ha-admin odczyt", ha_admin_odczyt),
               ("ha-admin poza listą", ha_admin_zakazane),
               ("ha-admin dozwolone", ha_admin_dozwolone),
               ("ha webhook poza listą", ha_webhook_poza_lista)],
    # HOM-583: [apps] stacks with no page of their own or no gate path: container state only.
    # HOM-2144: platform stacks with the Docker socket; no SSH to CT 110, so only its Docker service
    "gniazdo-101": [("kontenery", kontenery("gniazdo-101"))],
    "gniazdo-109": [("kontenery", kontenery("gniazdo-109", "krytyczne"))],
    "gniazdo-110": jednostki("110", ["docker.service"]),
    # HOM-583: [deploy] host components: their timers and services through `pve-op status`.
    "update-report": jednostki("pve", ["update-report.timer"]),
    # HOM-1275: the Orca engine component
    "orca": jednostki("104", ["homelab-repo-sync.timer", "homelab-npm-update.timer",
                               "homelab-tmp-clean.timer"])
    # HOM-848: the hourly /tmp cleanup of CT 104 fails when the inodes stay above its limit
    + [("104 homelab-tmp-clean.service", jednostka("104", "homelab-tmp-clean.service", oneshot=True)),
       # HOM-1523: the repo sync fails after an hour of skips (interrupted ff, local changes)
       ("104 homelab-repo-sync.service", jednostka("104", "homelab-repo-sync.service", oneshot=True))]
             + [("rejestr Orca", rejestr_orca),  # HOM-659: orca-rejestr.service through Caddy
                ("serwer Orca (orcad)", serwer_orca)],
    "unattended-upgrades": [c for ct in UU_CTS for c in jednostki(ct, ["unattended-upgrades.service"])],
    "nightly-backup": jednostki("pve", ["wake-pbs-for-backup.timer", "kopia-poza-domem.timer",
                                        "kopia-poza-domem-narzedzia.timer"]),
    "tokens": jednostki("103", ["claude-usage-http.service", "task-cost.timer"]),
    "pr-flow": jednostki("103", ["nadzorca.timer", "pr-powiadomienia.timer"]),
    "claude": jednostki("103", ["ct103-pojemnosc.timer", "ct103-langfuse.timer"])
              + [("103 dowiązania ~/.local/bin", dowiazania_local_bin())],
    "merge-guard": [("103 merge-guard.service", usluga_lokalna("merge-guard.service")),
                    ("103 merge-guard-ui.service", usluga_lokalna("merge-guard-ui.service")),
                    # HOM-1011: the owner's add-rounds service (root, :8091)
                    ("103 merge-guard-rundy.service", usluga_lokalna("merge-guard-rundy.service"))],
    "lab": jednostki("107", ["caddy.service"]),
    "straznik-lacza": jednostki("pve", ["straznik-lacza.timer"]),
    "nvme-lenovo": jednostki("pve", ["nvme-bez-oszczedzania.service", "slad-kernela.service"]),
    # HOM-2019: guests pve-op does not deploy (deploy-exception.yaml of the unit): their main service
    "gh-runner": jednostki("105", ["actions.runner.pawellinkshell-homelab.gh-runner.service"]),
    "krytyczne": jednostki("109", ["docker.service"]),
    "docker": [("ct101-op", ct101_op)],
    # HOM-642: not a deployable stack (test_smoke.py checks it), so it never rolls an app back
    "logowanie": logowania(),
    # HOM-2018: not deployable either; a result for the tile only
    "pve-op": [("pve-op help", pve_op_pomoc)],
    "claude-gate": jednostki("pve", ["claude-gate.service"]),
    "claude-code": [(f"103 {f}", ustawienia_zarzadzane(f))
                    for f in ("managed-settings.json", "managed-settings.d/10-wspolne.json")],
    "zapora-agentow": [("103.fw zamyka port", zapora_ct103)],
    # HOM-2017: units with a deploy-exception.yaml; like `logowanie`, never deployed, so never rolled back
    "ledger": [("ostatni import zdarzeń z hostów", slad_pracy(4, source="zdarzenia-hostow"))],
    "higiena": [("ostatni raport higieny", slad_pracy(12, type="factory.hygiene.reported"))],
    "linear": [("ostatnie sprzątanie Lineara", slad_pracy(3, type="planning.tracker.tidied"))],
    "triaz": [("ostatni przebieg linear-triaz", slad_pracy(16, workflow="linear-triaz",
                                                              type="execution.orca_run.finished"))],
    "agent-eval": [("ostatni przebieg agent-eval", slad_pracy(16, workflow="agent-eval",
                                                              type="execution.orca_run.finished"))],
}


def kontrakt(stack, c):
    """(label, check) of one `smoke.checks` entry of moduly.json."""
    kind = c["kind"]
    ip, alias = CTS[c.get("ct", "101")]
    if kind in ("gate", "http"):
        url = f"{ZDROWIE}/{c['path']}" if kind == "gate" else f"http://{ip}:{c['port']}{c['path']}"
        body, status = c.get("body", []), c.get("status", 200)
        return c["name"], simple(url, [b.encode() for b in ([body] if isinstance(body, str) else body)],
                                 tuple(status) if isinstance(status, list) else status,
                                 c.get("ignore_case", False), c.get("accept"), c.get("json", False))
    if kind == "json":
        return c["name"], pole_json(c)
    if kind == "gate-read":
        return c["name"], odczyt_bramki(stack, c)
    if kind == "probe":
        return c["name"], sonda(stack)
    if kind == "skip":
        return c["name"], pominiety(c["why"])
    if kind == "containers":
        return c["name"], kontenery(stack, alias, c.get("link"))
    if kind == "wyoming":
        return c["name"], wyoming(c["port"], c["want"].encode())
    if kind == "units":
        return c["name"], jednostka(c["target"], c["unit"], oneshot=c.get("oneshot", False))
    raise ValueError(f"moduly.json: {stack}: nieznany rodzaj testu {kind!r}")


STACKS.update({stack: [kontrakt(stack, c) for c in m["checks"]]
               for stack, m in MODULY.items() if m["checks"]})


def load_e2e():
    """Adds the agent-browser stack `przegladarka` from e2e.py next to this file (HOM-256).
    e2e.py imports this module, so it must see this very module (also when run as a script)."""
    sys.modules.setdefault("smoke", sys.modules[__name__])
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import e2e
    except ImportError as e:  # a missing file must show up as a red row, not vanish
        def broken():
            raise Fail(f"e2e.py nie załadowany: {e}")
        STACKS.setdefault("przegladarka", [("e2e.py", broken)])
        return
    for name, checks in e2e.STACKS.items():
        STACKS.setdefault(name, checks)


def close_e2e():
    mod = sys.modules.get("e2e")
    if mod is not None:
        mod.close_client()


def run(names):
    try:
        return _run(names)
    finally:
        close_e2e()


def _run(names):
    results = []
    off = config().get("wylaczone") or {}
    expected = config().get("oczekiwane") or {}
    for name in names:
        for label, fn in STACKS[name]:
            if name in off:
                results.append({"stack": name, "check": label, "result": "SKIP",
                                "detail": f"stos wyłączony w smoke.json: {off[name]}"})
                continue
            try:
                results.append({"stack": name, "check": label, "result": "PASS", "detail": fn()})
            except Fail as e:
                why = (expected.get(name) or {}).get(label)
                if why:  # known, parked failure: shown as SKIP, turns PASS again when fixed
                    results.append({"stack": name, "check": label, "result": "SKIP",
                                    "detail": f"oczekiwany błąd ({why}): {e}"})
                    continue
                results.append({"stack": name, "check": label, "result": "FAIL", "detail": str(e)})
            except Skip as e:
                results.append({"stack": name, "check": label, "result": "SKIP", "detail": str(e)})
            except Warn as e:  # never rolls a stack back: wdroz.py and renowacja act on FAIL only
                results.append({"stack": name, "check": label, "result": "WARN", "detail": str(e)})
            except Exception as e:  # noqa: BLE001 - a broken check is a failure, never a pass
                results.append({"stack": name, "check": label, "result": "FAIL",
                                "detail": f"błąd testu: {type(e).__name__}: {str(e)[:100]}"})
    return results


MARK = {"PASS": "✅", "FAIL": "❌", "SKIP": "⏭️", "WARN": "⚠️"}


def report(results):
    lines = [f"{MARK[r['result']]} {r['stack']}: {r['check']} — {r['detail']}" for r in results]
    n = {k: sum(r["result"] == k for r in results) for k in MARK}
    lines.append(f"Wynik: {n['PASS']} ✅ · {n['FAIL']} ❌ · {n['SKIP']} ⏭️" + warned(n))
    return "\n".join(lines)


def warned(n):
    return f" · {n['WARN']} ⚠️" if n["WARN"] else ""


def summary(results, now=None):
    """Flat fields for the Homepage tile „Testy działania” (customapi, display: list)."""
    n = {k: sum(r["result"] == k for r in results) for k in MARK}
    fails = [f"{r['stack']}: {r['check']}" for r in results if r["result"] == "FAIL"]
    warns = [f"{r['stack']}: {r['check']}" for r in results if r["result"] == "WARN"]
    skips = sorted({r["stack"] for r in results if r["result"] == "SKIP"})
    return {
        "stan": "błędy" if fails else ("ostrzeżenie: " + ", ".join(warns[:2])
                                                  + (f" i {len(warns) - 2} więcej" if len(warns) > 2 else ""))
                                                 if warns else "OK",
        "wynik": f"{n['PASS']} ✅ · {n['FAIL']} ❌ · {n['SKIP']} ⏭️" + warned(n),
        "bledy": ", ".join(fails[:4]) + (f" i {len(fails) - 4} więcej" if len(fails) > 4 else "")
                 if fails else "brak",
        "pominiete": ", ".join(skips) if skips else "brak",
        "czas": (now or dt.datetime.now()).strftime("%Y-%m-%d %H:%M"),
        "testy": results,
    }


def save(path, data):
    """Atomic write: the HTTP server must never serve half a file."""
    tmp = f"{path}.tmp-{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("stacks", nargs="*", help="stacks to test (default: all)")
    ap.add_argument("--list", action="store_true", help="list stacks and checks")
    ap.add_argument("--json", action="store_true", help="print results as JSON")
    ap.add_argument("--zapisz", metavar="PATH", help="also write a summary for Homepage")
    a = ap.parse_args(argv)
    load_e2e()
    if a.list:
        for name, checks in STACKS.items():
            print(f"{name}: " + ", ".join(label for label, _ in checks))
        return 0
    unknown = [s for s in a.stacks if s not in STACKS]
    if unknown:
        print("nieznany stos: " + ", ".join(unknown) + " (zob. --list)", file=sys.stderr)
        return 2
    results = run(a.stacks or list(STACKS))
    print(json.dumps(results, ensure_ascii=False, indent=1) if a.json else report(results))
    if a.zapisz:
        save(a.zapisz, summary(results))
    return 1 if any(r["result"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path.insert(0, str(repo / ".ai/platform/engine/claude-code/kod"))
        import zdalnie
        zdalnie.tylko_ct103("smoke.py")
    sys.exit(main())
