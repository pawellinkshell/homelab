#!/usr/bin/env python3
"""Unit tests for wyjazdy.py (HOM-172). Run: python3 .ai/modules/poczta/kod/test_wyjazdy.py"""
import datetime
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wyjazdy  # noqa: E402

NOW = 1_800_000_000

# A small table with round numbers, so the expected sums can be worked out by hand.
DANE = {
    "osoby": 2,
    "auto": {"zl_za_km": 1.0},
    "zalozenia": {"bagaz_za_sztuke": 100, "bagaze": 1, "transfer_na_miejscu_za_osobe": 20,
                  "koszt_godziny": 0},
    "lotniska": {
        "WRO": {"opcje": [{"sposob": "autobus", "za_osobe": 5, "czas_min": 40},
                          {"sposob": "auto", "km": 10, "parking_doba": 30}]},
        "KTW": {"opcje": [{"sposob": "pociąg", "za_osobe": 60, "czas_min": 200},
                          {"sposob": "auto", "km": 200, "parking_doba": 40}]},
        "BER": {"opcje": [{"sposob": "autobus", "za_osobe": 120, "czas_min": 300}]},
    },
    "lotniska_docelowe": {"BVA": {"transfer_za_osobe": 70}},
}
# Thursday 2026-12-10 to Sunday 2026-12-13: three nights, four car park days.
OFERTA = {"z": "KTW", "do": "LIS", "miasto": "Lizbona", "wylot": "2026-12-10",
          "powrot": "2026-12-13", "cena_za_osobe": 400, "przewoznik": "Wizz Air"}
MEDIANY = {"WRO": 900, "KTW": 750}


class Tabela(unittest.TestCase):
    def test_shipped_table_loads_and_covers_the_airports(self):
        dane = wyjazdy.wczytaj_dojazdy()
        self.assertEqual(set(dane["lotniska"]), {"WRO", "KTW", "POZ", "KRK", "BER", "PRG"})
        self.assertEqual(dane["osoby"], 2)
        for kod, lot in dane["lotniska"].items():
            for o in lot["opcje"]:
                self.assertTrue(o.get("zrodlo"), f"{kod} {o['sposob']}: brak źródła")
        datetime.date.fromisoformat(dane["sprawdzono"])

    def test_broken_table_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "d.json")
            for zle in ({"lotniska": {}}, {"lotniska": {"WRO": {"opcje": []}}},
                        {"lotniska": {"WRO": {"opcje": [{"sposob": "x", "za_osobe": -1}]}}}):
                with open(p, "w") as f:
                    json.dump(zle, f)
                with self.assertRaises(ValueError):
                    wyjazdy.wczytaj_dojazdy(p)

    def test_cli_table(self):
        out = wyjazdy.tabela_dojazdow(wyjazdy.wczytaj_dojazdy(), 3)
        self.assertEqual(len(out), 7)
        self.assertIn("WRO", out[1])


