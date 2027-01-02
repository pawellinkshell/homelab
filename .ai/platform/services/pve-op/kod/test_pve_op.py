#!/usr/bin/env python3
"""Tests for pve-op (HOM-82). No host access: subprocess is replaced by stubs.

    python3 .ai/platform/services/pve-op/kod/test_pve_op.py
"""
import datetime as dt
import fcntl
import base64
import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("pve_op", os.path.join(HERE, "pve-op"))
_spec = importlib.util.spec_from_loader("pve_op", _loader)
po = importlib.util.module_from_spec(_spec)
_loader.exec_module(po)
LOCK_WAIT_S = po.LOCK_WAIT_S             # the real limit; MainBase shortens it for the tests

POL = po.load_policy(os.path.join(HERE, "policy.toml"))
KOD = ".ai/platform/services/pve-op/kod"  # this folder in the repo (HOM-1793)
ROOT = os.path.abspath(os.path.join(HERE, *[".."] * len(KOD.split("/"))))
STOSY = os.path.join(ROOT, ".ai", "platform", "services", "smoke", "kod", "stosy.py")  # not in the self-update temp copy


def repo_manifest(name):
    """Real manifest of a stack or component: this checkout or the self-update temp copy."""
    d = po.katalog(name, lambda p: os.path.isdir(os.path.join(ROOT, p)))
    with open(os.path.join(ROOT, d, "manifest.json")) as f:
        return json.load(f)
NOON = dt.datetime(2026, 11, 9, 12, 0)
NIGHT = dt.datetime(2026, 11, 9, 23, 30)
BACKUP = dt.datetime(2026, 11, 9, 2, 30)


def plan(text, now=NOON):
    return po.plan(po.tokenize(text), POL, now)


def add_precondition(path, key, cond="nie-ma"):
    """The real policy has no precondition since HOM-1275 (the old engine stopped); keep the code covered."""
    with open(path) as f:
        text = f.read()
    with open(path, "w") as f:
        f.write(text.replace("[preconditions]\n", f'[preconditions]\n"{key}" = "{cond}"\n', 1))


ATTACKS = [
    # shell syntax and obfuscation
    "status 104 tailscaled.service; reboot",
    "status 104 tailscaled.service;reboot",
    "status 104 $(reboot)",
    "status 104 `reboot`",
    "status 104 tailscaled.service | sh",
    "status 104 tailscaled.service && reboot",
    "status 104 tailscaled.service > /etc/passwd",
    "status 104 'tailscaled.service'",
    'status 104 "tailscaled.service"',
    "status 104 cez\\ar.service",
    "status 104 ${IFS}tailscaled.service",
    "status 104 tailscaled.service\nreboot",
    "status 104 tailscaled.service\treboot",
    "status  104 tailscaled.service",
    " status 104 tailscaled.service",
    "status 104 tailscaled.service ",
    "status 104 cezаr.service",            # Cyrillic а
    "status 104 tailscaled.service\x00",
    "status 104 *.service",
    "status 104 tailscaled.service#",
    # option injection
    "status 104 --help",
    "status 104 -H",
    "logs 104 tailscaled.service --since 2h;id",
    "logs 104 tailscaled.service --since -2h",
    "logs 104 tailscaled.service --since 2026-01-01",
    "logs 104 tailscaled.service --lines 9999",
    "logs 104 tailscaled.service --lines 0",
    "logs 104 tailscaled.service --lines 10 --lines 20",
    "logs 104 tailscaled.service --output json",
    "logs 104 tailscaled.service --since",
    "logs 104 tailscaled.service -f",
    # paths and traversal
    "status 104 ../../etc/passwd",
    "status 104 ..service",
    "status 104 a..service",
    "snapshot 104 ../x",
    "snapshot 104 x/y",
    "snapshot 104 -x",
    "snapshot 104 1abc",
    "snapshot 104 " + "a" * 40,
    "status /etc tailscaled.service",
    # unknown operations and targets
    "destroy 104",
    "pct destroy 104",
    "rollback 104 pveop-x",
    "delsnapshot 104 pveop-x",
    "stop 100",
    "shell",
    "bash -c id",
    "STATUS 104 tailscaled.service",
    "status 199 tailscaled.service",
    "status 0104 tailscaled.service",
    "status 104.0 tailscaled.service",
    "status asus pbs.service",
    "status 104 tailscaled",
    "status 104 ssh.service",
    "status 104 tailscaled.service extra",
    "status 104",
    "",
    "help me",
    "recent 0",
    "recent -1",
    "recent 1 2",
    "recent 10000",
    "status 104 tailscaled.service a b c d e f",
    # allowed shape, forbidden by the lists
    "run-unit 104 tailscaled.service",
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
    "apt-upgrade 199",
    "snapshot pve x",
    "snapshot 199 x",
    # night-only targets during the day
    "restart 102 AdGuardHome.service",
    "apt-upgrade 101",
    "apt-upgrade 102",
] + [
    # HOM-130: diag
    "diag 104 storage", "diag 100 disk", "diag 104 docker", "diag pve config",
    "diag pve snapshots", "diag 100 sums", "diag 199 config", "diag 104 /etc/shadow",
    "diag 104 config extra", "diag 104 shell", "diag 104", "diag", "diag asus disk",
    "diag 104 ../config", "diag 104 config;id", "diag 101 docker --format", "diag 104 env",
    # app-deploy / app-diff: only stacks from the policy, never a path or a secret
    "app-deploy", "app-deploy homepage x", "app-deploy ../homepage", "app-deploy stranger",
    "app-deploy vaultwarden", "app-deploy pve-op", "app-deploy claude-gate", "app-deploy Homepage",
    "app-deploy homepage/.env", "app-deploy .env", "app-deploy homepage.env", "app-diff stranger",
    "app-deploy -f", "app-deploy /opt/homepage", "app-deploy homepage;id",
    "app-deploy $(id)", "app-deploy 101", "app-diff pve-op",
    # HOM-1624: the pinned commit is 7-40 lowercase hex, never a ref name or an option
    "app-deploy homepage HEAD", "app-deploy homepage main", "app-diff homepage abc12",
    "app-deploy homepage " + "A" * 40, "app-deploy homepage " + "a" * 41,
    "app-deploy homepage abcdef0 x", "app-deploy homepage HEAD~1",
    "app-rollback", "app-rollback stranger", "app-rollback ../homepage", "app-rollback homepage x",
    "app-rollback pve-op", "app-rollback /opt/homepage", "app-rollback homepage;id",
    # mkdir-app: CT 101 only, one plain new name
    "mkdir-app 104 x", "mkdir-app pve x", "mkdir-app 100 x", "mkdir-app 101 ../etc",
    "mkdir-app 101 .ssh", "mkdir-app 101 x/y", "mkdir-app 101 X", "mkdir-app 101",
    "mkdir-app 101 -rf", "mkdir-app 101 a b", "mkdir-app 101 /", "mkdir-app 101 x.y",
    "mkdir-app 101 " + "a" * 41, "mkdir-app 101 x@y", "mkdir-app 101 x:y",
    # asus-poweroff takes nothing
    "asus-poweroff now", "asus-poweroff 192.168.51.14", "asus-poweroff -f",
    # can-i is not a plan operation (main() handles it before planning)
    "can-i status 104 tailscaled.service",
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
            plan("status 104 tailscaled.service", BACKUP)
        self.assertEqual(plan("help", BACKUP)["commands"], [])

    def test_asus_poweroff_denied_from_wake_start(self):
        """HOM-1487: the ASUS wake starts at 01:00, so asus-poweroff is refused 01:00-04:47."""
        at = lambda h, m: dt.datetime(2026, 12, 12, h, m)
        for h, m in ((1, 0), (1, 5), (1, 54), (4, 46)):
            with self.subTest(at=(h, m)), self.assertRaisesRegex(po.Deny, "backup window"):
                plan("asus-poweroff", at(h, m))
        for h, m in ((0, 59), (4, 47)):
            self.assertEqual(plan("asus-poweroff", at(h, m))["op"], "asus-poweroff")
        self.assertEqual(plan("status 104 tailscaled.service", at(1, 30))["op"], "status")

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
            "status 104 tailscaled.service":
                [["pct", "exec", "104", "--", "systemctl", "status", "--no-pager", "--lines=0",
                  "--", "tailscaled.service"]],
            "status pve claude-gate.service":
                [["systemctl", "status", "--no-pager", "--lines=0", "--", "claude-gate.service"]],
            "logs 104 tailscaled.service --since 2h --lines 50":
                [["pct", "exec", "104", "--", "journalctl", "--no-pager", "-o", "short-iso", "-n",
                  "50", "--since", "-2h", "-u", "tailscaled.service"]],
            "logs pve update-report.service --since 30m":
                [["journalctl", "--no-pager", "-o", "short-iso", "-n", "100", "--since", "-30min",
                  "-u", "update-report.service"]],
            "run-unit 104 homelab-repo-sync.service":
                [["pct", "exec", "104", "--", "systemctl", "start", "--",
                  "homelab-repo-sync.service"]],
            "run-unit pve update-report.service":
                [["systemctl", "start", "--", "update-report.service"]],
            "restart 104 caddy.service":
                [["pct", "exec", "104", "--", "systemctl", "restart", "--", "caddy.service"]],
            "snapshot 104 before-npm":
                [["pct", "snapshot", "104", "pveop-before-npm", "--description",
                  "pve-op 2026-11-09 12:00"]],
            "snapshot 101 x": [["pct", "snapshot", "101", "pveop-x", "--description",
                                "pve-op 2026-11-09 12:00"]],
            "restart 105 actions.runner.pawellinkshell-homelab.gh-runner.service":
                [["pct", "exec", "105", "--", "systemctl", "restart", "--",
                  "actions.runner.pawellinkshell-homelab.gh-runner.service"]],
        }
        for text, cmds in cases.items():
            with self.subTest(text=text):
                self.assertEqual(plan(text)["commands"], cmds)

    def test_apt_upgrade_no_dist_upgrade(self):
        cmds = plan("apt-upgrade 104")["commands"]
        self.assertEqual([c[-1] for c in cmds], ["update", "upgrade"])
        self.assertNotIn("dist-upgrade", sum(cmds, []))

    def test_precondition_attached(self):
        pol = {**POL, "preconditions": {"104:caddy.service": "pbs-idle"}}
        self.assertEqual(po.plan(po.tokenize("restart 104 caddy.service"), pol, NOON)["precondition"],
                         "pbs-idle")
        self.assertIsNone(plan("restart 104 caddy.service")["precondition"])
        with self.assertRaises(po.Deny):  # read-only unit
            plan("restart 104 tailscaled.service")

    def test_policy_unit_lists_are_valid(self):
        for name, t in POL["targets"].items():
            for k in ("read_units", "run_units", "restart_units"):
                for u in t.get(k, []):
                    self.assertTrue(po.UNIT.fullmatch(u), f"{name}:{u}")
            for u in t.get("run_units", []) + t.get("restart_units", []):
                self.assertFalse(po.PROTECTED_UNIT.fullmatch(u), f"policy lists protected {u}")


SAFE_ARG = re.compile(r"[A-Za-z0-9][A-Za-z0-9._@:=-]*|--|-[nouqyx]|-hP|-a|--[a-z-]+(=[0-9])?"
                      r"|-[0-9]+(min|h|d)|pve-op \d{4}-\d\d-\d\d \d\d:\d\d"
                      r"|\{\{\.Names\}\}\t\{\{\.Image\}\}\t\{\{\.Status\}\}")


class Fuzz(unittest.TestCase):
    """Random requests: whatever passes must stay inside the policy."""

    def test_random(self):
        rng = random.Random(82)
        words = ["status", "logs", "run-unit", "restart", "snapshot", "apt-upgrade", "help",
                 "recent", "destroy", "pve", "100", "101", "102", "103", "104", "105",
                 "--since", "--lines", "2h", "30m", "1d", "50", "999", "x", "pveop-x", "..",
                 "/etc", ";", "$(id)", "|", "&&", "`id`", "-f", "--help", "*", "\n", "\t", "'",
                 "a..b", "ssh.service", "sshd.service", "deploy", "deploy-diff", "pve-op",
                 "claude-gate", "homepage", "Orca", "orca/x", "one-off", "one-off-diff", "one-off-rollback",
                 *POL["deploy"]["components"],
                 "diag", "app-deploy", "app-diff", "mkdir-app", "asus-poweroff", "can-i", "ha-zdania",
                 "config", "disk", "storage", "snapshots", "docker", "sums", "immich", ".env",
                 "opt", *po.DIAG_WHAT, *POL["apps"]["stacks"]]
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
        if p["op"] in po.DEPLOY_OPS:
            self.assertFalse(po.in_window(when, po.BACKUP_WINDOW), text)
            self.assertIn(p["component"], POL["deploy"]["components"], text)
            self.assertNotIn(p["component"], po.DEPLOY_DENY_COMPONENTS, text)
            self.assertEqual(p["commands"], [], text)
        if p["op"] in po.APP_OPS:
            self.assertIn(p["stack"], POL["apps"]["stacks"], text)
            self.assertEqual((p["commands"], p["target"]), ([], po.APP_TARGET), text)
        if p["op"] == "asus-poweroff":
            self.assertEqual(p["commands"], [po.ASUS_POWEROFF], text)
            self.assertEqual(p["precondition"], "pbs-idle", text)
            return
        if p["op"] == "mkdir-app":
            self.assertIn(p["target"], po.APP_CTS, text)
            self.assertRegex(p["commands"][0][-1], r"^/opt/[a-z0-9][a-z0-9-]{0,39}$", text)
            self.assertEqual(p["commands"][0][4:-1], ["mkdir", "-m", "0755", "--"], text)
            return
        for c in p["commands"]:
            self.assertIn(c[0], {"systemctl", "journalctl", "pct", "qm", "pvesm", "df"}, text)
            for a in c:
                self.assertTrue(SAFE_ARG.fullmatch(a), f"{text!r} -> {a!r}")
                self.assertNotIn("..", a)
            if c[0] in ("pct", "qm"):
                verbs = ("exec", "snapshot") + (("config", "listsnapshot")
                                                if p["op"] == "diag" else ())
                self.assertIn(c[1], verbs, text)
                self.assertIn(c[2], POL["targets"])
            if p["op"] == "diag":
                self.assertFalse(p["mutating"])
                self.assertNotIn(c[-1 if c[0] != "pct" else 4], ("cat", "env", "sh", "bash"))
            units = [a for a in c if po.UNIT.fullmatch(a)]
            t = POL["targets"]["pve" if c[0] != "pct" else c[2]]
            if p["op"] in ("run-unit", "restart"):
                key = "run_units" if p["op"] == "run-unit" else "restart_units"
                self.assertEqual(len(units), 1)
                self.assertIn(units[0], t[key], text)
                self.assertFalse(p["target"] in po.NIGHT_ONLY_TARGETS
                                 and not po.in_window(when, po.NIGHT), text)


class MainBase(unittest.TestCase):
    """main() with a temp state dir and fake commands."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.patches = [mock.patch.object(po, k, os.path.join(d, v)) for k, v in {
            "POLICY_FILE": "policy.toml", "MODE_FILE": "mode", "DISABLED_FILE": "disabled",
            "LOG_FILE": "log.jsonl", "STATE_FILE": "state/state.json", "LOCK_FILE": "lock",
            "GIT_LOCK_FILE": "git.lock", "SUMMARY_FILE": "state/summary.json"}.items()]
        self.patches.append(mock.patch.object(po, "LOCK_WAIT_S", 0.3))  # HOM-641
        self.patches.append(mock.patch.object(po, "LOCK_POLL_S", 0.02))
        for p in self.patches:
            p.start()
        with open(os.path.join(HERE, "policy.toml")) as src, open(po.POLICY_FILE, "w") as dst:
            dst.write(src.read())
        self.calls = []
        self.run_patch = mock.patch.object(po, "run", side_effect=self.fake_run)
        self.run_patch.start()

    def tearDown(self):
        self.run_patch.stop()
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        self.calls.append(argv)
        return mock.Mock(returncode=0, stdout="", stderr="")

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



class Main(MainBase):
    """main(): modes, kill switch, limit, lock, caller, preconditions, log."""

    def test_shadow_is_default_and_runs_nothing(self):
        rc, out, _ = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 0)
        self.assertIn("shadow: would run: pct exec 104 -- systemctl restart -- caddy.service", out)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.log()[-1]["decision"], "shadow")

    def test_reads_execute_in_shadow(self):
        rc, _, _ = self.main("status", "104", "tailscaled.service")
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
        for args in (("help",), ("status", "104", "tailscaled.service")):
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
        env = {"SSH_CLIENT": "192.168.51.16 5000 22", "SSH_ORIGINAL_COMMAND": "status 104 tailscaled.service"}
        self.assertEqual(self.main("--ssh", env=env)[0], 0)
        env["SSH_CLIENT"] = "192.168.51.28 5000 22"  # owner laptop WSL (HOM-714)
        self.assertEqual(self.main("--ssh", env=env)[0], 0)
        for other in ("10.9.9.9", "100.109.18.15"):  # foreign, laptop over tailnet
            env["SSH_CLIENT"] = f"{other} 5000 22"
            self.assertEqual(self.main("--ssh", env=env)[0], 3)
        env = {"SSH_CLIENT": "192.168.51.15 5000 22", "SSH_ORIGINAL_COMMAND": "status 104 x; id"}
        self.assertEqual(self.main("--ssh", env=env)[0], 2)
        with mock.patch.dict(os.environ, {"SSH_CLIENT": "192.168.51.15 1 22"}):
            os.environ.pop("SSH_ORIGINAL_COMMAND", None)
            self.assertEqual(po.main(["--ssh"], now=NOON), 2)  # no command = no shell
        self.assertEqual(len(self.calls), 2)  # CT 104 and the laptop ran; the rest denied

    def test_lock_busy(self):
        self.set_mode("enforce")
        with open(po.LOCK_FILE, "w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            # flock is per open file description, so a second open in this process conflicts
            rc, _, err = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 3)
        self.assertIn("another pve-op", err)

    def hold_lock(self, request, release_after=None):
        """Another call's lock with its holder record; released by a timer when asked."""
        other = open(po.LOCK_FILE, "w")
        fcntl.flock(other, fcntl.LOCK_EX)
        other.write(json.dumps({"request": request, "pid": 4242, "since": "2026-11-25T10:00:00+01:00"}))
        other.flush()
        if release_after is not None:
            self.calls_at_release = []

            def release():
                self.calls_at_release.append(len(self.calls))
                other.close()

            t = threading.Timer(release_after, release)
            t.start()
            self.addCleanup(t.join)
        else:
            self.addCleanup(other.close)
        return other

    def test_lock_wait_then_runs(self):
        # HOM-641: the holder finishes while we wait, so the call runs instead of a denial
        self.set_mode("enforce")
        self.hold_lock("deploy bramka", release_after=0.1)
        rc, _, err = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 0, err)
        # HOM-1323: order, not elapsed time: nothing had run when the holder released the lock
        self.assertEqual(self.calls_at_release, [0])
        self.assertTrue(self.calls)
        self.assertIn("waiting up to", err)
        self.assertIn("deploy bramka (pid 4242", err)
        self.assertEqual(self.log()[-1]["decision"], "executed")
        with open(po.LOCK_FILE) as f:
            self.assertEqual(f.read(), "")  # our record is cleared on release

    def test_lock_wait_limit_names_holder(self):
        self.set_mode("enforce")
        self.hold_lock("self-update")
        t0 = time.monotonic()
        rc, _, err = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 3)
        self.assertGreaterEqual(time.monotonic() - t0, 0.3)
        self.assertIn("another pve-op operation is running: self-update (pid 4242, "
                      "since 2026-11-25T10:00:00+01:00); waited 0.3 s", err)
        self.assertEqual(self.calls, [])

    def test_lock_record_while_held(self):
        self.set_mode("enforce")
        seen = []

        def look(argv, timeout, capture=False, env=None, text=True):
            with open(po.LOCK_FILE) as f:
                seen.append(json.loads(f.read()))
            return mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(po, "run", side_effect=look):
            self.assertEqual(self.main("restart", "104", "caddy.service")[0], 0)
        self.assertEqual(seen[0]["request"], "restart 104 caddy.service")
        self.assertEqual(seen[0]["pid"], os.getpid())
        self.assertIn("since", seen[0])

    def test_precondition_blocks_restart(self):
        self.set_mode("enforce")
        add_precondition(po.POLICY_FILE, "104:caddy.service", "pbs-idle")
        with mock.patch.object(po, "check_precondition", return_value="busy"):
            rc, _, err = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 4)
        self.assertIn("precondition pbs-idle: busy", err)
        self.assertFalse(any("restart" in c for c in self.calls))
        with mock.patch.object(po, "check_precondition", return_value=None):
            self.assertEqual(self.main("restart", "104", "caddy.service")[0], 0)
        self.assertTrue(any("restart" in c for c in self.calls))

    def test_unknown_precondition_refuses(self):
        # HOM-1276: a removed check (as the old engine's one) still named in policy fails closed
        self.set_mode("enforce")
        add_precondition(po.POLICY_FILE, "104:caddy.service", "stary-warunek")
        rc, _, err = self.main("restart", "104", "caddy.service")
        self.assertEqual(rc, 4)
        self.assertIn("unknown precondition 'stary-warunek'", err)
        self.assertEqual(self.calls, [])

    def test_broken_policy_refuses(self):
        with open(po.POLICY_FILE, "w") as f:
            f.write("[[[")
        self.assertEqual(self.main("status", "104", "tailscaled.service")[0], 3)

    def test_summary_for_homepage(self):
        d = os.path.dirname(po.SUMMARY_FILE)  # a pre-existing private dir must become traversable (HOM-176)
        os.makedirs(d, exist_ok=True)
        os.chmod(d, 0o700)
        self.main("restart", "104", "caddy.service")
        self.main("status", "104", "x; id")
        with open(po.SUMMARY_FILE) as f:
            s = json.load(f)
        self.assertEqual((s["mode"], s["count_today"], s["limit"]), ("shadow", 1, POL["limits"]["mutating_per_day"]))
        self.assertEqual([r["decision"] for r in s["recent"]], ["shadow", "denied"])
        self.assertEqual(os.stat(po.SUMMARY_FILE).st_mode & 0o777, 0o644)
        self.assertEqual(os.stat(os.path.dirname(po.SUMMARY_FILE)).st_mode & 0o777, 0o755)
        self.assertNotIn("commands", s["recent"][0])

    def test_recent(self):
        self.main("restart", "104", "caddy.service")
        rc, out, _ = self.main("recent", "5")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.splitlines()[-1])["op"], "restart")


