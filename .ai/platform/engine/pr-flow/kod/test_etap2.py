#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/etap2: one stage-2 result per PR head SHA (HOM-800)."""
import contextlib
import functools
import importlib.machinery
import importlib.util
import io
import json
import os
import signal
import subprocess
import sys
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = Path(__file__).resolve().parent
SHA = "c" * 40


def load():
    loader = importlib.machinery.SourceFileLoader("etap2_test", str(HERE / "etap2"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


et = load()
REAL_RUN_WORKER = et.run_worker
REAL_POLICY_SOURCE = et.policy_source
REAL_POLICY_AT = et.policy_at
# no unit test reads git: the plan's inputs are these files unless a test restores the real read
_HOME = HERE.parents[4] / et.PVE_OP_HOME
_POLICY = tuple((_HOME / n).read_bytes() for n in ("policy.toml", "pve-op"))
POLICY_STUBS = [mock.patch.object(et, name, return_value=_POLICY) for name in ("policy_source", "policy_at")]
REAL_EXCEPTION_AT = et.exception_at
POLICY_STUBS.append(mock.patch.object(et, "exception_at", return_value=None))  # main has no deploy-exception.yaml
# every plan() parses the whole pve-op program again; the same bytes give the same answer
POLICY_STUBS.append(mock.patch.object(et, "parse_ops", functools.lru_cache(maxsize=None)(et.parse_ops)))


def setUpModule():
    for stub in POLICY_STUBS:
        stub.start()


def tearDownModule():
    for stub in POLICY_STUBS:
        stub.stop()

ENV = threading.Lock()
# HOM-1324: s for every "at most" wait of a thread or a call; a CT frozen by the nightly vzdump
# snapshot or starved by parallel stage-2 runs must not end it, a passing run never reaches it
LONG = 120


def in_process(number, sha, przebieg):
    """et.run_worker without a process: the real worker body, its error as the exit code."""
    try:
        et.oblicz(number, sha, przebieg)
    except Exception as e:  # noqa: BLE001
        return 2, str(e)
    return 0, ""

# A worker process that saves a passing result in the private file of its run and is then killed.
KILLED_WORKER = """
import importlib.machinery, importlib.util, os, signal, sys
loader = importlib.machinery.SourceFileLoader('e', sys.argv[1])
e = importlib.util.module_from_spec(importlib.util.spec_from_loader('e', loader))
loader.exec_module(e)
e.DIR, sha, run = sys.argv[2:5]
e.write_result({'sha': sha, 'przebieg': run, 'ok': True, 'findings': [],
                'run_checks': {'ok': True, 'tail': 'killed'}}, run + '.json')
assert os.path.exists(e.path_of(sha, run + '.json'))
os.kill(os.getpid(), signal.SIGKILL)
"""
# Tests with a second thread need Linux files and flock: Windows refuses to remove a file another
# thread reads. etap2 runs only in CT 103/104.
THREADS = unittest.skipIf(et.fcntl is None, "needs Linux files and flock (run in CT 103/104)")
STACK = [{"filename": "deploy/homepage/compose.yaml", "status": "modified"}]
PLAN = ("Closes HOM-1\n\n## Zmiany\n- x\n\nWdrożenie: `ssh pve-op app-deploy homepage`; Sprawdzenie: smoke i curl 200; "
        "Wycofanie: app-deploy wycofuje sam po czerwonym smoke\n")


def published(res, przebieg):
    """What a successful run leaves: the worker's private file, then the publication."""
    res = dict(res, przebieg=przebieg)
    et.write_result(res, przebieg + ".json")
    et.write_result(res)


def run_name(pid, letter):
    return "%d-%s" % (pid, letter * 32)


def result(**kw):
    res = {"sha": SHA, "pr": 7, "klasa": "B", "body_sha256": et.body_hash(PLAN),
           "plan_key": et.plan_key(PLAN, et.policy_source()),
           "run_checks": {"ok": True, "exit": 0}, "k1_k3": {"wymagany": True, "ok": True},
           "model_prompt": {"paths": [], "ok": True},
           "plan_wdrozenia": et.plan(PLAN, STACK, "B")}
    res.update(kw)
    return et.podsumuj(res)


STEP_GAP = "metoda: część `Wdrożenie:` ma brzmieć dokładnie: %s"
NL = chr(10)
D = "`ssh pve-op app-deploy homepage`"
C = "`ssh pve-op deploy smoke`"
CHECK_GAP = "`Sprawdzenie: <jak sprawdzić po wdrożeniu>` (w linii etykiety; sama nazwa celu to nie sprawdzenie)"
ROLL_GAP = "`Wycofanie: <jak cofnąć>` (w linii etykiety; nie `brak`, nie `bez`)"
CHECK_CMD = "Sprawdzenie: pve-op tylko jako cała komenda `ssh pve-op <operacja odczytu> …` w backtickach"
ROLL_CMD = "Wycofanie: pve-op tylko jako cała komenda `ssh pve-op <operacja zmieniająca> …` w backtickach"
COMP = [{"filename": "deploy/smoke/smoke.py"}]
TWO = [{"filename": "deploy/homepage/a.yaml"}, {"filename": "deploy/smoke/smoke.py"}]


def body(step=D, check="curl", back="revert"):
    return "Wdrożenie: %s; Sprawdzenie: %s; Wycofanie: %s" % (step, check, back) + NL


class RulesTest(unittest.TestCase):
    def test_plan_needs_method_check_and_rollback(self):
        """A1: a class B stack change has three labelled parts: Wdrożenie, Sprawdzenie, Wycofanie."""
        self.assertTrue(et.plan(PLAN, STACK, "B")["ok"])
        self.assertEqual(et.plan("Wdrożenie: " + D + NL, STACK, "B")["braki"], [CHECK_GAP, ROLL_GAP])

    def test_the_step_is_the_generated_commands_and_nothing_else(self):
        """HOM-1143 A1, A2: one canonical command per target; any other text is a gap that shows it."""
        two = D + ", " + C
        for files, step in ((STACK, D), (COMP, C), (TWO, two), (STACK, "**" + D + "**"), (STACK, "  " + D + " ")):
            self.assertTrue(et.plan(body(step), files, "B")["ok"], step)
        bad = [(STACK, "`ssh pve-op deploy homepage`"), (COMP, "`ssh pve-op app-deploy smoke`"),
               (STACK, "ssh pve-op app-deploy homepage"), (STACK, "`app-deploy homepage`"),
               (STACK, "po scaleniu " + D), (STACK, D + " i smoke"), (STACK, D + ", " + D),
               (STACK, D + ' && ssh pve-op "deploy" homepage'), (STACK, "`sudo ssh pve-op app-deploy homepage`"),
               (STACK, "`ssh pve-op  app-deploy homepage.old`"), (STACK, "`ssh pve-op app-deploy homepage.bak`"),
               (STACK, "`ssh pve-op app-deploy homepage.`"), (TWO, D), (TWO, C + ", " + D), (STACK, ""),
               (STACK, D + "."), (STACK, D + "-"), (STACK, D + "--"), (STACK, D + " -"), (STACK, D + "!"),
               (STACK, D + ","), (STACK, D + "..."), (STACK, D + "-."), (STACK, D + ":")]
        for files, step in bad:
            want = {1: {"deploy/homepage/compose.yaml": D, "deploy/homepage/a.yaml": D,
                        "deploy/smoke/smoke.py": C}.get(files[0]["filename"]), 2: two}[len(files)]
            self.assertEqual(et.plan(body(step), files, "B")["braki"], [STEP_GAP % want], step)

    def test_pve_op_in_check_and_rollback_is_one_whole_command(self):
        """HOM-1143 A3: Sprawdzenie reads state, Wycofanie changes it; anything else with pve-op is a gap."""
        read = ("`ssh pve-op logs 109 orca.service`", "`ssh pve-op logs 109 orca.service --lines 50` i curl",
                "`ssh pve-op status 109 orca.service`", "smoke, potem `ssh pve-op app-diff homepage`")
        change = ("`ssh pve-op app-rollback homepage`", "revert PR i `ssh pve-op app-deploy homepage`",
                  "`ssh pve-op deploy-rollback smoke`")
        for check, back in zip(read, change + change[:1]):
            p = et.plan(body(check=check, back=back), STACK, "B")
            self.assertTrue(p["ok"], (check, back, p["braki"]))
        neither = ("ssh pve-op logs 109", "`pve-op logs 109`", "`sudo ssh pve-op logs 109`",
                   "`timeout 9 ssh pve-op logs 109`", "`ssh -T pve-op logs 109`",
                   "`ssh 'pve-op' logs 109`", '`ssh pve-op "logs" homepage`', "`ssh root@pve-op logs 109`",
                   "`ssh pve-op logs 109; ssh pve-op app-deploy homepage`", "`ssh pve-op logs 109",
                   "``ssh pve-op logs 109``", "`ssh pve-op`", "`ssh pve-op nowa-operacja x`", "ssh PVE-OP x",
                   "`ssh pve-op logs 109` i ssh pve-op logs x", "`ssh pve-op logs  homepage`",
                   "`deploy/pve-op/policy.toml`")
        for text in neither:
            self.assertEqual(et.plan(body(check=text), STACK, "B")["braki"], [CHECK_CMD], text)
            self.assertEqual(et.plan(body(back=text), STACK, "B")["braki"], [ROLL_CMD], text)
        for text in change:
            self.assertEqual(et.plan(body(check=text), STACK, "B")["braki"], [CHECK_CMD], text)
        for text in read:
            self.assertEqual(et.plan(body(back=text), STACK, "B")["braki"], [ROLL_CMD], text)

    def test_every_pve_op_mention_in_a_part_validates_on_any_line(self):
        """HOM-1143 B5 (run 7d59a4d71279): bare or backticked pve-op on the label line or a continuation line."""
        def text(check_lines, back_lines):
            return NL.join(["Wdrożenie: " + D, "Sprawdzenie: " + check_lines, "Wycofanie: " + back_lines]) + NL
        read, change = "`ssh pve-op app-diff homepage`", "`ssh pve-op app-rollback homepage`"
        bad = ("ssh pve-op logs 109", "pve-op app-diff homepage", "`pve-op app-diff homepage`",
               "`ssh pve-op app-diff homepage -`","`ssh pve-op bogus x`", "`ssh pve-op app-diff homepage;`")
        for cmd in bad:
            for first, rest in ((cmd, ""), ("curl", cmd), ("curl", "a" + NL + cmd), (read, cmd), (cmd, read)):
                joined = first + (NL + rest if rest else "")
                self.assertEqual(et.plan(text(joined, change), STACK, "B")["braki"], [CHECK_CMD], joined)
            for first, rest in ((cmd, ""), ("revert", cmd), ("revert", "a" + NL + cmd), (change, cmd)):
                joined = first + (NL + rest if rest else "")
                self.assertEqual(et.plan(text(read, joined), STACK, "B")["braki"], [ROLL_CMD], joined)
        self.assertTrue(et.plan(text("curl" + NL + read, "revert" + NL + change), STACK, "B")["ok"])
        # a continuation line never fills an empty label line (B3)
        self.assertEqual(et.plan(text("", change), STACK, "B")["braki"], [CHECK_GAP])
        self.assertEqual(et.plan(text("curl" + NL + "x", ""), STACK, "B")["braki"], [ROLL_GAP])

    def test_a_line_after_the_wdrozenie_line_is_part_of_the_plan(self):
        """HOM-1143 B5 (run 01e3fd9e329b): text under `Wdrożenie:` is compared in A2, pve-op on it is checked in A3."""
        for extra in ("and also ssh pve-op deploy y", "then pve-op restart 109 x.service", "tekst"):
            inline = "Wdrożenie: %s; Sprawdzenie: curl; Wycofanie: revert%s" % (D, NL + extra) + NL
            # plain text after an inline plan is only a continuation of its last label (B3); pve-op on it is checked
            self.assertEqual(et.plan(inline, STACK, "B")["ok"], "pve-op" not in extra, extra)
            under = "Wdrożenie: " + D + NL + extra + NL + "Sprawdzenie: curl" + NL + "Wycofanie: revert" + NL
            self.assertFalse(et.plan(under, STACK, "B")["ok"], extra)
        ok = "Wdrożenie: " + D + NL + "Sprawdzenie: curl" + NL + "Wycofanie: revert" + NL
        self.assertTrue(et.plan(ok, STACK, "B")["ok"])

    def test_an_escaped_opening_backtick_is_not_a_command_span(self):
        """HOM-1143 B5 (run 2e389a5dd671): GitHub shows `\\`ssh pve-op ...`` as plain text, so it is no backticked command."""
        self.assertEqual(et.plan(body(check="\\`ssh pve-op app-diff homepage`"), STACK, "B")["braki"], [CHECK_CMD])
        self.assertEqual(et.plan(body(back="\\`ssh pve-op app-rollback homepage`"), STACK, "B")["braki"], [ROLL_CMD])
        self.assertTrue(et.plan(body(check="`ssh pve-op app-diff homepage`"), STACK, "B")["ok"])

    def test_only_a_complete_markdown_code_span_is_a_command(self):
        """HOM-1143 B5 (run 3a3bf28545ea): backtick runs of different length do not make a span, the way GitHub reads them."""
        cmd = "ssh pve-op app-diff homepage"
        for text in ("```" + cmd + "`", "`" + cmd + "```", "``" + cmd + "`", "`" + cmd + "``", "`` " + cmd + " ``",
                     "`x` ``" + cmd + "`", "` `" + cmd + "`"):
            self.assertEqual(et.plan(body(check=text), STACK, "B")["braki"], [CHECK_CMD], text)
        for text in ("`" + cmd + "`", "`x` and `" + cmd + "`", "``" + cmd + "``"):
            self.assertTrue(et.plan(body(check=text), STACK, "B")["ok"], text)

    def test_an_argument_longer_than_pve_op_allows_is_not_a_command(self):
        """HOM-1143 B5 (run 171d2925f4ba): pve-op caps a token at 64 characters and a stack or component name at 40."""
        ok, bad = "a" * 64, "a" * 65
        for cmd, check in (("status 104 %s.service", True),):  # the target is pve or 3-4 digits now, only the unit can be long
            good = "`ssh pve-op " + cmd % (ok if "." not in cmd else "a" * 56) + "`"
            over = "`ssh pve-op " + cmd % bad + "`"
            self.assertTrue(et.plan(body(check=good), STACK, "B")["ok"], good)
            self.assertEqual(et.plan(body(check=over), STACK, "B")["braki"], [CHECK_CMD], over)
        self.assertTrue(et.plan(body(check="`ssh pve-op app-diff " + "a" * 40 + "`"), STACK, "B")["ok"])
        self.assertEqual(et.plan(body(check="`ssh pve-op app-diff " + "a" * 41 + "`"), STACK, "B")["braki"], [CHECK_CMD])
        self.assertTrue(et.plan(body(back="`ssh pve-op deploy-rollback " + "a" * 40 + "`"), STACK, "B")["ok"])
        self.assertEqual(et.plan(body(back="`ssh pve-op deploy-rollback " + "a" * 41 + "`"), STACK, "B")["braki"], [ROLL_CMD])

    def test_app_operations_take_a_stack_name_and_both_deploy_layouts_need_a_plan(self):
        """HOM-1143 B5 (run 1a33ee6fda96): pve-op reads the app argument as a stack name; automerge knows two layouts."""
        self.assertEqual(et.plan(body(check="`ssh pve-op app-diff spliit.bak`"), STACK, "B")["braki"], [CHECK_CMD])
        self.assertEqual(et.plan(body(back="`ssh pve-op app-rollback spliit.bak`"), STACK, "B")["braki"], [ROLL_CMD])
        self.assertTrue(et.plan(body(back="`ssh pve-op app-rollback homepage`"), STACK, "B")["ok"])
        files = [{"filename": ".ai/modules/homepage/kod/compose.yml"}, {"filename": ".ai/modules/beets/agent/agent.yaml"},
                 {"filename": ".ai/modules/spliit/kod/README.md"}, {"filename": "deploy/jellyfin/x.yml"}]
        self.assertEqual(et.deploy_targets(files), ["homepage", "jellyfin"])

    def test_domain_code_and_wiring_files_name_their_stack(self):
        """HOM-2177 A2: the kod/ of a domain and the generated wiring app-deploy adds to a stack."""
        code, wiring = ".ai/domains/obieg/kod/", ".ai/domains/_spiecie/"
        def targets(*names):
            return et.deploy_targets([{"filename": n} for n in names])
        self.assertEqual(targets(code + "docker-compose.yml"), ["obieg"])
        self.assertEqual(targets(wiring + "homepage/docker-compose.override.yml"), ["homepage"])
        self.assertEqual(targets(code + "README.md", code + "test_x.py", ".ai/domains/obieg/domena.yaml",
                                 wiring + "x.json"), [])
        # only app-deploy ships wiring: a unit that is no app stack has nothing to deploy for it
        self.assertEqual(targets(wiring + "smoke/x.json", wiring + "vaultwarden/x.json"), [])
        # a rename is judged by both of its names
        moved = {"filename": code + "a.yml", "previous_filename": ".ai/modules/homepage/kod/a.yml"}
        self.assertEqual(et.deploy_targets([moved]), ["homepage", "obieg"])
        plan = et.plan("", [{"filename": wiring + "homepage/docker-compose.override.yml"}], "B")
        self.assertTrue(plan["wymagany"])
        self.assertIn("`ssh pve-op app-deploy homepage`", " ".join(plan["braki"]))

    def test_plan_key_covers_the_stack_list(self):
        """HOM-2177 A2: the stack list decides about wiring files, so a new list re-reads the saved plan."""
        with tempfile.TemporaryDirectory() as d:
            for name in ("etap2", "klasy.json"):
                shutil.copy(HERE / name, d)
            with mock.patch.object(et, "HERE", d):
                before = et.plan_key("x", None)
                (Path(d) / "klasy.json").write_text('{"stosy": []}')
                self.assertNotEqual(et.plan_key("x", None), before)

    def test_jev_measurement_data_alone_needs_no_deploy_plan(self):
        """HOM-2052 A1-A3: only .ai/platform/engine/jev/kod/data/<name>.jsonl is no deploy target, path by path."""
        jev = ".ai/platform/engine/jev/kod/"
        data = {"filename": jev + "data/x.jsonl"}
        moved = {"filename": jev + "data/y.jsonl", "previous_filename": jev + "data/x.jsonl"}
        self.assertEqual(et.deploy_targets([data, moved]), [])
        self.assertFalse(et.plan("", [data], "B")["wymagany"])
        self.assertEqual(et.deploy_targets([data, {"filename": "deploy/homepage/a.yaml"}]), ["homepage"])
        for name in ("measure.py", "data/x.py", "data/x.json", "data/sub/x.jsonl", "data/x.jsonl.py", "data/x.jsonl\n",
                     "data/.jsonl", "results/x.jsonl", "x.jsonl"):
            other = {"filename": jev + name}
            self.assertEqual(et.deploy_targets([data, other]), ["jev"], name)
            self.assertFalse(et.plan("", [data, other], "B")["ok"], name)
            # a rename is judged by both of its names
            self.assertEqual(et.deploy_targets([dict(data, previous_filename=jev + name)]), ["jev"], name)
        self.assertEqual(et.deploy_targets([{"filename": ".ai/platform/engine/tokens/kod/data/x.jsonl"}]), ["tokens"])

    ENGINE = ".ai/platform/engine/"
    LEDGER = {"filename": ENGINE + "ledger/kod/zdarzenie"}
    NOTHING = b"policy:\n  none: 'run from main-ro; nothing is installed on a host'\n  deployed_by: 'the merge'\nsmoke:\n  stack: x\n"

    def main_says(self, **records):
        """origin/main holds these deploy-exception.yaml files: engine unit name -> bytes."""
        have = {self.ENGINE + unit: data for unit, data in records.items()}
        return mock.patch.object(et, "exception_at", side_effect=lambda unit, *a: have.get(unit))

    def test_a_unit_with_nothing_installed_needs_no_deploy_plan(self):
        """HOM-2276 A1: with the record the repo really has; the same unit without it is refused."""
        real = (HERE.parents[1] / "ledger/deploy-exception.yaml").read_bytes()
        self.assertEqual(et.klasa([dict(self.LEDGER, status="modified")]), "B")
        with self.main_says(ledger=real):
            self.assertEqual(et.plan("", [self.LEDGER], "B"), {"wymagany": False, "ok": True, "cele": [], "braki": []})
            self.assertTrue(et.plan_verdict("", [self.LEDGER], "B", lambda: _POLICY)[0]["ok"])

    def test_an_uncertain_record_keeps_the_unit_a_deploy_target(self):
        """HOM-2276 A2: no record, an unreadable one or other words; the gate still refuses."""
        good = self.NOTHING
        for record in (None, b"", b"\xff\xfe" + good, good + b"\xff", good.replace(b"nothing is", b"it is"),
                       good.replace(b"on a host'", b"on a host except CT 103'"), good.replace(b"  none:", b"  # none:"),
                       good.replace(b"  none:", b"  deployed_by:"), good.replace(b"policy:", b"smoke:"),
                       b"smoke:\n  none: 'nothing is installed on a host'\npolicy:\n  none: 'the owner copies it'\n",
                       b"policy:\n  none: 'the owner copies it'\nsmoke:\n  none: 'nothing is installed on a host'\n"):
            with self.main_says(ledger=record):
                verdict = et.plan_verdict("", [self.LEDGER], "B", lambda: _POLICY)[0]
                self.assertIn("ledger nie ma w policy.toml; dodaj go do [apps] albo [deploy]", verdict["braki"], record)
        self.assertTrue(et.nothing_installed(good))
        self.assertTrue(et.nothing_installed(good.replace(b"\n", b"\r\n")))
        slow = subprocess.TimeoutExpired("git show", 120)
        with mock.patch.object(et, "exception_at", side_effect=slow):  # a hung git: a failing plan, never saved
            verdict, key = et.plan_verdict("", [self.LEDGER], "B", lambda: _POLICY)
        self.assertEqual((verdict["ok"], key), (False, None))

    def test_the_record_is_the_one_on_main_read_after_the_policy_fetch(self):
        """HOM-2276 A3: a PR that adds or rewrites the record is judged by main's; a failed read is no record."""
        own = {"filename": self.ENGINE + "ledger/deploy-exception.yaml", "status": "added"}
        calls = []
        def run(cmd, **kw):
            calls.append(cmd)
            return mock.Mock(returncode=128, stdout=self.NOTHING, stderr=b"gone")
        with mock.patch.object(et, "exception_at", REAL_EXCEPTION_AT), \
                mock.patch.object(et.subprocess, "run", side_effect=run):
            verdict = et.plan_verdict("", [self.LEDGER, own], "B", lambda: calls.append("policy") or _POLICY)[0]
        self.assertEqual(calls, ["policy", ["git", "show", "origin/main:.ai/platform/engine/ledger/deploy-exception.yaml"]])
        self.assertEqual(verdict["cele"], ["ledger"])
        self.assertFalse(verdict["ok"])
        ok = mock.Mock(returncode=0, stdout=self.NOTHING, stderr=b"")
        with mock.patch.object(et, "exception_at", REAL_EXCEPTION_AT), \
                mock.patch.object(et.subprocess, "run", return_value=ok):
            self.assertTrue(et.plan_verdict("", [self.LEDGER], "B", lambda: _POLICY)[0]["ok"])

    def test_a_mixed_pr_still_needs_the_plan_of_its_component(self):
        """HOM-2276 A4: path by path, both names of a rename."""
        with self.main_says(ledger=self.NOTHING):
            mixed = et.plan("", [self.LEDGER, *STACK], "B")
            self.assertEqual((mixed["cele"], mixed["ok"]), (["homepage"], False))
            self.assertTrue(et.plan(PLAN, [self.LEDGER, *STACK], "B")["ok"])
            other = self.ENGINE + "tokens/kod/zdarzenie"
            for new, old in ((self.LEDGER["filename"], other), (other, self.LEDGER["filename"])):
                moved = {"filename": new, "previous_filename": old}
                self.assertEqual(et.plan("", [moved], "B")["cele"], ["tokens"], new)
            # the record belongs to the folder, not to the name
            self.assertEqual(et.plan("", [{"filename": "deploy/ledger/x.yml"}], "B")["cele"], ["ledger"])

    def test_an_html_comment_marker_inside_a_code_span_is_literal_text(self):
        """HOM-1143 B5 (run 1834f2b61fe3): GitHub shows a comment marker in a code span as text, so the span is no command."""
        bad = "`ssh<!--note-->pve-op app-diff homepage`"
        self.assertEqual(et.plan(body(check=bad), STACK, "B")["braki"], [CHECK_CMD], bad)
        # a comment outside a span is still dropped
        self.assertTrue(et.plan(body(check="`ssh pve-op app-diff homepage`<!-- x -->"), STACK, "B")["ok"])

    def test_a_plan_inside_a_markdown_code_block_is_no_plan(self):
        """HOM-1143 B5 (run 773cecc4cd9b): GitHub shows a fenced block as literal text, so what is in it is not the plan."""
        none = et.plan("tekst bez planu" + NL, STACK, "B")
        self.assertFalse(none["ok"])
        real = body(check="`ssh pve-op app-diff homepage`")
        for o, c in (("```", "```"), ("~~~", "~~~"), ("```text", "```"), ("````", "````"), ("   ```", "   ```"), ("- ```", "  ```"),
                     ("```", ""), ("~~~", "")):  # the last two: an unclosed block runs to the end
            fenced = "Opis" + NL + o + NL + real + (c + NL if c else "")
            self.assertEqual(et.plan(fenced, STACK, "B")["braki"], none["braki"], fenced)
        # a block that is not closed by a shorter or other fence stays open
        self.assertFalse(et.plan("````" + NL + real + "```" + NL, STACK, "B")["ok"])
        # the plan outside the block still counts, before and after it
        for text in (real + "```" + NL + "ssh pve-op app-deploy x" + NL + "```" + NL, "```" + NL + "x" + NL + "```" + NL + real):
            self.assertTrue(et.plan(text, STACK, "B")["ok"], text)

    def test_a_command_with_missing_or_extra_arguments_is_not_a_command(self):
        """HOM-1143 B5: pve-op refuses `status` without a target and unit; the plan must not call it a check."""
        for text in ("`ssh pve-op status`", "`ssh pve-op logs 109`", "`ssh pve-op app-diff`",
                     "`ssh pve-op status 109 orca.service extra`", "`ssh pve-op help x`"):
            self.assertEqual(et.plan(body(check=text), STACK, "B")["braki"], [CHECK_CMD], text)
        for text in ("`ssh pve-op app-rollback`", "`ssh pve-op app-rollback homepage extra`", "`ssh pve-op snapshot 110`"):
            self.assertEqual(et.plan(body(back=text), STACK, "B")["braki"], [ROLL_CMD], text)

    def test_the_options_and_values_follow_the_syntax_of_pve_op(self):
        """HOM-1143 B5 (run 8ad04ced47f8): `logs` takes `--since N{m,h,d}` and `--lines 1..500`, each once, with a value."""
        bad = ("logs 109 orca.service --lines", "logs 109 orca.service --since", "logs 109 orca.service --since 5",
               "logs 109 orca.service --lines 501", "logs 109 orca.service --lines 0", "logs 109 orca.service --bogus 1",
               "logs 109 orca.service --lines 5 --lines 6", "logs 109 orca.service --lines 5 --since",
               "status 104 orca", "logs 104 orca --lines 5", "status 104 orca.service.bak", "status 104 orca.srvice",
               "recent x", "recent 5 6", "recent 0", "drift x", "diag 109 foo", "diag 109")
        good = ("logs 109 orca.service --since 30m --lines 50", "logs 109 orca.service --lines 500 --since 2h",
                "logs 109 orca.service --since 1d", "recent", "recent 20", "drift", "drift json", "diag 109 disk",
                "deploy-diff smoke", "app-diff homepage", "help", "status 104 orca.service",
                "logs 104 orca.timer --lines 5")
        for args in bad:
            self.assertEqual(et.plan(body(check="`ssh pve-op %s`" % args), STACK, "B")["braki"], [CHECK_CMD], args)
        for args in good:
            self.assertTrue(et.plan(body(check="`ssh pve-op %s`" % args), STACK, "B")["ok"], args)
        for args in ("restart 104 orca", "run-unit 104 orca.sh", "snapshot 110 bad!name", "snapshot 110 1abc", "deploy-rollback Smoke", "mkdir-app 109 Bad"):
            self.assertEqual(et.plan(body(back="`ssh pve-op %s`" % args), STACK, "B")["braki"], [ROLL_CMD], args)
        for args in ("restart 104 orca.service", "run-unit 104 x.timer", "snapshot 110 before-x", "deploy-rollback smoke", "mkdir-app 109 new-app", "app-rollback homepage"):
            self.assertTrue(et.plan(body(back="`ssh pve-op %s`" % args), STACK, "B")["ok"], args)

    def test_the_target_of_pve_op_is_pve_or_a_guest_id(self):
        """HOM-1143 B5 (run 11c329c3f8ab): the target of status, logs, diag, restart, run-unit, snapshot, apt-upgrade, mkdir-app is `pve` or a 3-4 digit guest ID, never a name."""
        bad = ("status homepage docker.service", "logs homepage orca.service", "diag homepage disk",
               "status 10 orca.service", "status 01234 orca.service", "status pve2 orca.service")
        good = ("status 101 docker.service", "status pve docker.service", "logs 1000 orca.service", "diag 109 disk")
        for args in bad:
            self.assertEqual(et.plan(body(check="`ssh pve-op %s`" % args), STACK, "B")["braki"], [CHECK_CMD], args)
        for args in good:
            self.assertTrue(et.plan(body(check="`ssh pve-op %s`" % args), STACK, "B")["ok"], args)
        for args in ("restart homepage orca.service", "run-unit homepage x.timer", "mkdir-app homepage new-app", "snapshot homepage before-x", "apt-upgrade homepage"):
            self.assertEqual(et.plan(body(back="`ssh pve-op %s`" % args), STACK, "B")["braki"], [ROLL_CMD], args)
        for args in ("mkdir-app 109 new-app", "snapshot 110 before-x", "apt-upgrade pve"):
            self.assertTrue(et.plan(body(back="`ssh pve-op %s`" % args), STACK, "B")["ok"], args)

    def test_the_argument_counts_cover_every_operation_of_pve_op(self):
        """HOM-1143 B5: a new operation of pve-op without an entry would skip the argument check."""
        read, change = et.parse_ops(_POLICY[1])
        self.assertEqual(set(et.SYNTAX), read | change)

    def test_whitespace_inside_the_step_is_not_collapsed(self):
        """HOM-1143 B5: `app-deploy  homepage` (two spaces) is not the generated command."""
        want = "`ssh pve-op app-deploy homepage`"
        for step in ("`ssh pve-op app-deploy  homepage`", "`ssh pve-op  app-deploy homepage`", "`ssh pve-op app-deploy	homepage`"):
            p = et.plan(body(step=step), STACK, "B")
            self.assertEqual(p["braki"], [STEP_GAP % want], step)
        self.assertTrue(et.plan(body(step=" *%s*; " % want), STACK, "B")["ok"])

    def test_the_operations_are_the_ones_of_pve_op(self):
        """HOM-1143 A3: read from the pve-op file given, never from a copy."""
        ops = b"READ_OPS = {'peek'}" + NL.encode() + b"LANES = {'peek': 0, 'undo': 1}" + NL.encode()
        pol = (_POLICY[0], ops)
        self.assertTrue(et.plan(body(check="`ssh pve-op peek x`", back="`ssh pve-op undo x`"), STACK, "B", pol)["ok"])
        p = et.plan(body(check="`ssh pve-op logs x`"), STACK, "B", pol)
        self.assertEqual(p["braki"], [CHECK_CMD])

    def test_operations_that_are_not_literals_block_without_a_key(self):
        """HOM-1143: same path as an unreadable policy."""
        good = "LANES = {'logs': 0}" + NL
        for source in ("", "READ_OPS = {'logs'}", good, "READ_OPS = set(x)" + NL + good, "READ_OPS = ['logs']" + NL + good,
                       "READ_OPS = 'logs'" + NL + good, "READ_OPS = {1}" + NL + good, "READ_OPS = {'logs'}" + NL
                       + "LANES = ['logs']", "READ_OPS = {'a'}" + NL + "READ_OPS = {'b'}" + NL + good,
                       "READ_OPS = {[1]}" + NL + good, "def (", chr(0)):
            read = lambda: (_POLICY[0], source.encode())
            p, key = et.plan_verdict(PLAN, STACK, "B", read)
            self.assertEqual((p["ok"], key), (False, None), source)
            self.assertIn("nie udało się odczytać", p["odczyt"], source)

    def test_before_the_deploy_ends_the_part_and_hides_no_label(self):
        """HOM-1143: `Przed wdrożeniem:` is its own part that the gate does not read."""
        pre = "Przed wdrożeniem: `ssh pve-op snapshot 110`, poza oknem nocnym"
        for text in ("Wdrożenie: %s; %s; Sprawdzenie: curl; Wycofanie: revert" % (D, pre),
                     "Wdrożenie: %s; Sprawdzenie: curl; Wycofanie: revert; %s" % (D, pre),
                     "## Wdrożenie" + NL + D + NL + pre + NL + "Sprawdzenie: curl" + NL + "Wycofanie: revert",
                     pre + NL + body()):
            p = et.plan(text + NL, STACK, "B")
            self.assertTrue(p["ok"], (text, p["braki"]))
        cases = (("Wdrożenie: %s; Przed wdrożeniem: curl; Wycofanie: revert" % D, [CHECK_GAP]),
                 ("Wdrożenie: %s; Sprawdzenie: Przed wdrożeniem: curl; Wycofanie: revert" % D, [CHECK_GAP]),
                 ("Wdrożenie: %s; Sprawdzenie: curl; Przed wdrożeniem: revert" % D, [ROLL_GAP]),
                 ("Wdrożenie: Przed wdrożeniem: %s; Sprawdzenie: curl; Wycofanie: revert" % D, [STEP_GAP % D]))
        for text, gaps in cases:
            self.assertEqual(et.plan(text + NL, STACK, "B")["braki"], gaps, text)
        text = "## Wdrożenie" + NL + pre + "; Sprawdzenie: curl; Wycofanie: revert" + NL
        self.assertEqual(et.plan(text, STACK, "B")["braki"], [STEP_GAP % D])

    def test_parts_are_empty_only_when_nothing_real_is_left(self):
        for check in ("brak", "bez", "Brak sprawdzenia", "nie dotyczy", "Nie", "n/d", "-", ".", "", "homepage", "ssh"):
            self.assertEqual(et.plan(body(check=check), STACK, "B")["braki"], [CHECK_GAP], check)
        for back in ("brak", "bez", "nie dotyczy", "n/d", "-", "", "homepage", "ssh"):
            self.assertEqual(et.plan(body(back=back), STACK, "B")["braki"], [ROLL_GAP], back)
        # a word that only starts like a negation is a real answer
        p = et.plan(body(check="niezależny curl", back="bezpieczny revert"), STACK, "B")
        self.assertTrue(p["ok"], p)

    def test_a_policy_change_makes_the_pr_class_c_with_no_plan(self):
        """HOM-1143 B5: so pr-utworz never needs the head's own policy."""
        for path in (h + "/" + n for h in (et.PVE_OP_HOME, "deploy/pve-op") for n in ("policy.toml", "pve-op")):
            files = STACK + [{"filename": path, "status": "modified"}]
            self.assertEqual(et.klasa(files), "C")
            self.assertFalse(et.plan("", files, et.klasa(files))["wymagany"])

    def test_check_and_rollback_stand_on_the_line_of_their_label(self):
        """HOM-1143 B3/B5 (review B of 76170751): a later line never fills an empty part, whatever it says."""
        step = "## Wdrożenie" + NL + D + NL
        later = ("Klasa: B", "**Klasa:** B", "- Klasa: B", "`Klasa: B`", "klasa: B", "Closes HOM-1", "Closes: HOM-1",
                 "closes #12", "Refs HOM-1", "Eval: run abc", "OKF-unchanged: x: y", "| A | B |", "---",
                 "zwykły tekst", "- cofnij PR", "```" + NL + "cofnij PR" + NL + "```", "<!-- jak cofnąć -->",
                 "<!--" + NL + "jak cofnąć" + NL + "-->")
        heads = ((step + "Sprawdzenie:", NL + "Wycofanie: revert", CHECK_GAP),
                 (step + "Sprawdzenie: curl" + NL + "Wycofanie:", "", ROLL_GAP))
        for head, rest, gap in heads:
            for line in later:
                for sep in (NL, NL + NL):
                    text = head + sep + line + rest + NL
                    self.assertEqual(et.plan(text, STACK, "B")["braki"], [gap], text)
        full = step + "Sprawdzenie: curl" + NL + "**Wycofanie:** revert" + NL
        for line in later:
            self.assertTrue(et.plan(full + line + NL, STACK, "B")["ok"], line)
        # a comment that spans lines does not pull the next line up to the label
        text = step + "Sprawdzenie: curl" + NL + "Wycofanie: <!--" + NL + "-->Closes HOM-1" + NL
        self.assertEqual(et.plan(text, STACK, "B")["braki"], [ROLL_GAP])

    def test_labels_on_one_line_on_separate_lines_and_in_the_section(self):
        sep = ("Closes HOM-1" + NL + "Wdrożenie: " + D + NL + "Sprawdzenie: curl" + NL
               + "Wycofanie: revert PR" + NL + "Uwagi: x" + NL)
        sec = "## Wdrożenie" + NL + D + NL + "- Sprawdzenie: curl" + NL + "- Wycofanie: revert PR" + NL
        sec2 = "## Wdrożenie" + NL + body()
        bold = "**Wdrożenie:** " + D + "; **Sprawdzenie:** curl; **Wycofanie:** revert" + NL
        for text in (body(), sep, sec, sec2):
            self.assertTrue(et.plan(text, STACK, "B")["ok"], text)
        self.assertTrue(et.plan("## Wdrożenie" + NL + bold, STACK, "B")["ok"], bold)
        # a labelled line not after a `Wdrożenie:` line, outside the section, is not part of the plan
        stray = "Sprawdzenie: curl" + NL + "Wycofanie: revert" + NL + "Wdrożenie: " + D + NL
        self.assertEqual(et.plan(stray, STACK, "B")["braki"], [CHECK_GAP, ROLL_GAP])
        # the line after Wycofanie is its continuation (B5): it is read for pve-op only, never as content
        self.assertEqual(et.plan_text(sep).splitlines()[1:], ["Sprawdzenie: curl", "Wycofanie: revert PR", "Uwagi: x"])

    def test_a_missing_or_repeated_label_is_a_gap(self):
        self.assertEqual(et.plan("Wdrożenie: %s; Sprawdzenie: curl" % D + NL, STACK, "B")["braki"], [ROLL_GAP])
        self.assertEqual(et.plan("Wdrożenie: %s; Wycofanie: revert" % D + NL, STACK, "B")["braki"], [CHECK_GAP])
        dup = body(check="curl; Sprawdzenie: brak")
        self.assertEqual(et.plan(dup, STACK, "B")["braki"], ["etykieta `Sprawdzenie:` występuje więcej niż raz; zostaw jedną"])
        dup = body() + "Wdrożenie: x" + NL
        self.assertEqual(et.plan(dup, STACK, "B")["braki"], ["etykieta `Wdrożenie:` występuje więcej niż raz; zostaw jedną"])
        # the command before any label of the section is the Wdrożenie part; a second label is a repeat
        sec = "## Wdrożenie" + NL + D + "; Wdrożenie: x; Sprawdzenie: curl; Wycofanie: revert" + NL
        self.assertEqual(len(et.plan(sec, STACK, "B")["braki"]), 1)

    def test_a_lower_case_label_inside_a_sentence_is_no_second_label(self):
        """HOM-2335 A3: the sentence of #1791 passes; a real repeat of a label stays a gap."""
        for text in (body(back="`ssh pve-op app-rollback homepage`, gdy to najnowsze wdrożenie: cofa je w całości"),
                     body(back="revert, potem ponowne sprawdzenie: curl"),
                     "## Wdrożenie" + NL + D + "; Sprawdzenie: curl; Wycofanie: cofa wdrożenie: x" + NL):
            self.assertEqual(et.plan(text, STACK, "B")["braki"], [], text)
        gap = "etykieta `%s:` występuje więcej niż raz; zostaw jedną"
        for text, label in ((body() + "Wdrożenie: x" + NL, "Wdrożenie"),
                            (body(back="revert; wdrożenie: x"), "Wdrożenie"),
                            (body(back="revert" + NL + "- wdrożenie: x"), "Wdrożenie"),
                            (body(back="revert, Wdrożenie: x"), "Wdrożenie"),
                            (body(check="wycofanie: revert"), "Wycofanie")):
            self.assertIn(gap % label, et.plan(text, STACK, "B")["braki"], text)
        # the text after the word stays in its part, so its pve-op mentions are still read
        self.assertFalse(et.plan(body(back="revert, gdy wdrożenie: `ssh pve-op recent`"), STACK, "B")["ok"])
        # without another label of that name the word is the label, as before
        self.assertTrue(et.plan("Wdrożenie: %s sprawdzenie: curl, wycofanie: revert" % D + NL, STACK, "B")["ok"])

    def test_target_outside_the_policy_is_rejected(self):
        """HOM-1143: a target in neither list gets a clear message; the given policy decides."""
        files = [{"filename": "deploy/nowy-x/a.yaml"}]
        text = body("`ssh pve-op app-deploy nowy-x`")
        p = et.plan(text, files, "B")
        self.assertEqual(p["braki"], ["nowy-x nie ma w policy.toml; dodaj go do [apps] albo [deploy]"])
        head = (b'[apps]' + bytes([10]) + b'stacks = ["nowy-x"]' + bytes([10]), _POLICY[1])
        self.assertTrue(et.plan(text, files, "B", head)["ok"])

    def test_the_policy_is_the_just_fetched_tip_of_main(self):
        """HOM-1143 B3: never the checkout's file, never the PR head, never a ref that was not just fetched."""
        done = mock.Mock(returncode=0, stdout=b"x", stderr=b"")
        with mock.patch.object(et, "policy_at", REAL_POLICY_AT), \
                mock.patch.object(et.subprocess, "run", return_value=done) as run:
            self.assertEqual(REAL_POLICY_SOURCE(), (b"x", b"x"))
        self.assertEqual([c[0][0] for c in run.call_args_list],
                         [["git", "fetch", "-q", "origin", "main"],
                          ["git", "show", "origin/main:.ai/platform/services/pve-op/kod/policy.toml"],
                          ["git", "show", "origin/main:.ai/platform/services/pve-op/kod/pve-op"]])

    def test_the_policy_is_read_from_its_one_folder(self):
        """HOM-1906: only the kod/ folder counts; the old deploy/pve-op and a folder with one file fail."""
        new, old = et.PVE_OP_HOME, "deploy/pve-op"
        for have, want in (({new + "/policy.toml", new + "/pve-op"}, new),
                           ({old + "/policy.toml", old + "/pve-op"}, None),
                           ({new + "/policy.toml", old + "/pve-op"}, None), (set(), None)):
            def run(cmd, **kw):
                path = cmd[2].split(":", 1)[1]
                return mock.Mock(returncode=0 if path in have else 128, stdout=path.encode(), stderr=b"gone")
            with mock.patch.object(et.subprocess, "run", side_effect=run), self.subTest(have=sorted(have)):
                if want:
                    self.assertEqual(REAL_POLICY_AT("origin/main"),
                                     ((want + "/policy.toml").encode(), (want + "/pve-op").encode()))
                else:
                    self.assertRaises(OSError, REAL_POLICY_AT, "origin/main")

    def test_a_failed_policy_read_raises(self):
        ok = mock.Mock(returncode=0, stdout=b"", stderr=b"")
        for failing in ("fetch", "show"):
            def run(cmd, **kw):
                text = kw.get("text")
                bad = mock.Mock(returncode=128, stdout="" if text else b"", stderr="gone" if text else b"gone")
                return bad if failing in cmd[1:] else ok
            with mock.patch.object(et, "policy_at", REAL_POLICY_AT), \
                    mock.patch.object(et.subprocess, "run", side_effect=run), self.assertRaises(OSError) as c:
                REAL_POLICY_SOURCE()
            self.assertIn("gone", str(c.exception))

    def test_a_pr_that_touches_the_policy_is_never_class_b(self):
        """HOM-1143: so the plan never needs the head's own policy file."""
        path, other = "deploy/pve-op/policy.toml", {"filename": "deploy/homepage/compose.yaml", "status": "modified"}
        entries = [{"filename": path, "status": s} for s in ("added", "modified", "removed", "changed")]
        for new in ("docs/policy.md", "deploy/homepage/policy.toml", "scripts/raport/policy.toml"):
            entries.append({"filename": new, "previous_filename": path, "status": "renamed"})
        for old in ("docs/policy.toml", "deploy/homepage/policy.toml"):
            entries.append({"filename": path, "previous_filename": old, "status": "renamed"})
        self.assertEqual(et.klasa([other]), "B")
        for e in entries:
            self.assertEqual(et.klasa([other, e]), "C", e)

    def test_hom1368_pr_files_read_patch_and_modes(self):
        """HOM-1368 A1: stage 2 reads `patch`, so a link-only stack move keeps class B as the
        label says; HOM-1320 A1: it reads the file modes, so the same move made executable is C."""
        old, new, base, mb = "deploy/spliit/README.md", ".ai/modules/spliit/kod/README.md", "b" * 40, "d" * 40
        move = {"filename": new, "status": "renamed", "previous_filename": old, "changes": 2,
                "patch": "@@ -3 +3 @@\n-Zobacz [opis](../../docs/spliit.md).\n"
                         "+Zobacz [opis](../../../../docs/spliit.md)."}
        for mode, want in (("100644", "B"), ("100755", "C")):
            api = {"repos/{owner}/{repo}/pulls/7": {"base": {"sha": base}, "head": {"sha": SHA}},
                   "repos/{owner}/{repo}/compare/%s...%s" % (base, SHA): {"merge_base_commit": {"sha": mb}},
                   "repos/{owner}/{repo}/git/trees/%s?recursive=1" % mb: {"tree": [{"path": old, "mode": "100644"}]},
                   "repos/{owner}/{repo}/git/trees/%s?recursive=1" % SHA: {"tree": [{"path": new, "mode": mode}]}}

            def run(argv, **kw):
                if "--jq" in argv:  # the files list: the projection must keep `patch`
                    out = json.dumps(move) + "\n" if "patch" in argv[argv.index("--jq") + 1] else \
                        json.dumps({k: v for k, v in move.items() if k != "patch"}) + "\n"
                else:
                    out = json.dumps(api[argv[-1]])
                return subprocess.CompletedProcess(argv, 0, out, "")
            with mock.patch.object(et.subprocess, "run", run):
                files = et.pr_files(7)
            self.assertEqual(et.klasa(files), want, mode)

    def test_plan_section_counts_and_scope(self):
        text = "## Wdrożenie\n" + D + "; Sprawdzenie: smoke; Wycofanie: poprzedni obraz\n## Uwagi\nx\n"
        self.assertTrue(et.plan(text, STACK, "B")["ok"])
        # not class B, docs, tests and *.md under deploy/ need no plan
        self.assertFalse(et.plan("", STACK, "A")["wymagany"])
        for f in ("deploy/homepage/README.md", "deploy/homepage/test_x.py", "docs/a.md"):
            self.assertFalse(et.plan("", [{"filename": f}], "B")["wymagany"], f)

    def test_summary_and_header(self):
        ok = result()
        self.assertTrue(ok["ok"])
        self.assertEqual(et.naglowek(ok), "S2: pass %s run_checks K1-K3\n" % SHA)
        self.assertEqual(et.naglowek(result(k1_k3={"wymagany": False, "ok": True})),
                         "S2: pass %s run_checks\n" % SHA)
        bad = result(run_checks={"ok": False, "exit": 1, "failed": "Failed: test_x.py"},
                     k1_k3={"wymagany": True, "ok": False, "findings": ["K2 token in a"]},
                     model_prompt={"paths": [".ai/orca/workflows/x.yaml"], "zawiera_main": False,
                                   "ok": False})
        self.assertFalse(bad["ok"])
        self.assertEqual(et.naglowek(bad), "")
        self.assertEqual(bad["findings"][:2], ["run_checks: Failed: test_x.py", "K1–K3: K2 token in a"])
        self.assertIn("nie zawiera origin/main", bad["findings"][2])


RUN_CHECKS_OUT = """Changed files vs origin/main (3):
  .ai/platform/engine/merge-guard/kod/merge_guard/web.py
  .ai/okf/merge-guard-panel.md
  old.txt (removed)

Change types (Verifiability Matrix): any, merge-guard, okf-card
  later (review): pr-review - a review of the head
  later (ci): pr-checks - GitHub Actions

== check_okf.py [okf] (types: any, okf-card) [cache]
OK okf
== test_merge_guard_web.py [merge-guard-tests] (types: merge-guard)
Ran 73 tests

Summary:
  PASS  static     okf: check_okf.py: types: any, okf-card
  FAIL  behavioral merge-guard-tests: test_merge_guard_web.py: exit 1, see output above
  PASS  static     deploy-docs: deploy/ needs docs: docs updated
Failed: test_merge_guard_web.py
"""


class SitoTest(unittest.TestCase):
    """HOM-894: the sieve of run_checks (files, matrix types, chosen and later checks) is kept."""

    def test_a1_the_sieve_of_a_full_output(self):
        s = et.sito(RUN_CHECKS_OUT.splitlines())
        self.assertEqual(s["pliki"], [".ai/platform/engine/merge-guard/kod/merge_guard/web.py",
                                      ".ai/okf/merge-guard-panel.md", "old.txt"])
        self.assertEqual((s["plikow"], s["usuniete"]), (3, ["old.txt"]))
        self.assertEqual(s["typy"], ["any", "merge-guard", "okf-card"])
        self.assertEqual(s["pozniej"], [{"etap": "review", "id": "pr-review"},
                                        {"etap": "ci", "id": "pr-checks"}])
        self.assertEqual(s["wybrane"][0], {"ok": True, "rodzaj": "static", "id": "okf",
                                           "nazwa": "check_okf.py",
                                           "powod": "types: any, okf-card", "cache": True})
        self.assertEqual(s["wybrane"][1], {"ok": False, "rodzaj": "behavioral",
                                           "id": "merge-guard-tests",
                                           "nazwa": "test_merge_guard_web.py",
                                           "powod": "exit 1, see output above", "cache": False})
        self.assertEqual(s["wybrane"][2]["nazwa"], "deploy/ needs docs")

    def test_a1_at_most_100_files_with_the_full_count(self):
        out = ["Changed files vs origin/main (250):"] + ["  f%d.py" % i for i in range(250)]
        s = et.sito(out)
        self.assertEqual((len(s["pliki"]), s["plikow"]), (et.SITO_PLIKI, 250))

    def test_a2_an_output_without_the_lines_gives_empty_lists(self):
        for out in ([], ["run_checks: stopped by signal 15; still running: x"], ["garbage", "  "],
                    ["Summary:", "  PASS  odd"]):
            s = et.sito(out)
            self.assertEqual((s["pliki"], s["typy"], s["wybrane"], s["pozniej"], s["plikow"]),
                             ([], [], [], [], 0), out)

    def test_a1_a3_run_checks_keeps_the_sieve_and_its_end(self):
        def fake_group(argv, cwd, timeout):
            return RUN_CHECKS_OUT, 1
        with mock.patch.object(et, "git", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                mock.patch.object(et, "run_group", fake_group), \
                mock.patch.object(et, "worktree_dir", return_value=_mkdtemp()), \
                mock.patch.object(et.time, "time", return_value=1_800_000_000):
            got = et.run_checks(SHA)
        self.assertEqual(got["koniec"], "2027-01-15T08:00:00Z")
        self.assertEqual(got["sito"]["typy"], ["any", "merge-guard", "okf-card"])
        self.assertFalse(got["ok"])
        self.assertEqual(got["failed"], "Failed: test_merge_guard_web.py")

    def test_hom1324_a1_the_failed_checks_own_output_is_kept(self):
        """HOM-1324 A1: the Summary pushes a failed check's block (its traceback) out of `tail`,
        so `bledy` keeps the end of each failed check's own output."""
        trace = ["FAIL: test_x (test_merge_guard_web.T)", "Traceback (most recent call last):",
                 '  File "test_merge_guard_web.py", line 9, in test_x', "AssertionError: 1 != 2"]
        long_block = ["line %d" % i for i in range(et.TAIL)] + trace
        out = RUN_CHECKS_OUT.replace("Ran 73 tests\n", "\n".join(long_block) + "\nRan 73 tests\n")
        out = out.replace("Summary:\n", "Summary:\n" + "".join(
            "  PASS  behavioral t: test_%d.py: types: any\n" % i for i in range(et.TAIL)))
        with mock.patch.object(et, "git", return_value=subprocess.CompletedProcess([], 0, "", "")), \
                mock.patch.object(et, "run_group", lambda argv, cwd, timeout: (out, 1)), \
                mock.patch.object(et, "worktree_dir", return_value=_mkdtemp()):
            got = et.run_checks(SHA)
        self.assertNotIn("Traceback", got["tail"])  # why A1 is needed
        self.assertEqual(list(got["bledy"]), ["test_merge_guard_web.py"])
        kept = got["bledy"]["test_merge_guard_web.py"].splitlines()
        self.assertEqual(kept[-5:], trace + ["Ran 73 tests"])
        self.assertEqual(len(kept), et.TAIL)  # the end of the block, never the passing checks
        self.assertEqual(et.bledy(["== a.py [a] (x)", "boom", "Summary:", "Failed: a.py"]), {"a.py": "boom"})
        self.assertEqual(et.bledy(RUN_CHECKS_OUT.replace("Failed: test_merge_guard_web.py\n", "").splitlines()), {})

    def test_a1_only_the_last_summary_and_the_first_files_and_types(self):
        # HOM-896 A1: a check that prints its own Summary:, file and type blocks does not
        # change the sieve; run_checks.py prints its Summary: last.
        noisy = """== test_x.py [x-tests] (types: any)
Changed files vs origin/main (1):
  fake/from/check.py
Change types (Verifiability Matrix): fake-type
  later (fake): fake-oracle - from the check
Summary:
  PASS  static     fake: fake.py: from the check output
  FAIL  behavioral fake2: fake2.py: also from the check
"""
        out = RUN_CHECKS_OUT.replace("== check_okf.py", noisy + "== check_okf.py")
        s = et.sito(out.splitlines())
        self.assertEqual(s["pliki"], [".ai/platform/engine/merge-guard/kod/merge_guard/web.py",
                                      ".ai/okf/merge-guard-panel.md", "old.txt"])
        self.assertEqual(s["plikow"], 3)
        self.assertEqual(s["typy"], ["any", "merge-guard", "okf-card"])
        self.assertEqual(s["pozniej"], [{"etap": "review", "id": "pr-review"},
                                        {"etap": "ci", "id": "pr-checks"}])
        self.assertEqual([w["id"] for w in s["wybrane"]],
                         ["okf", "merge-guard-tests", "deploy-docs"])

    def test_a1_a_check_summary_before_a_timeout_gives_no_chosen_checks(self):
        # HOM-896 A1 (review B5 on #876): run_checks stopped by SIGTERM never prints its own
        # Summary:, so a summary block from a check's output must not become `wybrane`.
        out = RUN_CHECKS_OUT.split("\nSummary:")[0] + """
== test_x.py [x-tests] (types: any)
Summary:
  PASS  static     fake: fake.py: from the check output
Failed: fake.py

run_checks: stopped by signal 15; still running: test_slow.py
"""
        s = et.sito(out.splitlines())
        self.assertEqual(s["wybrane"], [])
        self.assertEqual(s["typy"], ["any", "merge-guard", "okf-card"])
        full = et.sito(RUN_CHECKS_OUT.replace("Failed:", "All selected checks passed.\nFailed:")
                       .splitlines())
        self.assertEqual(len(full["wybrane"]), 3)

    def test_a1_an_indented_non_row_after_the_summary_gives_no_chosen_checks(self):
        # HOM-899 A1 (review B5 on #880): only Summary rows and the footer may follow the
        # block; any other indented line means it is not run_checks' own Summary:.
        out = RUN_CHECKS_OUT.replace("Failed:", "  unrelated indented output\nFailed:")
        self.assertEqual(et.sito(out.splitlines())["wybrane"], [])

    def test_a2_the_end_is_taken_before_the_worktree_cleanup(self):
        # HOM-896 A2: `koniec` is the end of run_checks, not of the worktree removal.
        clock = [1_800_000_000]

        def fake_git(*args, **kw):
            if args[:2] == ("worktree", "remove"):
                clock[0] += 600  # a slow cleanup
            return subprocess.CompletedProcess([], 0, "", "")

        def fake_group(argv, cwd, timeout):
            clock[0] += 60
            return RUN_CHECKS_OUT, 1
        with mock.patch.object(et, "git", fake_git), \
                mock.patch.object(et, "run_group", fake_group), \
                mock.patch.object(et, "worktree_dir", return_value=_mkdtemp()), \
                mock.patch.object(et.time, "time", lambda: clock[0]):
            got = et.run_checks(SHA)
        self.assertEqual(got["koniec"], "2027-01-15T08:01:00Z")


class WorktreePlace(unittest.TestCase):
    """HOM-851: the run_checks worktree is never under /tmp (CI checks out outside it too)."""

    def test_the_worktree_lives_under_the_home(self):
        self.assertFalse(os.path.realpath(et.WT_DIR).startswith(("/tmp/", "/var/tmp/")), et.WT_DIR)
        base = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, base, True)
        old = et.WT_DIR
        self.addCleanup(setattr, et, "WT_DIR", old)
        et.WT_DIR = os.path.join(base, "wt-place")
        d = et.worktree_dir()
        self.assertEqual(os.path.dirname(d), et.WT_DIR)
        self.assertTrue(os.path.basename(d).startswith("etap2-"))
        self.assertEqual(os.listdir(d), [])


class ReuseTest(unittest.TestCase):
    def setUp(self):
        self.dir = _mkdtemp()
        et.DIR = self.dir
        et.POLL = 0
        self.spawned = []
        self.real_spawn = et.spawn

    def tearDown(self):
        et.spawn = self.real_spawn

    def fake_spawn(self, res=None, err=None):
        def spawn(number, sha, przebieg=""):
            self.spawned.append((number, sha))
            if res:
                published(res, przebieg)
            if err:
                et.publish_error(sha, przebieg, err)

            class P:
                pid = 1

                def poll(self):
                    return 0
            return P()
        et.spawn = spawn

    def test_saved_result_is_used_without_running_checks(self):
        """A2: a saved result for the SHA is used; no worker, no checks."""
        et.write_result(result())
        self.fake_spawn()
        res = et.wynik(7, SHA, PLAN, STACK)
        self.assertTrue(res["ok"])
        self.assertEqual(self.spawned, [])

    def test_no_result_computes_once(self):
        """A2: no result for the SHA → stage 2 first; the second call reuses it."""
        self.fake_spawn(res=result())
        self.assertTrue(et.wynik(7, SHA, PLAN, STACK)["ok"])
        self.assertTrue(et.wynik(7, SHA, PLAN, STACK)["ok"])
        self.assertEqual(self.spawned, [(7, SHA)])
        self.assertTrue(Path(self.dir, SHA + ".json").exists())  # A1: SHA in the name

    def test_other_sha_is_not_reused(self):
        other = dict(result(), sha="d" * 40)
        et.write_result(other)
        os.replace(et.path_of("d" * 40), et.path_of(SHA))  # a file whose content names another SHA
        self.fake_spawn(res=result())
        et.wynik(7, SHA, PLAN, STACK)
        self.assertEqual(self.spawned, [(7, SHA)])

    def test_body_change_rereads_only_the_plan(self):
        et.write_result(result(run_checks={"ok": True, "exit": 0, "tail": "kept"}))
        self.fake_spawn()
        res = et.wynik(7, SHA, "Wdrożenie: brak\n", STACK)
        self.assertFalse(res["ok"])
        self.assertIn("plan wdrożenia", res["findings"][0])
        self.assertEqual(res["run_checks"]["tail"], "kept")
        self.assertEqual(self.spawned, [])
        saved = json.loads(Path(et.path_of(SHA)).read_text())
        self.assertEqual(saved["body_sha256"], et.body_hash("Wdrożenie: brak\n"))

    def test_a_corrected_body_clears_only_the_plan_finding(self):
        """HOM-2335 A2: a run_checks or K1-K3 FAIL stays after the plan of a new body passes."""
        bad = et.plan("Wdrożenie: brak" + NL, STACK, "B")
        for other, left in (({}, 0), ({"run_checks": {"ok": False, "exit": 1}}, 1),
                            ({"k1_k3": {"wymagany": True, "ok": False, "findings": ["x"]}}, 1)):
            et.write_result(et.podsumuj(result(plan_wdrozenia=bad, plan_key="0" * 64, **other)))
            self.fake_spawn()
            res = et.wynik(7, SHA, PLAN, STACK)
            self.assertEqual((res["ok"], len(res["findings"]), self.spawned), (not left, left, []), other)

    def test_changed_policy_or_validator_invalidates_the_saved_plan(self):
        """HOM-1143: the same body with another policy (or validator source) is not a cache hit."""
        et.write_result(result())
        self.fake_spawn()
        self.assertTrue(et.wynik(7, SHA, PLAN, STACK)["ok"])
        stale = result(plan_key="0" * 64)  # saved before this policy or validator
        et.write_result(stale)
        with mock.patch.object(et, "plan", wraps=et.plan) as plan:
            et.wynik(7, SHA, PLAN, STACK)
            self.assertEqual(plan.call_count, 1)
        other = bytes([10]).join([b"[apps]", b"stacks = []", b""])
        with mock.patch.object(et, "policy_source", return_value=(other, _POLICY[1])):
            res = et.wynik(7, SHA, PLAN, STACK)
        self.assertFalse(res["ok"])  # homepage is no stack by this policy
        self.assertEqual(self.spawned, [])

    def test_a_changed_record_on_main_invalidates_the_saved_plan(self):
        """HOM-2276: the exemption is part of plan_key, in both directions."""
        ledger, says = [RulesTest.LEDGER], RulesTest.NOTHING
        self.fake_spawn()
        for before, after in ((says, None), (None, says)):
            with mock.patch.object(et, "exception_at", return_value=before):
                plan, key = et.plan_verdict(PLAN, ledger, "B", et.policy_source)
                et.write_result(result(plan_wdrozenia=plan, plan_key=key))
                self.assertEqual(et.wynik(7, SHA, PLAN, ledger)["ok"], before is says)
            with mock.patch.object(et, "exception_at", return_value=after):
                self.assertEqual(et.wynik(7, SHA, PLAN, ledger)["ok"], after is says)
        self.assertEqual(self.spawned, [])

    BROKEN = (OSError("git fetch for deploy/pve-op/policy.toml: Could not resolve host"), b"[apps", b"\xff\xfe")

    # valid TOML, wrong shape: not a table, or not a list of strings (a plain string would match by substring)
    WRONG_SHAPE = (b"apps = 1", b"deploy = 1", b"apps = [1]", b'[apps]\nstacks = "homepage"',
                   b"[apps]\nstacks = [1]", b'[deploy]\ncomponents = "x"', b"[deploy]\ncomponents = 1")

    BROKEN_OPS = (b"", b"READ_OPS = {'logs'}", b"READ_OPS = set(x)\nLANES = {}", b"def (")

    def broken(self, how):
        pair = how if isinstance(how, tuple) else (how, _POLICY[1])
        kw = {"side_effect": how} if isinstance(how, Exception) else {"return_value": pair}
        return mock.patch.object(et, "policy_source", **kw)

    def test_an_unreadable_policy_blocks_and_is_not_saved(self):
        """HOM-1143 B3 (review B of b4f1437c): a failed or unparsable policy never lets the review through."""
        for how in self.BROKEN + self.WRONG_SHAPE + tuple((_POLICY[0], x) for x in self.BROKEN_OPS):
            for saved in (result(), result(run_checks={"ok": False, "failed": "test_x.py"})):
                et.write_result(saved)
                before = Path(et.path_of(SHA)).read_bytes()
                self.fake_spawn()
                with self.broken(how):
                    res = et.wynik(7, SHA, PLAN, STACK)
                self.assertFalse(res["ok"], how)
                self.assertIn("nie udało się odczytać policy.toml", res["findings"][-1])
                self.assertIn("uruchom ponownie", res["findings"][-1])
                self.assertNotIn("brak", res["findings"][-1])
                self.assertEqual(len(res["findings"]), 1 if saved["ok"] else 2, res["findings"])
                self.assertEqual(Path(et.path_of(SHA)).read_bytes(), before)
                self.assertEqual(et.wynik(7, SHA, PLAN, STACK)["ok"], saved["ok"])  # the next call retries
        self.assertEqual(self.spawned, [])

    def test_a_pr_that_needs_no_policy_never_reads_it(self):
        none = {"wymagany": False, "ok": True, "cele": [], "braki": []}
        for cls, files in (("A", STACK), ("C", STACK), ("B", [{"filename": ".ai/orca/workflows/x.yaml"}])):
            et.write_result(result(klasa=cls, plan_wdrozenia=none, plan_key=et.plan_key(PLAN, None)))
            self.fake_spawn()
            with self.broken(AssertionError("read")) as read:
                self.assertTrue(et.wynik(7, SHA, PLAN, files)["ok"], cls)
                self.assertTrue(et.wynik(7, SHA, "inny opis", files)["ok"], cls)
            read.assert_not_called()

    def work(self, cls, read, k=None, checks=None):
        """The real worker body with git, GitHub and the checks replaced; returns what it saved."""
        done = mock.Mock(returncode=0, stdout="m" * 40, stderr="")
        run = run_name(os.getpid(), "a")
        with mock.patch.object(et, "git", return_value=done) as git, \
                mock.patch.object(et, "pr_view", return_value={"body": PLAN}), \
                mock.patch.object(et, "pr_files", return_value=STACK), \
                mock.patch.object(et, "klasa", return_value=cls), \
                mock.patch.object(et, "run_checks", side_effect=checks or (lambda sha: {"ok": True, "exit": 0})) as self.checks, \
                mock.patch.object(et, "k1_k3", return_value=k or {"wymagany": False, "ok": True}), \
                mock.patch.object(et, "model_prompt", return_value={"paths": [], "ok": True}), \
                mock.patch.object(et, "policy_at", **read) as at:
            et.oblicz(7, SHA, run)
        self.assertEqual([c[0] for c in git.call_args_list if c[0][0] == "fetch"],
                         [("fetch", "-q", "origin", "main"), ("fetch", "-q", "origin", SHA)])
        return et.read_result(SHA, run + ".json"), at

    def test_a_k_finding_fails_without_run_checks(self):
        k = {"wymagany": True, "ok": False, "exit": 1, "findings": ["K1 x.py: brak testu"]}
        res, _ = self.work("B", {"return_value": _POLICY}, k=k)
        self.checks.assert_not_called()
        self.assertFalse(res["ok"])
        self.assertIn("run_checks: pominięte: K1–K3", res["findings"][0])
        self.assertIn("K1 x.py: brak testu", " ".join(res["findings"]))

    def test_run_checks_still_runs_when_k1_k3_is_clean(self):
        res, _ = self.work("B", {"return_value": _POLICY}, k={"wymagany": True, "ok": True, "findings": []})
        self.checks.assert_called_once_with(SHA)
        self.assertTrue(res["ok"], res["findings"])

    def test_the_worker_reads_the_policy_without_a_second_fetch(self):
        res, at = self.work("B", {"return_value": _POLICY})
        at.assert_called_once_with("origin/main")
        self.assertTrue(res["ok"], res["findings"])
        self.assertEqual(res["plan_key"], et.plan_key(PLAN, _POLICY))
        res, at = self.work("A", {"side_effect": AssertionError("read")})
        at.assert_not_called()
        self.assertEqual(res["plan_key"], et.plan_key(PLAN, None))

    def test_the_worker_saves_an_unreadable_policy_as_a_failing_plan(self):
        for read in [{"side_effect": OSError("git show origin/main: gone")}] + [
                {"return_value": (x, _POLICY[1])} for x in (b"[apps", b"\xff\xfe") + self.WRONG_SHAPE] + [
                {"return_value": (_POLICY[0], x)} for x in self.BROKEN_OPS]:
            res, _ = self.work("B", read)
            self.assertFalse(res["ok"], read)
            self.assertIn("nie udało się odczytać policy.toml", res["findings"][0])
            self.assertIsNone(res["plan_key"])
            et.write_result(res)  # published: the next call with a readable policy judges the plan again
            self.fake_spawn()
            self.assertTrue(et.wynik(7, SHA, PLAN, STACK)["ok"], read)

    def test_czas_is_the_start_of_the_run_not_its_end(self):  # HOM-2233 A1
        clock = [0]  # minutes

        def checks(sha):
            clock[0] += 1
            return {"ok": True, "exit": 0}
        with mock.patch.object(et.time, "gmtime",
                               lambda *a: time.struct_time((2027, 1, 2, 0, clock[0], 0, 5, 2, 0))):
            res, _ = self.work("A", {"side_effect": AssertionError("read")}, checks=checks)
        self.assertEqual((clock[0], res["czas"]), (1, "2027-01-02T00:00:00Z"))

    def test_the_worker_does_not_inherit_the_callers_umask(self):  # HOM-815 A1
        show = [sys.executable, "-c", "import os, sys; print(oct(os.umask(0)), file=sys.stderr)"]
        self.addCleanup(os.umask, os.umask(0o077))
        with mock.patch.object(et, "worker_command", return_value=show):
            self.assertEqual(et.run_worker(7, SHA, "abc"), (0, "0o22"))

    def test_worker_error_is_no_result(self):
        self.fake_spawn(err="2026-12-01 git fetch failed")
        with self.assertRaises(et.Brak) as c:
            et.wynik(7, SHA, PLAN, STACK)
        self.assertIn("git fetch failed", str(c.exception))
        self.assertFalse(c.exception.timeout)

    def test_bad_sha_refused(self):
        with self.assertRaises(et.Brak):
            et.wynik(7, "HEAD; rm -rf /")


class RecomputeTest(unittest.TestCase):
    """HOM-814: the recompute flag never answers with the result saved before the call."""

    def setUp(self):
        self.dir = _mkdtemp()
        et.DIR = self.dir
        et.POLL = 0
        self.spawned = []
        for name in ("spawn", "pr_view", "pr_files"):
            self.addCleanup(setattr, et, name, getattr(et, name))
        et.pr_view = lambda number: {"headRefOid": SHA, "body": PLAN, "state": "OPEN"}
        et.pr_files = lambda number: STACK
        et.write_result(result(run_checks={"ok": False, "exit": 1, "failed": "Failed: test_old.py"}))

    def slow_spawn(self, res):
        """A worker still running at the first looks: it saves its result only when it ends."""
        def spawn(number, sha, przebieg=""):
            self.spawned.append((number, sha))

            class Worker:
                pid = 1
                looks = 2

                def poll(self):
                    self.looks -= 1
                    if self.looks > 0:
                        return None
                    published(res, przebieg)
                    return 0
            return Worker()
        et.spawn = spawn

    def test_recompute_prints_the_new_result_not_the_saved_fail(self):
        """A1: given a saved FAIL, a recompute waits for the new result and prints that one."""
        self.slow_spawn(result())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = et.main(["7", "--nowy"])
        self.assertEqual((code, self.spawned), (0, [(7, SHA)]), out.getvalue())
        self.assertIn("PASS", out.getvalue())
        self.assertNotIn("test_old.py", out.getvalue())

    def test_failed_recompute_gives_no_result_not_the_saved_one(self):
        def spawn(number, sha, przebieg=""):
            et.publish_error(sha, przebieg, "2026-12-01 git fetch failed")

            class Worker:
                pid = 1

                def poll(self):
                    return 2
            return Worker()
        et.spawn = spawn
        with self.assertRaises(et.Brak) as c:
            et.wynik(7, SHA, PLAN, STACK, nowy=True)
        self.assertIn("git fetch failed", str(c.exception))
        self.assertIsNone(et.read_result(SHA))

    def older_worker(self, looks):
        """An earlier run that holds the lock for `looks` looks and then saves its result."""
        left = [looks]
        lock = Path(et.path_of(SHA, "lock"))
        lock.write_text("4242")
        self.addCleanup(setattr, et, "alive", et.alive)

        def alive(pid):
            left[0] -= 1
            if left[0] > 0:
                return True
            et.write_result(result(run_checks={"ok": False, "exit": 1,
                                               "failed": "Failed: test_older_run.py"}))
            lock.unlink()
            return False
        et.alive = alive

    def test_recompute_lets_an_older_worker_end_and_runs_its_own(self):
        self.older_worker(looks=3)
        self.slow_spawn(result())
        res = et.wynik(7, SHA, PLAN, STACK, nowy=True)
        self.assertEqual((res["ok"], self.spawned), (True, [(7, SHA)]), res["findings"])

    def test_recompute_timeout_behind_an_older_worker_is_exit_4(self):
        self.older_worker(looks=10**9)
        self.slow_spawn(result())
        with self.assertRaises(et.Brak) as c:
            et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=0)
        self.assertTrue(c.exception.timeout)
        self.assertEqual(self.spawned, [])

    def locked_worker(self, during, res=None, err=None):
        """A worker that holds the lock while it runs; `during` happens on the first look at it,
        and it ends on the third, saving `res` (or the error `err`)."""
        self.addCleanup(setattr, et, "alive", et.alive)
        running = set()
        et.alive = lambda pid: pid in running

        def spawn(number, sha, przebieg=""):
            self.spawned.append((number, sha))
            running.add(4242)
            Path(et.path_of(sha, "lock")).write_text("4242")

            class Worker:
                pid = 4242
                looks = 0

                def poll(self):
                    self.looks += 1
                    if self.looks == 1:
                        during()
                    if self.looks < 3:
                        return None
                    if res:
                        published(res, przebieg)
                    if err:
                        et.publish_error(sha, przebieg, err)
                    os.unlink(et.path_of(sha, "lock"))
                    running.clear()
                    return 0
            return Worker()
        et.spawn = spawn

    def plan_refresher(self):
        """A second caller with a newer PR body that has read the saved result and is stopped
        before it writes the re-read plan. Returns (let it write, its thread, its answer)."""
        et.POLL = 0.01
        held, release, answer = threading.Event(), threading.Event(), {}
        self.addCleanup(setattr, et, "plan", et.plan)
        real = et.plan

        def call():
            try:
                answer["res"] = et.wynik(7, SHA, PLAN + "\n## Uwagi\nx\n", STACK, wait=LONG)
            except et.Brak as e:
                answer["brak"] = str(e)
        other = threading.Thread(target=call, daemon=True)

        def plan(*args):
            if threading.current_thread() is other:
                held.set()
                release.wait(LONG)
            return real(*args)
        et.plan = plan
        other.start()
        self.assertTrue(held.wait(LONG), "the second caller never reached the plan")

        def let_it_write():
            release.set()
            if threading.current_thread() is not other:  # a slow one may start a run itself
                other.join(0.5)  # it either ends now, or it waits for the running worker
        return let_it_write, other, answer

    @THREADS
    def test_refresh_during_a_recompute_cannot_bring_back_the_saved_fail(self):
        """A1 (review B5): another caller's plan re-read must not answer the recompute."""
        let_it_write, other, answer = self.plan_refresher()
        self.locked_worker(let_it_write, res=result())
        res = et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=LONG)
        self.assertTrue(res["ok"], res["findings"])
        other.join(LONG)
        self.assertTrue(answer["res"]["run_checks"]["ok"], answer)
        self.assertTrue(et.read_result(SHA)["run_checks"]["ok"])

    @THREADS
    def test_refresh_during_a_failed_recompute_leaves_no_result(self):
        """Review B3: a removed verdict is not saved again, also when the new run fails."""
        et.write_result(result())  # a saved PASS: pr-review would skip its checks on it
        let_it_write, other, answer = self.plan_refresher()
        self.locked_worker(let_it_write, err="2026-12-01 git fetch failed")
        with self.assertRaises(et.Brak):
            et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=LONG)
        other.join(LONG)
        self.assertIsNone(et.read_result(SHA))
        self.assertIn("brak", answer, "the second caller still got the removed verdict")

    def test_recompute_answers_only_with_the_result_of_its_own_run(self):
        other = result(run_checks={"ok": False, "exit": 1, "failed": "Failed: test_other.py"})
        self.locked_worker(lambda: et.write_result(other), res=result())
        res = et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=LONG)
        self.assertTrue(res["ok"], res["findings"])

    def test_a_caller_that_joined_a_run_follows_the_recompute_that_replaces_it(self):
        """No own run: the shared result went and a newer worker runs → its result answers."""
        os.unlink(et.path_of(SHA))
        self.addCleanup(setattr, et, "alive", et.alive)
        lock = Path(et.path_of(SHA, "lock"))
        lock.write_text("4242")
        looks = [0]

        def newer(pid):
            looks[0] += 1
            if looks[0] < 3:
                return True
            et.write_result(result(run_checks={"ok": True, "exit": 0, "tail": "newer"}))
            lock.unlink()
            return False

        def first(pid):  # the joined worker is gone, a recompute holds the lock now
            et.alive = newer
            lock.write_text("4243")
            return False
        looked = []
        et.alive = lambda pid: True if not looked and not looked.append(1) else first(pid)
        self.slow_spawn(result())
        self.assertEqual(et.wynik(7, SHA, PLAN, STACK, wait=LONG)["run_checks"]["tail"], "newer")
        self.assertEqual(self.spawned, [])

    def test_a_call_removes_the_private_files_of_its_own_run_only(self):
        other = run_name(os.getpid(), "b")  # its owner lives: no sweep may take it
        et.write_result(result(przebieg=other), other + ".json")
        self.slow_spawn(result())
        et.wynik(7, SHA, PLAN, STACK, nowy=True)
        left = sorted(n[len(SHA) + 1:] for n in os.listdir(self.dir) if n.startswith(SHA))
        self.assertEqual([n for n in left if n != "guard"], [other + ".json", "json"])

    def test_a_call_that_timed_out_leaves_the_file_its_supervisor_still_needs(self):
        def spawn(number, sha, przebieg=""):
            et.write_result(result(przebieg=przebieg), przebieg + ".json")  # worker done

            class Running:
                pid = 1

                def poll(self):
                    return None
            self.run = przebieg
            return Running()
        et.spawn = spawn
        with self.assertRaises(et.Brak) as c:
            et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=0)
        self.assertTrue(c.exception.timeout)
        self.assertTrue(os.path.exists(et.path_of(SHA, self.run + ".json")))

    def test_sweep_removes_only_files_of_dead_owners_without_a_live_run(self):
        """Owner 2026-12-01: only files of processes that no longer exist."""
        other, busy = "d" * 40, "e" * 40
        for name in ("gone", "alive"):
            self.addCleanup(setattr, et, name, getattr(et, name))
        et.gone = lambda pid: pid == 111
        et.alive = lambda pid: pid == 4242
        dead = [et.path_of(other, run_name(111, "a") + x) for x in (".json", ".err", ".json.tmp")]
        kept = [et.path_of(other, run_name(222, "b") + ".json"),  # its owner lives
                et.path_of(busy, run_name(111, "c") + ".json"),   # a run of that head is alive
                et.path_of(other)]                                # shared
        for path in dead + kept:
            Path(path).write_text("{}")
        Path(et.path_of(busy, "lock")).write_text("4242")
        past = time.time() - 24 * 3600
        for path in dead + kept:
            os.utime(path, (past, past))  # age alone removes nothing
        et.wynik(7, SHA, PLAN, STACK)
        self.assertEqual([os.path.exists(x) for x in dead + kept], [False] * 3 + [True] * 3)

    @unittest.skipUnless(os.name == "posix", "needs POSIX process ids (run in CT 103/104)")
    def test_gone_means_no_such_process(self):
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        self.assertEqual((et.gone(os.getpid()), et.gone(1), et.gone(child.pid)),
                         (False, False, True))

    def test_spawn_hands_the_run_id_to_the_worker_and_it_saves_it(self):
        seen = {}

        class Process:
            pid = 4242

        def popen(args, **kw):
            seen.update(kw["env"])
            return Process()
        with mock.patch.object(et.subprocess, "Popen", popen):
            et.spawn(7, SHA, "abc")
        self.assertEqual(seen["ETAP2_PRZEBIEG"], "abc")
        done = mock.Mock(returncode=0, stdout="main\n", stderr="")
        fields = {"git": done, "klasa": "A", "run_checks": {"ok": True, "exit": 0},
                  "k1_k3": {"wymagany": False, "ok": True}, "model_prompt": {"ok": True}}
        stubs = {k: mock.Mock(return_value=v) for k, v in fields.items()}
        with mock.patch.multiple(et, run_worker=in_process, **stubs), \
                mock.patch.dict(os.environ, {"ETAP2_PRZEBIEG": "abc"}):
            self.assertEqual(et.licz(7, SHA), 0)  # no caller waits: the supervisor publishes
            self.assertNotIn("ETAP2_PRZEBIEG", os.environ)  # the checks do not inherit it
        self.assertEqual(et.read_result(SHA)["przebieg"], "abc")
        self.assertEqual(et.read_result(SHA, "abc.json"), et.read_result(SHA))

    def test_the_worker_writes_only_its_private_file(self):
        os.unlink(et.path_of(SHA))
        done = mock.Mock(returncode=0, stdout="main\n", stderr="")
        fields = {"git": done, "klasa": "A", "run_checks": {"ok": True, "exit": 0},
                  "k1_k3": {"wymagany": False, "ok": True}, "model_prompt": {"ok": True}}
        with mock.patch.multiple(et, **{k: mock.Mock(return_value=v) for k, v in fields.items()}):
            self.assertEqual(et.main(["--oblicz", "7", SHA, "abc"]), 0)
        self.assertEqual(os.listdir(self.dir), [SHA + ".abc.json"])
        command = et.worker_command(7, SHA, "abc")
        self.assertEqual(command[-4:], ["--oblicz", "7", SHA, "abc"])

    def supervise(self, during=lambda: None, code=0):
        """The supervisor body of a run `old`, its worker stubbed: `during` happens while it runs."""
        self.addCleanup(setattr, et, "alive", et.alive)
        et.alive = lambda pid: pid in (4242, os.getpid())

        def worker(number, sha, przebieg):
            during()
            et.write_result(result(przebieg=przebieg), przebieg + ".json")
            return code, "boom"
        with mock.patch.dict(os.environ, {"ETAP2_PRZEBIEG": "old"}), \
                mock.patch.object(et, "run_worker", side_effect=worker) as run:
            return et.licz(7, SHA), run.call_count

    def test_an_unregistered_supervisor_leaves_a_newer_run_alone(self):
        """HOM-817 A1: its caller died between Popen and the lock; a newer run holds the lock,
        since before this supervisor looked or (`during`) only later."""
        lock = Path(et.path_of(SHA, "lock"))
        newer = result(przebieg="newer")

        def take():
            lock.write_text("4242")
            et.write_result(newer)
        for before, code in ((True, 0), (True, 1), (False, 0), (False, 1)):
            with self.subTest(before=before, code=code):
                lock.unlink(missing_ok=True)
                if before:
                    take()
                got = self.supervise(during=lambda: None if before else take(), code=code)
                self.assertEqual(got, (2, 0 if before else 1))
                self.assertEqual(et.read_result(SHA), newer)
                self.assertEqual(lock.read_text(), "4242")
                self.assertEqual(sorted(n[len(SHA) + 1:] for n in os.listdir(self.dir)),
                                 ["guard", "json", "lock"])

    def test_an_unregistered_supervisor_registers_itself_when_no_run_is_alive(self):
        """HOM-817: so a later caller joins it and starts no second run."""
        lock, seen = Path(et.path_of(SHA, "lock")), []
        lock.write_text("4243")  # left by a dead run
        got = self.supervise(during=lambda: seen.append(et.worker_pid(SHA)))
        self.assertEqual((got, seen), ((0, 1), [os.getpid()]))
        self.assertEqual(et.read_result(SHA)["przebieg"], "old")
        self.assertFalse(lock.exists())

    def test_without_the_flag_the_saved_result_still_answers(self):
        self.slow_spawn(result())
        res = et.wynik(7, SHA, PLAN, STACK)
        self.assertEqual((res["ok"], self.spawned), (False, []))


