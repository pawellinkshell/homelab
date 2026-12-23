#!/usr/bin/env python3
"""Tests for the document deadlines in hoststats: /api/summary line and GET /api/terminy/ha, both
from the numbers the paperless module publishes (HOM-163, HOM-1994).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_terminy.py"""
import datetime
import os
import tempfile
import unittest
from unittest import mock

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

NOW = datetime.datetime(2026, 11, 12, 12, 0).timestamp()
NULLS = {"aktualne": False, "n_po_terminie": None, "n_30_dni": None, "najblizszy_termin": None,
         "najblizszy_opis": None, "po_terminie_opis": None}


class Deadlines(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def publish(self, late=0, soon=0, nearest="brak", write="OK", status="ok", copy_age=30, **changed):
        rows = {"W archiwum": "480", "Po terminie": str(late), "W 30 dni": str(soon), "Najbliższy termin": nearest,
                "Zapis": write, **changed}
        self.h.STAN.update(ts=NOW - copy_age, modules=[
            {"title": "Poczta", "status": "ok", "age": 60, "reason": "", "link": "", "rows": [["Po terminie", "99"]]},
            {"title": "Dokumenty", "status": status, "age": 300, "link": "",
             "reason": "nie udał się ostatni przebieg" if status == "error" else "",
             "rows": [] if status in ("error", "missing") else [[k, v] for k, v in rows.items()]}])

    def test_line_with_fresh_numbers(self):
        for kw, want, lvl in (({}, "✅ brak terminów w 30 dni", 0),
                              ({"soon": 2, "nearest": "2026-11-20"}, "📅 2 terminy w 30 dni", 0),
                              ({"late": 1, "soon": 1, "nearest": "2026-11-20", "write": "błąd"},
                               "⚠️ 1 po terminie · 1 termin w 30 dni", 1),
                              ({"write": "błąd"}, "⚠️ błąd zapisu terminów w Paperless", 1)):
            self.publish(**kw)
            self.assertEqual((self.h.term_line(NOW), self.h.level(want)), (want, lvl))

    def test_line_is_never_green_without_fresh_numbers(self):
        self.assertGreater(self.h.level(self.h.term_line(NOW)), 0)      # nothing read from CT 101 yet
        for kw in ({"status": "stale"}, {"status": "error"}, {"status": "missing"}, {"copy_age": 601},
                   {"Po terminie": "dużo"}, {"Najbliższy termin": "jutro"}):
            self.publish(**kw)
            self.assertGreater(self.h.level(self.h.term_line(NOW)), 0, kw)

    def test_ha_numbers(self):
        self.publish(late=11, soon=2, nearest="2026-11-20")
        self.assertEqual(self.h.term_ha(NOW), {
            "aktualne": True, "n_po_terminie": 11, "n_30_dni": 2, "najblizszy_termin": "2026-11-20",
            "najblizszy_opis": "20.11 termin z dokumentu", "po_terminie_opis": "11 dokumentów po terminie"})

    def test_ha_nothing_due_is_zero(self):
        self.publish()
        self.assertEqual(self.h.term_ha(NOW), {**NULLS, "aktualne": True, "n_po_terminie": 0, "n_30_dni": 0})

    def test_ha_old_data_keeps_the_counts_but_is_not_current(self):
        for kw in ({"status": "stale"}, {"copy_age": 601}, {"write": "błąd"}):
            self.publish(late=3, **kw)
            out = self.h.term_ha(NOW)
            self.assertEqual((out["aktualne"], out["n_po_terminie"]), (False, 3), kw)

    def test_ha_without_numbers_is_null(self):
        self.assertEqual(self.h.term_ha(NOW), NULLS)
        for kw in ({"status": "error"}, {"status": "missing"}, {"W 30 dni": "x"}):
            self.publish(late=3, **kw)
            self.assertEqual(self.h.term_ha(NOW), NULLS, kw)

    def test_do_zrobienia_shows_only_a_near_date(self):
        self.publish(soon=1, nearest="2026-11-19")
        self.assertEqual([r["nazwa"] for r in self.h.dla_terms(NOW)[1]], ["19.11"])
        self.publish(soon=1, nearest="2026-11-20")
        self.assertEqual(self.h.dla_terms(NOW), (None, [], 0))
        self.publish(status="error")
        self.assertEqual(self.h.dla_terms(NOW), ("⚪ brak danych o terminach", [], 0))

    def test_summary_line(self):
        self.publish(late=1)
        with mock.patch.object(self.h.podsumowanie, "summary_hosts", return_value=(0, 0, "ok")), \
                mock.patch.object(self.h.podsumowanie, "summary_network", return_value=(0, 0, "ok")), \
                mock.patch.object(self.h.podsumowanie, "summary_backup", return_value=(0, "ok")), \
                mock.patch.object(self.h.podsumowanie, "summary_updates", return_value=(0, 0, "ok")), \
                mock.patch.object(self.h.podsumowanie, "module_line", return_value="✅ ok"):
            out = self.h.summary_render(NOW)
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: terminy")
        self.assertEqual(out["terminy"], "🟡 1 po terminie · 0 terminów w 30 dni")


if __name__ == "__main__":
    unittest.main()
