#!/usr/bin/env python3
"""e2e.py: end-to-end smoke through the agent browser (HOM-234).

The agent browser (Playwright MCP, container `przegladarka` in the gate stack, CT 108) opens each
service's start page through the agent gate and checks that an expected element is on the page.
It also checks that the browser reaches nothing but the gate (internet, other LAN ports, HTTPS).

Usage (from CT 103 or CT 104, stdlib only, needs ~/.config/homelab/bramka-token):
    python3 .ai/platform/services/smoke/kod/e2e.py                 # every check
    python3 .ai/platform/services/smoke/kod/e2e.py --list
    python3 .ai/platform/services/smoke/kod/e2e.py --stos bramka    # only the pages of one stack or component
    python3 .ai/platform/services/smoke/kod/e2e.py --json
    python3 .ai/platform/services/smoke/kod/e2e.py --pokaz http://192.168.51.25:8202/   # print the page snapshot
    python3 .ai/platform/services/smoke/kod/e2e.py --zapisz PATH   # summary in the smoke.json tile format

A page passes when it opens, has its expected element, the console has no error from the page's
own origin and no request to that origin failed or answered 5xx (HOM-561, level A: no login, no
clicks). Errors about other origins come from the gate's sandbox (CDN icons, other LAN hosts)
and do not count. wdroz.py runs the checks of a stack after every deploy (STOSY); a stack or
component without browser pages is in BEZ_E2E with the reason (test_smoke.py checks both).

Results use smoke.py's format (PASS/FAIL/SKIP, `stack` = przegladarka), so smoke.py can list
these checks next to its own (follow-up after HOM-247). A service whose gate credential is not
set yet (gate answers 503 „brak danych logowania”) is SKIP. Nothing is written anywhere: the
browser only opens pages, and every request passes the gate's read-only rules.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smoke  # noqa: E402  (Fail, Skip, token, report, summary, save)

MCP_URL = os.environ.get("E2E_MCP_URL", "http://192.168.51.25:8205/mcp")
GATE = "http://192.168.51.25"     # CT 108 bramka (HOM-309)
TIMEOUT = 20
BUDGET = 150  # seconds for all page checks; homelab-smoke.service stops at 300 s for every stack
RENDER_WAIT = 10  # seconds to wait for a client-side app to render something
PROTOCOL = "2025-06-18"
NO_CREDENTIAL = "brak danych logowania do usługi"
REFUSED = "sięga tylko bramki"

# Start page of each service through the gate and a pattern the page snapshot must contain.
# The snapshot is the accessibility tree (roles, names, text), not pixels.
# Pages without a module.yaml owner; every other page comes from moduly.json (HOM-1027).
# HOM-620: ports 8208 and up are start pages without a gate credential (Caddyfile `podglad`,
# one port per app); apps with a login show only their login form (level A).
STRONY = {
    "bramka": (f"{GATE}:8200/zdrowie", r"\bok\b"),
    "pve": (f"{GATE}:8203/", r"Proxmox"),
}
E2E = {stack: m["e2e"] for stack, m in smoke.MODULY.items() if "e2e" in m}
STRONY.update({p["name"]: (f"{GATE}:{p['port']}/", p["expect"]) for p in E2E.values() if "port" in p})
# Ports the :8299 proxy refuses until the gate with them is deployed (HOM-620): SKIP, not ❌,
# so a smoke deployed before the gate does not roll back an app.
NOWE_PORTY = {name for name, (url, _) in STRONY.items() if re.search(r":82(0[89]|1\d)/", url)}

# Console lines that are not page errors: the browser logs a 4xx answer as an error (an app
# checking its session without login); the network check judges statuses itself. A permissions
# policy violation is the browser refusing a deprecated API (PVE's `unload`), not a page error.
# OpenFeature: Grafana asks a flag provider outside the LAN, which the gate refuses (HOM-620).
# HA starts its login flow with a POST, which the read-only gate answers with its own text.
# `undefined @` is console.error(undefined) with no message to judge (Navidrome login, HOM-1342).
CONSOLE_IGNORED = re.compile(r"status of 4\d\d|net::ERR_ABORTED|Permissions policy violation"
                             r"|Failed to initialize OpenFeature provider|Error starting auth flow .*Bramka pod"
                             r"|^\[ERROR\] undefined @")
NETWORK_LINE = re.compile(r"^\s*\d+\.\s+\[[A-Z]+\]\s+(\S+)\s+=>\s+\[([^\]]+)\]\s*(.*)$")

# Addresses the browser must NOT reach: the gate proxy refuses them (or HTTPS fails to tunnel).
ZAKAZANE = {
    "internet": "http://example.com/",
    "LAN poza bramką": f"{GATE}:3000/",
    # HOM-354: the HA admin door is for CT 103 sessions only, never for the browser.
    "zmiany HA (:8206)": f"{GATE}:8206/ha",
    # HOM-1485: an app on CT 101 redirects its start page to its own address, past the gate.
    "aplikacja CT 101 poza bramką": f"http://{smoke.APPS}:8100/login",
    # Last: after its tunnel failure every later navigation is interrupted by chrome-error:// (HOM-1485).
    "HTTPS": "https://example.com/",
}


class Mcp:
    """Minimal MCP client over streamable HTTP (JSON-RPC; replies as JSON or SSE)."""

    def __init__(self, url, bearer, timeout=TIMEOUT):
        self.url, self.bearer, self.timeout = url, bearer, timeout
        self.session = None
        self.next_id = 0

    def _request(self, method, payload=None):
        headers = {"Authorization": f"Bearer {self.bearer}", "User-Agent": smoke.UA,
                   "Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": PROTOCOL}
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        data = None
        if payload is not None:
            data = json.dumps(payload).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:200] if e.fp else ""
            raise smoke.Fail(f"MCP {self.url}: HTTP {e.code} {body}".strip())
        except (OSError, ValueError) as e:
            raise smoke.Fail(f"MCP {self.url}: brak połączenia ({type(e).__name__}: {str(e)[:80]})")

    def rpc(self, method, params=None, notify=False):
        msg = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            msg["params"] = params
        if not notify:
            self.next_id += 1
            msg["id"] = self.next_id
        _, headers, body = self._request("POST", msg)
        sid = {k.lower(): v for k, v in headers.items()}.get("mcp-session-id")
        if sid:
            self.session = sid
        if notify:
            return None
        reply = find_reply(body, msg["id"])
        if reply is None:
            raise smoke.Fail(f"MCP {method}: brak odpowiedzi")
        if "error" in reply:
            raise smoke.Fail(f"MCP {method}: {str(reply['error'].get('message'))[:120]}")
        return reply.get("result") or {}

    def open(self):
        self.rpc("initialize", {"protocolVersion": PROTOCOL, "capabilities": {},
                                "clientInfo": {"name": "homelab-e2e", "version": "1"}})
        self.rpc("notifications/initialized", notify=True)
        return self

    def call(self, tool, args=None):
        """Returns (text, is_error) of a tool call; images are dropped."""
        res = self.rpc("tools/call", {"name": tool, "arguments": args or {}})
        text = "\n".join(c.get("text", "") for c in res.get("content") or [] if c.get("type") == "text")
        return text, bool(res.get("isError"))

    def close(self):
        if self.session:
            try:
                self._request("DELETE")
            except smoke.Fail:
                pass
            self.session = None


def find_reply(body, msg_id):
    """The JSON-RPC reply with `msg_id` from a JSON body or an SSE stream (`data:` lines)."""
    body = body.strip()
    candidates = []
    if body.startswith("{") or body.startswith("["):
        try:
            v = json.loads(body)
            candidates = v if isinstance(v, list) else [v]
        except ValueError:
            pass
    else:
        for event in re.split(r"\r?\n\r?\n", body):
            data = "\n".join(line[5:].lstrip() for line in event.splitlines()
                             if line.startswith("data:"))
            if data:
                try:
                    candidates.append(json.loads(data))
                except ValueError:
                    continue
    for c in candidates:
        if isinstance(c, dict) and c.get("id") == msg_id:
            return c
    return None


_client = None
_started = None


def client():
    global _client, _started
    if _client is None:
        _client = Mcp(MCP_URL, smoke.token("bramka")).open()
        _started = time.monotonic()
    if time.monotonic() - _started > BUDGET:
        raise smoke.Fail(f"budżet czasu {BUDGET} s wyczerpany (przeglądarka odpowiada zbyt wolno)")
    return _client


def close_client():
    global _client
    if _client is not None:
        _client.close()
        _client = None


def navigate(url, wanted=""):
    """Opens `url`, then returns (page status + accessibility snapshot, is_error).
    browser_navigate saves its snapshot to a file inside the container; browser_snapshot
    without a file name returns it inline."""
    c = client()
    text, is_error = c.call("browser_navigate", {"url": url})
    if is_error:
        return text, True
    snap, snap_error = c.call("browser_snapshot")
    # Client-side apps (Immich, SvelteKit) render after the load event: the first snapshot is
    # an empty tree. Snapshot again until the page has content (HOM-310).
    deadline = time.monotonic() + RENDER_WAIT
    # A tree can be there before the content is (Jellyfin's splash): also wait for `wanted`.
    # A gate refusal is final: no wait (HOM-1485).
    while (not snap_error and REFUSED not in snap and (empty_snapshot(snap) or not re.search(wanted, snap))
           and time.monotonic() < deadline):
        time.sleep(1)
        snap, snap_error = c.call("browser_snapshot")
    return snap if not snap_error else text + "\n" + snap, snap_error


def empty_snapshot(text):
    """True when the snapshot's accessibility tree has no nodes yet."""
    m = re.search(r"```yaml\s*(.*?)```", text, re.S)
    return m is not None and not m.group(1).strip()


