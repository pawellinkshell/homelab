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
"""
import argparse
import json
import socket
import sys

TIMEOUT = 3
APPS, PVE, HA, ADGUARD, ROUTER, ASUS, ORCA = ("192.168.51.12", "192.168.51.10", "192.168.51.11",
                                              "192.168.51.13", "192.168.51.1", "192.168.51.14",
                                              "192.168.51.16")
BRAMKA = "192.168.51.25"   # CT 108 bramka: agent read-only gate (HOM-309)
KRYTYCZNE = "192.168.51.26"  # CT 109: Homepage, hoststats, Gatus, Beszel, vault tunnel
# Doors both agent CTs keep (.ai/platform/engine/zapora-agentow/kod/10x.fw).
OPEN_BOTH = [(ADGUARD, 53, "DNS AdGuard"), (ROUTER, 53, "DNS router"),
             *[(BRAMKA, p, f"bramka :{p}") for p in (8200, 8201, 8202, 8203, 8204, 8205, 8207, 8218)],
             (APPS, 8130, "Paperless MCP"), (PVE, 22, "pve-op / ssh pve"),
             (KRYTYCZNE, 22, "ssh krytyczne / sejf-tunel")]
# Ports that answer on the LAN today and must be refused once the firewall is on.
CLOSED_BOTH = [(KRYTYCZNE, 3000, "Homepage"),
               (KRYTYCZNE, 3001, "panel Dom"), (KRYTYCZNE, 8080, "hoststats"),
               (KRYTYCZNE, 8160, "Beszel"), (KRYTYCZNE, 8170, "Gatus"),
               (APPS, 8096, "Jellyfin"), (APPS, 4533, "Navidrome"),
               (APPS, 8090, "File Browser"), (APPS, 8110, "poczta"), (APPS, 8120, "Spliit"), (APPS, 8150, "Zdrowie (Grafana)"),
               (APPS, 11434, "pytania do Claude'a"),
               (PVE, 8006, "PVE API"), (HA, 80, "Home Assistant"), (ADGUARD, 80, "AdGuard panel"),
               (ROUTER, 80, "panel routera")]
EXPECT = {
    "192.168.51.15": {  # CT 103
        "open": OPEN_BOTH + [(BRAMKA, 8206, "bramka :8206 zmiany HA"),
                             (APPS, 22, "ssh docker"), (APPS, 8100, "Firefly (skrypty finansowe)"),
                             (APPS, 10200, "Piper (smoke glos)"), (APPS, 10300, "Speech-to-Phrase (smoke glos)"),
                             (APPS, 10301, "Whisper (smoke pytania)"),
                             (ORCA, 80, "Caddy: rejestr Orca /orca/"),
                             (ORCA, 22, "ssh CT 104: odczyt transkrypcji do Langfuse (HOM-1433)"),
                             ("192.168.51.27", 3000, "Langfuse (langfuse-import, HOM-519)"),
                             (APPS, 8000, "Paperless (test logowania agent-e2e, HOM-642)"),
                             (APPS, 2283, "Immich (test logowania agent-e2e, HOM-642)")],
        "closed": CLOSED_BOTH,
    },
    "192.168.51.16": {  # CT 104
        "open": OPEN_BOTH + [("192.168.51.15", 8770, "CT 103 koszty zadań (agent-eval)")],
        "closed": CLOSED_BOTH + [(BRAMKA, 8206, "bramka :8206 zmiany HA (tylko CT 103)"),
                                 (APPS, 22, "ssh docker"), (APPS, 8100, "Firefly"),
                                 (APPS, 10200, "Piper"), (APPS, 10300, "Speech-to-Phrase"),
                                 (APPS, 10301, "Whisper"),
                                 ("192.168.51.27", 3000, "Langfuse (tylko CT 103)"),
                                 (APPS, 8000, "Paperless (tylko CT 103)"), (APPS, 2283, "Immich (tylko CT 103)")],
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
