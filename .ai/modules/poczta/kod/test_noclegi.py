#!/usr/bin/env python3
"""Unit tests for wyjazdy.py and its odsiew wiring (HOM-283).
Run: python3 .ai/modules/poczta/kod/test_noclegi.py
No network and no real Claude: a fake `claude` script answers and records what it was given."""
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import wyjazdy  # noqa: E402
from test_odsiew import load, pisz  # noqa: E402
from test_wyjazdy import DANE, OFERTA  # noqa: E402

# Monday 2026-11-16 08:00 local, the default summary day (ODSIEW_PROBKA_DZIEN=0).
PON = time.mktime((2026, 11, 16, 8, 0, 0, 0, 0, -1))
MEDIANY = {"WRO": 1500, "KTW": 1400}
HOTEL = {"price_pln": 840, "name": "Casa do Bairro", "district": "Alfama",
         "link": "https://www.booking.com/hotel/pt/casa.html", "source": "Booking.com",
         "price_checked": True}


def kandydaci(dane, n=4):
    """`n` candidates in different cities, scored without a hotel, as loty.py writes them."""
    out, med = [], {}
    for i, (do, miasto) in enumerate((("LIS", "Lizbona"), ("FCO", "Rzym"), ("BCN", "Barcelona"),
                                       ("ATH", "Ateny"))[:n]):
        o = dict(OFERTA, do=do, miasto=miasto, cena_za_osobe=400 + 10 * i)
        med[do] = MEDIANY
        w = wyjazdy.ocen(o, MEDIANY, dane)
        assert w["ok"], w
        out.append(w)
    return out, med


class Answer(unittest.TestCase):
    def test_valid_hotel(self):
        h = wyjazdy.odpowiedz_noclegu("Here {you} go:\n" + json.dumps(HOTEL) + "\nNote: {check} it.")
        self.assertEqual((h["cena"], h["nazwa"], h["dzielnica"], h["zrodlo"], h["sprawdzona"]),
                         (840.0, "Casa do Bairro", "Alfama", "Booking.com", True))
        self.assertFalse(wyjazdy.odpowiedz_noclegu(json.dumps(dict(HOTEL, price_checked="yes")))["sprawdzona"])

    def test_nothing_found(self):
        self.assertIsNone(wyjazdy.odpowiedz_noclegu('{"none": true, "reason": "sold out"}'))

    def test_bad_answers_raise(self):
        for zle in (dict(HOTEL, price_pln="840"), dict(HOTEL, price_pln=True),
                    dict(HOTEL, price_pln=10), dict(HOTEL, price_pln=99999),
                    dict(HOTEL, link="http://example.com/x"), dict(HOTEL, link="https://a b.com/x"),
                    dict(HOTEL, link="javascript:alert(1)"), dict(HOTEL, name=""), [1, 2]):
            with self.assertRaises(ValueError, msg=zle):
                wyjazdy.odpowiedz_noclegu(json.dumps(zle))
        with self.assertRaises(ValueError):
            wyjazdy.odpowiedz_noclegu("no idea")

    def test_text_is_one_line_and_short(self):
        h = wyjazdy.odpowiedz_noclegu(json.dumps(dict(HOTEL, name="A\nB" + "x" * 300, district="\tStare\r")))
        self.assertNotIn("\n", h["nazwa"])
        self.assertEqual(len(h["nazwa"]), 100)
        self.assertEqual(h["dzielnica"], "Stare")

    def test_question_has_only_city_dates_and_people(self):
        q = json.loads(wyjazdy.zapytanie_noclegu(dict(OFERTA, link="https://x", przewoznik="W6"), 2))
        self.assertEqual(q, {"city": "Lizbona", "check_in": "2026-12-10", "check_out": "2026-12-13",
                             "nights": 3, "adults": 2})