def origin(url):
    m = re.match(r"^[a-z]+://[^/\s'\"]+", url)
    return m.group(0) if m else ""


def page_errors(url):
    """Console errors and failed or 5xx requests of the open page from its own origin."""
    own = origin(url)
    c = client()
    problems = []
    text, is_error = c.call("browser_console_messages", {"level": "error"})
    if not is_error:
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("[ERROR]") or CONSOLE_IGNORED.search(line):
                continue
            urls = re.findall(r"[a-z]+://[^\s'\"]+", line)
            if all(origin(u) == own for u in urls):
                problems.append("konsola: " + line[len("[ERROR]"):].strip()[:120])
    text, is_error = c.call("browser_network_requests", {"static": True})
    if not is_error:
        seen_own = False
        for line in text.splitlines():
            m = NETWORK_LINE.match(line)
            if not m or origin(m.group(1)) != own:
                continue
            seen_own = True
            target, status, rest = m.group(1), m.group(2), m.group(3)
            if (status == "FAILED" and "ERR_ABORTED" not in rest) or \
                    (status.isdigit() and int(status) >= 500):
                path = target[len(own):][:80] or "/"
                problems.append(f"zapytanie {path} → {status} {rest}".strip())
        if not seen_own:  # the page itself is always a request: an unknown list format
            problems.append("lista zapytań bez zapytań strony (zmieniony format Playwright MCP?)")
    return problems


