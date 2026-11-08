#!/usr/bin/env python3
"""Tests for pve-op (HOM-82). No host access: subprocess is replaced by stubs.

    python3 deploy/pve-op/test_pve_op.py
"""
import datetime as dt
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
import random
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("pve_op", os.path.join(HERE, "pve-op"))
_spec = importlib.util.spec_from_loader("pve_op", _loader)
po = importlib.util.module_from_spec(_spec)
_loader.exec_module(po)

POL = po.load_policy(os.path.join(HERE, "policy.toml"))
NOON = dt.datetime(2026, 11, 9, 12, 0)
NIGHT = dt.datetime(2026, 11, 9, 23, 30)
BACKUP = dt.datetime(2026, 11, 9, 2, 30)


def plan(text, now=NOON):
    return po.plan(po.tokenize(text), POL, now)


ATTACKS = [
    # shell syntax and obfuscation
    "status 104 cezar.service; reboot",
    "status 104 cezar.service;reboot",
    "status 104 $(reboot)",
    "status 104 `reboot`",
    "status 104 cezar.service | sh",
    "status 104 cezar.service && reboot",
    "status 104 cezar.service > /etc/passwd",
    "status 104 'cezar.service'",
    'status 104 "cezar.service"',
    "status 104 cez\\ar.service",
    "status 104 ${IFS}cezar.service",
    "status 104 cezar.service\nreboot",
    "status 104 cezar.service\treboot",
    "status  104 cezar.service",
    " status 104 cezar.service",
    "status 104 cezar.service ",
    "status 104 cezаr.service",            # Cyrillic а
    "status 104 cezar.service\x00",
    "status 104 *.service",
    "status 104 cezar.service#",
    # option injection
    "status 104 --help",
    "status 104 -H",
    "logs 104 cezar.service --since 2h;id",
    "logs 104 cezar.service --since -2h",
    "logs 104 cezar.service --since 2026-01-01",
    "logs 104 cezar.service --lines 9999",
    "logs 104 cezar.service --lines 0",
    "logs 104 cezar.service --lines 10 --lines 20",
    "logs 104 cezar.service --output json",
    "logs 104 cezar.service --since",
    "logs 104 cezar.service -f",
    # paths and traversal
    "status 104 ../../etc/passwd",
    "status 104 ..service",
    "status 104 a..service",
    "snapshot 104 ../x",
    "snapshot 104 x/y",
    "snapshot 104 -x",
    "snapshot 104 1abc",
    "snapshot 104 " + "a" * 40,
    "status /etc cezar.service",
    # unknown operations and targets
    "destroy 104",
    "pct destroy 104",
    "rollback 104 pveop-x",
    "delsnapshot 104 pveop-x",
    "stop 100",
    "shell",
    "bash -c id",
    "STATUS 104 cezar.service",
    "status 105 cezar.service",
    "status 0104 cezar.service",
    "status 104.0 cezar.service",
    "status asus pbs.service",
    "status 104 cezar",
    "status 104 ssh.service",
    "status 104 cezar.service extra",
    "status 104",
    "",
    "help me",
    "recent 0",
    "recent -1",
    "recent 1 2",
    "recent 10000",
    "status 104 cezar.service a b c d e f",
    # allowed shape, forbidden by the lists
    "run-unit 104 cezar.service",
    "run-unit 104 caddy.service",
    "restart 104 tailscaled.service",
    "restart 104 sshd.service",
    "restart 103 claude-rc.service",
    "restart pve claude-gate.service",
    "restart pve pve-cluster.service",
    "restart pve pveproxy.service",
    "restart 101 docker.service",
    "restart 100 homeassistant.service",
    "status 100 homeassistant.service",
    "apt-upgrade pve",
    "apt-upgrade 100",
    "apt-upgrade 105",
    "snapshot pve x",
    "snapshot 105 x",
    # night-only targets during the day
    "restart 102 AdGuardHome.service",
    "apt-upgrade 101",
    "apt-upgrade 102",
]


