#!/usr/bin/env python3
"""Tests for the compact status tiles in hoststats (HOM-242): ASUS by day, PBS cache, deadline rows.
Run: python3 deploy/homepage/hoststats/test_hoststats_zwiezle.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 12, 12, 0).timestamp()
TOKEN = {"HOSTSTATS_PBS_TOKEN_ID": "homepage@pbs!hoststats", "HOSTSTATS_PBS_TOKEN_SECRET": "x"}
SNAPS = [
    {"backup-type": "ct", "backup-id": "101", "backup-time": 1000, "comment": "docker",
     "verification": {"state": "ok"}},
    {"backup-type": "ct", "backup-id": "101", "backup-time": 2000, "comment": "docker\nmore",
     "verification": {"state": "ok"}},
    {"backup-type": "host", "backup-id": "iphone-auto", "backup-time": 1500},
]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"HOSTSTATS_DOKUMENTY": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}
        with mock.patch.dict(os.environ, env):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)
        self.h.DB_PATH = os.path.join(self.tmp.name, "x.db")
        self.h.db().close()

    def fake_get(self, url, headers):
        self.assertEqual(headers["Authorization"], "PBSAPIToken=homepage@pbs!hoststats:x")
        if url.endswith("/status"):
            return {"data": {"total": 12e12, "used": 6e12}}
        return {"data": SNAPS}


class AsusRows(Base):
    def test_asleep_one_line(self):
        con = self.h.db()
        con.execute("INSERT INTO samples (host, ts, temp, battery) VALUES ('asus', ?, 50, 90)", (NOW - 3600,))
        con.commit()
        con.close()
        rows = self.h.host_rows("asus")["pozycje"]
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["stan"].startswith("🌙 uśpiony · następny backup ok. 01:55 · ostatnie dane z "))

    def test_asleep_without_history(self):
        self.assertEqual(self.h.host_rows("asus")["pozycje"], [{"nazwa": "Stan", "stan": "🌙 uśpiony · następny backup ok. 01:55"}])

    def test_awake_all_rows(self):
        self.h.STATE["asus"]["ok"] = {"x": 1}
        fake = {k: f"v {k}" for k, _ in self.h.HOST_ROWS}
        with mock.patch.object(self.h, "render", return_value=fake):
            rows = self.h.host_rows("asus")["pozycje"]
        self.assertEqual(len(rows), len(self.h.HOST_ROWS))
        self.assertEqual(rows[0], {"nazwa": "Stan", "stan": "v stan"})


class PbsCache(Base):
    def test_no_token_degrades(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            for v in self.h.PBS_TOKEN:
                os.environ.pop(v, None)
            rows = self.h.pbs_render()["pozycje"]
            self.assertEqual(len(rows), 1)
            self.assertTrue(rows[0]["stan"].startswith("⚪ brak klucza"))
            self.assertEqual(self.h.level(rows[0]["stan"]), 0)
            self.assertEqual(self.h.pbs_group("iphone-auto")["stan"], "⚪ brak klucza PBS")

    def test_poll_only_when_asus_up(self):
        with mock.patch.dict(os.environ, TOKEN), mock.patch.object(self.h, "_get") as get:
            self.h.pbs_poll(NOW)
            get.assert_not_called()                     # ASUS asleep: no request, no timeout
            self.assertTrue(self.h.pbs_render()["pozycje"][0]["stan"].startswith("⏳"))

    def test_poll_cache_and_day_view(self):
        self.h.STATE["asus"]["ok"] = {"x": 1}
        with mock.patch.dict(os.environ, TOKEN), mock.patch.object(self.h, "_get", side_effect=self.fake_get):
            self.h.pbs_poll(NOW)
            with mock.patch.object(self.h, "_get", side_effect=AssertionError("too early")):
                self.h.pbs_poll(NOW + 60)               # interval not reached
            self.h.STATE["asus"]["ok"] = None           # ASUS went to sleep: cached data stays
            rows = {r["nazwa"]: r["stan"] for r in self.h.pbs_render()["pozycje"]}
            self.assertTrue(rows["Stan"].startswith("🌙 ASUS uśpiony · dane z "))
            self.assertEqual(rows["Dysk WD12"], "🟢 50 % zajęte · 6,0 TB z 12,0 TB")
            self.assertEqual(rows["Weryfikacja"], "⚪ sprawdzone 1 z 2 ostatnich kopii")
            self.assertTrue(rows["ct/101 docker"].endswith(" · 2 kopie"))
            self.assertTrue(rows["host/iphone-auto"].endswith(" · 1 kopia"))
            g = self.h.pbs_group("iphone-auto")
            self.assertTrue(g["stan"].startswith("ostatnia "))
            self.assertTrue(self.h.pbs_group("brak")["stan"].startswith("⚠️"))

    def test_poll_error_keeps_old_data(self):
        self.h.STATE["asus"]["ok"] = {"x": 1}
        with mock.patch.dict(os.environ, TOKEN):
            with mock.patch.object(self.h, "_get", side_effect=self.fake_get):
                self.h.pbs_poll(NOW)
            with mock.patch.object(self.h, "_get", side_effect=OSError("timeout")):
                self.h.pbs_poll(NOW + 600)
            rows = self.h.pbs_render()["pozycje"]
            self.assertIn("ostatni odczyt nieudany", rows[0]["stan"])
            self.assertEqual(len(rows), 5)

    def test_verify_line(self):
        g = lambda s: {"typ": "ct", "id": "1", "weryfikacja": s}
        self.assertTrue(self.h.pbs_verify_line([g("ok"), g("failed")]).startswith("❌"))
        self.assertEqual(self.h.pbs_verify_line([g("ok")]), "✅ ostatnie kopie sprawdzone (1 z 1)")
        self.assertEqual(self.h.pbs_verify_line([g(None)]), "⚪ sprawdzone 0 z 1 ostatnich kopii (brak zadania weryfikacji)")


class DeadlineRows(Base):
    def write(self, items):
        with open(os.path.join(self.tmp.name, "terminy.json"), "w") as f:
            json.dump({"ts": NOW - 60, "co_ile": 600, "blad": None, "najblizsze": items, "po_terminie": []}, f)

    def test_title_and_amount(self):
        self.write([{"id": 7, "tytul": "Polisa OC samochodu", "termin": "2026-11-20", "akcja": "opłacić",
                     "kwota": "1 234,50 zł"},
                    {"id": 8, "tytul": "Scan_20261102_0001.pdf", "termin": "2026-11-10", "akcja": "sprawdzić",
                     "kwota": ""}])
        rows = self.h.term_rows(NOW)["pozycje"]
        self.assertEqual(rows[0]["nazwa"], "Stan")
        self.assertEqual(rows[1], {"nazwa": "⚠️ 10.11 · dokument 8", "stan": "sprawdzić",
                                   "link": "http://192.168.51.12:8000/documents/8/details"})
        self.assertEqual(rows[2]["nazwa"], "20.11 · Polisa OC samochodu")
        self.assertEqual(rows[2]["stan"], "1 234,50 zł")

    def test_doc_title(self):
        t = lambda x: self.h.doc_title({"id": 3, "tytul": x})
        self.assertEqual(t("IMG_1234"), "dokument 3")
        self.assertEqual(t("20261102"), "dokument 3")
        self.assertEqual(t("Scan_20261102_0001.pdf"), "dokument 3")
        self.assertEqual(t("poczta-enea-20261019-a347ec1bd8"), "Enea")
        self.assertEqual(t("2026-10-16 pkobp.pl wyciag 437437f0"), "Pkobp.pl wyciag")
        self.assertEqual(t("faktura_orange_2026-10-01"), "Faktura orange")
        self.assertEqual(t("Polisa OC 2027 Allianz"), "Polisa OC 2027 Allianz")
        self.assertEqual(t("Faktura Orange 10.2026.pdf"), "Faktura Orange 10.2026")
        self.assertEqual(t("Deadbeef rachunek"), "Deadbeef rachunek")   # word without digits stays
        self.assertEqual(t(""), "dokument 3")

    def test_more_rows_and_not_deployed(self):
        self.assertEqual(len(self.h.term_rows(NOW)["pozycje"]), 1)
        self.write([{"id": i, "tytul": f"Rachunek {i}", "termin": "2026-11-20", "kwota": "1,00 zł"} for i in range(9)])
        rows = self.h.term_rows(NOW)["pozycje"]
        self.assertEqual(len(rows), 1 + self.h.TERM_ROWS + 1)
        self.assertEqual(rows[-1]["stan"], "i 3 więcej")

    def test_ha_unchanged(self):
        self.write([{"id": 7, "tytul": "Polisa", "termin": "2026-11-20", "akcja": "opłacić", "kwota": "10,00 zł"}])
        self.assertEqual(set(self.h.term_ha(NOW)),
                         {"aktualne", "n_po_terminie", "n_30_dni", "najblizszy_termin", "najblizszy_opis", "po_terminie_opis"})


if __name__ == "__main__":
    unittest.main()
