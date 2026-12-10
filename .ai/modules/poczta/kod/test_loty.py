#!/usr/bin/env python3
"""Unit tests for loty.py (HOM-282). Run: python3 .ai/modules/poczta/kod/test_loty.py
No network: requests go to a fake that answers in the Travelpayouts v3 format."""
import datetime
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import loty  # noqa: E402
import wyjazdy  # noqa: E402
from test_wyjazdy import DANE  # noqa: E402

# Monday 2026-11-16 08:00 local: the first month asked is November (16 + 5 days).
NOW = time.mktime((2026, 11, 16, 8, 0, 0, 0, 0, -1))
KIERUNKI = [{"kod": "LIS", "miasto": "Lizbona"}, {"kod": "ROM", "miasto": "Rzym"}]


def bilet(wylot, powrot, cena, do="LIS", z="WRO", **kw):
    """One ticket as prices_for_dates returns it."""
    t = {"origin": z, "destination": do, "origin_airport": z, "destination_airport": do,
         "price": cena, "airline": "W6", "flight_number": "1234",
         "departure_at": f"{wylot}T06:10:00+01:00", "return_at": powrot and f"{powrot}T21:40:00+00:00",
         "transfers": 0, "return_transfers": 0, "duration": 500, "link": f"/search/{z}{do}?t=1"}
    t.update(kw)
    return t


def weekendy(od, ile):
    """`ile` Thursday→Sunday pairs from the Thursday on or after `od`."""
    d = datetime.date.fromisoformat(od)
    d += datetime.timedelta(days=(3 - d.weekday()) % 7)
    return [((d + datetime.timedelta(weeks=i)).isoformat(),
             (d + datetime.timedelta(weeks=i, days=3)).isoformat()) for i in range(ile)]


class FakeApi:
    """Answers per (origin, destination, month); records the URLs and headers it saw."""

    def __init__(self, trasy, kod=None):
        self.trasy, self.kod, self.urle, self.tokeny = trasy, kod, [], []

    def __call__(self, url, token):
        self.urle.append(url)
        self.tokeny.append(token)
        if self.kod:
            raise self.kod
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        data = [t for t in self.trasy.get((q["origin"], q["destination"]), [])
                if t["departure_at"].startswith(q["departure_at"])]
        return {"success": True, "data": data, "currency": "pln"}


class Pure(unittest.TestCase):
    def test_months_roll_over_the_year(self):
        self.assertEqual(loty.miesiace(NOW), ["2026-11", "2026-12", "2027-01"])
        late = time.mktime((2026, 11, 28, 8, 0, 0, 0, 0, -1))   # +5 days = December
        self.assertEqual(loty.miesiace(late), ["2026-12", "2027-01", "2027-02"])

    def test_url_has_no_token_and_asks_for_direct_round_trips(self):
        url = loty.adres("KTW", "LIS", "2026-12")
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.assertTrue(url.startswith(loty.API))
        self.assertEqual((q["direct"], q["one_way"], q["currency"], q["departure_at"]),
                         ("true", "false", "pln", "2026-12"))
        self.assertNotIn("token", url)

    def test_shipped_destinations_load(self):
        k = loty.wczytaj_kierunki()
        self.assertGreaterEqual(len(k), 10)
        self.assertTrue(all(len(x["kod"]) == 3 and x["miasto"] for x in k))
        n = len(wyjazdy.wczytaj_dojazdy()["lotniska"]) * len(k) * loty.MIESIACE
        self.assertLessEqual(n, loty.MAX_ZAPYTAN)   # one run covers every route

    def test_fetch_keeps_only_used_fields_and_rejects_failures(self):
        api = FakeApi({("WRO", "LIS"): [bilet("2026-12-10", "2026-12-13", 300)]})
        b = loty.pobierz("WRO", "LIS", "2026-12", "tajny", api)
        self.assertEqual(api.tokeny, ["tajny"])
        self.assertEqual(set(b[0]), set(loty.POLA))
        with self.assertRaises(ValueError):
            loty.pobierz("WRO", "LIS", "2026-12", "t", lambda u, t: {"success": False, "error": "x"})

    def test_offers_skip_one_way_transfers_and_too_soon(self):
        lis = KIERUNKI[0]
        b = [bilet("2026-12-10", "2026-12-13", 300),
             bilet("2026-12-10", None, 150),                         # one way
             bilet("2026-12-10", "2026-12-13", 200, transfers=1),    # not direct
             bilet("2026-11-19", "2026-11-22", 100),                 # before od_dnia
             bilet("2026-12-10", "2026-12-13", 0),                   # no price
             bilet("2026-12-17", "2026-12-20", 350, destination_airport=None, airline="ZZ")]
        o = loty.oferty(b, "WRO", lis, "2026-11-21")
        self.assertEqual([x["cena_za_osobe"] for x in o], [300, 350])
        self.assertEqual(o[0], {"z": "WRO", "do": "LIS", "miasto": "Lizbona",
                                "wylot": "2026-12-10", "powrot": "2026-12-13",
                                "cena_za_osobe": 300.0, "przewoznik": "Wizz Air",
                                "link": "https://www.aviasales.com/search/WROLIS?t=1"})
        self.assertEqual((o[1]["do"], o[1]["przewoznik"]), ("LIS", "ZZ"))   # city code, raw code

    def test_city_code_resolves_to_the_airport_flown_to(self):
        o = loty.oferty([bilet("2026-12-10", "2026-12-13", 200, do="ROM",
                               destination_airport="CIA")], "WRO", KIERUNKI[1], "2026-11-21")
        self.assertEqual((o[0]["do"], o[0]["miasto"]), ("CIA", "Rzym"))

    def test_medians_prefer_weekend_trips_and_need_samples(self):
        wk = weekendy("2026-12-01", 5)
        oferty = [{"z": "WRO", "do": "LIS", "wylot": w, "powrot": p, "cena_za_osobe": c}
                  for (w, p), c in zip(wk, [500, 600, 700, 800, 900])]
        # midweek trips are cheaper, but there are enough weekend ones: they set the median
        oferty += [{"z": "WRO", "do": "LIS", "wylot": "2026-12-01", "powrot": "2026-12-03",
                    "cena_za_osobe": 100}] * 4
        oferty += [{"z": "KTW", "do": "LIS", "wylot": w, "powrot": p, "cena_za_osobe": 300}
                   for w, p in wk[:4]]                                           # too few
        self.assertEqual(loty.mediany(oferty), {"LIS": {"WRO": 700}})
        midweek = [dict(o, wylot="2026-12-01", powrot="2026-12-03") for o in oferty[:5]]
        self.assertEqual(loty.mediany(midweek), {"LIS": {"WRO": 700}})          # fallback: all


