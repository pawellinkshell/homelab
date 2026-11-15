#!/usr/bin/env python3
"""City break fares from Travelpayouts (HOM-282).

Once a week (odsiew.py's loop, or `loty.py raz` by hand) this asks the Aviasales Data API
(prices_for_dates) for direct return flights from every airport in reach of Wrocław
(dojazdy.json) to every destination city (kierunki.json), month by month for MIESIACE months.
From the answers it builds offers, the median fare of each route (destination airport, origin)
as the typical price, and scores the offers with wyjazdy.wybierz(). The best KANDYDACI go to
stan/city-break.json without a hotel, with their route medians; wyjazdy.noclegi() (HOM-283) adds
the hotel and the weekly summary shows only candidates with one. Only airport codes and months leave home. Nothing is ever bought.

The token is read from a file (TOKEN_PLIK, never in the repo) and sent in a header, so it
never lands in a URL or a log. Answers are kept in stan/travelpayouts.json for PAMIEC_S, so
a repeated run in the same week does not ask again; at most MAX_ZAPYTAN requests per run.

CLI: python3 loty.py raz   one run now; prints the summary and the candidates
"""
import datetime
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wyjazdy  # noqa: E402

API = "https://api.travelpayouts.com/aviasales/v3/prices_for_dates"
TOKEN_PLIK = os.environ.get("WYJAZDY_TRAVELPAYOUTS", "/sekrety/travelpayouts")
KIERUNKI_PLIK = os.environ.get("WYJAZDY_KIERUNKI", os.path.join(HERE, "kierunki.json"))
STAN = os.environ.get("ODSIEW_STAN", "/stan")
PAMIEC = "travelpayouts.json"   # in the state folder
PAMIEC_S = 3 * 86400            # an answer is reused for this long
MIESIACE = 3                    # months ahead, the first one counted from now + MIN_DNI
MIN_DNI = 5                     # no trips leaving sooner than this
MAX_ZAPYTAN = 400               # requests per run (6 airports × 20 cities × 3 months = 360)
PRZERWA = 1.0                   # s between requests
MIN_PROBEK = 5                  # fares needed for a route median
KANDYDACI = 6                   # candidates kept for the hotel step (HOM-283)
TIMEOUT = 30

# IATA airline codes seen from these airports; anything else is shown as the code.
LINIE = {"W6": "Wizz Air", "FR": "Ryanair", "RK": "Ryanair UK", "LO": "LOT", "U2": "easyJet",
         "EC": "easyJet", "DS": "easyJet", "LH": "Lufthansa", "EW": "Eurowings", "VY": "Vueling",
         "TP": "TAP", "LX": "Swiss", "OS": "Austrian", "SK": "SAS", "KL": "KLM", "AF": "Air France",
         "IB": "Iberia", "A3": "Aegean", "DY": "Norwegian", "D8": "Norwegian", "HV": "Transavia",
         "TO": "Transavia", "BA": "British Airways", "EI": "Aer Lingus", "AZ": "ITA Airways",
         "QS": "Smartwings", "KM": "KM Malta Airlines", "V7": "Volotea", "FB": "Bulgaria Air",
         "JU": "Air Serbia", "RO": "Tarom", "TK": "Turkish Airlines", "PC": "Pegasus",
         "BT": "airBaltic", "4U": "Eurowings", "X3": "TUIfly", "LS": "Jet2", "UX": "Air Europa"}


class TokenOdrzucony(Exception):
    """Travelpayouts said 401/403: a wrong or revoked token; the run stops."""


def wczytaj_kierunki(plik=None):
    with open(plik or KIERUNKI_PLIK, encoding="utf-8") as f:
        return json.load(f)["kierunki"]