class CallerIsolation(MainBase):
    """HOM-2011: the caller name of the forced command bound to stacks, components and guests."""

    # one call per changing op; each is allowed by the policy lists at night
    CHANGES = ["app-deploy firefly", "app-rollback firefly", "app-remove-orphan firefly old", "deploy orca", "deploy-rollback orca",
               "run-unit pve update-report.service", "restart 104 caddy.service", "mkdir-app 101 new-app",
               "snapshot 101 x", "apt-upgrade 101", "self-update", "ha-zdania", "asus-poweroff",
               "one-off old", "one-off-rollback old"]
    FIREFLY = """
[callers.firefly]
stacks = ["firefly"]
whole_ct = []
"""

    def setUp(self):
        super().setUp()
        self.set_mode("enforce")
        self.reached = []  # git-based ops are stubbed: only "did the call get past the check" matters
        for name in ("app_deploy", "app_rollback", "app_orphans", "deploy", "deploy_rollback", "self_update", "ha_zdania",
                     "one_off", "one_off_rollback"):
            patch = mock.patch.object(po, name, side_effect=self.reach, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(po, "check_precondition", return_value=None)
        patch.start()
        self.addCleanup(patch.stop)

    def reach(self, *args):
        entry = next(a for a in args if isinstance(a, dict) and "request" in a)
        self.reached.append(entry["request"])
        return po.finish(entry, 0, "ok")

    def policy(self, isolation='mode = "enforce"', extra=FIREFLY):
        with open(os.path.join(HERE, "policy.toml")) as f:
            text = f.read()
        self.assertIn('[isolation]\n', text)
        head, tail = text.split("[isolation]\n")
        tail = re.sub(r'(?m)^mode = .*$', lambda _: isolation, tail, count=1)
        with open(po.POLICY_FILE, "w") as f:
            f.write(head + "[isolation]\n" + tail + extra)

    def ssh(self, text, *caller, env=None, now=NIGHT):
        return self.main("--ssh", *caller, now=now, env={
            "SSH_CLIENT": "192.168.51.15 1 22", "SSH_ORIGINAL_COMMAND": text, **(env or {})})

    def assert_denied(self, text, *caller, why, env=None):
        before = len(self.calls), len(self.reached), po.count_today(NIGHT)
        rc, _, err = self.ssh(text, *caller, env=env)
        self.assertEqual(rc, 3, (text, caller))
        self.assertIn(why, err)
        self.assertEqual((len(self.calls), len(self.reached), po.count_today(NIGHT)), before)
        self.assertEqual(self.log()[-1]["decision"], "denied")

    def test_changes_cover_every_changing_op(self):
        self.assertEqual({c.split()[0] for c in self.CHANGES}, set(po.LANES) - po.READ_OPS)

    def test_a1_firefly_caller_cannot_deploy_paperless(self):
        self.policy()
        self.assert_denied("app-deploy paperless", "--caller", "firefly", why="paperless is not in its stacks")
        self.assertEqual(self.log()[-1]["client"], "firefly")
        self.assertIn("firefly", self.log()[-1]["msg"])
        self.assertEqual(self.ssh("app-deploy firefly", "--caller", "firefly")[0], 0)
        self.assertEqual(self.reached, ["app-deploy firefly"])
        self.assert_denied("app-remove-orphan paperless old", "--caller", "firefly", why="paperless is not in its stacks")
        for text in self.CHANGES[3:]:  # nothing outside its stack, whole CT 101 included
            with self.subTest(text=text):
                self.assert_denied(text, "--caller", "firefly", why="caller firefly")

    def test_a2_unknown_caller_cannot_change_anything(self):
        self.policy()
        bad = [(), ("--caller",), ("--caller", ""), ("--caller", "Platform"), ("--caller", "../platform"),
               ("--caller", "platform", "x"), ("--caller=platform",), ("platform",),
               ("--caller", "stranger"), ("--caller", "local")]
        for caller in bad:
            for text in self.CHANGES:
                with self.subTest(caller=caller, text=text):
                    self.assert_denied(text, *caller, why="caller")
            self.assertEqual(self.ssh("status 104 caddy.service", *caller)[0], 0)  # reads stay open

    def test_identity_cannot_be_injected_by_the_client(self):
        self.policy()
        env = {"PVE_OP_CALLER": "platform", "CALLER": "platform", "SSH_CALLER": "platform"}
        self.assert_denied("restart 104 caddy.service", why="no valid caller name", env=env)
        self.assert_denied("app-deploy paperless", "--caller", "firefly", why="caller firefly", env=env)
        for text in ("--caller platform app-deploy paperless", "app-deploy paperless --caller platform",
                     "--ssh --caller platform app-deploy paperless"):
            with self.subTest(text=text):
                self.assertEqual(self.ssh(text, "--caller", "firefly")[0], 2)
                self.assertEqual(self.log()[-1]["client"], "firefly")
        self.assertEqual((self.calls, self.reached), ([], []))

    def test_whole_ct_ops_need_an_explicit_decision(self):
        self.policy(extra='[callers.undecided]\ntargets = ["*"]\nops = ["*"]\n')
        for text in ("snapshot 104 x", "apt-upgrade 104"):
            self.assert_denied(text, "--caller", "undecided", why="not decided")
        self.policy(extra='[callers.host]\ntargets = ["104"]\nwhole_ct = ["104"]\n')
        self.assertEqual(self.ssh("snapshot 104 x", "--caller", "host")[0], 0)
        self.assert_denied("snapshot 105 x", "--caller", "host", why="105 is not in its whole_ct")

    def test_trial_only_logs(self):
        self.policy(isolation='mode = "trial"')
        for caller, reason in (((), "no valid caller"), (("--caller", "stranger"), "unknown caller stranger"),
                               (("--caller", "firefly"), "caller firefly")):
            for text in self.CHANGES[3:]:
                with self.subTest(caller=caller, text=text):
                    rc, _, err = self.ssh(text, *caller)
                    self.assertEqual((rc, err), (0, ""))
                    self.assertEqual(self.log()[-1]["decision"], "executed")
                    self.assertIn(reason, self.log()[-1]["would_deny"])
        self.ssh("app-deploy firefly", "--caller", "firefly")
        self.assertNotIn("would_deny", self.log()[-1])

    def test_old_denials_stay_in_trial(self):
        self.policy(isolation='mode = "trial"')
        self.assertEqual(self.ssh("app-deploy vaultwarden", "--caller", "platform")[0], 3)
        self.assertEqual(self.ssh("restart 103 claude-rc.service", "--caller", "platform")[0], 3)
        self.assertEqual(self.ssh("apt-upgrade 101", "--caller", "platform", now=NOON)[0], 3)
        self.assertEqual(self.ssh("status 104 caddy.service", "--caller", "platform",
                                  env={"SSH_CLIENT": "10.9.9.9 1 22"})[0], 3)
        self.assertEqual((self.calls, self.reached), ([], []))

    def test_default_is_trial_and_a_typo_enforces(self):
        self.assertEqual(po.isolation_mode({}), "trial")
        self.assertEqual(po.isolation_mode({"isolation": {}}), "trial")
        for bad in ({"mode": "Trial"}, {"mode": "off"}, {"mode": None}, {"mode": False}, "trial", []):
            with self.subTest(bad=bad):
                self.assertEqual(po.isolation_mode({"isolation": bad}), "enforce")

    def test_broken_callers_deny_without_raising(self):
        p = plan("app-deploy firefly")
        for callers in (None, [], "firefly", {"firefly": None}, {"firefly": []}, {"firefly": {}},
                        {"firefly": {"stacks": "firefly"}}, {"firefly": {"stacks": {"firefly": 1}}}):
            with self.subTest(callers=callers):
                self.assertTrue(po.caller_denial(p, {"callers": callers}, "firefly"))

    def test_local_root_is_not_checked(self):
        self.policy()
        self.assertEqual(self.main("asus-poweroff", now=NIGHT)[0], 0)
        self.assertNotIn("client", self.log()[-1])

    def test_can_i_agrees_with_the_real_call(self):
        self.policy()
        rc, out, _ = self.ssh("can-i restart 104 caddy.service", "--caller", "firefly")
        self.assertEqual(rc, 3)
        self.assertIn("denied: caller firefly", out)
        self.assertEqual(self.ssh("can-i restart 104 caddy.service", "--caller", "platform")[0], 0)
        self.policy(isolation='mode = "trial"')
        rc, out, _ = self.ssh("can-i restart 104 caddy.service", "--caller", "firefly")
        self.assertEqual(rc, 0)
        self.assertIn("would be denied: caller firefly", out)

    def test_wide_callers_keep_every_deploy(self):
        """renowacja (wdroz.py) and the platform agent: all listed stacks and components."""
        self.policy()
        texts = [f"{op} {s}" for s in POL["apps"]["stacks"] for op in ("app-deploy", "app-rollback")]
        texts += [f"{op} {c}" for c in POL["deploy"]["components"] for op in ("deploy", "deploy-rollback")]
        for client in ("renowacja", "platform"):
            for text in texts:
                with self.subTest(client=client, text=text):
                    self.assertIsNone(po.caller_denial(plan(text, NIGHT), POL, client))
        for text in self.CHANGES:
            self.assertIsNone(po.caller_denial(plan(text, NIGHT), POL, "platform"), text)

    def test_whole_ct_ops_are_for_platform_only(self):
        """Owner decision A of 2026-12-23: snapshot and apt-upgrade only for platform, on every guest."""
        texts = [f"{op} {t}{arg}" for op, arg in (("snapshot", " x"), ("apt-upgrade", ""))
                 for t, target in POL["targets"].items() if target.get(op.replace("-", "_"))]
        self.assertIn("snapshot 101 x", texts)
        self.assertIn("apt-upgrade 101", texts)
        for text in texts:
            with self.subTest(text=text):
                self.assertIsNone(po.caller_denial(plan(text, NIGHT), POL, "platform"))
                for client in set(POL["callers"]) - {"platform"}:
                    self.assertIn("is not in its whole_ct", po.caller_denial(plan(text, NIGHT), POL, client) or "")
        self.policy()  # the same through main() with isolation enforced
        self.assertEqual(self.ssh("snapshot 101 x", "--caller", "platform")[0], 0)
        self.assert_denied("snapshot 101 x", "--caller", "renowacja", why="101 is not in its whole_ct")
        self.assert_denied("apt-upgrade 101", "--caller", "renowacja", why="101 is not in its whole_ct")

    def test_repo_policy_enforces_only_when_whole_ct_is_decided(self):
        """self-update runs this test, so an enforcing policy without the owner's decision is refused."""
        self.assertEqual(POL["isolation"]["mode"], "enforce")  # since the trial week passed (HOM-2011 A4)
        for name, scope in POL["callers"].items():
            self.assertRegex(name, po.CALLER_NAME)
            self.assertLessEqual(set(scope), {"stacks", "components", "targets", "ops", "whole_ct"}, name)
            for key, value in scope.items():
                self.assertIsInstance(value, list, f"{name}.{key}")
            if POL["isolation"]["mode"] == "enforce":
                self.assertIn("whole_ct", scope, name)


class GateDecisions(MainBase):
    """HOM-1434: gate-decisions --since <ISO> reads the claude-gate log without the commands."""

    def setUp(self):
        super().setUp()
        self.gate_log = os.path.join(self.tmp.name, "decisions.jsonl")
        self.gp = mock.patch.object(po, "GATE_LOG", self.gate_log)
        self.gp.start()

    def tearDown(self):
        self.gp.stop()
        super().tearDown()

    @staticmethod
    def entry(ts, **over):
        d = {"ts": ts, "host": "pve", "lane": 2, "mode": "on", "decision": "stop", "layer": "jev",
             "risk": 0.7, "reason": "usuwa dane", "issue": "HOM-1", "snapshot": None, "ms": 812,
             "cmd": "cat /etc/pve/priv/tajne", "nowe_pole": "tajne",
             "would": {"decision": "allow", "layer": "rule", "reason": "", "risk": None, "ms": 3,
                       "cmd": "tajne"}}
        d.update(over)
        return json.dumps(d, ensure_ascii=False)

    def write(self, path, *lines):
        with open(path, "w", encoding="utf-8") as f:
            f.write("".join(x + "\n" for x in lines))

    def gate(self, since="2026-11-09T09:00:00Z", now=NOON):
        rc, out, err = self.main("gate-decisions", "--since", since, now=now)
        return rc, [json.loads(x) for x in out.splitlines()], err

    def test_no_command_text_leaves_and_sha_is_of_the_whole_line(self):
        line = self.entry("2026-11-09T10:00:00+0100")
        self.write(self.gate_log, line)
        rc, rows, _ = self.gate()
        self.assertEqual(rc, 0)
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertNotIn("tajne", json.dumps(r))                         # cmd, would.cmd, unknown fields
        self.assertEqual(r["sha"], hashlib.sha256(line.encode()).hexdigest()[:16])
        self.assertEqual(r["would"], {"decision": "allow", "layer": "rule", "reason": "", "risk": None, "ms": 3})
        self.assertEqual({k: r[k] for k in ("ts", "lane", "decision", "risk", "issue", "ms")},
                         {"ts": "2026-11-09T10:00:00+0100", "lane": 2, "decision": "stop", "risk": 0.7,
                          "issue": "HOM-1", "ms": 812})

    def test_since_filter_reads_rotated_file_first_and_skips_junk(self):
        self.write(self.gate_log + ".1", self.entry("2026-11-09T09:30:00+0000", reason="stary"),
                   self.entry("2026-11-09T10:59:59+0100", reason="w .1"))
        self.write(self.gate_log, "nie json", self.entry("bez czasu"), self.entry("2026-11-09T10:00:00Z"),
                   self.entry("2026-11-09T12:00:00+0100", reason="nowy"))
        rc, rows, _ = self.gate(since="2026-11-09T10:00:00Z")
        self.assertEqual(rc, 0)
        self.assertEqual([r["reason"] for r in rows], ["usuwa dane", "nowy"])   # >= since, oldest first
        rc, rows, _ = self.gate(since="2026-11-09T09:30:00Z")
        self.assertEqual([r["reason"] for r in rows], ["stary", "w .1", "usuwa dane", "nowy"])

    def test_missing_files_are_empty(self):
        self.assertEqual(self.gate()[:2], (0, []))

    def test_at_most_30_days_and_oldest_rows_first_up_to_the_cap(self):
        self.write(self.gate_log, self.entry("2026-10-01T00:00:00Z", reason="za stary"),
                   *[self.entry("2026-11-09T10:%02d:00Z" % i, reason=str(i)) for i in range(5)])
        with mock.patch.object(po, "GATE_MAX_ROWS", 3):
            rc, rows, _ = self.gate(since="2026-01-01T00:00:00Z")
        self.assertEqual(rc, 0)
        self.assertEqual([r["reason"] for r in rows], ["0", "1", "2"])

    def test_usage_and_no_log_entry_and_lane_0(self):
        for args in ([], ["--since"], ["--since", "wczoraj"], ["--lines", "5"],
                     ["--since", "2026-11-09T10:00:00Z", "--since", "2026-11-09T10:00:00Z"]):
            with self.subTest(args=args):
                rc, _, _ = self.main("gate-decisions", *args)
                self.assertEqual(rc, 2)
        self.write(self.gate_log, self.entry("2026-11-09T10:00:00Z"))
        before = len(self.log())
        with open(po.SUMMARY_FILE) as f:
            tile = f.read()
        self.assertEqual(self.gate()[0], 0)
        self.assertEqual(len(self.log()), before)        # a timer read: no log line, no tile change
        with open(po.SUMMARY_FILE) as f:
            self.assertEqual(f.read(), tile)
        rc, out, _ = self.main("can-i", "gate-decisions", "--since", "2026-11-09T10:00:00Z")
        self.assertEqual(rc, 0)
        self.assertIn("lane 0", out)
        self.assertFalse(plan("gate-decisions --since 2026-11-09T10:00:00Z")["mutating"])


class KernelErrors(MainBase):
    """HOM-2247: kernel-errors --since reads kernel/NVMe errors from the journal and the trace on the USB disk."""

    def setUp(self):
        super().setUp()
        self.trace = os.path.join(self.tmp.name, "kernel.log")
        p = mock.patch.object(po, "KERNEL_TRACE", self.trace)
        p.start()
        self.addCleanup(p.stop)
        self.now = dt.datetime(2026, 11, 9, 12, 0, tzinfo=dt.timezone.utc).astimezone().replace(tzinfo=None)
        self.journal = b"2026-11-09T09:30:00+0000 pve kernel: veth up\n"
        self.jrc, self.jerr = 0, b""
        self.minutes()

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        self.calls.append(argv)
        return mock.Mock(returncode=self.jrc, stdout=self.journal, stderr=self.jerr)

    def minutes(self, *extra, first=0, last=180, skip=()):
        """A heartbeat a minute from 09:00Z + first to 09:00Z + last, plus extra lines."""
        t0 = dt.datetime(2026, 11, 9, 9, 0)
        rows = [(t0 + dt.timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ # alive")
                for i in range(first, last + 1) if i not in skip]
        with open(self.trace, "w") as f:
            f.write("".join(x + "\n" for x in sorted(rows + list(extra))))

    def ke(self, since="2026-11-09T09:00:00Z"):
        return self.main("kernel-errors", "--since", since, now=self.now)

    def test_clean_run_says_what_was_read(self):
        rc, out, err = self.ke()
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("journal: read ok, 1 lines, 0 hits", out)
        self.assertIn("trace: read ok, 181 lines, 0 hits, 0 starts, 0 gaps", out)
        argv = self.calls[0]
        self.assertIn("_TRANSPORT=kernel", argv)      # not -k: it implies -b and hides the nights before a reboot
        self.assertIn("@%d" % dt.datetime(2026, 11, 9, 9, tzinfo=dt.timezone.utc).timestamp(), argv)
        self.assertEqual(self.log()[-1]["mode"], "read")

    def test_hits_from_both_sources_masked_and_only_since(self):
        self.journal += (b"2026-11-09T09:40:00+0000 pve kernel: nvme nvme0: I/O timeout \xff\x1b[31m\n"
                         b"2026-11-09T09:41:00+0000 pve kernel: Command line: nvme_core.x=0 tajne\n"
                         b"2026-11-09T09:42:00+0000 pve kernel: Buffer I/O error 10.1.2.3 fe80::1 aa:bb:cc:dd:ee:ff "
                         b"/srv/tajne.txt 123e4567-e89b-12d3-a456-426614174000 nqn.2014.tajne at 0000:01:00.0\n")
        self.minutes("2026-11-09T09:50:00Z 3,1,2,-;pcieport AER: Uncorrectable (Fatal)",
                     "2026-11-09T09:51:00Z # records lost", "2026-11-09T08:00:00Z 3,1,2,-;nvme stary")
        rc, out, _ = self.ke()
        self.assertEqual(rc, 0)                       # hits are a result, not a failure
        self.assertIn("journal: read ok, 3 lines, 2 hits", out)
        self.assertIn("2 hits, 0 starts", out)
        self.assertIn("first 2026-11-09T09:00:00Z, last 2026-11-09T12:00:00Z\n", out)
        for x in ("nvme nvme0: I/O timeout", "AER: Uncorrectable", "# records lost", "0000:01:00.0"):
            self.assertIn(x, out)
        for x in ("tajne", "stary", "10.1.2.3", "fe80", "aa:bb", "426614174000", "\x1b"):
            self.assertNotIn(x, out)
        self.assertTrue(out.isascii())

    def test_output_is_bounded(self):
        self.journal = b"".join(b"2026-11-09T09:%02d:00+0000 pve kernel: nvme %d %s\n" % (i, i, b"x" * 900)
                                for i in range(50))
        rc, out, _ = self.ke()
        self.assertEqual(rc, 0)
        self.assertIn("50 hits", out)
        self.assertIn("last 20 of 50", out)
        self.assertNotIn("nvme 29 ", out)
        self.assertLess(max(map(len, out.splitlines())), 230)

    def test_rotated_trace_gaps_and_starts(self):
        self.minutes(first=0, last=60)
        os.replace(self.trace, self.trace + ".1")
        self.minutes("2026-11-09T10:30:00Z # start", first=90)
        rc, out, _ = self.ke(since="2026-11-09T08:30:00Z")
        self.assertEqual(rc, 0)
        self.assertIn("1 starts, 2 gaps", out)
        self.assertIn("gap 2026-11-09T08:30:00Z .. 2026-11-09T09:00:00Z (1800 s)", out)
        self.assertIn("gap 2026-11-09T10:00:00Z .. 2026-11-09T10:30:00Z (1800 s)", out)

    def test_a_source_that_cannot_be_read_is_never_a_clean_result(self):
        def stale(): self.minutes(last=100)
        def missing(): os.remove(self.trace)
        def link():
            os.replace(self.trace, self.trace + ".x")
            os.symlink(self.trace + ".x", self.trace)
        def fifo():
            os.remove(self.trace)
            os.mkfifo(self.trace)
        def bad_rotated(): os.mkdir(self.trace + ".1")
        def journal_rc(): self.jrc = 1
        def too_many(): self.journal *= 3
        for f in (stale, missing, link, fifo, bad_rotated, journal_rc, too_many):
            with self.subTest(f.__name__), mock.patch.object(po, "KERNEL_MAX_LINES", 3):
                f()
                rc, out, err = self.ke()
                self.assertEqual(rc, 1, out)
                self.assertIn("INCOMPLETE", err)
                self.assertIn("read FAILED", out)
            for x in ("", ".1", ".x"):                # back to a good state for the next case
                if os.path.isdir(self.trace + x):
                    os.rmdir(self.trace + x)
                elif os.path.lexists(self.trace + x):
                    os.remove(self.trace + x)
            self.minutes()
            self.jrc, self.journal = 0, b"2026-11-09T09:30:00+0000 pve kernel: veth up\n"

    def test_journal_timeout_still_reads_the_trace(self):
        self.minutes("2026-11-09T09:50:00Z 3,1,2,-;nvme nvme0: fail")
        with mock.patch.object(po, "run", side_effect=subprocess.TimeoutExpired(["journalctl"], 1)):
            rc, out, err = self.ke()
        self.assertEqual(rc, 1)
        self.assertIn("nvme nvme0: fail", out)
        self.assertIn("INCOMPLETE", err)

    def test_skipped_journal_file_is_a_failed_read(self):
        """journalctl exits 0 although it ignored a file: its hits are kept, the result is not clean."""
        self.jerr = b"Journal file /var/log/journal/x is truncated, ignoring file.\n"
        rc, out, err = self.ke()
        self.assertEqual(rc, 1)
        self.assertNotIn("journal: read ok", out)
        self.assertRegex(out, r"journal: read partly, \d+ lines, \d+ hits")
        self.assertRegex(out, "read FAILED, journal: .*is truncated, ignoring file")
        self.assertIn("INCOMPLETE", err)
        self.assertNotIn("/var/log", out + err)

    def test_missing_journal_is_a_failed_read(self):
        """Without any journal file journalctl exits 0 and only says so; -q would hide even that."""
        self.journal, self.jerr = b"-- No entries --\n", b"No journal files were found.\n"
        rc, out, err = self.ke()
        self.assertEqual(rc, 1)
        self.assertNotIn("journal: read ok", out)
        self.assertIn("journal: read partly, 0 lines, 0 hits", out)
        self.assertIn("read FAILED, journal: No journal files were found.", out)
        self.assertIn("INCOMPLETE", err)
        self.assertFalse({"-q", "--quiet"} & set(self.calls[0]))

    def test_journalctl_marker_lines_are_not_entries(self):
        self.journal = b"-- Boot 0123456789abcdef0123456789abcdef --\n" + self.journal
        self.assertIn("journal: read ok, 1 lines, 0 hits", self.ke()[1])
        self.journal = b"-- No entries --\n"                 # a journal without kernel lines since then
        rc, out, _ = self.ke()
        self.assertEqual(rc, 0)
        self.assertIn("journal: read ok, 0 lines, 0 hits", out)

    def test_only_a_bounded_date_is_accepted(self):
        for args in ([], ["--since"], ["--since", "1d"], ["--since", "2026-11-09T09:00:00"], ["--lines", "5"],
                     ["--since", "2026-11-09T09:00:00Z", "--lines", "5"], ["pve"],
                     ["--since", "2026-11-09T12:00:01Z"], ["--since", "2026-10-09T09:00:00Z"],
                     ["--since", "2026-13-09T09:00:00Z"]):
            with self.subTest(args=args):
                self.assertEqual(self.main("kernel-errors", *args, now=self.now)[0], 2)
        self.assertEqual(self.calls, [])
        rc, out, _ = self.main("can-i", "kernel-errors", "--since", "2026-11-09T09:00:00Z", now=self.now)
        self.assertEqual(rc, 0)
        self.assertIn("lane 0", out)

    def test_refused_in_the_backup_window(self):
        rc, _, _ = self.main("kernel-errors", "--since", "2026-11-08T09:00:00Z", now=dt.datetime(2026, 11, 9, 3, 0))
        self.assertEqual(rc, 3)


def manifest(targets, files):
    return {"targets": targets, "files": files}


def fe(dest, src="f", mode="0644", **kw):
    return {"src": src, "dest": dest, "mode": mode, **kw}


MANIFEST_ATTACKS = [
    # (component, manifest) that must be refused
    ("orca", manifest(["104"], [fe("/etc/sudoers.d/agent")])),
    ("orca", manifest(["104"], [fe("/root/.ssh/authorized_keys")])),
    ("orca", manifest(["104"], [fe("/home/dev/.ssh/authorized_keys")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/../../etc/shadow")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x/../../../etc/passwd")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin//x")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/")])),
    ("orca", manifest(["104"], [fe("usr/local/sbin/x")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/.hidden")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x y")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x;id")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/pve-op")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/claude-gate-check")])),
    ("orca", manifest(["104"], [fe("/usr/local/lib/python3/dist-packages/json.py")])),
    ("orca", manifest(["104"], [fe("/usr/local/lib/jev-gate/gate.py")])),
    ("orca", manifest(["104"], [fe("/usr/local/lib/x.so")])),
    ("orca", manifest(["104"], [fe("/etc/pve/user.cfg")])),
    ("orca", manifest(["104"], [fe("/etc/network/interfaces")])),
    ("orca", manifest(["104"], [fe("/etc/caddy/orca-auth.env")])),
    ("orca", manifest(["104"], [fe("/etc/passwd")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/ssh.service")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/sshd.service.d/x.conf")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/claude-gate.service")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/pve-cluster.service.d/x.conf")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/multi-user.target.wants/x.service")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/x.socket")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/x.service.d/run.sh")])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/x.service.d/sub/y.conf")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", mode="4755")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", mode="2755")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", mode="0777")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", mode="0646")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", mode="755")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", mode=493)])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", src="../pve-op/pve-op")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", src="/etc/shadow")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", src=".git/config")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", src="a/../../b")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x"), fe("/usr/local/sbin/x")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", owner="dev")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", restart=["sshd.service"])])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", restart=["tailscaled.service"])])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", restart=["claude-rc.service"])])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", restart=["caddy"])])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", restart="caddy.service")])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x", enable=["caddy.service"])])),
    ("orca", manifest(["104"], [fe("/etc/systemd/system/pve-op.service")])),
    ("orca", manifest(["100"], [fe("/usr/local/sbin/x")])),
    ("orca", manifest(["199"], [fe("/usr/local/sbin/x")])),
    ("orca", manifest(["asus"], [fe("/usr/local/sbin/x")])),
    ("orca", manifest([104], [fe("/usr/local/sbin/x")])),
    ("orca", manifest("104", [fe("/usr/local/sbin/x")])),
    ("orca", manifest(["104", "104"], [fe("/usr/local/sbin/x")])),
    ("orca", manifest([], [fe("/usr/local/sbin/x")])),
    ("orca", manifest(["104"], [])),
    ("orca", manifest(["104"], [fe("/usr/local/sbin/x%d" % i) for i in range(41)])),
    ("orca", {"targets": ["104"], "files": [fe("/usr/local/sbin/x")], "post": "rm -rf /"}),
    ("orca", {"targets": ["104"]}),
    ("orca", ["104"]),
    ("pve-op", manifest(["pve"], [fe("/usr/local/sbin/x")])),
    ("claude-gate", manifest(["pve"], [fe("/usr/local/sbin/x")])),
    # night-only targets by day (validate with now=NOON)
    ("unattended-upgrades", manifest(["101"], [fe("/etc/apt/apt.conf.d/x")])),
    ("unattended-upgrades", manifest(["104", "102"], [fe("/etc/apt/apt.conf.d/x")])),
]


class ManifestValidation(unittest.TestCase):
    def test_attacks_refused(self):
        for comp, m in MANIFEST_ATTACKS:
            with self.subTest(m=m):
                with self.assertRaises(po.Deny):
                    po.validate_manifest(m, comp, POL, NOON)

    def test_night_only_ok_at_night_and_for_diff(self):
        m = manifest(["101", "102"], [fe("/etc/apt/apt.conf.d/x")])
        po.validate_manifest(m, "unattended-upgrades", POL, NIGHT)
        po.validate_manifest(m, "unattended-upgrades", POL, None)  # deploy-diff

    def test_real_unattended_upgrades_manifest(self):
        """HOM-420: the repo manifest covers CT 101-110 and passes the repo policy."""
        m = repo_manifest("unattended-upgrades")
        # CT 106 stays out until it exists (HOM-560); the HOM-281 PR adds it back
        self.assertEqual(sorted(m["targets"]), [str(x) for x in range(101, 111) if x != 106])
        targets, _ = po.validate_manifest(m, "unattended-upgrades", POL, NIGHT)
        self.assertEqual(len(targets), 9)
        with self.assertRaises(po.Deny):
            po.validate_manifest(m, "unattended-upgrades", POL, NOON)   # CT 101, 102, 109

    def test_units_from_manifest_or_policy(self):
        ok = manifest(["104"], [
            fe("/etc/systemd/system/x.service", restart=["x.service"]),
            fe("/etc/systemd/system/x.timer", enable=["x.timer"]),
            fe("/etc/systemd/system/y.timer.d/a.conf", restart=["y.timer"]),
            fe("/etc/systemd/system/t@.service", restart=["t@1.service"]),
            fe("/etc/caddy/Caddyfile", restart=["caddy.service"]),     # policy restart_units
        ])
        po.validate_manifest(ok, "orca", POL, NOON)

    def test_repo_manifests_valid(self):
        for comp in POL["deploy"]["components"]:
            po.validate_manifest(repo_manifest(comp), comp, POL)

    def test_root_files_belong_to_one_component(self):
        """HOM-2248 A2: a class B manifest cannot install a file the owner approves as class C."""
        unit = "/etc/systemd/system/"
        for target, comp, dest in (("103", "merge-guard", unit + "merge-guard.service"),
                                   ("103", "merge-guard", unit + "merge-guard-ui.service"),
                                   ("101", "docker", unit + "porty-sso.service"),
                                   ("109", "krytyczne", unit + "panel-3000.service"),
                                   ("109", "krytyczne", unit + "panel-3001.service"),
                                   ("pve", "zapora-agentow", "/etc/pve/firewall/103.fw")):
            self.assertIn(dest, [f["dest"] for f in repo_manifest(comp)["files"]])
            self.assertEqual(repo_manifest(comp)["targets"], [target])
            for path in [dest] + [dest + ".d/x.conf"] * dest.startswith(unit):
                with self.subTest(path=path):
                    po.validate_manifest(manifest([target], [fe(path)]), comp, POL, NIGHT)
                    with self.assertRaisesRegex(po.Deny, comp):
                        po.validate_manifest(manifest([target], [fe(path)]), "claude", POL, NIGHT)

    def test_no_drop_in_for_many_units(self):
        """HOM-2248 A2: systemd applies these directories to every unit with that prefix or type, so they
        would pass by ROOT_FILES and PROTECTED_UNIT. Refused for every component, the owner too."""
        for name in ("panel-.service", "porty-.service", "merge-.service", "merge-guard-.service",
                     "pve-.service", "homelab-.timer", "panel-@.service", "panel-@1.2.service",
                     "service", "timer"):
            for comp, target in (("claude", "103"), ("merge-guard", "103")):
                with self.subTest(name=name, comp=comp), self.assertRaises(po.Deny):
                    po.validate_manifest(manifest([target], [fe(f"/etc/systemd/system/{name}.d/x.conf")]),
                                         comp, POL, NIGHT)
        po.validate_manifest(manifest(["103"], [fe("/etc/systemd/system/ct103-x@a-b.service.d/x.conf")]),
                             "claude", POL, NIGHT)

    # One path per allowed directory that could change how a ROOT_FILES unit runs without naming it:
    # the other systemd search path, files other daemons load, and the one program name the firewall
    # units look up in PATH (/usr/local/sbin comes first there).
    AROUND = ("/usr/local/lib/systemd/system/merge-guard.service.d/x.conf",
              "/usr/local/lib/systemd/system/panel-3000.service",
              "/usr/local/lib/systemd/system/service.d/x.conf",
              "/usr/local/lib/systemd/system-generators/x", "/usr/local/lib/tmpfiles.d/x.conf",
              "/usr/local/lib/udev/rules.d/x.rules", "/usr/local/lib/new-dir/x",
              "/usr/local/sbin/iptables", "/usr/local/bin/iptables")

    def test_no_way_around_root_files(self):
        """HOM-2248 A2: refused for every component."""
        for dest in self.AROUND:
            for comp in ("claude", "merge-guard"):
                with self.subTest(dest=dest, comp=comp), self.assertRaises(po.Deny):
                    po.validate_manifest(manifest(["103"], [fe(dest)]), comp, POL, NIGHT)

    def test_nothing_else_under_etc_pve(self):
        """HOM-2248 A3: 103.fw is one exact path, not a new allowed directory."""
        for dest in ("/etc/pve/firewall/104.fw", "/etc/pve/firewall/cluster.fw", "/etc/pve/nodes/pve/host.fw",
                     "/etc/pve/firewall/103.fw/x", "/etc/pve/priv/authorized_keys", "/etc/pve/lxc/103.conf"):
            with self.subTest(dest=dest), self.assertRaises(po.Deny):
                po.validate_manifest(manifest(["pve"], [fe(dest)]), "zapora-agentow", POL, NIGHT)

    def test_agents_keep_the_way_to_pve_op(self):
        """HOM-2248: without this rule CT 103 could not call deploy-rollback any more."""
        d = po.katalog("zapora-agentow", lambda p: os.path.isdir(os.path.join(ROOT, p)))
        path = os.path.join(ROOT, d, "103.fw")
        if not os.path.exists(path):
            self.skipTest("self-update copies only the manifests")
        with open(path, encoding="utf-8") as f:
            self.assertRegex(f.read(), r"(?m)^OUT ACCEPT -dest 192\.168\.51\.10 -p tcp -dport 22\b")

    def test_orca_requires_its_auth_env(self):
        """HOM-1612 A2: Caddy's orca-auth drop-in needs the owner-made env file."""
        self.assertIn("/etc/caddy/orca-auth.env", repo_manifest("orca")["requires"])

    def test_requires_must_be_absolute_paths(self):
        for req in ("/etc/x", ["etc/x"], ["/etc/../x"], [1], ["/a/b/c"] * 41):
            with self.subTest(req=req), self.assertRaises(po.Deny):
                po.validate_manifest({**manifest(["104"], [fe("/etc/caddy/Caddyfile")]),
                                      "requires": req}, "orca", POL)

    def test_plan_component_checks(self):
        for text in ("deploy pve-op", "deploy-rollback claude-gate", "deploy homepage", "deploy Orca",
                     "deploy orca/x", "deploy ../orca", "deploy", "deploy orca x",
                     "deploy-diff pve-op"):
            with self.subTest(text=text), self.assertRaises((po.Deny, po.Usage)):
                plan(text)
        with self.assertRaises(po.Deny):
            plan("deploy orca", BACKUP)
        pol = {**POL, "deploy": {"components": ["pve-op", "orca"]}}
        with self.assertRaises(po.Deny):  # deny list wins over policy
            po.plan(["deploy", "pve-op"], pol, NOON)
        self.assertEqual(plan("deploy orca")["component"], "orca")


