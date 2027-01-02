#!/usr/bin/env python3
"""Tests of zadania.py and ct103-zadanie (HOM-2169). Run: python3 .ai/infra/compute/claude/kod/test_zadania.py"""
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
CATALOG = ".ai/domains/_spiecie/claude/katalog.json"
sys.path.insert(0, str(HERE))

# The timers of CT 103 read on the host before the change (HOM-2169, `systemctl show`), by job:
# OnCalendar, Persistent, random delay. A literal list on purpose: a changed schedule needs a change here.
TIMERS = {
    "higiena": ("*-*-* 07:10:00", True, 0),
    "ledger": ("Mon *-*-* 07:10:00", True, 0),          # was ct103-metryki
    "linear": ("*-*-* 00/6:15:00", True, 0),
    "linear-token": ("Mon *-*-* 06:20", True, 0),
    "macierz-replay": ("*-*-* 05:05", False, 0),
    "macierz-stan": ("*:07/30", False, 0),
    "node-update": ("*-*-* 05:25:00", True, 0),
    "owner-digest": ("*-*-* 08,18:00:00", True, 0),
    "owner-inbox": ("*:0/10", False, 0),
    "pojemnosc": ("*:1/5", False, 0),
    "przejecia": ("Mon *-*-* 06:40:00", True, 0),       # was ct103-modules-weekly
    "slady": ("*:03/10", True, 120),                    # was ct103-langfuse
    "sprzatanie": ("*-*-* 04:40:00", True, 0),
    "strona-okf": ("*-*-* *:07/30", True, 0),           # was wiedza-budowa
    "tokeny-claude": ("*:14/30", True, 0),
    "zdarzenia-hostow": ("*:0/15", False, 0),
}


def timer(text):
    """{key: value} of a unit file; a repeated key is an error."""
    pairs = [line.split("=", 1) for line in text.splitlines() if "=" in line and not line.startswith("#")]
    assert len({k for k, _ in pairs}) == len(pairs), text
    return dict(pairs)


