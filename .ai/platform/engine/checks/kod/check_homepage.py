#!/usr/bin/env python3
"""Sprawdza konfigurację Homepage w .ai/modules/homepage/kod/.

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
  a layout nie wymienia grup, których nie ma (HOM-137),
- kafelek aplikacji na stronach Media i pliki, Smart home, Finanse, Dokumenty i Zdrowie, który prowadzi
  do sieci domowej albo tailnetu, ma `lan` (IP:port albo „brak”) i `tailscale` (*.tail5ef6d5.ts.net albo
  „trasa”); format i zgodność z `href` sprawdzane na każdym kafelku z tymi polami (HOM-292, HOM-297),
- każdy adres `tailscale: <nazwa>.tail5ef6d5.ts.net[:port]` z kafelków ma zakładkę https://<ten adres>
  w grupie „Poza domem (Tailscale)” w bookmarks.yaml (HOM-445),
- kafelek z `lan` (innym niż „brak”) albo `tailscale` ma sondę stanu: `siteMonitor`, `widget`/`widgets`, `ping`
  albo `proxmoxVMID`; wyjątki (tylko dokumentacja, linki zewnętrzne, CT celowo wyłączony) to PROBE_EXEMPT
  (zgodne z kartą OKF `homepage`, HOM-465).

Uruchamianie: python3 .ai/platform/engine/checks/kod/check_homepage.py (z katalogu głównego repo; wymaga PyYAML).
Bez PyYAML poza CI (zmienna CI nie ustawiona) skrypt wypisuje SKIP i kończy się kodem 0 (HOM-88):
w CT 103 nie ma PyYAML, a sprawdzenie i tak robi CI. W CI brak PyYAML to błąd.
"""
import ast
import glob
import os
import re
import sys
from urllib.parse import urlsplit

try:
    import yaml
except ImportError:
    if os.environ.get("CI"):
        sys.exit("FAIL: brak PyYAML w CI (pip install pyyaml).")
    print("SKIP: brak PyYAML, sprawdzenie Homepage pominięte lokalnie. Zrobi je CI.")
    sys.exit(0)

BASE = ".ai/modules/homepage/kod"
UPDATE_TILES = ("http://hoststats:8080/api/updates/systemy", "http://hoststats:8080/api/updates/aplikacje")
VAR_RE = re.compile(r"\{\{\s*(HOMEPAGE_VAR_[A-Z0-9_]+)\s*\}\}")
APP_TABS = {"Media i pliki", "Smart home", "Finanse", "Dokumenty", "Zdrowie"}
LAN_RE = re.compile(r"^(?:(?:(?:https?|smb)://)?192\.168\.51\.\d{1,3}|https://lab\.home):\d{1,5}$")  # lab.home: HOM-1940
TS_RE = re.compile(r"^[a-z0-9-]+\.tail5ef6d5\.ts\.net(?::\d{1,5})?$")
HOME_RE = re.compile(r"^https?://(?:192\.168\.51\.\d{1,3}|[a-z0-9-]+\.tail5ef6d5\.ts\.net)(?::\d+)?(?:/|$)")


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


def address_errors(layout, services):
    """Adresy pod kafelkami aplikacji (HOM-292): pola `lan` i `tailscale`, które custom.js pokazuje pod opisem."""
    errs = []
    for group in services or []:
        for gname, entries in group.items():
            tab = (layout.get(gname) or {}).get("tab")
            for entry in entries if isinstance(entries, list) else []:
                for name, body in entry.items():
                    if not isinstance(body, dict):
                        continue
                    href = str(body.get("href", ""))
                    lan, ts = body.get("lan"), body.get("tailscale")
                    links = (href, str(body.get("siteMonitor", "")))
                    if tab in APP_TABS and any(HOME_RE.match(u) for u in links) and (not lan or not ts):
                        errs.append(f"kafelek „{name}” (strona {tab}) nie ma `lan` albo `tailscale`: "
                                    "dopisz adres w domu (IP:port) i adres Tailscale")
                    if lan is None and ts is None:
                        continue
                    lan, ts = str(lan or ""), str(ts or "")
                    if not (lan == "brak" or LAN_RE.match(lan)):
                        errs.append(f"kafelek „{name}”: `lan: {lan}` — oczekiwane 192.168.51.x:port albo „brak”")
                    if not (ts == "trasa" or TS_RE.match(ts)):
                        errs.append(f"kafelek „{name}”: `tailscale: {ts}` — oczekiwane <nazwa>.tail5ef6d5.ts.net albo „trasa”")
                    if lan == "brak" and ts == "trasa":
                        errs.append(f"kafelek „{name}”: „brak” i „trasa” razem to brak jakiegokolwiek adresu")
                    u = urlsplit(href)
                    if LAN_RE.match(lan) and u.hostname and (u.hostname.startswith("192.168.51.") or (u.hostname == "lab.home" and "lab.home" in lan)):
                        want = f"{u.hostname}:{u.port or (443 if u.scheme == 'https' else 80)}"
                        if re.sub(r"^[a-z]+://", "", lan) != want:
                            errs.append(f"kafelek „{name}”: `lan: {lan}` nie zgadza się z href ({want})")
                    if TS_RE.match(ts) and (u.hostname or "").endswith(".ts.net") and ts != u.netloc:
                        errs.append(f"kafelek „{name}”: `tailscale: {ts}` nie zgadza się z href ({u.netloc})")
    return errs


