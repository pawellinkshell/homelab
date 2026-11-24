#!/usr/bin/env python3
"""e2e.py: end-to-end smoke through the agent browser (HOM-234).

The agent browser (Playwright MCP, container `przegladarka` in the gate stack, CT 108) opens each
service's start page through the agent gate and checks that an expected element is on the page.
It also checks that the browser reaches nothing but the gate (internet, other LAN ports, HTTPS).

Usage (from CT 103 or CT 104, stdlib only, needs ~/.config/homelab/bramka-token):
    python3 scripts/smoke/e2e.py                 # every check
    python3 scripts/smoke/e2e.py --list
    python3 scripts/smoke/e2e.py --json
    python3 scripts/smoke/e2e.py --pokaz http://192.168.51.25:8202/   # print the page snapshot
    python3 scripts/smoke/e2e.py --zapisz PATH   # summary in the smoke.json tile format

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
STRONY = {
    "bramka": (f"{GATE}:8200/zdrowie", r"\bok\b"),
    "immich": (f"{GATE}:8201/", r"Immich"),
    "paperless": (f"{GATE}:8202/", r"Paperless"),
    "pve": (f"{GATE}:8203/", r"Proxmox"),
    "homeassistant": (f"{GATE}:8204/", r"Home Assistant"),
    # HOM-554: the owner's panel (CT 109), so agents check layout changes themselves.
    "panel": (f"{GATE}:8207/", r"Infrastruktura"),
}

# Addresses the browser must NOT reach: the gate proxy refuses them (or HTTPS fails to tunnel).
ZAKAZANE = {
    "internet": "http://example.com/",
    "LAN poza bramką": f"{GATE}:3000/",
    # HOM-354: the HA admin door is for CT 103 sessions only, never for the browser.
    "zmiany HA (:8206)": f"{GATE}:8206/ha",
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


def navigate(url):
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
    while not snap_error and empty_snapshot(snap) and time.monotonic() < deadline:
        time.sleep(1)
        snap, snap_error = c.call("browser_snapshot")
    return snap if not snap_error else text + "\n" + snap, snap_error


def empty_snapshot(text):
    """True when the snapshot's accessibility tree has no nodes yet."""
    m = re.search(r"```yaml\s*(.*?)```", text, re.S)
    return m is not None and not m.group(1).strip()


def strona(name):
    url, pattern = STRONY[name]

    def check():
        text, is_error = navigate(url)
        if NO_CREDENTIAL in text:
            raise smoke.Skip("bramka nie ma jeszcze danych logowania do tej usługi (503)")
        if "Bramka podglądu:" in text:
            raise smoke.Fail(f"{url}: bramka odmówiła ({first_line(text)})")
        if is_error:
            raise smoke.Fail(f"{url}: {first_line(text)}")
        if not re.search(pattern, text):
            raise smoke.Fail(f"{url}: brak „{pattern}” na stronie ({title(text) or 'bez tytułu'})")
        return f"strona: {title(text) or url}"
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


def run(names):
    try:
        saved, smoke.STACKS = smoke.STACKS, STACKS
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
    ap.add_argument("--pokaz", metavar="URL", help="print the page snapshot of URL and exit")
    a = ap.parse_args(argv)
    if a.list:
        for name, checks in STACKS.items():
            print(f"{name}: " + ", ".join(label for label, _ in checks))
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
    results = run(list(STACKS))
    print(json.dumps(results, ensure_ascii=False, indent=1) if a.json else smoke.report(results))
    if a.zapisz:
        smoke.save(a.zapisz, smoke.summary(results))
    return 1 if any(r["result"] == "FAIL" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
