#!/usr/bin/env python3
"""zapora.py: does the agent egress firewall hold? (HOM-247, .ai/platform/engine/zapora-agentow/kod)

Run inside CT 103 or CT 104 (stdlib only, read-only: TCP connects, no data sent):
    python3 .ai/platform/services/smoke/kod/zapora.py           # table + exit 0 when every door is as expected
    python3 .ai/platform/services/smoke/kod/zapora.py --json

Each probe is a TCP connect with a short timeout. "open" = the connection was accepted;
"closed" = refused (the firewall REJECT answers with a TCP reset) or timed out. Before the
firewall is on, the "must be closed" probes come out open: that is the bypass the firewall
removes. The closed list holds only ports that answer without the firewall, so a closed
result proves the firewall, not a stopped app. Exit code: 0 all as expected, 1 at least
one mismatch, 2 unknown host (not CT 103/104).

The doors of apps come from generated data: ../moduly.json and the page list of
.ai/domains/_spiecie. The owner also pipes this script to `python3 -` as root, where it has
no folder of its own: then the data comes from the CT's checkout. Only JSON is read from
there, never code: an agent account can write to those folders.
"""
import argparse
import json
import os
import socket
import sys
import urllib.parse

TIMEOUT = 3
APPS, PVE, ADGUARD, ROUTER, ASUS, ORCA = ("192.168.51.12", "192.168.51.10", "192.168.51.13",
                                          "192.168.51.1", "192.168.51.14", "192.168.51.16")
BRAMKA = "192.168.51.25"   # CT 108 bramka: agent read-only gate (HOM-309)
KRYTYCZNE = "192.168.51.26"  # CT 109: dashboards, vault tunnel
LANGFUSE = "192.168.51.27"   # CT 110
NAMES = {"lab.home": "192.168.51.24"}  # CT 107; by address, because a name that does not resolve would look closed
CTS = {"101": APPS, "109": KRYTYCZNE, "110": LANGFUSE}
CHECKOUTS = ("/home/claude/homelab/.claude/worktrees/main-ro",  # CT 103, kept at origin/main
             "/home/dev/orca/homelab")                          # CT 104, clean clone


def repo(script=globals().get("__file__"), checkouts=CHECKOUTS):
    """Root of the repo that holds the data: the script's own, or the checkout of this CT."""
    if script and script != "<stdin>":  # what `python3 -` sets as __file__
        return os.path.join(os.path.dirname(os.path.abspath(script)), *[".."] * 5)
    for root in checkouts:
        if os.path.isdir(root):
            return root
    sys.exit("zapora.py: brak kopii repo z danymi: " + ", ".join(checkouts))


MODULY = os.path.join(repo(), ".ai", "platform", "services", "smoke", "kod", "moduly.json")
PAGES = os.path.join(repo(), ".ai", "domains", "_spiecie", "smoke", "katalog.json")
# Doors both agent CTs keep (.ai/platform/engine/zapora-agentow/kod/10x.fw).
OPEN_BOTH = [(ADGUARD, 53, "DNS AdGuard"), (ROUTER, 53, "DNS router"),
             *[(BRAMKA, p, f"bramka :{p}") for p in (8200, 8201, 8202, 8203, 8204, 8205, 8207, 8218)],
             (APPS, 8130, "Paperless MCP"), (PVE, 22, "pve-op / ssh pve"),
             (KRYTYCZNE, 22, "ssh krytyczne / sejf-tunel")]


def smoke_doors():
    """Doors of the units that only CT 103 keeps: direct smoke checks and login tests (contracts)."""
    out = {}
    with open(MODULY, encoding="utf-8") as f:
        moduly = json.load(f)
    for stack, m in moduly.items():
        for c in m["checks"]:
            if c["kind"] in ("http", "wyoming"):
                out.setdefault((CTS[c.get("ct", "101")], c["port"]), f"{stack}: smoke {c['name']}")
        login = m.get("login", {})
        if "port" in login:
            out.setdefault((CTS[login.get("ct", "101")], login["port"]), f"{stack}: test logowania")
    both = {(host, port) for host, port, _ in OPEN_BOTH}
    return [(host, port, label) for (host, port), label in out.items() if (host, port) not in both]


def page_doors(opened):
    """Every page offered by a unit (the generated wiring), except the doors in `opened`."""
    out = {}
    with open(PAGES, encoding="utf-8") as f:
        for page in json.load(f)["pages"]:
            u = urllib.parse.urlsplit(page["url"])
            out.setdefault((NAMES.get(u.hostname, u.hostname), u.port or {"http": 80, "https": 443}[u.scheme]), page["offer"])
    skip = {(host, port) for host, port, _ in opened}
    return [(host, port, label) for (host, port), label in out.items() if (host, port) not in skip]


SMOKE_ONLY = smoke_doors()
# Ports that answer on the LAN today and must be refused once the firewall is on: the pages, and
# by hand what no unit offers.
CLOSED_BOTH = page_doors(OPEN_BOTH + SMOKE_ONLY) + [
    (KRYTYCZNE, 3001, "panel Dom"), (PVE, 8006, "PVE API"),
    (ADGUARD, 80, "AdGuard panel"), (ROUTER, 80, "panel routera")]
EXPECT = {
    "192.168.51.15": {  # CT 103
        "open": OPEN_BOTH + SMOKE_ONLY + [
            (BRAMKA, 8206, "bramka :8206 zmiany HA"), (APPS, 22, "ssh docker"),
            (ORCA, 80, "Caddy: rejestr Orca /orca/"),
            (ORCA, 22, "ssh CT 104: odczyt transkrypcji (HOM-1433)")],
        "closed": CLOSED_BOTH,
    },
    "192.168.51.16": {  # CT 104
        "open": OPEN_BOTH + [("192.168.51.15", 8770, "CT 103 koszty zadań (agent-eval)")],
        "closed": CLOSED_BOTH + SMOKE_ONLY + [(BRAMKA, 8206, "bramka :8206 zmiany HA (tylko CT 103)"),
                                              (APPS, 22, "ssh docker")],
    },
}


def own_ip():
    """The LAN address this host leaves with (no packet is sent for a UDP connect)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((ROUTER, 53))
        return s.getsockname()[0]


def probe(host, port, timeout=TIMEOUT):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return "open"
    except OSError:
        return "closed"


def check(ip, connect=probe):
    rows = []
    for want in ("open", "closed"):
        for host, port, label in EXPECT[ip][want]:
            got = connect(host, port)
            rows.append({"cel": f"{host}:{port}", "usluga": label, "oczekiwano": want,
                         "wynik": got, "ok": got == want})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ip", help="test as this agent CT (default: own LAN address)")
    a = ap.parse_args(argv)
    ip = a.ip or own_ip()
    if ip not in EXPECT:
        print(f"{ip}: nie CT 103 ani CT 104, brak listy oczekiwań", file=sys.stderr)
        return 2
    rows = check(ip)
    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            mark = "✅" if r["ok"] else "❌"
            print(f"{mark} {r['cel']:<21} {r['usluga']:<28} oczekiwano {r['oczekiwano']}, jest {r['wynik']}")
        bad = [r for r in rows if not r["ok"]]
        print(f"Wynik ({ip}): {len(rows) - len(bad)} ✅ · {len(bad)} ❌")
    return 1 if any(not r["ok"] for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
