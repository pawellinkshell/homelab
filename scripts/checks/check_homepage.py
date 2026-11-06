#!/usr/bin/env python3
"""Sprawdza konfigurację Homepage w deploy/homepage/.

- każdy plik config/*.yaml ma poprawną składnię YAML,
- każda zmienna {{HOMEPAGE_VAR_*}} użyta w konfiguracji jest opisana w .env.example
  (sekrety są tylko w /opt/homepage/.env, a .env.example mówi, czego tam potrzeba),
- .env.example nie zawiera wartości sekretów (pola *_SECRET i *_PASSWORD muszą być puste).

Uruchamianie: python3 scripts/checks/check_homepage.py (z katalogu głównego repo; wymaga PyYAML).
"""
import glob
import re
import sys

import yaml

BASE = "deploy/homepage"
VAR_RE = re.compile(r"\{\{\s*(HOMEPAGE_VAR_[A-Z0-9_]+)\s*\}\}")


def main():
    errors, used = [], {}
    for path in sorted(glob.glob(f"{BASE}/config/*.yaml")):
        text = open(path, encoding="utf-8").read()
        try:
            yaml.safe_load(text)
        except yaml.YAMLError as e:
            errors.append(f"{path}: błąd składni YAML: {e}")
        for no, line in enumerate(text.splitlines(), 1):
            for var in VAR_RE.findall(line):
                used.setdefault(var, f"{path}:{no}")

    declared = {}
    for no, line in enumerate(open(f"{BASE}/.env.example", encoding="utf-8").read().splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        declared[key.strip()] = value.strip()
        if re.search(r"(SECRET|PASSWORD)$", key.strip()) and value.strip():
            errors.append(f"{BASE}/.env.example:{no}: {key.strip()} ma wartość — w repo zostaw to pole puste")

    for var, where in sorted(used.items()):
        if var not in declared:
            errors.append(f"{where}: {var} nie jest opisana w {BASE}/.env.example")

    if errors:
        print("Homepage — błędy:")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)
    print(f"Homepage OK: YAML poprawny, {len(used)} zmiennych HOMEPAGE_VAR_* opisanych w .env.example.")


if __name__ == "__main__":
    main()
