#!/usr/bin/env python3
"""Tests for the homelab summary in hoststats (GET /api/summary, HOM-138).
Run: python3 deploy/homepage/hoststats/test_hoststats_summary.py"""
import importlib.util
import os
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))

HOST_OK = {"stan": "🟢 działa od 4 d 3 h · odczyt 01:27", "goscie": "1 VM i 4 kontenery LXC — wszystkie działają ✅",
           "temperatura": "🟢 56 °C — w normie", "bateria": "🟢 56 % — na zasilaczu 🔌",
           "dysk_systemowy": "🟢 7 % zajęte · 6,5 GiB z 93,9 GiB", "dysk_danych": "🟢 52 % zajęte",
           "lacze": "🟢 2,5 Gb/s · ↓ 0,4 Mb/s"}
HOST_ASLEEP = {"stan": "🌙 uśpiony — budzi się na nocny backup ok. 01:55", **{k: "—" for k in HOST_OK if k != "stan"}}
ROUTER_OK = {"panel": "🟢 odpowiada · 6 ms", "dns": "🟢 działa · 2 ms · zna nazwy *.home",
             "internet": "🟢 działa · opóźnienie 1 ms (1.1.1.1: 1 ms, 9.9.9.9: 6 ms)"}
MAIL_OK = {"stan": "✅ wszystkie konta zsynchronizowane"}


class Summary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"HOSTSTATS_POCZTA": self.tmp.name, "HOSTSTATS_REPORTS": self.tmp.name,
               "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}
        with mock.patch.dict(os.environ, env):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)
        self.now = time.time()
        self.h.VZDUMP.update(task={"status": "OK", "starttime": self.now - 7200, "endtime": self.now - 3600},
                             ts=self.now, error=None)

    def render(self, hosts=None, router=None, updates=None, mail=None):
        hosts = hosts or {"lenovo": HOST_OK, "asus": HOST_ASLEEP}
        updates = updates or {}
        with mock.patch.object(self.h, "render", side_effect=lambda host: hosts[host]), \
             mock.patch.object(self.h, "router_render", return_value=router or ROUTER_OK), \
             mock.patch.object(self.h, "render_updates",
                               side_effect=lambda svc: {"stan": updates.get(svc, "✅ aktualny")}), \
             mock.patch.object(self.h, "mail_render", return_value=mail or MAIL_OK):
            return self.h.summary_render(self.now)

    def test_level_and_plain(self):
        self.assertEqual([self.h.level(t) for t in ("🟢 ok", "🌙 uśpiony", "🟠 5 pakietów", "🟡 75 °C",
                                                    "1 VM — ⚠️ zatrzymane: 101", "🔴 brak", "❌ błąd", None)],
                         [0, 0, 0, 1, 1, 2, 2, 0])
        self.assertEqual(self.h.plain("🟡 75 °C — podwyższona"), "75 °C — podwyższona")
        self.assertEqual(self.h.plain("⚠️ wp: sprawdź"), "wp: sprawdź")

    def test_all_ok(self):
        out = self.render()
        self.assertEqual(out["stan"], "🟢 wszystko działa")
        self.assertEqual(out["hosty"], "🟢 Lenovo działa od 4 d 3 h · ASUS uśpiony")
        self.assertEqual(out["siec"], "🟢 internet działa · opóźnienie 1 ms")
        self.assertTrue(out["kopia"].startswith("🟢 nocna kopia OK"))
        self.assertEqual(out["aktualizacje"], "🟢 wszystko aktualne")
        self.assertEqual(out["poczta"], "🟢 wszystkie konta zsynchronizowane")
        self.assertEqual({k: v["n"] for k, v in out["menu"].items()},
                         {"Infrastruktura": 0, "Kopie": 0, "Aktualizacje": 0})

    def test_pending_updates_are_not_a_warning(self):
        out = self.render(updates={"lenovo": "🟠 65 pakietów do aktualizacji", "immich": "🟠 2 obrazy do aktualizacji"})
        self.assertEqual(out["stan"], "🟢 wszystko działa")
        self.assertTrue(out["aktualizacje"].startswith("🟠 2 z "))
        self.assertEqual(out["menu"]["Aktualizacje"], {"n": 2, "poziom": 0})

    def test_stale_update_report_is_a_warning(self):
        out = self.render(updates={"lenovo": "⚠️ stary raport (10.11 01:20) · 🟠 65 pakietów do aktualizacji"})
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: aktualizacje")
        self.assertEqual(out["menu"]["Aktualizacje"], {"n": 1, "poziom": 1})

    def test_host_warning_names_the_field(self):
        hot = dict(HOST_OK, temperatura="🟡 75 °C — podwyższona")
        out = self.render(hosts={"lenovo": hot, "asus": HOST_ASLEEP})
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: hosty")
        self.assertEqual(out["hosty"], "🟡 Lenovo: temperatura 75 °C — podwyższona · ASUS uśpiony")
        self.assertEqual(out["menu"]["Infrastruktura"], {"n": 1, "poziom": 1})

    def test_internet_down_is_a_failure(self):
        out = self.render(router=dict(ROUTER_OK, internet="🔴 brak połączenia z internetem"),
                          mail={"stan": "⚠️ wp: sprawdź"})
        self.assertEqual(out["stan"], "🔴 awaria: sieć, poczta")
        self.assertEqual(out["siec"], "🔴 internet: brak połączenia z internetem")
        self.assertEqual(out["poczta"], "🟡 wp: sprawdź")
        self.assertEqual(out["menu"]["Infrastruktura"], {"n": 1, "poziom": 2})

    def test_backup_states(self):
        b = lambda task, err=None: (self.h.VZDUMP.update(task=task, error=err), self.h.summary_backup(self.now))[1]
        self.assertEqual(b(None)[0], 0)                                   # first read still pending
        self.assertEqual(b(None, "URLError: timeout")[0], 1)
        self.assertEqual(b({})[0], 1)
        self.assertEqual(b({"status": "OK", "starttime": self.now - 60})[0], 0)   # running
        lvl, txt = b({"status": "job errors", "starttime": self.now - 7200, "endtime": self.now - 3600})
        self.assertEqual((lvl, "nieudana" in txt), (2, True))
        lvl, txt = b({"status": "WARNINGS: 2", "starttime": self.now - 7200, "endtime": self.now - 3600})
        self.assertEqual((lvl, "z ostrzeżeniami" in txt), (1, True))
        self.h.VZDUMP["ts"] = self.now - 3600                             # PVE stopped answering an hour ago
        lvl, txt = b({"status": "OK", "starttime": self.now - 7200, "endtime": self.now - 3600}, "URLError: timeout")
        self.assertEqual((lvl, txt.startswith("brak odczytu z PVE od")), (1, True))
        self.h.VZDUMP["ts"] = self.now
        lvl, txt = b({"status": "OK", "starttime": self.now - 3 * 86400, "endtime": self.now - 3 * 86400 + 3600})
        self.assertEqual((lvl, "ostatniej nocy kopii nie było" in txt), (1, True))
        out = self.render()
        self.assertEqual((out["stan"], out["menu"]["Kopie"]), ("🟡 do sprawdzenia: kopie", {"n": 1, "poziom": 1}))


if __name__ == "__main__":
    unittest.main()