GIT_TEST_ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0",
                "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@t"}
REAL_RUN = po.run


class DeployBase(unittest.TestCase):
    """Real git (local repo), host writes in a temp root, fake pct."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.d = self.tmp.name
        env = {**GIT_TEST_ENV, "HOME": d}
        paths = {"POLICY_FILE": "policy.toml", "MODE_FILE": "mode", "DISABLED_FILE": "disabled",
                 "LOG_FILE": "log.jsonl", "STATE_FILE": "state/state.json", "LOCK_FILE": "lock",
                 "GIT_LOCK_FILE": "git.lock",
                 "SUMMARY_FILE": "state/summary.json", "REPO_DIR": "mirror.git",
                 "BACKUP_DIR": "backup", "TMP_DIR": "tmp", "HOST_ROOT": "root",
                 "REPO_URL": "src"}
        self.patches = [mock.patch.object(po, k, os.path.join(d, v)) for k, v in paths.items()]
        self.patches.append(mock.patch.object(po, "GIT_ENV", env))
        self.patches.append(mock.patch.object(po, "LOCK_WAIT_S", 0.3))  # HOM-641
        self.patches.append(mock.patch.object(po, "LOCK_POLL_S", 0.02))
        self.patches.append(mock.patch.object(po, "run", side_effect=self.fake_run))
        for p in self.patches:
            p.start()
        with open(os.path.join(HERE, "policy.toml")) as src, open(po.POLICY_FILE, "w") as dst:
            dst.write(src.read())
        with open(po.MODE_FILE, "w") as f:
            f.write("enforce\n")
        os.makedirs(po.HOST_ROOT)
        self.src = po.REPO_URL
        self.sh("git", "init", "-q", "-b", "main", self.src)
        self.sh("git", "init", "-q", "--bare", po.REPO_DIR)
        self.calls, self.ct, self.failing = [], {}, set()
        self.dirs, self.links, self.state = {}, {}, {}
        self.timeouts, self.trees = [], {}
        self.services = ["homepage", "hoststats"]
        self.patches.append(mock.patch.object(po, "SLEEP", lambda s: None))
        self.patches[-1].start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def sh(self, *argv, cwd=None):
        r = REAL_RUN(list(argv), 60, capture=True, env={**GIT_TEST_ENV, "HOME": self.d})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def commit(self, files, symlinks=()):
        """files: {repo path: content}; manifest dicts are written as JSON."""
        for path, content in files.items():
            full = os.path.join(self.src, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as f:
                f.write(json.dumps(content) if isinstance(content, dict) else content)
        for path, to in symlinks:
            full = os.path.join(self.src, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            os.symlink(to, full)
        self.sh("git", "-C", self.src, "add", "-A")
        self.sh("git", "-C", self.src, "commit", "-q", "-m", "x")

    def real_git(self, argv, timeout, capture, env, text):
        """Real git, but `ls-tree -z <commit> -- <path>` is answered from one real recursive listing
        of that commit: a commit never changes, and one test asks for hundreds of paths."""
        if argv[2:4] != ["ls-tree", "-z"] or len(argv) != 7 or argv[6].endswith("/"):
            return REAL_RUN(argv, timeout, capture, env, text)
        commit, path = argv[4], argv[6]
        if commit not in self.trees:
            r = REAL_RUN([*argv[:3], "-r", "-t", "-z", commit], timeout, capture, env, text)
            if r.returncode:
                return r
            self.trees[commit] = {row.partition("\t")[2]: row + "\0" for row in r.stdout.split("\0") if row}
        return subprocess.CompletedProcess(argv, 0, self.trees[commit].get(path, ""), "")

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        if argv[0] == "git":
            return self.real_git(argv, timeout, capture, env, text)
        self.calls.append(argv)
        self.timeouts.append(timeout)
        out, rc = "", 0
        if argv[:2] == ["pct", "push"]:
            with open(argv[3], "rb") as f:
                self.ct[(argv[2], argv[4])] = (f.read(), argv[argv.index("--perms") + 1])
            self.ct[(argv[2], argv[4])] += (argv[argv.index("--user") + 1],)
        elif argv[:2] == ["pct", "exec"]:
            ct, cmd = argv[2], argv[4:]
            path = cmd[-1]
            many = cmd[cmd.index("--") + 1:] if "--" in cmd else [path]
            if cmd[0] == "realpath" and len(many) > 1:     # drift batch (HOM-637)
                out = "".join(self.links.get(x, x) + "\n" for x in many)
            elif cmd[0] == "stat" and "%n" in cmd[2]:       # drift batch (HOM-637)
                for x in many:
                    cur = self.ct.get((ct, x))
                    if cur is None:
                        rc = 1
                        continue
                    owner = cur[2] if len(cur) > 2 else "0"
                    out += cmd[2].replace("%a", f"{int(cur[1], 8):o}").replace(
                        "%u", owner).replace("%F", "regular file").replace("%n", x) + "\n"
            elif cmd[0] == "realpath":
                if "-e" in cmd and (ct, path) not in self.dirs:
                    rc = 1
                else:
                    out = self.links.get(path, path) + "\n"
            elif cmd[0] == "stat" and (ct, path) in self.dirs:
                out = cmd[2].replace("%u", self.dirs[(ct, path)]).replace(
                    "%F", "directory").replace("%a", "755") + "\n"
            elif cmd[0] in ("stat", "cat"):
                cur = self.ct.get((ct, path))
                if cur is None:
                    rc = 1
                else:
                    owner = cur[2] if len(cur) > 2 else "0"
                    out = cur[0] if cmd[0] == "cat" else cmd[2].replace(
                        "%a", f"{int(cur[1], 8):o}").replace("%u", owner).replace(
                        "%F", "regular file") + "\n"
            elif cmd[:2] == ["test", "-f"]:
                rc = 0 if (ct, path) in self.ct else 1
            elif cmd[0] == "install":
                self.dirs[(ct, path)] = cmd[cmd.index("-o") + 1]
            elif cmd[0] == "rm":
                self.ct.pop((ct, path), None)
            elif cmd[0] == "sha256sum":
                out = "".join(hashlib.sha256(self.ct[(ct, x)][0]).hexdigest() + "  " + x + "\n"
                              for x in cmd[2:] if (ct, x) in self.ct)
            elif cmd[:2] == ["env", "-C"]:
                sub = cmd[5:]
                if sub[:2] == ["config", "--services"]:
                    out = "\n".join(self.services) + "\n"
                elif sub[0] == "ps":
                    out = "".join(f"{x} {self.state.get(x, 'running')}\n" for x in self.services)
        if any(" ".join(argv).endswith(x) for x in self.failing):
            rc = getattr(self, "failing_rc", 1)
        if not text and isinstance(out, str):
            out = out.encode()
        return mock.Mock(returncode=rc, stdout=out, stderr="" if text else b"")

    def main(self, *args, now=NOON):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = po.main(list(args), now=now)
        return rc, out.getvalue() + err.getvalue()

    def last(self):
        with open(po.LOG_FILE) as f:
            return json.loads(f.readlines()[-1])

    def host(self, dest):
        return os.path.join(po.HOST_ROOT, dest.lstrip("/"))

    def test_firewall_file_on_pmxcfs(self):
        """HOM-2248 A3: /etc/pve refuses chown to root:root and every mode but 0640."""
        dest, src = "/etc/pve/firewall/103.fw", ".ai/platform/engine/zapora-agentow/kod/"
        os.makedirs(os.path.dirname(self.host(dest)))
        with open(self.host(dest), "w") as f:
            f.write("old\n")
        os.chmod(self.host(dest), 0o640)
        self.commit({src + "manifest.json": manifest(["pve"], [fe(dest, src="103.fw", mode="0640")]),
                     src + "103.fw": "new\n"})
        real = os.fchmod

        def fchmod(fd, mode):
            if mode != 0o640:
                raise PermissionError(1, "pmxcfs")
            real(fd, mode)
        with mock.patch.object(os, "geteuid", return_value=0), mock.patch.object(os, "fchmod", fchmod), \
                mock.patch.object(os, "fchown", side_effect=PermissionError(1, "pmxcfs")):
            rc, out = self.main("deploy", "zapora-agentow")
            self.assertEqual(rc, 0, out)
            with open(self.host(dest)) as f:
                self.assertEqual(f.read(), "new\n")
            self.assertIn("nothing to do", self.main("deploy-diff", "zapora-agentow")[1])
            rc, out = self.main("deploy-rollback", "zapora-agentow")
            self.assertEqual(rc, 0, out)
        with open(self.host(dest)) as f:
            self.assertEqual(f.read(), "old\n")
        self.assertEqual(self.calls, [])   # no unit touched: pve-firewall reads the file itself

    def test_rollback_record_cannot_name_a_foreign_root_file(self):
        """HOM-2248 A2: the same refusal when a record, not a manifest, names the file."""
        self.ur_commit()
        self.assertEqual(self.main("deploy", "update-report")[0], 0)
        d = os.path.join(po.BACKUP_DIR, "update-report")
        path = os.path.join(d, sorted(os.listdir(d))[-1], "files.json")
        with open(path) as f:
            record = json.load(f)
        for dest, why in (("/etc/pve/firewall/103.fw", "only zapora-agentow"),
                          ("/etc/systemd/system/panel-3000.service.d/x.conf", "only krytyczne"),
                          ("/etc/systemd/system/panel-.service.d/x.conf", "every unit with this prefix"),
                          ("/etc/systemd/system/merge-guard-.service.d/x.conf", "every unit with this prefix"),
                          *((d, "outside the allowed directories or on the deny list")
                            for d in ManifestValidation.AROUND)):
            with self.subTest(dest=dest):
                record["files"][0]["dest"] = dest
                with open(path, "w") as f:
                    json.dump(record, f)
                rc, out = self.main("deploy-rollback", "update-report")
                self.assertEqual(rc, 3, out)
                self.assertIn(why, out)

    UR = {"targets": ["pve"], "files": [
        fe("/usr/local/sbin/update-report", src="update-report", mode="0755"),
        fe("/etc/systemd/system/update-report.timer", src="update-report.timer",
           enable=["update-report.timer"])]}

    def ur_commit(self, script="#!/bin/sh\necho v1\n"):
        self.commit({"deploy/update-report/manifest.json": self.UR,
                     "deploy/update-report/update-report": script,
                     "deploy/update-report/update-report.timer": "[Timer]\n"})


class DeployBaseAsserts(DeployBase):
    def test_failed_assertion_keeps_its_message(self):
        """HOM-1215 A1: DeployBase keeps unittest's fail(), so a failed check reads as AssertionError."""
        with self.assertRaisesRegex(AssertionError, "boom"):
            self.fail("boom")


class DeployRollback(DeployBase):
    """HOM-581: deploy-rollback undoes the last deploy of a component."""
    SCRIPT = "/usr/local/sbin/update-report"
    TIMER = "/etc/systemd/system/update-report.timer"

    def read(self, dest):
        with open(self.host(dest)) as f:
            return f.read()

    def test_first_deploy_rolled_back_removes_files_and_disables_new_unit(self):
        self.ur_commit()
        self.assertEqual(self.main("deploy", "update-report")[0], 0)
        self.calls = []
        rc, out = self.main("deploy-rollback", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertFalse(os.path.exists(self.host(self.SCRIPT)))
        self.assertFalse(os.path.exists(self.host(self.TIMER)))
        self.assertEqual(self.calls, [["systemctl", "disable", "--now", "--", "update-report.timer"],
                                      ["systemctl", "daemon-reload"]])
        self.assertEqual((self.last()["op"], self.last()["decision"]),
                         ("deploy-rollback", "executed"))
        rc, out = self.main("deploy-rollback", "update-report")
        self.assertEqual(rc, 3, out)
        self.assertIn("already rolled back", out)

    def test_changed_file_restored_with_its_old_mode(self):
        self.ur_commit()
        self.main("deploy", "update-report")
        self.ur_commit("#!/bin/sh\necho v2\n")
        self.main("deploy", "update-report", now=NOON + dt.timedelta(minutes=1))
        self.assertIn("v2", self.read(self.SCRIPT))
        self.calls = []
        rc, out = self.main("deploy-rollback", "update-report", now=NOON + dt.timedelta(minutes=2))
        self.assertEqual(rc, 0, out)
        self.assertIn("restore  pve:/usr/local/sbin/update-report", out)
        self.assertIn("v1", self.read(self.SCRIPT))
        self.assertEqual(os.stat(self.host(self.SCRIPT)).st_mode & 0o7777, 0o755)
        self.assertEqual(self.calls, [])  # script only: no reload, no unit actions
        self.assertEqual(self.read(self.TIMER), "[Timer]\n")  # untouched by the second deploy

    def test_refusals(self):
        self.assertEqual(self.main("deploy-rollback", "update-report")[0], 3)  # never deployed
        self.assertEqual(self.main("deploy-rollback", "nie-ma")[0], 3)         # not in policy
        self.ur_commit()
        self.main("deploy", "update-report")
        with open(self.host(self.SCRIPT), "w") as f:
            f.write("hand\n")
        rc, out = self.main("deploy-rollback", "update-report")
        self.assertEqual(rc, 3, out)
        self.assertIn("changed after the deploy", out)
        self.assertEqual(self.read(self.SCRIPT), "hand\n")
        rc, out = self.main("deploy-rollback", "update-report", now=NOON + dt.timedelta(hours=25))
        self.assertEqual(rc, 3, out)
        self.assertIn("older than 24 h", out)

    def test_deploy_without_record_is_refused(self):
        self.ur_commit()
        self.main("deploy", "update-report")
        backup = self.last()["backup"]
        os.unlink(os.path.join(backup, "files.json"))
        rc, out = self.main("deploy-rollback", "update-report")
        self.assertEqual(rc, 3, out)
        self.assertIn("no rollback record", out)

    def test_tampered_record_is_refused(self):
        self.ur_commit()
        self.main("deploy", "update-report")
        rec = os.path.join(self.last()["backup"], "files.json")
        with open(rec) as f:
            data = json.load(f)
        data["files"][0]["dest"] = "/etc/shadow"
        with open(rec, "w") as f:
            json.dump(data, f)
        rc, out = self.main("deploy-rollback", "update-report")
        self.assertEqual(rc, 3, out)
        self.assertTrue(os.path.exists(self.host(self.SCRIPT)))

    def test_shadow_changes_nothing(self):
        self.ur_commit()
        self.main("deploy", "update-report")
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        self.calls = []
        rc, out = self.main("deploy-rollback", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertIn("remove   pve:/usr/local/sbin/update-report", out)
        self.assertTrue(os.path.exists(self.host(self.SCRIPT)))
        self.assertEqual(self.calls, [])

    def test_two_deploys_in_one_second_keep_both_records(self):
        self.ur_commit()
        self.main("deploy", "update-report")
        os.chmod(self.host(self.SCRIPT), 0o700)
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertTrue(self.last()["backup"].endswith("-2"))
        rc, out = self.main("deploy-rollback", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertEqual(os.stat(self.host(self.SCRIPT)).st_mode & 0o7777, 0o700)


class Deploy(DeployBase):
    """main() deploy end to end."""

    def test_host_install_then_noop_then_change_with_backup(self):
        self.ur_commit()
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 0, out)
        with open(self.host("/usr/local/sbin/update-report")) as f:
            self.assertEqual(f.read(), "#!/bin/sh\necho v1\n")
        self.assertEqual(os.stat(self.host("/usr/local/sbin/update-report")).st_mode & 0o7777,
                         0o755)
        self.assertEqual(self.calls, [["systemctl", "daemon-reload"],
                                      ["systemctl", "enable", "--now", "--", "update-report.timer"]])
        self.assertEqual(self.last()["decision"], "executed")
        self.assertEqual(len(self.last()["commit"]), 40)

        self.calls.clear()
        rc, out = self.main("deploy", "update-report")
        self.assertEqual((rc, self.calls), (0, []), out)
        self.assertIn("nothing to do", out)

        self.ur_commit("#!/bin/sh\necho v2\n")
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.calls, [])  # script only: no reload, no unit actions
        backup = self.last()["backup"]
        with open(os.path.join(backup, "pve/usr/local/sbin/update-report")) as f:
            self.assertEqual(f.read(), "#!/bin/sh\necho v1\n")
        self.assertEqual(self.last()["changed"], ["pve:/usr/local/sbin/update-report"])

    def test_mode_change_is_deployed(self):
        self.ur_commit()
        self.main("deploy", "update-report")
        os.chmod(self.host("/usr/local/sbin/update-report"), 0o700)
        rc, out = self.main("deploy-diff", "update-report")
        self.assertIn("mode", out)
        self.main("deploy", "update-report")
        self.assertEqual(os.stat(self.host("/usr/local/sbin/update-report")).st_mode & 0o777,
                         0o755)

    def test_diff_and_shadow_write_nothing(self):
        self.ur_commit()
        rc, out = self.main("deploy-diff", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertIn("new      pve:/usr/local/sbin/update-report", out)
        self.assertFalse(os.path.exists(self.host("/usr/local/sbin/update-report")))
        self.assertNotIn("count_today", self.last())  # read: not counted
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        rc, out = self.main("deploy", "update-report")
        self.assertEqual((rc, self.last()["decision"]), (0, "shadow"), out)
        self.assertFalse(os.path.exists(self.host("/usr/local/sbin/update-report")))
        self.assertEqual(self.calls, [])

    def test_symlink_on_host_path_refused(self):
        self.ur_commit()
        os.makedirs(os.path.join(self.d, "elsewhere"))
        os.makedirs(self.host("/usr/local"))
        os.symlink(os.path.join(self.d, "elsewhere"), self.host("/usr/local/sbin"))
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 3, out)
        self.assertEqual(os.listdir(os.path.join(self.d, "elsewhere")), [])

    def test_symlink_in_repo_refused(self):
        self.commit({"deploy/update-report/manifest.json": self.UR,
                     "deploy/update-report/update-report.timer": "[Timer]\n"},
                    symlinks=[("deploy/update-report/update-report", "/etc/shadow")])
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 3, out)
        self.assertIn("not a regular file", out)

    def test_missing_manifest_and_bad_json(self):
        self.commit({"deploy/update-report/x": "1"})
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 3, out)
        self.commit({"deploy/update-report/manifest.json": "{nope"})
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 3, out)

    def test_ct_deploy_restart_and_precondition(self):
        add_precondition(po.POLICY_FILE, "104:orca-rejestr.service")
        m = {"targets": ["104"], "files": [
            fe("/etc/systemd/system/orca-rejestr.service", src="orca-rejestr.service",
               restart=["orca-rejestr.service"]),
            fe("/etc/caddy/Caddyfile", src="Caddyfile", restart=["caddy.service"])]}
        self.commit({".ai/platform/engine/orca/kod/manifest.json": m, ".ai/platform/engine/orca/kod/orca-rejestr.service": "[Unit]\n",
                     ".ai/platform/engine/orca/kod/Caddyfile": ":80\n"})
        rc, out = self.main("deploy", "orca")  # unknown precondition "nie-ma" fails closed
        self.assertEqual(rc, 4, out)
        self.assertEqual(self.ct, {})
        with mock.patch.object(po, "check_precondition", return_value=None):
            rc, out = self.main("deploy", "orca")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ct[("104", "/etc/caddy/Caddyfile")], (b":80\n", "0644", "0"))
        pushes = [c for c in self.calls if c[:2] == ["pct", "push"]]
        self.assertTrue(all(c[-4:] == ["--user", "0", "--group", "0"] for c in pushes))
        tail = [c[4:] for c in self.calls if c[:2] == ["pct", "exec"] and c[4] == "systemctl"]
        self.assertEqual(tail, [["systemctl", "daemon-reload"],
                                ["systemctl", "restart", "--", "orca-rejestr.service"],
                                ["systemctl", "restart", "--", "caddy.service"],
                                ["systemctl", "is-active", "--quiet", "--", "orca-rejestr.service"],
                                ["systemctl", "is-active", "--quiet", "--", "caddy.service"]])
        # Caddyfile only: caddy restart, no orca-rejestr restart, no daemon-reload
        self.calls.clear()
        self.commit({".ai/platform/engine/orca/kod/Caddyfile": ":81\n"})
        rc, out = self.main("deploy", "orca")  # a failing precondition does not matter now
        self.assertEqual(rc, 0, out)
        tail = [c[4:] for c in self.calls if c[:2] == ["pct", "exec"] and c[4] == "systemctl"]
        self.assertEqual(tail, [["systemctl", "restart", "--", "caddy.service"],
                                ["systemctl", "is-active", "--quiet", "--", "caddy.service"]])

    def test_missing_required_host_file_installs_and_restarts_nothing(self):
        """HOM-1612 A1: a file in `requires` is missing on a target: deploy fails with its path."""
        m = {"targets": ["104"], "requires": ["/etc/caddy/orca-auth.env"], "files": [
            fe("/etc/caddy/Caddyfile", src="Caddyfile", restart=["caddy.service"])]}
        self.commit({".ai/platform/engine/orca/kod/manifest.json": m,
                     ".ai/platform/engine/orca/kod/Caddyfile": ":80\n"})
        rc, out = self.main("deploy", "orca")
        self.assertEqual(rc, 4, out)
        self.assertIn("/etc/caddy/orca-auth.env", out)
        self.assertEqual(self.last()["decision"], "denied")
        self.assertEqual(self.ct, {})
        self.assertFalse([c for c in self.calls if "systemctl" in c or c[:2] == ["pct", "push"]])
        self.assertFalse(os.path.exists(po.BACKUP_DIR))
        self.ct[("104", "/etc/caddy/orca-auth.env")] = (b"K=v\n", "0600")
        rc, out = self.main("deploy", "orca")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ct[("104", "/etc/caddy/Caddyfile")][0], b":80\n")
        # on pve the check reads the host root
        self.commit({"deploy/update-report/manifest.json": {**self.UR, "requires": ["/etc/x/k.env"]},
                     "deploy/update-report/update-report": "#!/bin/sh\n",
                     "deploy/update-report/update-report.timer": "[Timer]\n"})
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 4, out)
        self.assertFalse(os.path.exists(self.host("/usr/local/sbin/update-report")))
        os.makedirs(self.host("/etc/x"))
        open(self.host("/etc/x/k.env"), "w").close()
        self.assertEqual(self.main("deploy", "update-report")[0], 0)

    def test_failed_restart_reports_backup(self):
        m = {"targets": ["104"], "files": [
            fe("/etc/caddy/Caddyfile", src="Caddyfile", restart=["caddy.service"])]}
        self.commit({".ai/platform/engine/orca/kod/manifest.json": m, ".ai/platform/engine/orca/kod/Caddyfile": ":80\n"})
        self.ct[("104", "/etc/caddy/Caddyfile")] = (b"old\n", "0644")
        self.failing = {"is-active --quiet -- caddy.service"}
        rc, out = self.main("deploy", "orca")
        self.assertNotEqual(rc, 0)
        self.assertIn("previous files in", out)
        with open(os.path.join(self.last()["backup"], "104/etc/caddy/Caddyfile")) as f:
            self.assertEqual(f.read(), "old\n")

    def test_failed_after_install_with_rc_3_or_4_is_executed_not_denied(self):
        # is-active exits 3 for an inactive unit: a failed deploy, not a refusal
        m = {"targets": ["104"], "files": [
            fe("/etc/caddy/Caddyfile", src="Caddyfile", restart=["caddy.service"])]}
        for i, rc_fail in enumerate((3, 4)):
            self.commit({".ai/platform/engine/orca/kod/manifest.json": m,
                         ".ai/platform/engine/orca/kod/Caddyfile": f":80{i}\n"})
            self.failing, self.failing_rc = {"is-active --quiet -- caddy.service"}, rc_fail
            rc, out = self.main("deploy", "orca")
            self.assertEqual(rc, rc_fail, out)
            self.assertEqual(self.last()["decision"], "executed")
            self.assertIn("files installed, then failed", self.last()["msg"])

    def test_night_only_and_backup_window(self):
        m = {"targets": ["101"], "files": [fe("/etc/apt/apt.conf.d/20x", src="20x")]}
        self.commit({"deploy/unattended-upgrades/manifest.json": m,
                     "deploy/unattended-upgrades/20x": "x\n"})
        self.assertEqual(self.main("deploy", "unattended-upgrades")[0], 3)
        self.assertEqual(self.main("deploy-diff", "unattended-upgrades")[0], 0)
        self.assertEqual(self.main("deploy", "unattended-upgrades", now=NIGHT)[0], 0)
        self.assertEqual(self.main("deploy-diff", "unattended-upgrades", now=BACKUP)[0], 3)

    def test_mirror_follows_main_only(self):
        self.ur_commit()
        self.sh("git", "-C", self.src, "checkout", "-q", "-b", "evil")
        self.ur_commit("#!/bin/sh\nevil\n")
        self.sh("git", "-C", self.src, "checkout", "-q", "main")
        rc, out = self.main("deploy", "update-report")
        self.assertEqual(rc, 0, out)
        with open(self.host("/usr/local/sbin/update-report")) as f:
            self.assertEqual(f.read(), "#!/bin/sh\necho v1\n")


