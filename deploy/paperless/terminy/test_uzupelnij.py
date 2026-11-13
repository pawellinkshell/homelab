#!/usr/bin/env python3
"""Unit tests for uzupelnij.py (HOM-166): python3 deploy/paperless/terminy/test_uzupelnij.py
Claude is a fake; all document texts are made up."""
import datetime
import json
import os
import tempfile
import unittest

from test_terminy import DZIS, TAGI, FakeApi, doc, t  # noqa: F401  (also registers module terminy)

import uzupelnij as u

TYPY = {"Faktura": 7, "Umowa": 8}


def odp(**kw):
    d = {"termin": "2026-12-10", "akcja": "opłacić", "kwota": "420.00", "tytul": "Harmonogram spłat kredytu",
         "korespondent": "Alior Bank", "typ": "Umowa", "tagi": ["finanse"], "pewnosc": 0.9, "pytanie": None}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False)


class Claude:
    """Fake chat call: returns the given answers in order, 0.01 USD each."""

    def __init__(self, *odpowiedzi):
        self.odpowiedzi = list(odpowiedzi)
        self.wywolania = []

    def __call__(self, system, tresc):
        self.wywolania.append(tresc)
        o = self.odpowiedzi.pop(0)
        if isinstance(o, Exception):
            raise o
        return o, 0.01


class Api(FakeApi):
    def __call__(self, metoda, sciezka, body=None):
        if sciezka.startswith("/api/document_types/"):
            return {"next": None, "results": [{"id": i, "name": n} for n, i in TYPY.items()]}
        return super().__call__(metoda, sciezka, body)


def sl(korespondenci=None):
    return {"typy": TYPY, "tagi": {"finanse": 60, "auto": 61}, "korespondenci": korespondenci or {},
            "tagi_sys": {"do-claude": 50, "uzupełnione-claude": 51, "do-decyzji": 52}}


class Odpowiedz(unittest.TestCase):
    def test_poprawna(self):
        p = u.odpowiedz("Oto wynik:\n" + odp(), sl({"Alior Bank": 3}))
        self.assertEqual((p["termin"], p["akcja"], p["kwota"], p["korespondent"], p["typ"], p["tagi"]),
                         (datetime.date(2026, 12, 10), "opłacić", "420.00", "Alior Bank", "Umowa", ["finanse"]))

    def test_wartosci_spoza_list_odpadaja(self):
        p = u.odpowiedz(odp(akcja="zapłacić", typ="Paragon", tagi=["finanse", "nowy", 5], kwota="420,00",
                            termin="10.12.2026"), sl())
        self.assertEqual((p["akcja"], p["typ"], p["tagi"], p["kwota"], p["termin"]), (None, None, ["finanse"], None, None))

    def test_korespondent_jak_istniejacy_i_bez_smieci(self):
        self.assertEqual(u.odpowiedz(odp(korespondent="alior bank"), sl({"Alior Bank": 3}))["korespondent"], "Alior Bank")
        self.assertIsNone(u.odpowiedz(odp(korespondent="<script>x</script>"), sl())["korespondent"])
        self.assertIsNone(u.odpowiedz(odp(korespondent="A" * 61), sl())["korespondent"])

    def test_tytul_jedna_linia_i_limit(self):
        self.assertEqual(u.odpowiedz(odp(tytul="Polisa\nOC\x07 auta"), sl())["tytul"], "Polisa OC auta")
        self.assertIsNone(u.odpowiedz(odp(tytul="x" * 101), sl())["tytul"])

    def test_kwota_tylko_z_terminem(self):
        self.assertIsNone(u.odpowiedz(odp(termin=None), sl())["kwota"])

    def test_bez_json_albo_pewnosci_to_blad(self):
        for zla in ("nie wiem", odp(pewnosc=None), odp(pewnosc=1.5), odp(pewnosc=True), "[1, 2]"):
            with self.assertRaises(ValueError, msg=zla):
                u.odpowiedz(zla, sl())