class Dojazd(unittest.TestCase):
    def test_days_and_dates(self):
        self.assertEqual(wyjazdy.doby("2026-12-10", "2026-12-13"), 4)
        self.assertTrue(wyjazdy.termin_ok("2026-12-10", "2026-12-13"))    # Thu–Sun
        self.assertTrue(wyjazdy.termin_ok("2026-12-11", "2026-12-14"))    # Fri–Mon
        self.assertFalse(wyjazdy.termin_ok("2026-12-08", "2026-12-11"))   # Tue–Fri
        self.assertFalse(wyjazdy.termin_ok("2026-12-12", "2026-12-13"))   # one night
        self.assertFalse(wyjazdy.termin_ok("2026-12-10", "2026-12-20"))   # ten nights

    def test_cheapest_option_wins(self):
        # train 2 × 60 × 2 = 240; car 2 × 200 + 4 × 40 = 560
        zl, o = wyjazdy.dojazd(DANE, "KTW", 4)
        self.assertEqual((zl, o["sposob"]), (240, "pociąg"))
        # WRO: bus 2 × 5 × 2 = 20; car 2 × 10 + 4 × 30 = 140
        self.assertEqual(wyjazdy.dojazd(DANE, "WRO", 4)[0], 20)
        self.assertIsNone(wyjazdy.dojazd(DANE, "GDN", 4))

    def test_car_wins_for_a_short_stay_when_cheaper(self):
        dane = json.loads(json.dumps(DANE))
        dane["lotniska"]["KTW"]["opcje"][1]["km"] = 50   # 2 × 50 + 2 × 40 = 180 < 240
        self.assertEqual(wyjazdy.dojazd(dane, "KTW", 2)[1]["sposob"], "auto")

    def test_time_cost_can_tip_the_choice(self):
        dane = json.loads(json.dumps(DANE))
        dane["zalozenia"]["koszt_godziny"] = 100   # train: 240 + 100 × 2 × 2 × 200/60
        zl, o = wyjazdy.dojazd(dane, "KTW", 4)
        self.assertEqual((zl, o["sposob"]), (560, "auto"))   # money shown, not the time penalty

    def test_baggage_and_remote_destination_airport(self):
        self.assertEqual(wyjazdy.koszty_stale(DANE, "LIS"), (100, 80))
        self.assertEqual(wyjazdy.koszty_stale(DANE, "BVA"), (100, 280))


class Ocena(unittest.TestCase):
    def test_cost_parts(self):
        k = wyjazdy.koszt(OFERTA, DANE, {"cena": 600})
        self.assertEqual((k["lot"], k["dojazd"], k["bagaz"], k["transfer"]), (800, 240, 100, 80))
        self.assertEqual((k["transport"], k["razem"]), (1220, 1820))

    def test_typical_cost_takes_the_best_origin(self):
        # WRO: 1800 + 20 + 180 = 2000; KTW: 1500 + 240 + 180 = 1920
        self.assertEqual(wyjazdy.typowy_koszt("LIS", MEDIANY, DANE, "2026-12-10", "2026-12-13"),
                         (1920, "KTW"))
        self.assertIsNone(wyjazdy.typowy_koszt("LIS", {"GDN": 500, "WRO": 0}, DANE,
                                               "2026-12-10", "2026-12-13"))

    def test_good_offer_from_another_airport(self):
        w = wyjazdy.ocen(OFERTA, MEDIANY, DANE, {"cena": 600})
        self.assertTrue(w["ok"], w["powod"])
        self.assertEqual((w["typowo"], w["oszczednosc"], w["procent"]), (1920, 700, 0.365))

    def test_cheap_fare_eaten_by_the_ground_trip(self):
        # BER fare 300 looks cheap against WRO's 900, but the bus and baggage eat the saving:
        # 600 + 480 + 180 = 1260 vs 1920 → 34%: still ok; at 500 it is 1660 → 13.5%: not ok.
        o = dict(OFERTA, z="BER", cena_za_osobe=500)
        w = wyjazdy.ocen(o, MEDIANY, DANE)
        self.assertFalse(w["ok"])
        self.assertIn("taniej tylko o", w["powod"])

    def test_small_absolute_saving_is_not_enough(self):
        dane = json.loads(json.dumps(DANE))
        dane["zalozenia"].update(bagaz_za_sztuke=0, transfer_na_miejscu_za_osobe=0)
        o = dict(OFERTA, z="WRO", cena_za_osobe=40)   # 80 + 20 vs typical WRO 2 × 100 + 20
        w = wyjazdy.ocen(o, {"WRO": 100}, dane)
        self.assertGreater(w["procent"], wyjazdy.PROG)
        self.assertFalse(w["ok"])

    def test_rejections(self):
        self.assertIn("weekend", wyjazdy.ocen(dict(OFERTA, wylot="2026-12-08", powrot="2026-12-11"),
                                              MEDIANY, DANE)["powod"])
        self.assertIn("typowej", wyjazdy.ocen(OFERTA, {}, DANE)["powod"])
        self.assertIn("nieznane", wyjazdy.ocen(dict(OFERTA, z="GDN"), MEDIANY, DANE)["powod"])

    def test_choose_one_per_city_biggest_saving_first(self):
        oferty = [OFERTA, dict(OFERTA, cena_za_osobe=350),            # Lizbona twice
                  dict(OFERTA, do="BVA", miasto="Paryż", cena_za_osobe=250),
                  dict(OFERTA, do="RIX", miasto="Ryga", cena_za_osobe=700)]   # not cheap
        mediany = {"LIS": MEDIANY, "BVA": {"WRO": 800}, "RIX": MEDIANY}
        wynik = wyjazdy.wybierz(oferty, mediany, DANE)
        self.assertEqual([w["oferta"]["miasto"] for w in wynik], ["Paryż", "Lizbona"])
        self.assertEqual(wynik[1]["oferta"]["cena_za_osobe"], 350)
        self.assertEqual(len(wyjazdy.wybierz(oferty, mediany, DANE, ile=1)), 1)