class Run(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.stan = self.tmpdir.name
        # WRO→LIS: ten weekends at 900 zł (the typical fare); KTW→LIS: one at 400 zł among
        # five at 800. ROM: typical prices only, so no candidate.
        wk = weekendy("2026-12-01", 10)
        self.trasy = {
            ("WRO", "LIS"): [bilet(w, p, 900) for w, p in wk],
            ("KTW", "LIS"): [bilet(wk[1][0], wk[1][1], 400, z="KTW")]
                            + [bilet(w, p, 800, z="KTW") for w, p in wk[2:7]],
            ("WRO", "ROM"): [bilet(w, p, 500, do="ROM", destination_airport="FCO") for w, p in wk],
        }
        self.czekaj = mock.Mock()

    def tearDown(self):
        self.tmpdir.cleanup()

    def run_(self, api, now=NOW, **kw):
        return loty.przebieg(self.stan, now, "t", api, self.czekaj, DANE, KIERUNKI, **kw)

    def test_finds_the_cheap_weekend_and_writes_candidates(self):
        api = FakeApi(self.trasy)
        w = self.run_(api)
        n = len(DANE["lotniska"]) * len(KIERUNKI) * loty.MIESIACE
        self.assertEqual((w["zapytania"], w["z_pamieci"], w["bledy"]), (n, 0, 0))
        self.assertEqual(self.czekaj.call_count, n - 1)
        self.assertNotIn("blad", w)
        self.assertEqual(w["kandydaci"], 1)
        with open(os.path.join(self.stan, wyjazdy.PLIK_PROPOZYCJI), encoding="utf-8") as f:
            zapis = json.load(f)
        self.assertEqual(set(zapis["mediany"]["LIS"]), {"KTW", "WRO"})   # for the hotel step
        p = zapis["propozycje"][0]
        self.assertEqual((p["oferta"]["z"], p["oferta"]["do"], p["oferta"]["cena_za_osobe"]),
                         ("KTW", "LIS", 400))
        self.assertTrue(p["ok"])
        self.assertIsNone(wyjazdy.sekcja(self.stan, NOW))   # no hotel yet: nothing shown

    def test_second_run_uses_the_cache_until_it_expires(self):
        self.run_(FakeApi(self.trasy))
        api = FakeApi(self.trasy)
        w = self.run_(api, NOW + 3600)
        self.assertEqual((w["zapytania"], w["kandydaci"]), (0, 1))
        w = self.run_(api, NOW + loty.PAMIEC_S + 3600)
        self.assertGreater(w["zapytania"], 0)
        with open(os.path.join(self.stan, loty.PAMIEC), encoding="utf-8") as f:
            self.assertTrue(all(v["ts"] == NOW + loty.PAMIEC_S + 3600
                                for v in json.load(f)["wpisy"].values()))   # old entries pruned

    def test_rejected_token_stops_and_keeps_the_old_file(self):
        wyjazdy.zapisz(self.stan, [{"stare": 1}], NOW - 7 * 86400)
        api = FakeApi({}, kod=loty.TokenOdrzucony("HTTP 401"))
        w = self.run_(api)
        self.assertEqual(w["zapytania"], 1)
        self.assertIn("token odrzucony", w["blad"])
        with open(os.path.join(self.stan, wyjazdy.PLIK_PROPOZYCJI), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["propozycje"], [{"stare": 1}])

    def test_mostly_failing_run_is_an_error(self):
        w = self.run_(FakeApi({}, kod=OSError("timeout")))
        self.assertEqual(w["bledy"], w["zapytania"])
        self.assertIn("bez odpowiedzi", w["blad"])
        self.assertIn("OSError", w["ostatni_blad"])

    def test_request_limit(self):
        with mock.patch.object(loty, "MAX_ZAPYTAN", 2):
            w = self.run_(FakeApi(self.trasy))
        self.assertEqual(w["zapytania"], 2)
        self.assertEqual(w["pominiete"], len(DANE["lotniska"]) * len(KIERUNKI) * loty.MIESIACE - 2)

    def test_mail_route_is_asked_and_tagged(self):
        wk = weekendy("2026-12-01", 10)
        self.trasy[("KTW", "NAP")] = [bilet(wk[2][0], wk[2][1], 300, do="NAP", z="KTW")] + \
            [bilet(w, p, 900, do="NAP", z="KTW") for w, p in wk[3:9]]
        syg = [{"kod": "NAP", "miasto": "Neapol", "z": ["KTW"], "linia": "Wizz",
                "cena": {"kwota": 89.0, "waluta": "PLN"}}]
        api = FakeApi(self.trasy)
        w = self.run_(api, sygnaly=syg)
        n = len(DANE["lotniska"]) * len(KIERUNKI) * loty.MIESIACE
        self.assertEqual((w["zapytania"], w["z_maili"], w["kandydaci"]), (n + loty.MIESIACE, 1, 2))
        self.assertTrue(all("destination=NAP" not in u or "origin=KTW" in u for u in api.urle))
        with open(os.path.join(self.stan, wyjazdy.PLIK_PROPOZYCJI), encoding="utf-8") as f:
            props = {p["oferta"]["do"]: p for p in json.load(f)["propozycje"]}
        self.assertEqual(props["NAP"]["oferta"]["z_maila"], "Wizz")
        self.assertNotIn("z_maila", props["LIS"]["oferta"])
        self.assertEqual(wyjazdy.z_maila(props["NAP"]["oferta"]), " — z maila Wizz (w temacie 89 zł)")
        self.assertEqual(wyjazdy.z_maila(props["LIS"]["oferta"]), "")

    def test_mail_routes_have_their_own_limit(self):
        syg = [{"kod": "NAP", "miasto": "Neapol", "z": None, "linia": "LOT", "cena": None}]
        with mock.patch.object(loty, "MAX_ZAPYTAN_MAILE", 2):
            w = self.run_(FakeApi(self.trasy), sygnaly=syg)
        n = len(DANE["lotniska"]) * len(KIERUNKI) * loty.MIESIACE
        self.assertEqual(w["zapytania"], n + 2)   # the list is asked in full
        self.assertEqual(w["pominiete"], len(DANE["lotniska"]) * loty.MIESIACE - 2)

    def test_no_token_asks_nothing(self):
        api = FakeApi(self.trasy)
        with mock.patch.object(loty, "TOKEN_PLIK", os.path.join(self.stan, "brak")):
            w = loty.przebieg(self.stan, NOW, None, api, self.czekaj, DANE, KIERUNKI)
        self.assertEqual(w["blad"], "brak-tokenu")
        self.assertEqual(api.urle, [])


# Real subject shapes from the archive (HOM-284), with what the parser must take from them.
TEMATY = [
    ("✈️ Z Gdańska bezpośrednio do Stambułu!", "GDN", ["IST"], None),
    ("Loty w obie strony na trasie Wrocław – Tirana podrożały do 1248 zł. Czas zarezerwować bilety",
     "WRO", ["TIA"], {"kwota": 1248.0, "waluta": "PLN"}),
    ("✈️ NOWOŚĆ! Z Krakowa bezpośrednio do Rzymu, Madrytu i Barcelony!", "KRK", ["ROM", "MAD", "BCN"],
     None),
    ("Z Wawelu pod Wieżę Eiffla – leć z Krakowa do Paryża! ✈️", "KRK", ["PAR"], None),
    ("🌊📸 Kierunek Miesiąca: Porto", None, ["OPO"], None),
    ("Marzysz o słońcu? Wybierz Maltę! ☀️", None, ["MLA"], None),
    ("✈️🏝️ Kierunek Miesiąca: Majorka", None, ["PMI"], None),
    ("🇷🇸 Oferta specjalna na loty do/z Belgradu", None, ["BEG"], None),   # abroad: a destination
    ("Rezerwacja: T6VRTJ. Czas na odprawę. WRO - BLQ", "WRO", ["BLQ"], None),
    ("Czas się odprawić. BLQ-WRO 28/12/2016", None, ["BLQ"], None),
    ("Z Berlina do Lizbony od 1 109,50 zł", "BER", ["LIS"], {"kwota": 1109.5, "waluta": "PLN"}),
    # no city: nothing to add
    ("WARSZAWA MODLIN OD 45 zł", None, [], {"kwota": 45.0, "waluta": "PLN"}),
    ("✈️ SPRAWDŹ! Nowe bezpośrednie loty z Warszawy!", "WAW", [], None),
    ("Loty z Polski już od 13 €!", None, [], {"kwota": 13.0, "waluta": "EUR"}),
    ("Wybierz miejsce standardowe za 9 EURO! 💺✈️", None, [], {"kwota": 9.0, "waluta": "EUR"}),
    ("🔥 Alert biletowy z 11 stycznia 2024", None, [], None),
    ("PINK FRIDAY", None, [], None),
    ("Lataj od 109 zł tego lata ☀️✈️", None, [], {"kwota": 109.0, "waluta": "PLN"}),
    ("Wizz Air electronic invoice  DWAM-16648279  /  GDZZML", None, [], None),
    ("Polskie Linie Lotnicze LOT - Rejestracja konta", None, [], None),
    # city names that are common words count only after a preposition, colon or dash
    ("Split your payment with Kiwi.com", None, [], None),
    ("Kolonie dla dzieci i palmy na plaży", None, [], None),
    ("Sofia poleca porto do deseru", None, [], None),
    ("Leć do Splitu i na Majorkę od 99 zł", None, ["SPU", "PMI"], {"kwota": 99.0, "waluta": "PLN"}),
    ("Kierunek Miesiąca: Sofia", None, ["SOF"], None),
]


def mail(od, temat, ts=NOW):
    return {"od": od, "temat": temat, "ts": ts}


class Signals(unittest.TestCase):
    def test_subjects(self):
        for temat, z, do, cena in TEMATY:
            with self.subTest(temat=temat):
                self.assertEqual(loty.z_tematu(temat), {"z": z, "do": do, "cena": cena})

    def test_city_table_is_consistent(self):
        for kod, (nazwa, wzor) in loty.MIASTA.items():
            self.assertRegex(kod, r"^[A-Z]{3}$")
            self.assertEqual(loty.z_tematu(f"Leć do {nazwa}")["do"],
                             [] if kod in loty.POLSKA else [kod], nazwa)   # the name matches itself
        self.assertTrue(set(loty.LOTNISKA.values()) <= set(loty.MIASTA))
        self.assertTrue(loty.SKAD >= set(DANE["lotniska"]) - {"POZ"})
        for k in loty.wczytaj_kierunki():   # every listed city can come from a subject too
            self.assertIn(k["kod"], loty.MIASTA)

    def test_promo_senders_come_from_the_rule_tree(self):
        with open(os.path.join(HERE, "drzewo-regul.txt"), encoding="utf-8") as f:
            wpisy = {line.strip().lower() for line in f if line.strip() and not line.startswith(" ")}
        for nadawca in loty.NADAWCY_PROMO:
            self.assertIn(nadawca, wpisy)
        jak = {"news@travel.wizznews.com": "Wizz", "noreply@wizznews.com": "Wizz",
               "travel@kiwi.com": "Kiwi", "booking@kiwi.com": None, "a@alertbilecik.pl": "Alert Bilecik",
               "no-reply@mailing.lot.com": "LOT", "x@info.lot.com": "LOT", "x@lot.com": None,
               "x@notwizznews.com": None, "x@wizznews.com.evil.pl": None, "": None}
        for adres, linia in jak.items():
            self.assertEqual(loty.linia_promo(adres), linia, adres)

    def test_signals_from_mail(self):
        maile = [
            mail("LOT <no-reply@mailing.lot.com>", "✈️ Z Gdańska prosto do Paryża", NOW - 86400),
            mail("Wizz Air <news@travel.wizznews.com>", "Z Katowic do Paryża i Neapolu od 89 PLN"),
            mail("Kiwi <travel@kiwi.com>", "Loty na trasie Wrocław – Tirana podrożały do 1248 zł",
                 NOW - 3600),
            mail("Ryanair <x@ryanairemail.pl>", "Z Wrocławia do Bolonii od 46 zł"),   # not a promo sender
            mail("Kumpel <kumpel@gmail.com>", "Lecimy do Rzymu?"),
        ]
        syg = {s["kod"]: s for s in loty.sygnaly(maile, DANE["lotniska"])}
        self.assertEqual(set(syg), {"PAR", "NAP", "TIA"})
        self.assertEqual(syg["PAR"]["linia"], "Wizz")   # the newest mail names it
        self.assertIsNone(syg["PAR"]["z"])               # the older one is from GDN: every origin
        self.assertEqual(syg["NAP"], {"kod": "NAP", "miasto": "Neapol", "z": ["KTW"], "linia": "Wizz",
                                      "cena": {"kwota": 89.0, "waluta": "PLN"}})
        self.assertEqual((syg["TIA"]["z"], syg["TIA"]["linia"]), (["WRO"], "Kiwi"))
        with mock.patch.object(loty, "MAX_SYGNALOW", 2):
            self.assertEqual([s["kod"] for s in loty.sygnaly(maile, DANE["lotniska"])], ["PAR", "NAP"])

    def test_routes_from_signals(self):
        syg = [{"kod": "NAP", "miasto": "Neapol", "z": ["KTW"], "linia": "Wizz", "cena": None},
               {"kod": "IST", "miasto": "Stambuł", "z": ["GDN"], "linia": "LOT", "cena": None},
               {"kod": "LIS", "miasto": "Lizbona", "z": None, "linia": "LOT", "cena": None}]
        trasy = loty.trasy(DANE["lotniska"], KIERUNKI, syg)
        z_maila = [(z, k["kod"], k["z_maila"]) for z, k, mail in trasy if mail]
        self.assertEqual(z_maila[0], ("KTW", "NAP", "Wizz"))
        self.assertEqual({z for z, kod, _ in z_maila if kod == "IST"}, set(DANE["lotniska"]))
        self.assertNotIn("LIS", [kod for _, kod, _ in z_maila])   # already on the list
        self.assertEqual(len(trasy), len(DANE["lotniska"]) * (len(KIERUNKI) + 1) + 1)

    def test_promo_mail_from_the_database(self):
        import sqlite3
        db = sqlite3.connect(":memory:")
        db.execute("CREATE TABLE maile (klucz TEXT, od TEXT, temat TEXT, ts REAL, etykieta TEXT)")
        db.executemany("INSERT INTO maile VALUES (?, ?, ?, ?, ?)", [
            ("1", "LOT <no-reply@mailing.lot.com>", "Kierunek Miesiąca: Porto", NOW - 86400, "szum"),
            ("2", "LOT <no-reply@info.lot.com>", "Twój bilet do Rzymu", NOW - 86400, "podroze"),
            ("3", "Wizz <a@wizznews.com>", "Kierunek: Malta", NOW - 30 * 86400, "szum"),
            ("4", "Bank <a@bank.pl>", "Lokata w Lizbonie", NOW, "informacja"),
        ])
        self.assertEqual(loty.maile_promo(db, NOW), [
            {"od": "LOT <no-reply@mailing.lot.com>", "temat": "Kierunek Miesiąca: Porto",
             "ts": NOW - 86400}])


class Section(unittest.TestCase):
    def test_summary_shows_at_most_three_of_the_candidates(self):
        with tempfile.TemporaryDirectory() as stan:
            p = {"ok": True, "nocleg": 600, "osoby": 2, "razem": 1930, "typowo": 2094,
                 "oszczednosc": 764, "procent": 0.36, "dojazd": 260, "dojazd_jak": "pociąg",
                 "bagaz": 150, "transfer": 120,
                 "oferta": {"z": "KTW", "do": "LIS", "miasto": "Lizbona", "wylot": "2026-12-10",
                            "powrot": "2026-12-13", "cena_za_osobe": 400}}
            wyjazdy.zapisz(stan, [p] * 6, NOW)
            naglowek, lines = wyjazdy.sekcja(stan, NOW)
        self.assertEqual(naglowek, "✈️ City break (3)")
        self.assertEqual(len(lines), 6)


if __name__ == "__main__":
    unittest.main()