class InterleavingTest(unittest.TestCase):
    """Review B of #829: whatever another call does with the shared result, a call that started a
    run gets the result of that run. The spawned workers run the real worker body, checks stubbed."""

    def setUp(self):
        et.DIR = _mkdtemp()
        et.POLL = 0.01
        for name in ("spawn", "alive"):
            self.addCleanup(setattr, et, name, getattr(et, name))
        running = set()
        et.alive = lambda pid: pid in running
        self.runs = []  # per spawn: (tail of a passing run, None = it fails; before, after)
        outcome = []

        def run_checks(sha):
            if outcome[-1] is None:
                raise RuntimeError("git worktree add failed")
            return {"ok": True, "exit": 0, "tail": outcome[-1]}
        stubs = {"git": mock.Mock(return_value=mock.Mock(returncode=0, stdout="main\n", stderr="")),
                 "pr_view": mock.Mock(return_value={"headRefOid": SHA, "body": PLAN}),
                 "pr_files": mock.Mock(return_value=STACK), "run_checks": run_checks,
                 "klasa": mock.Mock(return_value="B"),
                 "k1_k3": mock.Mock(return_value={"wymagany": False, "ok": True}),
                 "model_prompt": mock.Mock(return_value={"ok": True}),
                 "run_worker": in_process}
        patch = mock.patch.multiple(et, **stubs)
        patch.start()
        self.addCleanup(patch.stop)

        def spawn(number, sha, przebieg=""):
            tail, before, after = self.runs.pop(0)
            pid = 5000 + len(self.runs)
            running.add(pid)
            Path(et.path_of(sha, "lock")).write_text(str(pid))

            class Worker:
                looks = 0
                code = None  # the exit code of the worker once it ended

                def poll(self):
                    self.looks += 1
                    if self.looks == 1:
                        before()
                        return None
                    if self.looks == 2:
                        with ENV:  # one supervisor at a time reads the run id from here
                            outcome.append(tail)
                            with mock.patch.dict(os.environ, {"ETAP2_PRZEBIEG": przebieg}):
                                self.code = et.licz(number, sha, pid)  # publishes, removes the lock
                        running.discard(pid)
                        after()
                    return self.code
            Worker.pid = pid
            return Worker()
        et.spawn = spawn

    def call(self, nowy, body=PLAN):
        """The tail of the result a call gets, or why it got none."""
        try:
            return et.wynik(7, SHA, body, STACK, nowy=nowy, wait=LONG)["run_checks"]["tail"]
        except et.Brak as e:
            return "no result: %s" % e

    def nothing(self):
        pass

    def test_a_later_recompute_does_not_take_the_result_of_an_earlier_one(self):
        """B5: the first worker ended, a second recompute ran before the first caller looked."""
        got = {}
        self.runs = [("first", self.nothing, lambda: got.update(b=self.call(True))),
                     ("second", self.nothing, self.nothing)]
        got["a"] = self.call(True)
        self.assertEqual(got, {"a": "first", "b": "second"})

    @THREADS
    def test_recompute_started_while_another_runs_gives_each_its_own_result(self):
        got = {}
        other = threading.Thread(target=lambda: got.update(b=self.call(True)), daemon=True)

        def second_comes():
            other.start()
            other.join(0.3)
            got["second waits"] = len(self.runs) == 1
        self.runs = [("first", second_comes, lambda: other.join(LONG)),
                     ("second", self.nothing, self.nothing)]
        got["a"] = self.call(True)
        self.assertEqual(got, {"second waits": True, "a": "first", "b": "second"})

    def test_a_failed_recompute_does_not_take_the_result_of_a_plain_run(self):
        got = {}
        self.runs = [("first", self.nothing, lambda: got.update(b=self.call(True))),
                     (None, self.nothing, self.nothing)]
        got["a"] = self.call(False)
        self.assertEqual(got["a"], "first")
        self.assertIn("git worktree add failed", got["b"])
        self.assertIsNone(et.read_result(SHA))  # the failed recompute leaves no shared result

    def test_a_newer_body_goes_into_the_own_result_only_not_into_another_runs(self):
        got = {}
        self.runs = [("first", self.nothing, lambda: got.update(b=self.call(True))),
                     ("second", self.nothing, self.nothing)]
        got["a"] = self.call(False, PLAN + "\n## Uwagi\nx\n")
        self.assertEqual(got, {"a": "first", "b": "second"})
        shared = et.read_result(SHA)
        self.assertEqual((shared["run_checks"]["tail"], shared["body_sha256"]),
                         ("second", et.body_hash(PLAN)))

    def private_files(self):
        return [n for n in os.listdir(et.DIR) if et.PRIVATE.match(n) or n.count(".") > 1
                and n.endswith((".json", ".err", ".tmp"))]

    def test_a_failed_shared_save_gives_the_caller_an_error_not_the_private_verdict(self):
        """Review B round 3: the shared write fails after the private copy was saved."""
        real = et.write_result
        self.addCleanup(setattr, et, "write_result", real)

        def write(res, ext="json"):
            if ext == "json":
                raise OSError(28, "No space left on device")
            real(res, ext)
        et.write_result = write
        for nowy in (True, False):
            self.runs = [("first", self.nothing, self.nothing)]
            got = self.call(nowy)
            self.assertTrue(got.startswith("no result:"), (nowy, got))
            self.assertIn("No space left", got)
            self.assertIsNone(et.read_result(SHA))
            self.assertEqual(self.private_files(), [])

    def test_a_worker_killed_before_publishing_leaves_no_verdict_for_anyone(self):
        def spawn(number, sha, przebieg=""):
            class Killed:
                pid = 1

                def poll(self):
                    return -9
            return Killed()
        et.spawn = spawn
        self.assertTrue(self.call(True).startswith("no result:"))
        self.assertIsNone(et.read_result(SHA))
        self.assertEqual(self.private_files(), [])

    def test_a_worker_killed_right_after_publishing_gives_everyone_the_same_verdict(self):
        """Review B round 4: pr-review and merge-guard read `<sha>.json`; the call that started
        the run must not disagree with them."""
        def spawn(number, sha, przebieg=""):
            et.write_result(result(przebieg=przebieg, run_checks={"ok": True, "tail": "published"}))

            class Killed:
                pid = 1

                def poll(self):
                    return -9
            return Killed()
        et.spawn = spawn
        got = self.call(True)
        self.assertEqual((got, et.read_result(SHA)["run_checks"]["tail"]),
                         ("published", "published"))

    def test_a_worker_that_cannot_save_its_private_file_publishes_nothing(self):
        real = et.write_result
        self.addCleanup(setattr, et, "write_result", real)

        def write(res, ext="json"):
            if ext != "json":
                raise OSError(28, "No space left on device")
            real(res, ext)
        et.write_result = write
        self.runs = [("first", self.nothing, self.nothing)]
        self.assertIn("No space left", self.call(True))
        self.assertIsNone(et.read_result(SHA))
        self.assertEqual(self.private_files(), [])

    def test_a_failed_publication_gives_the_recompute_an_error_not_a_pass(self):
        """Owner 2026-12-01: the worker exited 0, the publication raised."""
        et.write_result(result(run_checks={"ok": False, "exit": 1, "failed": "Failed: old.py"}))
        real = et.write_result
        self.addCleanup(setattr, et, "write_result", real)

        def write(res, ext="json"):
            if ext == "json":
                raise PermissionError(13, "Permission denied")
            real(res, ext)
        et.write_result = write
        self.runs = [("first", self.nothing, self.nothing)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = et.main(["7", "--nowy"])
        self.assertEqual((code, out.getvalue()), (2, ""), err.getvalue())
        self.assertIn("Permission denied", err.getvalue())
        self.assertIsNone(et.read_result(SHA))
        self.assertEqual(self.private_files(), [])

    @THREADS
    def test_two_parallel_recomputes_each_get_their_own_result(self):
        """B5, owner 2026-12-01: both end well and neither removes the other's files."""
        removed, got = [], {}
        real = et.remove
        self.addCleanup(setattr, et, "remove", real)

        def remove(path):
            removed.append((threading.current_thread().name, os.path.basename(path)))
            real(path)
        et.remove = remove
        self.runs = [("one", self.nothing, self.nothing), ("two", self.nothing, self.nothing)]
        together = threading.Barrier(2)

        def call(name):
            together.wait(LONG)
            try:
                res = et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=LONG)
                got[name] = (res["run_checks"]["tail"], res["przebieg"])
            except et.Brak as e:
                got[name] = (str(e), "")
        threads = [threading.Thread(target=call, args=(n,), name=n, daemon=True) for n in "AB"]
        for x in threads:
            x.start()
        for x in threads:
            x.join(LONG)
        self.assertEqual(sorted(tail for tail, _ in got.values()), ["one", "two"], got)
        owner = {run: name for name, (_, run) in got.items()}
        private = [(who, n.split(".")[1]) for who, n in removed if et.PRIVATE.match(n)]
        self.assertTrue(private)
        self.assertEqual([x for x in private if owner[x[1]] != x[0]], [])
        self.assertEqual(self.private_files(), [])

    @unittest.skipUnless(hasattr(signal, "SIGKILL"), "needs SIGKILL (run in CT 103/104)")
    def test_a_worker_sigkilled_after_saving_its_private_file_publishes_nothing(self):
        """Owner 2026-12-01: only the result of a worker that exited 0 is published."""
        et.write_result(result(run_checks={"ok": False, "exit": 1, "failed": "Failed: old.py"}))
        et.run_worker = REAL_RUN_WORKER  # a real process; setUp stubs it otherwise

        def command(number, sha, run):
            return [sys.executable, "-c", KILLED_WORKER, str(HERE / "etap2"), et.DIR, sha, run]
        self.runs = [("published by the worker", self.nothing, self.nothing)]
        with mock.patch.object(et, "worker_command", command):
            got = self.call(True)
        self.assertIn("worker exit -9", got)
        self.assertIsNone(et.read_result(SHA))
        self.assertEqual(self.private_files(), [])