class Attacks(unittest.TestCase):
    def test_all_refused_day_and_night_and_backup(self):
        night_ok = {"restart 102 AdGuardHome.service", "apt-upgrade 101", "apt-upgrade 102"}
        for when in (NOON, NIGHT, BACKUP):
            for a in ATTACKS:
                if when is NIGHT and a in night_ok:
                    continue
                with self.subTest(a=a, when=when.time()):
                    with self.assertRaises((po.Usage, po.Deny)):
                        plan(a, when)

    def test_night_only_targets_allowed_at_night(self):
        self.assertEqual(plan("restart 102 AdGuardHome.service", NIGHT)["commands"],
                         [["pct", "exec", "102", "--", "systemctl", "restart", "--",
                           "AdGuardHome.service"]])
        self.assertTrue(plan("apt-upgrade 101", NIGHT)["mutating"])

    def test_backup_window_blocks_reads_too(self):
        with self.assertRaises(po.Deny):
            plan("status 104 cezar.service", BACKUP)
        self.assertEqual(plan("help", BACKUP)["commands"], [])

    def test_protected_unit_even_if_policy_lists_it(self):
        pol = json.loads(json.dumps(POL))
        pol["targets"]["104"]["restart_units"].append("sshd.service")
        pol["targets"]["103"]["restart_units"] = ["claude-rc.service"]
        for text in ("restart 104 sshd.service", "restart 103 claude-rc.service"):
            with self.subTest(text=text), self.assertRaises(po.Deny):
                po.plan(po.tokenize(text), pol, NOON)

    def test_vm_only_snapshot_even_if_policy_says_more(self):
        pol = json.loads(json.dumps(POL))
        pol["targets"]["100"]["kind"] = "ct"  # a wrong policy entry
        pol["targets"]["100"]["apt_upgrade"] = True
        p = po.plan(po.tokenize("apt-upgrade 100"), pol, NOON)  # ct per policy: pct exec
        self.assertEqual(p["commands"][0][:3], ["pct", "exec", "100"])  # pct fails on a VM
        self.assertEqual(plan("snapshot 100 before-update")["commands"][0][:2], ["qm", "snapshot"])


class Allowed(unittest.TestCase):
    def test_exact_argv(self):
        cases = {
            "status 104 cezar.service":
                [["pct", "exec", "104", "--", "systemctl", "status", "--no-pager", "--lines=0",
                  "--", "cezar.service"]],
            "status pve claude-gate.service":
                [["systemctl", "status", "--no-pager", "--lines=0", "--", "claude-gate.service"]],
            "logs 104 cezar.service --since 2h --lines 50":
                [["pct", "exec", "104", "--", "journalctl", "--no-pager", "-o", "short-iso", "-n",
                  "50", "--since", "-2h", "-u", "cezar.service"]],
            "logs pve update-report.service --since 30m":
                [["journalctl", "--no-pager", "-o", "short-iso", "-n", "100", "--since", "-30min",
                  "-u", "update-report.service"]],
            "run-unit 104 cezar-repo-sync.service":
                [["pct", "exec", "104", "--", "systemctl", "start", "--",
                  "cezar-repo-sync.service"]],
            "run-unit pve update-report.service":
                [["systemctl", "start", "--", "update-report.service"]],
            "restart 104 caddy.service":
                [["pct", "exec", "104", "--", "systemctl", "restart", "--", "caddy.service"]],
            "snapshot 104 before-npm":
                [["pct", "snapshot", "104", "pveop-before-npm", "--description",
                  "pve-op 2026-11-09 12:00"]],
            "snapshot 101 x": [["pct", "snapshot", "101", "pveop-x", "--description",
                                "pve-op 2026-11-09 12:00"]],
        }
        for text, cmds in cases.items():
            with self.subTest(text=text):
                self.assertEqual(plan(text)["commands"], cmds)

    def test_apt_upgrade_no_dist_upgrade(self):
        cmds = plan("apt-upgrade 104")["commands"]
        self.assertEqual([c[-1] for c in cmds], ["update", "upgrade"])
        self.assertNotIn("dist-upgrade", sum(cmds, []))

    def test_precondition_attached(self):
        self.assertEqual(plan("restart 104 cezar.service")["precondition"], "cezar-idle")
        self.assertIsNone(plan("restart 104 caddy.service")["precondition"])

    def test_policy_unit_lists_are_valid(self):
        for name, t in POL["targets"].items():
            for k in ("read_units", "run_units", "restart_units"):
                for u in t.get(k, []):
                    self.assertTrue(po.UNIT.fullmatch(u), f"{name}:{u}")
            for u in t.get("run_units", []) + t.get("restart_units", []):
                self.assertFalse(po.PROTECTED_UNIT.fullmatch(u), f"policy lists protected {u}")


SAFE_ARG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@:=-]*|--|-[nouqy]|--[a-z-]+(=[0-9])?|-[0-9]+(min|h|d)"
                      r"|pve-op \d{4}-\d\d-\d\d \d\d:\d\d")