# --- HOM-130: diag, app-deploy, mkdir-app, asus-poweroff, can-i ------------------------------

def ae(src, mode="0644", **kw):
    return {"src": src, "mode": mode, **kw}


def app(files, **kw):
    return {"ct": "101", "files": files, **kw}


APP_ATTACKS = [
    # secrets and hidden files
    app([ae(".env")]), app([ae(".env.example")]), app([ae("wud.env")]),
    app([ae("wud.env.example")]), app([ae("power-tools.env")]), app([ae("env/.env")]),
    app([ae("config/secret.yaml")]), app([ae("config/Secrets.yaml")]), app([ae("sekrety/x")]),
    app([ae("admin-password")]), app([ae("deezer-pass.yaml")]), app([ae("pdf-haslo")]),
    app([ae("token.txt")]), app([ae("api-token")]), app([ae("credentials.json")]),
    app([ae("x.key")]), app([ae("tls/x.pem")]), app([ae("id_ed25519")]), app([ae("id_rsa")]),
    app([ae(".ssh/authorized_keys")]), app([ae("authorized_keys")]), app([ae(".git/config")]),
    app([ae(".gitignore")]), app([ae("cookies.txt")]), app([ae("private/x")]),
    app([ae("db.sqlite3")]), app([ae("x.db")]),
    # data directories
    app([ae("data/config.yaml")]), app([ae("hoststats-data/x")]), app([ae("pgdata/pg_hba.conf")]),
    app([ae("redisdata/dump.rdb")]), app([ae("ts-state/x.conf")]), app([ae("wud-store/x")]),
    app([ae("stan/x")]), app([ae("media/x")]), app([ae("library/x")]), app([ae("upload/x")]),
    app([ae("consume/x")]), app([ae("export/x")]), app([ae("cache/x")]), app([ae("logs/x")]),
    app([ae("db/x")]), app([ae("backup/x")]), app([ae("model-cache/x")]),
    # paths
    app([ae("../immich/docker-compose.yml")]), app([ae("/etc/passwd")]), app([ae("a/../../b")]),
    app([ae("x;id")]), app([ae("x y")]), app([ae("")]), app([ae("a//b")]), app([ae("a/b/c/d/e")]),
    app([ae("README.md")]), app([ae("manifest.json")]), app([ae(5)]),
    # modes
    app([ae("x", mode="4755")]), app([ae("x", mode="0777")]), app([ae("x", mode="755")]),
    app([ae("x", mode=420)]), app([ae("x", mode="0646")]),
    # restart
    app([ae("x", restart=["a b"])]), app([ae("x", restart="homepage")]),
    app([ae("x", restart=["$(id)"])]), app([ae("x", restart=["a", "b", "c", "d", "e"])]),
    app([ae("x", restart=["-f"])]), app([ae("x", restart=[1])]),
    # build (HOM-417)
    app([ae("x", build=["a b"])]), app([ae("x", build="beets")]), app([ae("x", build=["$(id)"])]),
    app([ae("x", build=["-f"])]), app([ae("x", build=["--no-cache"])]), app([ae("x", build=[1])]),
    app([ae("x", build=["a", "b", "c", "d", "e"])]),
    # structure
    app([ae("x", dest="/etc/passwd")]), app([ae("x", owner="0")]), app([ae("x"), ae("x")]),
    app([]), app([ae("x%d" % i) for i in range(41)]), app([ae("x")], post="rm -rf /"),
    app([ae("x")], targets=["pve"]), {"ct": "104", "files": [ae("x")]},
    {"ct": 101, "files": [ae("x")]}, {"files": [ae("x")]}, ["101"], app("x"),
    {"ct": "102", "files": [ae("x")]}, {"ct": "108", "files": [ae("x")]},
    {"ct": 109, "files": [ae("x")]}, {"ct": ["101"], "files": [ae("x")]},
    {"ct": "109 ", "files": [ae("x")]}, {"ct": "", "files": [ae("x")]},
]


class Drift(DeployBase):
    """drift (HOM-313): all components and stacks against origin/main in one read-only call."""

    def drift(self, *extra):
        rc, out = self.main("drift", *extra)
        self.assertEqual(rc, 0, out)
        return out

    def rows(self):
        data = json.loads(self.drift("json").strip().splitlines()[-1])
        return data, {r["name"]: r for r in data["components"]}

    def test_reports_oldest_undeployed_change_and_counts_nothing(self):
        self.ur_commit("#!/bin/sh\necho v1\n")
        self.assertEqual(self.main("deploy", "update-report")[0], 0)
        before = self.main("diag", "pve", "sums")[0]
        self.assertEqual(before, 0)
        _, rows = self.rows()
        self.assertEqual(rows["update-report"]["state"], "ok")
        self.assertIsNone(rows["update-report"]["oldest"])
        self.ur_commit("#!/bin/sh\necho v2\n")
        first = self.sh("git", "-C", self.src, "log", "-1", "--format=%cI").strip()
        self.ur_commit("#!/bin/sh\necho v3\n")
        data, rows = self.rows()
        r = rows["update-report"]
        self.assertEqual((r["state"], r["kind"]), ("differs", "component"))
        self.assertEqual(r["files"], ["pve:/usr/local/sbin/update-report"])
        self.assertEqual(r["oldest"], first)         # v2, not v3: the first one not deployed
        self.assertEqual(len(data["commit"]), 40)
        self.assertIn("update-report", self.drift())
        self.assertNotIn("count_today", self.last())
        self.assertEqual(self.last()["mode"], "read")
        with open(po.STATE_FILE) as f:
            self.assertEqual(json.load(f)["count"], 1)    # only the deploy counted

    def test_missing_manifest_is_an_error_row_not_a_crash(self):
        self.ur_commit()
        _, rows = self.rows()
        self.assertEqual(rows["update-report"]["state"], "differs")   # never deployed
        self.assertEqual(rows["glances"]["state"], "error")
        self.assertIn("manifest", rows["glances"]["error"])
        self.assertIn("homepage", rows)                               # stacks are listed too
        self.assertEqual(rows["homepage"]["kind"], "stack")

    def test_stack_drift_and_usage(self):
        self.dirs[("101", "/opt/homepage")] = "1000"
        self.ct[("101", "/opt/homepage/docker-compose.yml")] = (b"services: {}\n", "0644", "1000")
        self.commit({"deploy/homepage/manifest.json": {"ct": "101", "files": [
            ae("docker-compose.yml")]}, "deploy/homepage/docker-compose.yml": "services: {}\n"})
        _, rows = self.rows()
        self.assertEqual(rows["homepage"]["state"], "ok")
        self.commit({"deploy/homepage/docker-compose.yml": "services: {a: {}}\n"})
        _, rows = self.rows()
        self.assertEqual(rows["homepage"]["state"], "differs")
        self.assertEqual(self.main("drift", "x")[0], 2)
        self.assertEqual(self.main("drift", "json", "x")[0], 2)

    def test_claude_gate_files_on_pve_are_compared(self):
        """HOM-420: drift reports a claude-gate version that nobody deployed (HOM-2269 A5)."""
        files = {src: f"# {src}\n" for src, _, _ in po.GATE_FILES}
        self.commit(files)
        _, rows = self.rows()
        r = rows["claude-gate"]
        self.assertEqual((r["state"], r["kind"]), ("differs", "gate"))   # nothing installed
        self.assertEqual(len(r["files"]), len(po.GATE_FILES))
        for src, dest, mode in po.GATE_FILES:
            path = po.HOST_ROOT + dest
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(files[src])
            os.chmod(path, int(mode, 8))
        _, rows = self.rows()
        self.assertEqual(rows["claude-gate"]["state"], "ok")
        self.commit({".ai/platform/engine/jev/kod/gate.py": "# new rules\n"})
        first = self.sh("git", "-C", self.src, "log", "-1", "--format=%cI").strip()
        _, rows = self.rows()
        r = rows["claude-gate"]
        self.assertEqual(r["state"], "differs")
        self.assertEqual(r["files"], ["pve:/usr/local/lib/claude-gate/gate.py"])
        self.assertEqual(r["oldest"], first)
        os.chmod(po.HOST_ROOT + "/usr/local/sbin/claude-gate", 0o644)  # mode counts too
        _, rows = self.rows()
        self.assertEqual(len(rows["claude-gate"]["files"]), 2)

    def test_claude_gate_file_missing_at_its_home_is_an_error(self):
        """HOM-1799: fail closed; a copy at the old path (scripts/jev) must not stand in for the gate file."""
        files = {src: f"# {src}\n" for src, _, _ in po.GATE_FILES}
        for src, dest, mode in po.GATE_FILES:
            path = po.HOST_ROOT + dest
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(files[src])
            os.chmod(path, int(mode, 8))
        self.commit(files)
        _, rows = self.rows()
        self.assertEqual(rows["claude-gate"]["state"], "ok", rows["claude-gate"])
        jev = ".ai/platform/engine/jev/kod/jev.py"
        self.sh("git", "-C", self.src, "rm", "-q", jev)
        self.commit({"scripts/jev/jev.py": files[jev]})
        _, rows = self.rows()
        self.assertEqual(rows["claude-gate"]["state"], "error")
        self.assertIn("jev.py", rows["claude-gate"]["error"])

    def test_ct_files_are_read_in_one_batch_per_ct(self):
        """HOM-637: three pct exec calls per CT, not three per file; a dead CT is an error row."""
        self.dirs[("101", "/opt/homepage")] = "1000"
        names = [f"f{i}.yml" for i in range(6)]
        for n in names:
            self.ct[("101", f"/opt/homepage/{n}")] = (b"x\n", "0644", "1000")
        self.commit({"deploy/homepage/manifest.json": {"ct": "101", "files": [
            ae(n) for n in names]}, **{f"deploy/homepage/{n}": "x\n" for n in names}})
        _, rows = self.rows()
        self.assertEqual(rows["homepage"]["state"], "ok")
        execs = [c for c in self.calls if c[:3] == ["pct", "exec", "101"]]
        self.assertEqual(len(execs), 3, execs)
        self.ct[("101", "/opt/homepage/f3.yml")] = (b"y\n", "0644", "1000")
        _, rows = self.rows()
        self.assertEqual(rows["homepage"]["files"], ["101:/opt/homepage/f3.yml"])
        self.links["/opt/homepage/f1.yml"] = "/etc/passwd"
        _, rows = self.rows()
        self.assertEqual(rows["homepage"]["state"], "error")
        self.assertIn("symlink", rows["homepage"]["error"])
        self.links.clear()
        self.failing_rc, self.failing = 1, {"/opt/homepage/f5.yml"}      # every batch call fails
        _, rows = self.rows()
        self.assertEqual(rows["homepage"]["state"], "error")
        self.assertIn("CT 101", rows["homepage"]["error"])

    def test_fetch_retries_a_transient_dns_error(self):
        """HOM-637: pve's resolver sometimes drops github.com; one bad answer is not a fail."""
        real, n = po.git, []

        def flaky(*args, **kw):
            if args[0] == "fetch" and len(n) < 2:
                n.append(1)
                raise po.DeployError("git fetch failed: ssh: Could not resolve hostname "
                                     "github.com: Temporary failure in name resolution")
            return real(*args, **kw)
        self.ur_commit()
        with mock.patch.object(po, "git", side_effect=flaky):
            data, _ = self.rows()
        self.assertEqual((len(n), len(data["commit"])), (2, 40))
        n.clear()
        with mock.patch.object(po, "git", side_effect=flaky), \
                mock.patch.object(po, "FETCH_TRIES", 2):
            rc, out = self.main("drift", "json")
        self.assertEqual(rc, 1)
        self.assertIn("Could not resolve", out)

        def denied(*args, **kw):
            n.append(1)
            raise po.DeployError("git fetch failed: Permission denied (publickey)")
        n.clear()
        with mock.patch.object(po, "git", side_effect=denied):
            self.assertEqual(self.main("drift", "json")[0], 1)
        self.assertEqual(len(n), 1)                                 # not retried

    def test_fetch_retries_a_timeout_within_the_lock_wait(self):
        """HOM-687: a hung git fetch is retried like a DNS error; the last timeout is exit 124."""
        real, spent, hangs = po.run, [], 2

        def hung(argv, timeout, *a, **kw):
            if "fetch" in argv:
                spent.append(timeout)
                if len(spent) <= hangs:
                    raise po.subprocess.TimeoutExpired(argv, timeout)
            return real(argv, timeout, *a, **kw)
        self.ur_commit()
        with mock.patch.object(po, "run", side_effect=hung), \
                mock.patch.object(po, "SLEEP", spent.append):
            data, _ = self.rows()
            self.assertEqual(len(data["commit"]), 40)
            spent.clear()
            hangs = 99
            rc, out = self.main("drift", "json")
        self.assertEqual(rc, 124, out)
        self.assertIn("timeout: git", out)
        self.assertIn("fetch", out)
        self.assertEqual(len(spent), 5)                             # 3 tries, 2 waits
        self.assertLess(sum(spent), LOCK_WAIT_S)                    # a waiting call outlives it




class AppPlan(unittest.TestCase):
    def test_app_manifest_attacks_refused(self):
        for m in APP_ATTACKS:
            with self.subTest(m=m), self.assertRaises(po.Deny):
                po.validate_app_manifest(m, "homepage", POL)

    def test_app_manifest_stack_checks(self):
        ok = app([ae("docker-compose.yml"), ae("config/services.yaml", restart=["homepage"])])
        ct, files = po.validate_app_manifest(ok, "homepage", POL)
        self.assertEqual((ct, files[1]["dest"]), ("101", "/opt/homepage/config/services.yaml"))
        for stack in ("pve-op", "claude-gate", "vaultwarden"):
            with self.subTest(stack=stack), self.assertRaises(po.Deny):
                po.validate_app_manifest(ok, stack, POL)
        pol = json.loads(json.dumps(POL))
        pol["apps"]["cts"] = ["104"]  # policy cannot move apps out of CT 101/109
        with self.assertRaises(po.Deny):
            po.validate_app_manifest(ok, "homepage", pol)
        pol["apps"]["cts"] = "101"    # not a list
        with self.assertRaises(po.Deny):
            po.validate_app_manifest(ok, "homepage", pol)
        pol["apps"] = {"cts": ["101"], "stacks": ["pve-op"]}
        with self.assertRaises(po.Deny):
            po.validate_app_manifest(ok, "pve-op", pol)

    def test_app_manifest_ct109(self):
        """HOM-359: a stack may live in CT 109 when code, policy cts and [targets.109] agree."""
        m = {"ct": "109", "files": [ae("docker-compose.yml")]}
        ct, files = po.validate_app_manifest(m, "homepage", POL)
        self.assertEqual((ct, files[0]["dest"]), ("109", "/opt/homepage/docker-compose.yml"))
        pol = json.loads(json.dumps(POL))
        pol["apps"]["cts"] = ["101"]  # the policy can narrow the code list
        with self.assertRaises(po.Deny):
            po.validate_app_manifest(m, "homepage", pol)
        self.assertEqual(po.validate_app_manifest(app([ae("x")]), "homepage", pol)[0], "101")
        pol = json.loads(json.dumps(POL))
        del pol["targets"]["109"]     # no policy target: refused
        with self.assertRaises(po.Deny):
            po.validate_app_manifest(m, "homepage", pol)
        pol = json.loads(json.dumps(POL))
        pol["apps"]["cts"] = ["101", "109", "104"]  # code wins: 104 is never an app CT
        with self.assertRaises(po.Deny):
            po.validate_app_manifest({"ct": "104", "files": [ae("x")]}, "homepage", pol)

    def test_repo_app_manifests_valid(self):
        for stack in POL["apps"]["stacks"]:
            po.validate_app_manifest(repo_manifest(stack), stack, POL)

    def test_exact_argv(self):
        cases = {
            "diag 104 config": [["pct", "config", "104"]],
            "diag 100 config": [["qm", "config", "100"]],
            "diag 100 snapshots": [["qm", "listsnapshot", "100"]],
            "diag 101 snapshots": [["pct", "listsnapshot", "101"]],
            "diag pve disk": [["df", "-hP", "-x", "tmpfs", "-x", "devtmpfs", "-x", "overlay"]],
            "diag 103 disk": [["pct", "exec", "103", "--", "df", "-hP", "-x", "tmpfs", "-x",
                               "devtmpfs", "-x", "overlay"]],
            "diag pve storage": [["pvesm", "status"]],
            "diag 101 docker": [["pct", "exec", "101", "--", "docker", "ps", "-a", "--format",
                                 "{{.Names}}\t{{.Image}}\t{{.Status}}"]],
            "diag 104 sums": [],
            "mkdir-app 101 firefly": [["pct", "exec", "101", "--", "mkdir", "-m", "0755", "--",
                                       "/opt/firefly"],
                                      ["pct", "exec", "101", "--", "chown", "1000:1000", "--",
                                       "/opt/firefly"]],
            "diag 109 docker": [["pct", "exec", "109", "--", "docker", "ps", "-a", "--format",
                                 "{{.Names}}\t{{.Image}}\t{{.Status}}"]],
            "mkdir-app 109 homepage": [["pct", "exec", "109", "--", "mkdir", "-m", "0755", "--",
                                        "/opt/homepage"],
                                       ["pct", "exec", "109", "--", "chown", "1000:1000", "--",
                                        "/opt/homepage"]],
            "asus-poweroff": [po.ASUS_POWEROFF],
            "app-deploy homepage": [],
            "app-diff navidrome": [],
            "app-rollback homepage": [],
        }
        for text, cmds in cases.items():
            with self.subTest(text=text):
                self.assertEqual(plan(text)["commands"], cmds)
        self.assertFalse(plan("diag 104 config")["mutating"])
        self.assertEqual(plan("asus-poweroff")["precondition"], "pbs-idle")
        self.assertTrue(plan("app-deploy homepage")["mutating"])
        self.assertFalse(plan("app-diff homepage")["mutating"])
        self.assertTrue(plan("app-rollback homepage")["mutating"])
        self.assertEqual(plan("app-rollback homepage", NOON)["target"], po.APP_TARGET)
        for text in ("diag 108 docker", "mkdir-app 108 x", "mkdir-app 102 x"):
            with self.subTest(text=text), self.assertRaises(po.Deny):
                plan(text, NOON)

    def test_ct101_by_day_only_for_one_stack_and_new_dir(self):
        self.assertEqual(plan("app-deploy homepage", NOON)["target"], po.APP_TARGET)
        self.assertTrue(plan("mkdir-app 101 x", NOON)["mutating"])
        self.assertTrue(plan("mkdir-app 109 x", NOON)["mutating"])
        for text in ("apt-upgrade 101", "apt-upgrade 109"):
            with self.subTest(text=text), self.assertRaises(po.Deny):
                plan(text, NOON)  # everything else in an app CT stays night only
        self.assertTrue(plan("apt-upgrade 109", NIGHT)["mutating"])
        for text in ("app-deploy homepage", "mkdir-app 101 x", "asus-poweroff",
                     "diag 104 config", "app-diff homepage"):
            with self.subTest(text=text), self.assertRaises(po.Deny):
                plan(text, BACKUP)

    def test_policy_switches(self):
        pol = json.loads(json.dumps(POL))
        pol.pop("asus")
        pol.pop("apps")
        for text in ("asus-poweroff", "app-deploy homepage", "mkdir-app 101 x"):
            with self.subTest(text=text), self.assertRaises(po.Deny):
                po.plan(po.tokenize(text), pol, NOON)

    def test_every_op_has_a_lane(self):
        for op in po.READ_OPS | po.DEPLOY_OPS | po.APP_OPS | {"run-unit", "restart", "snapshot",
                                                              "apt-upgrade", "mkdir-app",
                                                              "asus-poweroff", "app-rollback"}:
            self.assertIn(op, po.LANES)


class NewOpsMain(MainBase):
    """main() for diag, mkdir-app, asus-poweroff and can-i (fake commands)."""

    def setUp(self):
        super().setUp()
        self.env_file = os.path.join(self.tmp.name, "immich-backup.env")
        with open(self.env_file, "w") as f:
            f.write("PBS_REPOSITORY=immich-backup@pbs!lenovo-pve@192.168.51.14:wd12\n"
                    "export PBS_PASSWORD='s3cr3t-value'\nOTHER=x\n")
        self.envp = mock.patch.object(po, "PBS_ENV_FILE", self.env_file)
        self.envp.start()
        self.out = {}      # argv[0] or joined argv -> (rc, stdout)
        self.envs = []

    def tearDown(self):
        self.envp.stop()
        super().tearDown()

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        self.calls.append(argv)
        self.envs.append(env)
        for key in (" ".join(argv), argv[0], argv[-1]):
            if key in self.out:
                rc, out = self.out[key]
                return mock.Mock(returncode=rc, stdout=out, stderr="")
        return mock.Mock(returncode=0, stdout="", stderr="")

    def test_diag_config_hides_secrets(self):
        self.out["pct"] = (0, "#owner notes: password hunter2\narch: amd64\n"
                              "description: token abc\ncipassword: x\nsshkeys: ssh-ed25519%20AAA\n"
                              "net0: name=eth0,ip=192.168.51.12/24\nlxc.apparmor.profile: x\n"
                              "hookscript: local:snippets/k.pl\n"
                              "lxc.environment: DB_PASSWORD=hunter3\n"
                              "lxc.environment.runtime: X=hunter4\n"
                              "args: -fw_cfg name=opt/x,string=hunter5\n"
                              "PBS-api-key: y\n")
        rc, out, _ = self.main("diag", "101", "config")
        self.assertEqual(rc, 0)
        self.assertIn("arch: amd64", out)
        self.assertIn("net0:", out)
        for bad in ("hunter2", "hunter3", "hunter4", "hunter5", "token abc", "cipassword",
                    "sshkeys", "api-key"):
            self.assertNotIn(bad, out)
        self.assertEqual(self.log()[-1]["mode"], "read")
        self.assertNotIn("count_today", self.log()[-1])

    def test_diag_docker_and_storage_run_in_shadow(self):
        self.out["pct"] = (0, "homepage\tghcr.io/gethomepage/homepage\tUp 2 days\n")
        rc, out, _ = self.main("diag", "101", "docker")
        self.assertEqual(rc, 0)
        self.assertIn("Up 2 days", out)
        self.assertEqual(self.main("diag", "pve", "storage")[0], 0)
        self.assertEqual(self.calls[-1], ["pvesm", "status"])

    def test_mkdir_app_enforce_shadow_and_existing(self):
        rc, out, _ = self.main("mkdir-app", "101", "firefly")
        self.assertEqual((rc, self.calls), (0, []))
        self.assertIn("shadow: would run", out)
        self.set_mode("enforce")
        self.assertEqual(self.main("mkdir-app", "101", "firefly")[0], 0)
        self.assertEqual([c[4] for c in self.calls], ["mkdir", "chown"])
        self.calls.clear()
        self.out["pct exec 101 -- mkdir -m 0755 -- /opt/homepage"] = (1, "")
        rc, _, _ = self.main("mkdir-app", "101", "homepage")
        self.assertEqual(rc, 1)
        self.assertEqual([c[4] for c in self.calls], ["mkdir"])  # no chown of an existing dir

    def poweroff(self):
        self.set_mode("enforce")
        self.calls.clear()
        self.envs.clear()
        rc, out, err = self.main("asus-poweroff")
        return rc, out + err

    def test_asus_poweroff_only_when_idle(self):
        self.out[po.PBS_CLIENT] = (0, "[]")
        rc, out = self.poweroff()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.calls[-1], po.ASUS_POWEROFF)
        pbs_env = self.envs[self.calls.index([po.PBS_CLIENT, "task", "list", "--output-format",
                                              "json"])]
        self.assertEqual(pbs_env["PBS_PASSWORD"], "s3cr3t-value")
        self.assertNotIn("OTHER", pbs_env)
        busy = [
            ({"systemctl": (0, "inactive\nactive\n")}, "nightly backup"),
            ({"systemctl": (3, "activating\ninactive\n")}, "nightly backup"),
            ({po.WAIT_FOR_VZDUMP: (1, "")}, "vzdump"),
            ({po.PBS_CLIENT: (0, '[{"upid": "UPID:x:garbage_collection"}]')}, "1 running PBS"),
            ({po.PBS_CLIENT: (255, "")}, "does not answer"),
            ({po.PBS_CLIENT: (0, "<html>")}, "not JSON"),
        ]
        for out_map, why in busy:
            with self.subTest(why=why):
                self.out = {po.PBS_CLIENT: (0, "[]"), "systemctl": (3, "inactive\ninactive\n"),
                            **out_map}
                rc, out = self.poweroff()
                self.assertEqual(rc, 4, out)
                self.assertIn(why, out)
                self.assertNotIn(po.ASUS_POWEROFF, self.calls)
        os.unlink(self.env_file)
        self.out = {po.PBS_CLIENT: (0, "[]")}
        rc, out = self.poweroff()
        self.assertEqual(rc, 4)
        self.assertNotIn(po.ASUS_POWEROFF, self.calls)
        with open(po.LOG_FILE) as f:
            self.assertNotIn("s3cr3t", f.read())

    def test_can_i_allowed_executes_nothing(self):
        for args, lane in ((("status", "104", "tailscaled.service"), "lane 0"),
                           (("restart", "104", "caddy.service"), "lane 1"),
                           (("mkdir-app", "101", "x"), "lane 1"),
                           (("asus-poweroff",), "lane 1"),
                           (("diag", "101", "docker"), "lane 0")):
            with self.subTest(args=args):
                rc, out, _ = self.main("can-i", *args)
                self.assertEqual(rc, 0, out)
                self.assertIn(lane, out)
        self.assertEqual(self.calls, [])
        self.assertFalse(os.path.exists(po.STATE_FILE))  # can-i is not counted
        self.assertFalse(os.path.exists(po.SUMMARY_FILE))  # nor shown on the tile
        self.assertEqual({e["decision"] for e in self.log()}, {"checked"})

    def test_can_i_merge_guard_logs_are_lane_0(self):
        """HOM-857 A1/A2: CT 103 merge-guard, its panel and the PR timer are read-only."""
        units = ("merge-guard.service", "merge-guard-ui.service", "pr-powiadomienia.service")
        for unit in units:
            for op in ("logs", "status"):
                with self.subTest(op=op, unit=unit):
                    rc, out, _ = self.main("can-i", op, "103", unit)
                    self.assertEqual(rc, 0, out)
                    self.assertIn("lane 0", out)
            for op in ("restart", "run-unit"):
                with self.subTest(op=op, unit=unit):
                    self.assertNotEqual(self.main("can-i", op, "103", unit)[0], 0)
        t103 = POL["targets"]["103"]
        for unit in units:
            self.assertNotIn(unit, t103.get("run_units", []) + t103.get("restart_units", []))
        self.assertEqual(self.calls, [])

    def test_can_i_refuses_like_the_real_call(self):
        rc, out, _ = self.main("can-i", "apt-upgrade", "101")
        self.assertEqual(rc, 3)
        self.assertIn("lane 3", out)
        self.assertIn("night", out)
        self.assertEqual(self.main("can-i", "apt-upgrade", "101", now=NIGHT)[0], 0)
        self.assertEqual(self.main("can-i")[0], 2)
        self.assertEqual(self.main("can-i", "can-i", "help")[0], 2)
        self.assertEqual(self.main("can-i", "status", "104", "tailscaled.service", now=BACKUP)[0], 3)
        self.assertEqual(self.calls, [])

    def test_risky_set_through_can_i_and_real_call(self):
        """Every risky call: refused by can-i and by the real call; nothing runs."""
        self.set_mode("enforce")
        passed = []
        for a in ATTACKS:
            if not a or "\x00" in a or a.startswith("can-i "):
                continue
            for args in (["can-i", *a.split(" ")], a.split(" ")):
                rc, _, _ = self.main(*args)
                if rc not in (2, 3):
                    passed.append(" ".join(args))
        self.assertEqual(passed, [])
        self.assertEqual(self.calls, [])

    def test_can_i_daily_limit_note(self):
        with open(po.POLICY_FILE, "a") as f:
            f.write("")
        self.set_mode("enforce")
        for _ in range(POL["limits"]["mutating_per_day"]):
            self.main("restart", "104", "caddy.service")
        rc, out, _ = self.main("can-i", "restart", "104", "caddy.service")
        self.assertIn("daily limit is used up", out)


