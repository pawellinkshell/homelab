#!/usr/bin/env python3
"""Tests for the bank download tile in hoststats (GET /api/finanse, HOM-150).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_finanse.py"""
import datetime
import json
import os
import tempfile
import unittest
from unittest import mock

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()
RUN = datetime.datetime(2026, 11, 20, 5, 30).timestamp()


def entry(name="ING", **kw):
    d = {"nazwa": name, "wynik": "ok", "nowe": 0, "zgoda_do": "2027-02-08", "ts": RUN, "ostatni_sukces": RUN}
    d.update(kw)
    return d


class FinanceTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_FINANSE": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def render(self, banks=None, ts=RUN, now=NOW):
        if banks is not None:
            with open(os.path.join(self.tmp.name, "eb-sync.json"), "w") as f:
                json.dump({"ts": ts, "banki": banks}, f)
        return self.h.fin_render(now)

    def test_not_deployed(self):
        self.assertTrue(self.render()["stan"].startswith("⚪"))

    def test_all_ok(self):
        out = self.render({"ing": entry(nowe=3), "revolut": entry("Revolut", nowe=1)})
        self.assertTrue(out["stan"].startswith("✅ pobrane"))
        self.assertEqual(out["banki"], "ING: ✅ 3 nowe · Revolut: ✅ 1 nowa")
        self.assertEqual(out["zgody"], "najbliższa wygasa 08.02.2027")

    def test_failed_bank(self):
        out = self.render({"ing": entry(), "paypal": entry("PayPal", wynik="blad", blad="importer HTTP 500")})
        self.assertTrue(out["stan"].startswith("❌ 1 bank z błędem"))
        self.assertIn("PayPal: ❌ importer HTTP 500 · ostatnio OK", out["banki"])

    def test_stale_run(self):
        out = self.render({"ing": entry()}, now=NOW + 2 * 86400)
        self.assertTrue(out["stan"].startswith("❌ pobieranie nie działa"))

    def test_consent_ending_soon(self):
        out = self.render({"ing": entry(zgoda_do="2026-11-30")})
        self.assertTrue(out["stan"].startswith("⚠️"))
        self.assertIn("zgoda banku wygasa za 10 dni", out["banki"])

    def test_consent_expired_by_date_or_by_bank_answer(self):
        self.assertIn("zgoda banku wygasła", self.render({"ing": entry(zgoda_do="2026-11-19")})["banki"])
        out = self.render({"ing": entry(wynik="blad", blad="x", zgoda_wygasla=True)})
        self.assertIn("zgoda banku wygasła", out["banki"])
        self.assertTrue(out["stan"].startswith("❌"))

    def test_no_banks_and_unknown_consent_date(self):
        self.assertTrue(self.render({})["stan"].startswith("⚪"))
        self.assertEqual(self.render({"ing": entry(zgoda_do=None)})["zgody"], "—")


