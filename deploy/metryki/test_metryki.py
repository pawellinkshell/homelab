"""Tests for the metryki stack (HOM-360): parsing Docker API data, disk attribution, sizes walk."""

import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import eksporter  # noqa: E402
import rozmiary  # noqa: E402


def cont(cid, name, stack, mounts=(), state="running", image="sha256:a", status="Up 2 days", service=""):
    labels = {"com.docker.compose.project": stack} if stack else {}
    if service:
        labels["com.docker.compose.service"] = service
    return {"Id": cid, "Names": ["/" + name], "State": state, "Status": status, "ImageID": image,
            "Labels": labels,
            "Mounts": [{"Type": t, ("Source" if t == "bind" else "Name"): v} for t, v in mounts]}


STATS = {
    "memory_stats": {"usage": 1000, "limit": 3221225472,
                     "stats": {"inactive_file": 300, "anon": 600}},
    "cpu_stats": {"cpu_usage": {"total_usage": 2_500_000_000}},
    "pids_stats": {"current": 7},
    "networks": {"eth0": {"rx_bytes": 10, "tx_bytes": 20}, "eth1": {"rx_bytes": 1, "tx_bytes": 2}},
    "blkio_stats": {"io_service_bytes_recursive": [
        {"major": 252, "minor": 0, "op": "read", "value": 100},
        {"major": 259, "minor": 0, "op": "read", "value": 50},
        {"major": 259, "minor": 0, "op": "write", "value": 70}]},
}


class ParseTest(unittest.TestCase):
    def test_container(self):
        c = eksporter.parse_container(cont("x1", "paperless-db-1", "paperless",
                                           [("bind", "/opt/paperless/db"), ("volume", "v1")]))
        self.assertEqual(c["name"], "paperless-db-1")
        self.assertEqual(c["stack"], "paperless")
        self.assertTrue(c["running"])
        self.assertEqual(c["mounts"], [("bind", "/opt/paperless/db"), ("volume", "v1")])
        self.assertEqual(eksporter.parse_container(cont("x2", "a", None))["stack"], eksporter.NO_STACK)

    def test_stats(self):
        s = eksporter.parse_stats(STATS)
        self.assertEqual(s["mem"], 700)
        self.assertEqual(s["rss"], 600)
        self.assertEqual(s["cpu"], 2.5)
        self.assertEqual((s["io_read"], s["io_write"]), (150, 70))
        self.assertEqual(s["net"], (11, 22))
        self.assertEqual(s["pids"], 7)

    def test_stats_shared_network(self):
        s = dict(STATS)
        del s["networks"]
        self.assertIsNone(eksporter.parse_stats(s)["net"])

    def test_df(self):
        cs = [eksporter.parse_container(c) for c in (
            cont("a", "immich_server", "immich", [("volume", "anon1")], image="sha256:i"),
            cont("b", "immich_ml", "immich", image="sha256:i"),
            cont("c", "hoststats", "homepage", image="sha256:i"))]
        df = {"Volumes": [
                  {"Name": "anon1", "Labels": {"com.docker.volume.anonymous": ""}, "UsageData": {"Size": 5}},
                  {"Name": "firefly_db", "Labels": {"com.docker.compose.project": "firefly"},
                   "UsageData": {"Size": 7}},
                  {"Name": "unknown", "Labels": None, "UsageData": {"Size": -1}}],
              "Images": [{"Id": "sha256:i", "Size": 100}],
              "Containers": [{"Id": "a", "SizeRw": 3}, {"Id": "b", "SizeRw": 4}, {"Id": "c", "SizeRw": 1}]}
        out = eksporter.parse_df(df, cs)
        self.assertEqual(out["immich"], {"wolumeny": 5, "obrazy": 100, "warstwy": 7})
        self.assertEqual(out["homepage"], {"obrazy": 100, "warstwy": 1})
        self.assertEqual(out["firefly"], {"wolumeny": 7})


