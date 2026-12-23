"""Stan aplikacji: poczta, finanse, zdrowie, panel „Dom”, dokumenty.

Poczta (HOM-123, HOM-135): stan synchronizacji kont i odsiewu; GET /api/poczta.

Finanse (HOM-150): pobieranie z banków i zgody banków; GET /api/finanse.
Salda kont z Firefly III per bank i konto (HOM-539): GET /api/finanse/salda.

Zdrowie (HOM-278): ostatnie pobranie z Garmina, Withings i Tanity; GET /api/zdrowie.

Modules (HOM-1992): the state each module publishes, checked in CT 101; GET /api/moduly.

Panel „Dom” (HOM-245): jedna linia stanu aplikacji rodziny z sond Gatusa; GET /api/dom.

Dokumenty (HOM-163, HOM-242, HOM-331): terminy z Paperless i automat paragonów;
GET /api/terminy, /api/terminy/wiersze, /api/terminy/ha, /api/paragony.

Spliit (HOM-541): grupy, udziały i saldo z pliku stanu kontenera paragony; GET /api/spliit.

Kredyty i pożyczki (HOM-540): zobowiązania z Firefly (kontener dokumenty, stan/kredyty.json);
GET /api/finanse/kredyty (kafelki z custom.js), /api/finanse/kredyty/razem (kafelek „Zobowiązania”).
"""
import datetime
import json
import os
import re
import time

from .wspolne import LOCK, LOGO, STAN, _get, _short, duration, plural, when


# --- poczta (HOM-123) ------------------------------------------------------------
# Kontener poczta (/opt/poczta) zapisuje stan każdego konta w /opt/poczta/stan/<konto>.json
# i co minutę zyje.json; katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/poczta.
# Pole „odsiew”: stan odsiewu poczty (HOM-135), osobno od stanu kont.

MAIL_DIR = os.environ.get("HOSTSTATS_POCZTA", "/poczta-stan")
MAIL_ACCOUNTS = ("wp", "gmail", "gmail2", "gmail3", "outlook", "hotmail")
MAIL_ALIVE = 10 * 60      # s — starsze bicie serca: kontener nie działa
MAIL_STALE = 2 * 3600     # s — tyle bez udanej synchronizacji (poza pierwszą, długą) to ostrzeżenie


