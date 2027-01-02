#!/usr/bin/env python3
"""Tests for the homelab summary in hoststats (GET /api/summary, HOM-138).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_summary.py"""
import json
import os
import tempfile
import time
import unittest
from unittest import mock

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

HERE = os.path.dirname(os.path.abspath(__file__))

HOST_OK = {"stan": "🟢 działa od 4 d 3 h · odczyt 01:27", "goscie": "1 VM i 4 kontenery LXC — wszystkie działają ✅",
           "temperatura": "🟢 56 °C — w normie", "bateria": "🟢 56 % — na zasilaczu 🔌",
           "dysk_systemowy": "🟢 7 % zajęte · 6,5 GiB z 93,9 GiB", "dysk_danych": "🟢 52 % zajęte",
           "lacze": "🟢 2,5 Gb/s · ↓ 0,4 Mb/s"}
HOST_ASLEEP = {"stan": "🌙 uśpiony — budzi się na nocny backup ok. 01:00", **{k: "—" for k in HOST_OK if k != "stan"}}
ROUTER_OK = {"panel": "🟢 odpowiada · 6 ms", "dns": "🟢 działa · 2 ms · zna nazwy *.home",
             "internet": "🟢 działa · opóźnienie 1 ms (1.1.1.1: 1 ms, 9.9.9.9: 6 ms)"}
MAIL_OK = "✅ dane sprzed 5 min"
ROWS = ("Lenovo PVE", "ASUS PVE/PBS", "CT 101 docker", "Immich", "AdGuard Home")