class StackHealthTest(unittest.TestCase):
    """GET /zdrowie/<stack> (HOM-424)."""

    def cs(self, *extra):
        base = [cont("1", "wymiana-filebrowser-1", "wymiana", service="filebrowser"),
                cont("2", "wymiana-sprzatanie-1", "wymiana", service="sprzatanie"),
                cont("3", "inny", "inny", state="exited")]
        return [eksporter.parse_container(c) for c in base + list(extra)]

    def test_all_running(self):
        code, doc = eksporter.stack_health(self.cs(), "wymiana", 10, 60)
        self.assertEqual((code, doc["ok"], doc["kontenery"], doc["niedzialajace"]), (200, True, 2, []))

    def test_required_service_missing(self):
        code, doc = eksporter.stack_health(self.cs(), "wymiana", 10, 60, ["filebrowser", "tailscale"])
        self.assertEqual((code, doc["brakujace_uslugi"]), (503, ["tailscale"]))
        ts = cont("6", "wymiana-tailscale-1", "wymiana", service="tailscale")
        self.assertEqual(eksporter.stack_health(self.cs(ts), "wymiana", 10, 60, ["filebrowser", "tailscale"])[0], 200)

    def test_down_or_unhealthy(self):
        code, doc = eksporter.stack_health(self.cs(cont("4", "wymiana-x", "wymiana", state="exited")), "wymiana", 10, 60)
        self.assertEqual((code, doc["niedzialajace"]), (503, ["wymiana-x"]))
        sick = cont("5", "wymiana-y", "wymiana", status="Up 1 hour (unhealthy)")
        self.assertEqual(eksporter.stack_health(self.cs(sick), "wymiana", 10, 60)[1]["niedzialajace"], ["wymiana-y"])

    def test_stale_and_unknown(self):
        self.assertEqual(eksporter.stack_health(self.cs(), "wymiana", 61, 60)[0], 503)
        self.assertEqual(eksporter.stack_health(self.cs(), "brak", 10, 60)[0], 404)


class DataDirsTest(unittest.TestCase):
    CS = [eksporter.parse_container(c) for c in (
        cont("1", "immich_server", "immich", [("bind", "/mnt/crucial"), ("bind", "/mnt/crucial/immich")]),
        cont("2", "filebrowser", "filebrowser", [("bind", "/mnt/crucial/media")]),
        cont("3", "beets", "beets", [("bind", "/mnt/crucial/media/muzyka"),
                                     ("bind", "/mnt/crucial/media/muzyka/x")]),
        cont("4", "navidrome", "navidrome", [("bind", "/mnt/crucial/media/muzyka"), ("bind", "/opt/navidrome")]),
        cont("5", "poczta", "poczta", [("bind", "/mnt/crucial/poczta"), ("bind", "/etc/localtime")]))]
    SIZES = {"/mnt/crucial": 1000, "/mnt/crucial/immich": 600, "/mnt/crucial/media": 300,
             "/mnt/crucial/media/muzyka": 200, "/mnt/crucial/media/muzyka/x": 50, "/mnt/crucial/poczta": 40,
             "/opt/navidrome": 9, "/opt/navidrome/data": 8, "/opt": 20}

    def rows(self):
        return {r["path"]: r for r in eksporter.data_dirs(self.CS, self.SIZES)}

    def test_ancestor_of_other_stacks_not_counted(self):
        r = self.rows()
        self.assertFalse(r["/mnt/crucial"]["counted"])
        self.assertFalse(r["/mnt/crucial/media"]["counted"])
        self.assertFalse(r["/mnt/crucial/media"]["shared"])

    def test_own_dir_counted_even_under_foreign_ancestor(self):
        self.assertTrue(self.rows()["/mnt/crucial/immich"]["counted"])
        self.assertTrue(self.rows()["/mnt/crucial/poczta"]["counted"])

    def test_shared_and_nested(self):
        r = self.rows()
        self.assertTrue(r["/mnt/crucial/media/muzyka"]["shared"])
        self.assertFalse(r["/mnt/crucial/media/muzyka/x"]["counted"])  # inside a dir beets already has
        self.assertNotIn("/etc/localtime", r)
        self.assertNotIn("/opt/navidrome", r)

    def test_render(self):
        state = {"containers": self.CS, "stats": {"1": eksporter.parse_stats(STATS)}, "stats_time": 5,
                 "df": {"immich": {"obrazy": 3}}, "df_time": 6, "errors": {"stats": 0, "df": 1}}
        text = eksporter.render(state, {"czas": 7, "rozmiary": self.SIZES}, host_mem=10 * 2**30)
        self.assertIn('ct101_kontener_pamiec_bajty{kontener="immich_server",stos="immich"} 700', text)
        self.assertIn('ct101_kontener_limit_pamieci_bajty{kontener="immich_server",stos="immich"} 3221225472',
                      text)
        self.assertIn('ct101_stos_dysk_bajty{stos="immich",rodzaj="dane"} 600', text)
        self.assertIn('ct101_stos_dysk_bajty{stos="beets",rodzaj="dane_wspolne"} 200', text)
        self.assertIn('ct101_stos_dysk_bajty{stos="navidrome",rodzaj="opt"} 9', text)
        self.assertIn('ct101_stos_dysk_bajty{stos="immich",rodzaj="obrazy"} 3', text)
        self.assertIn('ct101_kontener_dziala{kontener="poczta",stos="poczta"} 1', text)
        self.assertNotIn('kontener_pamiec_bajty{kontener="poczta"', text)  # no stats read for it
        self.assertIn('ct101_zbieracz_ostatni_odczyt_sekundy{zrodlo="rozmiary"} 7', text)
        self.assertIn('ct101_zbieracz_bledy_total{zrodlo="df"} 1', text)
        for line in text.splitlines():
            if not line.startswith("#"):
                self.assertRegex(line, r'^ct101_[a-z_]+\{[^}]*\} -?[0-9.e+]+$')

    def test_no_limit_hidden(self):
        state = {"containers": self.CS[:1], "stats": {"1": eksporter.parse_stats(STATS)}, "stats_time": 0,
                 "df": None, "df_time": 0, "errors": {"stats": 0, "df": 0}}
        text = eksporter.render(state, None, host_mem=3221225472)
        self.assertNotIn("ct101_kontener_limit_pamieci_bajty{", text)