def _mail_json(name):
    try:
        with open(os.path.join(MAIL_DIR, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def mail_line(s, now):
    """One tile line for an account: (text, level) where level 0 ok, 1 warning, 2 error."""
    if not s:
        return "⚪ brak stanu (konto jeszcze nie sprawdzone)", 1
    n = s.get("wiadomosci")
    msgs = f"{n:,}".replace(",", " ") + " wiad." if isinstance(n, int) else "? wiad."
    last_ok = s.get("ostatni_sukces")
    ok_txt = f"ostatnio OK {when(last_ok)}" if last_ok else "jeszcze bez udanej synchronizacji"
    wynik = s.get("wynik")
    if wynik == "nieuzywane":  # extra account without an address (HOM-139)
        return "— nieużywane (brak adresu)", 0
    if wynik == "brak-sekretu":
        return "⚪ czeka na hasło lub logowanie (README modułu poczta)", 1
    if wynik == "blad":
        return f"❌ {s.get('blad', 'błąd')[:160]} · {ok_txt}", 2
    start = s.get("start") or s.get("ostatnia_proba") or now
    if wynik == "w-toku" and not last_ok:
        return f"🔄 pierwsza synchronizacja od {when(start)} · {msgs}", 0
    if wynik == "w-toku" and now - start > MAIL_STALE:
        return f"⚠️ synchronizacja trwa od {when(start)} · {msgs} · {ok_txt}", 1
    if last_ok and now - last_ok > MAIL_STALE and wynik != "w-toku":
        return f"⚠️ {msgs} · {ok_txt}", 1
    return f"✅ {msgs} · {ok_txt}", 0


def mail_render(now=None):
    now = time.time() if now is None else now
    out, levels = {}, []
    for konto in MAIL_ACCOUNTS:
        out[konto], lvl = mail_line(_mail_json(f"{konto}.json"), now)
        levels.append(lvl)
    alive = _mail_json("zyje.json") or {}
    if not alive.get("ts") or now - alive["ts"] > MAIL_ALIVE:
        out["stan"] = "❌ kontener poczta nie działa" + (f" (ostatnio {when(alive['ts'])})" if alive.get("ts") else "")
    elif max(levels) == 2:
        bad = levels.count(2)
        out["stan"] = f"❌ {bad} {plural(bad, 'konto', 'konta', 'kont')} z błędem"
    elif max(levels) == 1:
        out["stan"] = "⚠️ " + ", ".join(k for k, l in zip(MAIL_ACCOUNTS, levels) if l == 1) + ": sprawdź"
    else:
        out["stan"] = "✅ wszystkie konta zsynchronizowane"
    out["odsiew"] = triage_line(_mail_json("odsiew.json"), now)
    return out


# Odsiew (HOM-135): usługa `odsiew` zapisuje /opt/poczta/stan/odsiew.json po każdym przebiegu.
TRIAGE_LABELS = (("do-zrobienia", "do zrobienia"), ("wazne", "ważne"), ("podejrzane", "podejrzane"),
                 ("ludzie", "od ludzi"), ("rachunki", "rachunki"), ("urzedy", "urzędy"), ("podroze", "podróże"),
                 ("okazja", "okazje"), ("niepewne", "niepewne"), ("alert", "alerty kont"),
                 ("praca", "oferty pracy"), ("informacja", "informacje"),
                 ("paragon", "paragony"), ("szum", "szum"), ("bez-oceny", "bez oceny"))


def triage_line(s, now):
    """Tile line for the mail triage: state, today's counts, last report."""
    if not s or not s.get("ts"):
        return "⚪ nie wdrożony (README modułu poczta)"
    if now - s["ts"] > max(3 * s.get("co_ile", 600), MAIL_ALIVE):
        return f"❌ usługa odsiew nie działa (ostatnio {when(s['ts'])})"
    blad = s.get("blad")
    if blad == "brak-klucza":
        return "⚪ czeka na klucz Jev (README modułu poczta)"
    dzis = s.get("dzis") or {}
    counts = ", ".join(f"{dzis[k]} {name}" for k, name in TRIAGE_LABELS if dzis.get(k)) or "brak nowej poczty"
    rap = s.get("raport") or {}
    if rap.get("wyslany"):
        rap_txt = f" · raport wysłany {when(rap['ts'])}" if rap.get("ts") else " · raport wysłany"
    elif rap.get("blad") == "brak-webhooka":
        rap_txt = " · raport tylko w pliku (brak webhooka)"
    elif rap.get("blad"):
        rap_txt = f" · raport nie wysłany: {rap['blad'][:60]}"
    else:
        rap_txt = ""
    if blad == "limit-dzienny":
        return f"⚠️ limit dzienny Jev ({s.get('limit', '?')}) · dziś: {counts}{rap_txt}"
    if blad:
        return f"❌ {blad[:120]} · dziś: {counts}{rap_txt}"
    icon = "⚠️" if rap.get("blad") and rap.get("blad") != "brak-webhooka" else "🧪"
    return f"{icon} tryb próbny · dziś: {counts}{rap_txt}"


# --- finanse: pobieranie z banków (HOM-150) -----------------------------------------
# Kontener bank-sync (/opt/firefly) zapisuje /opt/firefly/stan/eb-sync.json po każdym dziennym
# pobraniu z Enable Banking; katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/finanse.

FIN_DIR = os.environ.get("HOSTSTATS_FINANSE", "/finanse-stan")
FIN_STALE = 26 * 3600        # s — pobieranie jest raz dziennie; starszy stan: usługa nie działa
FIN_CONSENT_WARN = 14        # dni przed końcem zgody banku: ostrzeżenie


def _fin_json():
    try:
        with open(os.path.join(FIN_DIR, "eb-sync.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def fin_consent_days(s, now):
    """Days until the bank consent ends, or None when unknown."""
    try:
        end = datetime.date.fromisoformat(s.get("zgoda_do") or "")
    except ValueError:
        return None
    return (end - datetime.date.fromtimestamp(now)).days


def fin_bank_line(s, now):
    """One line per bank: (text, level) where level 0 ok, 1 warning, 2 error."""
    name = s.get("nazwa", "?")
    days = fin_consent_days(s, now)
    if s.get("zgoda_wygasla") or (days is not None and days < 0):
        return f"{name}: ❌ zgoda banku wygasła — połącz ponownie w Importerze", 2
    last_ok = s.get("ostatni_sukces")
    if s.get("wynik") != "ok":
        ok_txt = f" · ostatnio OK {when(last_ok)}" if last_ok else ""
        return f"{name}: ❌ {str(s.get('blad', 'błąd'))[:140]}{ok_txt}", 2
    n = s.get("nowe", 0)
    txt = f"{name}: ✅ {n} {plural(n, 'nowa', 'nowe', 'nowych')}"
    if days is not None and days <= FIN_CONSENT_WARN:
        return f"{name}: ⚠️ zgoda banku wygasa za {days} {plural(days, 'dzień', 'dni', 'dni')} · {n} {plural(n, 'nowa', 'nowe', 'nowych')}", 1
    return txt, 0


def fin_balance(salda, key):
    """Balance check of one bank by bank-sync (HOM-605): (text, level). Difference = Firefly minus bank."""
    salda = salda if isinstance(salda, dict) else {}
    if salda.get("blad"):  # setup error: no verdict on the balance; fin_render shows one ⚠️ line for it
        return f"❔ nie sprawdzono: {str(salda['blad'])[:80]}", 0
    b = salda.get(key)
    if not isinstance(b, dict):
        return "—", 0
    if b.get("blad"):
        return "❔ " + ("limit zapytań banku, jutro ponownie" if "429" in str(b["blad"]) else str(b["blad"])[:60]), 0
    diffs = []
    for r in b.get("rozne") or []:
        try:
            gr = round(float(r.get("roznica")) * 100)
        except (TypeError, ValueError):
            continue
        cur = str(r.get("waluta") or "PLN")
        name = re.sub(r"\D", "", str(r.get("koncowka") or ""))[-4:]
        who = f"…{name}" if name else _mask_numbers(str(r.get("konto") or "konto"))[:40]
        more = "więcej" if gr > 0 else "mniej"
        diffs.append(f"{who}: w Firefly o {kwota(abs(gr), 'zł' if cur == 'PLN' else cur)} {more} niż w banku")
    if diffs:
        return "⚠️ " + " · ".join(diffs), 1
    if b.get("zgodne"):
        return "✅ zgodne z bankiem", 0
    return "— bank nie podaje salda", 0


def fin_render(now=None):
    now = time.time() if now is None else now
    s = _fin_json()
    if not s or not s.get("ts"):
        return {"stan": "⚪ pobieranie z banków nie wdrożone (README modułu firefly)", "banki": "—", "zgody": "—"}
    banks = s.get("banki") or {}
    lines = []
    for key, b in sorted(banks.items()):
        text, lvl = fin_bank_line(b, now)
        if lvl == 0 and fin_balance(s.get("salda"), key)[1]:
            text, lvl = f"{b.get('nazwa', key)}: ⚠️ saldo różni się od banku", 1
        lines.append((text, lvl))
    if isinstance(s.get("salda"), dict) and s["salda"].get("blad"):
        lines.append((fin_balance(s["salda"], "")[0].replace("❔", "⚠️ salda", 1), 1))
    unsure = len((s.get("duplikaty") or {}).get("niepewne") or [])
    if unsure:
        lines.append((f"⚠️ {unsure} {plural(unsure, 'kopia', 'kopie', 'kopii')} historii do sprawdzenia", 1))
    worst = max((lvl for _, lvl in lines), default=0)
    bad = sum(1 for _, lvl in lines if lvl == 2)
    if now - s["ts"] > FIN_STALE:
        stan = f"❌ pobieranie nie działa (ostatnio {when(s['ts'])})"
    elif not banks:
        stan = "⚪ brak podłączonych banków"
    elif worst == 2:
        stan = f"❌ {bad} {plural(bad, 'bank', 'banki', 'banków')} z błędem · {when(s['ts'])}"
    elif worst == 1:
        stan = f"⚠️ pobrane {when(s['ts'])} · " + ("zgoda banku do odnowienia" if any(
            "zgoda" in t for t, lvl in lines if lvl == 1) else "dane do sprawdzenia")
    else:
        stan = f"✅ pobrane {when(s['ts'])}"
    ends = sorted(b["zgoda_do"] for b in banks.values() if fin_consent_days(b, now) is not None)
    zgody = "—"
    if ends:
        first = datetime.date.fromisoformat(ends[0])
        zgody = f"najbliższa wygasa {first:%d.%m.%Y}"
    return {"stan": stan, "banki": " · ".join(t for t, _ in lines) or "—", "zgody": zgody}


def fin_reason(b):
    """Short reason for a bank tile; the full error stays in `blad` (tooltip)."""
    err = str(b.get("blad") or "błąd")
    low = err.lower()
    if b.get("zgoda_wygasla"):
        return "wygasła zgoda banku"
    if "429" in err or "ogranicza liczbę pobrań" in low:
        return "limit pobrań banku na dobę"
    if "secret" in low:
        return "brak klucza importera"
    first = err.split(" | ")[0]
    return first if len(first) <= 60 else first[:57] + "…"


def _mask_run(text):
    """8+ digits (spaces allowed) → "…" + last 4, as bank-sync `mask_digits`; shorter stays."""
    digits = re.sub(r"\D", "", text)
    return "…" + digits[-4:] if len(digits) >= 8 else text


LONG_NUMBER = re.compile(r"\d[\d ]{6,}\d")


def _mask_numbers(text):
    """Every run of 8+ digits in free text (statement subject, Firefly note) → „…1234” (HOM-565)."""
    return LONG_NUMBER.sub(lambda m: _mask_run(m.group(0)), text)


def fin_accounts(rows):
    """Linked accounts of one bank for tile „Enable Banking” (HOM-538): Firefly account name and
    at most the last 4 digits; bank-sync writes only these, this is a second guard."""
    out = []
    for r in rows or []:
        name = re.sub(r"\d[\d ]{6,}\d", lambda m: _mask_run(m.group(0)), str(r.get("konto") or "?"))[:80]
        tail = re.sub(r"\D", "", str(r.get("koncowka") or ""))[-4:]
        out.append(f"{name} · …{tail}" if tail and not name.endswith("…" + tail) else name)
    return out


def fin_banks(now=None):
    """Per-bank tiles on page Finanse (HOM-537): one row per bank file in bank-sync, so a newly
    connected bank shows up by itself. `id` = state key = logo file /logo/<id>.svg."""
    now = time.time() if now is None else now
    s = _fin_json()
    if not s or not s.get("ts"):
        return {"banki": []}
    out = []
    accounts = s.get("konta") or {}
    for key, b in sorted((s.get("banki") or {}).items()):
        ts = b.get("ts") or s["ts"]
        days = fin_consent_days(b, now)
        n = int(b.get("nowe") or 0)
        row = {"id": key, "nazwa": b.get("nazwa") or key, "nowe": n,
               "nowe_txt": f"{n} {plural(n, 'nowa transakcja', 'nowe transakcje', 'nowych transakcji')}",
               "pobrano": time.strftime("%d.%m %H:%M", time.localtime(ts)), "zgoda_do": None, "zgoda": "",
               "zgoda_poziom": 0, "poziom": 0, "stan": "✅", "powod": "", "blad": "",
               "konta": fin_accounts(accounts.get(key))}
        row["saldo"], row["saldo_poziom"] = fin_balance(s.get("salda"), key)
        if days is not None:
            end = datetime.date.fromisoformat(b["zgoda_do"])
            row["zgoda_do"] = f"{end:%d.%m.%Y}"
            if b.get("zgoda_wygasla") or days < 0:
                row["zgoda"], row["zgoda_poziom"] = f"❌ wygasła {end:%d.%m.%Y}", 2
            elif days <= FIN_CONSENT_WARN:
                row["zgoda"], row["zgoda_poziom"] = (
                    f"⚠️ do {end:%d.%m.%Y} (za {days} {plural(days, 'dzień', 'dni', 'dni')})", 1)
            else:
                row["zgoda"] = f"do {end:%d.%m.%Y}"
        elif b.get("zgoda_wygasla"):
            row["zgoda"], row["zgoda_poziom"] = "❌ wygasła", 2
        if row["zgoda_poziom"] == 2:
            row.update(poziom=2, stan="❌", powod="wygasła zgoda banku — połącz ponownie")
        elif b.get("wynik") != "ok":
            last = b.get("ostatni_sukces")
            row.update(poziom=2, stan="❌", powod=fin_reason(b), blad=str(b.get("blad") or "")[:400],
                       ostatnio_ok=time.strftime("%d.%m %H:%M", time.localtime(last)) if last else None)
        elif now - ts > FIN_STALE:
            row.update(poziom=2, stan="❌", powod="brak dziennego pobrania")
        elif row["zgoda_poziom"] == 1:
            row.update(poziom=1, stan="⚠️", powod="zgoda banku do odnowienia")
        elif row["saldo_poziom"] == 1:
            row.update(poziom=1, stan="⚠️", powod="saldo różni się od banku")
        saved = [z for z in s.get("zgody") or [] if z.get("bank") == key and z.get("co") in ("nowy", "odnowiony")]
        if saved and row["zgoda"]:
            row["zgoda"] += f" · zapisana sama {time.strftime('%d.%m', time.localtime(saved[-1].get('ts') or ts))}"
        out.append(row)
    return {"banki": out}


# --- finanse: kredyty i pożyczki (HOM-540) --------------------------------------------
# Kontener dokumenty (/opt/firefly) co 30 min zapisuje stan/kredyty.json: aktywne zobowiązania
# z Firefly (kwota do spłaty, rata i koniec z subskrypcji, dokumenty umowy na transakcji salda
# początkowego). Kafelki wstawia custom.js na stronie „Kredyty i pożyczki”.

LOANS_STALE = 3 * 3600       # s — zapis co 30 min; starszy stan: kontener dokumenty nie działa


def _loans_json():
    try:
        with open(os.path.join(FIN_DIR, "kredyty.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def zl(value):
    """Złote (float) → „1 234,50 zł”."""
    try:
        return kwota(round(float(value) * 100))
    except (TypeError, ValueError):
        return "—"


def loan_row(r):
    n = r.get("raty")
    rata, od = r.get("rata"), r.get("rata_od")
    rata_txt = "—"
    if rata:
        rata_txt = f"{zl(od)}–{zl(rata)}" if od and abs(rata - od) >= 1 else zl(rata)
    if n:
        raty_txt = f"{n} {plural(n, 'rata', 'raty', 'rat')}" + (f" · ostatnia {r['koniec']}" if r.get("koniec") else "")
    elif rata:
        raty_txt = "bez daty końca w Firefly"
    else:
        raty_txt = "brak subskrypcji w Firefly"
    docs = [x for x in r.get("umowa") or [] if isinstance(x, dict) and x.get("link")]
    return {"id": str(r.get("id") or ""), "bank": re.sub(r"[^a-z0-9-]", "", str(r.get("bank") or "bank"))[:40] or "bank",
            "bank_nazwa": str(r.get("bank_nazwa") or "")[:40], "nazwa": str(r.get("nazwa") or "?")[:80],
            "numer": str(r.get("numer") or "")[:60], "zostalo": zl(r.get("zostalo")), "raty": n,
            "raty_txt": raty_txt, "rata_txt": rata_txt, "umowa": bool(docs),
            "umowa_txt": (f"✅ {len(docs)} {plural(len(docs), 'dokument', 'dokumenty', 'dokumentów')} w Paperless"
                          if docs else "⚠️ brak umowy w Paperless"),
            "dokumenty": [{"tytul": str(x.get("tytul") or f"dokument {x.get('id')}")[:120], "link": x["link"]} for x in docs],
            "link": str(r.get("link") or ""), "subskrypcja": r.get("subskrypcja"), **loan_extra(r)}


# --- HOM-565: harmonogram rat, ostatni wyciąg, szczegóły umowy -------------------------------
# Najważniejsze dane z umów (HOM-565), klucz = id zobowiązania w Firefly III: pozycje [etykieta, wartość, link].
# W kodzie, nie w osobnym pliku: manifest pve-op homepage jest pełny (40 plików).
LOAN_CONTRACTS = {
    "2290": {
        "nazwa": "Alior – raty iPhone (BLP0079181919)",
        "zrodlo": [31, 136],
        "pozycje": [
            ["Umowa", "kredyt ratalny BLP0079181919 z 23.04.2026", "http://192.168.51.12:8000/documents/31/details"],
            ["Sprzedawca", "TERG S.A. (iPhone z akcesoriami), bez wpłaty własnej"],
            ["Kwota kredytu", "6394,88 zł"],
            ["Oprocentowanie", "0% stałe · RRSO 0%"],
            ["Koszt kredytu", "0,00 zł (prowizja 0 zł) · do zapłaty 6394,88 zł"],
            ["Raty", "50: 49 × 127,90 zł i ostatnia 127,78 zł · 24.08.2026 – 23.09.2030"],
            ["Termin z umowy", "23. dnia miesiąca (w dzień wolny następny roboczy); liczy się wpływ na rachunek kredytu"],
            ["Harmonogram banku", "z 24.04.2026", "http://192.168.51.12:8000/documents/136/details"],
            ["Rachunek do spłaty", "…6355 (pełny w umowie i w Alior Mobile)"],
            ["Wcześniejsza spłata", "w całości lub części, bez opłat; nadpłata skraca okres, rata bez zmian"],
            ["Po spłacie", "rozliczenie w 14 dni; niedopłata do 10 zł = kredyt spłacony"],
        ],
    },
    "2293": {
        "nazwa": "Ikano – raty IKEA (umowa 51753416)",
        "zrodlo": [417],
        "pozycje": [
            ["Umowa", "51753416, otwarta 15.09.2025 (zakupy IKEA)"],
            ["Kwota kredytu", "2454,49 zł"],
            ["Oprocentowanie", "0% · odsetki i opłaty 0 zł"],
            ["Raty", "20: 19 × 122,73 zł i ostatnia 122,62 zł · 05.11.2025 – 05.06.2027"],
            ["Termin z umowy", "5. dnia miesiąca; zlecenie z Erste płaci 1. dnia"],
            ["Harmonogram banku", "z 15.09.2025", "http://192.168.51.12:8000/documents/417/details"],
            ["Rachunek do spłaty", "…3416 (indywidualny, w harmonogramie)"],
            ["Ostatnia rata", "122,62 zł 01.06.2027 osobnym zleceniem z konta Alior"],
            ["Wcześniejsza spłata", "możliwa w każdej chwili; saldo do spłaty: formularz ikanobank.pl/saldo_kredytu", "https://ikanobank.pl/saldo_kredytu"],
        ],
    },
    "2296": {
        "nazwa": "Ikano – raty IKEA (umowa 52490042)",
        "zrodlo": [],
        "pozycje": [
            ["Umowa", "52490042 (zakupy IKEA); PDF umowy zaszyfrowany kodem z SMS-a, nie ma go w Paperlessie"],
            ["Kwota kredytu", "9595,94 zł"],
            ["Oprocentowanie", "0% · RRSO 0%"],
            ["Raty", "20: 19 × 479,80 zł i ostatnia 479,74 zł · 04.2026 – 11.2027"],
            ["Termin", "zlecenie z Erste płaci 1. dnia miesiąca"],
            ["Ostatnia rata", "479,74 zł 01.11.2027 (święto: Alior zapłaci 29.10.2027) osobnym zleceniem z konta Alior"],
            ["Wcześniejsza spłata", "możliwa w każdej chwili; saldo do spłaty: formularz ikanobank.pl/saldo_kredytu", "https://ikanobank.pl/saldo_kredytu"],
        ],
    },
    "2317": {
        "nazwa": "PKO BP – kredyt hipoteczny",
        "zrodlo": [169, 175],
        "pozycje": [
            ["Umowa", "podpisana w oddziale (czerwiec 2022); nie ma jej w poczcie ani w Paperlessie"],
            ["Rachunek kredytu", "…4330"],
            ["Oprocentowanie", "7,45%: stała stopa bazowa 6,40% + marża 1,05%, od 01.11.2024 na 5 lat"],
            ["Koniec stałej stopy", "10.2029: wtedy bank proponuje nową stałą stopę albo zmienną (wskaźnik referencyjny + marża 1,05%)"],
            ["Rata", "3509,77 zł (kapitał + odsetki), 15. dnia, z konta PKO; w dzień wolny następny roboczy"],
            ["Zasilenie", "zlecenie 3850 zł z konta Alior na PKO 7. dnia"],
            ["Ubezpieczenie spłaty", "ok. 135 zł 6. dnia z karty kredytowej PKO (składka maleje z zadłużeniem)"],
            ["Ubezpieczenie domu", "PKO Dom, odnawiane w czerwcu", "http://192.168.51.12:8000/documents/175/details"],
            ["Wakacje kredytowe", "2022–2024: część rat bez kapitału albo zawieszona"],
            ["Szacowany koniec", "ok. 2053 przy obecnej racie i stopie (brak daty w dokumentach)"],
            ["Nowy harmonogram", "PKO przysyła zawiadomienie w styczniu i lipcu oraz przy zmianie stopy"],
        ],
    },
}
LOAN_STATUS = {"oplacona": "✅ opłacona", "nastepna": "⏳ następna", "zalegla": "❌ zaległa", "planowana": "· planowana"}


def _contracts():
    return LOAN_CONTRACTS


def _day(iso):
    """'2026-12-01' → '01.12.2026'."""
    s = str(iso or "")
    return f"{s[8:10]}.{s[5:7]}.{s[:4]}" if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s[:10]) else "—"


def _http(url):
    return str(url) if re.match(r"https?://", str(url or "")) else ""


def loan_extra(r):
    """Tile extras of one loan: next instalment, paid share, statement, schedule, contract facts."""
    plan = [x for x in r.get("harmonogram") or [] if isinstance(x, dict)]
    rows = []
    for x in plan:
        opis = ""
        if x.get("kapital") is not None:
            opis = f"kapitał {zl(x.get('kapital'))} · odsetki {zl(x.get('odsetki'))}"
        rows.append({"nr": x.get("nr"), "termin": _day(x.get("termin")), "kwota": zl(x.get("kwota")),
                     "status": str(x.get("status") or ""), "status_txt": LOAN_STATUS.get(x.get("status"), "?"),
                     "opis": opis, "linki": [u for u in (_http(t) for t in x.get("tx") or []) if u][:4]})
    paid = sum(1 for x in plan if x.get("status") == "oplacona")
    late = sum(1 for x in plan if x.get("status") == "zalegla")
    nxt = next((x for x in rows if x["status"] in ("zalegla", "nastepna")), None)
    nastepna = f"{nxt['kwota']} · {nxt['termin']}" if nxt else "—"
    if late:
        nastepna = f"❌ {late} {plural(late, 'zaległa', 'zaległe', 'zaległych')} · " + nastepna
    total, left = r.get("kwota"), r.get("zostalo")
    splacono = "—"
    if total and left is not None and float(total) > 0:
        done = max(0.0, float(total) - float(left))
        splacono = f"{zl(done)} z {zl(total)} ({round(100 * done / float(total))}%)"
    if r.get("raty") and plan:
        splacono += f" · {paid} z {len(plan)} rat"
    w = r.get("wyciag") if isinstance(r.get("wyciag"), dict) else None
    wyciag = None
    if w and _http(w.get("link")):
        saldo = ""
        if w.get("saldo") is not None:
            saldo = f"bank: {zl(w['saldo'])} do spłaty" + (f" na {_day(w.get('saldo_na'))}" if w.get("saldo_na") else "")
        wyciag = {"tytul": _mask_numbers(str(w.get("tytul") or "dokument"))[:120], "data": _day(w.get("data")),
                  "link": w["link"], "saldo": saldo}
    facts = []
    if r.get("kwota"):
        facts.append(["Kwota w Firefly", f"{zl(r['kwota'])} (saldo początkowe {_day(r.get('kwota_od'))})", _http(r.get("link"))])
    if r.get("oprocentowanie") is not None:
        facts.append(["Oprocentowanie w Firefly", f"{str(r['oprocentowanie']).replace('.', ',')}% rocznie", ""])
    if r.get("z_konta"):
        facts.append(["Płacone z", str(r["z_konta"])[:80], ""])
    if _http(r.get("subskrypcja")):
        facts.append(["Subskrypcja", "terminy i reguła w Firefly", r["subskrypcja"]])
    entry = _contracts().get(str(r.get("id") or "")) or {}
    for item in entry.get("pozycje") or []:
        if isinstance(item, list) and len(item) >= 2:
            facts.append([str(item[0])[:40], str(item[1])[:240], _http(item[2]) if len(item) > 2 else ""])
    if not entry and r.get("notatka"):
        facts.append(["Notatka w Firefly", _mask_numbers(str(r["notatka"]))[:400], ""])
    return {"nastepna_txt": nastepna, "zalegle": late, "splacono_txt": splacono, "wyciag": wyciag,
            "wyciag_txt": (f"📄 {wyciag['data']} · {wyciag['tytul']}" if wyciag else "brak w Paperless"),
            "harmonogram": rows, "szczegoly": [{"etykieta": a, "wartosc": b, "link": c} for a, b, c in facts],
            "umowa_opis": bool(entry)}


def fin_loans(now=None):
    """Tiles of page „Kredyty i pożyczki” (HOM-540): one per active liability in Firefly."""
    now = time.time() if now is None else now
    s = _loans_json()
    if not s or not s.get("ts"):
        return {"kredyty": [], "stan": "⚪ brak danych (kontener dokumenty, README modułu firefly)"}
    rows = [loan_row(r) for r in s.get("kredyty") or [] if isinstance(r, dict)]
    if now - s["ts"] > LOANS_STALE:
        stan = f"❌ dane z {when(s['ts'])}"
    elif s.get("blad"):
        stan = f"⚠️ {str(s['blad'])[:120]}"
    else:
        stan = f"✅ z Firefly {when(s['ts'])}"
    return {"kredyty": rows, "stan": stan}


def fin_loans_summary(now=None):
    """Anchor tile „Zobowiązania w Firefly”: totals of the active loans."""
    out = fin_loans(now)
    s = _loans_json() or {}
    rows = [r for r in s.get("kredyty") or [] if isinstance(r, dict)]
    total = sum(float(r.get("zostalo") or 0) for r in rows)
    monthly = sum(float(r.get("rata") or 0) for r in rows)
    missing = sum(1 for r in out["kredyty"] if not r["umowa"])
    n = len(rows)
    return {"stan": out["stan"], "razem": zl(total) if rows else "—",
            "aktywne": f"{n} {plural(n, 'zobowiązanie', 'zobowiązania', 'zobowiązań')}",
            "miesiecznie": f"ok. {zl(monthly)}" if monthly else "—",
            "umowy": f"⚠️ brak {missing} z {n}" if missing else ("✅ wszystkie" if n else "—")}


# --- salda kont z Firefly III (HOM-539) ---------------------------------------------------
# Kafelek „Firefly III”: zamiast wartości netto środki na kontach aktywów, per bank (logo) i per konto.
# GET {FIREFLY_URL}/api/v1/accounts?type=asset tokenem HOMEPAGE_VAR_FIREFLY_TOKEN (z .env Homepage,
# tylko odczyt). Konta nieaktywne (zamknięte) pominięte. Karta kredytowa (rola ccAsset) = zadłużenie,
# nie środki. Waluty obce: kurs średni NBP (tabela A), gdy NBP nie odpowiada — przeliczenie Firefly.
# Bank konta: HOSTSTATS_FIREFLY_BANKI („nazwa konta=klucz;…”), potem lista kont banku z bank-sync
# (HOM-538), słowo w nazwie, kod banku w IBAN; reszta = „Inne konta”. Klucz = logo /logo/<klucz>.svg.
FIREFLY_URL = os.environ.get("HOSTSTATS_FIREFLY_URL", "http://192.168.51.12:8100").rstrip("/")
FIREFLY_TOKEN = os.environ.get("HOMEPAGE_VAR_FIREFLY_TOKEN", "")
FIREFLY_BANKI = os.environ.get("HOSTSTATS_FIREFLY_BANKI", "")
SALDA_TTL = 300              # s — Firefly pytany najwyżej co 5 min
NBP_TTL = 12 * 3600          # s — kurs NBP zmienia się raz dziennie
NBP_URL = "https://api.nbp.pl/api/exchangerates/rates/a/{code}/?format=json"
BANK_WORDS = (("ing", "ing"), ("revolut", "revolut"), ("paypal", "paypal"), ("velo", "velobank"),
              ("velobank", "velobank"), ("citi", "velobank"), ("erste", "erste"), ("santander", "erste"),
              ("pko", "pko"), ("alior", "alior"))
# Kod banku = cyfry 3–5 numeru NRB (po „PL” i dwóch cyfrach kontrolnych).
BANK_CODES = {"105": "ing", "102": "pko", "109": "erste", "249": "alior", "156": "velobank", "103": "velobank"}
_SALDA = {"ts": 0.0, "wynik": None, "dobre": None}   # dobre = ostatni wynik bez błędu
_NBP = {}


def _ff_assets(get=None):
    """All asset accounts from Firefly (every page, at most 20)."""
    get = get or _get
    out, page = [], 1
    head = {"Authorization": f"Bearer {FIREFLY_TOKEN}", "Accept": "application/vnd.api+json"}
    while True:
        d = get(f"{FIREFLY_URL}/api/v1/accounts?type=asset&limit=100&page={page}", head)
        out += d.get("data") or []
        pages = int((((d.get("meta") or {}).get("pagination") or {}).get("total_pages")) or 1)
        if page >= min(pages, 20):
            return out
        page += 1


def nbp_mid(code, now=None, get=None):
    """NBP table A mid rate of `code` (cached 12 h); None when NBP never answered."""
    now = time.time() if now is None else now
    hit = _NBP.get(code)
    if hit and now - hit[0] < NBP_TTL:
        return hit[1]
    try:
        rate = float((get or _get)(NBP_URL.format(code=code.lower()), {"Accept": "application/json"})["rates"][-1]["mid"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return hit[1] if hit else None
    _NBP[code] = (now, rate)
    return rate


def _grosze(value):
    try:
        return int(round(float(value) * 100))
    except (TypeError, ValueError):
        return None


def _mask_name(text):
    return re.sub(r"\d[\d ]{6,}\d", lambda m: _mask_run(m.group(0)), str(text or "?"))


def _bank_map(text):
    out = {}
    for part in (text or "").split(";"):
        name, _, key = part.partition("=")
        if name.strip() and key.strip():
            out[name.strip().lower()] = key.strip().lower()
    return out


def fin_bank_of(attrs, eb_names, override):
    """Bank key of one Firefly account (order in the comment above)."""
    name = str(attrs.get("name") or "")
    low = name.lower()
    if low in override:
        return override[low]
    masked = _mask_name(name)
    for key, names in sorted(eb_names.items()):
        if masked in names:
            return key
    for word, key in BANK_WORDS:
        if re.search(rf"(?<![a-ząćęłńóśźż]){word}(?![a-ząćęłńóśźż])", low):
            return key
    number = re.sub(r"\s", "", str(attrs.get("iban") or attrs.get("account_number") or "")).upper()
    digits = number[2:] if number.startswith("PL") else number
    if len(digits) == 26 and digits.isdigit():
        return BANK_CODES.get(digits[2:5], "bank")
    return "bank"


def fin_account_row(attrs, now=None, rate_of=None):
    """One account: Firefly name with at most the last 4 digits, balance in grosze PLN, card flag."""
    rate_of = rate_of or nbp_mid
    name = _mask_name(attrs.get("name"))[:80]
    tail = ""
    for field in ("iban", "account_number"):
        digits = re.sub(r"\D", "", str(attrs.get(field) or ""))
        if len(digits) >= 4:
            tail = digits[-4:]
            break
    if tail and not name.endswith("…" + tail):
        name = f"{name} · …{tail}"
    cur = str(attrs.get("currency_code") or "PLN").upper()
    own = _grosze(attrs.get("current_balance")) or 0
    pln, waluta, bez_kursu = own, "", False
    if cur != "PLN":
        waluta = kwota(own, cur)
        rate = rate_of(cur, now)
        primary = str(attrs.get("primary_currency_code") or attrs.get("native_currency_code") or "").upper()
        conv = _grosze(attrs.get("pc_current_balance", attrs.get("native_current_balance")))
        if rate:
            pln = int(round(own * rate))
        elif primary == "PLN" and conv is not None:
            pln = conv
        else:
            pln, bez_kursu = 0, True
    return {"nazwa": name, "gr": pln, "waluta": waluta, "bez_kursu": bez_kursu,
            "karta": attrs.get("account_role") == "ccAsset"}


def _card_txt(gr):
    return f"zadłużenie {kwota(-gr)}" if gr < 0 else ("spłacona" if gr == 0 else f"nadpłata {kwota(gr)}")


def fin_balances_build(accounts, now=None, rate_of=None):
    """Tile data from Firefly asset accounts (API `data` items): totals, banks, accounts."""
    now = time.time() if now is None else now
    s = _fin_json() or {}
    eb_names = {key: {r.get("konto") for r in rows or []} for key, rows in (s.get("konta") or {}).items()}
    eb_titles = {key: b.get("nazwa") for key, b in (s.get("banki") or {}).items() if b.get("nazwa")}
    override = _bank_map(FIREFLY_BANKI)
    groups = {}
    for a in accounts:
        attrs = a.get("attributes") or {}
        if attrs.get("active") is False:
            continue
        groups.setdefault(fin_bank_of(attrs, eb_names, override), []).append(fin_account_row(attrs, now, rate_of))
    banks, total, debt, n = [], 0, 0, 0
    for key, rows in groups.items():
        rows.sort(key=lambda r: (r["karta"], -r["gr"]))
        money = sum(r["gr"] for r in rows if not r["karta"])
        cards = sum(min(r["gr"], 0) for r in rows if r["karta"])
        total, debt, n = total + money, debt + cards, n + len(rows)
        title = "Inne konta" if key == "bank" else (eb_titles.get(key) or (LOGO.get(key) or (key,))[0])
        konta = []
        for r in rows:
            saldo = _card_txt(r["gr"]) if r["karta"] else kwota(r["gr"])
            if r["waluta"]:
                saldo = f"{r['waluta']} · brak kursu" if r["bez_kursu"] else f"{r['waluta']} ≈ {saldo}"
            konta.append({"nazwa": r["nazwa"], "saldo": saldo, "karta": r["karta"],
                          "poziom": 1 if r["karta"] and r["gr"] < 0 else 0})
        parts = [kwota(money)] if any(not r["karta"] for r in rows) else []
        if cards:
            parts.append(f"karta −{kwota(-cards)}")
        banks.append({"id": key, "nazwa": title, "gr": money, "suma": " · ".join(parts) or "—", "konta": konta})
    banks.sort(key=lambda b: (b["id"] == "bank", -b["gr"], b["nazwa"]))
    nb = len([b for b in banks if b["id"] != "bank"])
    return {"stan": f"✅ {n} {plural(n, 'konto', 'konta', 'kont')} · {nb} {plural(nb, 'bank', 'banki', 'banków')}",
            "srodki": kwota(total), "karty": f"−{kwota(-debt)}" if debt else "brak",
            "pobrano": time.strftime("%H:%M", time.localtime(now)), "banki": banks, "blad": ""}


def fin_balances(now=None, fetch=None):
    """GET /api/finanse/salda, cached 5 min; on a Firefly error the last good data stays, marked ❌."""
    now = time.time() if now is None else now
    if _SALDA["wynik"] is not None and now - _SALDA["ts"] < SALDA_TTL:
        return _SALDA["wynik"]
    if not FIREFLY_TOKEN:
        return {"stan": "⚪ brak tokenu Firefly (HOMEPAGE_VAR_FIREFLY_TOKEN)", "srodki": "—", "karty": "—",
                "banki": [], "blad": "brak tokenu"}
    try:
        out = fin_balances_build((fetch or _ff_assets)(), now)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        err = _short(str(e) or type(e).__name__)
        good = _SALDA["dobre"]
        if good:
            out = dict(good, stan=f"❌ Firefly nie odpowiada · dane z {good.get('pobrano')}", blad=err)
        else:
            out = {"stan": f"❌ Firefly: {err}", "srodki": "—", "karty": "—", "banki": [], "blad": err}
        _SALDA.update(ts=now - SALDA_TTL + 60, wynik=out)  # następna próba za minutę
        return out
    _SALDA.update(ts=now, wynik=out, dobre=out)
    return out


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


# --- dokumenty: terminy z Paperless (HOM-163) -----------------------------------------
# Kontener terminy (/opt/paperless) zapisuje /opt/paperless/stan/terminy.json po każdym przebiegu;
# katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/terminy.
# „Otwarty” termin = pole Termin ustawione, „Załatwione” niezaznaczone.

TERM_DIR = os.environ.get("HOSTSTATS_DOKUMENTY", "/dokumenty-stan")
TERM_STALE_MIN = 30 * 60     # s — najkrótszy czas bez przebiegu uznawany za awarię usługi
TERM_SHOWN = 3               # tyle pozycji mieści się w linii kafelka


def _term_json():
    try:
        with open(os.path.join(TERM_DIR, "terminy.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def term_item(p):
    """One deadline for a tile line: „20.11 opłacić 1 234,50 zł — tytuł”."""
    try:
        d = f"{datetime.date.fromisoformat(p.get('termin') or ''):%d.%m}"
    except ValueError:
        d = "?"
    co = " ".join(x for x in (p.get("akcja"), p.get("kwota")) if x)
    return f"{d} {co} — {str(p.get('tytul', '?'))[:40]}"


def term_list(items):
    txt = " · ".join(term_item(p) for p in items[:TERM_SHOWN])
    return txt + (f" · i {len(items) - TERM_SHOWN} więcej" if len(items) > TERM_SHOWN else "") if items else "—"


def term_render(now=None):
    now = time.time() if now is None else now
    s = _term_json()
    if s and s.get("blad") and not s.get("ts"):   # the service runs, but no pass has succeeded yet
        return {"stan": f"❌ odczyt terminów nie działa: {str(s['blad'])[:120]}", "najblizsze": "—", "po_terminie": "—"}
    if not s or not s.get("ts"):
        return {"stan": "⚪ terminy z dokumentów nie wdrożone (README modułu paperless)", "najblizsze": "—", "po_terminie": "—"}
    # the file holds dated items; what is overdue is decided now, not when the file was written
    today = datetime.date.fromtimestamp(now).isoformat()
    items = (s.get("po_terminie") or []) + (s.get("najblizsze") or [])
    late = [p for p in items if str(p.get("termin", "")) < today]
    soon = [p for p in items if str(p.get("termin", "")) >= today]
    n_txt = f"{len(soon)} {plural(len(soon), 'termin', 'terminy', 'terminów')} w 30 dni"
    if now - s["ts"] > max(TERM_STALE_MIN, 3 * s.get("co_ile", 600)):
        stan = f"❌ odczyt terminów nie działa (ostatnio {when(s['ts'])})"
    elif late:
        stan = f"⚠️ {len(late)} po terminie · {n_txt}"
    elif s.get("blad"):
        stan = f"⚠️ błąd usługi terminy: {str(s['blad'])[:120]}"
    elif soon:
        stan = f"📅 {n_txt}"
    else:
        stan = "✅ brak terminów w 30 dni"
    return {"stan": stan, "najblizsze": term_list(soon), "po_terminie": term_list(late)}


def term_ha(now=None):
    """Numbers for Home Assistant REST sensors (HOM-164): GET /api/terminy/ha.
    Counts are null until the first successful pass, so HA shows „nieznany” instead of 0;
    `aktualne` is false when the service is down or stale (counts then come from the last pass)."""
    now = time.time() if now is None else now
    s = _term_json()
    out = {"aktualne": False, "n_po_terminie": None, "n_30_dni": None, "najblizszy_termin": None,
           "najblizszy_opis": None, "po_terminie_opis": None}
    if not s or not s.get("ts"):
        return out
    today = datetime.date.fromtimestamp(now).isoformat()
    items = sorted((s.get("po_terminie") or []) + (s.get("najblizsze") or []), key=lambda p: str(p.get("termin", "")))
    late = [p for p in items if str(p.get("termin", "")) < today]
    soon = [p for p in items if str(p.get("termin", "")) >= today]
    fresh = now - s["ts"] <= max(TERM_STALE_MIN, 3 * s.get("co_ile", 600))
    out.update(aktualne=fresh and not s.get("blad"), n_po_terminie=len(late), n_30_dni=len(soon),
               najblizszy_termin=str(soon[0].get("termin")) if soon else None,
               najblizszy_opis=term_item(soon[0]) if soon else None,
               po_terminie_opis=term_list(late) if late else None)
    return out
PAPERLESS_URL = "http://192.168.51.12:8000"


TERM_ROWS = 6                # tyle terminów pokazuje kafelek (telefon: 3, reszta po „Pokaż wszystkie”)
FILE_EXT = re.compile(r"\.(pdf|jpe?g|png|heic|tiff?|docx?|xlsx?|odt|eml|txt)$", re.I)
# Pieces of file names in Paperless titles (mail attachments, scans): prefix, dates, hashes, long numbers.
FILE_PREFIX = re.compile(r"^(poczta|mail|scan|skan|img|image|pdf|photo|zdjecie)(?=[-_ ]|\d|$)", re.I)
FILE_JUNK = re.compile(r"(?<![^\W_])(\d{4}[-_.]?\d{2}[-_.]?\d{2}|(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{6,}|\d{5,})(?![^\W_])", re.I)
GENERIC = {"", "dok", "doc", "document", "dokument", "plik", "file", "skan", "scan"}


def doc_title(p):
    """Document title without file-name parts (extension, `poczta-` prefix, dates, hashes, long numbers);
    nothing meaningful left -> „dokument <id>”."""
    t = FILE_EXT.sub("", " ".join(str(p.get("tytul") or "").split()))
    t = FILE_PREFIX.sub("", t)
    t = FILE_JUNK.sub(" ", t)
    t = " ".join(re.sub(r"[-_]+", " ", t).split()).strip(" .,")
    if t.lower() in GENERIC or not re.search(r"[^\W\d_]{2}", t):
        return f"dokument {p.get('id', '?')}"
    return _short(t[0].upper() + t[1:])


def term_rows(now=None):
    now = time.time() if now is None else now
    rows = [{"nazwa": "Stan", "stan": term_render(now)["stan"], "link": f"{PAPERLESS_URL}/view/1"}]
    s = _term_json() or {}
    if not s.get("ts"):
        return {"pozycje": rows}
    today = datetime.date.fromtimestamp(now).isoformat()
    items = sorted((s.get("po_terminie") or []) + (s.get("najblizsze") or []), key=lambda p: str(p.get("termin", "")))
    for p in items[:TERM_ROWS]:
        try:
            d = f"{datetime.date.fromisoformat(str(p.get('termin'))):%d.%m}"
        except ValueError:
            d = "?"
        late = "⚠️ " if str(p.get("termin", "")) < today else ""
        rows.append({"nazwa": f"{late}{d} · {doc_title(p)}", "stan": p.get("kwota") or p.get("akcja") or "—",
                     "link": f"{PAPERLESS_URL}/documents/{p.get('id')}/details"})
    if len(items) > TERM_ROWS:
        rows.append({"nazwa": "·", "stan": f"i {len(items) - TERM_ROWS} więcej", "link": f"{PAPERLESS_URL}/view/1"})
    return {"pozycje": rows}


# --- paragony: automatic receipt reading (HOM-331) -------------------------------------
# The terminy container also reads receipt scans (paragony_krok.py) and puts its counts into
# terminy.json under "paragony". A stale file is reported by the deadlines tile. GET /api/paragony.

def receipts_render(now=None):
    s = _term_json() or {}
    p = s.get("paragony") or {}
    if not p.get("wlaczone"):
        return {"stan": "⚪ automat paragonów wyłączony (README modułu firefly)", "liczby": "—", "dzis": "—"}
    n, chk, ff = (int(p.get(k) or 0) for k in ("paragony", "do_sprawdzenia", "w_firefly"))
    if p.get("blad"):
        stan = f"⚠️ {str(p['blad'])[:120]}"
    elif chk:
        stan = f"⚠️ {chk} do sprawdzenia (notatka w dokumencie)"
    else:
        stan = "✅ odczytane, sumy się zgadzają"
    liczby = f"{n} {plural(n, 'paragon', 'paragony', 'paragonów')} · {ff} z transakcją w Firefly III"
    dzis = int(p.get("odczytane") or 0)
    return {"stan": stan, "liczby": liczby, "dzis": f"{dzis} {plural(dzis, 'odczyt', 'odczyty', 'odczytów')}"}


# --- Spliit: groups, shares and balance (HOM-541) ------------------------------------------
# The paragony container (Firefly stack, CT 101) reads every real Spliit group every 5 min and
# writes /opt/firefly/stan/paragony/spliit.json (names and amounts in grosze, never group ids);
# metryki-stan mirrors it here. GET /api/spliit → rows for a dynamic-list tile.

SPLIIT_DIR = os.environ.get("HOSTSTATS_SPLIIT", "/data/stan/spliit")
SPLIIT_STALE = 30 * 60       # s — refreshed every 5 min; older data means the reader stopped


def _spliit_json():
    try:
        with open(os.path.join(SPLIIT_DIR, "spliit.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def kwota(gr, waluta="zł"):
    """Grosze → „1 234,50 zł” (non-breaking space between thousands, as Polish banks print it)."""
    gr = int(gr or 0)
    zl, r = divmod(abs(gr), 100)
    return f"{'−' if gr < 0 else ''}{zl:,}".replace(",", " ") + f",{r:02d} {waluta}"


def spliit_group_rows(g):
    if g.get("blad") or not g.get("nazwa"):
        return [{"nazwa": g.get("nazwa") or "Grupa", "stan": f"❌ {str(g.get('blad') or 'brak danych')[:120]}"}]
    w = g.get("waluta") or "zł"
    n = int(g.get("wydatki") or 0)
    rows = [{"nazwa": g["nazwa"], "stan": f"{kwota(g.get('suma'), w)} · {n} {plural(n, 'wydatek', 'wydatki', 'wydatków')}"}]
    for kto in ("ja", "partnerka"):
        o = g.get(kto) or {}
        rows.append({"nazwa": o.get("imie") or "?",
                     "stan": f"udział {kwota(o.get('udzial'), w)} · zapłacone {kwota(o.get('zaplacil'), w)}"})
    splaty = [s for s in g.get("splaty") or [] if int(s.get("kwota") or 0) > 0]
    saldo = " · ".join(f"{s.get('od')} → {s.get('do')} {kwota(s['kwota'], w)}" for s in splaty)
    rows.append({"nazwa": "Saldo", "stan": saldo or "✅ rozliczone"})
    return rows


def spliit_render(now=None):
    now = time.time() if now is None else now
    s = _spliit_json()
    if not s or not s.get("ts"):
        return {"pozycje": [{"nazwa": "Spliit", "stan": "⚪ brak danych z grup (README modułu firefly)"}]}
    rows = []
    if now - s["ts"] > SPLIIT_STALE:
        rows.append({"nazwa": "Spliit", "stan": f"⚠️ dane z {when(s['ts'])}"})
    if not s.get("ok"):
        rows.append({"nazwa": "Spliit", "stan": f"❌ {str(s.get('blad') or 'błąd')[:120]}"})
    for g in s.get("grupy") or []:
        rows += spliit_group_rows(g)
    if not rows:
        rows.append({"nazwa": "Spliit", "stan": "⚪ brak grup w sekrecie"})
    return {"pozycje": rows}