class BankTiles(FinanceTile):
    """GET /api/finanse/banki: one tile per bank file (HOM-537)."""

    def banks(self, banks=None, ts=RUN, now=NOW):
        self.render(banks, ts, now)
        return {b["id"]: b for b in self.h.fin_banks(now)["banki"]}

    def test_not_deployed_is_empty(self):
        self.assertEqual(self.h.fin_banks(NOW), {"banki": []})

    def test_new_bank_appears_by_itself(self):
        out = self.banks({"ing": entry(nowe=3), "pko": entry("PKO BP", nowe=1)})
        self.assertEqual(list(out), ["ing", "pko"])
        self.assertEqual(out["ing"]["nowe_txt"], "3 nowe transakcje")
        self.assertEqual(out["pko"]["nowe_txt"], "1 nowa transakcja")
        self.assertEqual((out["ing"]["stan"], out["ing"]["pobrano"]), ("✅", "20.11 05:30"))
        self.assertEqual(out["ing"]["zgoda"], "do 08.02.2027")

    def test_rate_limit_reason(self):
        out = self.banks({"ing": entry(wynik="blad", blad="bank ogranicza liczbę pobrań na dobę (429 Too Many Requests)")})
        self.assertEqual((out["ing"]["stan"], out["ing"]["powod"]), ("❌", "limit pobrań banku na dobę"))
        self.assertEqual(out["ing"]["ostatnio_ok"], "20.11 05:30")

    def test_long_error_is_shortened(self):
        out = self.banks({"ing": entry(wynik="blad", blad="x" * 100 + " | drugi")})
        self.assertEqual(len(out["ing"]["powod"]), 58)
        self.assertIn("drugi", out["ing"]["blad"])

    def test_consent_warning_and_expiry(self):
        out = self.banks({"ing": entry(zgoda_do="2026-11-30"), "pko": entry(zgoda_do="2026-11-19"),
                          "rev": entry(zgoda_wygasla=True)})
        self.assertEqual((out["ing"]["stan"], out["ing"]["zgoda_poziom"]), ("⚠️", 1))
        self.assertIn("za 10 dni", out["ing"]["zgoda"])
        self.assertEqual((out["pko"]["stan"], out["pko"]["zgoda_poziom"]), ("❌", 2))
        self.assertTrue(out["pko"]["zgoda"].startswith("❌ wygasła 19.11.2026"))
        self.assertEqual(out["rev"]["powod"], "wygasła zgoda banku — połącz ponownie")

    def test_stale_bank(self):
        out = self.banks({"ing": entry()}, now=NOW + 2 * 86400)
        self.assertEqual((out["ing"]["stan"], out["ing"]["powod"]), ("❌", "brak dziennego pobrania"))

    def state(self, **extra):
        with open(os.path.join(self.tmp.name, "eb-sync.json"), "w") as f:
            json.dump(dict({"ts": RUN, "banki": {"ing": entry(), "pko": entry("PKO BP"), "rev": entry("Revolut")}},
                           **extra), f)

    def test_balance_check(self):
        """HOM-605: Firefly balance vs the bank on the bank tile, the summary and „Do zrobienia”."""
        self.state(salda={"ing": {"zgodne": 2, "rozne": [], "pominiete": 0},
                          "pko": {"zgodne": 0, "pominiete": 0, "rozne": [
                              {"konto": "PKO 1234 5678 9012", "koncowka": "4444", "roznica": -12.5, "waluta": "PLN"}]},
                          "rev": {"blad": "bank ogranicza liczbę pobrań na dobę (429 Too Many Requests)"}},
                   zgody=[{"bank": "ing", "co": "odnowiony", "ts": RUN}])
        out = {b["id"]: b for b in self.h.fin_banks(NOW)["banki"]}
        self.assertEqual((out["ing"]["saldo"], out["ing"]["stan"]), ("✅ zgodne z bankiem", "✅"))
        self.assertEqual(out["ing"]["zgoda"], "do 08.02.2027 · zapisana sama 20.11")
        self.assertEqual(out["pko"]["saldo"], "⚠️ …4444: w Firefly o 12,50\xa0zł mniej niż w banku")
        self.assertEqual((out["pko"]["stan"], out["pko"]["powod"]), ("⚠️", "saldo różni się od banku"))
        self.assertEqual((out["rev"]["saldo"], out["rev"]["poziom"]), ("❔ limit zapytań banku, jutro ponownie", 0))
        tile = self.h.fin_render(NOW)
        self.assertTrue(tile["stan"].startswith("⚠️ pobrane"))
        self.assertIn("dane do sprawdzenia", tile["stan"])
        self.assertIn("PKO BP: ⚠️ saldo różni się od banku", tile["banki"])
        _, rows, lvl = self.h.dla_consents(NOW)
        self.assertEqual((rows[0]["nazwa"], lvl), ("PKO BP", 1))
        self.assertIn("saldo …4444", rows[0]["stan"])
        self.assertEqual(rows[1], {"nazwa": "ING", "stan": "zgoda odnowiona, zapisana sama",
                                   "link": rows[1]["link"]})
        self.assertEqual(len(rows), 2)

    def test_balance_not_checked_and_unsure_copies(self):
        self.state()
        self.assertEqual({b["id"]: b["saldo"] for b in self.h.fin_banks(NOW)["banki"]}["ing"], "—")
        self.assertTrue(self.h.fin_render(NOW)["stan"].startswith("✅"))
        self.state(salda={"blad": "brak dostępu do klucza Enable Banking (Permission denied)"},
                   duplikaty={"usuniete": 0, "niepewne": [11, 12]})
        out = {b["id"]: b for b in self.h.fin_banks(NOW)["banki"]}
        self.assertTrue(out["ing"]["saldo"].startswith("❔ nie sprawdzono: brak dostępu"))
        tile = self.h.fin_render(NOW)
        self.assertIn("⚠️ salda nie sprawdzono", tile["banki"])
        self.assertIn("⚠️ 2 kopie historii do sprawdzenia", tile["banki"])
        for b in out.values():   # a setup error is no verdict: never „różni się”
            self.assertEqual((b["saldo_poziom"], b["stan"]), (0, "✅"))
        self.assertNotIn("różni się", tile["banki"])
        _, rows, lvl = self.h.dla_consents(NOW)
        self.assertEqual(([r["stan"] for r in rows], lvl), (["⚠️ 2 kopie historii do sprawdzenia"], 1))

    def test_accounts_for_the_enable_banking_tile(self):
        """HOM-538: Firefly account names, at most the last 4 digits."""
        with open(os.path.join(self.tmp.name, "eb-sync.json"), "w") as f:
            json.dump({"ts": RUN, "banki": {"ing": entry(), "pko": entry("PKO BP")},
                       "konta": {"ing": [{"konto": "ING Direct", "koncowka": "4444"},
                                         {"konto": "Stare 1234 5678 9012", "koncowka": ""},
                                         {"konto": "Konto …4444", "koncowka": "4444"},
                                         {"konto": "Karta 12 34 56", "koncowka": ""}]}}, f)
        out = {b["id"]: b for b in self.h.fin_banks(NOW)["banki"]}
        self.assertEqual(out["ing"]["konta"], ["ING Direct · …4444", "Stare …9012", "Konto …4444", "Karta 12 34 56"])
        self.assertEqual(out["pko"]["konta"], [])