@unittest.skipUnless(os.path.isdir("/proc"), "needs /proc (Linux)")
class StopGroupTest(unittest.TestCase):
    """HOM-887 A2: past the limit, etap2 sends SIGTERM to run_checks (it names what still runs and
    kills it), then SIGKILL to the whole process group; no oracle script is left."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)

    def write(self, name, body):
        path = os.path.join(self.d, name)
        Path(path).write_text(body)
        return path

    def wait_pid(self, path):
        end = time.time() + LONG
        while time.time() < end:
            if os.path.exists(path) and Path(path).read_text().strip():
                return int(Path(path).read_text())
            time.sleep(0.05)
        self.fail("no pid in %s" % path)

    def gone(self, pid):
        end = time.time() + LONG
        while time.time() < end:
            try:
                if Path("/proc/%d/stat" % pid).read_text().split(")")[-1].split()[0] == "Z":
                    return True
            except OSError:
                return True
            time.sleep(0.05)
        return False

    def assert_killed(self, pid, pidfile, msg):
        """A child nobody killed is gone too, once its sleep ends; then it leaves `.survived`."""
        self.assertTrue(self.gone(pid), msg)
        self.assertFalse(os.path.exists(pidfile + ".survived"), msg)

    def sleeper(self, name="sleepy.py", ignore_term=False):
        pidfile = os.path.join(self.d, name + ".pid")
        lines = ["import os, signal, time"]
        if ignore_term:
            lines.append("signal.signal(signal.SIGTERM, signal.SIG_IGN)")
        lines += ["open(%r, 'w').write(str(os.getpid()))" % pidfile, "time.sleep(60)",
                  "open(%r, 'w').close()" % (pidfile + ".survived"), ""]
        return self.write(name, "\n".join(lines)), pidfile

    def run_group(self, argv, pidfile, timeout, grace):
        """(child pid, output, exit). The limit counts from a live child, not from Popen: on a loaded
        host Python alone started later than the limit, so there was no child to check (HOM-2233)."""
        popen, pids = subprocess.Popen, []

        def started(*args, **kwargs):
            p = popen(*args, **kwargs)
            pids.append(self.wait_pid(pidfile))
            return p

        with mock.patch.object(et.subprocess, "Popen", started):
            out, rc = et.run_group(argv, self.d, timeout, grace=grace)
        return pids[0], out, rc

    def test_run_checks_names_the_hung_check_and_nothing_is_left(self):
        path, pidfile = self.sleeper()
        harness = self.write("harness.py", "\n".join([
            "import concurrent.futures, sys",
            "sys.path.insert(0, %r)" % os.path.dirname(os.path.join(et.ROOT, et.RUN_CHECKS)),
            "import run_checks",
            "run_checks.install_stop()",
            "with concurrent.futures.ThreadPoolExecutor(2) as pool:",
            "    pool.submit(run_checks.run_script, %r, None).result()" % path, ""]))
        child, out, rc = self.run_group([sys.executable, "-u", harness], pidfile, 1.5, LONG)
        self.assertEqual(rc, "timeout")
        self.assertIn("still running: sleepy.py", out)
        self.assert_killed(child, pidfile, "an oracle script outlived the timeout")

    def test_a_check_that_ignores_sigterm_gets_sigkill(self):
        path, pidfile = self.sleeper("stubborn.py", ignore_term=True)
        parent = self.write("parent.py", "\n".join([
            "import subprocess, sys, time",
            "subprocess.Popen([sys.executable, %r])" % path,
            "print('started', flush=True)", "time.sleep(60)", ""]))
        child, out, rc = self.run_group([sys.executable, "-u", parent], pidfile, 1.5, 0.5)
        self.assertEqual(rc, "timeout")
        self.assertIn("started", out)
        self.assert_killed(child, pidfile, "a check ignoring SIGTERM outlived the timeout")

    def test_a_normal_end_is_unchanged(self):
        ok = self.write("ok.py", "print('fine')\n")
        self.assertEqual(et.run_group([sys.executable, ok], self.d, 10), ("fine\n", 0))

    def test_pythonpath_is_not_inherited_other_env_is(self):
        # HOM-1861: merge-guard's PYTHONPATH names main's modules; the PR must import its own
        script = self.write("env.py", "import os\nprint(os.environ.get('PYTHONPATH'), os.environ.get('HOM_X'))\n")
        with mock.patch.dict(os.environ, {"PYTHONPATH": "/main-ro/.ai/platform/engine/pr-flow/kod", "HOM_X": "keep"}):
            out, rc = et.run_group([sys.executable, script], self.d, 10)
        self.assertEqual((out, rc), ("None keep\n", 0))


if __name__ == "__main__":
    unittest.main()