class Przebieg(unittest.TestCase):
    def setUp(self):
        self.api = Api([doc(1, "Harmonogram spłat …", tags=[50, 61], plik="2024-07-26_Alior.pdf",
                            title="2024-07-26_Alior"),
                        doc(2, "list", tags=[]),
                        doc(3, "Umowa …", tags=[50], typ=7, kor=4, title="Moja nazwa", plik="skan.pdf",
                            fields=[{"field": 1, "value": "2027-01-01"}])],
                       TAGI, {"PKO BP": 4})

    def test_zapis_pustych_pol_notatka_i_tagi(self):
        claude = Claude(odp(), odp(korespondent="PKO BP", typ="Faktura", tytul="Inny tytuł"))
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        wyniki = u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual([w["id"] for w in wyniki], [1, 3])   # doc 2 has no do-claude tag
        self.assertEqual(self.api.posts, [{"name": "Alior Bank", "matching_algorithm": 6, "owner": None}])
        p1, p3 = dict(self.api.patches)[1], dict(self.api.patches)[3]
        self.assertEqual((p1["title"], p1["document_type"], p1["correspondent"], p1["tags"]),
                         ("Harmonogram spłat kredytu", 8, self.api.korespondenci["Alior Bank"], [51, 60, 61]))
        self.assertIn({"field": 1, "value": "2026-12-10"}, p1["custom_fields"])
        # doc 3: deadline, type, correspondent and title came from the owner: only tags change
        self.assertEqual(p3, {"tags": [51, 60]})
        self.assertEqual(wyniki[1]["zmiany"], [])
        self.assertIn("Uzupełnione przez Claude", self.api.notes[0][1])
        self.assertIn("termin, tytuł, typ, korespondent", self.api.notes[0][1])
        self.assertEqual((round(stan["koszt"], 2), stan["dokumenty"]), (0.02, 2))

    def test_niska_pewnosc_albo_pytanie_nic_nie_zapisuje(self):
        claude = Claude(odp(pewnosc=0.5), odp(pytanie="Czy polisa jest już opłacona?"))
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual(self.api.posts, [])
        self.assertEqual(dict(self.api.patches), {1: {"tags": [52, 61]}, 3: {"tags": [52]}})
        self.assertIn("Propozycja Claude do decyzji", self.api.notes[0][1])
        self.assertIn("Pytanie: Czy polisa jest już opłacona?", self.api.notes[1][1])
        self.assertEqual(stan["pytania"]["3"]["pytanie"], "Czy polisa jest już opłacona?")
        self.assertIn("pewność 0.50", stan["pytania"]["1"]["pytanie"])

    def test_probka_niczego_nie_zmienia(self):
        wyniki = u.przebieg(False, DZIS, self.api, Claude(odp(), odp(pewnosc=0.2)))
        self.assertEqual((self.api.patches, self.api.notes, self.api.posts), ([], [], []))
        tekst = u.raport_probki(wyniki)
        self.assertIn("✅ #1 [0.90]", tekst)
        self.assertIn("❓ #3 [0.20]", tekst)
        self.assertIn("Koszt: 0.0200 USD", tekst)

    def test_limit_dzienny(self):
        stan = {"koszt": u.LIMIT_USD, "dokumenty": 0, "pytania": {}}
        self.assertEqual(u.przebieg(True, DZIS, self.api, Claude(), stan=stan), [])

    def test_odmowa_zapisu_bez_notatki_i_najwyzej_trzy_proby(self):
        self.api.odmowa = {1}
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        for _ in range(u.MAX_PROB):
            wyniki = u.przebieg(True, DZIS, self.api, Claude(odp(), odp()), stan=stan)
            self.assertIn("HTTP 403", wyniki[0]["blad"])
        self.assertEqual([n[0] for n in self.api.notes], [3])   # doc 3 done in pass 1; doc 1: no note
        self.assertEqual(stan["proby"], {"1": 3})
        claude = Claude(odp())
        wyniki = u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual((wyniki, claude.wywolania), ([], []))   # doc 1 skipped, no call spent on it

    def test_odmowa_korespondenta_nie_zatrzymuje_reszty(self):
        api = self.api
        zwykle = Api.__call__

        def bez_korespondenta(metoda, sciezka, body=None):
            if metoda == "POST" and sciezka == "/api/correspondents/":
                raise t.urllib.error.HTTPError(sciezka, 400, "Bad Request", None, None)
            return zwykle(api, metoda, sciezka, body)
        wyniki = u.przebieg(True, DZIS, bez_korespondenta, Claude(odp(), odp()))
        self.assertIn("HTTP 400", wyniki[0]["blad"])
        self.assertNotIn("correspondent", dict(api.patches)[1])
        self.assertEqual(dict(api.patches)[1]["title"], "Harmonogram spłat kredytu")
        self.assertNotIn("korespondent", api.notes[0][1].split("Propozycja")[0])

    def test_zla_odpowiedz_i_brak_klucza(self):
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        wyniki = u.przebieg(True, DZIS, self.api, Claude("bez json", u.ClaudeError("brak klucza")), stan=stan)
        self.assertIn("odpowiedź", wyniki[0]["blad"])
        self.assertIn("brak klucza", wyniki[1]["blad"])
        self.assertEqual(self.api.patches, [])   # the document keeps do-claude: tried again
        self.assertEqual(stan["proby"], {"1": 1})   # only the bad answer counts

    def test_blad_dostawcy_nie_liczy_prob_i_konczy_przebieg(self):
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        for blad in (t.urllib.error.HTTPError(u.URL, 402, "Payment Required", None, None),
                     t.urllib.error.URLError("timeout"), TimeoutError("read"), ValueError("not json")):
            claude = Claude(blad, odp())
            wyniki = u.przebieg(True, DZIS, self.api, claude, stan=stan)
            self.assertEqual(len(wyniki), 1, blad)   # stopped after the first document
            self.assertIn("OpenRouter", wyniki[0]["blad"])
        self.assertEqual((stan["proby"], self.api.patches), ({}, []))

    def test_dokument_jest_danymi(self):
        claude = Claude(odp(), odp())
        u.przebieg(False, DZIS, self.api, claude)
        self.assertIn("<document>\nHarmonogram spłat …\n</document>", claude.wywolania[0])
        self.assertIn("KORESPONDENCI: PKO BP", claude.wywolania[0])

    def test_brak_tagow_kroku_to_blad(self):
        with self.assertRaises(RuntimeError):
            u.przebieg(False, DZIS, Api([], {}), Claude())