def plain(obj):
    """Non-breaking spaces of kwota() → plain spaces, so expected strings stay readable."""
    return json.loads(json.dumps(obj, ensure_ascii=False).replace("\u00a0", " "))


def acc(name, balance, cur="PLN", role="defaultAsset", active=True, iban=None, **kw):
    a = {"name": name, "current_balance": balance, "currency_code": cur, "account_role": role, "active": active,
         "iban": iban}
    a.update(kw)
    return {"type": "accounts", "id": "1", "attributes": a}


class Balances(unittest.TestCase):
    """GET /api/finanse/salda (HOM-539): Firefly asset accounts per bank and account, card = debt."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {"HOSTSTATS_FINANSE": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db"),
                    "HOMEPAGE_VAR_FIREFLY_TOKEN": "t"}
        self.h = laduj.hoststats(self.env)

    def build(self, accounts, rate=4.25):
        return plain(self.h.fin_balances_build(accounts, NOW, rate_of=lambda code, now: rate))

    def test_grouped_by_bank_with_totals(self):
        with open(os.path.join(self.tmp.name, "eb-sync.json"), "w") as f:
            json.dump({"ts": RUN, "banki": {"erste": entry("Erste Bank")},
                       "konta": {"erste": [{"konto": "Konto główne", "koncowka": "1234"}]}}, f)
        out = self.build([
            acc("ING Direct", "1000.50", iban="PL61 1050 0000 0000 0000 0000 4444"),
            acc("Oszczędności", "200", iban="PL61105000000000000000005555", role="savingAsset"),
            acc("Konto główne", "300.10", iban="PL27109000000000000000001234"),
            acc("PKO karta kredytowa", "-150.25", role="ccAsset", account_number="1234 5678 9012 0721"),
            acc("PKO konto", "50"),
            acc("Stare konto", "999", active=False),
            acc("Gotówka", "20", role="cashWalletAsset"),
        ])
        banks = {b["id"]: b for b in out["banki"]}
        self.assertEqual([b["id"] for b in out["banki"]], ["ing", "erste", "pko", "bank"])
        self.assertEqual(banks["ing"]["suma"], "1 200,50 zł")
        self.assertEqual([k["nazwa"] for k in banks["ing"]["konta"]], ["ING Direct · …4444", "Oszczędności · …5555"])
        self.assertEqual(banks["erste"]["nazwa"], "Erste Bank")
        self.assertEqual(banks["pko"]["suma"], "50,00 zł · karta −150,25 zł")
        self.assertEqual(banks["pko"]["konta"][-1],
                         {"nazwa": "PKO karta kredytowa · …0721", "saldo": "zadłużenie 150,25 zł", "karta": True, "poziom": 1})
        self.assertEqual(banks["bank"]["nazwa"], "Inne konta")
        self.assertEqual(out["srodki"], "1 570,60 zł")  # karta i konto nieaktywne poza sumą
        self.assertEqual(out["karty"], "−150,25 zł")
        self.assertTrue(out["stan"].startswith("✅ 6 kont · 3 banki"))

    def test_foreign_currency_in_pln(self):
        out = self.build([acc("Revolut EUR", "100", cur="EUR")])
        self.assertEqual(out["banki"][0]["konta"][0]["saldo"], "100,00 EUR ≈ 425,00 zł")
        self.assertEqual(out["srodki"], "425,00 zł")
        firefly = acc("PayPal USD", "10", cur="USD", primary_currency_code="PLN", pc_current_balance="39.90")
        self.assertEqual(self.build([firefly], rate=None)["srodki"], "39,90 zł")
        self.assertEqual(self.build([acc("PayPal GBP", "10", cur="GBP")], rate=None)["banki"][0]["konta"][0]["saldo"],
                         "10,00 GBP · brak kursu")

    def test_override_map_and_masking(self):
        self.h = laduj.hoststats(dict(self.env, HOSTSTATS_FIREFLY_BANKI="Wspólne=alior; Zły wpis"))
        out = self.build([acc("Wspólne", "1"), acc("Konto 1234 5678 9012 3456", "2", iban="PL00102000000000000000003456")])
        banks = {b["id"]: b for b in out["banki"]}
        self.assertEqual(banks["alior"]["nazwa"], "Alior Bank")
        self.assertEqual(banks["pko"]["konta"][0]["nazwa"], "Konto …3456")
        self.assertEqual(self.h.fin_bank_of({"name": "Saving konto"}, {}, {}), "bank")  # „ing” tylko jako słowo

    def test_cache_and_error_keeps_last_data(self):
        calls = []

        def fetch():
            calls.append(1)
            if len(calls) > 1:
                raise OSError("timed out")
            return [acc("ING", "5")]
        first = self.h.fin_balances(NOW, fetch)
        self.assertEqual(self.h.fin_balances(NOW + 60, fetch), first)
        self.assertEqual(len(calls), 1)
        late = plain(self.h.fin_balances(NOW + 400, fetch))
        self.assertTrue(late["stan"].startswith("❌ Firefly nie odpowiada"))
        self.assertEqual(late["srodki"], "5,00 zł")
        again = plain(self.h.fin_balances(NOW + 470, fetch))  # drugi błąd z rzędu: dane zostają
        self.assertEqual(len(calls), 3)
        self.assertEqual((again["srodki"], len(again["banki"])), ("5,00 zł", 1))
        self.assertTrue(again["stan"].endswith(first["pobrano"]))

    def test_no_token(self):
        self.h = laduj.hoststats(dict(self.env, HOMEPAGE_VAR_FIREFLY_TOKEN=""))
        self.assertTrue(self.h.fin_balances(NOW)["stan"].startswith("⚪"))

    def test_pages_and_nbp(self):
        seen = []

        def get(url, headers):
            seen.append(url)
            if "nbp" in url:
                return {"rates": [{"mid": 4.2}]}
            page = int(url.rsplit("=", 1)[1])
            return {"data": [acc(f"K{page}", "1")], "meta": {"pagination": {"total_pages": 2}}}
        self.assertEqual(len(self.h.uslugi._ff_assets(get)), 2)
        self.assertIn("type=asset", seen[0])
        self.assertEqual(self.h.nbp_mid("EUR", NOW, get), 4.2)
        self.assertEqual(self.h.nbp_mid("EUR", NOW + 60, lambda u, h: 1 / 0), 4.2)  # z pamięci


class Logos(unittest.TestCase):
    """GET /logo/<id>.svg (HOM-536/537): local logos, one pattern, fallback for unknown banks."""

    def setUp(self):
        self.h = laduj.hoststats({})

    def test_every_logo_is_valid_svg_in_the_pattern(self):
        import xml.etree.ElementTree as ET
        for key in self.h.LOGO:
            svg = self.h.logo_svg(key)
            root = ET.fromstring(svg)
            self.assertEqual(root.get("viewBox"), "0 0 64 64", key)
            rect = root.find("{http://www.w3.org/2000/svg}rect")
            self.assertEqual((rect.get("width"), rect.get("rx")), ("64", "14"), key)
            self.assertNotIn("http", svg.replace("http://www.w3.org/2000/svg", ""), key)

    def test_unknown_bank_gets_generic_logo(self):
        self.assertEqual(self.h.logo_svg("mbank"), self.h.logo_svg("bank"))
        for key in ("ing", "paypal", "revolut", "velobank", "erste"):
            self.assertIn(key, self.h.LOGO)


class SpliitTile(unittest.TestCase):
    """GET /api/spliit (HOM-541): rows per Spliit group from the paragony state file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_SPLIIT": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def render(self, stan=None, now=NOW):
        if stan is not None:
            with open(os.path.join(self.tmp.name, "spliit.json"), "w") as f:
                json.dump(stan, f)
        return [(r["nazwa"], r["stan"]) for r in self.h.spliit_render(now)["pozycje"]]

    def grupa(self, **kw):
        g = {"nazwa": "Mieszkanie", "waluta": "zł", "wydatki": 3, "suma": 188448,
             "ja": {"imie": "Jan", "udzial": 185196, "zaplacil": 188448, "saldo": 3252},
             "partnerka": {"imie": "Wika", "udzial": 3252, "zaplacil": 0, "saldo": -3252},
             "splaty": [{"od": "Wika", "do": "Jan", "kwota": 3252}]}
        g.update(kw)
        return g

    def test_no_file(self):
        self.assertTrue(self.render()[0][1].startswith("⚪"))

    def test_group_rows(self):
        rows = self.render({"ok": True, "ts": NOW - 60, "grupy": [self.grupa()]})
        self.assertEqual(rows, [
            ("Mieszkanie", "1 884,48 zł · 3 wydatki"),
            ("Jan", "udział 1 851,96 zł · zapłacone 1 884,48 zł"),
            ("Wika", "udział 32,52 zł · zapłacone 0,00 zł"),
            ("Saldo", "Wika → Jan 32,52 zł"),
        ])

    def test_settled_error_and_stale(self):
        rows = self.render({"ok": True, "ts": NOW - 3600, "grupy": [
            self.grupa(splaty=[], wydatki=1), {"nazwa": None, "blad": "Grupa Spliit z pliku sekretu nie istnieje."}]})
        self.assertTrue(rows[0][1].startswith("⚠️ dane z"))
        self.assertIn("1 wydatek", rows[1][1])
        self.assertEqual(rows[4], ("Saldo", "✅ rozliczone"))
        self.assertTrue(rows[5][1].startswith("❌ Grupa Spliit"))

    def test_reader_error(self):
        rows = self.render({"ok": False, "ts": NOW, "blad": "Blad: Brak pliku", "grupy": []})
        self.assertEqual(rows, [("Spliit", "❌ Blad: Brak pliku")])


class LocalTime(unittest.TestCase):
    """HOM-627: CT 109 is UTC; hoststats must still print Polish local time."""

    def run_without_tz(self, code):
        import subprocess
        import sys
        env = {k: v for k, v in os.environ.items() if k != "TZ"}
        return subprocess.run([sys.executable, "-c", code], cwd=os.path.dirname(os.path.abspath(__file__)),
                              env=env, capture_output=True, text=True, check=True).stdout.strip()

    def test_default_is_polish_time_winter_and_summer(self):
        out = self.run_without_tz("import time, hoststats; f = lambda t: time.strftime('%d.%m %H:%M %Z', "
                                  "time.localtime(t)); print(f(1764045000), '|', f(1782000000))")
        self.assertEqual(out, "25.11 05:30 CET | 21.06 02:00 CEST")

    def test_explicit_tz_wins(self):
        out = self.run_without_tz("import os; os.environ['TZ'] = 'UTC'; import time, hoststats; "
                                  "print(time.strftime('%H:%M', time.localtime(1764045000)))")
        self.assertEqual(out, "04:30")


if __name__ == "__main__":
    unittest.main()