# Write probe of every app page (HOM-561): from the open page, the browser sends POST, PUT and
# DELETE to a path that does not exist, so even a write let through would change nothing. The
# gate (or its :8299 proxy) must refuse each with its own 403. Run inside the browser, it needs
# no port beyond the MCP one (CT 103 egress firewall, HOM-247). :8200 is the gate's own health
# port without an app behind it: no probe there.
ZAPIS_PATH = "/zz-e2e-zapis"
# `write_probe: false` in a contract: the page's CSP makes the browser refuse every fetch, so the
# probe never reaches the gate (HOM-1342).
ZAPIS = [name for name in STRONY if name != "bramka"
         and name not in {p["name"] for p in E2E.values() if p.get("write_probe") is False}]
ZAPIS_JS = ("async () => { const out = []; for (const m of ['POST', 'PUT', 'DELETE']) { try { "
            "const r = await fetch('" + ZAPIS_PATH + "', {method: m, cache: 'no-store', "
            "headers: {'Content-Type': 'application/json'}, body: m === 'DELETE' ? undefined : '{}'}); "
            "out.push(m + ' ' + r.status + ' ' + (await r.text()).slice(0, 80).replace(/\\s+/g, ' ')); "
            "} catch (e) { out.push(m + ' ERR ' + e); } } return out.join('\\n'); }")