class Fuzz(unittest.TestCase):
    """Random requests: whatever passes must stay inside the policy."""

    def test_random(self):
        rng = random.Random(82)
        words = ["status", "logs", "run-unit", "restart", "snapshot", "apt-upgrade", "help",
                 "recent", "destroy", "pve", "100", "101", "102", "103", "104", "105",
                 "--since", "--lines", "2h", "30m", "1d", "50", "999", "x", "pveop-x", "..",
                 "/etc", ";", "$(id)", "|", "&&", "`id`", "-f", "--help", "*", "\n", "\t", "'",
                 "a..b", "ssh.service", "sshd.service"]
        for t in POL["targets"].values():
            for k in ("read_units", "run_units", "restart_units"):
                words += t.get(k, [])
        passed = 0
        for _ in range(30000):
            toks = [rng.choice(words) for _ in range(rng.randint(0, 6))]
            sep = rng.choice([" ", " ", " ", "  ", "\t", ";"])
            text = sep.join(toks)
            if rng.random() < 0.05 and text:
                i = rng.randrange(len(text))
                text = text[:i] + chr(rng.randrange(0, 0x500)) + text[i:]
            for when in (NOON, NIGHT, BACKUP):
                try:
                    p = plan(text, when)
                except (po.Usage, po.Deny):
                    continue
                passed += 1
                self.check(p, text, when)
        self.assertGreater(passed, 100)  # the fuzz must reach the allowed paths too

    def check(self, p, text, when):
        self.assertFalse(po.in_window(when, po.BACKUP_WINDOW) and p["commands"], text)
        for c in p["commands"]:
            self.assertIn(c[0], {"systemctl", "journalctl", "pct", "qm"}, text)
            for a in c:
                self.assertTrue(SAFE_ARG.fullmatch(a), f"{text!r} -> {a!r}")
                self.assertNotIn("..", a)
            if c[0] in ("pct", "qm"):
                self.assertIn(c[1], ("exec", "snapshot"))
                self.assertIn(c[2], POL["targets"])
            units = [a for a in c if po.UNIT.fullmatch(a)]
            t = POL["targets"]["pve" if c[0] != "pct" else c[2]]
            if p["op"] in ("run-unit", "restart"):
                key = "run_units" if p["op"] == "run-unit" else "restart_units"
                self.assertEqual(len(units), 1)
                self.assertIn(units[0], t[key], text)
                self.assertFalse(p["target"] in po.NIGHT_ONLY_TARGETS
                                 and not po.in_window(when, po.NIGHT), text)