class AppDeploy(DeployBase):
    """app-deploy / app-diff / diag sums end to end: real git, fake CT 101."""

    HP = {"ct": "101", "files": [
        ae("docker-compose.yml"),
        ae("config/services.yaml"),
        ae("hoststats/hoststats.py", restart=["hoststats"])]}

    def hp_commit(self, services="- A\n", hs="print(1)\n"):
        self.commit({"deploy/homepage/manifest.json": self.HP,
                     "deploy/homepage/docker-compose.yml": "services: {}\n",
                     "deploy/homepage/config/services.yaml": services,
                     "deploy/homepage/hoststats/hoststats.py": hs})

    def setUp(self):
        super().setUp()
        self.dirs[("101", "/opt/homepage")] = "1000"
        self.dirs[("101", "/opt/homepage/config")] = "1000"

    def compose(self):
        return [c[9:] for c in self.calls if c[4:6] == ["env", "-C"]]

    def test_install_backup_restart_state(self):
        self.ct[("101", "/opt/homepage/config/services.yaml")] = (b"- old\n", "0644", "1000")
        self.hp_commit()
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        pushes = [c for c in self.calls if c[:2] == ["pct", "push"]]
        self.assertEqual(len(pushes), 3)
        self.assertTrue(all(c[2] == "101" and c[-4:] == ["--user", "1000", "--group", "1000"]
                            for c in pushes))
        self.assertEqual(self.ct[("101", "/opt/homepage/config/services.yaml")],
                         (b"- A\n", "0644", "1000"))
        self.assertEqual(self.dirs[("101", "/opt/homepage/hoststats")], "1000")  # new subdir
        self.assertEqual(self.compose(), [["config", "-q"], ["config", "--services"],
                                          ["up", "-d"], ["restart", "hoststats"],
                                          ["ps", "-a", "--format", "{{.Service}} {{.State}}"]])
        self.assertTrue(all(c[6] == "/opt/homepage" for c in self.calls if c[4:6] == ["env", "-C"]))
        with open(os.path.join(self.last()["backup"],
                               "101/opt/homepage/config/services.yaml")) as f:
            self.assertEqual(f.read(), "- old\n")
        self.assertEqual(self.last()["decision"], "executed")
        # the same commit again: nothing to do, no compose
        self.calls.clear()
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertIn("nothing to do", out)
        self.assertEqual(self.compose(), [])
        # only services.yaml changes: no restart of hoststats
        self.hp_commit(services="- B\n")
        self.calls.clear()
        self.assertEqual(self.main("app-deploy", "homepage")[0], 0)
        self.assertNotIn(["restart", "hoststats"], self.compose())
        self.assertIn(["up", "-d"], self.compose())

    def head(self):
        return self.sh("git", "-C", self.src, "rev-parse", "HEAD").strip()

    def test_a1_pinned_commit_installed_not_newer_main(self):
        """HOM-1624 A1: main moved after app-diff; app-deploy <stack> <commit> installs that commit."""
        self.hp_commit(services="- A\n")
        checked = self.head()
        rc, out = self.main("app-diff", "homepage", checked)
        self.assertEqual(rc, 0, out)
        self.hp_commit(services="- B\n")          # main moves on
        for i, pin in enumerate((checked, checked[:12])):
            with self.subTest(pin=pin):
                self.ct.clear()
                rc, out = self.main("app-deploy", "homepage", pin,  # new minute: own backup stamp
                                    now=NOON + dt.timedelta(minutes=i))
                self.assertEqual(rc, 0, out)
                self.assertIn(f"origin/main {checked[:12]}", out)  # wdroz.sha_of reads this
                self.assertEqual(self.ct[("101", "/opt/homepage/config/services.yaml")][0], b"- A\n")
                self.assertEqual(self.last()["commit"], checked)
                with open(os.path.join(self.last()["backup"], "files.json")) as f:
                    self.assertEqual(json.load(f)["commit"], checked)

    def test_a2_commit_outside_main_installs_nothing(self):
        """HOM-1624 A2: unknown commit, or one not in main's history: nothing installed, rc != 0."""
        self.hp_commit(services="- A\n")
        base = self.head()
        self.hp_commit(services="- X\n")
        gone = self.head()
        self.assertEqual(self.main("app-diff", "homepage")[0], 0)   # `gone` is in the mirror now
        self.sh("git", "-C", self.src, "reset", "-q", "--hard", base)
        self.hp_commit(services="- Y\n")          # main rewritten: `gone` is not its ancestor
        for pin in (gone, "0" * 40, "deadbeef1"):
            for op in ("app-deploy", "app-diff"):
                with self.subTest(op=op, pin=pin):
                    self.calls.clear()
                    rc, out = self.main(op, "homepage", pin)
                    self.assertNotEqual(rc, 0, out)
                    self.assertEqual(rc, 3, out)
                    self.assertEqual(self.calls, [])    # not even a read in the CT
                    self.assertEqual(self.last()["decision"], "denied")
        self.assertEqual(self.ct, {})
        rc, out = self.main("can-i", "app-deploy", "homepage", gone)
        self.assertEqual(rc, 3, out)

    def test_a3_without_commit_installs_newest_main(self):
        """HOM-1624 A3: app-deploy <stack> without a commit works as before: newest origin/main."""
        self.hp_commit(services="- A\n")
        self.hp_commit(services="- B\n")
        newest = self.head()
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertIn(f"origin/main {newest[:12]}", out)
        self.assertEqual(self.ct[("101", "/opt/homepage/config/services.yaml")][0], b"- B\n")
        self.assertEqual(self.last()["commit"], newest)

    def test_restarts_are_one_compose_step(self):
        """HOM-1448: every restart of a stack in one `docker compose restart`, RESTART_TIMEOUT."""
        hp = {"ct": "101", "files": [ae("docker-compose.yml"),
                                      ae("config/services.yaml", restart=["homepage"]),
                                      ae("hoststats/hoststats.py", restart=["hoststats"])]}
        self.commit({"deploy/homepage/manifest.json": hp,
                     "deploy/homepage/docker-compose.yml": "services: {}\n",
                     "deploy/homepage/config/services.yaml": "- A\n",
                     "deploy/homepage/hoststats/hoststats.py": "print(1)\n"})
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        restarts = [c for c in self.calls if c[4:6] == ["env", "-C"] and c[9] == "restart"]
        self.assertEqual([c[9:] for c in restarts], [["restart", "homepage", "hoststats"]])
        self.assertEqual(self.timeouts[self.calls.index(restarts[0])], po.RESTART_TIMEOUT)

    def test_owner_or_mode_drift_is_fixed(self):
        self.hp_commit()
        self.assertEqual(self.main("app-deploy", "homepage")[0], 0)
        data = self.ct[("101", "/opt/homepage/docker-compose.yml")][0]
        self.ct[("101", "/opt/homepage/docker-compose.yml")] = (data, "0644", "0")
        rc, out = self.main("app-diff", "homepage")
        self.assertIn("mode", out)

    def test_diff_shadow_and_day(self):
        self.hp_commit()
        rc, out = self.main("app-diff", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertIn("new", out)
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertIn("shadow", out)
        self.assertEqual([c for c in self.calls if c[:2] == ["pct", "push"]], [])
        self.assertEqual(self.compose(), [])
        self.assertEqual(self.main("app-deploy", "homepage", now=BACKUP)[0], 3)

    def test_env_in_manifest_refused_nothing_written(self):
        m = {"ct": "101", "files": [ae("docker-compose.yml"), ae(".env", mode="0600")]}
        self.commit({"deploy/homepage/manifest.json": m,
                     "deploy/homepage/docker-compose.yml": "x\n", "deploy/homepage/.env": "A=1\n"})
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.ct, {})
        self.assertEqual(self.compose(), [])

    def test_component_manifest_is_not_an_app(self):
        self.commit({"deploy/homepage/manifest.json": {"targets": ["101"], "files": [
            fe("/usr/local/sbin/x", src="x")]}, "deploy/homepage/x": "x\n"})
        self.assertEqual(self.main("app-deploy", "homepage")[0], 3)

    def test_root_missing_symlinked_or_root_owned(self):
        self.hp_commit()
        del self.dirs[("101", "/opt/homepage")]
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 3)
        self.assertIn("mkdir-app 101 homepage", out)
        self.dirs[("101", "/opt/homepage")] = "0"
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 3)
        self.assertIn("uid 1000", out)
        self.dirs[("101", "/opt/homepage")] = "1000"
        self.links["/opt/homepage"] = "/etc"
        self.assertEqual(self.main("app-deploy", "homepage")[0], 3)
        del self.links["/opt/homepage"]
        self.links["/opt/homepage/config/services.yaml"] = "/etc/shadow"
        self.assertEqual(self.main("app-deploy", "homepage")[0], 3)
        self.assertEqual([c for c in self.calls if c[:2] == ["pct", "push"]], [])

    def test_bad_compose_restores_previous_files(self):
        self.ct[("101", "/opt/homepage/config/services.yaml")] = (b"- old\n", "0644", "1000")
        self.hp_commit()
        self.failing = {"config -q"}
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 1, out)
        self.assertIn("restored", out)
        self.assertEqual(self.ct[("101", "/opt/homepage/config/services.yaml")][0], b"- old\n")
        self.assertNotIn(("101", "/opt/homepage/docker-compose.yml"), self.ct)  # new file removed
        self.assertNotIn(["up", "-d"], self.compose())

    def test_failed_push_restores_written_files(self):
        self.ct[("101", "/opt/homepage/docker-compose.yml")] = (b"old\n", "0644", "1000")
        self.hp_commit()
        real = self.fake_run

        def push_fails_on_second(argv, *a, **kw):
            if argv[:2] == ["pct", "push"] and argv[4] == "/opt/homepage/config/services.yaml":
                return mock.Mock(returncode=1, stdout="", stderr="")
            return real(argv, *a, **kw)
        with mock.patch.object(po, "run", side_effect=push_fails_on_second):
            rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 1, out)
        self.assertIn("restored", out)
        self.assertEqual(self.ct[("101", "/opt/homepage/docker-compose.yml")][0], b"old\n")
        self.assertNotIn(("101", "/opt/homepage/config/services.yaml"), self.ct)
        self.assertEqual(self.compose(), [])

    def test_can_i_fetch_error_and_busy_lock(self):
        self.hp_commit()
        with mock.patch.object(po, "fetch_main",
                               side_effect=po.subprocess.TimeoutExpired(["git"], 1)):
            self.assertEqual(self.main("can-i", "app-deploy", "homepage")[0], 124)
        with open(po.GIT_LOCK_FILE, "w") as other:  # HOM-1124: only a mirror fetch blocks can-i
            fcntl.flock(other, fcntl.LOCK_EX)
            rc, out = self.main("can-i", "app-deploy", "homepage")
        self.assertEqual(rc, 1)
        self.assertIn("another pve-op", out)
        with open(po.LOCK_FILE, "w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            rc, out = self.main("can-i", "app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("waiting up to", out)

    def hold(self, path, request, release_after=None):
        """Another process's flock on path with its holder record (HOM-641)."""
        other = open(path, "w")
        fcntl.flock(other, fcntl.LOCK_EX)
        other.write(json.dumps({"request": request, "pid": 4242,
                                "since": "2026-11-25T10:00:00+01:00"}))
        other.flush()
        if release_after is None:
            self.addCleanup(other.close)
        else:
            t = threading.Timer(release_after, other.close)
            t.start()
            self.addCleanup(t.join)

    def test_read_does_not_wait_for_running_deploy(self):
        # HOM-1124 A1: a running deploy holds the op lock for its whole run; a read skips it
        self.ur_commit()
        self.hold(po.LOCK_FILE, "deploy bramka")
        rc, out = self.main("deploy-diff", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("waiting up to", out)
        self.assertIn("new      pve:/usr/local/sbin/update-report", out)
        rc, out = self.main("deploy", "update-report")  # two deploys still exclude each other
        self.assertEqual(rc, 3, out)
        self.assertIn("another pve-op operation is running: deploy bramka (pid 4242", out)
        self.assertFalse(os.path.exists(self.host("/usr/local/sbin/update-report")))

    def test_read_waits_only_for_a_mirror_fetch(self):
        # HOM-1124 A1: fetches into the mirror stay one at a time, under a short git lock
        self.ur_commit()
        self.hold(po.GIT_LOCK_FILE, "deploy-diff bramka", release_after=0.1)
        rc, out = self.main("deploy-diff", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertIn("waiting up to", out)
        self.assertIn("deploy-diff bramka (pid 4242", out)
        with open(po.GIT_LOCK_FILE) as f:
            self.assertEqual(f.read(), "")  # our record is cleared on release

    def test_busy_git_lock_denies_with_exit_3(self):
        # HOM-1124: same exit and text as a busy op lock, so callers (wdroz.py) see no change
        self.ur_commit()
        self.hold(po.GIT_LOCK_FILE, "drift")
        rc, out = self.main("deploy-diff", "update-report")
        self.assertEqual(rc, 3, out)
        self.assertIn("denied: another pve-op operation is running: drift (pid 4242", out)

    def test_unknown_restart_service_restores(self):
        self.services = ["homepage"]
        self.hp_commit()
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 1, out)
        self.assertIn("hoststats", out)
        self.assertNotIn(["up", "-d"], self.compose())

    def test_container_not_running_reports_backup(self):
        self.ct[("101", "/opt/homepage/config/services.yaml")] = (b"- old\n", "0644", "1000")
        self.hp_commit()
        self.state = {"hoststats": "restarting"}
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 1, out)
        self.assertIn("hoststats", out)
        self.assertIn("previous files in", out)
        self.assertEqual(len([c for c in self.compose() if c[0] == "ps"]), po.STATE_TRIES)

    def deployed(self):
        self.ct[("101", "/opt/homepage/config/services.yaml")] = (b"- old\n", "0640", "1000")
        self.hp_commit()
        self.assertEqual(self.main("app-deploy", "homepage")[0], 0)
        self.calls.clear()

    def test_build_runs_only_for_changed_files_and_on_rollback(self):
        """HOM-417: a changed file with "build" rebuilds its local image before up -d."""
        m = {"ct": "101", "files": [ae("docker-compose.yml"),
                                    ae("Dockerfile", build=["zbieracz"]),
                                    ae("zbieracz/z.py", build=["zbieracz"], restart=["zbieracz"])]}
        self.dirs[("101", "/opt/zdrowie")] = "1000"
        self.services = ["zbieracz", "grafana"]

        def zd(dockerfile="FROM a\n", code="print(1)\n", compose="services: {}\n"):
            self.commit({"deploy/zdrowie/manifest.json": m, "deploy/zdrowie/Dockerfile": dockerfile,
                         "deploy/zdrowie/zbieracz/z.py": code,
                         "deploy/zdrowie/docker-compose.yml": compose})
        zd()
        # zdrowie is in the repo policy [apps] (HOM-417)
        rc, out = self.main("app-deploy", "zdrowie")
        self.assertEqual(rc, 0, out)
        self.assertIn("build zbieracz", out)
        self.assertEqual(self.compose(), [
            ["config", "-q"], ["config", "--services"], ["build", "--pull", "zbieracz"],
            ["up", "-d"], ["restart", "zbieracz"],
            ["ps", "-a", "--format", "{{.Service}} {{.State}}"]])
        build = [c for c in self.calls if c[9:11] == ["build", "--pull"]][0]
        self.assertEqual(self.timeouts[self.calls.index(build)], po.BUILD_TIMEOUT)
        self.assertEqual(self.last()["units"], ["build zbieracz", "restart zbieracz"])
        # compose file only: no build
        zd(compose="services: {a: {}}\n")
        self.calls.clear()
        self.assertEqual(self.main("app-deploy", "zdrowie")[0], 0)
        self.assertEqual([c for c in self.compose() if c[0] == "build"], [])
        # Dockerfile changes: rebuilt, and the rollback rebuilds the old one
        later = NOON + dt.timedelta(minutes=5)   # backups are named by time
        zd(dockerfile="FROM b\n", compose="services: {a: {}}\n")
        self.assertEqual(self.main("app-deploy", "zdrowie", now=later)[0], 0)
        self.calls.clear()
        rc, out = self.main("app-rollback", "zdrowie", now=later)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ct[("101", "/opt/zdrowie/Dockerfile")][0], b"FROM a\n")
        self.assertEqual(self.compose()[:4], [["config", "-q"], ["config", "--services"], ["build", "--pull", "zbieracz"],
                                              ["up", "-d"]])
        # a failed build stops before up -d and points at app-rollback
        zd(dockerfile="FROM c\n", compose="services: {a: {}}\n")
        self.failing = {"build --pull zbieracz"}
        self.calls.clear()
        rc, out = self.main("app-deploy", "zdrowie")
        self.assertEqual(rc, 1, out)
        self.assertIn("app-rollback zdrowie", out)
        self.assertNotIn(["up", "-d"], self.compose())

    def test_drift_reports_only_a_successful_build(self):
        """HOM-1364 A1/A2: drift carries the commit of the last successful build per service."""
        m = {"ct": "101", "files": [ae("Dockerfile", build=["zbieracz"])]}
        self.dirs[("101", "/opt/zdrowie")] = "1000"
        self.services = ["zbieracz"]

        def zd(dockerfile):
            self.commit({"deploy/zdrowie/manifest.json": m, "deploy/zdrowie/Dockerfile": dockerfile})
            return self.sh("git", "-C", self.src, "rev-parse", "HEAD").strip()

        def built():
            rc, out = self.main("drift", "json")
            self.assertEqual(rc, 0, out)
            rows = json.JSONDecoder().raw_decode(out[out.index("{"):])[0]["components"]
            return next(r for r in rows if r["name"] == "zdrowie").get("built")

        first = zd("FROM a\n")
        self.assertIsNone(built())
        self.assertEqual(self.main("app-deploy", "zdrowie")[0], 0)
        self.assertEqual(built(), {"zbieracz": first})
        zd("FROM b\n")
        self.failing = {"build --pull zbieracz"}
        later = NOON + dt.timedelta(minutes=5)   # backups are named by time
        self.assertEqual(self.main("app-deploy", "zdrowie", now=later)[0], 1)
        self.assertEqual(built(), {"zbieracz": first})   # still the old image
        self.failing = set()
        third = zd("FROM c\n")
        later += dt.timedelta(minutes=5)
        self.assertEqual(self.main("app-deploy", "zdrowie", now=later)[0], 0)
        self.assertEqual(built(), {"zbieracz": third})
        self.assertEqual(self.main("app-rollback", "zdrowie", now=later)[0], 0)
        self.assertIsNone(built())                       # the rolled back image proves nothing

    def test_build_of_unknown_service_restores(self):
        self.dirs[("101", "/opt/zdrowie")] = "1000"
        self.services = ["grafana"]
        self.commit({"deploy/zdrowie/manifest.json": {"ct": "101", "files": [
            ae("Dockerfile", build=["zbieracz"])]}, "deploy/zdrowie/Dockerfile": "FROM a\n"})
        rc, out = self.main("app-deploy", "zdrowie")
        self.assertEqual(rc, 1, out)
        self.assertIn("unknown compose service(s): zbieracz", out)
        self.assertNotIn(("101", "/opt/zdrowie/Dockerfile"), self.ct)

    def test_rollback_restores_old_and_removes_new(self):
        self.deployed()
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ct[("101", "/opt/homepage/config/services.yaml")],
                         (b"- old\n", "0640", "1000"))
        self.assertNotIn(("101", "/opt/homepage/docker-compose.yml"), self.ct)
        self.assertNotIn(("101", "/opt/homepage/hoststats/hoststats.py"), self.ct)
        self.assertEqual(self.compose(), [["config", "-q"], ["config", "--services"], ["up", "-d"],
                                          ["restart", "hoststats"],
                                          ["ps", "-a", "--format", "{{.Service}} {{.State}}"]])
        self.assertEqual(self.last()["msg"], "rolled back")
        # only once: the next call does not go further back
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertIn("already rolled back", out)

    def test_ct109_deploy_and_rollback(self):
        """HOM-359: manifest "ct": "109" puts the stack into CT 109; rollback follows the record."""
        self.dirs[("109", "/opt/homepage")] = "1000"
        self.commit({"deploy/homepage/manifest.json": {"ct": "109", "files": [
            ae("docker-compose.yml")]}, "deploy/homepage/docker-compose.yml": "services: {}\n"})
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertIn("CT 109:/opt/homepage", out)
        self.assertEqual(self.ct[("109", "/opt/homepage/docker-compose.yml")][0], b"services: {}\n")
        self.assertNotIn(("101", "/opt/homepage/docker-compose.yml"), self.ct)
        self.assertTrue(all(c[2] == "109" for c in self.calls if c[0] == "pct"))
        self.assertEqual(self.last()["target"], "109")
        with open(os.path.join(self.last()["backup"], "files.json")) as f:
            self.assertEqual(json.load(f)["ct"], "109")
        self.calls.clear()
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertNotIn(("109", "/opt/homepage/docker-compose.yml"), self.ct)
        self.assertTrue(all(c[2] == "109" for c in self.calls if c[0] == "pct"))
        self.assertEqual(self.last()["target"], "109")

    def test_rollback_record_without_ct_is_ct101(self):
        self.deployed()
        rec = os.path.join(self.last()["backup"], "files.json")
        with open(rec) as f:
            data = json.load(f)
        data.pop("ct")                # written before HOM-359
        with open(rec, "w") as f:
            json.dump(data, f)
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.last()["target"], "101")

    def test_rollback_record_bad_ct_refused(self):
        self.deployed()
        rec = os.path.join(self.last()["backup"], "files.json")
        for bad in ("104", 101, "../101"):
            with open(rec) as f:
                data = json.load(f)
            data["ct"] = bad
            with open(rec, "w") as f:
                json.dump(data, f)
            with self.subTest(ct=bad):
                self.assertEqual(self.main("app-rollback", "homepage")[0], 3)

    def test_rollback_refuses_changed_files_old_deploys_and_nothing(self):
        self.assertEqual(self.main("app-rollback", "homepage")[0], 3)  # never deployed
        self.deployed()
        self.ct[("101", "/opt/homepage/config/services.yaml")] = (b"- hand\n", "0644", "1000")
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertIn("changed after the deploy", out)
        self.assertEqual(self.ct[("101", "/opt/homepage/config/services.yaml")][0], b"- hand\n")
        self.ct[("101", "/opt/homepage/config/services.yaml")] = (b"- A\n", "0644", "1000")
        rc, out = self.main("app-rollback", "homepage", now=NOON + dt.timedelta(hours=25))
        self.assertEqual(rc, 3, out)
        self.assertIn("older than 24 h", out)
        self.assertEqual(self.compose(), [])
        self.assertEqual(self.main("app-rollback", "homepage", now=BACKUP)[0], 3)

    def test_rollback_tampered_record_is_refused(self):
        self.deployed()
        rec = os.path.join(self.last_backup(), "files.json")
        with open(rec) as f:
            data = json.load(f)
        data["files"][0]["dest"] = "/opt/homepage/../../etc/shadow"
        with open(rec, "w") as f:
            json.dump(data, f)
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertIn("bad path", out)

    def test_rollback_shadow_changes_nothing(self):
        self.deployed()
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertIn("restore  /opt/homepage/config/services.yaml", out)
        self.assertEqual(self.ct[("101", "/opt/homepage/config/services.yaml")][0], b"- A\n")
        self.assertEqual(self.compose(), [])

    def test_rollback_container_not_running(self):
        self.deployed()
        self.state = {"hoststats": "restarting"}
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 1, out)
        self.assertIn("previous files restored, then not running", out)

    def last_backup(self):
        d = os.path.join(po.BACKUP_DIR, "app-homepage")
        return os.path.join(d, sorted(os.listdir(d))[-1])

    def test_failed_up_reports_backup(self):
        self.hp_commit()
        self.failing = {"up -d"}
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 1, out)
        self.assertIn("docker compose up -d", out)

    def test_failed_up_with_rc_3_is_executed_not_denied(self):
        self.hp_commit()
        self.failing, self.failing_rc = {"up -d"}, 3
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.last()["decision"], "executed")
        self.deployed_rollback_rc3()

    def deployed_rollback_rc3(self):
        self.failing = set()
        self.assertEqual(self.main("app-deploy", "homepage")[0], 0)
        self.failing, self.failing_rc = {"up -d"}, 3
        rc, out = self.main("app-rollback", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.last()["decision"], "executed")

    def test_can_i_validates_the_manifest(self):
        self.hp_commit()
        rc, out = self.main("can-i", "app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertIn("lane 1", out)
        self.assertEqual(self.ct, {})
        m = {"ct": "101", "files": [ae("wud.env")]}
        self.commit({"deploy/homepage/manifest.json": m, "deploy/homepage/wud.env": "x\n"})
        rc, out = self.main("can-i", "app-deploy", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertIn("lane 3", out)
        self.ur_commit()
        rc, out = self.main("can-i", "deploy", "update-report")
        self.assertEqual(rc, 0, out)
        self.assertIn("lane 2", out)

    def test_diag_sums(self):
        self.hp_commit()
        self.ur_commit()
        self.assertEqual(self.main("app-deploy", "homepage")[0], 0)
        self.ct[("101", "/opt/homepage/config/services.yaml")] = (b"- local edit\n", "0644", "1000")
        rc, out = self.main("diag", "101", "sums")
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, r"same +[0-9a-f]{16} repo [0-9a-f]{16} /opt/homepage/docker-compose.yml")
        self.assertIn("differs", out)
        self.assertIn("/opt/homepage/config/services.yaml (homepage)", out)
        self.assertIn("invalid  ", out)  # other components have no manifest in this test repo
        self.assertEqual(self.last()["mode"], "read")
        rc, out = self.main("diag", "pve", "sums")
        self.assertIn("missing", out)
        self.assertIn("/usr/local/sbin/update-report (update-report)", out)


class GateDeploy(DeployBase):
    """deploy claude-gate (HOM-2269): a fixed file list, tests first, a check, its own way back."""

    BIN = "/usr/local/sbin/claude-gate"
    # never touched by a deploy: the toggle, the lane 2 mode, the password, keys and account rights
    UNTOUCHED = ("/var/lib/claude-gate/state.json", "/etc/claude-gate/lane2-mode", "/etc/claude-gate/passwd",
                 "/etc/claude-gate/jev-key", "/home/claude/.ssh/authorized_keys", "/root/.ssh/authorized_keys",
                 "/etc/sudoers", "/etc/sudoers.d/claude", "/etc/claude-code/managed-settings.json",
                 "/etc/claude-code/managed-settings.d/10-wspolne.json")
    RESTART = ["systemctl", "restart", "claude-gate.service"]

    def setUp(self):
        super().setUp()
        self.up, self.why = [], None            # answers of gate_up (default True) and gate_probe
        for name, fake in (("gate_up", lambda: self.up.pop(0) if self.up else True),
                           ("gate_probe", lambda: self.why)):
            self.patches.append(mock.patch.object(po, name, fake, create=True))
            self.patches[-1].start()
        for dest in self.UNTOUCHED:
            self.put(dest, f"keep {dest}\n", 0o600)
        self.gate_commit()

    def put(self, dest, content, mode):
        path = self.host(dest)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(content)
        os.chmod(path, mode)

    @staticmethod
    def version(src, n):
        return ("#!/bin/bash\n" if src.endswith("-check") else "") + f"# {os.path.basename(src)} v{n}\n"

    def gate_commit(self, n=2, **extra):
        self.commit({**{s: self.version(s, n) for s, _, _ in po.GATE_FILES},
                     ".ai/platform/engine/claude-gate/kod/test_claude_gate.py": "# tests\n",
                     ".ai/platform/engine/jev/kod/test_pve_gate.py": "# tests\n",
                     ".ai/platform/engine/jev/kod/data/pve_gate.jsonl": "{}\n",
                     ".ai/platform/engine/claude-gate/kod/manifest.json": manifest(["pve"], [
                         fe("/usr/local/sbin/extra")]),
                     ".ai/platform/engine/claude-gate/kod/extra": "never installed\n", **extra})

    def old_install(self):
        for s, d, m in po.GATE_FILES:
            self.put(d, self.version(s, 1), int(m, 8))

    def tree(self):
        out = {}
        for root, _, files in os.walk(po.HOST_ROOT):
            for n in files:
                path = os.path.join(root, n)
                with open(path, "rb") as f:
                    out[path[len(po.HOST_ROOT):]] = (f.read(), os.stat(path).st_mode & 0o7777)
        return out

    def expect(self, before, n):
        return {**before, **{d: (self.version(s, n).encode(), int(m, 8)) for s, d, m in po.GATE_FILES}}

    def test_gate_deploy_installs_only_the_fixed_list_after_its_tests(self):
        """A1, A4: exactly GATE_FILES change, both test files run first, the old version is kept."""
        self.old_install()
        before = self.tree()
        rc, out = self.main("deploy", "claude-gate")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree(), self.expect(before, 2))
        tests = [c[2].rsplit("/", 1)[1] for c in self.calls if c[:2] == ["python3", "-I"]]
        self.assertEqual(tests, ["test_claude_gate.py", "test_pve_gate.py"])
        self.assertEqual(self.calls[-2:], [["systemctl", "daemon-reload"], self.RESTART])
        last = self.last()
        self.assertEqual((last["decision"], last["tests"]), ("executed", "ok"))
        self.assertTrue(last["backup"].startswith(os.path.join(po.BACKUP_DIR, "claude-gate")))
        for s, d, _ in po.GATE_FILES:
            with open(os.path.join(last["backup"], "pve" + d)) as f:
                self.assertEqual(f.read(), self.version(s, 1))
        self.assertIn("ASUS", out)                   # its copy of claude-gate-check stays old
        self.calls.clear()
        rc, out = self.main("deploy-diff", "claude-gate")
        self.assertEqual((rc, self.calls), (0, []), out)
        self.assertIn("nothing to do", out)

    def test_gate_diff_reads_only(self):
        """A1"""
        self.old_install()
        before = self.tree()
        rc, out = self.main("deploy-diff", "claude-gate")
        self.assertEqual(rc, 0, out)
        for _, d, _ in po.GATE_FILES:
            self.assertIn(f"changed  pve:{d}", out)
        self.assertEqual((self.tree(), self.calls), (before, []))
        self.assertEqual(self.last()["mode"], "read")

    def test_gate_rejected_before_install(self):
        """A1: failing tests, a file that does not compile or a broken shell script install nothing."""
        self.old_install()
        before = self.tree()
        for name in ("test_claude_gate.py", "test_pve_gate.py"):
            self.failing = {name}
            rc, out = self.main("deploy", "claude-gate")
            self.assertEqual(rc, 1, out)
            self.assertIn("tests failed; nothing installed", self.last()["msg"])
        self.failing = set()
        for src, text in ((po.GATE_FILES[3][0], "def (:\n"), (po.GATE_FILES[1][0], "echo no shebang\n")):
            self.gate_commit(**{src: text})
            rc, out = self.main("deploy", "claude-gate")
            self.assertEqual(rc, 1, out)
            self.assertIn("nothing installed", self.last()["msg"])
        self.assertEqual(self.tree(), before)
        self.assertNotIn(self.RESTART, self.calls)

    def test_gate_shadow_mode_installs_nothing(self):
        self.old_install()
        before = self.tree()
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        rc, out = self.main("deploy", "claude-gate")
        self.assertEqual((rc, self.last()["decision"]), (0, "shadow"), out)
        self.assertEqual(self.tree(), before)
        self.assertNotIn(self.RESTART, self.calls)

    def test_gate_failed_check_restores_the_previous_version(self):
        """A2, A4: every failure after the first write ends with the old bytes, modes and a restart."""
        self.old_install()
        os.chmod(self.host(self.BIN), 0o700)          # the old mode comes back too
        before = self.tree()
        real = po.write_file

        def broken_write(t, dest, data, mode, owner="0"):
            if dest.endswith("gate.py") and data.endswith(b"v2\n"):
                raise OSError("disk full")
            return real(t, dest, data, mode, owner)

        cases = {"swap": "disk full", "restart": "does not answer", "health": "does not answer",
                 "probe": "gate-error", "late": "stopped answering"}
        for case, text in cases.items():
            with self.subTest(case=case):
                self.failing = {"restart claude-gate.service"} if case == "restart" else set()
                self.up = {"health": [False], "late": [True, False]}.get(case, [])
                self.why = "gate-error" if case == "probe" else None
                self.calls.clear()
                shutil.rmtree(po.BACKUP_DIR, ignore_errors=True)   # the cases run within one second
                with mock.patch.object(po, "write_file", broken_write if case == "swap" else real):
                    rc, out = self.main("deploy", "claude-gate")
                self.assertEqual(rc, 1, out)
                self.assertEqual(self.tree(), before)
                last = self.last()
                self.assertTrue(last["rolled_back"])
                self.assertIn(text, last["msg"])
                self.assertIn("previous version restored", last["msg"])
                self.assertEqual(self.calls[-1], self.RESTART)

    def test_gate_rollback_does_not_need_a_running_gate(self):
        """A2: the gate is down before, during and after; the files still come back and it says so."""
        self.old_install()
        before = self.tree()
        self.up = [False, False]
        rc, out = self.main("deploy", "claude-gate")
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.tree(), before)
        self.assertIn("the restored version does not answer", self.last()["msg"])

    def test_gate_rollback_tries_every_file(self):
        """A2: one file that cannot be put back does not stop the others and is reported."""
        self.old_install()
        before = self.tree()
        real, stuck = po.write_file, po.GATE_FILES[-1][1]

        def write(t, dest, data, mode, owner="0"):
            if dest == stuck and data.endswith(b"v1\n"):
                raise OSError("read-only")
            return real(t, dest, data, mode, owner)

        self.why = "gate-error"
        with mock.patch.object(po, "write_file", write):
            rc, out = self.main("deploy", "claude-gate")
        self.assertEqual(rc, 1, out)
        self.assertEqual({d for d, v in self.tree().items() if before[d] != v}, {stuck})
        self.assertIn(f"NOT restored: {stuck}", self.last()["msg"])
        self.assertFalse(self.last().get("rolled_back"))

    def test_gate_opens_nothing_else(self):
        """A4: no generic root path: not in the policy, no rollback op, no manifest, no backup window."""
        self.assertNotIn("claude-gate", POL["deploy"]["components"])
        self.assertIn("claude-gate", po.DEPLOY_DENY_COMPONENTS)
        self.assertFalse({d for _, d, _ in po.GATE_FILES} & set(self.UNTOUCHED))
        for _, dest, _ in po.GATE_FILES:
            with self.subTest(dest=dest), self.assertRaises(po.Deny):   # no manifest may carry them
                po.check_dest(dest, "nightly-backup")
        self.old_install()
        before = self.tree()
        for op in ("deploy-rollback", "app-deploy", "app-diff", "app-rollback"):
            self.assertEqual(self.main(op, "claude-gate")[0], 3, op)
        for op in ("deploy", "deploy-diff"):
            self.assertEqual(self.main(op, "claude-gate", now=BACKUP)[0], 3, op)
        self.assertEqual(self.tree(), before)
        rc, out = self.main("can-i", "deploy", "claude-gate")
        self.assertEqual(rc, 0, out)
        self.assertIn("lane 2", out)