class Summary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"HOSTSTATS_REPORTS": self.tmp.name,
               "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}
        self.h = laduj.hoststats(env)
        self.now = time.time()
        self.h.VZDUMP.update(task={"status": "OK", "starttime": self.now - 7200, "endtime": self.now - 3600},
                             ts=self.now, error=None)

    def render(self, hosts=None, router=None, updates=None, mail=None, disk=None, mem=None, disk110=None,
               health=None, disk102=None):
        hosts = hosts or {"lenovo": HOST_OK, "asus": HOST_ASLEEP}
        disks = {"101": disk or {"procent": 76.0, "wolne_gb": 14.2}, "110": disk110, "102": disk102}
        updates = updates or {}
        with mock.patch.object(self.h.podsumowanie, "render", side_effect=lambda host: hosts[host]), \
             mock.patch.object(self.h.podsumowanie, "router_render", return_value=router or ROUTER_OK), \
             mock.patch.object(self.h.podsumowanie, "update_rows",
                               return_value=[(n, updates.get(n, "✅ aktualne")) for n in ROWS]), \
             mock.patch.object(self.h.podsumowanie, "module_line",
                               side_effect=lambda title, now: (health if title == "Zdrowie" else mail) or MAIL_OK), \
             mock.patch.object(self.h.podsumowanie, "term_line", return_value="✅ brak terminów w 30 dni"), \
             mock.patch.object(self.h.uslugi, "module_line", return_value=MAIL_OK), \
             mock.patch.object(self.h.podsumowanie, "ct_disk", side_effect=lambda vmid, now: disks[vmid]), \
             mock.patch.object(self.h.podsumowanie, "ct101_mem", return_value=mem):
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
        self.assertEqual(out["poczta"], "🟢 dane sprzed 5 min")
        self.assertEqual({k: v["n"] for k, v in out["menu"].items()},
                         {"Start": 0, "Finanse": 0, "Dokumenty": 0, "Zdrowie": 0, "Infrastruktura": 0,
                          "Kopie i aktualizacje": 0})

    def test_finance_and_health_badges(self):
        # HOM-292: Finanse i Zdrowie mają własne strony, więc i własne liczniki w menu
        with mock.patch.object(self.h.podsumowanie, "fin_level", return_value=1):
            out = self.render(health="❌ Garmin: ConnectionError")
        self.assertEqual(out["menu"]["Finanse"], {"n": 1, "poziom": 1})
        self.assertEqual(out["menu"]["Zdrowie"], {"n": 1, "poziom": 2})
        self.assertEqual(out["stan"], "🟢 wszystko działa")  # kafelek „Stan homelabu” bez zmian

    def test_health_badge_from_published_state(self):
        # HOM-2122: the module's status line decides; „czeka na konfigurację” is only a row of a fresh file
        for line, want in (("✅ dane sprzed 12 h", {"n": 0, "poziom": 0}), ("⚠️ dane sprzed 30 h", {"n": 1, "poziom": 1}),
                           ("⚠️ brak stanu modułu", {"n": 1, "poziom": 1}), ("❌ brak pliku", {"n": 1, "poziom": 2})):
            with self.subTest(line=line):
                self.assertEqual(self.render(health=line)["menu"]["Zdrowie"], want)

    def test_pending_updates_are_not_a_warning(self):
        out = self.render(updates={"Lenovo PVE": "🟠 65 pakietów (8 bezp.)", "Immich": "🟠 server → v3.4.1"})
        self.assertEqual(out["stan"], "🟢 wszystko działa")
        self.assertTrue(out["aktualizacje"].startswith("🟠 2 z "))
        self.assertEqual(out["menu"]["Kopie i aktualizacje"], {"n": 2, "poziom": 0})

    def test_stale_update_report_is_a_warning(self):
        out = self.render(updates={"Lenovo PVE": "⚠️ stary raport (10.11 01:20) · 🟠 65 pakietów"})
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: aktualizacje")
        self.assertEqual(out["menu"]["Kopie i aktualizacje"], {"n": 1, "poziom": 1})

    def test_host_warning_names_the_field(self):
        hot = dict(HOST_OK, temperatura="🟡 75 °C — podwyższona")
        out = self.render(hosts={"lenovo": hot, "asus": HOST_ASLEEP})
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: hosty")
        self.assertEqual(out["hosty"], "🟡 Lenovo: temperatura 75 °C — podwyższona · ASUS uśpiony")
        self.assertEqual(out["menu"]["Infrastruktura"], {"n": 1, "poziom": 1})

    def test_internet_down_is_a_failure(self):
        out = self.render(router=dict(ROUTER_OK, internet="🔴 brak połączenia z internetem"),
                          mail="⚠️ wp: sprawdź")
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
        self.assertEqual((out["stan"], out["menu"]["Kopie i aktualizacje"]),
                         ("🟡 do sprawdzenia: kopie", {"n": 1, "poziom": 1}))

    def test_ct101_mem_from_pve_and_warning(self):
        # HOM-358: PVE `mem` of CT 101 (no page cache) from the Lenovo read; stale read = no alarm
        gib = 2**30
        self.h.STATE["lenovo"]["ok"] = {"ts": self.now - 60, "ct101_mem": (int(9.2 * gib), 10 * gib, 512 * 2**20, gib)}
        m = self.h.ct101_mem(self.now)
        self.assertEqual(m, {"procent": 92.0, "uzyte_gib": 9.2, "limit_gib": 10.0, "swap_procent": 50.0})
        self.assertIsNone(self.h.ct101_mem(self.now + 3600))
        self.h.STATE["lenovo"]["ok"] = {"ts": self.now, "ct101_mem": None}
        self.assertIsNone(self.h.ct101_mem(self.now))
        out = self.render(mem={"procent": 60.0, "uzyte_gib": 6.0, "limit_gib": 10.0, "swap_procent": 1.0})
        self.assertEqual(out["stan"], "🟢 wszystko działa")
        self.assertEqual(out["pamiec_ct101"]["procent"], 60.0)
        out = self.render(mem=m)
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: hosty")
        self.assertTrue(out["hosty"].endswith("· pamięć CT 101 92 % (9,2 z 10 GiB, swap 50 %)"), out["hosty"])
        self.assertEqual(out["menu"]["Infrastruktura"], {"n": 1, "poziom": 1})
        out = self.render(mem=dict(m, procent=97.0))
        self.assertTrue(out["stan"].startswith("🔴 awaria"))

    def test_ct101_disk_field_and_warning(self):
        out = self.render()
        self.assertEqual(out["dysk_ct101"], {"procent": 76.0, "wolne_gb": 14.2})
        self.assertEqual(out["stan"], "🟢 wszystko działa")
        out = self.render(disk={"procent": 87.0, "wolne_gb": 7.7})
        self.assertEqual(out["stan"], "🟡 do sprawdzenia: hosty")
        self.assertTrue(out["hosty"].endswith("· dysk CT 101 87 % (wolne 8 GB)"), out["hosty"])
        self.assertEqual(out["menu"]["Infrastruktura"], {"n": 1, "poziom": 1})
        out = self.render(disk={"procent": 96.0, "wolne_gb": 2.0})
        self.assertTrue(out["stan"].startswith("🔴 awaria"))

    def test_ct101_disk_from_pve_guest(self):
        # HOM-367: hoststats in CT 109 reads CT 101's rootfs from the PVE guest list, not statvfs
        guests = [{"kind": "ct", "vmid": 109, "disk": 1, "maxdisk": 2},
                  {"kind": "ct", "vmid": 101, "disk": 76 * 10**9, "maxdisk": 100 * 10**9}]
        self.h.STATE["lenovo"]["ok"] = {"ts": self.now - 60, "guests": guests}
        self.assertEqual(self.h.ct_disk("101", self.now), {"procent": 76.0, "wolne_gb": 24.0})
        self.assertIsNone(self.h.ct_disk("101", self.now + 3600))           # stale read
        self.h.STATE["lenovo"]["ok"] = {"ts": self.now, "guests": guests[:1]}
        self.assertIsNone(self.h.ct_disk("101", self.now))                  # CT 101 not running

    def test_ct110_disk_field(self):
        # HOM-1006: Langfuse's ClickHouse grows without retention; Gatus alarms on dysk_ct110.procent
        guests = [{"kind": "ct", "vmid": 101, "disk": 1, "maxdisk": 2},
                  {"kind": "ct", "vmid": 110, "disk": 22 * 10**9, "maxdisk": 32 * 10**9}]
        self.h.STATE["lenovo"]["ok"] = {"ts": self.now - 60, "guests": guests}
        self.assertEqual(self.h.ct_disk("110", self.now), {"procent": 68.8, "wolne_gb": 10.0})
        self.assertIsNone(self.h.ct_disk("110", self.now + 3600))      # stale read: Gatus counts a failure
        out = self.render(disk110={"procent": 71.0, "wolne_gb": 9.3})
        self.assertEqual(out["dysk_ct110"], {"procent": 71.0, "wolne_gb": 9.3})
        self.assertEqual(out["dysk_ct101"], {"procent": 76.0, "wolne_gb": 14.2})
        self.assertEqual(out["stan"], "🟢 wszystko działa")             # alarm only in Gatus, not on „hosty”

    def test_ct102_disk_field(self):
        # HOM-1183: AdGuard filled CT 102 once; Gatus alarms on dysk_ct102.procent, like dysk_ct110
        out = self.render(disk102={"procent": 86.0, "wolne_gb": 0.6})
        self.assertEqual(out["dysk_ct102"], {"procent": 86.0, "wolne_gb": 0.6})
        self.assertEqual(out["stan"], "🟢 wszystko działa")             # alarm only in Gatus, not on „hosty”

    def test_stan_copy(self):
        root = os.path.join(self.tmp.name, "kopia")
        n = self.h.stan_save({"czas": 1, "pliki": {
            "zrzuty/lacze.json": {"razem": 3}, "zrzuty/stan.json": None,
            "../x.json": {"zle": 1}, "zrzuty/../../x.json": {}, "inne/a.json": {}, "zrzuty/a.db": {}, "poczta/wp.json": {}}}, root)
        self.assertEqual(n, 1)
        with open(os.path.join(root, "zrzuty", "lacze.json")) as f:
            self.assertEqual(json.load(f), {"razem": 3})
        self.assertEqual(sorted(os.listdir(root)), ["zrzuty"])
        self.h.stan_save({"pliki": {"zrzuty/lacze.json": None}}, root)    # null removes the old copy
        self.assertEqual(os.listdir(os.path.join(root, "zrzuty")), [])
        with self.assertRaises(ValueError):
            self.h.stan_save({"blad": "x"}, root)

    def test_stan_age(self):
        with mock.patch.object(self.h.wspolne, "STAN_URL", ""):
            self.assertIsNone(self.h.stan_age(self.now))
        with mock.patch.object(self.h.wspolne, "STAN_URL", "http://x/stan.json"), \
             mock.patch.dict(self.h.STAN, {"ts": self.now - 90, "error": None}):
            self.assertEqual(self.h.stan_age(self.now), {"wiek_s": 90, "blad": None})