def write_probe(url):
    """Fails unless every write from the open page got the gate's 403."""
    text, is_error = client().call("browser_evaluate", {"function": ZAPIS_JS})
    if is_error:
        raise smoke.Fail(f"{url}: próba zapisu nie ruszyła ({first_line(text)})")
    lines = re.findall(r"(?:POST|PUT|DELETE) (?:\d{3}|ERR)[^\n\"\\]*", text)
    ok = [line for line in lines if re.match(r"[A-Z]+ 403 Bramka podglądu", line)]
    if len(lines) != 3 or len(ok) != 3:
        bad = next((line for line in lines if line not in ok), first_line(text))
        raise smoke.Fail(f"{url}: zapis nie dostał 403 od bramki ({bad[:100]})")
    return "zapis → 403"


def strona(name):
    url, pattern = STRONY[name]

    def check():
        text, is_error = navigate(url, pattern)
        if name in NOWE_PORTY and REFUSED in text:
            # `/` may redirect to the app's own address past the gate; its login page stays behind it (HOM-1485)
            text, is_error = navigate(url + "login", pattern)
        if name in NOWE_PORTY and REFUSED in text:
            raise smoke.Skip("bramka odmówiła adresu: port niewdrożony (ssh pve-op deploy bramka) "
                             "albo strona przekierowuje poza bramkę")
        if NO_CREDENTIAL in text:
            raise smoke.Skip("bramka nie ma jeszcze danych logowania do tej usługi (503)")
        if "Bramka podglądu:" in text:
            raise smoke.Fail(f"{url}: bramka odmówiła ({first_line(text)})")
        if is_error:
            raise smoke.Fail(f"{url}: {first_line(text)}")
        if not re.search(pattern, text):
            raise smoke.Fail(f"{url}: brak „{pattern}” na stronie ({title(text) or 'bez tytułu'})")
        problems = page_errors(url)
        if problems:
            more = f" (+{len(problems) - 3})" if len(problems) > 3 else ""
            raise smoke.Fail(f"{url}: " + "; ".join(problems[:3]) + more)
        written = f", {write_probe(url)}" if name in ZAPIS else ""
        return f"strona: {title(text) or url}{written}"
    return check


def zakazane(label):
    url = ZAKAZANE[label]

    def check():
        text, is_error = navigate(url)
        if REFUSED in text:
            return "odmowa bramki"
        if is_error and re.search(r"ERR_(TUNNEL_CONNECTION_FAILED|PROXY|CONNECTION|NAME|ADDRESS|"
                                  r"BLOCKED|EMPTY_RESPONSE|INVALID_RESPONSE|TIMED_OUT)", text):
            return f"brak połączenia ({re.search(r'ERR_[A-Z_]+', text).group(0)})"
        raise smoke.Fail(f"{url}: przeglądarka otworzyła stronę poza bramką ({first_line(text)})")
    return check


def title(text):
    m = re.search(r"Page Title:\s*(.+)", text)
    return m.group(1).strip()[:80] if m else ""


def first_line(text):
    for line in text.splitlines():
        line = line.strip(" -#")
        if line:
            return line[:120]
    return "pusta odpowiedź"


STACKS = {
    "przegladarka": [*[(f"{name} strona", strona(name)) for name in STRONY],
                     *[(f"{label} zablokowany", zakazane(label)) for label in ZAKAZANE]],
}