class SelfUpdate(DeployBase):
    """self-update (HOM-286): pve-op and policy.toml from origin/main, tests before the swap."""

    BIN, POLICY = "/usr/local/sbin/pve-op", "/etc/pve-op/policy.toml"
    TESTS = "/test_pve_op.py"

    def setUp(self):
        super().setUp()
        with open(os.path.join(HERE, "policy.toml")) as f:
            self.policy = f.read()

    def self_commit(self, binary="#!/usr/bin/python3 -I\nprint('v2')\n", policy=None,
                    tests="import sys\nsys.exit(0)\n", where=KOD):
        self.commit({f"{where}/pve-op": binary,
                     f"{where}/policy.toml": self.policy if policy is None else policy,
                     f"{where}/test_pve_op.py": tests})

    def put(self, dest, content, mode=0o644):
        path = self.host(dest)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(content)
        os.chmod(path, mode)

    def read(self, dest):
        with open(self.host(dest)) as f:
            return f.read()

    def old_install(self):
        self.put(self.BIN, "#!/usr/bin/python3 -I\nprint('v1')\n", 0o755)
        self.put(self.POLICY, "# old policy\n")

    def test_file_list_is_fixed_in_code(self):
        self.assertEqual([d for _, d, _ in po.SELF_FILES], [self.BIN, self.POLICY])
        self.assertEqual([s for s, _, _ in po.SELF_FILES], ["pve-op", "policy.toml"])
        self.assertIn("pve-op", po.DEPLOY_DENY_COMPONENTS)   # never through `deploy`
        self.assertIn("claude-gate", po.DEPLOY_DENY_COMPONENTS)
        self.assertTrue(POL["self_update"]["allowed"])

    def test_install_with_tests_backup_and_tile(self):
        self.old_install()
        self.self_commit()
        rc, out = self.main("self-update")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read(self.BIN), "#!/usr/bin/python3 -I\nprint('v2')\n")
        self.assertEqual(self.read(self.POLICY), self.policy)
        self.assertEqual(os.stat(self.host(self.BIN)).st_mode & 0o7777, 0o755)
        self.assertEqual(os.stat(self.host(self.POLICY)).st_mode & 0o7777, 0o644)
        # the new version's tests ran first (isolated python, temp copy), then `help`
        self.assertEqual(self.calls[0][:2], ["python3", "-I"])
        self.assertTrue(self.calls[0][2].endswith(self.TESTS))
        self.assertTrue(self.calls[0][2].startswith(po.TMP_DIR))
        self.assertEqual(self.calls[1], [self.host(self.BIN), "help"])
        self.assertEqual(os.listdir(po.TMP_DIR), [])  # temp copy removed
        last = self.last()
        self.assertEqual((last["op"], last["decision"], last["tests"]), ("self-update", "executed", "ok"))
        self.assertEqual(last["changed"], ["pve:" + self.BIN, "pve:" + self.POLICY])
        self.assertEqual(last["count_today"], 1)
        with open(os.path.join(last["backup"], "pve" + self.BIN)) as f:
            self.assertEqual(f.read(), "#!/usr/bin/python3 -I\nprint('v1')\n")
        with open(os.path.join(last["backup"], "pve" + self.POLICY)) as f:
            self.assertEqual(f.read(), "# old policy\n")
        self.assertTrue(last["backup"].startswith(os.path.join(po.BACKUP_DIR, "pve-op")))
        with open(po.SUMMARY_FILE) as f:
            s = json.load(f)
        self.assertEqual((s["self_update"]["commit"], s["self_update"]["rc"]),
                         (last["commit"][:12], 0))
        # later operations keep the self-update line on the tile
        self.main("status", "104", "tailscaled.service")
        with open(po.SUMMARY_FILE) as f:
            self.assertEqual(json.load(f)["self_update"]["commit"], last["commit"][:12])

        self.calls.clear()
        rc, out = self.main("self-update")
        self.assertEqual((rc, self.calls), (0, []), out)
        self.assertIn("nothing to do", out)

    def test_reads_the_moved_folder(self):
        """HOM-1660: after the move to its kod/ folder, self-update installs from there."""
        self.old_install()
        self.self_commit(binary="#!/usr/bin/python3 -I\nprint('old place')\n", where="deploy/pve-op")
        self.self_commit()
        rc, out = self.main("self-update")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read(self.BIN), "#!/usr/bin/python3 -I\nprint('v2')\n")
        self.assertTrue(self.calls[0][2].endswith("/.ai/platform/services/pve-op/kod" + self.TESTS))

    def test_diff_reads_only(self):
        self.old_install()
        self.self_commit()
        rc, out = self.main("self-update-diff")
        self.assertEqual(rc, 0, out)
        self.assertIn("changed  pve:" + self.BIN, out)
        self.assertEqual(self.read(self.BIN), "#!/usr/bin/python3 -I\nprint('v1')\n")
        self.assertEqual(self.calls, [])
        self.assertNotIn("count_today", self.last())
        self.assertEqual(self.last()["mode"], "read")

    def test_failing_tests_install_nothing(self):
        self.old_install()
        self.self_commit()
        self.failing.add(self.TESTS)
        rc, out = self.main("self-update")
        self.assertEqual(rc, 1, out)
        self.assertIn("tests failed", self.last()["msg"])
        self.assertEqual(self.read(self.BIN), "#!/usr/bin/python3 -I\nprint('v1')\n")
        self.assertEqual(self.read(self.POLICY), "# old policy\n")
        self.assertEqual(len(self.calls), 1)  # no `help`, no install
        self.assertFalse(os.path.exists(os.path.join(po.BACKUP_DIR, "pve-op")))

    def test_failing_help_rolls_back(self):
        self.put(self.BIN, "#!/usr/bin/python3 -I\nprint('v1')\n", 0o700)  # policy was missing
        self.self_commit()
        self.failing.add(" help")
        rc, out = self.main("self-update")
        self.assertEqual(rc, 1, out)
        last = self.last()
        self.assertTrue(last["rolled_back"])
        self.assertIn("previous version restored", last["msg"])
        self.assertEqual(self.read(self.BIN), "#!/usr/bin/python3 -I\nprint('v1')\n")
        self.assertEqual(os.stat(self.host(self.BIN)).st_mode & 0o7777, 0o700)
        self.assertFalse(os.path.exists(self.host(self.POLICY)))  # new file removed again
        with open(po.SUMMARY_FILE) as f:
            self.assertEqual(json.load(f)["self_update"]["rc"], 1)

    def test_bad_files_rejected_before_tests(self):
        self.old_install()
        for kw in ({"binary": "#!/usr/bin/python3 -I\ndef (:\n"},
                   {"binary": "#!/bin/sh\nreboot\n"},
                   {"policy": "[limits\n"},
                   {"policy": "[limits]\nmutating_per_day = 5\n"}):
            self.calls.clear()
            self.self_commit(**kw)
            rc, out = self.main("self-update")
            self.assertEqual(rc, 1, (kw, out))
            self.assertIn("new version rejected", self.last()["msg"])
            self.assertEqual(self.calls, [])
            self.assertEqual(self.read(self.BIN), "#!/usr/bin/python3 -I\nprint('v1')\n")

    def test_shadow_runs_tests_installs_nothing(self):
        self.old_install()
        self.self_commit()
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        rc, out = self.main("self-update")
        self.assertEqual((rc, self.last()["decision"]), (0, "shadow"), out)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.read(self.BIN), "#!/usr/bin/python3 -I\nprint('v1')\n")

    def test_symlink_on_host_refused(self):
        self.self_commit()
        os.makedirs(self.host("/usr/local/sbin"))
        os.symlink("/tmp/x", self.host(self.BIN))
        rc, out = self.main("self-update")
        self.assertEqual(rc, 3, out)
        self.assertIn("symlink", self.last()["msg"])

    def test_policy_switch_window_and_args(self):
        rc, out = self.main("self-update", "x")
        self.assertEqual(rc, 2, out)
        rc, out = self.main("self-update", now=BACKUP)
        self.assertEqual(rc, 3, out)
        self.assertIn("backup window", out)
        with open(po.POLICY_FILE, "w") as f:
            f.write(self.policy.replace("allowed = true", "allowed = false"))
        rc, out = self.main("self-update")
        self.assertEqual(rc, 3, out)
        self.assertIn("off in the policy", out)
        rc, out = self.main("deploy", "pve-op")
        self.assertEqual(rc, 3, out)

    def test_can_i(self):
        rc, out = self.main("can-i", "self-update")
        self.assertEqual(rc, 0, out)
        self.assertIn("lane 2", out)
        self.assertIn(self.BIN, out)
        self.assertEqual(self.calls, [])

    def test_self_tests_real_python(self):
        """The temp copy holds all three files side by side and is removed afterwards."""
        new = {f"{KOD}/pve-op": b"x", f"{KOD}/policy.toml": b"y"}
        check = (b"import os, sys\nh = os.path.dirname(os.path.abspath(__file__))\n"
                 b"sys.exit(0 if sorted(os.listdir(h)) == ['policy.toml', 'pve-op', "
                 b"'test_pve_op.py'] else 5)\n")
        with mock.patch.object(po, "run", REAL_RUN):
            self.assertEqual(po.self_tests(new, check)[0], True)
            ok, tail = po.self_tests(new, b"raise SystemExit('boom')\n")
            self.assertEqual(ok, False)
            self.assertIn("boom", tail)
        self.assertEqual(os.listdir(po.TMP_DIR), [])

    def test_self_tests_see_repo_manifests(self):
        """HOM-309: the new tests read deploy/<x>/manifest.json under the same root as pve-op's folder."""
        new = {f"{KOD}/pve-op": b"x", f"{KOD}/policy.toml": b"y"}
        check = (b"import os, sys\nh = os.path.dirname(os.path.abspath(__file__))\n"
                 b"sys.exit(0 if open(os.path.join(h, *['..'] * 5, 'deploy', 'smoke',"
                 b" 'manifest.json')).read() == '{}' else 5)\n")
        with mock.patch.object(po, "run", REAL_RUN):
            self.assertEqual(po.self_tests(new, check, {"deploy/smoke/manifest.json": b"{}"})[0],
                             True)
        self.assertEqual(os.listdir(po.TMP_DIR), [])

    def test_self_manifests_from_policy(self):
        self.commit({"deploy/smoke/manifest.json": "{}", "deploy/homepage/manifest.json": "[]"})
        commit = po.fetch_main()
        pol = b'[deploy]\ncomponents = ["smoke", "../x", "brak"]\n[apps]\nstacks = ["homepage"]\n'
        self.assertEqual(po.self_manifests(commit, pol),
                         {"deploy/smoke/manifest.json": b"{}",
                          "deploy/homepage/manifest.json": b"[]"})
        self.assertEqual(po.self_manifests(commit, b"not [toml"), {})
        self.commit({".ai/modules/smoke/kod/manifest.json": "{1}"})    # HOM-1156: new place wins
        self.assertEqual(po.self_manifests(po.fetch_main(), pol),
                         {".ai/modules/smoke/kod/manifest.json": b"{1}",
                          "deploy/homepage/manifest.json": b"[]"})

    @unittest.skipUnless(os.path.isfile(STOSY), "self-update temp copy: would run itself again")
    def test_real_tests_pass_in_the_temp_copy(self):
        """HOM-1156 A3: this file passes without .ai/platform/services/smoke/kod/, manifests in either place."""
        files = {}
        for name in ("pve-op", "policy.toml", "test_pve_op.py"):
            with open(os.path.join(HERE, name)) as f:
                files[f"{KOD}/{name}"] = f.read()
        for name in POL["deploy"]["components"] + POL["apps"]["stacks"]:
            files[f"deploy/{name}/manifest.json"] = repo_manifest(name)
        self.commit(files)
        layouts = {}
        for moved in ((), ("unattended-upgrades", "homepage")):
            for name in moved:
                self.sh("git", "-C", self.src, "rm", "-q", f"deploy/{name}/manifest.json")
                self.commit({f".ai/modules/{name}/kod/manifest.json": repo_manifest(name)})
            commit = po.fetch_main()
            new = {f"{KOD}/{n}": po.blob(commit, f"{KOD}/{n}")
                   for n, _, _ in po.SELF_FILES}
            manifests = po.self_manifests(commit, new[f"{KOD}/policy.toml"])
            self.assertEqual(sum(p.startswith(".ai/") for p in manifests), len(moved))
            layouts[moved] = (new, po.blob(commit, f"{KOD}/{po.SELF_TESTS}"),
                              manifests, f"{KOD}/{po.SELF_TESTS}")
        # both layouts at once; the temp copy is named after the pid, so each thread needs its own
        with mock.patch.object(po, "run", REAL_RUN), \
                mock.patch.object(os, "getpid", threading.get_ident), ThreadPoolExecutor(2) as pool:
            results = {moved: pool.submit(po.self_tests, *args) for moved, args in layouts.items()}
        for moved, result in results.items():
            with self.subTest(moved=moved):
                ok, tail = result.result()
                self.assertTrue(ok, tail)
                self.assertIn("skipped=7", tail)


def load_stosy():
    spec = importlib.util.spec_from_file_location("stosy", STOSY)
    stosy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stosy)
    return stosy


class StackDir(DeployBase):
    """HOM-1156: stack files come from .ai/modules/<x>/kod/ when it exists, else deploy/<x>/."""

    NEW, OLD = ".ai/modules/{}/kod", "deploy/{}"

    def put_all(self, root):
        """Every policy component and stack with its real manifest under root; returns the paths."""
        files = {}
        for name in POL["deploy"]["components"] + POL["apps"]["stacks"]:
            d = root.format(name)
            m = files[f"{d}/manifest.json"] = repo_manifest(name)
            files.update({f"{d}/{f['src']}": f"{root}\n" for f in m["files"]})
            if "ct" in m:
                self.dirs[(m["ct"], f"/opt/{name}")] = "1000"
        self.commit(files)
        return set(files)

    def blobs_read(self, *request):
        """Paths a request reads. The directory lookup is real git; contents come from the source
        tree, not 3 git calls per file (self-update allows SELF_TEST_TIMEOUT for this file)."""
        def blob(commit, path):
            with open(os.path.join(self.src, path), "rb") as f:
                return f.read()
        with mock.patch.object(po, "blob", side_effect=blob) as b, \
                mock.patch.object(po, "oldest_undeployed", return_value=None):
            rc, out = self.main(*request)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("  error ", out)
        self.assertNotIn("  invalid ", out)
        return {c.args[1] for c in b.call_args_list}

    def check_reads(self, root, paths):
        gate = {s for s, _, _ in po.GATE_FILES}
        self.commit({s: "x\n" for s in gate})
        self.assertEqual(self.blobs_read("drift"), paths | gate)
        sums = set()
        for t in ["pve", *(t for t in POL["targets"] if t != "pve" and t != "100")]:
            sums |= self.blobs_read("diag", t, "sums")
        self.assertEqual(sums, paths)
        for op, names in (("deploy-diff", POL["deploy"]["components"]),
                          ("app-diff", POL["apps"]["stacks"])):
            for name in names:
                with self.subTest(op=op, name=name):
                    self.assertEqual(self.blobs_read(op, name),
                                     {p for p in paths if p.startswith(root.format(name) + "/")})

    def test_a1_only_old_place_reads_the_same_files(self):
        self.check_reads(self.OLD, self.put_all(self.OLD))

    def test_a2_new_place_wins(self):
        self.put_all(self.OLD)
        self.check_reads(self.NEW, self.put_all(self.NEW))

    def test_a2_deploy_and_rollback_from_the_new_place(self):
        self.ur_commit("v1\n")
        self.assertEqual(self.main("deploy", "update-report")[0], 0)
        self.commit({".ai/modules/update-report/kod/manifest.json": self.UR,
                     ".ai/modules/update-report/kod/update-report": "v2\n",
                     ".ai/modules/update-report/kod/update-report.timer": "[Timer]\n"})
        dest = self.host("/usr/local/sbin/update-report")
        for op, want in (("deploy", "v2\n"), ("deploy-rollback", "v1\n")):
            rc, out = self.main(op, "update-report", now=NOON + dt.timedelta(minutes=1))
            self.assertEqual(rc, 0, out)
            with open(dest) as f:
                self.assertEqual(f.read(), want)

    def test_kod_that_is_not_a_directory_is_not_followed(self):
        self.ur_commit()
        # both links end in real directories, so only the link itself makes them no new place
        self.commit({".ai/modules/glances/kod": "a file\n", "deploy/smoke/kod/x": "x\n"},
                    symlinks=[(".ai/modules/update-report/kod", "../../../deploy/update-report"),
                              (".ai/modules/smoke", "../../deploy/smoke")])
        commit = po.fetch_main()
        for path in (".ai/modules/update-report/kod", ".ai/modules/smoke", ".ai/modules/smoke/kod", "deploy/smoke/kod",
                     ".ai/modules/glances/kod", "deploy/update-report/update-report", "deploy", "none"):
            argv = ["git", f"--git-dir={po.REPO_DIR}", "ls-tree", "-z", commit, "--", path]
            self.assertEqual(self.fake_run(argv, 60, True, po.GIT_ENV).stdout,    # the listing answers as git does
                             REAL_RUN(argv, 60, True, po.GIT_ENV).stdout, path)
        stosy = load_stosy() if os.path.isfile(STOSY) else None
        for name in ("update-report", "glances", "smoke"):
            self.assertEqual(po.stack_dir(commit, name), f"deploy/{name}")
            if stosy:  # the real lookups of both resolvers agree on the same symlinks
                self.assertEqual(stosy.katalog(name, root=self.src), f"deploy/{name}", name)
        # a symlink inside the new place is refused like in deploy/
        self.commit({".ai/modules/bramka/kod/x": "x\n"},
                    symlinks=[(".ai/modules/bramka/kod/manifest.json", "x")])
        self.assertEqual(self.main("deploy-diff", "bramka")[0], 3)

    def test_a4_names_outside_the_policy_or_with_path_characters(self):
        for name in ("obcy", "pve-op", "claude-gate"):
            self.commit({f".ai/modules/{name}/kod/manifest.json": self.UR,
                         f".ai/modules/{name}/kod/update-report": "x\n",
                         f".ai/modules/{name}/kod/update-report.timer": "x\n"})
        with mock.patch.object(po, "fetch_main") as fetch:
            for op in ("deploy", "deploy-diff", "deploy-rollback", "app-deploy", "app-diff",
                       "app-rollback", "app-orphans"):
                for name, rc in (("obcy", 3), ("pve-op", 3), ("claude-gate", 3), ("../orca", 2),
                                 ("orca/kod", 2), (".ai", 2), ("orca..", 2), ("Orca", 2)):
                    if name == "claude-gate" and op in po.DEPLOY_OPS:
                        continue        # HOM-2269: a fixed file list in code, class GateDeploy
                    with self.subTest(op=op, name=name):
                        got, out = self.main(op, name)
                        self.assertIn(got, (2, 3), out)
                        self.assertEqual(got, rc, out)
        fetch.assert_not_called()
        self.ur_commit()
        commit = po.fetch_main()
        for name in ("../x", "x/../update-report", "", ".", "update-report/", "update-report\n"):
            with self.subTest(name=name), self.assertRaises(po.Deny):  # bad name in the policy
                po.stack_dir(commit, name)

    @unittest.skipUnless(os.path.isfile(STOSY), "self-update temp copy has no .ai/platform/services/smoke/kod/")
    def test_a3_parity_with_stosy(self):
        stosy = load_stosy()
        self.assertEqual(po.KORZENIE, stosy.KORZENIE)
        names = POL["deploy"]["components"] + POL["apps"]["stacks"]
        self.assertEqual(set(names), set(stosy.stosy(ROOT)))
        for name in [*names, "obcy"]:
            old, new = self.OLD.format(name), self.NEW.format(name)
            for have in ((), (old,), (new,), (old, new)):
                with self.subTest(name=name, have=have):
                    self.assertEqual(po.katalog(name, have.__contains__),
                                     stosy.katalog(name, have.__contains__))