class Committed(unittest.TestCase):
    """A1: the timers follow from the offers and run when they ran before."""

    def test_schedules_are_the_same_as_before(self):
        found = {}
        for path in HERE.glob("*.timer"):
            t = timer(path.read_text(encoding="utf-8"))
            job = path.name[len("ct103-"):-len(".timer")]
            self.assertEqual(path.name, f"ct103-{job}.timer")
            self.assertEqual(t["Unit"], f"ct103-zadanie@{job}.service")
            self.assertEqual(t["WantedBy"], "timers.target")
            found[job] = (t["OnCalendar"], t.get("Persistent") == "true", int(t.get("RandomizedDelaySec", 0)))
        self.assertEqual(found, TIMERS)

    def test_manifest_installs_and_enables_exactly_these_timers(self):
        files = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))["files"]
        names = {f"ct103-{j}.timer" for j in TIMERS}
        self.assertEqual({n: f for f in files if (n := f["src"]).endswith(".timer")},
                         {n: {"src": n, "dest": f"/etc/systemd/system/{n}", "mode": "0644",
                              "enable": [n], "restart": [n]} for n in names})
        self.assertEqual(sorted(u for f in files for u in f.get("enable", [])), sorted(names))

    def test_files_are_what_the_offers_give(self):
        r = subprocess.run([sys.executable, str(HERE / "zadania.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_every_command_starts_an_executable_of_its_unit(self):
        for row in json.loads((ROOT / CATALOG).read_text(encoding="utf-8"))["jobs"]:
            with self.subTest(job=row["offer"]):
                script = next(w for w in shlex.split(row["command"]) if "=" not in w)
                self.assertTrue(script.startswith(f".ai/{row['unit']}/"), script)
                self.assertTrue(os.access(ROOT / script, os.X_OK), script)

    def test_every_drop_in_belongs_to_a_job(self):
        for f in json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))["files"]:
            if "/ct103-zadanie@" in f["dest"] and ".service.d/" in f["dest"]:
                self.assertIn(f["dest"].split("@")[1].split(".service.d/")[0], TIMERS)


class Render(unittest.TestCase):
    def row(self, **fields):
        return {"unit": "modules/x", "offer": "a", "command": "true", "schedule": "daily", **fields}

    def test_delay_and_persistent_only_when_offered(self):
        import zadania
        plain, full = (timer(zadania.render([self.row(**f)])["ct103-a.timer"]) for f in ({}, {"persistent": True, "delay": 5}))
        self.assertEqual((plain.get("Persistent"), plain.get("RandomizedDelaySec")), ("false", None))
        self.assertEqual((full["Persistent"], full["RandomizedDelaySec"]), ("true", "5"))

    def test_bad_offers_are_refused(self):
        import zadania
        for rows in ([self.row(), self.row(unit="modules/y")], [self.row(schedule="daily\nUnit=x.service")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                zadania.render(rows)

    def test_write_drops_the_timer_of_a_gone_job(self):
        import zadania
        with tempfile.TemporaryDirectory() as d:
            here = Path(d)
            (here / "manifest.json").write_text(json.dumps({"files": [
                {"src": "x.conf"}, {"src": "ct103-old.timer", "enable": ["ct103-old.timer"]}]}))
            (here / "ct103-old.timer").write_text("old")
            self.assertEqual(zadania.sync(here, [self.row()], write=False), ["ct103-a.timer", "ct103-old.timer", "manifest.json"])
            zadania.sync(here, [self.row()], write=True)
            self.assertEqual(zadania.sync(here, [self.row()], write=False), [])
            self.assertEqual([f["src"] for f in json.loads((here / "manifest.json").read_text())["files"]],
                             ["x.conf", "ct103-a.timer"])
            self.assertFalse((here / "ct103-old.timer").exists())


class Runner(unittest.TestCase):
    """ct103-zadanie takes the command from the catalog of its worktree."""

    def run_job(self, job, command="true"):
        with tempfile.TemporaryDirectory() as d:
            wt = Path(d, "wt")
            (wt / CATALOG).parent.mkdir(parents=True)
            (wt / CATALOG).write_text(json.dumps({"jobs": [{"offer": "other", "command": "echo OTHER"},
                                                           {"offer": "a", "command": command}]}), encoding="utf-8")
            subprocess.run(["git", "init", "-q", str(wt)], check=True)
            return subprocess.run(["bash", str(HERE / "ct103-zadanie"), job], cwd=d, capture_output=True, text=True,
                                  env={**os.environ, "HOME": d, "CT103_WORKTREE": str(wt)})

    def test_runs_the_command_from_the_worktree_root(self):
        r = self.run_job("a", "X=ż sh -c 'echo \"$X\"'; test -d .ai/domains && echo \"$(echo ROOT)\"")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines()[-2:], ["ż", "ROOT"])
        self.assertNotIn("OTHER", r.stdout)

    def test_exit_code_of_the_command(self):
        self.assertEqual(self.run_job("a", "exit 3").returncode, 3)

    def test_unknown_or_bad_name_is_an_error(self):
        for job in ("b", "../a", "a b", ""):
            with self.subTest(job=job):
                r = self.run_job(job)
                self.assertEqual(r.returncode, 2)
                self.assertNotIn("OTHER", r.stdout)

    def test_unreadable_catalog_or_worktree_is_not_exit_1(self):
        """Exit 1 of zdarzenia-hostow is a verdict without an alarm, so the runner must not use it."""
        for catalog in (None, "{", "{}"):
            with self.subTest(catalog=catalog), tempfile.TemporaryDirectory() as d:
                wt = Path(d, "wt")
                if catalog is not None:
                    (wt / CATALOG).parent.mkdir(parents=True)
                    (wt / CATALOG).write_text(catalog, encoding="utf-8")
                r = subprocess.run(["bash", str(HERE / "ct103-zadanie"), "a"], cwd=d, capture_output=True, text=True,
                                   env={**os.environ, "HOME": d, "CT103_WORKTREE": str(wt)})
                self.assertEqual(r.returncode, 3, r.stderr)

    def test_list(self):
        self.assertEqual(self.run_job("lista").stdout.split(), ["other", "a"])


if __name__ == "__main__":
    unittest.main()