class Krok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, t, "STAN", t.STAN)
        self.addCleanup(setattr, u, "WLACZONE", u.WLACZONE)
        t.STAN = self.tmp.name
        self.now = datetime.datetime(2026, 11, 12, 12, 0).timestamp()

    def test_wylaczony_tylko_liczy_otwarte_pytania(self):
        u.WLACZONE = False
        api = Api([doc(1, "x", tags=[52])], TAGI)
        t.zapisz_json(os.path.join(self.tmp.name, u.STAN_PLIK), {
            "dzien": "2026-11-12", "koszt": 0.3, "dokumenty": 2,
            "pytania": {"1": {"tytul": "Polisa", "pytanie": "Opłacona?"}, "9": {"tytul": "x", "pytanie": "y"}}})
        s = u.krok(self.now, api, Claude())
        self.assertEqual((s["wlaczone"], s["koszt"], s["do_decyzji"]), (False, 0.3, 1))
        self.assertEqual(s["raport"], ["❓ Dokumenty do decyzji (1), tag do-decyzji w Paperless",
                                       "• #1 Polisa — Opłacona?"])

    def test_nowy_dzien_zeruje_koszt(self):
        u.WLACZONE = True
        t.zapisz_json(os.path.join(self.tmp.name, u.STAN_PLIK), {"dzien": "2026-11-11", "koszt": 5.0})
        api = Api([doc(1, "Harmonogram", tags=[50])], TAGI)
        s = u.krok(self.now, api, Claude(odp()))
        self.assertEqual((s["koszt"], s["dokumenty"], s["blad"]), (0.01, 1, None))

    def test_terminy_dokleja_pytania_do_raportu(self):
        u.WLACZONE = False
        api = Api([doc(1, "x", tags=[52], typ=7, kor=3)], TAGI)
        t.zapisz_json(os.path.join(self.tmp.name, u.STAN_PLIK), {
            "dzien": "2026-11-12", "pytania": {"1": {"tytul": "Polisa", "pytanie": "Opłacona?"}}})
        s = t.krok(self.now, api)
        self.assertEqual(s["raport"][-2:], ["❓ Dokumenty do decyzji (1), tag do-decyzji w Paperless",
                                            "• #1 Polisa — Opłacona?"])
        self.assertEqual(s["claude"]["do_decyzji"], 1)


if __name__ == "__main__":
    unittest.main()