class SizesTest(unittest.TestCase):
    def test_walk(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "a", "b", "c"))
            with open(os.path.join(d, "a", "b", "c", "f"), "wb") as f:
                f.write(b"x" * 100_000)
            os.link(os.path.join(d, "a", "b", "c", "f"), os.path.join(d, "a", "hard"))
            totals, errors = rozmiary.measure(d, "/mnt/crucial", 2)
            self.assertEqual(errors, 0)
            self.assertIn("/mnt/crucial/a/b", totals)
            self.assertNotIn("/mnt/crucial/a/b/c", totals)
            file_bytes = os.stat(os.path.join(d, "a", "hard")).st_blocks * 512
            self.assertGreaterEqual(totals["/mnt/crucial/a"], file_bytes)
            self.assertLess(totals["/mnt/crucial/a"], 2 * file_bytes)  # hard link counted once
            self.assertGreaterEqual(totals["/mnt/crucial"], totals["/mnt/crucial/a"])

    def test_missing_root(self):
        self.assertEqual(rozmiary.measure("/nie/ma/takiego", "/opt", 1), ({}, 1))

    def test_run_once_writes_json(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "opt", "stos"))
            old = (rozmiary.HOST, rozmiary.OUT, rozmiary.ROOTS)
            rozmiary.HOST, rozmiary.OUT, rozmiary.ROOTS = d, os.path.join(d, "r.json"), {"/opt": 1}
            try:
                rozmiary.run_once()
            finally:
                rozmiary.HOST, rozmiary.OUT, rozmiary.ROOTS = old
            with open(os.path.join(d, "r.json"), encoding="utf-8") as f:
                doc = json.load(f)
            self.assertIn("/opt/stos", doc["rozmiary"])
            self.assertEqual(doc["bledy"], 0)

    def test_quiet_window(self):
        def at(h, m):
            return time.mktime((2026, 11, 18, h, m, 0, 0, 0, -1))
        self.assertTrue(rozmiary.in_quiet(at(1, 0)))
        self.assertTrue(rozmiary.in_quiet(at(5, 29)))
        self.assertFalse(rozmiary.in_quiet(at(5, 30)))
        self.assertFalse(rozmiary.in_quiet(at(0, 59)))


if __name__ == "__main__":
    unittest.main()