def wczytaj_token(plik=None):
    try:
        with open(plik or TOKEN_PLIK, encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def miesiace(now, ile=MIESIACE):
    """["YYYY-MM", ...]: `ile` months from the month of now + MIN_DNI days."""
    d = datetime.date.fromtimestamp(now) + datetime.timedelta(days=MIN_DNI)
    out = []
    for i in range(ile):
        r, m = divmod(d.month - 1 + i, 12)
        out.append(f"{d.year + r}-{m + 1:02d}")
    return out


def _get(url, token):
    """GET with the token in a header; returns the parsed JSON body."""
    req = urllib.request.Request(url, headers={"X-Access-Token": token,
                                               "Accept-Encoding": "identity",
                                               "User-Agent": "homelab-city-break/1"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise TokenOdrzucony(f"HTTP {e.code}") from None
        raise


def adres(z, do, miesiac):
    """The request URL: direct return flights z → do leaving in `miesiac`, cheapest first.
    No token here: it goes in the X-Access-Token header."""
    q = {"origin": z, "destination": do, "departure_at": miesiac, "one_way": "false",
         "direct": "true", "currency": "pln", "market": "pl", "sorting": "price",
         "limit": "1000", "page": "1"}
    return API + "?" + urllib.parse.urlencode(q)


POLA = ("origin_airport", "destination_airport", "destination", "departure_at", "return_at",
        "price", "airline", "transfers", "return_transfers", "link")


def pobierz(z, do, miesiac, token, get=None):
    """One request; returns the answer's tickets with only the fields used here."""
    odp = (get or _get)(adres(z, do, miesiac), token)
    if not isinstance(odp, dict) or odp.get("success") is False:
        raise ValueError(f"odpowiedź bez sukcesu: {str(odp.get('error') if isinstance(odp, dict) else odp)[:80]}")
    return [{k: t.get(k) for k in POLA} for t in odp.get("data") or [] if isinstance(t, dict)]


def oferty(bilety, z, kierunek, od_dnia):
    """Offers in wyjazdy's shape from one route's tickets: round trips only, no transfers,
    leaving on or after `od_dnia` (ISO date). `do` is the destination airport, so the
    transfer cost and the median belong to the airport actually flown to."""
    out = []
    for t in bilety:
        try:
            wylot, powrot = str(t["departure_at"])[:10], str(t["return_at"] or "")[:10]
            cena = float(t["price"])
        except (KeyError, TypeError, ValueError):
            continue
        if len(powrot) != 10 or wylot < od_dnia or cena <= 0 \
                or (t.get("transfers") or 0) or (t.get("return_transfers") or 0):
            continue
        o = {"z": z, "do": t.get("destination_airport") or t.get("destination") or kierunek["kod"],
             "miasto": kierunek["miasto"], "wylot": wylot, "powrot": powrot,
             "cena_za_osobe": round(cena, 2)}
        if t.get("airline"):
            o["przewoznik"] = LINIE.get(t["airline"], t["airline"])
        if isinstance(t.get("link"), str) and t["link"].startswith("/"):
            o["link"] = "https://www.aviasales.com" + t["link"]
        out.append(o)
    return out


def mediany(wszystkie):
    """{destination airport: {origin: median fare per person}}. Weekend trips (the same shape
    as the proposals) when a route has MIN_PROBEK of them, else all its trips; a route with
    fewer fares has no median and so no proposals."""
    trasy = {}
    for o in wszystkie:
        trasy.setdefault((o["do"], o["z"]), []).append(o)
    out = {}
    for (do, z), lista in trasy.items():
        weekend = [o["cena_za_osobe"] for o in lista if wyjazdy.termin_ok(o["wylot"], o["powrot"])]
        ceny = weekend if len(weekend) >= MIN_PROBEK else [o["cena_za_osobe"] for o in lista]
        if len(ceny) >= MIN_PROBEK:
            out.setdefault(do, {})[z] = round(statistics.median(ceny), 2)
    return out


def _pamiec(stan):
    try:
        with open(os.path.join(stan, PAMIEC), encoding="utf-8") as f:
            p = json.load(f)
        return p if isinstance(p, dict) and isinstance(p.get("wpisy"), dict) else {"wpisy": {}}
    except (OSError, ValueError):
        return {"wpisy": {}}


def _zapisz_pamiec(stan, pamiec, now):
    pamiec["wpisy"] = {k: v for k, v in pamiec["wpisy"].items()
                       if isinstance(v, dict) and now - v.get("ts", 0) <= PAMIEC_S}
    sciezka = os.path.join(stan, PAMIEC)
    with open(sciezka + ".part", "w", encoding="utf-8") as f:
        json.dump(pamiec, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(sciezka + ".part", sciezka)


def przebieg(stan=None, now=None, token=None, get=None, czekaj=time.sleep, dane=None,
             kierunki=None):
    """One weekly run. Writes stan/city-break.json with the candidates (no hotel yet) unless
    the run failed; returns a summary for odsiew's state file. blad="brak-tokenu" when the
    token file is missing (nothing was asked)."""
    stan = stan or STAN
    now = time.time() if now is None else now
    token = token or wczytaj_token()
    if not token:
        return {"ts": now, "blad": "brak-tokenu"}
    dane = dane or wyjazdy.wczytaj_dojazdy()
    kierunki = kierunki or wczytaj_kierunki()
    od_dnia = (datetime.date.fromtimestamp(now) + datetime.timedelta(days=MIN_DNI)).isoformat()
    pamiec = _pamiec(stan)
    wynik = {"ts": now, "zapytania": 0, "z_pamieci": 0, "pominiete": 0, "bledy": 0}
    wszystkie, blad = [], None
    for z in dane["lotniska"]:
        for k in kierunki:
            for m in miesiace(now):
                klucz = f"{z}-{k['kod']}-{m}"
                wpis = pamiec["wpisy"].get(klucz)
                if isinstance(wpis, dict) and now - wpis.get("ts", 0) <= PAMIEC_S:
                    wynik["z_pamieci"] += 1
                    bilety = wpis.get("dane") or []
                elif wynik["zapytania"] >= MAX_ZAPYTAN:
                    wynik["pominiete"] += 1
                    continue
                else:
                    if wynik["zapytania"]:
                        czekaj(PRZERWA)
                    wynik["zapytania"] += 1
                    try:
                        bilety = pobierz(z, k["kod"], m, token, get)
                    except TokenOdrzucony as e:
                        blad = f"token odrzucony ({e})"
                        break
                    except Exception as e:  # noqa: BLE001 - one route; the rest still count
                        wynik["bledy"] += 1
                        wynik["ostatni_blad"] = f"{klucz}: {type(e).__name__}: {e}"[:160]
                        continue
                    pamiec["wpisy"][klucz] = {"ts": now, "dane": bilety}
                wszystkie += oferty(bilety, z, k, od_dnia)
            if blad:
                break
        if blad:
            break
    _zapisz_pamiec(stan, pamiec, now)
    if not blad and wynik["zapytania"] and wynik["bledy"] * 2 >= wynik["zapytania"]:
        blad = f"{wynik['bledy']} z {wynik['zapytania']} zapytań bez odpowiedzi"
    # one offer per route and dates: the cheapest
    najtansze = {}
    for o in wszystkie:
        k = (o["z"], o["do"], o["wylot"], o["powrot"])
        if k not in najtansze or o["cena_za_osobe"] < najtansze[k]["cena_za_osobe"]:
            najtansze[k] = o
    med = mediany(list(najtansze.values()))
    kandydaci = wyjazdy.wybierz(list(najtansze.values()), med, dane, ile=KANDYDACI)
    wynik.update(oferty=len(najtansze), trasy_z_mediana=sum(len(v) for v in med.values()),
                 kandydaci=len(kandydaci))
    if blad:
        wynik["blad"] = blad
    else:
        wyjazdy.zapisz(stan, kandydaci, now,
                       {o["oferta"]["do"]: med.get(o["oferta"]["do"], {}) for o in kandydaci})
    return wynik


def main(argv):
    if argv[:1] == ["raz"]:
        wynik = przebieg()
        print(json.dumps(wynik, ensure_ascii=False))
        if not wynik.get("blad"):
            with open(os.path.join(STAN, wyjazdy.PLIK_PROPOZYCJI), encoding="utf-8") as f:
                for p in json.load(f)["propozycje"]:
                    o = p["oferta"]
                    print(f"  {o['miasto']} ({o['do']}) {o['wylot']}–{o['powrot']} z {o['z']}: "
                          f"{o['cena_za_osobe']} zł/os., transport {p['transport']} zł, "
                          f"typowo {p['typowo']} zł z {p['typowo_z']}, taniej o {p['oszczednosc']} zł")
        return 1 if wynik.get("blad") else 0
    print(__doc__.strip().splitlines()[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