PROBE_KEYS = ("siteMonitor", "widget", "widgets", "ping", "proxmoxVMID")
# Kafelki z adresem bez sondy stanu (HOM-465, karta OKF `homepage`): tylko dokumentacja albo link zewnętrzny.
PROBE_EXEMPT_NAMES = {
    "Hasła do PDF-ów",   # strona z hasłami, bez usługi do sondowania
    "Dysk sieciowy",     # CT 106 celowo wyłączony do HOM-281; po HOM-281 przywrócić ping
}
PROBE_EXEMPT_GROUPS = {"Audyt homelaba"}  # strony audytu = dokumentacja


def probe_errors(services):
    """Kafelek z adresem (`lan` inny niż „brak” albo `tailscale`) musi mieć sondę stanu (HOM-465)."""
    errs = []
    for group in services or []:
        for gname, entries in group.items():
            if gname in PROBE_EXEMPT_GROUPS:
                continue
            for entry in entries if isinstance(entries, list) else []:
                for name, body in entry.items():
                    if not isinstance(body, dict) or name in PROBE_EXEMPT_NAMES:
                        continue
                    lan, ts = body.get("lan"), body.get("tailscale")
                    if (lan and lan != "brak") or ts:
                        if not any(k in body for k in PROBE_KEYS):
                            errs.append(f"kafelek „{name}” ma adres (`lan`/`tailscale`), ale nie ma sondy stanu: "
                                        "dodaj siteMonitor, widget, ping albo proxmoxVMID (albo wyjątek w PROBE_EXEMPT_*)")
    return errs


AWAY_GROUP = "Poza domem (Tailscale)"


def bookmark_errors(services, bookmarks):
    """Zakładki „Poza domem” (HOM-445): każdy adres `tailscale: <nazwa>.ts.net` z kafelków ma zakładkę
    https://<ten adres> w grupie AWAY_GROUP w bookmarks.yaml."""
    want = {}
    for node in walk(services or []):
        if isinstance(node, dict):
            for name, body in node.items():
                ts = str(body.get("tailscale", "")) if isinstance(body, dict) else ""
                if TS_RE.match(ts):
                    want.setdefault(ts, name)
    have = set()
    for group in bookmarks or []:
        for entry in (group.get(AWAY_GROUP) or []) if isinstance(group, dict) else []:
            for body in entry.values() if isinstance(entry, dict) else []:
                for item in body if isinstance(body, list) else []:
                    u = urlsplit(str((item or {}).get("href", "")))
                    if u.scheme == "https":
                        have.add(u.netloc)
    return [f"brak zakładki https://{ts} (kafelek „{name}”) w grupie „{AWAY_GROUP}”"
            for ts, name in sorted(want.items()) if ts not in have]


def check_addresses(errors):
    try:
        load = lambda name: yaml.safe_load(open(f"{BASE}/config/{name}", encoding="utf-8").read()) or {}
        layout, services = load("settings.yaml").get("layout") or {}, load("services.yaml")
        bookmarks = load("bookmarks.yaml")
    except (OSError, yaml.YAMLError, AttributeError, TypeError):
        return  # błąd składni jest zgłaszany osobno
    errors += [f"{BASE}/config/services.yaml: {e}" for e in address_errors(layout, services)]
    errors += [f"{BASE}/config/bookmarks.yaml: {e}" for e in bookmark_errors(services, bookmarks)]
    errors += [f"{BASE}/config/services.yaml: {e}" for e in probe_errors(services)]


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
    check_addresses(errors)

    if errors:
        print("Homepage — błędy:")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)
    print(f"Homepage OK: YAML poprawny, {len(used)} zmiennych HOMEPAGE_VAR_* opisanych w .env.example, aktualizacje w kafelkach zbiorczych, CT w LXC_TILES, nazwy kafelków bez powtórek, każda grupa ma zakładkę, aplikacje mają adresy, adresy Tailscale mają zakładki, kafelki z adresem mają sondę stanu.")


if __name__ == "__main__":
    main()
