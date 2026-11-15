#!/usr/bin/env python3
"""City break engine, the part without outside data (HOM-172).

A proposal is a weekend trip for two: a return flight from an airport in reach of Wrocław,
the ground trip to that airport and back, baggage, the airport transfer at the destination and
a hotel. It is shown only when its door-to-door cost beats the typical cost of the same trip
(the route's median fare from the best airport in reach, plus that airport's ground trip) by
PROG and by at least MIN_OSZCZEDNOSC zł. The hotel is the same on both sides, so it does not
change the saving; it is in the total so the owner sees the whole price.

Flight prices and medians come from Travelpayouts (HOM-282), hotels from `claude -p` with web
search (noclegi.py, HOM-283); both write stan/city-break.json, which the weekly summary (odsiew.py) reads
through sekcja(). Nothing here talks to the network or reads mail. Nothing is ever bought.

CLI: python3 wyjazdy.py dojazdy [--noce N]   cheapest ground trip to each airport, for two
"""
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOJAZDY_PLIK = os.environ.get("WYJAZDY_DOJAZDY", os.path.join(HERE, "dojazdy.json"))
PLIK_PROPOZYCJI = "city-break.json"   # in the odsiew state folder
PROG = 0.25              # door-to-door transport must be at least 25% below the typical cost
MIN_OSZCZEDNOSC = 150    # and save at least this many zł for two people
NOCE = (2, 4)            # nights of a city break
WYLOT_DNI = (3, 4, 5)    # leave on Thursday, Friday or Saturday
POWROT_DNI = (6, 0)      # come back on Sunday or Monday
WAZNOSC = 8 * 86400      # proposals older than this are not shown
MAX_PROPOZYCJI = 3
DNI = ("pn", "wt", "śr", "czw", "pt", "sob", "nd")


def wczytaj_dojazdy(plik=None):
    """The ground cost table (dojazdy.json). Raises ValueError on a broken table."""
    with open(plik or DOJAZDY_PLIK, encoding="utf-8") as f:
        dane = json.load(f)
    if not isinstance(dane.get("lotniska"), dict) or not dane["lotniska"]:
        raise ValueError("brak lotnisk w tabeli dojazdów")
    for kod, lot in dane["lotniska"].items():
        if not lot.get("opcje"):
            raise ValueError(f"{kod}: brak sposobów dojazdu")
        for o in lot["opcje"]:
            for k in ("za_osobe", "stale", "km", "parking_doba"):
                if not isinstance(o.get(k, 0), (int, float)) or o.get(k, 0) < 0:
                    raise ValueError(f"{kod} {o.get('sposob')}: zła wartość {k}")
    return dane


def _data(d):
    return d if isinstance(d, datetime.date) else datetime.date.fromisoformat(d)


def doby(wylot, powrot):
    """Started days on the airport car park: the departure day to the return day, inclusive."""
    return (_data(powrot) - _data(wylot)).days + 1


def termin_ok(wylot, powrot):
    """A weekend city break: NOCE nights, out on Thu–Sat, back on Sun or Mon."""
    w, p = _data(wylot), _data(powrot)
    return (NOCE[0] <= (p - w).days <= NOCE[1] and w.weekday() in WYLOT_DNI
            and p.weekday() in POWROT_DNI)


def dojazd(dane, lotnisko, dni, osoby=None):
    """Cheapest way to the airport and back for `osoby` people over `dni` car park days.
    Returns (zł, the option) or None when the table does not know the airport."""
    lot = dane["lotniska"].get(lotnisko)
    if not lot:
        return None
    osoby = osoby or dane.get("osoby", 2)
    za_km = dane.get("auto", {}).get("zl_za_km", 0)
    za_godz = dane.get("zalozenia", {}).get("koszt_godziny", 0)
    najlepszy = None
    for o in lot["opcje"]:
        w_jedna = o.get("za_osobe", 0) * osoby + o.get("stale", 0) + o.get("km", 0) * za_km
        koszt = 2 * w_jedna + o.get("parking_doba", 0) * dni
        ocena = koszt + za_godz * osoby * 2 * o.get("czas_min", 0) / 60
        if najlepszy is None or ocena < najlepszy[0]:
            najlepszy = (ocena, round(koszt, 2), o)
    return najlepszy[1], najlepszy[2]