class Pass(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.stan = self.tmpdir.name
        self.props, self.med = kandydaci(DANE)
        wyjazdy.zapisz(self.stan, self.props, PON, self.med)

    def tearDown(self):
        self.tmpdir.cleanup()

    def plik(self):
        with open(os.path.join(self.stan, wyjazdy.PLIK_PROPOZYCJI), encoding="utf-8") as f:
            return json.load(f)

    def test_hotels_for_the_top_three_and_the_summary_shows_them(self):
        ask = mock.Mock(return_value=(json.dumps(HOTEL), {"cost": 0.1}))
        w = wyjazdy.noclegi(self.stan, PON, ask, DANE)
        self.assertEqual((w["wywolania"], w["noclegi"], w["bledy"], w["zostalo"]), (3, 3, 0, 0))
        self.assertEqual(ask.call_args[0][2], ("WebSearch", "WebFetch"))
        plik = self.plik()
        self.assertEqual(plik["ts"], PON)   # as fresh as the fares
        p = plik["propozycje"][0]
        self.assertEqual((p["nocleg"], p["razem"]), (840, p["transport"] + 840))
        self.assertEqual(p["oszczednosc"], self.props[0]["oszczednosc"])   # the hotel is on both sides
        self.assertNotIn("hotel", plik["propozycje"][3])   # the fourth is not asked about
        naglowek, lines = wyjazdy.sekcja(self.stan, PON)
        self.assertEqual(naglowek, "✈️ City break (3)")
        self.assertEqual(len(lines), 9)
        self.assertEqual(lines[2], "  🏨 Casa do Bairro, Alfama: https://www.booking.com/hotel/pt/casa.html")
        self.assertIn("nocleg 3 n. 840 zł", lines[1])

    def test_calls_without_a_cost_are_counted_not_zero(self):   # HOM-2010
        ok = json.dumps(HOTEL)
        for replies, want in (([(ok, {"cost": 0.1}), (ok, {"cost": None}), (ok, {})], (0.1, 2)),
                              ([(ok, {"cost": None}), RuntimeError("timeout"), (ok, {})], (None, 3)),
                              ([(ok, {"cost": 0.0})] * 3, (0.0, None)),
                              ([("nie wiem", {"cost": 0.1})] * 3, (0.3, None))):   # a bad answer costs too
            wyjazdy.zapisz(self.stan, self.props, PON, self.med)
            w = wyjazdy.noclegi(self.stan, PON, mock.Mock(side_effect=replies), DANE)
            self.assertEqual((w["koszt"], w.get("calls_without_cost")), want)

    def test_budget_errors_and_retry(self):
        zly = mock.Mock(side_effect=RuntimeError("usage limit"))
        w = wyjazdy.noclegi(self.stan, PON, zly, DANE, budzet=2)
        self.assertEqual((w["wywolania"], w["bledy"], w["zostalo"]), (2, 2, 3))
        self.assertIn("usage limit", w["ostatni_blad"])
        self.assertIsNone(wyjazdy.sekcja(self.stan, PON))
        szac = json.dumps(dict(HOTEL, price_checked=False))
        brak = mock.Mock(side_effect=[('{"none": true}', {}), (szac, {}),
                                      ("nie wiem", {})])
        w = wyjazdy.noclegi(self.stan, PON, brak, DANE)
        self.assertEqual((w["brak"], w["noclegi"], w["bledy"], w["zostalo"]), (1, 1, 1, 1))
        plik = self.plik()["propozycje"]
        self.assertIsNone(plik[0]["hotel"])                      # nothing found: not asked again
        self.assertEqual(wyjazdy.bez_noclegu(plik), [2])
        naglowek, lines = wyjazdy.sekcja(self.stan, PON)
        self.assertEqual(naglowek, "✈️ City break (1)")
        self.assertIn("Alfama (cena szacunkowa): https://", lines[2])

    def test_without_the_file_nothing_is_asked(self):
        os.remove(os.path.join(self.stan, wyjazdy.PLIK_PROPOZYCJI))
        ask = mock.Mock()
        self.assertIn("blad", wyjazdy.noclegi(self.stan, PON, ask, DANE))
        ask.assert_not_called()


FAKE = """#!{py}
import json, os, sys
d = {d!r}
n = len([f for f in os.listdir(d) if f.startswith("call-")])
with open(os.path.join(d, f"call-{{n}}.json"), "w") as f:
    json.dump({{"argv": sys.argv[1:], "stdin": sys.stdin.read(), "env": sorted(os.environ)}}, f)
with open(os.path.join(d, "answer")) as f:
    answer = f.read()
print(json.dumps({{"type": "result", "is_error": False, "result": answer, "total_cost_usd": 0.05}}))
"""


class FakeClaude(unittest.TestCase):
    """odsiew's loop step with a fake `claude` binary on the real subprocess path."""

    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = self.tmpdir.name
        self.fake = os.path.join(self.tmp, "fake")
        os.makedirs(self.fake)
        bin_ = os.path.join(self.tmp, "claude")
        pisz(bin_, FAKE.format(py=sys.executable, d=self.fake))
        os.chmod(bin_, os.stat(bin_).st_mode | stat.S_IEXEC)
        self.o = load(self.tmp, ODSIEW_CLAUDE_BIN=bin_, ODSIEW_CLAUDE_TOKEN=os.path.join(self.tmp, "tok"))
        os.makedirs(self.o.STAN, exist_ok=True)
        self.db = self.o.baza()
        self.dane = wyjazdy.wczytaj_dojazdy()
        props, med = kandydaci(self.dane)
        wyjazdy.zapisz(self.o.STAN, props, PON, med)
        self.odpowiedz(json.dumps(HOTEL))
        self.env = mock.patch.dict(os.environ, {"FAKE_MARKER": "1"})   # must not reach claude
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.db.close()
        self.tmpdir.cleanup()

    def odpowiedz(self, tekst):
        pisz(os.path.join(self.fake, "answer"), tekst)

    def wywolania(self):
        out = []
        for i in range(len([f for f in os.listdir(self.fake) if f.startswith("call-")])):
            with open(os.path.join(self.fake, f"call-{i}.json")) as f:
                out.append(json.load(f))
        return out

    def test_schedule_needs_token_and_the_weeks_fares(self):
        tydzien = "2026-W47"
        self.assertFalse(self.o.czas_na_noclegi(self.db, PON))          # no token
        pisz(os.path.join(self.tmp, "tok"), "sk-ant-oat01-test")
        self.assertFalse(self.o.czas_na_noclegi(self.db, PON))          # no fares this week
        self.o.ustaw_meta(self.db, "loty_tydzien", tydzien)
        self.assertFalse(self.o.czas_na_noclegi(self.db, PON + 86400))  # Tuesday
        self.assertTrue(self.o.czas_na_noclegi(self.db, PON))

    def test_weekly_step_calls_claude_with_web_tools_only(self):
        pisz(os.path.join(self.tmp, "tok"), "sk-ant-oat01-test")
        self.o.ustaw_meta(self.db, "loty_tydzien", "2026-W47")
        w = self.o.noclegi_tygodniowe(self.db, PON)
        self.assertEqual((w["wywolania"], w["noclegi"], w["zostalo"]), (3, 3, 0))
        calls = self.wywolania()
        self.assertEqual(len(calls), 3)
        argv = calls[0]["argv"]
        self.assertEqual(argv[argv.index("--tools") + 1], "WebSearch,WebFetch")
        self.assertEqual(argv[argv.index("--allowedTools") + 1], "WebSearch,WebFetch")
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "")
        self.assertIn("--strict-mcp-config", argv)
        self.assertEqual(set(json.loads(calls[0]["stdin"])),
                         {"city", "check_in", "check_out", "nights", "adults"})
        self.assertNotIn("FAKE_MARKER", calls[0]["env"])   # a clean environment, only the token
        self.assertFalse(self.o.czas_na_noclegi(self.db, PON))          # done this week
        sek = wyjazdy.sekcja(self.o.STAN, PON)
        self.assertEqual(sek[0], "✈️ City break (3)")
        tresc = self.o.zestawienie(self.db, PON)["message"]
        self.assertEqual(tresc.count("🏨"), 3)   # the section limit fits the hotel lines

    def test_at_most_three_calls_a_week_even_when_they_fail(self):
        pisz(os.path.join(self.tmp, "tok"), "sk-ant-oat01-test")
        self.o.ustaw_meta(self.db, "loty_tydzien", "2026-W47")
        self.odpowiedz("Sorry, I could not search.")
        passes = 0
        while self.o.czas_na_noclegi(self.db, PON) and passes < 10:
            self.o.noclegi_tygodniowe(self.db, PON)
            passes += 1
        self.assertEqual(len(self.wywolania()), wyjazdy.NOCLEGI_WYWOLAN)
        self.assertEqual(passes, 1)
        # next week the budget is back
        self.o.ustaw_meta(self.db, "loty_tydzien", "2026-W48")
        self.assertTrue(self.o.czas_na_noclegi(self.db, PON + 7 * 86400))


