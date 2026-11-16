#!/usr/bin/env python3
"""Tests for the document deadlines tile in hoststats (GET /api/terminy, HOM-163).
Run: python3 deploy/homepage/hoststats/test_hoststats_terminy.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 12, 12, 0).timestamp()
RUN = NOW - 300


def item(i, termin, akcja="opłacić", kwota=""):
    return {"id": i, "tytul": f"dok {i}", "termin": termin, "akcja": akcja, "kwota": kwota, "dni": 0}


class DeadlinesTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_DOKUMENTY": self.tmp.name,
                                          "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def render(self, soon=(), late=(), ts=RUN, now=NOW, **extra):
        with open(os.path.join(self.tmp.name, "terminy.json"), "w") as f:
            json.dump({"ts": ts, "co_ile": 600, "blad": None, "najblizsze": list(soon),
                       "po_terminie": list(late), **extra}, f)
        return self.h.term_render(now)

    def test_not_deployed(self):
        out = self.h.term_render(NOW)
        self.assertTrue(out["stan"].startswith("⚪"))
        self.assertEqual(self.h.level(out["stan"]), 0)

    def test_nothing_due(self):
        self.assertEqual(self.render(), {"stan": "✅ brak terminów w 30 dni", "najblizsze": "—", "po_terminie": "—"})

    def test_upcoming_is_not_a_warning(self):
        out = self.render([item(1, "2026-11-20", kwota="1 234,50 zł"), item(2, "2026-12-01", "odnowić")])
        self.assertEqual(out["stan"], "📅 2 terminy w 30 dni")
        self.assertEqual(out["najblizsze"], "20.11 opłacić 1 234,50 zł — dok 1 · 01.12 odnowić — dok 2")
        self.assertEqual(self.h.level(out["stan"]), 0)

    def test_overdue_is_an_alarm(self):
        out = self.render([item(1, "2026-11-20")], [item(2, "2026-11-01")])
        self.assertEqual(out["stan"], "⚠️ 1 po terminie · 1 termin w 30 dni")
        self.assertEqual(out["po_terminie"], "01.11 opłacić — dok 2")
        self.assertEqual(self.h.level(out["stan"]), 1)

    def test_item_becomes_overdue_without_a_new_file(self):
        out = self.render([item(1, "2026-11-12")], now=NOW + 86400, ts=NOW + 86400 - 60)
        self.assertEqual(out["stan"], "⚠️ 1 po terminie · 0 terminów w 30 dni")

    def test_long_list_is_cut(self):
        out = self.render([item(i, "2026-11-20") for i in range(5)])
        self.assertTrue(out["najblizsze"].endswith("· i 2 więcej"))

    def test_stale_and_error(self):
        self.assertTrue(self.render(ts=NOW - 3600)["stan"].startswith("❌ odczyt terminów nie działa"))
        self.assertEqual(self.render(blad="OSError: connection refused")["stan"],
                         "⚠️ błąd usługi terminy: OSError: connection refused")

    def test_first_pass_failed(self):
        with open(os.path.join(self.tmp.name, "terminy.json"), "w") as f:
            json.dump({"blad": "RuntimeError: brak pól własnych", "blad_ts": NOW, "co_ile": 600}, f)
        self.assertEqual(self.h.term_render(NOW)["stan"], "❌ odczyt terminów nie działa: RuntimeError: brak pól własnych")

    def test_ha_not_deployed(self):
        out = self.h.term_ha(NOW)
        self.assertFalse(out["aktualne"])
        self.assertIsNone(out["n_po_terminie"])
        self.assertIsNone(out["najblizszy_termin"])

    def test_ha_numbers(self):
        self.render([item(1, "2026-12-01", "odnowić"), item(3, "2026-11-20")], [item(2, "2026-11-01")])
        out = self.h.term_ha(NOW)
        self.assertEqual(out, {"aktualne": True, "n_po_terminie": 1, "n_30_dni": 2,
                               "najblizszy_termin": "2026-11-20", "najblizszy_opis": "20.11 opłacić — dok 3",
                               "po_terminie_opis": "01.11 opłacić — dok 2"})

    def test_ha_nothing_due_is_zero(self):
        self.render()
        out = self.h.term_ha(NOW)
        self.assertEqual((out["aktualne"], out["n_po_terminie"], out["n_30_dni"]), (True, 0, 0))
        self.assertIsNone(out["najblizszy_termin"])

    def test_ha_overdue_text_is_cut(self):
        self.render([], [item(i, "2026-11-01") for i in range(5)])
        self.assertTrue(self.h.term_ha(NOW)["po_terminie_opis"].endswith("· i 2 więcej"))

    def test_ha_stale_or_error_is_not_current(self):
        self.render(ts=NOW - 3600)
        self.assertFalse(self.h.term_ha(NOW)["aktualne"])
        self.render(blad="OSError: x")
        self.assertFalse(self.h.term_ha(NOW)["aktualne"])

    def test_receipts_tile(self):
        self.assertTrue(self.h.receipts_render(NOW)["stan"].startswith("⚪"))
        p = {"wlaczone": True, "paragony": 12, "do_sprawdzenia": 0, "w_firefly": 5, "odczytane": 2, "blad": None}
        self.render(paragony=p)
        self.assertEqual(self.h.receipts_render(NOW), {"stan": "✅ odczytane, sumy się zgadzają",
                                                       "liczby": "12 paragonów · 5 z transakcją w Firefly III",
                                                       "dzis": "2 odczyty"})
        self.render(paragony=dict(p, do_sprawdzenia=1))
        self.assertEqual(self.h.receipts_render(NOW)["stan"], "⚠️ 1 do sprawdzenia (notatka w dokumencie)")
        self.render(paragony=dict(p, blad="HTTPError: 403"))
        self.assertEqual(self.h.receipts_render(NOW)["stan"], "⚠️ HTTPError: 403")

    def test_summary_line(self):
        self.render([], [item(2, "2026-11-01")])
        with mock.patch.object(self.h, "summary_hosts", return_value=(0, 0, "ok")), \
                mock.patch.object(self.h, "summary_network", return_value=(0, 0, "ok")), \
                mock.patch.object(self.h, "summary_backup", return_value=(0, "ok")), \
                mock.patch.object(self.h, "summary_updates", return_value=(0, 0, "ok")), \
                mock.patch.object(self.h, "mail_render", return_value={"stan": "✅ ok"}):
            out = self.h.summary_render(NOW)
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: terminy")
        self.assertEqual(out["terminy"], "🟡 1 po terminie · 0 terminów w 30 dni")


if __name__ == "__main__":
    unittest.main()
