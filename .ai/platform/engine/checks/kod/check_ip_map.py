#!/usr/bin/env python3
"""Sprawdza spójność adresów 192.168.51.x z mapą w .ai/infra/nodes/network/kod/README.md.

Reguły (patrz sekcja „Adresacja sieci” w katalogu adresów):
- każdy adres 192.168.51.x użyty w repo musi być przydzielony w mapie
  (wyjątki: .0 — adres sieci, .255 — broadcast),
- adresy w mapie nie mogą się powtarzać,
- serwery mają adresy z zakresu .2–.99, a nie z puli DHCP .100–.254.

Uruchamianie: python3 .ai/platform/engine/checks/kod/check_ip_map.py (z katalogu głównego repo).
"""
import re
import subprocess
import sys

DOC = ".ai/infra/nodes/network/kod/README.md"
PREFIX = "192.168.51."
IP_RE = re.compile(r"(?<![\d.])192\.168\.51\.(\d{1,3})(?![\d])")
ADDR_RE = re.compile(r"`\.(\d{1,3})`(?:\s*[–-]\s*`\.(\d{1,3})`)?")
SERVER_RANGE = range(2, 100)
POOL_RANGE = range(100, 255)
ALWAYS_OK = {0, 255}


def parse_map(lines):
    """Zwraca (przydzielone {oktet: host}, błędy)."""
    assigned, errors, in_map = {}, [], False
    for no, line in enumerate(lines, 1):
        if line.startswith("### Mapa adresów"):
            in_map = True
            continue
        if in_map and line.startswith("#"):
            break
        if not in_map or not line.startswith("|") or set(line) <= set("|-: "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        m = ADDR_RE.fullmatch(cells[0])
        if not m:
            continue
        if m.group(2):  # zakres — wolne adresy lub pula DHCP
            continue
        octet, host = int(m.group(1)), cells[1]
        if host in ("—", "-", ""):
            continue
        if octet in assigned:
            errors.append(f"{DOC}:{no}: adres .{octet} występuje w mapie dwa razy ({assigned[octet]} i {host})")
        assigned[octet] = host
        if octet != 1 and octet not in SERVER_RANGE:
            errors.append(f"{DOC}:{no}: .{octet} ({host}) jest poza zakresem serwerów .2–.99")
    if not assigned:
        errors.append(f"{DOC}: nie znaleziono tabeli „### Mapa adresów”")
    return assigned, errors


def addressing_section(lines):
    """Numery linii sekcji „## Adresacja” — tam stoją granice zakresów, nie hosty."""
    skip, inside = set(), False
    for no, line in enumerate(lines, 1):
        if line.startswith("## "):
            inside = line.startswith("## Adresacja")
        if inside:
            skip.add(no)
    return skip


def main():
    doc_lines = open(DOC, encoding="utf-8").read().splitlines()
    assigned, errors = parse_map(doc_lines)
    skip = addressing_section(doc_lines)

    # Tracked plus new untracked files, so a local run before the first commit matches CI (HOM-84).
    files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                           capture_output=True, text=True, check=True).stdout.split()
    for path in files:
        if path.startswith(("scripts/checks/", ".ai/platform/engine/checks/kod/")):  # HOM-1809: old and new folder
            continue
        try:
            text = open(path, encoding="utf-8").read()
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue
        for no, line in enumerate(text.splitlines(), 1):
            if path == DOC and no in skip:
                continue
            for m in IP_RE.finditer(line):
                octet = int(m.group(1))
                if octet in ALWAYS_OK or octet in assigned:
                    continue
                if octet in POOL_RANGE:
                    why = "jest w puli DHCP (.100–.254), a usługi muszą mieć adres z .16–.99"
                else:
                    why = f"nie ma go w mapie adresów — dopisz go do {DOC}"
                errors.append(f"{path}:{no}: {PREFIX}{octet} {why} (i poproś o rezerwację na routerze)")

    if errors:
        print("Mapa adresów — błędy:")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)
    print(f"Mapa adresów OK: {len(assigned)} przydzielonych adresów, wszystkie użycia w repo zgodne.")


if __name__ == "__main__":
    main()