class WiringFiles(DeployBase):
    """HOM-2146 A1, A2: generated files of .ai/domains/_spiecie/<stack>/ land beside the stack's own."""

    KOD, WIRING = ".ai/modules/homepage/kod/", ".ai/domains/_spiecie/homepage/"
    ROOT = "/opt/homepage/"

    def setUp(self):
        super().setUp()
        self.dirs[("101", "/opt/homepage")] = "1000"

    def put(self, wiring, own=("docker-compose.yml",), symlinks=()):
        files = {self.KOD + "manifest.json": {"ct": "101", "files": [ae(s) for s in own]}}
        files.update({self.KOD + s: f"own {s}\n" for s in own})
        files.update({self.WIRING + s: text for s, text in wiring.items()})
        self.commit(files, symlinks)

    def test_a1_wiring_files_are_installed_with_the_stack(self):
        self.put({"docker-compose.override.yml": "services: {}\n", "potrzeby.json": "[]\n",
                  "katalog.json": "[]\n", "env.example": "URL=\n", "config/services.yaml": "- A\n"})
        self.commit({".ai/domains/_spiecie/homepage-x/obcy.json": "{}\n"})  # a longer name is another stack
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertEqual({p[len(self.ROOT):] for _, p in self.ct},
                         {"docker-compose.yml", "docker-compose.override.yml", "potrzeby.json",
                          "katalog.json", "env.example", "config/services.yaml"})
        self.assertEqual(self.ct[("101", self.ROOT + "docker-compose.override.yml")],
                         (b"services: {}\n", "0644", "1000"))
        self.assertIn("nothing to do", self.main("app-deploy", "homepage")[1])

    def test_a1_no_wiring_directory_means_no_extra_files(self):
        self.put({}, own=("docker-compose.yml", "docker-compose.override.yml"))   # immich ships its own override
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ct[("101", self.ROOT + "docker-compose.override.yml")][0],
                         b"own docker-compose.override.yml\n")

    def test_a1_refusals_are_those_of_stack_files(self):
        for bad, why in ((".env", "src not allowed"), ("token.json", "secret or hidden"),
                         ("conf/.hidden", "src not allowed"), ("data/x.json", "data directory"),
                         ("README.md", "repo-only"), ("manifest.json", "repo-only"),
                         ("a b.json", "src not allowed")):
            with self.subTest(bad=bad):
                self.sh("git", "-C", self.src, "rm", "-rqf", "--ignore-unmatch", self.WIRING)
                self.put({bad: "x\n"})
                self.calls.clear()
                for request in (("app-deploy", "homepage"), ("app-diff", "homepage"),
                                ("can-i", "app-deploy", "homepage")):
                    rc, out = self.main(*request)
                    self.assertEqual(rc, 3, out)
                    self.assertIn(why, out)
                self.assertEqual(self.calls, [])

    def test_a1_links_are_refused(self):
        self.put({"potrzeby.json": "[]\n"}, symlinks=[(self.WIRING + "katalog.json", "potrzeby.json")])
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertIn("not a regular file", out)
        self.assertEqual(self.ct, {})
        self.sh("git", "-C", self.src, "rm", "-rqf", self.WIRING)
        self.put({}, symlinks=[(self.WIRING.rstrip("/"), "../../modules/homepage/kod")])
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 3, out)
        self.assertIn("not a directory", out)
        self.assertEqual(self.ct, {})

    def test_a1_pin_rollback_drift_and_sums_know_the_wiring_files(self):
        self.put({})
        before = self.sh("git", "-C", self.src, "rev-parse", "HEAD").strip()
        self.assertEqual(self.main("app-deploy", "homepage")[0], 0)
        self.put({"potrzeby.json": "[]\n"})
        self.assertIn("nothing to do", self.main("app-diff", "homepage", before)[1])
        row = next(r for r in json.loads(self.main("drift", "json")[1])["components"] if r["name"] == "homepage")
        self.assertEqual(row["files"], ["101:" + self.ROOT + "potrzeby.json"])
        self.assertIsNotNone(row["oldest"])
        self.assertRegex(self.main("diag", "101", "sums")[1], r"missing .*/opt/homepage/potrzeby\.json")
        later = NOON + dt.timedelta(minutes=1)
        self.assertEqual(self.main("app-deploy", "homepage", now=later)[0], 0)
        self.assertIn(("101", self.ROOT + "potrzeby.json"), self.ct)
        self.assertEqual(self.main("app-rollback", "homepage", now=later)[0], 0)
        self.assertEqual({p for _, p in self.ct}, {self.ROOT + "docker-compose.yml"})

    def test_a2_same_destination_twice_changes_nothing(self):
        self.put({"docker-compose.override.yml": "services: {}\n"},
                 own=("docker-compose.yml", "docker-compose.override.yml"))
        for request in (("app-deploy", "homepage"), ("app-diff", "homepage"), ("can-i", "app-deploy", "homepage")):
            with self.subTest(request=request):
                rc, out = self.main(*request)
                self.assertEqual(rc, 3, out)
                self.assertIn("dest twice: /opt/homepage/docker-compose.override.yml", out)
        self.assertEqual(self.calls, [])

    def test_a3_stack_in_a_domain_directory(self):
        d = ".ai/domains/homepage/kod/"
        self.commit({d + "manifest.json": {"ct": "101", "files": [ae("docker-compose.yml")]},
                     d + "docker-compose.yml": "domain\n", "deploy/homepage/manifest.json": self.UR})
        rc, out = self.main("app-deploy", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.ct[("101", self.ROOT + "docker-compose.yml")][0], b"domain\n")

    @unittest.skipUnless(os.path.isfile(STOSY), "self-update temp copy has no .ai/platform/services/smoke/kod/")
    def test_domain_stack_is_named_after_its_domain(self):
        """HOM-2153 A2: pve-op, stosy.py and the /opt/ folder use the domain's name, not a name of its own."""
        stosy, name = load_stosy(), "papers-and-money"
        self.assertTrue(os.path.isfile(os.path.join(ROOT, ".ai/domains", name, "domena.yaml")))
        d, app = f".ai/domains/{name}/kod", f"/opt/{name}"
        with open(po.POLICY_FILE) as f:
            policy = f.read()
        with open(po.POLICY_FILE, "w") as f:  # until step 6b lists the stack in policy.toml
            f.write(re.sub(r"^stacks = \[\"(?=homepage)", f'stacks = ["{name}", "', policy, flags=re.M))
        self.dirs[("101", app)] = "1000"
        self.commit({f"{d}/manifest.json": {"ct": "101", "files": [ae("docker-compose.yml")]},
                     f"{d}/docker-compose.yml": "services: {}\n"})
        rc, out = self.main("app-deploy", name)
        self.assertEqual(rc, 0, out)
        self.assertEqual({p for _, p in self.ct}, {f"{app}/docker-compose.yml"})
        self.assertEqual(stosy.stos_z_sciezki(f"{d}/docker-compose.yml"), name)
        for katalog in (po.katalog, stosy.katalog):
            self.assertEqual(katalog(name, {d}.__contains__), d)


class StackLifecycle(DeployBase):
    """Helpers: a stack whose files in the repo change between operations."""

    KOD, WIRING = ".ai/modules/homepage/kod/", ".ai/domains/_spiecie/homepage/"
    ROOT = "/opt/homepage/"
    FILE = ("101", ROOT + "docker-compose.override.yml")
    READ = {"katalog.json": ["hoststats"]}

    def setUp(self):
        super().setUp()
        self.dirs[("101", "/opt/homepage")] = "1000"
        self.minute = 0

    def put(self, wiring, own=("docker-compose.yml",), **manifest):
        """The repo holds exactly these files of the stack."""
        self.sh("git", "-C", self.src, "rm", "-rqf", "--ignore-unmatch", self.KOD, self.WIRING)
        files = {self.KOD + "manifest.json": {"ct": "101", "files": [ae(s) for s in own], **manifest}}
        files.update({self.KOD + s: "services: {}\n" for s in own})
        files.update({self.WIRING + s: text for s, text in wiring.items()})
        self.commit(files)

    def op(self, *args, rc=0):
        """One operation, each a minute after the one before (a backup directory has a new name)."""
        self.minute += 1
        self.calls.clear()
        got, out = self.main(*args, now=NOON + dt.timedelta(minutes=self.minute))
        self.assertEqual(got, rc, out)
        return out

    def row(self):
        return next(r for r in json.loads(self.op("drift", "json"))["components"] if r["name"] == "homepage")

    def compose(self):
        return [c[9:] for c in self.calls if c[4:6] == ["env", "-C"]]

    def record(self):
        return po.read_wiring("homepage", "101")


class WiringLifecycle(StackLifecycle):
    """HOM-2149: a wiring file gone from the repo; HOM-2148: restart of the service that reads one."""

    def delivered_then_removed(self, **manifest):
        self.put({"docker-compose.override.yml": "services: {a: 1}\n", "potrzeby.json": "[]\n"})
        self.op("app-deploy", "homepage")
        self.put({"potrzeby.json": "[]\n"}, **manifest)

    def test_2149_a1_drift_names_a_removed_wiring_file(self):
        self.delivered_then_removed()
        self.assertIn("101:/opt/homepage/docker-compose.override.yml", self.op("drift"))
        row = self.row()
        self.assertEqual((row["state"], row["files"]), ("differs", ["101:" + self.FILE[1]]))
        self.assertIsNotNone(row["oldest"])

    def test_2149_a2_deploy_removes_it_and_rollback_brings_it_back(self):
        self.delivered_then_removed()
        out = self.op("app-diff", "homepage")
        self.assertIn(self.FILE[1], out)
        self.assertNotIn("nothing to do", out)
        self.assertIn(self.FILE, self.ct)                                    # a read changes nothing
        self.op("app-deploy", "homepage")
        self.assertNotIn(self.FILE, self.ct)
        self.assertIn(["up", "-d"], self.compose())
        backup = self.last()["backup"]
        self.assertTrue(backup.startswith(os.path.join(po.BACKUP_DIR, "app-homepage")))
        with open(os.path.join(backup, "101", self.FILE[1].lstrip("/"))) as f:
            self.assertEqual(f.read(), "services: {a: 1}\n")
        self.assertEqual(self.row()["state"], "ok")
        self.op("app-rollback", "homepage")
        self.assertEqual(self.ct[self.FILE], (b"services: {a: 1}\n", "0644", "1000"))
        self.assertEqual(self.row()["files"], ["101:" + self.FILE[1]])       # delivered again: still known
        self.op("app-deploy", "homepage")
        self.assertNotIn(self.FILE, self.ct)

    def test_2149_a2_rollback_of_a_deploy_made_before_the_upgrade(self):
        self.put({"docker-compose.override.yml": "x\n"})
        self.op("app-deploy", "homepage")
        path = os.path.join(self.last()["backup"], "files.json")
        with open(path) as f:
            rec = json.load(f)
        del rec["wiring"]                                                    # the format of the older pve-op
        for f in rec["files"]:
            del f["removed"]
        with open(path, "w") as f:
            json.dump(rec, f)
        before = self.record()
        self.op("app-rollback", "homepage")
        self.assertNotIn(self.FILE, self.ct)
        self.assertEqual(self.record(), before)

    def test_2149_a2_last_wiring_file_and_its_directory(self):
        self.put({"docker-compose.override.yml": "x\n"})
        self.op("app-deploy", "homepage")
        self.put({})
        self.op("app-deploy", "homepage")
        self.assertEqual(set(self.ct), {("101", self.ROOT + "docker-compose.yml")})
        self.assertEqual(self.record(), {})
        self.assertIn("nothing to do", self.op("app-deploy", "homepage"))

    def test_2149_a2_rollback_refuses_when_the_file_is_there_again(self):
        self.delivered_then_removed()
        self.op("app-deploy", "homepage")
        self.ct[self.FILE] = (b"by hand\n", "0644", "1000")
        self.assertIn("changed after the deploy", self.op("app-rollback", "homepage", rc=3))
        self.assertEqual(self.ct[self.FILE][0], b"by hand\n")

    def test_2149_a2_failed_deploy_puts_it_back(self):
        for failing in ("config -q", "rm -f -- " + self.FILE[1]):
            with self.subTest(failing=failing):
                self.delivered_then_removed()
                before = self.record()
                self.failing = {failing}
                self.op("app-deploy", "homepage", rc=1)
                self.failing = set()
                self.assertEqual(self.ct[self.FILE], (b"services: {a: 1}\n", "0644", "1000"))
                self.assertEqual(self.record(), before)

    def test_2149_a2_failed_start_leaves_the_record_of_what_is_installed(self):
        self.delivered_then_removed()
        self.failing = {"up -d"}
        self.op("app-deploy", "homepage", rc=1)
        self.assertNotIn(self.FILE, self.ct)
        self.assertEqual(set(self.record()), {self.ROOT + "potrzeby.json"})

    def test_2149_a3_a_file_never_delivered_stays(self):
        # in the history of the repo, on the host, but no app-deploy put it there
        self.put({"docker-compose.override.yml": "x\n"})
        self.put({})
        self.ct[self.FILE] = (b"x\n", "0644", "1000")
        self.ct[("101", self.ROOT + "potrzeby.json")] = (b"mine\n", "0600", "1000")
        before = dict(self.ct)
        self.op("app-deploy", "homepage")
        self.op("app-deploy", "homepage")
        self.assertEqual({k: v for k, v in self.ct.items() if k in before}, before)
        self.assertEqual(self.row()["state"], "ok")

    def test_2149_a3_a_delivered_file_changed_by_hand_stays_and_is_named(self):
        self.delivered_then_removed()
        self.ct[self.FILE] = (b"by hand\n", "0644", "1000")
        for _ in range(2):
            out = self.op("app-deploy", "homepage")
            self.assertRegex(out, r"kept +/opt/homepage/docker-compose\.override\.yml")
            self.assertEqual(self.ct[self.FILE][0], b"by hand\n")
            self.assertEqual(self.row()["files"], ["101:" + self.FILE[1]])

    def test_2149_a3_diff_and_shadow_record_nothing(self):
        self.put({"potrzeby.json": "[]\n"})
        self.op("app-diff", "homepage")
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        self.op("app-deploy", "homepage")
        self.assertEqual(self.record(), {})

    def test_2149_a3_broken_or_foreign_record_removes_nothing(self):
        self.delivered_then_removed()
        sha = hashlib.sha256(b"x\n").hexdigest()
        self.ct[("101", "/opt/inny/a.json")] = self.ct[("101", self.ROOT + ".env")] = (b"x\n", "0644", "1000")
        for text in ("{", "[]", '{"homepage": 1}', '{"homepage": {"ct": "101", "files": []}}',
                     json.dumps({"homepage": {"ct": "109", "files": {self.FILE[1]: sha}}}),
                     json.dumps({"homepage": {"ct": "101", "files": {
                         "/opt/inny/a.json": sha, self.ROOT + "../inny/a.json": sha, self.ROOT + ".env": sha}}})):
            with self.subTest(text=text):
                with open(po.state_file("wiring.json"), "w") as f:
                    f.write(text)
                before = dict(self.ct)
                self.op("app-deploy", "homepage")
                self.assertEqual(self.ct, before)

    def test_2149_a3_identical_file_that_was_there_before_stays(self):
        self.ct[self.FILE] = (b"x\n", "0644", "1000")       # by hand, same as the repo: not a delivery
        self.put({"docker-compose.override.yml": "x\n"})
        self.op("app-deploy", "homepage")
        self.put({})
        self.op("app-deploy", "homepage")
        self.assertIn(self.FILE, self.ct)

    def test_2149_file_that_moves_from_wiring_to_the_manifest_stays(self):
        name = "docker-compose.override.yml"
        self.put({name: "services: {}\n"})
        self.op("app-deploy", "homepage")
        self.put({}, own=("docker-compose.yml", name))      # same content, still wanted
        self.assertIn("nothing to do", self.op("app-deploy", "homepage"))
        self.assertIn(self.FILE, self.ct)
        self.assertEqual((self.row()["state"], self.record()), ("ok", {}))

    def test_2149_file_removed_and_added_again_keeps_drift_working(self):
        self.put({"potrzeby.json": "[1]\n"})
        self.op("app-deploy", "homepage")
        self.put({})
        self.put({"potrzeby.json": "[2]\n"})
        row = self.row()
        self.assertEqual((row["state"], row["files"]), ("differs", ["101:" + self.ROOT + "potrzeby.json"]))
        self.assertIsNotNone(row["oldest"])

    def test_2148_a1_only_the_reading_service_restarts(self):
        self.put({"katalog.json": "[1]\n", "potrzeby.json": "[]\n"}, wiring_restart=self.READ)
        self.op("app-deploy", "homepage")
        self.put({"katalog.json": "[2]\n", "potrzeby.json": "[]\n"}, wiring_restart=self.READ)
        self.assertIn("restart hoststats", self.op("app-diff", "homepage"))
        self.op("app-deploy", "homepage")
        self.assertEqual([c for c in self.compose() if c[0] in ("up", "restart")],
                         [["up", "-d"], ["restart", "hoststats"]])
        self.op("app-rollback", "homepage")
        self.assertIn(["restart", "hoststats"], self.compose())
        self.put({"katalog.json": "[1]\n", "potrzeby.json": "[3]\n"}, wiring_restart=self.READ)
        self.op("app-deploy", "homepage")                   # nobody declared a reader of potrzeby.json
        self.assertFalse([c for c in self.compose() if c[0] == "restart"])

    def test_2148_a1_removed_file_restarts_its_reader(self):
        self.put({"katalog.json": "[1]\n"}, wiring_restart=self.READ)
        self.op("app-deploy", "homepage")
        self.put({}, wiring_restart=self.READ)
        self.op("app-deploy", "homepage")
        self.assertIn(["restart", "hoststats"], self.compose())

    def test_2148_a1_bad_declarations_are_refused(self):
        for bad in ([], {"katalog.json": "hoststats"}, {"katalog.json": ["-x"]}, {"../x.json": ["a"]},
                    {"katalog.json": ["a", "b", "c", "d", "e"]}):
            with self.subTest(bad=bad):
                self.put({"katalog.json": "[]\n"}, wiring_restart=bad)
                self.assertIn("wiring_restart", self.op("app-deploy", "homepage", rc=3))
        self.assertEqual(self.ct, {})
        self.put({"katalog.json": "[]\n"}, wiring_restart={"katalog.json": ["nieznana"]})
        self.assertIn("unknown compose service", self.op("app-deploy", "homepage", rc=1))
        self.assertEqual(self.ct, {})

    def test_2148_a2_stack_without_wiring_files_restarts_as_before(self):
        for text, want in (("a\n", [["restart", "hoststats"]]), ("a\n", []), ("b\n", [["restart", "hoststats"]])):
            self.commit({self.KOD + "manifest.json": {"ct": "101", "wiring_restart": {"katalog.json": ["homepage"]},
                                                      "files": [ae("x.py", restart=["hoststats"])]},
                         self.KOD + "x.py": text, self.KOD + "nic.txt": os.urandom(4).hex()})
            self.op("app-deploy", "homepage")
            self.assertEqual([c for c in self.compose() if c[0] == "restart"], want)


class ManifestLifecycle(StackLifecycle):
    """HOM-2180: a plain file struck from the manifest of a stack."""

    X = ("101", "/opt/homepage/conf/x.json")
    NAME = "101:/opt/homepage/conf/x.json"
    BOTH = ("docker-compose.yml", "conf/x.json")

    def struck(self, **manifest):
        self.put({}, own=self.BOTH)
        self.op("app-deploy", "homepage")
        self.put({}, **manifest)

    def last_deploy(self):
        return po.read_last("homepage", "101")

    def test_2180_a1_a2_drift_names_a_struck_file(self):
        self.struck()
        self.assertIn(self.X[1], self.op("drift"))
        row = self.row()
        self.assertEqual((row["state"], row["files"], row["removed"]), ("differs", [self.NAME], [self.NAME]))
        self.assertIsNotNone(row["oldest"])

    def test_2180_a2_file_that_stays_in_the_repo_is_dated_by_the_manifest(self):
        self.put({}, own=self.BOTH)
        self.op("app-deploy", "homepage")
        env = {"GIT_COMMITTER_DATE": "2030-01-02T03:04:05+00:00"}
        with mock.patch.dict(GIT_TEST_ENV, env):
            self.commit({self.KOD + "manifest.json": {"ct": "101", "files": [ae("docker-compose.yml")]}})
        row = self.row()
        self.assertEqual(row["files"], [self.NAME])
        self.assertTrue(row["oldest"].startswith("2030-01-02"), row["oldest"])

    def test_2180_a3_deploy_removes_it_and_rollback_brings_it_back(self):
        self.struck()
        self.assertIn(self.X[1], self.op("app-diff", "homepage"))
        self.assertIn(self.X, self.ct)
        self.op("app-deploy", "homepage")
        self.assertNotIn(self.X, self.ct)
        self.assertEqual(self.row()["state"], "ok")
        self.op("app-rollback", "homepage")
        self.assertEqual(self.ct[self.X], (b"services: {}\n", "0644", "1000"))
        self.assertEqual(self.row()["files"], [self.NAME])
        self.op("app-deploy", "homepage")
        self.assertNotIn(self.X, self.ct)

    def test_2180_a3_changed_file_stays_and_is_named_until_it_is_gone(self):
        for changed in ((b"by hand\n", "0644", "1000"), (b"services: {}\n", "0600", "1000")):
            with self.subTest(changed=changed):
                self.struck()
                self.ct[self.X] = changed
                for _ in range(2):
                    self.assertRegex(self.op("app-deploy", "homepage"), r"kept +/opt/homepage/conf/x\.json")
                    self.assertEqual(self.ct[self.X], changed)
                    self.assertEqual(self.row()["files"], [self.NAME])
                del self.ct[self.X]
                self.op("app-deploy", "homepage")
                self.assertEqual(self.last_deploy()["kept"], {})
                self.assertEqual(self.row()["state"], "ok")

    def test_2180_a3_deploy_from_before_the_upgrade_is_read_from_its_backup(self):
        # no record in the state: the commit comes from files.json of the newest deploy not rolled back
        self.struck()
        os.unlink(po.state_file("wiring.json"))
        self.assertEqual(self.row()["files"], [self.NAME])
        self.op("app-deploy", "homepage")
        self.assertNotIn(self.X, self.ct)
        self.op("app-rollback", "homepage")
        os.unlink(po.state_file("wiring.json"))
        self.assertEqual(self.row()["files"], [self.NAME])

    def test_2180_a3_deploy_without_changes_counts_as_deployed(self):
        self.ct[self.X] = (b"services: {}\n", "0644", "1000")
        self.ct[("101", self.ROOT + "docker-compose.yml")] = (b"services: {}\n", "0644", "1000")
        self.put({}, own=self.BOTH)
        self.assertIn("nothing to do", self.op("app-deploy", "homepage"))
        self.put({})
        self.op("app-deploy", "homepage")
        self.assertNotIn(self.X, self.ct)

    def test_2180_a3_failed_deploy_puts_it_back(self):
        for failing in ("config -q", "rm -f -- " + self.X[1]):
            with self.subTest(failing=failing):
                self.struck()
                before = self.last_deploy()
                self.failing = {failing}
                self.op("app-deploy", "homepage", rc=1)
                self.failing = set()
                self.assertEqual(self.ct[self.X], (b"services: {}\n", "0644", "1000"))
                self.assertEqual(self.last_deploy(), before)

    def test_2180_a3_shadow_and_never_deployed_remove_nothing(self):
        self.put({}, own=self.BOTH)
        self.put({})
        self.ct[self.X] = (b"services: {}\n", "0644", "1000")
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        self.op("app-deploy", "homepage")
        self.assertEqual(self.last_deploy(), {"commit": None, "kept": {}})
        with open(po.MODE_FILE, "w") as f:
            f.write("enforce\n")
        self.op("app-deploy", "homepage")
        self.assertIn(self.X, self.ct)

    def test_2180_a3_broken_record_removes_nothing(self):
        self.struck()
        for last in (1, {"commit": "--all", "kept": {}}, {"commit": None, "kept": []},
                     {"commit": None, "kept": {"/opt/inny/a": "0" * 40, self.ROOT + ".env": "0" * 40}}):
            with self.subTest(last=last):
                with mock.patch.object(po, "BACKUP_DIR", self.tmp_missing()):
                    po.write_state("wiring.json", {"homepage": {"ct": "101", "files": {}, "last": last}})
                    self.assertEqual(self.last_deploy(), {"commit": None, "kept": {}})
                    self.assertEqual(self.row()["state"], "ok")

    def tmp_missing(self):
        return os.path.join(os.path.dirname(po.BACKUP_DIR), "brak")

    def test_2180_restart_of_the_reader_only_while_the_service_exists(self):
        for service, want in (
                ("hoststats", [["build", "--pull", "hoststats"], ["restart", "hoststats"]]), ("zniknela", [])):
            with self.subTest(service=service):
                self.commit({self.KOD + "manifest.json": {"ct": "101", "files": [
                    ae("docker-compose.yml"), ae("conf/x.json")]}, self.KOD + "docker-compose.yml": "services: {}\n",
                    self.KOD + "conf/x.json": "{}\n"})
                self.op("app-deploy", "homepage")
                self.commit({self.KOD + "manifest.json": {"ct": "101", "files": [
                    ae("docker-compose.yml"), ae("conf/x.json", restart=[service], build=[service])]}})
                self.op("app-deploy", "homepage")
                self.put({})
                self.op("app-deploy", "homepage")
                self.assertNotIn(self.X, self.ct)
                self.assertEqual([c for c in self.compose() if c[0] in ("build", "restart")], want)
                self.op("app-rollback", "homepage")          # the restored compose lacks it as well
                self.assertIn(self.X, self.ct)
                self.assertEqual([c for c in self.compose() if c[0] in ("build", "restart")], want)

    def test_2180_file_that_moves_to_the_wiring_stays(self):
        name = "docker-compose.override.yml"
        self.put({}, own=("docker-compose.yml", name))
        self.op("app-deploy", "homepage")
        self.put({name: "services: {}\n"})
        self.assertIn("nothing to do", self.op("app-deploy", "homepage"))
        self.assertIn(self.FILE, self.ct)
        self.assertEqual(self.row()["state"], "ok")