class Sekcja(unittest.TestCase):
    def zapisz(self, tmp, propozycje, ts=NOW):
        wyjazdy.zapisz(tmp, propozycje, ts)

    def test_section_lines(self):
        p = wyjazdy.ocen(OFERTA, MEDIANY, DANE, {"cena": 600})
        with tempfile.TemporaryDirectory() as tmp:
            self.zapisz(tmp, [p])
            naglowek, lines = wyjazdy.sekcja(tmp, NOW + 86400)
        self.assertEqual(naglowek, "✈️ City break (1)")
        self.assertEqual(lines[0], "• Lizbona (LIS), czw 10.12–nd 13.12, z Katowic: 1 820 zł "
                                   "dla 2 os. (typowo 2 520 zł, taniej o 700 zł, 36%)")
        self.assertEqual(lines[1], "  lot 2 × 400 zł Wizz Air · dojazd 240 zł (pociąg) · bagaż 100 zł"
                                   " · transfer 80 zł · nocleg 3 n. 600 zł")

    def test_mail_route_note(self):   # HOM-284
        o = dict(OFERTA, z_maila="Wizz", cena_w_mailu={"kwota": 1248.0, "waluta": "PLN"})
        p = wyjazdy.ocen(o, MEDIANY, DANE, {"cena": 600})
        self.assertTrue(wyjazdy.linie(p)[0].endswith("36%) — z maila Wizz (w temacie 1 248 zł)"))
        self.assertEqual(wyjazdy.z_maila(dict(o, cena_w_mailu={"kwota": 13, "waluta": "EUR"})),
                         " — z maila Wizz (w temacie 13 €)")
        self.assertEqual(wyjazdy.z_maila(dict(o, cena_w_mailu=None)), " — z maila Wizz")
        self.assertEqual(wyjazdy.z_maila(OFERTA), "")

    def test_no_hotel_no_proposal_and_stale_or_broken_file(self):
        bez = wyjazdy.ocen(OFERTA, MEDIANY, DANE)
        z = wyjazdy.ocen(OFERTA, MEDIANY, DANE, {"cena": 600})
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(wyjazdy.sekcja(tmp, NOW))                        # no file
            self.zapisz(tmp, [bez])
            self.assertIsNone(wyjazdy.sekcja(tmp, NOW))                        # flight only
            self.zapisz(tmp, [z, {"ok": True, "nocleg": 1}, "zle"])
            self.assertEqual(wyjazdy.sekcja(tmp, NOW)[0], "✈️ City break (1)")  # bad entries skipped
            self.assertIsNone(wyjazdy.sekcja(tmp, NOW + wyjazdy.WAZNOSC + 1))  # stale
            with open(os.path.join(tmp, wyjazdy.PLIK_PROPOZYCJI), "w") as f:
                f.write("{")
            self.assertIsNone(wyjazdy.sekcja(tmp, NOW))


if __name__ == "__main__":
    unittest.main()
