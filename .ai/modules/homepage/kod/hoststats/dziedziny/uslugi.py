"""Stan aplikacji: finanse, zdrowie, panel „Dom”, dokumenty.

Finanse (HOM-1993): poziom i ostrzeżenia z wierszy opublikowanych przez moduł firefly, bez kwot.

Zdrowie (HOM-278): ostatnie pobranie z Garmina, Withings i Tanity; GET /api/zdrowie.

Modules (HOM-1992): the state each module publishes, checked in CT 101; GET /api/moduly.

Panel „Dom” (HOM-245): jedna linia stanu aplikacji rodziny z sond Gatusa; GET /api/dom.

Dokumenty (HOM-163, HOM-1994): liczby terminów opublikowane przez moduł paperless; GET /api/terminy/ha.
"""
import datetime
import json
import os
import time

from .wspolne import LOCK, STAN, _get, duration, level, plural, when


# --- zdrowie: ostatnie pobranie z Garmina, Withings i Tanity (HOM-278) -------------------
# Kontener zbieracz (stos zdrowie, CT 101) zapisuje /mnt/crucial/zdrowie/stan/stan.json: tylko
# czasy prób, błędy i liczbę nowych plików, nigdy wartości zdrowotnych. Wynik: GET /api/zdrowie.

HEALTH_DIR = os.environ.get("HOSTSTATS_ZDROWIE", "/zdrowie-stan")
HEALTH_STALE = 50 * 3600     # s — pobieranie raz dziennie; dwie doby bez sukcesu = źródło nie działa
HEALTH_NAMES = {"garmin": "Garmin", "withings": "Withings", "tanita": "Tanita"}