class GroundCosts(unittest.TestCase):
    def test_answer_is_validated_against_the_table(self):
        odp = {"changes": [
            {"airport": "KTW", "option": "pociąg", "field": "za_osobe", "now": 70,
             "source": "https://www.intercity.pl/x"},
            {"airport": "KTW", "option": "auto", "field": "parking_doba", "now": 500,
             "source": "https://katowice-airport.com"},                       # 12.5× the old one
            {"airport": "XXX", "option": "pociąg", "field": "za_osobe", "now": 70,
             "source": "https://a.pl/x"},                                     # unknown airport
            {"airport": "WRO", "option": "autobus", "field": "czas_min", "now": 30,
             "source": "https://a.pl/x"},                                     # field not offered
            {"airport": "WRO", "option": "autobus", "field": "za_osobe", "now": 6,
             "source": "http://a.pl/x"},                                      # not https
            {"airport": "BER", "option": "autobus", "field": "stale", "now": 40,
             "source": "https://flixbus.pl/x"}]}                               # new field ≤ 500
        z = wyjazdy.odpowiedz_dojazdow(json.dumps(odp), DANE)
        self.assertEqual([(x["lotnisko"], x["pole"], x["bylo"], x["jest"]) for x in z],
                         [("KTW", "za_osobe", 60, 70.0), ("BER", "stale", 0, 40.0)])
        kom = wyjazdy.komentarz_dojazdow("2027-Q1", z, "sonnet")
        self.assertIn("KTW · pociąg · `za_osobe`: 60 → 70.0", kom)
        self.assertIn("tylko przez PR", kom)

    def test_question_is_our_table_without_notes(self):
        q = json.loads(wyjazdy.zapytanie_dojazdow(wyjazdy.wczytaj_dojazdy()))
        self.assertEqual(set(q["airports"]), {"WRO", "KTW", "POZ", "KRK", "BER", "PRG"})
        self.assertNotIn("zrodlo", json.dumps(q))

    def test_quarterly_schedule_and_comment(self):
        with tempfile.TemporaryDirectory() as tmp:
            pisz(os.path.join(tmp, "tok"), "t")
            o = load(tmp, ODSIEW_CLAUDE_TOKEN=os.path.join(tmp, "tok"))
            os.makedirs(o.STAN, exist_ok=True)
            db = o.baza()
            try:
                # the shipped table says 2026-11-15: checked this quarter
                self.assertFalse(o.czas_na_dojazdy(db, PON))
                sty = time.mktime((2027, 1, 4, 8, 0, 0, 0, 0, -1))   # Monday in 2027-Q1
                self.assertTrue(o.czas_na_dojazdy(db, sty))
                ask = mock.Mock(return_value=('{"changes": []}', {"cost": 0.2}))
                post = mock.Mock(return_value="linear: odmowa")
                self.assertEqual(o.dojazdy_kwartalne(db, sty, ask, post)["linear"], "linear: odmowa")
                self.assertTrue(o.czas_na_dojazdy(db, sty))            # Linear error: retry
                post = mock.Mock(return_value=None)
                w = o.dojazdy_kwartalne(db, sty, ask, post)
                self.assertEqual((w["zmiany"], w["zadanie"]), (0, "HOM-172"))
                self.assertIn("Brak propozycji", post.call_args[0][0])
                self.assertFalse(o.czas_na_dojazdy(db, sty))           # done this quarter
                self.assertEqual(ask.call_args[0][2], ("WebSearch", "WebFetch"))
            finally:
                db.close()


if __name__ == "__main__":
    unittest.main()