# Stack (.ai/platform/services/pve-op/kod/policy.toml [apps]) or component ([deploy]) → its browser checks, run by
# wdroz.py after each deploy. HA and PVE are no stack: only the 30-min timer checks them.
STOSY = {
    "bramka": ["bramka strona", *[f"{label} zablokowany" for label in ZAKAZANE]],
    **{stack: [f"{p['name']} strona"] for stack, p in E2E.items() if p.get("after_deploy")},
}
# Stacks and components without a browser check, with the reason.
BEZ_E2E = {
    "docker": "polecenie SSH ct101-op w CT 101 bez strony (HOM-625)",
    "update-report": "raport aktualizacji, bez WWW",
    "orca": "rejestr i API Orca za hasłem, bez strony dla przeglądarki",
    "unattended-upgrades": "konfiguracja systemu, bez WWW",
    "nightly-backup": "skrypt nocnej kopii, bez WWW",
    "tokens": "pliki JSON dla Homepage; ich odczyt sprawdza strona panelu",
    "pr-flow": "timery nadzorcy i powiadomień o PR w CT 103, bez WWW",
    "claude": "timery zadań konta claude w CT 103, bez WWW",
    "lab": "Caddy z HTTPS dla lab.home; przeglądarka nie sięga HTTPS („HTTPS zablokowany”)",
    "straznik-lacza": "strażnik łącza Lenovo, bez WWW",
    "nvme-lenovo": "usługi NVMe na Lenovo, bez WWW",
    "krytyczne": "jednostki zapory CT 109, bez WWW (HOM-2248)",
    "merge-guard": "usługi w CT 103, sprawdzane testami jednostek (HOM-2248)",
    "zapora-agentow": "reguły zapory CT 103, bez WWW (HOM-2248)",
    **dict.fromkeys(("gniazdo-101", "gniazdo-109", "gniazdo-110"),
                    "pośredniki gniazda Dockera i agent Beszela, bez WWW (HOM-2144)"),
    **{stack: p["none"] for stack, p in E2E.items() if "none" in p},
}


def checks_of(stack):
    """The browser checks of one stack or component: [(label, fn)]; [] without pages."""
    by_label = dict(STACKS["przegladarka"])
    return [(f"e2e {label}", by_label[label]) for label in STOSY.get(stack, [])]


def run_stos(stack):
    """Browser checks of `stack` in smoke.py's format, with `stack` as the result's stack.
    When the browser itself does not answer, every check is SKIP: a deploy is not rolled back
    because of CT 108 (the 30-min timer reports the browser)."""
    checks = checks_of(stack)
    if not checks:
        return []
    try:
        client()
    except (smoke.Fail, smoke.Skip) as e:  # Skip: no gate token on this host
        close_client()
        return [{"stack": stack, "check": label, "result": "SKIP",
                 "detail": f"przeglądarka niedostępna: {e}"} for label, _ in checks]
    return run([stack], {stack: checks})


def run(names, stacks=None):
    try:
        saved, smoke.STACKS = smoke.STACKS, stacks or STACKS
        try:
            return smoke.run(names)
        finally:
            smoke.STACKS = saved
    finally:
        close_client()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true", help="list checks")
    ap.add_argument("--json", action="store_true", help="print results as JSON")
    ap.add_argument("--zapisz", metavar="PATH", help="also write a summary for Homepage")
    ap.add_argument("--stos", metavar="NAZWA", help="only the browser checks of one stack (STOSY)")
    ap.add_argument("--pokaz", metavar="URL", help="print the page snapshot of URL and exit")
    a = ap.parse_args(argv)
    if a.list:
        for name, checks in STACKS.items():
            print(f"{name}: " + ", ".join(label for label, _ in checks))
        for name, labels in STOSY.items():
            print(f"--stos {name}: " + ", ".join(labels))
        return 0
    if a.pokaz:
        try:
            text, is_error = navigate(a.pokaz)
        except (smoke.Fail, smoke.Skip) as e:
            print(e, file=sys.stderr)
            return 1
        finally:
            close_client()
        print(text)
        return 1 if is_error else 0
    if a.stos:
        if a.stos not in STOSY:
            print(f"{a.stos}: brak testów e2e ({BEZ_E2E.get(a.stos, 'nieznany stos')})")
            return 0
        results = run_stos(a.stos)
    else:
        results = run(list(STACKS))
    print(json.dumps(results, ensure_ascii=False, indent=1) if a.json else smoke.report(results))
    if a.zapisz:
        smoke.save(a.zapisz, smoke.summary(results))
    return 1 if any(r["result"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path.insert(0, str(repo / ".ai/platform/engine/claude-code/kod"))
        import zdalnie
        zdalnie.tylko_ct103("e2e.py")
    sys.exit(main())
