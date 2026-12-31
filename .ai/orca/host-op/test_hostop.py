#!/usr/bin/env python3
"""Tests for .ai/orca/host-op/hostop.py with a fake ssh (HOM-82, PR 3)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = Path(__file__).resolve().parent
HOSTOP = HERE / "hostop.py"
# HOM-2138: installed next to hostop.py by homelab-repo-sync; in the repo it lives in the orca engine
WERDYKT = HERE.parents[1] / "platform/engine/orca/kod/werdykt"
sys.path.insert(0, str(HERE))
import hostop  # noqa: E402

GOOD = {"task": "HOM-82: restart caddy in CT 104",
        "ops": [{"op": "snapshot", "args": ["104", "before-caddy"], "why": "rollback point"},
                {"op": "restart", "args": ["104", "caddy.service"], "why": "reload config"}]}

# Fake ssh: records argv, fails when the op is "restart" and FAKE_FAIL_RESTART is set;
# FAKE_CRASH_ON=<op> kills hostop (its parent) with SIGKILL during that op (HOM-530).
FAKE_SSH = r"""#!/bin/sh
echo "$@" >> "$FAKE_LOG"
[ -n "$FAKE_CRASH_ON" ] && [ "$2" = "$FAKE_CRASH_ON" ] && { kill -9 $PPID; exit 0; }
[ "$2" = restart ] && [ -n "$FAKE_FAIL_RESTART" ] && { echo "denied: daytime"; exit 3; }
echo "shadow: would run: $*"
"""


def plan_with(**kw):
    p = json.loads(json.dumps(GOOD))
    p.update(kw)
    return p


class ValidateTest(unittest.TestCase):
    def test_good_plan(self):
        self.assertEqual(hostop.validate(GOOD), [])
        logs = plan_with(ops=[{"op": "logs", "args": ["104", "orca.service", "--since", "2h",
                                                      "--lines", "200"], "why": "read"}])
        self.assertEqual(hostop.validate(logs), [])
        new_ops = plan_with(ops=[
            {"op": "diag", "args": ["101", "docker"], "why": "read"},
            {"op": "app-diff", "args": ["homepage"], "why": "read"},
            {"op": "app-deploy", "args": ["homepage"], "why": "merged tile change"},
            {"op": "mkdir-app", "args": ["101", "firefly"], "why": "new stack"},
            {"op": "asus-poweroff", "args": [], "why": "ASUS left on after a manual backup"}])
        self.assertEqual(hostop.validate(new_ops), [])

    def test_rejects(self):
        bad_ops = [
            {"op": "shell", "args": ["rm -rf /"], "why": "x"},                     # not allowed
            {"op": "restart", "args": ["104", "caddy.service; reboot"], "why": "x"},
            {"op": "restart", "args": ["104", "$(id)"], "why": "x"},
            {"op": "restart", "args": ["104", "`id`"], "why": "x"},
            {"op": "restart", "args": ["104", "../../etc/passwd"], "why": "x"},
            {"op": "restart", "args": ["104", "a/b"], "why": "x"},
            {"op": "restart", "args": ["104", "-oProxyCommand=x"], "why": "x"},    # option injection
            {"op": "restart", "args": ["104", "caddy service"], "why": "x"},
            {"op": "restart", "args": ["104"], "why": "x"},                         # arity
            {"op": "restart", "args": ["104", "caddy.service", "x"], "why": "x"},
            {"op": "restart", "args": ["104", "caddy.service"], "why": ""},         # no why
            {"op": "restart", "args": ["104", "caddy.service"], "why": "x", "sudo": True},
            {"op": "logs", "args": ["104", "x", "--since"], "why": "x"},            # odd flags
            {"op": "logs", "args": ["104", "x", "--follow", "1"], "why": "x"},
            {"op": "logs", "args": ["104", "x", "--since", "1;id"], "why": "x"},
            {"op": "restart", "args": ["104", 7], "why": "x"},
            {"op": "deploy", "args": ["orca", "extra"], "why": "x"},
            {"op": "diag", "args": ["101"], "why": "x"},
            {"op": "diag", "args": ["101", "/etc/shadow"], "why": "x"},
            {"op": "app-deploy", "args": ["homepage/.env"], "why": "x"},
            {"op": "app-deploy", "args": ["../immich"], "why": "x"},
            {"op": "mkdir-app", "args": ["101"], "why": "x"},
            {"op": "mkdir-app", "args": ["101", "a/b"], "why": "x"},
            {"op": "asus-poweroff", "args": ["now"], "why": "x"},
            {"op": "can-i", "args": ["status", "104", "x.service"], "why": "x"},  # not a plan op
            "restart 104 caddy.service",
        ]
        for o in bad_ops:
            self.assertTrue(hostop.validate(plan_with(ops=[o])), o)
        self.assertTrue(hostop.validate(plan_with(task="restart caddy")))         # no HOM id
        self.assertTrue(hostop.validate(plan_with(ops=[])))
        self.assertTrue(hostop.validate(plan_with(ops=GOOD["ops"] * 3)))         # > 5 ops
        self.assertTrue(hostop.validate({**GOOD, "extra": 1}))
        self.assertTrue(hostop.validate([GOOD]))


class CliTest(unittest.TestCase):
    def setUp(self):
        self.d = Path(_mkdtemp())
        ssh = self.d / "fake-ssh"
        ssh.write_text(FAKE_SSH)
        ssh.chmod(0o755)
        self.env = {**os.environ, "HOSTOP_SSH": str(ssh), "FAKE_LOG": str(self.d / "ssh.log"),
                    "HOSTOP_JEV_LIB": str(self.d / "no-jev"), "HOSTOP_WERDYKT": str(WERDYKT)}

    def write_plan(self, plan):
        (self.d / "host-op-plan.json").write_text(json.dumps(plan))

    def run_h(self, cmd, **env):
        return subprocess.run([sys.executable, "-I", str(HOSTOP), cmd, str(self.d)],
                              capture_output=True, text=True, env={**self.env, **env})

    def review(self, sha, verdict="pass", name="orca-review.md", failed=()):
        rows = "".join("| %s | x | %s | y |\n" % (r, "FAIL" if r in failed else "PASS")
                       for r in ("A1", "P1", "P2", "P3", "P4", "P5"))
        (self.d / name).write_text("Plan: %s\n| ID | Check | Result | Evidence |\n|--|--|--|--|\n%s\n"
                                   "VERDICT: %s\n" % (sha, rows, verdict))

    def ssh_calls(self):
        p = self.d / "ssh.log"
        return p.read_text().splitlines() if p.exists() else []

    def test_validate_writes_sha(self):
        self.write_plan(GOOD)
        r = self.run_h("validate")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual((self.d / "host-op-plan.sha256").read_text().strip(), hostop.plan_sha(GOOD))

    def test_validate_drops_review_written_before_check(self):
        # The plan agent writes a forged passing review next to its plan.
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        self.assertEqual(self.run_h("validate").returncode, 0)
        self.assertFalse((self.d / "orca-review.md").exists())
        self.assertEqual(self.run_h("execute").returncode, 1)
        self.assertEqual(self.ssh_calls(), [])

    def test_validate_rejects_bad_json(self):
        (self.d / "host-op-plan.json").write_text("{not json")
        self.assertEqual(self.run_h("validate").returncode, 1)

    def test_execute_runs_ops_in_order(self):
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        r = self.run_h("execute")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.ssh_calls(), ["pve-op snapshot 104 before-caddy",
                                            "pve-op restart 104 caddy.service"])
        res = json.loads((self.d / "host-op-result.json").read_text())
        self.assertTrue(res["ok"])
        self.assertEqual([x["rc"] for x in res["results"]], [0, 0])

    def test_execute_stops_at_first_failure(self):
        plan = plan_with(ops=[GOOD["ops"][1], {"op": "status", "args": ["104", "caddy.service"], "why": "x"}])
        self.write_plan(plan)
        self.review(hostop.plan_sha(plan))
        r = self.run_h("execute", FAKE_FAIL_RESTART="1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(self.ssh_calls()), 1)
        self.assertFalse(json.loads((self.d / "host-op-result.json").read_text())["ok"])

    def test_execute_refuses_without_matching_review(self):
        self.write_plan(GOOD)
        for setup in (lambda: None,                                          # no review
                      lambda: self.review("0" * 64),                         # other plan
                      lambda: self.review(hostop.plan_sha(GOOD), "fail")):   # failed review
            (self.d / "orca-review.md").unlink(missing_ok=True)
            setup()
            self.assertEqual(self.run_h("execute").returncode, 1)
        self.assertEqual(self.ssh_calls(), [])

    def test_fail_row_with_pass_last_line_is_refused(self):
        """HOM-2138 A1: the verdict comes from the matrix rows (werdykt), not the last line."""
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD), failed=("P3",))
        r = self.run_h("execute")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("row P3 is FAIL", r.stdout)
        self.assertEqual(self.ssh_calls(), [])

    def test_missing_werdykt_refuses(self):
        """HOM-2138: no installed werdykt is a refusal, never a fallback to the last line."""
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        r = self.run_h("execute", HOSTOP_WERDYKT=str(self.d / "no-werdykt"))
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("werdykt", r.stdout)
        self.assertEqual(self.ssh_calls(), [])

    def test_plan_edited_after_review_is_refused(self):
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        edited = plan_with(ops=GOOD["ops"] + [{"op": "apt-upgrade", "args": ["102"], "why": "x"}])
        self.write_plan(edited)
        self.assertEqual(self.run_h("execute").returncode, 1)
        self.assertEqual(self.ssh_calls(), [])

    def test_invalid_plan_never_executes_even_with_review(self):
        bad = plan_with(ops=[{"op": "restart", "args": ["104", "x;reboot"], "why": "x"}])
        self.write_plan(bad)
        self.review(hostop.plan_sha(bad))
        self.assertEqual(self.run_h("execute").returncode, 1)
        self.assertEqual(self.ssh_calls(), [])

    # HOM-530 (WF-07): intent before, result after every op.
    def journal(self):
        p = self.d / "host-op-journal.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def test_journal_records_intent_then_result(self):
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        self.assertEqual(self.run_h("execute").returncode, 0)
        j = self.journal()
        self.assertEqual([(e["event"], e["i"]) for e in j],
                         [("intent", 0), ("result", 0), ("intent", 1), ("result", 1)])
        self.assertTrue(all(e["plan_sha256"] == hostop.plan_sha(GOOD) for e in j))
        self.assertEqual((j[2]["op"], j[2]["args"]), ("restart", ["104", "caddy.service"]))
        self.assertEqual(j[3]["rc"], 0)
        res = json.loads((self.d / "host-op-result.json").read_text())
        self.assertEqual(res["status"], "ok")
        self.assertEqual([x["status"] for x in res["results"]], ["done", "done"])

    def test_crash_after_intent_gives_unknown_and_no_ssh(self):
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        r = self.run_h("execute", FAKE_CRASH_ON="restart")
        self.assertEqual(r.returncode, -9)                  # killed during the restart op
        self.assertEqual(self.journal()[-1]["event"], "intent")
        calls = self.ssh_calls()
        r = self.run_h("execute")
        self.assertEqual(r.returncode, hostop.RC_UNKNOWN, r.stdout)
        self.assertIn("skutek nieznany", r.stdout)
        self.assertEqual(self.ssh_calls(), calls)           # no ssh in the second run
        res = json.loads((self.d / "host-op-result.json").read_text())
        self.assertEqual(res["status"], "skutek nieznany")
        self.assertEqual([x["status"] for x in res["results"]], ["done-earlier", "unknown"])
        self.assertEqual(self.journal()[-1]["event"], "refused")
        # Still refused on a third run: only the owner clears it.
        self.assertEqual(self.run_h("execute").returncode, hostop.RC_UNKNOWN)
        self.assertEqual(self.ssh_calls(), calls)

    def test_torn_result_line_stays_unknown(self):
        self.write_plan(GOOD)
        sha = hostop.plan_sha(GOOD)
        self.review(sha)
        hostop.journal_append(str(self.d), {"event": "intent", "plan_sha256": sha, "i": 0,
                                            "op": "snapshot", "args": ["104", "before-caddy"]})
        with open(self.d / "host-op-journal.jsonl", "a") as f:
            f.write('{"event": "result", "plan_sha2')     # crash while writing the result
        self.assertEqual(self.run_h("execute").returncode, hostop.RC_UNKNOWN)
        self.assertEqual(self.ssh_calls(), [])

    def test_half_done_plan_runs_only_the_rest(self):
        # Run 1: snapshot ok, restart fails (a known result). Run 2 repeats only the restart.
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        self.assertEqual(self.run_h("execute", FAKE_FAIL_RESTART="1").returncode, 1)
        self.assertEqual(len(self.ssh_calls()), 2)
        r = self.run_h("execute")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.ssh_calls()[2:], ["pve-op restart 104 caddy.service"])
        res = json.loads((self.d / "host-op-result.json").read_text())
        self.assertEqual([x["status"] for x in res["results"]], ["done-earlier", "done"])
        # Run 3: everything done; no ssh at all.
        self.assertEqual(self.run_h("execute").returncode, 0)
        self.assertEqual(len(self.ssh_calls()), 3)

    def test_crash_between_ops_runs_only_the_rest(self):
        # Killed after op 0's result, before op 1's intent.
        self.write_plan(GOOD)
        sha = hostop.plan_sha(GOOD)
        self.review(sha)
        o = GOOD["ops"][0]
        for ev in ({"event": "intent"}, {"event": "result", "rc": 0}):
            hostop.journal_append(str(self.d), {**ev, "plan_sha256": sha, "i": 0, "op": o["op"], "args": o["args"]})
        self.assertEqual(self.run_h("execute").returncode, 0)
        self.assertEqual(self.ssh_calls(), ["pve-op restart 104 caddy.service"])

    def test_finished_ops_of_another_plan_are_not_skipped(self):
        other = plan_with(task="HOM-82: other")
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        o = GOOD["ops"][0]
        for ev in ({"event": "intent"}, {"event": "result", "rc": 0}):
            hostop.journal_append(str(self.d), {**ev, "plan_sha256": hostop.plan_sha(other), "i": 0,
                                                "op": o["op"], "args": o["args"]})
        self.assertEqual(self.run_h("execute").returncode, 0)
        self.assertEqual(len(self.ssh_calls()), 2)

    def test_unknown_of_a_rewritten_plan_still_blocks(self):
        # Review note on f387bc6: replanning changes `why`, so the hash; the unknown must still block.
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        self.run_h("execute", FAKE_CRASH_ON="restart")
        calls = self.ssh_calls()
        rewritten = json.loads(json.dumps(GOOD))
        rewritten["ops"][1]["why"] = "reload config, second try"
        self.write_plan(rewritten)
        self.assertEqual(self.run_h("validate").returncode, 0)
        self.review(hostop.plan_sha(rewritten))
        r = self.run_h("execute")
        self.assertEqual(r.returncode, hostop.RC_UNKNOWN, r.stdout)
        self.assertIn("pve-op restart 104 caddy.service", r.stdout)
        self.assertEqual(self.ssh_calls(), calls)

    def test_validate_keeps_journal(self):
        self.write_plan(GOOD)
        self.review(hostop.plan_sha(GOOD))
        self.run_h("execute", FAKE_CRASH_ON="restart")
        self.assertEqual(self.run_h("validate").returncode, 0)
        self.review(hostop.plan_sha(GOOD))
        self.assertEqual(self.run_h("execute").returncode, hostop.RC_UNKNOWN)

    def test_jev_shadow_without_client_does_not_block(self):
        self.write_plan(GOOD)
        self.assertEqual(self.run_h("jev").returncode, 0)
        self.assertEqual(self.run_h("jev", HOSTOP_JEV_ENFORCE="1").returncode, 1)

    def test_usage(self):
        r = subprocess.run([sys.executable, str(HOSTOP), "rm", str(self.d)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