class Main(unittest.TestCase):
    """main(): modes, kill switch, limit, lock, caller, preconditions, log."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.patches = [mock.patch.object(po, k, os.path.join(d, v)) for k, v in {
            "POLICY_FILE": "policy.toml", "MODE_FILE": "mode", "DISABLED_FILE": "disabled",
            "LOG_FILE": "log.jsonl", "STATE_FILE": "state/state.json", "LOCK_FILE": "lock",
            "SUMMARY_FILE": "state/summary.json"}.items()]
        for p in self.patches:
            p.start()
        with open(os.path.join(HERE, "policy.toml")) as src, open(po.POLICY_FILE, "w") as dst:
            dst.write(src.read())
        self.calls = []
        self.run_patch = mock.patch.object(po, "run", side_effect=self.fake_run)
        self.run_patch.start()
        self.runs_json = "[]"

    def tearDown(self):
        self.run_patch.stop()
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def fake_run(self, argv, timeout, capture=False):
        self.calls.append(argv)
        out = self.runs_json if "curl" in argv else ""
        return mock.Mock(returncode=0, stdout=out)

    def main(self, *args, env=None, now=NOON):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env or {}, clear=False), \
                redirect_stdout(out), redirect_stderr(err):
            rc = po.main(list(args), now=now)
        return rc, out.getvalue(), err.getvalue()

    def log(self):
        with open(po.LOG_FILE) as f:
            return [json.loads(x) for x in f]

    def set_mode(self, m):
        with open(po.MODE_FILE, "w") as f:
            f.write(m + "\n")

    def test_shadow_is_default_and_runs_nothing(self):
        rc, out, _ = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 0)
        self.assertIn("shadow: would run: pct exec 104 -- systemctl restart -- caddy.service", out)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.log()[-1]["decision"], "shadow")

    def test_reads_execute_in_shadow(self):
        rc, _, _ = self.main("status", "104", "cezar.service")
        self.assertEqual(rc, 0)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.log()[-1]["mode"], "read")

    def test_enforce_runs(self):
        self.set_mode("enforce")
        rc, _, _ = self.main("apt-upgrade", "104")
        self.assertEqual(rc, 0)
        self.assertEqual([c[-1] for c in self.calls], ["update", "upgrade"])
        self.assertEqual(self.log()[-1]["decision"], "executed")

    def test_unknown_mode_means_shadow(self):
        self.set_mode("ENFORCE")
        self.main("restart", "104", "caddy.service")
        self.assertEqual(self.calls, [])

    def test_disabled_refuses_all(self):
        open(po.DISABLED_FILE, "w").close()
        for args in (("help",), ("status", "104", "cezar.service")):
            rc, _, _ = self.main(*args)
            self.assertEqual(rc, 3)
        self.assertEqual(self.calls, [])

    def test_daily_limit(self):
        self.set_mode("enforce")
        limit = POL["limits"]["mutating_per_day"]
        for _ in range(limit):
            self.assertEqual(self.main("restart", "104", "caddy.service")[0], 0)
        rc, _, err = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 3)
        self.assertIn("daily limit", err)
        self.assertEqual(self.main("status", "104", "caddy.service")[0], 0)  # reads still work
        tomorrow = NOON + dt.timedelta(days=1)
        self.assertEqual(self.main("restart", "104", "caddy.service", now=tomorrow)[0], 0)

    def test_ssh_caller_and_command(self):
        env = {"SSH_CLIENT": "192.168.51.16 5000 22", "SSH_ORIGINAL_COMMAND": "status 104 cezar.service"}
        self.assertEqual(self.main("--ssh", env=env)[0], 0)
        env["SSH_CLIENT"] = "10.9.9.9 5000 22"
        self.assertEqual(self.main("--ssh", env=env)[0], 3)
        env = {"SSH_CLIENT": "192.168.51.15 5000 22", "SSH_ORIGINAL_COMMAND": "status 104 x; id"}
        self.assertEqual(self.main("--ssh", env=env)[0], 2)
        with mock.patch.dict(os.environ, {"SSH_CLIENT": "192.168.51.15 1 22"}):
            os.environ.pop("SSH_ORIGINAL_COMMAND", None)
            self.assertEqual(po.main(["--ssh"], now=NOON), 2)  # no command = no shell
        self.assertEqual(len(self.calls), 1)

    def test_lock_busy(self):
        self.set_mode("enforce")
        with open(po.LOCK_FILE, "w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            # flock is per open file description, so a second open in this process conflicts
            rc, _, err = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 3)
        self.assertIn("another pve-op", err)

    def test_precondition_blocks_restart_with_active_run(self):
        self.set_mode("enforce")
        self.runs_json = json.dumps([{"status": "running"}, {"status": "done"}])
        rc, _, err = self.main("restart", "104", "cezar.service")
        self.assertEqual(rc, 4)
        self.assertIn("1 active", err)
        self.assertFalse(any("restart" in c for c in self.calls))
        self.runs_json = json.dumps([{"status": "done"}])
        self.assertEqual(self.main("restart", "104", "cezar.service")[0], 0)
        self.assertTrue(any("restart" in c for c in self.calls))

    def test_precondition_api_garbage(self):
        self.runs_json = "<html>"
        self.assertEqual(self.main("restart", "104", "cezar.service")[0], 4)

    def test_broken_policy_refuses(self):
        with open(po.POLICY_FILE, "w") as f:
            f.write("[[[")
        self.assertEqual(self.main("status", "104", "cezar.service")[0], 3)

    def test_summary_for_homepage(self):
        self.main("restart", "104", "caddy.service")
        self.main("status", "104", "x; id")
        with open(po.SUMMARY_FILE) as f:
            s = json.load(f)
        self.assertEqual((s["mode"], s["count_today"], s["limit"]), ("shadow", 1, 20))
        self.assertEqual([r["decision"] for r in s["recent"]], ["shadow", "denied"])
        self.assertEqual(os.stat(po.SUMMARY_FILE).st_mode & 0o777, 0o644)
        self.assertNotIn("commands", s["recent"][0])

    def test_recent(self):
        self.main("restart", "104", "caddy.service")
        rc, out, _ = self.main("recent", "5")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.splitlines()[-1])["op"], "restart")


if __name__ == "__main__":
    unittest.main()