def koszty_stale(dane, cel, osoby=None):
    """Baggage and the destination airport transfer (both ways), the same from any origin."""
    osoby = osoby or dane.get("osoby", 2)
    z = dane.get("zalozenia", {})
    bagaz = z.get("bagaz_za_sztuke", 0) * z.get("bagaze", 0)
    transfer = dane.get("lotniska_docelowe", {}).get(cel, {}).get(
        "transfer_za_osobe", z.get("transfer_na_miejscu_za_osobe", 0))
    return bagaz, 2 * transfer * osoby


def koszt(oferta, dane, nocleg=None):
    """Door-to-door cost of one offer for the table's number of people. `oferta`: z, do,
    wylot, powrot (ISO dates), cena_za_osobe (return fare, zł). `nocleg`: {"cena": zł for the
    whole stay} or None. Returns the parts; None when the origin airport is unknown."""
    osoby = dane.get("osoby", 2)
    dni = doby(oferta["wylot"], oferta["powrot"])
    d = dojazd(dane, oferta["z"], dni, osoby)
    if d is None:
        return None
    bagaz, transfer = koszty_stale(dane, oferta["do"], osoby)
    lot = oferta["cena_za_osobe"] * osoby
    transport = lot + d[0] + bagaz + transfer
    hotel = nocleg.get("cena") if nocleg else None
    return {"osoby": osoby, "lot": round(lot, 2), "dojazd": d[0], "dojazd_jak": d[1]["sposob"],
            "dojazd_min": d[1].get("czas_min"), "bagaz": bagaz, "transfer": transfer,
            "transport": round(transport, 2), "nocleg": hotel,
            "razem": round(transport + (hotel or 0), 2)}


def typowy_koszt(cel, mediany, dane, wylot, powrot):
    """Typical door-to-door transport cost to `cel` on these dates: the route's median fare
    per person from each airport in reach ({origin: zł}), plus its ground trip, baggage and
    transfer; the cheapest origin wins. Returns (zł, origin) or None without any median."""
    osoby = dane.get("osoby", 2)
    dni = doby(wylot, powrot)
    bagaz, transfer = koszty_stale(dane, cel, osoby)
    najlepszy = None
    for z, mediana in mediany.items():
        d = dojazd(dane, z, dni, osoby)
        if d is None or not mediana or mediana <= 0:
            continue
        k = round(mediana * osoby + d[0] + bagaz + transfer, 2)
        if najlepszy is None or k < najlepszy[0]:
            najlepszy = (k, z)
    return najlepszy


def ocen(oferta, mediany, dane, nocleg=None):
    """Is the offer a proposal? Returns the cost parts plus typowo, typowo_z, oszczednosc,
    procent, ok and powod (why not, in Polish, for the logs)."""
    k = koszt(oferta, dane, nocleg)
    if k is None:
        return {"ok": False, "powod": f"nieznane lotnisko wylotu {oferta.get('z')}"}
    wynik = dict(k, oferta=oferta)
    if not termin_ok(oferta["wylot"], oferta["powrot"]):
        return dict(wynik, ok=False, powod="termin poza weekendem")
    typ = typowy_koszt(oferta["do"], mediany, dane, oferta["wylot"], oferta["powrot"])
    if typ is None:
        return dict(wynik, ok=False, powod="brak typowej ceny trasy")
    oszcz = round(typ[0] - k["transport"], 2)
    procent = oszcz / typ[0]
    wynik.update(typowo=typ[0], typowo_z=typ[1], oszczednosc=oszcz, procent=round(procent, 3))
    if procent < PROG or oszcz < MIN_OSZCZEDNOSC:
        return dict(wynik, ok=False, powod=f"taniej tylko o {round(100 * procent)}% ({round(oszcz)} zł)")
    return dict(wynik, ok=True, powod="")


def wybierz(oferty, mediany, dane, noclegi=None, ile=MAX_PROPOZYCJI):
    """The best proposals: one per destination city, the biggest saving first. `mediany`:
    {destination: {origin: median fare per person}}; `noclegi`: {offer index: nocleg}."""
    noclegi = noclegi or {}
    dobre = [w for i, o in enumerate(oferty)
             for w in [ocen(o, mediany.get(o["do"], {}), dane, noclegi.get(i))] if w["ok"]]
    dobre.sort(key=lambda w: (-w["oszczednosc"], w["razem"]))
    wynik, miasta = [], set()
    for w in dobre:
        miasto = w["oferta"].get("miasto") or w["oferta"]["do"]
        if miasto not in miasta:
            miasta.add(miasto)
            wynik.append(w)
    return wynik[:ile]