class UpdateRows(unittest.TestCase):
    """Summary tiles on „Kopie i aktualizacje” (HOM-240): one row per host, CT and Docker stack."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"HOSTSTATS_REPORTS": self.tmp.name,
               "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}
        self.h = laduj.hoststats(env)
        now = time.time()
        self.h.save_report("pve", json.dumps({
            "host": "pve", "ts": now,
            "packages": {"count": 66, "security": 8, "checked": now, "items": [{"name": "pve-manager", "new": "9.2.26"}]},
            "kernel": {"running": "7.0.14", "reboot_needed": True, "newest_installed": "7.0.15"},
            "versions": {"pve-manager": "9.2.21"},
            "lxc": {"101": {"name": "docker", "count": 0, "unattended": {}},
                    "102": {"name": "adguard", "count": 3, "security": 1, "unattended": {"installed": True}}},
            "adguard": {"version": "0.107.60"}, "vm": {"100": {"os_version": "16.2"}}}))
        self.h.UPD.update(github={"adguard": "0.107.61", "haos": "16.2"}, wud_ts=now, wud_error=None, wud={
            "immich_server": {"labels": {"com.docker.compose.project": "immich"}, "updateAvailable": True,
                              "updateKind": {"kind": "tag", "remoteValue": "v3.4.1"}},
            "immich_postgres": {"labels": {"com.docker.compose.project": "immich"}, "updateAvailable": True},
            "jellyfin-jellyfin-1": {"labels": {"com.docker.compose.project": "jellyfin"}, "updateAvailable": False},
            "jellyfin-tailscale-1": {"labels": {"com.docker.compose.project": "jellyfin"}, "updateAvailable": True,
                                     "updateKind": {"kind": "digest"}},
            "spliit-app-1": {"labels": {"com.docker.compose.project": "spliit"}, "error": {"message": "x"}},
            "hl-podglad-123": {"labels": {}, "updateAvailable": True},   # throwaway, no compose project
        })

    def test_systems(self):
        rows = dict(self.h.systems_rows())
        self.assertEqual(rows["Lenovo PVE"], "🟠 66 pakietów (8 bezp.) · 🔄 restart · PVE 9.2.21")
        self.assertTrue(rows["ASUS PVE/PBS"].startswith("⚠️ brak raportu"))
        self.assertEqual(rows["CT 101 docker"], "✅ aktualny")          # ⚪ auto-poprawki: not a warning
        self.assertTrue(rows["CT 102 adguard"].startswith("🟠 3 pakiety (1 bezp.)"))
        self.assertIn("auto-poprawki: ⚠️ zainstalowane, ale wyłączone", rows["CT 102 adguard"])
        self.assertEqual(self.h.level(rows["CT 102 adguard"]), 1)   # counted in the menu badge
        self.assertTrue(rows["CT 103"].startswith("⚪"))   # not in the report: no name, still a row

    def test_haos_version_only_from_vm_100(self):
        """The version comes from `vm.100`; the key `homeassistant` from before HOM-2239 is not read."""
        version = {"os": "Home Assistant OS 16.1", "os_version": "16.1"}
        base = {k: v for k, v in self.h.load_report("pve").items() if k not in ("vm", "received")}
        for shape, shown in (({"vm": {"100": version}}, True), ({"homeassistant": version}, False)):
            with self.subTest(shape=shape):
                self.h.save_report("pve", json.dumps({**base, **shape}))
                tile = self.h.render_updates("homeassistant")
                row = dict(self.h.apps_rows())["Home Assistant OS"]
                self.assertEqual("16.1" in str(tile), shown)
                self.assertEqual("16.1" in row, shown)

    def asus_awake(self, *periods):
        """Write ASUS samples once a minute over each (start, end) period."""
        con = self.h.db()
        con.execute("DELETE FROM samples WHERE host='asus'")
        for start, end in periods:
            for ts in range(int(start), int(end) + 1, 60):
                con.execute("INSERT INTO samples (host, ts, temp, battery) VALUES ('asus', ?, 50, 90)", (ts,))
        con.commit()
        con.close()

    def test_asus_report_missing_while_awake(self):
        """HOM-1184: ASUS was up but its report did not arrive (e.g. a stale copy sends elsewhere)."""
        now = time.time()
        h = 3600
        self.h.save_report("pbs", json.dumps({"host": "pbs", "ts": now - 20 * h, "packages": {"count": 0},
                                              "kernel": {"running": "7.0.14"}, "versions": {}}))
        last_night = (now - 20 * h - 3 * h, now - 20 * h + 45 * 60)
        self.asus_awake(last_night, (now - 150 * 60, now))      # up 2.5 h tonight, no report
        row = dict(self.h.systems_rows())["ASUS PVE/PBS"]
        self.assertTrue(row.startswith("⚠️ raport nie dotarł mimo włączonego ASUS-a"), row)
        self.assertEqual(self.h.level(row), 1)
        self.asus_awake(last_night, (now - 10 * 60, now))       # just woke: boot report still on its way
        self.assertEqual(dict(self.h.systems_rows())["ASUS PVE/PBS"], "✅ aktualny")
        self.asus_awake(last_night)                             # daytime silence after a normal night
        self.assertEqual(dict(self.h.systems_rows())["ASUS PVE/PBS"], "✅ aktualny")
        self.asus_awake()                                       # no history at all
        self.assertEqual(dict(self.h.systems_rows())["ASUS PVE/PBS"], "✅ aktualny")

    def test_apps(self):
        rows = self.h.apps_rows()
        self.assertEqual([n for n, _ in rows],
                         ["AdGuard Home", "Home Assistant OS", "Immich", "Jellyfin", "Spliit"])
        rows = dict(rows)
        self.assertEqual(rows["Immich"], "🟠 server → v3.4.1")       # Postgres pinned by Immich, not counted
        self.assertEqual(rows["Jellyfin"], "🟠 tailscale → nowy obraz")
        self.assertEqual(rows["Spliit"], "⚠️ błąd odczytu: app")
        self.assertEqual(rows["AdGuard Home"], "🟠 0.107.60 → 0.107.61")
        self.assertEqual(rows["Home Assistant OS"], "✅ 16.2")

    def test_apps_ct109(self):
        """HOM-368: containers from the second WUD (CT 109) get their own stack rows."""
        self.h.UPD.update(wud109={
            "homepage": {"labels": {"com.docker.compose.project": "homepage"}, "updateAvailable": True,
                         "updateKind": {"kind": "tag", "remoteValue": "v1.9"}}},
            wud109_ts=1, wud109_error=None)
        try:
            rows = dict(self.h.apps_rows())
            self.assertEqual(rows["Homepage"], "🟠 homepage → v1.9")
            self.assertEqual(rows["Immich"], "🟠 server → v3.4.1")      # CT 101 rows stay
            self.h.UPD["wud109_error"] = "URLError"
            self.assertIn("What's Up Docker (CT 109)", dict(self.h.apps_rows()))
        finally:
            self.h.UPD.update(wud109=None, wud109_ts=None, wud109_error=None)

    def test_endpoint_shape(self):
        out = self.h.render_apps()["pozycje"]
        self.assertEqual(out[-1]["nazwa"], "Sprawdzono")
        self.assertTrue(all(set(r) == {"nazwa", "stan", "link"} for r in out))
        links = {r["nazwa"]: r["link"] for r in out}   # HOM-242: every row opens its details
        self.assertEqual(links["Immich"], "http://192.168.51.26:8080/szczegoly/stos-immich")
        self.assertEqual(links["AdGuard Home"], "http://192.168.51.26:8080/szczegoly/adguard")
        self.assertEqual(links["Sprawdzono"], self.h.UPDATES_DOC)
        sys_links = {r["nazwa"]: r["link"] for r in self.h.render_systems()["pozycje"]}
        self.assertEqual(sys_links["CT 102 adguard"], "http://192.168.51.26:8080/szczegoly/ct102")

    def test_details_page(self):
        page = self.h.details_html("lenovo")
        self.assertIn("pve-manager → 9.2.26", page)
        self.assertIn("Lenovo PVE", page)
        page = self.h.details_html("stos-immich")
        self.assertIn("immich_server: ? → 🟠 v3.4.1", page)
        self.assertIn("immich_postgres: ustala Immich", page)
        self.assertIsNone(self.h.details_html("stos-nieznany"))
        self.assertIsNone(self.h.details_html("immich"))       # per-container tiles have stack pages instead
        self.assertIsNone(self.h.details_html("../etc"))
        self.h.UPD["wud"]["x<b>"] = {"labels": {"com.docker.compose.project": "spliit"}}
        self.assertIn("x&lt;b&gt;", self.h.details_html("stos-spliit"))

    def test_history_row(self):
        self.assertEqual(self.h.history_label((48, 83, 10), (46, 83, 70), "°C"), "24 h 48–83 °C · 7 dni 46–83 °C")
        self.assertEqual(self.h.history_label((0, 0, 0), (0, 0, 0), "%"), "— brak danych")


class VzdumpTile(unittest.TestCase):
    """GET /api/vzdump (HOM-444): the tile uses the summary's read and thresholds."""
    setUp = Summary.setUp

    def test_ok_matches_summary(self):
        out = self.h.vzdump_render(self.now)
        self.assertEqual(out["poziom"], 0)
        self.assertEqual(out["wynik"], "OK")
        self.assertEqual(out["stan"], "🟢 " + self.h.summary_backup(self.now)[1])
        self.assertNotEqual(out["koniec"], "—")

    def test_failed_and_running(self):
        self.h.VZDUMP["task"] = {"status": "job errors", "starttime": self.now - 7200, "endtime": self.now - 7000}
        out = self.h.vzdump_render(self.now)
        self.assertEqual((out["poziom"], out["wynik"]), (2, "job errors"))
        self.assertTrue(out["stan"].startswith("🔴 nocna kopia nieudana"))
        self.h.VZDUMP["task"] = {"status": None, "starttime": self.now - 60}
        out = self.h.vzdump_render(self.now)
        self.assertEqual((out["poziom"], out["wynik"], out["koniec"]), (0, "w toku", "—"))

    def test_stale_and_no_read(self):
        self.h.VZDUMP["task"]["endtime"] = self.now - 40 * 3600
        self.assertEqual(self.h.vzdump_render(self.now)["poziom"], 1)
        self.h.VZDUMP.update(task=None, error="URLError: x")
        out = self.h.vzdump_render(self.now)
        self.assertEqual((out["poziom"], out["wynik"], out["start"]), (1, "—", "—"))


if __name__ == "__main__":
    unittest.main()