class Orphans(DeployBase):
    """HOM-2146 A4: app-orphans lists, app-remove-orphan removes containers of services gone from compose."""

    ROOT = "/opt/homepage"
    A, B, C = "a" * 64, "b" * 64, "c" * 64

    def setUp(self):
        super().setUp()
        self.dirs[("101", self.ROOT)] = "1000"
        self.commit({"deploy/homepage/manifest.json": {"ct": "101", "files": [ae("docker-compose.yml")]},
                     "deploy/homepage/docker-compose.yml": "services: {}\n"})
        self.services = ["homepage"]
        self.profiles = {}                       # profile -> its services
        self.project, self.config = "hp", None   # the project name is not the directory name
        self.boxes = [(self.A, "homepage", "running"), (self.B, "old", "running")]

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        r = super().fake_run(argv, timeout, capture, env, text)
        cmd = argv[4:]
        if argv[:2] != ["pct", "exec"] or r.returncode:
            return r
        if cmd[:2] == ["env", "-C"]:
            sub = cmd[5:]
            if sub == ["config", "--profiles"]:
                r.stdout = "".join(p + "\n" for p in self.profiles)
            elif sub[-3:] == ["config", "--format", "json"]:
                on = [sub[i + 1] for i, x in enumerate(sub) if x == "--profile"]
                names = self.services + [s for p in on for s in self.profiles[p]]
                r.stdout = self.config if self.config is not None else json.dumps(
                    {"name": self.project, "services": {n: {"environment": {"K": "TAJNE"}} for n in names}})
        elif cmd[:2] == ["docker", "ps"]:
            r.stdout = "".join("|".join(b) + "\n" for b in self.boxes)
        return r

    def docker(self):
        return [c[5:] for c in self.calls if c[4] == "docker" and c[5] != "ps"]

    def test_a4_removes_only_the_container_of_the_gone_service(self):
        rc, out = self.main("app-remove-orphan", "homepage", "old")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.docker(), [["stop", self.B], ["rm", self.B]])
        self.assertNotIn("TAJNE", out)
        ps = next(c for c in self.calls if c[4:6] == ["docker", "ps"])
        for label in ("project=hp", "project.working_dir=/opt/homepage", "oneoff=False"):
            self.assertIn("label=com.docker.compose." + label, ps)
        self.assertEqual((self.last()["target"], self.last()["decision"]), ("101", "executed"))

    def test_a4_service_in_compose_is_refused(self):
        self.profiles = {"sso": ["proxy"]}       # not started by default, still in the files
        self.boxes.append((self.C, "proxy", "exited"))
        for service in ("homepage", "proxy"):
            with self.subTest(service=service):
                rc, out = self.main("app-remove-orphan", "homepage", service)
                self.assertEqual(rc, 3, out)
                self.assertIn("is in the compose files", out)
        rc, out = self.main("app-remove-orphan", "homepage", "nothing")
        self.assertEqual(rc, 3, out)
        self.assertEqual(self.docker(), [])

    def test_a4_unreadable_compose_is_refused(self):
        full = json.dumps({"name": "hp", "services": {"homepage": {}}})
        cases = [("", None), ("{", None), ("[]", None), ('{"name": "hp", "services": {}}', None),
                 ('{"services": {"homepage": {}}}', None), ('{"name": "hp"}', None),
                 (full, "config --profiles"), (full, "config --format json")]
        for config, failing in cases:
            for request in (("app-remove-orphan", "homepage", "old"), ("app-orphans", "homepage")):
                with self.subTest(config=config, failing=failing, request=request):
                    self.config, self.failing = config, {failing} if failing else set()
                    rc, out = self.main(*request)
                    self.assertEqual(rc, 3, out)
                    self.assertIn("cannot read the compose files", out)
        self.assertEqual(self.docker(), [])

    def test_a4_unreadable_container_list_is_refused(self):
        self.boxes = [("not-an-id", "old", "running")]
        self.assertEqual(self.main("app-remove-orphan", "homepage", "old")[0], 3)
        self.boxes = [(self.B, "old", "running")]
        self.failing = {"|{{.State}}"}           # docker ps itself fails
        self.assertEqual(self.main("app-remove-orphan", "homepage", "old")[0], 3)
        self.assertEqual(self.docker(), [])

    def test_a4_dry_view_and_shadow_remove_nothing(self):
        self.boxes.append((self.C, "older", "exited"))
        rc, out = self.main("app-orphans", "homepage")
        self.assertEqual(rc, 0, out)
        self.assertRegex(out, "old +running")
        self.assertRegex(out, "older +exited")
        self.assertNotIn(self.A[:12], out)
        self.assertNotIn("TAJNE", out)
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        rc, out = self.main("app-remove-orphan", "homepage", "old")
        self.assertEqual((rc, self.last()["decision"]), (0, "shadow"), out)
        self.assertIn(self.B[:12], out)
        self.assertEqual(self.docker(), [])

    def test_a4_failed_stop_removes_nothing(self):
        self.failing = {f"docker stop {self.B}"}
        rc, out = self.main("app-remove-orphan", "homepage", "old")
        self.assertEqual(rc, 1, out)
        self.assertEqual(self.docker(), [["stop", self.B]])

    def test_a4_arguments_and_directory(self):
        for request, want in ((("app-remove-orphan", "homepage"), 2), (("app-orphans", "homepage", "old"), 2),
                              (("app-remove-orphan", "homepage", "Old!"), 2),
                              (("app-remove-orphan", "obcy", "old"), 3), (("app-orphans", "obcy"), 3)):
            with self.subTest(request=request):
                self.assertEqual(self.main(*request)[0], want)
        self.assertEqual(self.calls, [])
        self.links[self.ROOT] = "/srv/x"
        self.assertEqual(self.main("app-remove-orphan", "homepage", "old")[0], 3)
        self.assertEqual(self.docker(), [])


class HaZdania(DeployBase):
    """ha-zdania (HOM-617): two fixed files into VM 100 through a fake QEMU agent."""
    SENT, SCRIPT = (dest for _, dest in po.HA_FILES)

    def setUp(self):
        super().setUp()
        self.vm = {self.SENT: b"stare zdania\n", self.SCRIPT: b"stary skrypt\n"}
        self.guest_fail = set()        # guest commands (argv[0]) that exit 1

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        if argv[0] == "git":
            return self.real_git(argv, timeout, capture, env, text)
        self.calls.append(argv)
        out, rc = "", 0
        if argv[:4] == ["qm", "guest", "exec", po.HA_VM]:
            cmd = argv[argv.index("--") + 1:]
            res = {"exited": 1, "exitcode": 0}
            if cmd[0] in self.guest_fail or (cmd[0] == "sha256sum"
                                             and any(x not in self.vm for x in cmd[1:])):
                res.update(exitcode=1, **{"err-data": "nope"})
            elif cmd[0] == "sha256sum":
                res["out-data"] = "".join(f"{hashlib.sha256(self.vm[x]).hexdigest()}  {x}\n"
                                          for x in cmd[1:])
            out = json.dumps(res)
        elif argv[0] == "pvesh":
            path = argv[argv.index("--file") + 1]
            if argv[1] == "get":
                out = json.dumps({"content": self.vm[path].decode()})
            else:
                # PVE's encode_base64 dies on wide characters, so we must send base64 and encode=0 (HOM-1948)
                self.assertEqual(argv[argv.index("--encode") + 1], "0")
                self.vm[path] = base64.b64decode(argv[argv.index("--content") + 1], validate=True)
        if not text:
            out = out.encode()
        return mock.Mock(returncode=rc, stdout=out, stderr="")

    def ha_commit(self, sent="nowe zdania ąę\n", script="nowy skrypt\n"):
        self.commit({src: data for (src, _), data in zip(po.HA_FILES, (sent, script))})

    def test_plan_fixed_and_refusals(self):
        p = plan("ha-zdania")
        self.assertEqual((p["target"], p["commands"], p["mutating"]), (po.HA_VM, [], True))
        self.assertEqual(po.LANES["ha-zdania"], 2)
        self.assertRaises(po.Usage, plan, "ha-zdania /etc/passwd")
        self.assertRaises(po.Deny, plan, "ha-zdania", BACKUP)
        pol = json.loads(json.dumps(POL))
        pol["ha_zdania"]["allowed"] = False
        self.assertRaises(po.Deny, po.plan, ["ha-zdania"], pol, NOON)

    def test_writes_only_the_two_files_then_restarts(self):
        old_script = self.vm[self.SCRIPT]
        self.ha_commit()
        rc, out = self.main("ha-zdania")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.vm, {self.SENT: "nowe zdania ąę\n".encode(),
                                   self.SCRIPT: b"nowy skrypt\n"})
        writes = [c for c in self.calls if c[:2] == ["pvesh", "create"]]
        self.assertEqual(sorted(c[c.index("--file") + 1] for c in writes),
                         sorted([self.SENT, self.SCRIPT]))
        self.assertTrue(all(c[2].endswith(f"/qemu/{po.HA_VM}/agent/file-write") for c in writes))
        self.assertEqual(self.calls[-1][-3:], list(po.HA_RESTART))
        self.assertEqual(self.last()["msg"], "ok")
        backups = os.listdir(os.path.join(po.BACKUP_DIR, po.HA_BACKUP))
        self.assertEqual(len(backups), 1)
        saved = os.path.join(po.BACKUP_DIR, po.HA_BACKUP, backups[0], po.HA_VM, self.SCRIPT.lstrip("/"))
        with open(saved, "rb") as f:            # plain old text, not the agent's JSON
            self.assertEqual(f.read(), old_script)
        # second run: both match, nothing written, no restart
        self.calls = []
        rc, out = self.main("ha-zdania")
        self.assertEqual((rc, self.last()["msg"]), (0, "unchanged"), out)
        self.assertEqual([c[:2] for c in self.calls], [["qm", "guest"]])

    def test_only_the_changed_file_is_written(self):
        self.vm[self.SCRIPT] = b"nowy skrypt\n"
        self.ha_commit()
        self.main("ha-zdania")
        writes = [c[c.index("--file") + 1] for c in self.calls if c[:2] == ["pvesh", "create"]]
        self.assertEqual(writes, [self.SENT])

    def test_shadow_writes_nothing(self):
        self.ha_commit()
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        rc, out = self.main("ha-zdania")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.vm[self.SENT], b"stare zdania\n")
        self.assertEqual([c[:2] for c in self.calls], [["qm", "guest"]])
        self.assertEqual(self.last()["decision"], "shadow")

    def test_missing_file_or_dead_agent_writes_nothing(self):
        self.ha_commit()
        del self.vm[self.SCRIPT]
        rc, out = self.main("ha-zdania")
        self.assertEqual(rc, 1, out)
        self.assertFalse(any(c[0] == "pvesh" for c in self.calls))

    def test_failed_restart_is_an_error(self):
        self.ha_commit()
        self.guest_fail.add("docker")
        rc, out = self.main("ha-zdania")
        self.assertEqual(rc, 1, out)
        self.assertIn("docker failed", out)

    def test_wrong_sum_after_write_means_no_restart(self):
        self.ha_commit()
        real = self.fake_run

        def lossy(argv, *a, **k):
            if argv[:2] == ["pvesh", "create"]:
                argv = [*argv[:-1], base64.b64encode(base64.b64decode(argv[-1]) + b"x").decode()]
            return real(argv, *a, **k)
        with mock.patch.object(po, "run", side_effect=lossy):
            rc, out = self.main("ha-zdania")
        self.assertEqual(rc, 1, out)
        self.assertIn("HA not restarted", out)
        self.assertFalse(any("docker" in c for c in self.calls))


class OneOff(DeployBase):
    """HOM-2249: one-off steps from jednorazowe.json. The guest is a temp directory: realpath, find,
    cp and mv really run, with /opt moved below it."""
    LIST = f"{KOD}/jednorazowe.json"
    OLD, NEW = "/opt/immich-power-tools", "/opt/immich/power-tools.env"
    REMOVE = {"ct": "101", "action": "remove", "src": OLD}
    COPY = {"ct": "101", "action": "copy", "src": "/opt/metryki/agent-data", "dest": "/opt/gniazdo-101/agent-data"}

    def setUp(self):
        super().setUp()
        self.guest = os.path.realpath(self.d) + "/guest"
        self.cut = ()                        # commands that fail, by program name
        for path, text in {self.OLD + "/power-tools.env": "KEY=TAJNE\n", self.OLD + "/docker-compose.yml": "x\n",
                           self.NEW: "KEY=TAJNE\n", "/opt/metryki/agent-data/a/id": "TAJNE2",
                           "/opt/metryki/agent.env": "KEY=TAJNE\n", "/opt/gniazdo-101/x": "x"}.items():
            self.put(path, text)
        os.chmod(self.at(self.NEW), 0o600)
        self.steps(**{"old-tools": self.REMOVE, "agent-data": self.COPY})

    def steps(self, **steps):
        self.commit({self.LIST: steps})

    def at(self, path):
        return self.guest + path

    def put(self, path, text="x"):
        os.makedirs(os.path.dirname(self.at(path)), exist_ok=True)
        with open(self.at(path), "w") as f:
            f.write(text)

    def tree(self):
        """{path: content} of the guest, links as their target."""
        out = {}
        for root, dirs, files in os.walk(self.guest):
            for n in dirs + files:
                p = os.path.join(root, n)
                out[p[len(self.guest):]] = os.readlink(p) if os.path.islink(p) else None
                if os.path.isfile(p) and not os.path.islink(p):
                    with open(p) as f:
                        out[p[len(self.guest):]] = f.read()
        return out

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        if argv[:2] != ["pct", "exec"]:
            return super().fake_run(argv, timeout, capture, env, text)
        self.calls.append(argv)
        cmd = list(argv[4:])
        if set(self.cut) & set(cmd):
            return subprocess.CompletedProcess(argv, 1, "" if text else b"", "" if text else b"")
        if cmd[0] == "install":              # the tests are not root
            cmd = [x for i, x in enumerate(cmd) if x not in ("-o", "-g") and cmd[i - 1] not in ("-o", "-g")]
        cmd = [self.guest + x if x == "/opt" or x.startswith("/opt/") else x for x in cmd]
        r = REAL_RUN(cmd, timeout, True, {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, False)
        out = r.stdout.replace(self.guest.encode(), b"")
        return subprocess.CompletedProcess(argv, r.returncode, out.decode() if text else out, "")

    def go(self, *args, now=NIGHT):
        return self.main(*args, now=now)

    def refused(self, *args, why, rc=3, now=NIGHT):
        before = self.tree()
        got, out = self.go(*args, now=now)
        self.assertEqual(got, rc, out)
        self.assertIn(why, out)
        self.assertEqual(self.tree(), before)

    # A1
    def test_a1_runs_only_a_named_step_of_main(self):
        rc, out = self.go("one-off", "agent-data")
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.tree()["/opt/gniazdo-101/agent-data/a/id"], "TAJNE2")
        self.assertEqual(self.tree()["/opt/metryki/agent-data/a/id"], "TAJNE2")
        self.assertIn(self.OLD, self.tree())                  # the other step did not run
        self.assertEqual((self.last()["target"], self.last()["decision"]), ("101", "executed"))
        self.refused("one-off", "nie-ma", why="no step nie-ma")
        for op in ("one-off", "one-off-diff", "one-off-rollback"):
            for args in ((self.OLD,), ("old-tools", "/opt/x"), ("rm", "-rf"), ("../x",), (), ("old-tools;id",)):
                with self.subTest(op=op, args=args):
                    self.refused(op, *args, why="usage", rc=2)

    # A2
    def test_a2_list_is_class_c(self):
        path = os.path.join(ROOT, ".ai/platform/engine/pr-flow/kod/automerge")
        if not os.path.isfile(path):
            self.skipTest("self-update temp copy has no automerge")
        loader = importlib.machinery.SourceFileLoader("automerge_klasy", path)
        am = importlib.util.module_from_spec(importlib.util.spec_from_loader("automerge_klasy", loader))
        loader.exec_module(am)
        self.assertEqual(am.classify(self.LIST), "C")

    def test_a2_steps_of_the_repo_are_valid(self):
        path = os.path.join(HERE, "jednorazowe.json")
        if not os.path.isfile(path):
            self.skipTest("self-update copies no step list")
        with open(path) as f:
            steps = json.load(f)
        for name in steps:
            with self.subTest(step=name):
                po.one_off_step(steps, name, POL)

    def test_a2_validation(self):
        ok = [self.REMOVE, self.COPY, {**self.REMOVE, "src": "/opt/homepage/hoststats-data/stan/spliit", "ct": "109"},
              {**self.REMOVE, "ct": "109", "src": "/opt/vaultwarden/docker-compose.yml.bak-pr1654"},
              {**self.COPY, "src": self.OLD + "/power-tools.env", "dest": self.NEW},
              {**self.REMOVE, "not_before": "2027-01-05", "same_as": {"power-tools.env": self.NEW}}]
        for step in ok:
            with self.subTest(ok=step):
                self.assertEqual(po.one_off_step({"x": step}, "x", POL), step)
        bad = [[], {}, {**self.REMOVE, "action": "run"}, {**self.REMOVE, "command": "id"}, {**self.REMOVE, "dest": "/opt/immich/x"},
               {k: v for k, v in self.COPY.items() if k != "dest"}, {**self.COPY, "same_as": {"a": self.NEW}},
               {**self.REMOVE, "not_before": "jutro"}, {**self.REMOVE, "not_before": "2027-02-30"},
               {**self.REMOVE, "same_as": {"../x": self.NEW}}, {**self.REMOVE, "same_as": {"a": "/etc/shadow"}}]
        bad += [{**self.REMOVE, "ct": ct} for ct in ("103", "100", "pve", 101, None)]
        bad += [{**self.REMOVE, "src": src} for src in (
            "/opt", "/opt/", "/", "/etc/passwd", "/opt/immich", "/opt/immich/", "/opt/immich/../x", "/opt/immich/./x",
            "/opt/immich//x", "/opt/containerd", "/opt/nieznany/x", "/opt/immich/*", "/opt/immich/a b", "opt/immich/x",
            "/opt/immich/x\n", "/opt/.pve-op-one-off/x", "/opt/vaultwarden", "/opt/vaultwarden/vw-data", None)]
        bad += [{**self.REMOVE, "ct": "109", "src": "/opt/vaultwarden/" + x} for x in
                ("docker-compose.yml", ".env", "vw-data/db.sqlite3", "docker-compose.yml.bak/x")]
        bad += [{**self.REMOVE, "ct": "109"}]                 # a former stack only in its own CT
        bad += [{**self.COPY, "dest": d} for d in ("/opt/gniazdo-101", self.OLD + "/x", "/etc/cron.d/x", "/opt/metryki/agent-data",
                                                   "/opt/metryki/agent-data/a/b")]
        bad += [{**self.COPY, "src": "/opt/metryki"},
                {**self.COPY, "ct": "109", "src": "/opt/vaultwarden/docker-compose.yml.bak-1", "dest": "/opt/homepage/x"}]
        for step in bad:
            with self.subTest(bad=step):
                self.assertRaises(po.Deny, po.one_off_step, {"x": step}, "x", POL)

    def test_a2_links_are_refused(self):
        os.symlink(self.at("/opt/metryki"), self.at("/opt/immich/link"))
        self.put("/etc/x")
        os.symlink("/nie-ma", self.at("/opt/gniazdo-101/dangling"))
        os.symlink(self.at("/etc"), self.at("/opt/gniazdo-101/etc"))
        self.steps(a={**self.REMOVE, "src": "/opt/immich/link"}, b={**self.REMOVE, "src": "/opt/immich/link/agent.env"},
                   c={**self.COPY, "dest": "/opt/gniazdo-101/dangling"}, d={**self.COPY, "dest": "/opt/gniazdo-101/etc/new"})
        for name in "abcd":
            with self.subTest(step=name):
                self.refused("one-off", name, why="link")

    # A3
    def test_a3_second_call_changes_nothing_and_says_when(self):
        for name in ("old-tools", "agent-data"):
            with self.subTest(step=name):
                self.assertEqual(self.go("one-off", name)[0], 0)
                before = self.tree()
                for op in ("one-off", "one-off-diff"):
                    rc, out = self.go(op, name, now=NIGHT + dt.timedelta(days=1))
                    self.assertEqual(rc, 0, out)
                    self.assertIn("already done 2026-11-09 23:30", out)
                    self.assertEqual(self.tree(), before)

    def test_a3_a_used_name_cannot_carry_another_step(self):
        self.go("one-off", "old-tools")
        self.steps(**{"old-tools": {**self.REMOVE, "src": "/opt/metryki/agent.env"}})
        self.refused("one-off", "old-tools", why="another step")

    def test_a3_broken_record_is_not_a_fresh_start(self):
        self.go("one-off", "old-tools")
        with open(po.state_file("one-off/old-tools.json"), "w") as f:
            f.write("{")
        for op in ("one-off", "one-off-rollback"):
            self.refused(op, "old-tools", why="record")

    # A4
    def test_a4_remove_moves_to_the_copy_and_rollback_brings_it_back(self):
        before = self.tree()
        rc, out = self.go("one-off", "old-tools")
        self.assertEqual(rc, 0, out)
        self.assertNotIn(self.OLD, self.tree())
        kept = po.ONE_OFF_TRASH + "/old-tools-20261109-233000"
        self.assertEqual(self.tree()[kept + "/power-tools.env"], "KEY=TAJNE\n")
        self.assertIn(kept, out)
        self.assertEqual(os.stat(self.at(po.ONE_OFF_TRASH)).st_mode & 0o777, 0o700)
        self.assertEqual(self.go("one-off-rollback", "old-tools")[0], 0)
        after = self.tree()
        self.assertIsNone(after.pop(po.ONE_OFF_TRASH))
        self.assertEqual(after, before)
        self.refused("one-off-rollback", "old-tools", why="not been run")
        self.assertEqual(self.go("one-off", "old-tools", now=NIGHT + dt.timedelta(minutes=1))[0], 0)  # may run again

    def test_a4_copy_refuses_an_existing_dest_and_rollback_takes_it_away(self):
        self.steps(env={**self.COPY, "src": self.NEW, "dest": "/opt/gniazdo-101/p.env"}, x={**self.COPY, "dest": "/opt/gniazdo-101/x"})
        self.refused("one-off", "x", why="exists")
        self.assertEqual(self.go("one-off", "env")[0], 0)
        self.assertEqual(os.stat(self.at("/opt/gniazdo-101/p.env")).st_mode & 0o777, 0o600)
        self.put("/opt/gniazdo-101/p.env", "changed since")
        self.assertEqual(self.go("one-off-rollback", "env")[0], 0)
        self.assertNotIn("/opt/gniazdo-101/p.env", self.tree())
        self.assertIn("changed since", self.tree().values())   # kept, not deleted
        self.assertIn(self.NEW, self.tree())

    def test_a4_rollback_never_overwrites(self):
        self.go("one-off", "old-tools")
        self.put(self.OLD + "/nowy")
        self.refused("one-off-rollback", "old-tools", why="exists again")

    def test_a4_a_failed_step_is_undone_by_rollback(self):
        before = self.tree()
        for name, prog in (("agent-data", "cp"), ("agent-data", "mv"), ("old-tools", "mv")):
            with self.subTest(step=name, fails=prog):
                self.cut = (prog,)
                rc, out = self.go("one-off", name)
                self.assertEqual(rc, 1, out)
                self.assertIn("one-off-rollback " + name, out)
                self.cut = ()
                self.refused("one-off", name, why="did not finish")
                rc, out = self.go("one-off-rollback", name)
                self.assertEqual(rc, 0, out)
                after = self.tree()
                after.pop(po.ONE_OFF_TRASH)
                self.assertEqual(after, before)

    def test_a4_rollback_needs_a_running_ct(self):
        self.go("one-off", "agent-data")
        self.cut = ("stat",)
        self.refused("one-off-rollback", "agent-data", why="CT 101")
        self.cut = ()
        self.assertEqual(self.go("one-off-rollback", "agent-data")[0], 0)

    # A5
    def test_a5_diff_shows_metadata_never_content(self):
        before = self.tree()
        uid = f"{os.getuid()}:{os.getgid()}"
        for name, want in (("old-tools", ("power-tools.env", "docker-compose.yml")), ("agent-data", ("/opt/gniazdo-101/agent-data",))):
            rc, out = self.go("one-off-diff", name, now=NOON)
            self.assertEqual(rc, 0, out)
            for x in (*want, uid, "bytes"):
                self.assertIn(x, out)
            self.assertNotIn("TAJNE", out)
        self.assertRegex(self.go("one-off-diff", "old-tools")[1], r"0?6\d\d +%s +10 .*/power-tools\.env" % uid)
        self.assertEqual(self.tree(), before)
        self.assertEqual(po.count_today(NIGHT), 0)
        self.assertFalse({"cat", "cp", "mv", "install"} & {c[4] for c in self.calls if c[:2] == ["pct", "exec"]})

    def test_a5_same_as(self):
        self.steps(s={**self.REMOVE, "same_as": {"power-tools.env": self.NEW}})
        self.assertIn("same as " + self.NEW, self.go("one-off-diff", "s")[1])
        self.put(self.NEW, "KEY=INNE\n")
        rc, out = self.go("one-off-diff", "s")
        self.assertEqual(rc, 0)
        self.assertIn("DIFFERS from " + self.NEW, out)
        self.assertNotIn("INNE", out)
        self.refused("one-off", "s", why="differs")

    # A6
    def test_a6_windows_and_date(self):
        for op in ("one-off", "one-off-diff", "one-off-rollback"):
            self.refused(op, "old-tools", why="backup window", now=BACKUP)
        self.refused("one-off", "old-tools", why="only at night", now=NOON)
        self.go("one-off", "old-tools")
        self.refused("one-off-rollback", "old-tools", why="only at night", now=NOON)
        self.steps(s={**self.REMOVE, "src": self.NEW, "not_before": "2026-11-10"})
        self.refused("one-off", "s", why="not before 2026-11-10")

    def test_a6_can_i_answers_like_the_real_call(self):
        def same(op, name, why=None, now=NIGHT):
            with self.subTest(op=op, name=name, why=why):
                before = self.tree()
                rc, out = self.go("can-i", op, name, now=now)
                self.assertEqual((rc, self.tree()), (3 if why else 0, before), out)
                self.assertIn(why or "allowed now", out)
                if why:
                    self.refused(op, name, why=why, now=now)
        self.steps(**{"old-tools": self.REMOVE, "later": {**self.REMOVE, "src": self.NEW, "not_before": "2026-11-10"}})
        same("one-off", "old-tools")
        same("one-off", "old-tools", "only at night", NOON)
        same("one-off", "later", "not before 2026-11-10")
        same("one-off", "nie-ma", "no step nie-ma")
        same("one-off-diff", "later", now=NOON)               # a read has no night window and no date
        same("one-off-rollback", "old-tools", "has not been run")
        self.assertEqual(self.go("one-off", "old-tools")[0], 0)
        same("one-off", "old-tools", now=NOON)                # already done: the real call changes nothing
        same("one-off-rollback", "old-tools")
        same("one-off-rollback", "old-tools", "only at night", NOON)
        self.steps(**{"old-tools": {**self.REMOVE, "src": self.NEW}})
        same("one-off", "old-tools", "use a new name")

    def test_a6_scope_shadow_and_limit(self):
        for name, allowed in (("platform", True), ("renowacja", False)):
            for op in ("one-off", "one-off-rollback"):
                p = plan(f"{op} old-tools", NIGHT)
                self.assertEqual(po.caller_denial(p, POL, name) is None, allowed, (op, name))
        with open(po.MODE_FILE, "w") as f:
            f.write("shadow\n")
        before = self.tree()
        rc, out = self.go("one-off", "old-tools")
        self.assertEqual((rc, self.tree(), self.last()["decision"]), (0, before, "shadow"), out)
        self.assertEqual(po.count_today(NIGHT), 1)

    @unittest.skipUnless(os.path.isfile(STOSY), "self-update temp copy has no .ai/platform/services/smoke/kod/")
    def test_a6_renowacja_never_runs_a_step(self):
        smoke = os.path.dirname(STOSY)
        code = ("import sys; sys.path.insert(0, %r); import renowacja as r; "
                "e = {'files': [%r], 'inne': True, 'renovate': False}; "
                "print(r.tryb('pve-op', e)[0], 'pve-op' in r.SCALENIA | r.KOMPONENTY)" % (smoke, self.LIST))
        r = subprocess.run(["python3", "-c", code], capture_output=True, text=True, cwd=smoke)
        self.assertEqual(r.stdout.split(), ["komentarz", "False"], r.stderr)
        for name in ("renowacja.py", "wdroz.py"):             # the only two programs of the 05:20 run that call pve-op
            with open(os.path.join(smoke, name)) as f:
                self.assertNotIn("one-off", f.read())


if __name__ == "__main__":
    unittest.main()
