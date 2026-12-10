#!/usr/bin/env python3
"""Document date from the file name (HOM-414), a rules step without Claude.

When Paperless finds no date in the text, it uses the import day: the document date equals the
added date. Most such files carry their date in the name (mail attachments
`poczta-<sender>-20191210-<hash>.pdf`, `Scan 2026-11-15 02-49-56.pdf`, `2024-03-25 pkobp.pl …`).
This step sets the document date from the name for those documents only:

- the document date must still equal the added date: a date the owner set is never changed;
- the name date must be earlier than the added date and not before 1990;
- every set date is stored in `stan/daty.json` (id → date). uzupelnij.py may replace only the
  added date or a date from this file with the date Claude found in the text (`wolno_zmienic`).
"""
import datetime
import os
import re
import urllib.error

import terminy as t

STAN_PLIK = "daty.json"
NAJWCZESNIEJ = 1990
# YYYYMMDD or YYYY-MM-DD / YYYY_MM_DD / YYYY.MM.DD, not inside a longer number
NAZWA = re.compile(r"(?<!\d)((?:19|20)\d\d)([-_.]?)([01]\d)\2([0-3]\d)(?!\d)")


def _dzien(v):
    try:
        return datetime.date.fromisoformat((v or "")[:10])
    except ValueError:
        return None


def data_z_nazwy(nazwa, dodano):
    """The first valid date in the file name that is earlier than `dodano`, else None."""
    for m in NAZWA.finditer(nazwa or ""):
        try:
            d = datetime.date(int(m.group(1)), int(m.group(3)), int(m.group(4)))
        except ValueError:
            continue
        if NAJWCZESNIEJ <= d.year and d < dodano:
            return d
    return None


def data_z_importu(doc):
    """True while the document date is still the import day (Paperless found no date)."""
    c, a = _dzien(doc.get("created")), _dzien(doc.get("added"))
    return c is not None and c == a


def wolno_zmienic(doc, ustawione):
    """May a step replace the document date: still the import day, or the date this step set
    (`ustawione`: id → ISO date from daty.json) and nobody changed it since."""
    c = (doc.get("created") or "")[:10]
    return bool(c) and (data_z_importu(doc) or ustawione.get(str(doc["id"])) == c)


def wczytaj():
    s = t.wczytaj_json(os.path.join(t.STAN, STAN_PLIK)) or {}
    s.setdefault("z_nazwy", {})
    return s


def przebieg(docs, zapis, api=t.api, stan=None):
    """Set the date from the name for documents whose date is the import day.
    Returns {"ustawione": n, "z_importu": documents still dated by import, "bledy": [...]}."""
    stan = stan if stan is not None else {"z_nazwy": {}}
    ustawione, z_importu, bledy = 0, 0, []
    for doc in docs:
        if not data_z_importu(doc):
            continue
        d = data_z_nazwy(doc.get("original_file_name"), _dzien(doc.get("added")))
        if d is None:
            z_importu += 1
            continue
        if not zapis:
            ustawione += 1
            continue
        try:
            api("PATCH", f"/api/documents/{doc['id']}/", {"created": d.isoformat()})
        except urllib.error.HTTPError as e:
            bledy.append(f"data dokumentu #{doc['id']}: HTTP {e.code}")
            z_importu += 1
            continue
        doc["created"] = d.isoformat()
        stan["z_nazwy"][str(doc["id"])] = d.isoformat()
        ustawione += 1
        try:
            api("POST", f"/api/documents/{doc['id']}/notes/",
                {"note": f"Data dokumentu {d:%d.%m.%Y} z nazwy pliku (Paperless nie znalazł daty w treści, "
                         "wziął dzień importu). Krok Claude może ją poprawić na datę z treści."})
        except urllib.error.HTTPError as e:
            bledy.append(f"notatka daty #{doc['id']}: HTTP {e.code}")
    return {"ustawione": ustawione, "z_importu": z_importu, "bledy": bledy}


def krok(docs, now, api=t.api):
    """Service step after the rules pass, on its document list. Summary for terminy.json:
    {"ustawione" (this pass), "razem" (all time), "z_importu", "blad"}."""
    stan = wczytaj()
    w = przebieg(docs, True, api, stan)
    if w["ustawione"]:
        stan["ts"] = now
        t.zapisz_json(os.path.join(t.STAN, STAN_PLIK), stan)
    return {"ustawione": w["ustawione"], "razem": len(stan["z_nazwy"]), "z_importu": w["z_importu"],
            "blad": f"{w['bledy'][0]} (błędów: {len(w['bledy'])})" if w["bledy"] else None}