def _health_json():
    try:
        with open(os.path.join(HEALTH_DIR, "stan.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def health_line(name, e, now):
    """(text, level): 0 ok, 1 waiting for the owner, 2 error."""
    ok = e.get("ostatni_sukces")
    err = e.get("blad")
    if not e:
        return f"{name}: ⚪ jeszcze nie pobierano", 1
    if err and str(err).startswith("czeka na konfigurację") and not ok:
        return f"{name}: ⚪ czeka na konfigurację", 1
    if err or not ok or now - ok > HEALTH_STALE:
        last = f" · ostatnio OK {when(ok)}" if ok else ""
        why = str(err)[:100] if err else "brak udanego pobrania"
        return f"{name}: ❌ {why}{last}", 2
    return f"{name}: ✅ {when(ok)}", 0


def health_render(now=None):
    now = time.time() if now is None else now
    s = _health_json()
    if not s or not s.get("ts"):
        return {"stan": "⚪ zbieracz zdrowia nie wdrożony (README modułu zdrowie)", "zrodla": "—", "wykresy": "—"}
    srcs = s.get("zrodla") or {}
    lines = [health_line(HEALTH_NAMES[k], srcs.get(k) or {}, now) for k in HEALTH_NAMES]
    bad = sum(1 for _, lvl in lines if lvl == 2)
    waiting = sum(1 for _, lvl in lines if lvl == 1)
    if bad:
        stan = f"❌ {bad} {plural(bad, 'źródło', 'źródła', 'źródeł')} z błędem"
    elif waiting:
        stan = f"⚪ {waiting} {plural(waiting, 'źródło czeka', 'źródła czekają', 'źródeł czeka')} na konfigurację"
    else:
        stan = "✅ wszystkie źródła pobrane"
    w = s.get("wykresy") or {}
    if w.get("blad"):
        wykresy = f"❌ {str(w['blad'])[:100]}"
    elif w.get("ts"):
        wykresy = f"✅ odświeżone {when(w['ts'])}"
    else:
        wykresy = "—"
    return {"stan": stan, "zrodla": " · ".join(t for t, _ in lines), "wykresy": wykresy}


# --- published state of modules (HOM-1992) ----------------------------------------------
# The reader in CT 101 checks the files and gives title, status, age and rows; this code knows no
# module by name. A new module needs no change here. Result: GET /api/moduly.

MODULES_COPY_MAX = 10 * 60   # s, an older copy says nothing about now (the limit smoke uses)
STALE_MARK = "⏳ "           # custom.js greys the rows that start with it


def modules_render(now=None):
    now = time.time() if now is None else now
    with LOCK:
        ts, modules = STAN["ts"], STAN["modules"]
    if not ts or not isinstance(modules, list):
        return {"pozycje": [{"nazwa": "Moduły", "stan": "⚪ brak danych z CT 101"}]}
    copy_age = max(int(now - ts), 0)
    old_copy = copy_age > MODULES_COPY_MAX
    rows = []
    if old_copy:
        rows.append({"nazwa": "Odczyt z CT 101", "stan": f"❌ ostatni {duration(copy_age)} temu"})
    for m in modules:
        age = "wiek danych nieznany" if m["age"] is None else f"dane sprzed {duration(m['age'] + copy_age)}"
        status = m["status"]
        if status == "ok" and old_copy:
            status = "stale"
        if status in ("ok", "stale"):
            text = f"{'✅' if status == 'ok' else '⚠️'} {age}"
        else:
            text = f"❌ {m['reason']}" + ("" if m["age"] is None else f" · {age}")
        mark = STALE_MARK if status == "stale" else ""
        rows.append({"nazwa": m["title"], "stan": text, **({"link": m["link"]} if m["link"] else {})})
        rows += [{"nazwa": f"{mark}{m['title']} · {name}", "stan": value} for name, value in m["rows"]]
    return {"pozycje": rows or [{"nazwa": "Moduły", "stan": "⚪ żaden moduł nie publikuje stanu"}]}


def module_line(title, now=None):
    """The status line of one module on that tile, for /api/summary. No line is never green."""
    return next((r["stan"] for r in modules_render(now)["pozycje"] if r["nazwa"] == title),
                "⚠️ brak stanu modułu")


# --- panel „Dom” dla rodziny (HOM-245) ----------------------------------------------
# Jedna linia „wszystko działa / coś nie działa” dla drugiego panelu Homepage (.ai/modules/homepage/kod/dom).
# Źródło: ostatni wynik sond Gatusa (ten sam stos, sieć compose), tylko aplikacje z panelu „Dom”;
# bez hostów, agentów, kopii i aktualizacji. Wynik: GET /api/dom.

GATUS_URL = os.environ.get("HOSTSTATS_GATUS_URL", "http://gatus:8080")
# Nazwa sondy w gatus/config.yaml → nazwa aplikacji na panelu „Dom”.
DOM_APPS = {
    "Immich": "Zdjęcia",
    "Jellyfin": "Filmy",
    "Navidrome": "Muzyka",
    "FileBrowser Quantum": "Wgrywanie",
    "Home Assistant": "Dom",
    "Rozliczenia (Spliit)": "Rozliczenia",
    "Firefly III": "Finanse",
    "Paperless-ngx": "Dokumenty",
    "Logowanie (Pocket ID)": "Logowanie",
}


def dom_render(statuses=None):
    """Linia stanu panelu „Dom”: 🟢 wszystko działa, 🔴 lista niedziałających, ⚪ brak danych."""
    if statuses is None:
        try:
            statuses = _get(f"{GATUS_URL}/api/v1/endpoints/statuses", {})
        except (OSError, ValueError):
            return {"stan": "⚪ Brak danych o stanie aplikacji"}
    seen, down = 0, []
    for ep in statuses if isinstance(statuses, list) else []:
        label = DOM_APPS.get(ep.get("name")) if isinstance(ep, dict) else None
        results = (ep.get("results") or []) if label else []
        if not results:
            continue
        seen += 1
        if not results[-1].get("success"):
            down.append(label)
    if not seen:
        return {"stan": "⚪ Brak danych o stanie aplikacji"}
    if down:
        return {"stan": "🔴 Nie działa: " + ", ".join(sorted(set(down)))}
    return {"stan": "🟢 Wszystko działa"}


# --- dokumenty: deadlines from Paperless (HOM-163, HOM-1994) -----------------------------
# The paperless module publishes only counts and the nearest date; titles, amounts and actions stay
# in Paperless. The rows also show on the generic tile („Stan modułów”). GET /api/terminy/ha.

PAPERLESS_URL = "http://192.168.51.12:8000"
TERM_MODULE = "Dokumenty"    # tile title published by the module (module.yaml, `tile`)


def term_state(now):
    """The published deadline numbers, or None without them: {"late", "soon", "nearest" (date or
    None), "current" (fresh), "write_ok"}. The row labels are those of terminy.py summary()."""
    with LOCK:
        ts, modules = STAN["ts"], STAN["modules"]
    m = next((m for m in modules or [] if m["title"] == TERM_MODULE), None)
    if not ts or not m or m["status"] not in ("ok", "stale"):
        return None
    try:
        rows = dict(m["rows"])
        nearest = rows["Najbliższy termin"]
        return {"late": int(rows["Po terminie"]), "soon": int(rows["W 30 dni"]),
                "nearest": None if nearest == "brak" else datetime.date.fromisoformat(nearest),
                "current": m["status"] == "ok" and now - ts <= MODULES_COPY_MAX, "write_ok": rows["Zapis"] == "OK"}
    except (KeyError, TypeError, ValueError):
        return None


def term_line(now):
    """The deadlines line of /api/summary."""
    s = term_state(now)
    if not s:
        line = module_line(TERM_MODULE, now)
        return line if level(line) else "⚠️ brak liczb o terminach"   # a fresh file without the rows is not green
    if not s["current"]:
        return module_line(TERM_MODULE, now)
    soon = f"{s['soon']} {plural(s['soon'], 'termin', 'terminy', 'terminów')} w 30 dni"
    if s["late"]:
        return f"⚠️ {s['late']} po terminie · {soon}"
    if not s["write_ok"]:
        return "⚠️ błąd zapisu terminów w Paperless"
    return f"📅 {soon}" if s["soon"] else "✅ brak terminów w 30 dni"


def term_ha(now=None):
    """Numbers for Home Assistant REST sensors (HOM-164): GET /api/terminy/ha.
    Counts are null without published numbers, so HA shows „nieznany” instead of 0; `aktualne` is
    false when they are old or a write failed. The two texts name no document (HOM-1994)."""
    now = time.time() if now is None else now
    s = term_state(now)
    out = {"aktualne": False, "n_po_terminie": None, "n_30_dni": None, "najblizszy_termin": None,
           "najblizszy_opis": None, "po_terminie_opis": None}
    if not s:
        return out
    late, nearest = s["late"], s["nearest"]
    out.update(aktualne=s["current"] and s["write_ok"], n_po_terminie=late, n_30_dni=s["soon"],
               najblizszy_termin=nearest.isoformat() if nearest else None,
               najblizszy_opis=f"{nearest:%d.%m} termin z dokumentu" if nearest else None,
               po_terminie_opis=f"{late} {plural(late, 'dokument', 'dokumenty', 'dokumentów')} po terminie"
               if late else None)
    return out


# --- finanse: published state of the Firefly stack (HOM-1993) -------------------------------
# The firefly module publishes rows without amounts and marks a bad one with ⚠️ or ❌ itself. They
# show on the generic tile („Stan modułów”); here only the menu level and „Do zrobienia dla mnie”.

FIN_MODULE = "Finanse"       # tile title published by the module (module.yaml, `tile`)


def fin_state(now):
    """({row name: text} without the rows of an old copy or a dead file, link of the module)."""
    with LOCK:
        ts, modules = STAN["ts"], STAN["modules"]
    m = next((m for m in modules or [] if m["title"] == FIN_MODULE), None)
    if not ts or not m or m["status"] != "ok" or now - ts > MODULES_COPY_MAX:
        return {}, (m or {}).get("link", "")
    return dict(m["rows"]), m["link"]


def fin_level(now):
    """Level of page Finanse: the file itself and every row in it."""
    return max(level(text) for text in (module_line(FIN_MODULE, now), *fin_state(now)[0].values()))
