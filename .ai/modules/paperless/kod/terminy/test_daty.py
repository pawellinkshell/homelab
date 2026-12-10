#!/usr/bin/env python3
"""Unit tests for daty.py (HOM-414): python3 .ai/modules/paperless/kod/terminy/test_daty.py
File names and documents are made up."""
import datetime
import os
import tempfile
import unittest

from test_terminy import DZIS, FakeApi, doc, t  # noqa: F401  (also registers module terminy)

import daty

D = datetime.date
DODANO = "2026-11-11T10:00:00+01:00"


def dok(i, plik, created="2026-11-11", added=DODANO):
    d = doc(i, "tekst", plik=plik, added=added)
    d["created"] = created
    return d


class DataZNazwy(unittest.TestCase):
    def test_formaty(self):
        for nazwa, data in (("poczta-gmail.com-20191210-1603c7098c.pdf", D(2019, 12, 10)),
                            ("2024-03-25 pkobp.pl dokument ca2f70cd.pdf", D(2024, 3, 25)),
                            ("IMG_20231105_101010.jpg", D(2023, 11, 5)),
                            ("skan_2022.01.31.pdf", D(2022, 1, 31))):
            self.assertEqual(daty.data_z_nazwy(nazwa, D(2026, 11, 11)), data, nazwa)

    def test_bez_daty_zla_albo_nie_wczesniejsza(self):
        for nazwa in ("skan.pdf", "Faktura 1234567890.pdf", "2024-13-01.pdf", "20240230.pdf",
                      "1985-01-01 stare.pdf", "Scan 2026-11-11 02-49-56.pdf", "120191210.pdf", None):
            self.assertIsNone(daty.data_z_nazwy(nazwa, D(2026, 11, 11)), nazwa)

    def test_pierwsza_poprawna(self):
        self.assertEqual(daty.data_z_nazwy("2024-02-30 umowa 2023-05-06.pdf", D(2026, 1, 1)), D(2023, 5, 6))


class WolnoZmienic(unittest.TestCase):
    def test_dzien_importu_albo_data_z_nazwy(self):
        self.assertTrue(daty.wolno_zmienic(dok(1, "x"), {}))
        self.assertTrue(daty.wolno_zmienic(dok(1, "x", created="2019-12-10"), {"1": "2019-12-10"}))
        # the owner changed the date after the step: it stays
        self.assertFalse(daty.wolno_zmienic(dok(1, "x", created="2019-12-01"), {"1": "2019-12-10"}))
        self.assertFalse(daty.wolno_zmienic(dok(2, "x", created="2020-01-01"), {}))
        self.assertFalse(daty.wolno_zmienic(doc(3, "bez pola created"), {}))


class Przebieg(unittest.TestCase):
    def test_ustawia_tylko_dzien_importu_z_data_w_nazwie(self):
        api = FakeApi([dok(1, "poczta-gmail.com-20191210-1603c7098c.pdf"),
                       dok(2, "skan.pdf"),
                       dok(3, "2024-03-25 umowa.pdf", created="2024-04-01"),   # owner's or content date
                       dok(4, "Scan 2026-11-11 02-49-56.pdf")])
        stan = {"z_nazwy": {}}
        w = daty.przebieg(list(api.docs.values()), True, api, stan)
        self.assertEqual(api.patches, [(1, {"created": "2019-12-10"})])
        self.assertEqual(stan["z_nazwy"], {"1": "2019-12-10"})
        self.assertEqual((w["ustawione"], w["z_importu"], w["bledy"]), (1, 2, []))
        self.assertIn("10.12.2019 z nazwy pliku", api.notes[0][1])
        # next pass: nothing left to do
        self.assertEqual(daty.przebieg(list(api.docs.values()), True, api, stan)["ustawione"], 0)
        self.assertEqual(len(api.patches), 1)

    def test_bez_zapisu_i_odmowa(self):
        api = FakeApi([dok(1, "20191210.pdf"), dok(2, "20200101.pdf")])
        self.assertEqual(daty.przebieg(list(api.docs.values()), False, api)["ustawione"], 2)
        self.assertEqual((api.patches, api.notes), ([], []))
        api.odmowa = {1}
        w = daty.przebieg(list(api.docs.values()), True, api)
        self.assertEqual((w["ustawione"], w["z_importu"]), (1, 1))
        self.assertEqual(w["bledy"], ["data dokumentu #1: HTTP 403"])

    def test_krok_zapisuje_stan(self):
        api = FakeApi([dok(1, "20191210.pdf")])
        with tempfile.TemporaryDirectory() as tmp:
            stary, t.STAN = t.STAN, tmp
            try:
                s = daty.krok(list(api.docs.values()), 0, api)
                self.assertEqual((s["ustawione"], s["razem"], s["blad"]), (1, 1, None))
                self.assertEqual(daty.wczytaj()["z_nazwy"], {"1": "2019-12-10"})
                self.assertTrue(os.path.exists(os.path.join(tmp, daty.STAN_PLIK)))
            finally:
                t.STAN = stary


if __name__ == "__main__":
    unittest.main()
