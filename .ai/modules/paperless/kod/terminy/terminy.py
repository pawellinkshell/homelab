#!/usr/bin/env python3
"""Deadlines from Paperless documents by static rules, no AI (HOM-163).

Reads the text of each document through the Paperless API, finds a deadline with fixed text
patterns (policy period, payment date, instalment schedule, demand for payment, offer or
contract end, "do dnia ...") and fills the custom fields Termin, Akcja, Kwota, Załatwione.
A field that already has a value is never changed: what the owner set in the UI wins.

  terminy.py loop     service: a pass every TERMINY_CO_ILE seconds (new documents; the first
                      pass covers the whole archive), then the status file for Homepage and
                      the daily phone report
  terminy.py raz      one pass with writes
  terminy.py raport   no writes: what the rules would set, the coverage measure and the list
                      of documents left for Claude
  terminy.py claude-probka [N]
                      no writes: Claude's proposals for N documents tagged do-claude (HOM-166)
  terminy.py ocr-porownanie [N]
                      no writes: Tesseract vs Claude text for N documents tagged ocr-ai (HOM-167)
  terminy.py paragon ID [--bez-zapisu]
                      read receipt document ID again (HOM-331, paragony_krok.py): store, Paperless
                      note; --bez-zapisu prints the note only and changes nothing

Documents still dated by their import day get the date from the file name (daty.py, HOM-414).

A document the rules leave without a deadline although it usually has one, or a document with
no correspondent or no type, gets the tag `do-claude`; uzupelnij.py (HOM-166) reads those.

Stdlib only. The token of the Paperless account `terminy` is read from TERMINY_TOKEN_PLIK.
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

URL = os.environ.get("TERMINY_PAPERLESS_URL", "http://webserver:8000")
TOKEN_PLIK = os.environ.get("TERMINY_TOKEN_PLIK", "/sekrety/token")
STAN = os.environ.get("TERMINY_STAN", "/stan")
PUB_DIR = os.environ.get("TERMINY_PUB", "/pub")   # published summary (HOM-1994): this module's folder only
SECTION_FILE = "raport/terminy.json"   # under STAN; a folder of its own, because the whole folder is offered
SECTION_MAX_AGE = 26 * 3600   # s; an older section (service down for a day) is not current
CO_ILE = int(os.environ.get("TERMINY_CO_ILE", "600"))   # s between passes
WERSJA_REGUL = 2     # raise after a rule change: documents without Termin are read again
                     # (2: HOM-166 tags do-claude, so every document is read once more)
OKNO = 30            # days ahead listed as upcoming
ARCHIWALNE = 14      # a deadline older than this many days when first read is history, not an alarm
MAX_POZYCJI = 5      # lines per list in the phone report
POLA = ("Termin", "Akcja", "Kwota", "Załatwione")
AKCJE = ("opłacić", "odnowić", "wypowiedzieć", "odpowiedzieć", "sprawdzić")
BEZ_OGOLNEJ = ("Wyciąg bankowy", "PIT/podatki")  # full of periods "od dnia … do dnia …"

# --- dates and amounts --------------------------------------------------------------

MIESIACE = {"stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5, "czerwca": 6,
            "lipca": 7, "sierpnia": 8, "września": 9, "października": 10, "listopada": 11,
            "grudnia": 12}
DATA = (r"(?<!\d)(?:\d{4}[.\-/]\d{2}[.\-/]\d{2}|\d{1,2}\s?[.\-/]\s?\d{1,2}\s?[.\-/]\s?\d{4}"
        r"|\d{1,2}\s+(?:" + "|".join(MIESIACE) + r")\s+\d{4})(?!\d)")
# never inside a date or a longer number: a „DD.MM.YYYY” date is not a „DD,MM” amount (HOM-163, review C1)
KWOTA = r"(?<![\d.,/-])(?:\d{1,3}(?:[  .]\d{3})+[.,]\d{2}|\d+[.,]\d{2})(?![.,/-]?\d)"
F = re.I | re.S


def data(tekst):
    """A date written as 2026-09-25, 2026.09.25, 2026/09/25, 25.09.2026, 25-09-2026, 25/09/2026
    or „25 września 2026”."""
    t = tekst.strip().lower()
    m = re.fullmatch(r"(\d{4})[.\-/](\d{2})[.\-/](\d{2})", t)
    if m:
        r, mi, d = (int(x) for x in m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2})\s?[.\-/]\s?(\d{1,2})\s?[.\-/]\s?(\d{4})", t)
        if m:
            d, mi, r = (int(x) for x in m.groups())
        else:
            m = re.fullmatch(r"(\d{1,2})\s+(\w+)\s+(\d{4})", t)
            if not m or m.group(2) not in MIESIACE:
                return None
            d, mi, r = int(m.group(1)), MIESIACE[m.group(2)], int(m.group(3))
    if not 2000 <= r <= 2100:
        return None
    try:
        return datetime.date(r, mi, d)
    except ValueError:
        return None


def kwota(tekst):
    """„1 234,56”, „1.234,56”, „20.00” -> „1234.56” (the last separator is the decimal one)."""
    t = re.sub(r"[  ]", "", tekst)
    calosc, grosze = t[:-3], t[-2:]
    return f"{int(re.sub(r'[.,]', '', calosc))}.{grosze}"


PRZYKLAD = r"przykład|jeśli|jeżeli|\bnp\."   # „Jeśli karta jest ważna do …”: an example, not a deadline


def _daty(wzor, tekst, bez_przykladow=False):
    out = []
    for m in re.finditer(wzor, tekst, F):
        d = data(m.group(1))
        if not d:
            continue
        if bez_przykladow and re.search(PRZYKLAD, tekst[max(0, m.start() - 100):m.start()], re.I):
            continue
        out.append(d)
    return out


def najblizsza(daty, dzis):
    """Of several dates: the first one still ahead, else the last one."""
    przyszle = sorted(d for d in daty if d >= dzis)
    return przyszle[0] if przyszle else max(daty)


# --- rules ---------------------------------------------------------------------------
# Each rule: (text, context) -> None or (date, action, amount or None). The first rule that
# finds a date wins, so the order is the priority. A rule needs a date right next to its
# phrase: general terms („w terminie 30 dni od …” in a loan agreement) must not match.

OFERTA = r"ofert\w+\s+(?:jest\s+)?ważn\w+\s+do(?:\s+dnia)?\W{0,3}(" + DATA + ")"
OKRES = (r"okres\w*\s+(?:ubezpieczenia|ochrony)\b.{0,60}?\bod\b.{0,25}?" + DATA
         + r".{0,40}?\bdo\b.{0,25}?(" + DATA + ")")
OKRES_KROTKI = r"okres\w*\s+(?:ubezpieczenia|ochrony)\W{0,5}" + DATA + r"\s*(?:-|–|do)\s*(" + DATA + ")"
KONIEC = r"koniec\s+(?:okresu\s+)?(?:ubezpieczenia|ochrony)\W{0,5}(" + DATA + ")"
WEZWANIE = r"wezwanie\s+do\s+zapłaty|ponaglenie|upomnienie|przedsądowe"
DO_DNIA = r"\bdo\s+(?:dnia\s+)?(" + DATA + ")"
W_TERMINIE_DNI = r"w\s+terminie\s+(\d{1,2})\s+dni"
PLATNOSC = (r"(?:termin\w*\s+(?:płatności|zapłaty|spłaty)|data\s+płatności|płatn[aey]\s+do"
            r"|zapłacić\s+do|zapłat\w+\s+do)\b[^.]{0,40}?(" + DATA + ")")   # the date in the same sentence
HARMONOGRAM_NAGLOWEK = r"harmonogram|(?:dzień|termin|data)\s+spłaty"
HARMONOGRAM = (r"(?:^|\n)[ \t]*(?:\d{1,3}\.?[ \t]+)?(" + DATA + r")((?:[ \t]+" + KWOTA
               + r"(?:[ \t]*(?:zł|PLN))?){2,7})")
MAX_TEKST_KWOTY = 8000   # longer texts are contracts: „do zapłaty” there is general terms (policies excepted)
UMOWA = (r"(?:zawart\w+\s+na\s+(?:czas|okres)\s+(?:określony|oznaczony)[^.]{0,60}?\bdo(?:\s+dnia)?"
         r"|obowiązuje\s+od(?:\s+dnia)?\s+" + DATA + r"(?:\s*r\.)?\s+do(?:\s+dnia)?"
         r"|(?:obowiązuje|ważn[aey]|wygasa)\s+(?:do|z\s+dniem)(?:\s+dnia)?)\W{0,3}(" + DATA + ")")
OGOLNA = (r"(?:(?:w\s+(?:nieprzekraczalnym\s+)?terminie|najpóźniej|nie\s+później\s+niż)\s+do(?:\s+dnia)?"
          r"|\bdo\s+dnia)\W{0,3}(" + DATA + ")")
OKRES_OD = r"\bod\s+(?:dnia\s+)?" + DATA + r"\W{0,3}$"   # „od … do dnia …” is a period, not a deadline
DO_ZAPLATY = (r"(?:do\s+zapłaty|kwot[aęy]\s+(?:zadłużenia|zaległości|należności)|zaległość)"
              r"(?:[^\d\n]{0,40}?" + DATA + r")?"   # „do zapłaty do (dnia) <data>: <kwota>”
              r"[^\d\n]{0,40}?(" + KWOTA + r")(?!\s*%)")


# WF-06 (HOM-532): the Paperless field „Kwota” carries its currency. An amount with no currency
# next to it is PLN (Polish documents); another currency goes into the field as its ISO code.
WALUTA = re.compile(r"(?<![A-Za-z])(PLN|EUR|USD|GBP|CHF|CZK|SEK|NOK|DKK)(?![A-Za-z])|(zł)|(€)|(\$)|(£)")
SYMBOLE = ("PLN", "EUR", "USD", "GBP")


def waluta(tekst):
    """The first currency in the text as an ISO code, or None."""
    m = WALUTA.search(tekst or "")
    if not m:
        return None
    return m.group(1).upper() if m.group(1) else SYMBOLE[[g is not None for g in m.groups()[1:]].index(True)]


def z_waluta(kw, kod):
    """„XX.XX” + EUR -> „EURXX.XX”; PLN or no currency keeps the bare amount."""
    return kw if not kw or kod in (None, "PLN") else kod + kw


def pole_kwoty(kw):
    """Value of the monetary field: „EURXX.XX” as is, a bare amount as PLN."""
    return kw if kw[:1].isalpha() else "PLN" + kw


def kwota_do_zaplaty(tekst, umowa=True):
    """The amount next to „do zapłaty” (with a currency prefix when not PLN, see z_waluta).
    umowa=True: skip long texts (contracts)."""
    if umowa and len(tekst) > MAX_TEKST_KWOTY:
        return None
    m = re.search(DO_ZAPLATY, tekst, re.I)
    if not m:
        return None
    po = tekst[m.end(1):m.end(1) + 6]
    przed = tekst[max(m.start(0), m.start(1) - 6):m.start(1)]
    return z_waluta(kwota(m.group(1)), waluta(po) or waluta(przed))


def r_oferta(tekst, ctx):
    daty = _daty(OFERTA, tekst)
    if not daty:
        return None
    polisa = re.search(r"polis|ubezpiecz", tekst, re.I)
    return max(daty), "odnowić" if polisa else "sprawdzić", kwota_do_zaplaty(tekst, False) if polisa else None


def r_polisa(tekst, ctx):
    daty = _daty(OKRES, tekst) + _daty(OKRES_KROTKI, tekst) + _daty(KONIEC, tekst)
    return (max(daty), "odnowić", kwota_do_zaplaty(tekst, False)) if daty else None


def r_wezwanie(tekst, ctx):
    if not re.search(WEZWANIE, tekst[:1000], re.I):
        return None
    daty = _daty(DO_DNIA, tekst)
    if daty:
        return najblizsza(daty, ctx["dzis"]), "opłacić", kwota_do_zaplaty(tekst)
    m = re.search(W_TERMINIE_DNI, tekst, F)
    if m:  # counted from the day the document reached the archive
        return ctx["dodano"] + datetime.timedelta(days=int(m.group(1))), "opłacić", kwota_do_zaplaty(tekst)
    return None


def r_platnosc(tekst, ctx):
    daty = _daty(PLATNOSC, tekst)
    return (najblizsza(daty, ctx["dzis"]), "opłacić", kwota_do_zaplaty(tekst)) if daty else None


def rata_z_wiersza(kwoty):
    """The instalment in a schedule row: the amount that is the sum of two others in the row
    (capital + interest), whatever the column order. None when no amount fits."""
    grosze = [round(float(k) * 100) for k in kwoty]
    pasuje = [a for i, a in enumerate(grosze) if a and any(
        a == b + c for j, b in enumerate(grosze) for k, c in enumerate(grosze) if i != j != k != i and j < k)]
    return f"{max(pasuje) // 100}.{max(pasuje) % 100:02d}" if pasuje else None


def r_harmonogram(tekst, ctx):
    """An instalment table under a schedule heading: lines „1 2031-02-15 XX,XX PLN 0,00 PLN
    XX,XX PLN” (the row number is optional). The deadline is the next instalment."""
    if not re.search(HARMONOGRAM_NAGLOWEK, tekst, re.I):
        return None
    raty = {}
    for m in re.finditer(HARMONOGRAM, tekst):
        d = data(m.group(1))
        if d:
            raty.setdefault(d, z_waluta(rata_z_wiersza([kwota(k) for k in re.findall(KWOTA, m.group(2))]),
                                        waluta(m.group(2))))
    if len(raty) < 2:
        return None
    d = najblizsza(list(raty), ctx["dzis"])
    return d, "opłacić", raty[d]


def r_umowa(tekst, ctx):
    daty = _daty(UMOWA, tekst, bez_przykladow=True)
    if not daty:
        return None
    return max(daty), "wypowiedzieć" if re.search(r"wypowiedzeni", tekst, re.I) else "sprawdzić", None


def r_ogolna(tekst, ctx):
    if ctx.get("typ") in BEZ_OGOLNEJ:
        return None
    trafienia = []
    for m in re.finditer(OGOLNA, tekst, F):
        d = data(m.group(1))
        przed = tekst[max(0, m.start() - 120):m.start()]
        if not d or re.search(OKRES_OD, przed, F) or re.search(PRZYKLAD, przed[-100:], re.I):
            continue
        if re.search(r"zapła|wpła|uregulow|uiści|spłac", przed, re.I):
            akcja = "opłacić"
        elif re.search(r"odpowied|dostarcz|złoż|przesła|przekaza|uzupełn|odesła|zgłosi", przed, re.I):
            akcja = "odpowiedzieć"
        else:
            akcja = "sprawdzić"
        trafienia.append((d, akcja))
    if not trafienia:
        return None
    d = najblizsza([t[0] for t in trafienia], ctx["dzis"])
    akcja = dict(trafienia)[d]
    return d, akcja, kwota_do_zaplaty(tekst) if akcja == "opłacić" else None


REGULY = (("oferta", r_oferta), ("polisa", r_polisa), ("wezwanie", r_wezwanie),
          ("płatność", r_platnosc), ("harmonogram", r_harmonogram), ("umowa", r_umowa),
          ("do dnia", r_ogolna))


def ocen(tekst, dzis, dodano=None, typ=None):
    """The deadline for one document text, or None.
    Returns {"termin": date, "akcja", "kwota": "123.45" or None, "regula", "archiwalny": bool}."""
    ctx = {"dzis": dzis, "dodano": dodano or dzis, "typ": typ}
    for nazwa, regula in REGULY:
        wynik = regula(tekst or "", ctx)
        if wynik:
            termin, akcja, kw = wynik
            return {"termin": termin, "akcja": akcja, "kwota": kw, "regula": nazwa,
                    "archiwalny": (dzis - termin).days > ARCHIWALNE}
    return None


KATEGORIE = (("polisa", r"\bpolis[aąyę]\b|okres\w*\s+ubezpieczenia"),
             ("rata", r"\brat[ayę]\b|harmonogram\s+spłat"),
             ("wezwanie", WEZWANIE),
             ("płatność", r"termin\w*\s+płatności|do\s+zapłaty"))


def kategorie(tekst, typ=None):
    """Kinds of documents that usually carry a deadline; the coverage measure counts by them."""
    out = [k for k, wzor in KATEGORIE if re.search(wzor, (tekst or "")[:1000] if k == "wezwanie" else tekst or "", re.I)]
    if typ == "Polisa" and "polisa" not in out:
        out.append("polisa")
    return out


# --- Paperless API -------------------------------------------------------------------

def _token():
    with open(TOKEN_PLIK, encoding="utf-8") as f:
        return f.read().strip()


def api(metoda, sciezka, body=None, otworz=None):
    url = sciezka if sciezka.startswith("http") else URL + sciezka
    req = urllib.request.Request(
        url, method=metoda, data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Token " + _token(), "Content-Type": "application/json",
                 "Accept": "application/json"})
    with (otworz or urllib.request.urlopen)(req, timeout=60) as r:
        return json.load(r)


def wszystkie(sciezka, api=api):
    """All pages of a list endpoint. Follows only the path of `next`: Paperless builds that
    link from the request host, which may differ from URL."""
    out = []
    while sciezka:
        strona = api("GET", sciezka)
        out += strona["results"]
        nxt = strona.get("next")
        if nxt:
            u = urllib.parse.urlsplit(nxt)
            sciezka = u.path + ("?" + u.query if u.query else "")
        else:
            sciezka = None
    return out


def pola(api=api):
    """Custom field ids by name and the option ids of Akcja by label."""
    by_name = {f["name"]: f for f in wszystkie("/api/custom_fields/?page_size=100", api)}
    brak = [n for n in POLA if n not in by_name]
    if brak:
        raise RuntimeError("brak pól własnych: " + ", ".join(brak) + " (terminy-schemat.py)")
    opcje = {o["label"]: o["id"] for o in by_name["Akcja"]["extra_data"]["select_options"]}
    return {n: by_name[n]["id"] for n in POLA}, opcje


def wartosci(doc, ids):
    """{"Termin": value, …} of one document from the list; a missing field is None."""
    by_id = {c["field"]: c.get("value") for c in doc.get("custom_fields") or []}
    return {n: by_id.get(i) for n, i in ids.items()}


def nowe_pola(doc, wynik, ids, opcje):
    """The full custom_fields list for PATCH (the API replaces the list), or None when there
    is nothing to add. Only empty fields are filled."""
    ma = wartosci(doc, ids)
    if ma["Termin"] is not None:
        return None
    chce = {"Termin": wynik["termin"].isoformat(), "Akcja": opcje.get(wynik["akcja"]),
            "Kwota": pole_kwoty(wynik["kwota"]) if wynik["kwota"] else None,
            "Załatwione": bool(wynik["archiwalny"])}
    out = {c["field"]: c.get("value") for c in doc.get("custom_fields") or []}
    for nazwa, v in chce.items():
        if v is not None and ma[nazwa] is None:
            out[ids[nazwa]] = v
    return [{"field": f, "value": v} for f, v in out.items()]


# --- pass, status, report --------------------------------------------------------------

LISTA = ("/api/documents/?page_size=100&ordering=id"
         "&fields=id,title,created,added,original_file_name,document_type,correspondent,tags,custom_fields")
TAGI_CLAUDE = ("do-claude", "uzupełnione-claude", "do-decyzji")   # HOM-166, terminy-schemat.py


def tag_do_claude(api=api):
    """Id of the tag `do-claude`, or None before terminy-schemat.py created it, and the ids of
    all three step tags (a document carrying any of them is not tagged again)."""
    tagi = {x["name"]: x["id"] for x in wszystkie("/api/tags/?page_size=100", api)}
    return tagi.get(TAGI_CLAUDE[0]), {tagi[n] for n in TAGI_CLAUDE if n in tagi}


def dla_claude(doc, wynik, kat, krokowe):
    """Should Claude read this document: no deadline in a kind that usually has one, or no
    correspondent or type; never twice."""
    if set(doc.get("tags") or []) & krokowe:
        return False
    return bool(kat and not wynik) or not doc.get("correspondent") or not doc.get("document_type")


def zapisz_json(path, dane):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dane, f, ensure_ascii=False)
    os.replace(tmp, path)


def wczytaj_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _dodano(doc, dzis):
    try:
        return datetime.date.fromisoformat((doc.get("added") or "")[:10])
    except ValueError:
        return dzis


def przebieg(zapis, dzis=None, api=api, znane=None):
    """One pass over the documents not seen yet (`znane`: set of ids, updated in place).
    zapis=False changes nothing. Returns (documents, results); a result is
    {"id", "tytul", "kategorie", "wynik" (ocen() or None), "zapisano": bool, "do_claude": bool,
    "blad": text or None}."""
    dzis = dzis or datetime.date.today()
    znane = set() if znane is None else znane
    ids, opcje = pola(api)
    typy = {t["id"]: t["name"] for t in wszystkie("/api/document_types/?page_size=100", api)}
    docs = wszystkie(LISTA, api)
    tag_claude, krokowe = tag_do_claude(api)
    wyniki = []
    for doc in docs:
        if doc["id"] in znane or wartosci(doc, ids)["Termin"] is not None:
            continue
        tekst = api("GET", f"/api/documents/{doc['id']}/?fields=id,content").get("content") or ""
        if not tekst.strip():
            continue  # no text yet (OCR or password removal still running): try again next pass
        typ = typy.get(doc.get("document_type"))
        wynik = ocen(tekst, dzis, _dodano(doc, dzis), typ)
        kat = kategorie(tekst, typ)
        do_claude = tag_claude is not None and dla_claude(doc, wynik, kat, krokowe)
        # before terminy-schemat.py created the tag: read the document again later, else it
        # would be marked seen and never tagged (HOM-215; happened on the 2026-11-13 deploy)
        czeka_na_tag = tag_claude is None and dla_claude(doc, wynik, kat, krokowe)
        zapisano, blad = False, None
        body = {}
        if wynik:
            pola_ = nowe_pola(doc, wynik, ids, opcje)
            if pola_:
                body["custom_fields"] = pola_
        if do_claude:
            body["tags"] = sorted(set(doc.get("tags") or []) | {tag_claude})
        if body and zapis:
            try:
                api("PATCH", f"/api/documents/{doc['id']}/", body)
                doc.update(body)
                zapisano = "custom_fields" in body
            except urllib.error.HTTPError as e:
                # one refused document must not stop the pass; it is tried again next time
                blad = f"zapis dokumentu #{doc['id']}: HTTP {e.code}"
        if zapis and not blad and (zapisano or not czeka_na_tag):
            znane.add(doc["id"])
        wyniki.append({"id": doc["id"], "tytul": doc.get("title") or "", "kategorie": kat,
                       "wynik": wynik, "zapisano": zapisano, "do_claude": do_claude, "blad": blad})
    return docs, wyniki


def _dni(n):
    return "1 dzień" if n == 1 else f"{n} dni"


def _zl(kw):
    """„PLNXXXX.XX” -> „X XXX,XX zł”."""
    m = re.fullmatch(r"([A-Z]{3})?(\d+)\.(\d{2})", kw or "")
    if not m:
        return ""
    calosc = f"{int(m.group(2)):,}".replace(",", " ")
    return f"{calosc},{m.group(3)} {'zł' if m.group(1) in (None, 'PLN') else m.group(1)}"


def stan(docs, ids, opcje, dzis):
    """Status for Homepage and the phone report: open deadlines in the next OKNO days and the
    overdue ones. „Open” = Termin set and Załatwione not ticked."""
    etykiety = {v: k for k, v in opcje.items()}
    blisko, po = [], []
    z_terminem = 0
    for doc in docs:
        w = wartosci(doc, ids)
        try:
            termin = datetime.date.fromisoformat(w["Termin"] or "")
        except ValueError:
            continue
        z_terminem += 1
        if w["Załatwione"]:
            continue
        dni = (termin - dzis).days
        if dni > OKNO:
            continue
        poz = {"id": doc["id"], "tytul": (doc.get("title") or "")[:60], "termin": termin.isoformat(),
               "dni": dni, "akcja": etykiety.get(w["Akcja"]) or "sprawdzić", "kwota": _zl(w["Kwota"])}
        (po if dni < 0 else blisko).append(poz)
    blisko.sort(key=lambda p: p["termin"])
    po.sort(key=lambda p: p["termin"])

    def linia(p):
        co = p["akcja"] + (f" {p['kwota']}" if p["kwota"] else "")
        d = datetime.date.fromisoformat(p["termin"])
        kiedy = (f"{_dni(-p['dni'])} po terminie" if p["dni"] < 0
                 else "dziś" if p["dni"] == 0 else f"za {_dni(p['dni'])}")
        return f"• {d:%d.%m} ({kiedy}) — {co} — {p['tytul']}"

    raport = []
    for naglowek, lista in ((f"⏰ Dokumenty po terminie ({len(po)})", po),
                            (f"📅 Terminy z dokumentów, {OKNO} dni ({len(blisko)})", blisko)):
        if not lista:
            continue
        if raport:
            raport.append("")
        raport.append(naglowek)
        raport += [linia(p) for p in lista[:MAX_POZYCJI]]
        if len(lista) > MAX_POZYCJI:
            raport.append(f"… i {len(lista) - MAX_POZYCJI} więcej")
    return {"dokumenty": len(docs), "z_terminem": z_terminem, "najblizsze": blisko,
            "po_terminie": po, "raport": raport}


def raport(wyniki, docs):
    """Text of the no-write report: what the rules found, the measure, what is left."""
    lines = [f"Dokumenty w archiwum: {len(docs)}; bez terminu, przeczytane teraz: {len(wyniki)}", ""]
    trafione = [w for w in wyniki if w["wynik"]]
    lines.append(f"Termin z reguł: {len(trafione)}")
    for nazwa, _ in REGULY:
        n = sum(1 for w in trafione if w["wynik"]["regula"] == nazwa)
        if n:
            lines.append(f"  reguła „{nazwa}”: {n}")
    lines.append(f"  w tym archiwalne (ponad {ARCHIWALNE} dni po terminie, od razu „Załatwione”): "
                 f"{sum(1 for w in trafione if w['wynik']['archiwalny'])}")
    lines += ["", "Miara — dokumenty, które zwykle mają termin:"]
    for k, _ in KATEGORIE:
        z = [w for w in wyniki if k in w["kategorie"]]
        lines.append(f"  {k}: {sum(1 for w in z if w['wynik'])} z {len(z)} dostało termin")
    lines += ["", "Znalezione terminy:"]
    for w in sorted(trafione, key=lambda w: w["wynik"]["termin"], reverse=True):
        r = w["wynik"]
        lines.append(f"  #{w['id']} {r['termin']} {r['akcja']}" + (f" {_zl(pole_kwoty(r['kwota']))}" if r["kwota"] else "")
                     + f" [{r['regula']}{', archiwalny' if r['archiwalny'] else ''}] {w['tytul'][:70]}")
    reszta = [w for w in wyniki if w["kategorie"] and not w["wynik"]]
    lines += ["", f"Dostaną tag do-claude (HOM-166): {sum(1 for w in wyniki if w['do_claude'])}"]
    lines += ["", f"Bez terminu z reguł w dokumentach, które zwykle go mają: {len(reszta)}"]
    lines += [f"  #{w['id']} [{', '.join(w['kategorie'])}] {w['tytul'][:70]}" for w in reszta]
    return "\n".join(lines)


ZNANE_PLIK = "terminy-przetworzone.json"
STAN_PLIK = "terminy.json"


def wczytaj_znane():
    z = wczytaj_json(os.path.join(STAN, ZNANE_PLIK)) or {}
    return set(z.get("ids") or []) if z.get("wersja") == WERSJA_REGUL else set()


def krok(now=None, api=api):
    """One service step: pass with writes, then both state files. Errors go to the status."""
    now = time.time() if now is None else now
    dzis = datetime.date.fromtimestamp(now)
    path = os.path.join(STAN, STAN_PLIK)
    try:
        znane = wczytaj_znane()
        docs, wyniki = przebieg(True, dzis, api, znane)
        ids, opcje = pola(api)
        s = stan(docs, ids, opcje, dzis)
        zapisz_json(os.path.join(STAN, ZNANE_PLIK), {"wersja": WERSJA_REGUL, "ids": sorted(znane)})
        bledy = [w["blad"] for w in wyniki if w["blad"]]
        s.update({"ts": now, "co_ile": CO_ILE,
                  "blad": f"{bledy[0]} (błędów zapisu: {len(bledy)})" if bledy else None,
                  "nowe": sum(1 for w in wyniki if w["zapisano"])})
        # Document date from the file name (HOM-414), on the same list; no Claude call
        try:
            s["daty"] = daty(docs, now, api)
        except (urllib.error.URLError, OSError, ValueError, KeyError, RuntimeError) as e:
            s["daty"] = {"blad": f"{type(e).__name__}: {str(e)[:160]}"}
        # Receipts (HOM-331) first: a scan should be read within one pass; same call counter
        try:
            s["paragony"] = paragony(now, api)
        except (urllib.error.URLError, OSError, ValueError, KeyError, RuntimeError) as e:
            s["paragony"] = {"raport": [], "blad": f"{type(e).__name__}: {str(e)[:160]}"}
        if s["paragony"].get("raport"):
            s["raport"] = s["raport"] + ([""] if s["raport"] else []) + s["paragony"]["raport"]
        # OCR by Claude (HOM-167): it shares the daily call counter with the Claude step
        try:
            s["ocr_ai"] = ocr_ai(now, api)
        except (urllib.error.URLError, OSError, ValueError, KeyError, RuntimeError) as e:
            s["ocr_ai"] = {"blad": f"{type(e).__name__}: {str(e)[:160]}"}
        # second step (HOM-166): its own errors stay in s["claude"], the rules keep working
        try:
            s["claude"] = claude(now, api)
        except (urllib.error.URLError, OSError, ValueError, KeyError, RuntimeError) as e:
            s["claude"] = {"raport": [], "blad": f"{type(e).__name__}: {str(e)[:160]}"}
        if s["claude"]["raport"]:
            s["raport"] = s["raport"] + ([""] if s["raport"] else []) + s["claude"]["raport"]
    except (urllib.error.URLError, OSError, ValueError, KeyError, RuntimeError) as e:
        s = wczytaj_json(path) or {}
        s.update({"blad": f"{type(e).__name__}: {str(e)[:160]}", "blad_ts": now, "co_ile": CO_ILE})
    zapisz_json(path, s)
    publish(s)
    write_section(s)
    return s


STEPS = (("daty", "daty"), ("paragony", "paragony"), ("ocr_ai", "OCR"), ("claude", "Claude"))


def receipts_line(p):
    if p.get("wlaczone") is False:
        return "wyłączone"
    counts = [p.get(k) for k in ("paragony", "do_sprawdzenia", "w_firefly", "odczytane")]
    if any(type(n) is not int for n in counts):
        return "błąd odczytu"
    return "{} · {} do sprawdzenia · {} w Firefly · dziś odczytane {}".format(*counts)


def summary(s):
    """The published file: only counts, one date and fixed texts. Titles, amounts, actions, ids and
    error texts stay in the private terminy.json. Homepage reads the labels „Po terminie”,
    „W 30 dni”, „Najbliższy termin” and „Zapis” (hoststats term_state): change them together."""
    if not s.get("ts"):
        return {"schema": 1, "pairs": [], "error": "jeszcze bez udanego przebiegu"}
    soon = s["najblizsze"]
    failed_steps = [name for key, name in STEPS if (s.get(key) or {}).get("blad")]
    out = {"schema": 1, "pairs": [
        ["W archiwum", str(int(s["dokumenty"]))],
        ["Po terminie", str(len(s["po_terminie"]))],
        [f"W {OKNO} dni", str(len(soon))],
        ["Najbliższy termin", datetime.date.fromisoformat(soon[0]["termin"]).isoformat() if soon else "brak"],
        ["Zapis", "błąd" if s.get("blad") else "OK"],
        ["Kroki z błędem", ", ".join(failed_steps) or "brak"],
        ["Paragony", receipts_line(s.get("paragony") or {})]],
        "generated_at": datetime.datetime.fromtimestamp(
            s["ts"], datetime.timezone.utc).isoformat(timespec="seconds")}
    if s.get("blad_ts"):   # the whole pass failed; a successful pass writes a state without this key
        out["error"] = "nie udał się ostatni przebieg"
    return out


def publish(s):
    """A failure is only logged: the pass itself is done, and the reader sees the old file age."""
    try:
        zapisz_json(os.path.join(PUB_DIR, "summary.json"), summary(s))
    except Exception as e:
        print(f"summary.json: BŁĄD {type(e).__name__}", flush=True)


def report_section(s):
    """The deadlines as a section of a daily report: the offer `raport-terminy` in module.yaml. The time is that of
    the last successful pass, so a reader can tell an old section. Whoever shows it knows only these fields."""
    lines = s.get("raport") or []
    return {"schema": 1, "ts": s.get("ts") or 0, "max_age": SECTION_MAX_AGE, "title": "Terminy z dokumentów",
            "lines": lines, "headers": [x for x in lines if x.startswith(("⏰", "📅"))],
            "count": len(s.get("po_terminie") or []), "alert": "dokumenty po terminie"}


def write_section(s):
    """Like publish(): a failure is only logged, the section then ages."""
    try:
        path = os.path.join(STAN, SECTION_FILE)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        zapisz_json(path, report_section(s))
    except Exception as e:
        print(f"{SECTION_FILE}: BŁĄD {type(e).__name__}", flush=True)


def daty(docs, now, api):
    import daty as d   # next to this file in the container (HOM-414)
    return d.krok(docs, now, api)


def claude(now, api):
    import uzupelnij   # next to this file in the container; imported late: it imports terminy
    return uzupelnij.krok(now, api)


def ocr_ai(now, api):
    import ocr_ai as o   # next to this file in the container (HOM-167)
    return o.krok(now, api)


def paragony(now, api):
    import paragony_krok   # next to this file in the container (HOM-331)
    return paragony_krok.krok(now, api)


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "paragon" and len(argv) > 2:
        import paragony_krok
        print(paragony_krok.odczytaj_ponownie(int(argv[2]), zapis="--bez-zapisu" not in argv))
    elif cmd == "ocr-porownanie":
        import ocr_ai as o
        import uzupelnij
        n = int(argv[2]) if len(argv) > 2 else 10
        dzis = datetime.date.today()
        wspolny = uzupelnij.wczytaj_stan(dzis)   # the comparison uses the shared daily limit too
        try:
            print(o.raport_porownania(o.przebieg(False, dzis, limit=n, stan=o.wczytaj_stan(dzis),
                                                 wspolny=wspolny)))
        finally:
            zapisz_json(os.path.join(STAN, uzupelnij.STAN_PLIK), wspolny)
    elif cmd == "claude-probka":
        import uzupelnij
        n = int(argv[2]) if len(argv) > 2 else 20
        print(uzupelnij.raport_probki(uzupelnij.przebieg(False, limit=n)))
    elif cmd == "raport":
        docs, wyniki = przebieg(False)
        print(raport(wyniki, docs))
    elif cmd == "raz":
        s = krok()
        print(json.dumps({k: s.get(k) for k in ("dokumenty", "z_terminem", "nowe", "blad")}, ensure_ascii=False))
        return 1 if s.get("blad") else 0
    elif cmd == "loop":
        write_section(wczytaj_json(os.path.join(STAN, STAN_PLIK)) or {})   # the folder exists before the first pass ends
        while True:
            s = krok()
            print(f"dokumenty {s.get('dokumenty')}, z terminem {s.get('z_terminem')}, "
                  f"nowe {s.get('nowe')}, błąd: {s.get('blad')}", flush=True)
            time.sleep(CO_ILE)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.modules.setdefault("terminy", sys.modules[__name__])   # uzupelnij.py shares this module
    sys.exit(main(sys.argv))