def zapisz(stan, propozycje, now, mediany=None):
    """Write stan/city-break.json (the engine's output, read by sekcja()). `mediany`: the
    candidates' route medians, so the hotel step (noclegi.py) can score them again."""
    sciezka = os.path.join(stan, PLIK_PROPOZYCJI)
    dane = {"ts": now, "propozycje": propozycje}
    if mediany is not None:
        dane["mediany"] = mediany
    with open(sciezka + ".part", "w", encoding="utf-8") as f:
        json.dump(dane, f, ensure_ascii=False, indent=1)
    os.replace(sciezka + ".part", sciezka)


def _zl(v):
    return f"{round(v):,}".replace(",", " ") + " zł"


def _dzien(d):
    d = _data(d)
    return f"{DNI[d.weekday()]} {d:%d.%m}"


DOJAZDY_NAZWY = {"WRO": "Wrocławia", "KTW": "Katowic", "POZ": "Poznania", "KRK": "Krakowa",
                 "BER": "Berlina", "PRG": "Pragi"}


def linie(p):
    """Summary lines for one proposal: the trip, the parts of the total and, when the hotel
    step found one (HOM-283), the hotel with its district and link."""
    o = p["oferta"]
    gdzie = o.get("miasto") or o["do"]
    noce = (_data(o["powrot"]) - _data(o["wylot"])).days
    skad = DOJAZDY_NAZWY.get(o["z"], o["z"])
    pierwsza = (f"• {gdzie} ({o['do']}), {_dzien(o['wylot'])}–{_dzien(o['powrot'])}, z {skad}: "
                f"{_zl(p['razem'])} dla {p['osoby']} os. (typowo {_zl(p['typowo'] + p['nocleg'])}, "
                f"taniej o {_zl(p['oszczednosc'])}, {round(100 * p['procent'])}%)")
    czesci = [f"lot {p['osoby']} × {_zl(o['cena_za_osobe'])}"
              + (f" {o['przewoznik']}" if o.get("przewoznik") else ""),
              f"dojazd {_zl(p['dojazd'])} ({p['dojazd_jak']})", f"bagaż {_zl(p['bagaz'])}",
              f"transfer {_zl(p['transfer'])}", f"nocleg {noce} n. {_zl(p['nocleg'])}"]
    out = [pierwsza, "  " + " · ".join(czesci)]
    h = p.get("hotel")
    if isinstance(h, dict) and h.get("nazwa") and h.get("link"):
        gdzie_h = f", {h['dzielnica']}" if h.get("dzielnica") else ""
        szac = "" if h.get("sprawdzona") else " (cena szacunkowa)"
        out.append(f"  🏨 {h['nazwa']}{gdzie_h}{szac}: {h['link']}")
    return out


def sekcja(stan, now):
    """The weekly summary section: (header, lines) or None. Only fresh proposals with a hotel:
    a flight without a hotel and dates is not a proposal (owner, 2026-11-12)."""
    try:
        with open(os.path.join(stan, PLIK_PROPOZYCJI), encoding="utf-8") as f:
            dane = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(dane, dict) or not isinstance(dane.get("ts"), (int, float)) \
            or now - dane["ts"] > WAZNOSC:
        return None
    lines = []
    for p in dane.get("propozycje") or []:
        try:
            if isinstance(p, dict) and p.get("ok") and isinstance(p.get("nocleg"), (int, float)):
                lines += linie(p)
                if sum(1 for x in lines if x.startswith("•")) >= MAX_PROPOZYCJI:
                    break   # the engine keeps more candidates than the summary shows
        except (KeyError, TypeError, ValueError):
            continue   # a malformed entry never breaks the summary
    if not lines:
        return None
    n = sum(1 for x in lines if x.startswith("•"))
    return f"✈️ City break ({n})", lines


def tabela_dojazdow(dane, noce=3):
    """Text table: the cheapest ground trip to each airport for a stay of `noce` nights."""
    out = [f"Dojazd z Wrocławia i powrót, {dane.get('osoby', 2)} os., {noce} noce "
           f"(sprawdzono {dane.get('sprawdzono', '?')}):"]
    for kod in dane["lotniska"]:
        zl, o = dojazd(dane, kod, noce + 1)
        out.append(f"  {kod} {_zl(zl):>9}  {o['sposob']} (ok. {o.get('czas_min', '?')} min)")
    return out


def main(argv):
    if len(argv) >= 1 and argv[0] == "dojazdy":
        noce = int(argv[argv.index("--noce") + 1]) if "--noce" in argv else 3
        print("\n".join(tabela_dojazdow(wczytaj_dojazdy(), noce)))
        return 0
    print(__doc__.strip().splitlines()[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
