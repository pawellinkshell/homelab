#!/usr/bin/env python3
"""Tests for the tile „Do zrobienia dla mnie” in hoststats (GET /api/dla-mnie, HOM-244).
Run: python3 deploy/homepage/hoststats/test_hoststats_dla_mnie.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 14, 12, 0).timestamp()
TOKENS = {"HOSTSTATS_LINEAR_TOKEN": "lin_api_x", "HOSTSTATS_GITHUB_TOKEN": "github_pat_x"}


def issue(n, prio=3):
    return {"identifier": f"HOM-{n}", "title": f"zadanie {n}", "url": f"https://linear.app/x/issue/HOM-{n}",
            "priority": prio}


class FakeResp:
    def __init__(self, body):
        self.raw = json.dumps(body).encode()

    def read(self, *a):
        return self.raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class DlaMnie(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = self.tmp.name
        self.env = {"HOSTSTATS_DOKUMENTY": d, "HOSTSTATS_FINANSE": d, "HOSTSTATS_REPORTS": d,
                    "HOSTSTATS_DB": os.path.join(d, "x.db")}
        with mock.patch.dict(os.environ, self.env):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def write(self, name, data):
        with open(os.path.join(self.tmp.name, name), "w") as f:
            json.dump(data, f)

    def rows(self, tokens=None):
        env = dict(tokens or {})
        with mock.patch.dict(os.environ, env, clear=False):
            for k in TOKENS:
                if k not in env:
                    os.environ.pop(k, None)
            return self.h.dla_render(NOW)["pozycje"]

    def head(self, rows, name):
        return next(r for r in rows if r["nazwa"] == name)

    def test_without_tokens_and_data_degrades(self):
        rows = self.rows()
        self.assertTrue(self.head(rows, "Zadania HOM")["stan"].startswith("⚪ brak klucza"))
        self.assertTrue(self.head(rows, "Pull requesty")["stan"].startswith("⚪ brak klucza"))
        self.assertTrue(self.head(rows, "Terminy z dokumentów")["stan"].startswith("⚪"))
        self.assertEqual(self.head(rows, "Aktualizacje do kliknięcia")["stan"], "✅ nic nie czeka")
        self.assertTrue(all(r["link"].startswith("http") for r in rows))
        with mock.patch.dict(os.environ, {}, clear=False):
            for k in TOKENS:
                os.environ.pop(k, None)
            self.assertEqual(self.h.dla_count(NOW), (0, 0))

    def test_linear_and_github_lists(self):
        lin = {"data": {"issues": {"nodes": [issue(250), issue(245), issue(247, prio=1), issue(249)]}}}
        gh = [{"number": 231, "title": "iPhone", "html_url": "https://github.com/p/231", "draft": False},
              {"number": 228, "title": "Paperless", "html_url": "https://github.com/p/228", "draft": False},
              {"number": 240, "title": "szkic", "html_url": "https://github.com/p/240", "draft": True}]
        calls = []

        def fake_open(req, timeout=None):
            calls.append(req)
            return FakeResp(lin if "linear" in req.full_url else gh)

        with mock.patch.dict(os.environ, TOKENS), mock.patch.object(self.h.urllib.request, "urlopen", fake_open):
            self.h.dla_refresh()
        self.assertEqual(calls[0].get_header("Authorization"), "lin_api_x")
        self.assertEqual(calls[1].get_header("Authorization"), "Bearer github_pat_x")
        rows = self.rows(TOKENS)
        names = [r["nazwa"] for r in rows]
        i = names.index("Zadania HOM")
        self.assertEqual(rows[i]["stan"], "🟠 4 czeka")
        self.assertEqual(names[i + 1:i + 5], ["·\u00a0HOM-247", "·\u00a0HOM-245", "·\u00a0HOM-249", "·"])  # urgent first, then 3
        self.assertEqual(rows[i + 4]["stan"], "i 1 więcej")
        self.assertEqual(rows[i + 1]["link"], "https://linear.app/x/issue/HOM-247")
        j = names.index("Pull requesty")
        self.assertEqual(rows[j]["stan"], "🟠 2 czeka")  # drafts are not waiting on the owner
        self.assertEqual(names[j + 1:j + 3], ["·\u00a0#228", "·\u00a0#231"])
        with mock.patch.dict(os.environ, TOKENS):
            self.assertEqual(self.h.dla_count(NOW), (6, 0))

    def test_fetch_error_keeps_last_list(self):
        self.h.DLA["linear"].update(items=[{"nazwa": "HOM-1", "stan": "x", "link": "https://l"}], ts=NOW - 600)

        def boom(req, timeout=None):
            raise OSError("timeout")

        with mock.patch.dict(os.environ, TOKENS), mock.patch.object(self.h.urllib.request, "urlopen", boom):
            self.h.dla_refresh()
        head = self.head(self.rows(TOKENS), "Zadania HOM")["stan"]
        self.assertTrue(head.startswith("🟠 1 czeka · błąd odczytu"), head)
        self.assertNotIn("lin_api_x", json.dumps(self.h.DLA))

    def test_terms_consents_updates(self):
        self.write("terminy.json", {"ts": NOW - 60, "co_ile": 600, "po_terminie": [
            {"id": 7, "tytul": "Prąd", "termin": "2026-11-10", "akcja": "opłacić", "kwota": "120 zł"}],
            "najblizsze": [{"id": 8, "tytul": "OC", "termin": "2026-11-18", "akcja": "opłacić"},
                           {"id": 9, "tytul": "Daleko", "termin": "2026-12-01"}]})
        self.write("eb-sync.json", {"ts": NOW - 60, "banki": {
            "a": {"nazwa": "ING", "zgoda_do": "2026-11-20"}, "b": {"nazwa": "mBank", "zgoda_do": "2027-02-01"},
            "c": {"nazwa": "PKO", "zgoda_wygasla": True}}})
        with mock.patch.object(self.h, "render_updates",
                               side_effect=lambda s: {"stan": "🟠 dostępna 16.3", "dostepna": "16.3"}
                               if s == "homeassistant" else {"stan": "✅ aktualny"}):
            rows = self.rows()
            n, lvl = self.h.dla_count(NOW)
        names = [r["nazwa"] for r in rows]
        t = names.index("Terminy z dokumentów")
        self.assertEqual(rows[t]["stan"], "🟠 2 czeka · 1 po terminie")
        self.assertEqual(rows[t + 1]["nazwa"], "·\u00a010.11")
        self.assertTrue(rows[t + 1]["stan"].startswith("⚠️ opłacić 120 zł — Prąd"))
        self.assertEqual(rows[t + 1]["link"], "http://192.168.51.12:8000/documents/7/details")
        self.assertEqual(rows[t + 2]["nazwa"], "·\u00a018.11")
        z = names.index("Zgody banków")
        self.assertEqual([r["nazwa"] for r in rows[z + 1:z + 3]], ["·\u00a0ING", "·\u00a0PKO"])
        self.assertEqual(rows[z + 1]["stan"], "zgoda wygasa za 6 dni — odnów")
        u = names.index("Aktualizacje do kliknięcia")
        self.assertEqual(rows[u + 1], {"nazwa": "·\u00a0Home Assistant OS", "stan": "dostępna 16.3 — zainstaluj",
                                       "link": "http://192.168.51.11/config/updates"})
        self.assertEqual((n, lvl), (5, 1))

    def test_broken_source_does_not_hide_others(self):
        with mock.patch.object(self.h, "render_updates", side_effect=KeyError("x")):
            rows = self.rows()
        self.assertTrue(self.head(rows, "Aktualizacje do kliknięcia")["stan"].startswith("⚠️ błąd"))
        self.assertIn("Zgody banków", [r["nazwa"] for r in rows])

    def test_long_title_is_cut(self):
        self.assertEqual(len(self.h._short("x" * 200)), self.h.DLA_TITLE)


if __name__ == "__main__":
    unittest.main()
