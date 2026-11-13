#!/usr/bin/env python3
"""Sprawdza konfigurację Homepage w deploy/homepage/.

- każdy plik config/*.yaml ma poprawną składnię YAML,
- każda zmienna {{HOMEPAGE_VAR_*}} użyta w konfiguracji jest opisana w .env.example
  (sekrety są tylko w /opt/homepage/.env, a .env.example mówi, czego tam potrzeba),
- .env.example nie zawiera wartości sekretów (pola *_SECRET i *_PASSWORD muszą być puste),
- aktualizacje to kafelki zbiorcze (HOM-240): services.yaml ma kafelki z /api/updates/systemy
  i /api/updates/aplikacje, a każdy CT z kafelkiem (proxmoxType: lxc) ma wpis w LXC_TILES
  (hoststats/hoststats.py, odczyt przez ast, bez importu), więc jest wierszem w „Systemy”,
- żadna nazwa kafelka nie powtarza się (jeden pełny kafelek na host i aplikację, HOM-240),
- każdy proxmoxVMID w services.yaml ma też proxmoxNode,
- każda grupa z services.yaml i bookmarks.yaml ma w settings.yaml → layout wpis z `tab` (strona panelu),
  a layout nie wymienia grup, których nie ma (HOM-137).

Uruchamianie: python3 scripts/checks/check_homepage.py (z katalogu głównego repo; wymaga PyYAML).
Bez PyYAML poza CI (zmienna CI nie ustawiona) skrypt wypisuje SKIP i kończy się kodem 0 (HOM-88):
w CT 103 nie ma PyYAML, a sprawdzenie i tak robi CI. W CI brak PyYAML to błąd.
"""
import ast
import glob
import os
import re
import sys

try:
    import yaml
except ImportError:
    if os.environ.get("CI"):
        sys.exit("FAIL: brak PyYAML w CI (pip install pyyaml).")
    print("SKIP: brak PyYAML, sprawdzenie Homepage pominięte lokalnie. Zrobi je CI.")
    sys.exit(0)

BASE = "deploy/homepage"
UPDATE_TILES = ("http://hoststats:8080/api/updates/systemy", "http://hoststats:8080/api/updates/aplikacje")
VAR_RE = re.compile(r"\{\{\s*(HOMEPAGE_VAR_[A-Z0-9_]+)\s*\}\}")


def lxc_tiles():
    """Zwraca numery CT z LXC_TILES w hoststats.py (bez importu modułu)."""
    path = f"{BASE}/hoststats/hoststats.py"
    for node in ast.parse(open(path, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "LXC_TILES" for t in node.targets):
            return {str(v) for v in ast.literal_eval(node.value).values()}
    return None


def walk(node):
    """Przechodzi po całym drzewie wczytanego YAML-a (słowniki i listy)."""
    yield node
    if isinstance(node, dict):
        for v in node.values():
            yield from walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from walk(v)


def check_tiles(errors):
    path = f"{BASE}/config/services.yaml"
    try:
        data = yaml.safe_load(open(path, encoding="utf-8").read())
    except (OSError, yaml.YAMLError):
        return  # błąd składni jest zgłaszany osobno
    cts = lxc_tiles()
    if cts is None:
        errors.append(f"{BASE}/hoststats/hoststats.py: nie znaleziono LXC_TILES")
        return
    urls, names, lxc = set(), [], set()

    def collect(entries):
        # Grupa i podgrupa mają listę kafelków, kafelek — słownik ustawień.
        for entry in entries or []:
            for name, body in (entry or {}).items():
                if isinstance(body, list):
                    collect(body)
                elif isinstance(body, dict):
                    names.append(name)

    collect(data)
    for node in walk(data):
        if not isinstance(node, dict):
            continue
        if isinstance(node.get("url"), str):
            urls.add(node["url"])
        if "proxmoxVMID" in node and "proxmoxNode" not in node:
            errors.append(f"{path}: proxmoxVMID {node['proxmoxVMID']} nie ma proxmoxNode")
        if node.get("proxmoxType") == "lxc" and "proxmoxVMID" in node:
            lxc.add(str(node["proxmoxVMID"]))
    for url in UPDATE_TILES:
        if url not in urls:
            errors.append(f"{path}: brak kafelka zbiorczego aktualizacji z adresem {url}")
    for ct in sorted(lxc - cts):
        errors.append(f"{path}: CT {ct} ma kafelek, ale nie ma wpisu w LXC_TILES ({BASE}/hoststats/hoststats.py), "
                      "więc nie będzie wierszem w kafelku „Systemy”")
    for name in sorted({n for n in names if names.count(n) > 1}):
        errors.append(f"{path}: kafelek „{name}” występuje {names.count(name)} razy (jeden pełny kafelek na host i aplikację)")

def check_layout(errors):
    """Każda grupa najwyższego poziomu (usługi i zakładki) ma w settings.yaml → layout wpis z `tab`.

    Grupa bez `tab` pokazuje się na każdej stronie panelu, a grupa spoza `layout` trafia pod wszystkie strony.
    """
    try:
        load = lambda name: yaml.safe_load(open(f"{BASE}/config/{name}", encoding="utf-8").read()) or {}
        layout = load("settings.yaml").get("layout") or {}
        groups = [(name, f) for f in ("services.yaml", "bookmarks.yaml") for g in load(f) or [] for name in g]
    except (OSError, yaml.YAMLError, AttributeError, TypeError):
        return  # błąd składni jest zgłaszany osobno
    names = {name for name, _ in groups}
    for name, f in groups:
        entry = layout.get(name)
        if not isinstance(entry, dict) or not entry.get("tab"):
            errors.append(f"{BASE}/config/{f}: grupa „{name}” nie ma `tab` w settings.yaml → layout "
                          "(pokaże się na każdej stronie panelu)")
    for name in layout:
        if name not in names:
            errors.append(f"{BASE}/config/settings.yaml: layout ma grupę „{name}”, której nie ma w services.yaml ani bookmarks.yaml")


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

    check_tiles(errors)
    check_layout(errors)

    if errors:
        print("Homepage — błędy:")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)
    print(f"Homepage OK: YAML poprawny, {len(used)} zmiennych HOMEPAGE_VAR_* opisanych w .env.example, aktualizacje w kafelkach zbiorczych, CT w LXC_TILES, nazwy kafelków bez powtórek, każda grupa ma zakładkę.")


if __name__ == "__main__":
    main()
