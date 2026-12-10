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

Mail signals (HOM-284): promo mail from airline senders in the rule tree (NADAWCY_PROMO)
adds routes for one run. Only the subject is read, and only locally: city names or airport
codes (MIASTA, LOTNISKA) and a price. A city outside kierunki.json becomes an extra destination
for that run (from the origin named in the subject when it is in reach, else from every origin),
with its own request budget MAX_ZAPYTAN_MAILE; offers on it carry "z_maila" (the airline), so the
summary says „z maila Wizz”. The mail offer itself is never a proposal: the route goes through
the same fares, medians and scoring as the list.

CLI: python3 loty.py raz   one run now; prints the summary and the candidates
"""
import contextlib
import datetime
import email.utils
import json
import os
import re
import sqlite3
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
MAX_ZAPYTAN_MAILE = 60          # extra requests per run for routes from mail (HOM-284)
SYGNALY_DNI = 14                # promo mail this recent counts
MAX_SYGNALOW = 6                # extra destinations per run, newest mail first

# Promo senders, as in .ai/modules/poczta/kod/drzewo-regul.txt (a test checks): an entry with "@" is one
# address, else the domain and its subdomains. Value: the name in „z maila …”.
NADAWCY_PROMO = {"wizznews.com": "Wizz", "travel@kiwi.com": "Kiwi", "alertbilecik.pl": "Alert Bilecik",
                 "mailing.lot.com": "LOT", "info.lot.com": "LOT"}

# Cities a subject may name: IATA city code → (name for the summary, regex of its Polish forms).
# Polish cities are origins only (never a destination); the ones in dojazdy.json are in reach.
MIASTA = {
    # Poland
    "WRO": ("Wrocław", r"wrocław\w*|wroclaw\w*"), "KTW": ("Katowice", r"katowic\w*"),
    "POZ": ("Poznań", r"poznań|poznani\w*|poznan\w*"), "KRK": ("Kraków", r"krak[oó]w\w*"),
    "WAW": ("Warszawa", r"warszaw\w*|modlin\w*"), "GDN": ("Gdańsk", r"gdańsk\w*|gdansk\w*"),
    "LUZ": ("Lublin", r"lublin\w*"), "RZE": ("Rzeszów", r"rzesz[oó]w\w*"),
    "SZZ": ("Szczecin", r"szczecin\w*"), "BZG": ("Bydgoszcz", r"bydgoszcz\w*"),
    "LCJ": ("Łódź", r"łódź|łodzi"), "OSZ": ("Olsztyn", r"olsztyn\w*|szymany"),
    # Abroad
    "BER": ("Berlin", r"berlin\w*"), "PRG": ("Praga", r"prag[aię]|prad[zy]e"),
    "LIS": ("Lizbona", r"lizbon\w*"), "OPO": ("Porto", r"porto"), "FAO": ("Faro", r"faro"),
    "BCN": ("Barcelona", r"barcelon\w*"), "MAD": ("Madryt", r"madryt\w*|madryc\w*"),
    "AGP": ("Malaga", r"malag\w*"), "VLC": ("Walencja", r"walencj\w*|valencia"),
    "PMI": ("Palma", r"palm[aęiy]|majork\w*|majorce"), "ALC": ("Alicante", r"alicante"),
    "SVQ": ("Sewilla", r"sewill\w*"), "TCI": ("Teneryfa", r"teneryf\w*"),
    "LPA": ("Gran Canaria", r"gran canari\w*"),
    "ROM": ("Rzym", r"rzym\w*"), "MIL": ("Mediolan", r"mediolan\w*"),
    "NAP": ("Neapol", r"neapol\w*"), "VCE": ("Wenecja", r"wenecj\w*"),
    "BLQ": ("Bolonia", r"boloni\w*|bologna"), "PSA": ("Piza", r"piz[aęy]|pizie"),
    "FLR": ("Florencja", r"florencj\w*"), "BRI": ("Bari", r"bari"),
    "CTA": ("Katania", r"katani\w*"), "PMO": ("Palermo", r"palermo"), "TRN": ("Turyn", r"turyn\w*"),
    "PAR": ("Paryż", r"pary[żz]\w*"), "NCE": ("Nicea", r"nice[aięe]"),
    "MRS": ("Marsylia", r"marsyli\w*"), "LYS": ("Lyon", r"lyon\w*"),
    "LON": ("Londyn", r"londyn\w*"), "MAN": ("Manchester", r"manchester\w*"),
    "LPL": ("Liverpool", r"liverpool\w*"), "EDI": ("Edynburg", r"edynburg\w*"),
    "GLA": ("Glasgow", r"glasgow"), "DUB": ("Dublin", r"dublin\w*"),
    "AMS": ("Amsterdam", r"amsterdam\w*"), "EIN": ("Eindhoven", r"eindhoven\w*"),
    "BRU": ("Bruksela", r"bruksel\w*"), "CPH": ("Kopenhaga", r"kopenhag\w*"),
    "OSL": ("Oslo", r"oslo"), "STO": ("Sztokholm", r"sztokholm\w*"),
    "HEL": ("Helsinki", r"helsin\w*"), "RIX": ("Ryga", r"ryg[aię]|rydze"),
    "TLL": ("Tallin", r"tallin\w*"), "VNO": ("Wilno", r"wiln\w*"),
    "REK": ("Reykjavik", r"reykjav[ií]k\w*|rejkiawik\w*"),
    "VIE": ("Wiedeń", r"wiede[ńn]|wiedni\w*"), "BUD": ("Budapeszt", r"budapeszt\w*"),
    "MUC": ("Monachium", r"monachium"), "FRA": ("Frankfurt", r"frankfurt\w*"),
    "HAM": ("Hamburg", r"hamburg\w*"), "CGN": ("Kolonia", r"koloni\w*"),
    "GVA": ("Genewa", r"genew\w*"), "ZRH": ("Zurych", r"zurych\w*"),
    "ATH": ("Ateny", r"aten\w*"), "SKG": ("Saloniki", r"salonik\w*"),
    "MLA": ("Malta", r"malt[aęy]|malcie"), "LCA": ("Larnaka", r"larnak\w*"),
    "PFO": ("Pafos", r"pafos\w*"), "IST": ("Stambuł", r"stambu\w*|istanbul"),
    "TIA": ("Tirana", r"tiran\w*"), "SOF": ("Sofia", r"sofi[aięą]"),
    "BUH": ("Bukareszt", r"bukareszt\w*"), "BEG": ("Belgrad", r"belgrad\w*"),
    "SKP": ("Skopje", r"skopje"), "SPU": ("Split", r"split\w*"),
    "DBV": ("Dubrownik", r"dubrownik\w*"), "ZAG": ("Zagrzeb", r"zagrzeb\w*"),
    "KUT": ("Kutaisi", r"kutaisi"), "TBS": ("Tbilisi", r"tbilisi"), "TLV": ("Tel Awiw", r"tel awiw\w*"),
}
POLSKA = {"WRO", "KTW", "POZ", "KRK", "WAW", "GDN", "LUZ", "RZE", "SZZ", "BZG", "LCJ", "OSZ"}
SKAD = POLSKA | {"BER", "PRG"}   # an origin is one of these; "do/z Belgradu" is a destination
# Airport codes a subject may write (upper case, e.g. "WRO-BLQ") → city code.
LOTNISKA = dict({k: k for k in MIASTA}, FCO="ROM", CIA="ROM", BGY="MIL", MXP="MIL", LIN="MIL",
                CDG="PAR", ORY="PAR", BVA="PAR", LHR="LON", LGW="LON", STN="LON", LTN="LON",
                SAW="IST", WMI="WAW", ARN="STO", NYO="STO", CRL="BRU", TFS="TCI", TFN="TCI",
                OTP="BUH", TSF="VCE", CIY="ROM")
_MIASTO = re.compile(r"(?<!\w)(?:" + "|".join(f"(?P<{k}>{w})" for k, (_, w) in MIASTA.items())
                     + r")(?!\w)", re.IGNORECASE)
_KOD = re.compile(r"(?<!\w)([A-Z]{3})(?![\w])")
_TRASA = re.compile(r"^\s*(?:-|–|—|→|>|/)\s*$")      # what stands between "A – B"
_Z = re.compile(r"(?:^|\W)(?:z|ze|from)\s+$", re.IGNORECASE)
# City names that are also common words ("Split your payment", "Kolonie dla dzieci", "Palmy i
# słońce", "Porto" wine, "Sofia" a name): they count only after a preposition, a colon or a dash.
NIEJEDNOZNACZNE = ("split", "koloni", "palm", "porto", "sofi")
_PRZYIMEK = re.compile(r"(?:(?:^|\W)(?:do|z|ze|w|we|na|to|from|in)|[:–—-])\s*$", re.IGNORECASE)
_CENA = re.compile(r"(\d{1,3}(?:[ \u00a0]\d{3})*|\d+)(?:[.,](\d{1,2}))?\s*(zł|pln|€|eur(?:o)?)(?!\w)",
                   re.IGNORECASE)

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


def linia_promo(adres):
    """The airline name for a promo sender address (lower case), or None."""
    adres = (adres or "").strip().lower()
    domena = adres.rpartition("@")[2]
    for wpis, nazwa in NADAWCY_PROMO.items():
        if ("@" in wpis and adres == wpis) or ("@" not in wpis and domena
                                                and (domena == wpis or domena.endswith("." + wpis))):
            return nazwa
    return None


def z_tematu(temat):
    """{"z": origin city code or None, "do": [destination city codes], "cena": {"kwota", "waluta"}
    or None} from one subject. Origin: a city after "z"/"ze", or the left side of "A – B" / "A-B".
    The origin is a Polish city, Berlin or Prague (SKAD); Polish cities are never destinations."""
    temat = temat or ""
    trafienia = [(m.start(), m.end(), m.lastgroup) for m in _MIASTO.finditer(temat)
                 if not m.group(0).lower().startswith(NIEJEDNOZNACZNE)
                 or _PRZYIMEK.search(temat[:m.start()])]
    trafienia += [(m.start(), m.end(), LOTNISKA[m.group(1)]) for m in _KOD.finditer(temat)
                  if m.group(1) in LOTNISKA]
    trafienia.sort()
    z = None
    for i, (a, b, kod) in enumerate(trafienia):
        przed = temat[:a]
        para = i + 1 < len(trafienia) and _TRASA.match(temat[b:trafienia[i + 1][0]])
        if kod in SKAD and (_Z.search(przed) or para):
            z = kod
            break
    do = []
    for _, _, kod in trafienia:
        if kod != z and kod not in POLSKA and kod not in do:
            do.append(kod)
    cena = None
    m = _CENA.search(temat)
    if m:
        kwota = float(re.sub(r"\D", "", m.group(1)) + (f".{m.group(2)}" if m.group(2) else ""))
        waluta = "EUR" if m.group(3).lower() in ("€", "eur", "euro") else "PLN"
        cena = {"kwota": kwota, "waluta": waluta}
    return {"z": z, "do": do, "cena": cena}


def sygnaly(maile, lotniska):
    """Extra routes from promo mail: [{"kod", "miasto", "z": [origins] or None (= every origin),
    "linia", "cena"}], newest mail first, at most MAX_SYGNALOW destinations. `maile`: rows with
    "od" (From header), "temat" and "ts"; `lotniska`: the origins in reach (dojazdy.json), a
    subject's origin outside them (Gdańsk) means every origin. Nothing of the mail leaves this function but the
    codes, the city name, the airline and the price."""
    out = {}
    for m in sorted(maile, key=lambda r: -(r.get("ts") or 0)):
        linia = linia_promo(email.utils.parseaddr(m.get("od") or "")[1])
        if not linia:
            continue
        t = z_tematu(m.get("temat"))
        if t["z"] not in lotniska:
            t["z"] = None
        for kod in t["do"]:
            if kod in out:   # an older mail on the same city: widen the origins only
                stare = out[kod]["z"]
                out[kod]["z"] = None if stare is None or t["z"] is None \
                    else stare + [t["z"]] * (t["z"] not in stare)
                continue
            if len(out) < MAX_SYGNALOW:
                out[kod] = {"kod": kod, "miasto": MIASTA[kod][0], "z": t["z"] and [t["z"]],
                            "linia": linia, "cena": t["cena"]}
    return list(out.values())


def maile_promo(db, now):
    """Rows {"od", "temat", "ts"} of odsiew.db mail from the last SYGNALY_DNI days from the promo
    senders, without own bookings (label podroze). `db`: an sqlite3 connection to odsiew.db."""
    wiersze = db.execute("SELECT od, temat, ts FROM maile WHERE ts >= ? AND temat IS NOT NULL "
                         "AND COALESCE(etykieta, '') != 'podroze'", (now - SYGNALY_DNI * 86400,))
    out = []
    for od, temat, ts in wiersze:
        if linia_promo(email.utils.parseaddr(od or "")[1]):
            out.append({"od": od, "temat": temat, "ts": ts})
    return out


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
        if kierunek.get("z_maila"):   # HOM-284: the route came from a promo mail
            o["z_maila"] = kierunek["z_maila"]
            if kierunek.get("cena_w_mailu"):
                o["cena_w_mailu"] = kierunek["cena_w_mailu"]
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


def trasy(lotniska, kierunki, sygnaly=None):
    """[(origin, destination dict, from mail)]: every origin × every listed city, then the mail
    routes (HOM-284) for cities not on the list, each from its own origins."""
    out = [(z, k, False) for z in lotniska for k in kierunki]
    znane = {k["kod"] for k in kierunki}
    for s in sygnaly or []:
        if s["kod"] in znane or s["kod"] in lotniska:
            continue
        k = {"kod": s["kod"], "miasto": s["miasto"], "z_maila": s["linia"]}
        if s.get("cena"):
            k["cena_w_mailu"] = s["cena"]
        skad = [z for z in s["z"] or [] if z in lotniska] or list(lotniska)   # GDN: from all
        out += [(z, k, True) for z in skad]
    return out


def przebieg(stan=None, now=None, token=None, get=None, czekaj=time.sleep, dane=None,
             kierunki=None, sygnaly=None):
    """One weekly run. Writes stan/city-break.json with the candidates (no hotel yet) unless
    the run failed; returns a summary for odsiew's state file. blad="brak-tokenu" when the
    token file is missing (nothing was asked). `sygnaly`: extra routes from promo mail
    (sygnaly(), HOM-284), asked within MAX_ZAPYTAN_MAILE."""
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
    lista = trasy(dane["lotniska"], kierunki, sygnaly)
    if sygnaly is not None:
        wynik["z_maili"] = len({k["kod"] for _, k, mail in lista if mail})
    pule = {False: 0, True: 0}   # requests sent: list routes, mail routes
    wszystkie, blad = [], None
    for z, k, mail in lista:
        for m in miesiace(now):
            klucz = f"{z}-{k['kod']}-{m}"
            wpis = pamiec["wpisy"].get(klucz)
            if isinstance(wpis, dict) and now - wpis.get("ts", 0) <= PAMIEC_S:
                wynik["z_pamieci"] += 1
                bilety = wpis.get("dane") or []
            elif pule[mail] >= (MAX_ZAPYTAN_MAILE if mail else MAX_ZAPYTAN):
                wynik["pominiete"] += 1
                continue
            else:
                if wynik["zapytania"]:
                    czekaj(PRZERWA)
                wynik["zapytania"] += 1
                pule[mail] += 1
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
        try:   # read-only: the mail signals (HOM-284); without the database the list alone
            with contextlib.closing(sqlite3.connect(
                    f"file:{os.path.join(STAN, 'odsiew.db')}?mode=ro", uri=True)) as db:
                syg = sygnaly(maile_promo(db, time.time()), wyjazdy.wczytaj_dojazdy()["lotniska"])
        except sqlite3.Error:
            syg = None
        wynik = przebieg(sygnaly=syg)
        print(json.dumps(wynik, ensure_ascii=False))
        if not wynik.get("blad"):
            with open(os.path.join(STAN, wyjazdy.PLIK_PROPOZYCJI), encoding="utf-8") as f:
                for p in json.load(f)["propozycje"]:
                    o = p["oferta"]
                    print(f"  {o['miasto']} ({o['do']}) {o['wylot']}–{o['powrot']} z {o['z']}: "
                          f"{o['cena_za_osobe']} zł/os., transport {p['transport']} zł, "
                          f"typowo {p['typowo']} zł z {p['typowo_z']}, taniej o {p['oszczednosc']} zł"
                          + wyjazdy.z_maila(o))
        return 1 if wynik.get("blad") else 0
    print(__doc__.strip().splitlines()[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
