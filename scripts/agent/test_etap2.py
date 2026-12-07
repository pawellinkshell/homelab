#!/usr/bin/env python3
"""Tests for scripts/agent/etap2: one stage-2 result per PR head SHA (HOM-800)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import itertools
import shlex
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
with open(HERE / ".." / ".." / "deploy" / "pve-op" / "policy.toml", "rb") as _f:
    # no unit test reads git: the plan's policy is this fixture unless a test restores the real read
    _POLICY = _f.read()
POLICY_STUBS = [mock.patch.object(et, name, return_value=_POLICY) for name in ("policy_source", "policy_at")]


def setUpModule():
    for stub in POLICY_STUBS:
        stub.start()


def tearDownModule():
    for stub in POLICY_STUBS:
        stub.stop()

ENV = threading.Lock()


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


HINT = "metoda: komenda `%s` musi stać w części `Wdrożenie:`"
NL = chr(10)
FORM = "Wdrożenie: `ssh pve-op app-deploy homepage`; Sprawdzenie: smoke OK; Wycofanie: `ssh pve-op app-deploy homepage` z poprzedniego commita"
CHECK_GAP = "`Sprawdzenie: <jak sprawdzić po wdrożeniu>` (w linii etykiety; samo wdrożenie ani nazwa celu to nie sprawdzenie)"
ROLL_GAP = "`Wycofanie: <jak cofnąć>` (w linii etykiety; nie `brak`, nie `bez`)"
REDEPLOY_GAP = "Sprawdzenie: usuń komendę wdrożenia; napisz, co sprawdzasz po wdrożeniu"
HOST_GAP = "%s: po pve-op podaj operację, np. ssh pve-op logs x"
COMP = [{"filename": "deploy/smoke/smoke.py"}]
TWO = [{"filename": "deploy/homepage/a.yaml"}, {"filename": "deploy/smoke/smoke.py"}]


class RulesTest(unittest.TestCase):
    def test_plan_needs_method_check_and_rollback(self):
        """A1: a class B stack change has three labelled parts: Wdrożenie, Sprawdzenie, Wycofanie."""
        self.assertTrue(et.plan(PLAN, STACK, "B")["ok"])
        p = et.plan("Wdrożenie: `ssh pve-op app-deploy homepage`" + NL, STACK, "B")
        self.assertEqual(p["braki"], [CHECK_GAP, ROLL_GAP])
        p = et.plan("Wdrożenie: deploy lab; Sprawdzenie: smoke; Wycofanie: revert" + NL, STACK, "B")
        self.assertEqual(p["braki"], [HINT % "app-deploy homepage"])

    def test_b5_plans_of_the_reviewer_and_coordinator_are_gaps(self):
        """HOM-1143 B5 (review B of 1c0cafb2): words are never the parts; only the labels are."""
        plans = [
            "Wdrożenie: `deploy smoke`, komponent smoke, wycofanie revert",
            "Wdrożenie: `deploy smoke`, bez sprawdzenia, wycofanie brak",
            "Wdrożenie: `deploy smoke`, wycofanie poprzedni status",
            "Wdrożenie: `deploy smoke`; Wycofanie: revert",  # no Sprawdzenie
            "Wdrożenie: `deploy smoke`; Sprawdzenie: smoke; Wycofanie: revert",  # the name is no check
            "Wdrożenie: `deploy smoke`; Sprawdzenie: `deploy smoke`; Wycofanie: revert",  # a command is no check
            "Wdrożenie: `deploy smoke`; Sprawdzenie: curl; Wycofanie: smoke",  # a name is no rollback
        ]
        for text in plans:
            p = et.plan(text + NL, COMP, "B")
            self.assertFalse(p["ok"], text)
        p = et.plan("Wdrożenie: `deploy smoke`; Sprawdzenie: smoke OK; Wycofanie: revert" + NL, COMP, "B")
        self.assertTrue(p["ok"], p)

    def test_parts_are_empty_only_when_nothing_real_is_left(self):
        base = "Wdrożenie: `app-deploy homepage`; "
        for check in ("brak", "bez", "Brak sprawdzenia", "nie dotyczy", "Nie", "n/d", "-", ".", "", "homepage", "ssh"):
            p = et.plan(base + "Sprawdzenie: %s; Wycofanie: revert" % check + NL, STACK, "B")
            self.assertEqual(p["braki"], [CHECK_GAP], check)
        for roll in ("brak", "bez", "nie dotyczy", "n/d", "-", "", "homepage", "ssh"):
            p = et.plan(base + "Sprawdzenie: curl; Wycofanie: %s" % roll + NL, STACK, "B")
            self.assertEqual(p["braki"], [ROLL_GAP], roll)
        # a redeploy or an app-rollback command is a legitimate rollback, never a check
        for roll in ("`ssh pve-op app-deploy homepage`", "app-deploy homepage z poprzedniego commita"):
            p = et.plan(base + "Sprawdzenie: curl; Wycofanie: %s" % roll + NL, STACK, "B")
            self.assertTrue(p["ok"], roll)
        # a word that only starts like a negation is a real answer
        p = et.plan(base + "Sprawdzenie: niezależny curl; Wycofanie: bezpieczny revert" + NL, STACK, "B")
        self.assertTrue(p["ok"], p)

    def test_ssh_options_do_not_turn_a_redeploy_into_a_check(self):
        """HOM-1143 B3 (review B of 0bd39f79): the whole invocation is the command, options included."""
        base = "Wdrożenie: `app-deploy homepage`; "
        for cmd in ("ssh -T pve-op app-deploy homepage", "ssh -o BatchMode=yes pve-op app-deploy homepage",
                    "ssh -i ~/.ssh/key -T root@pve-op app-deploy homepage", "ssh -p 22 pve-op app-deploy homepage",
                    "ssh pve-op app-deploy homepage --force",
                    "ssh -tt -p 22 pve-op app-deploy homepage", "ssh pve-op -T app-deploy homepage",
                    "ssh pve-op -o BatchMode=yes app-deploy homepage", "ssh pve-op -p 22 app-deploy homepage",
                    "ssh pve-op -l root app-deploy homepage", "ssh -o 'ConnectTimeout 5' pve-op app-deploy homepage"):
            p = et.plan(base + "Sprawdzenie: `%s`; Wycofanie: revert" % cmd + NL, STACK, "B")
            self.assertEqual(p["braki"], [REDEPLOY_GAP], cmd)
            p = et.plan(base + "Sprawdzenie: curl; Wycofanie: `%s`" % cmd + NL, STACK, "B")
            self.assertTrue(p["ok"], cmd)
            p = et.plan(base + "Sprawdzenie: %s; Wycofanie: revert" % cmd + NL, STACK, "B")
            self.assertEqual(p["braki"], [REDEPLOY_GAP], cmd)  # without backticks too
        comp = "Wdrożenie: `deploy smoke`; "
        for text in ("ssh -tt -p 22 pve-op deploy smoke", "`ssh -tt -p 22 pve-op deploy smoke`"):
            p = et.plan(comp + "Sprawdzenie: %s; Wycofanie: revert" % text + NL, COMP, "B")
            self.assertEqual(p["braki"], [REDEPLOY_GAP], text)  # a [deploy] component, same rule
        for check in ("ssh pve-op -T logs homepage", "ssh -T pve-op logs homepage", "ssh ct103 curl http://x/health",
                      "smoke 200", "ssh pve-op app-diff homepage", "plik deploy/homepage/compose.yaml zgodny",
                      "curl -I http://x"):
            for text in (check, "`%s`" % check):
                p = et.plan(base + "Sprawdzenie: %s; Wycofanie: revert" % text + NL, STACK, "B")
                self.assertTrue(p["ok"], text)  # something real beside the call is still a check

    def test_a_deploy_command_in_the_check_is_a_gap_whatever_wraps_it(self):
        """HOM-1143 B3 (review B of c231314e): nothing is subtracted, so no wrapper leaves a countable rest."""
        base = "Wdrożenie: `app-deploy homepage`; "
        for check in ("/usr/bin/ssh pve-op app-deploy homepage", "sudo ssh pve-op app-deploy homepage",
                      "command ssh pve-op app-deploy homepage", "ssh.exe pve-op app-deploy homepage",
                      "timeout 60 ssh pve-op app-deploy homepage", "ssh pve-op.home app-deploy homepage",
                      "bash -c 'ssh pve-op app-deploy homepage'", "ponownie app-deploy homepage",
                      "/usr/local/bin/app-deploy homepage", "APP-DEPLOY homepage", "`deploy smoke`", "app-deploy",
                      "ssh pve-op app-deploy homepage, ponownie", "ssh pve-op app-deploy homepage, potem smoke 200",
                      "po app-deploy homepage smoke OK", "po deploy."):
            p = et.plan(base + "Sprawdzenie: %s; Wycofanie: revert" % check + NL, STACK, "B")
            self.assertEqual(p["braki"], [REDEPLOY_GAP], check)
            p = et.plan(base + "Sprawdzenie: curl; Wycofanie: %s" % check + NL, STACK, "B")
            self.assertTrue(p["ok"], check)  # the rollback is judged as before
        for check in ("smoke 200", "ssh pve-op logs homepage", "ssh pve-op app-diff homepage",
                      "plik deploy/homepage/compose.yaml zgodny", "redeploy-log czysty", "deploy-status OK"):
            p = et.plan(base + "Sprawdzenie: %s; Wycofanie: revert" % check + NL, STACK, "B")
            self.assertTrue(p["ok"], check)

    def test_a_policy_change_makes_the_pr_class_c_with_no_plan(self):
        """HOM-1143 B5: so pr-utworz never needs the head's own policy."""
        files = STACK + [{"filename": "deploy/pve-op/policy.toml", "status": "modified"}]
        self.assertEqual(et.klasa(files), "C")
        self.assertFalse(et.plan("", files, et.klasa(files))["wymagany"])

    def test_a_pve_op_host_needs_an_operation_after_it(self):
        """HOM-1143 B3: only what follows the host is judged, so nothing in front of it counts."""
        base = "Wdrożenie: `app-deploy homepage`; "
        for text in ("/usr/bin/ssh pve-op", "/usr/bin/ssh pve-op homepage", "sudo ssh pve-op", "timeout 60 ssh pve-op",
                     "ssh.exe pve-op", "ssh pve-op.home", "ssh pve-op", "ssh -T pve-op", "ssh -o BatchMode=yes pve-op",
                     "ssh pve-op -o BatchMode=yes", "ssh pve-op -p 22", "ssh pve-op -tp 22 homepage", "root@pve-op",
                     "ssh pve-op ssh", "ssh -T pve-op ssh", "ssh pve-op pve-op", "`ssh pve-op`", "ssh 'pve-op'", 'ssh "pve-op"',
                     "ssh 'pve-op' homepage", 'ssh "pve-op" homepage', """ssh 'pve-op" logs homepage""",
                     """ssh "pve-op' logs homepage""", "ssh pve-op' logs homepage",
                     "bash -c 'ssh pve-op' i curl", "smoke 200 przez ssh pve-op", "ssh pve-op, potem smoke",
                     "ssh pve-op logs homepage i ssh pve-op"):
            for part, body in (("Sprawdzenie", "Sprawdzenie: %s; Wycofanie: revert"),
                               ("Wycofanie", "Sprawdzenie: curl; Wycofanie: %s")):
                p = et.plan(base + body % text + NL, STACK, "B")
                self.assertEqual(p["braki"], [HOST_GAP % part], (part, text))
        for text in ("ssh pve-op logs homepage", "ssh -T pve-op app-diff homepage", "ssh pve-op -- logs homepage",
                     'ssh pve-op "logs homepage"', "ssh pve-op.home logs homepage", "revert", "smoke 200",
                     "zgodny deploy/pve-op/policy.toml", "ssh 'pve-op' logs homepage",
                     'ssh "pve-op" logs homepage', "ssh -T 'pve-op' -- logs homepage"):
            p = et.plan(base + "Sprawdzenie: %s; Wycofanie: %s" % (text, text) + NL, STACK, "B")
            self.assertTrue(p["ok"], (text, p["braki"]))
        for text in ("ssh pve-op app-deploy homepage z poprzedniego commita", "revert PR i ssh pve-op app-deploy homepage"):
            p = et.plan(base + "Sprawdzenie: curl; Wycofanie: %s" % text + NL, STACK, "B")
            self.assertTrue(p["ok"], (text, p["braki"]))

    def test_quotes_around_the_whole_user_at_host_are_stepped_over(self):
        """HOM-1143 B5: the opening quote of `'root@pve-op'` stands before the user."""
        base = "Wdrożenie: `app-deploy homepage`; "
        both = "Sprawdzenie: %s; Wycofanie: %s"
        for host in ("'root@pve-op'", '"root@pve-op"', "root@'pve-op'", "'pve-op'", "'root@pve-op.home'",
                     "'a.b-c_d@pve-op'"):
            text = "ssh %s logs homepage" % host
            p = et.plan(base + both % (text, text) + NL, STACK, "B")
            self.assertTrue(p["ok"], (text, p["braki"]))
        for text in ("ssh 'root@pve-op'", "ssh 'root@pve-op' homepage", """ssh 'root@pve-op" logs homepage""",
                     """ssh "root@pve-op' logs homepage""", "ssh root@pve-op' logs homepage", "ssh 'pve-op'",
                     "ssh 'pve-op' homepage", "bash -c 'ssh root@pve-op' i curl"):
            p = et.plan(base + "Sprawdzenie: %s; Wycofanie: revert" % text + NL, STACK, "B")
            self.assertEqual(p["braki"], [HOST_GAP % "Sprawdzenie"], text)
        for text in ("ssh 'root@pve-op' app-deploy homepage", 'ssh "pve-op" "app-deploy" homepage',
                     "ssh root@'pve-op' 'app-deploy homepage'"):
            p = et.plan(base + "Sprawdzenie: %s; Wycofanie: revert" % text + NL, STACK, "B")
            self.assertIn(REDEPLOY_GAP, p["braki"], text)

    def test_the_quoted_host_forms_by_generation(self):
        """HOM-1143 B5: user and host each bare or in one pair, or the whole word in one pair; shlex checks
        that every accepted form means `pve-op` (or `root@pve-op`) followed by `logs`."""
        def quoted(word):
            return {word, "'%s'" % word, '"%s"' % word}

        allowed = quoted("pve-op") | quoted("root@pve-op") | {u + "@" + h for u in quoted("root")
                                                              for h in quoted("pve-op")}
        q = ("", "'", '"')
        for wo, uo, uc, ho, hc, wc in itertools.product(q, repeat=6):
            for word in (wo + uo + "root" + uc + "@" + ho + "pve-op" + hc + wc, wo + ho + "pve-op" + hc + wc):
                text = "ssh %s logs x" % word
                try:
                    words = shlex.split(text)
                except ValueError:
                    words = []
                passed = not et.lacks_operation(text, ["homepage"])
                self.assertEqual(passed, word in allowed, text)
                if passed:
                    self.assertIn(words[1:3], (["pve-op", "logs"], ["root@pve-op", "logs"]), text)
        for text, passed in (("bash -c 'ssh pve-op logs x'", True), ('bash -c "ssh root@pve-op logs x"', True),
                             ("ssh 'root'@pve-op logs x", True), ("bash -c 'ssh pve-op' i curl", False),
                             ("sh -c 'pve-op logs x'", False), ("ssh 'root@pve-op logs x", False),
                             ("ssh root@'pve-op logs x", False), ("ssh 'pve-op' homepage", False),
                             ("ssh \"pve-op\"", False)):
            self.assertEqual(not et.lacks_operation(text, ["homepage"]), passed, text)

    def test_many_ssh_options_do_not_hang_the_plan_check(self):
        """HOM-1143: a PR body is free text, so a long line must be judged in linear time.
        In a subprocess: a backtracking or quadratic parse fails the timeout instead of hanging the suite."""
        code = """if 1:
            import importlib.machinery, importlib.util, sys
            loader = importlib.machinery.SourceFileLoader("e", sys.argv[1])
            m = importlib.util.module_from_spec(importlib.util.spec_from_loader("e", loader))
            loader.exec_module(m)
            files = [{"filename": "deploy/homepage/a.yaml"}]
            def ok(text):
                body = "Wdrożenie: `app-deploy homepage`; Sprawdzenie: curl; Wycofanie: " + text
                return m.plan(body, files, "B", b'[apps]\\nstacks = ["homepage"]\\n')["ok"]
            units = ["-p22 ", "-oA=b ", '-o "a b" ', '-o "a" ', "-T "]
            for unit in units + ["".join(units)]:
                assert ok("ssh pve-op " + unit * 2000 + "logs"), unit
                assert ok("ssh " + unit * 2000 + "ct103 uptime"), unit
                assert not ok("ssh " + unit * 2000 + "pve-op " + unit * 2000), unit
            assert not ok("ssh pve-op " + "-o pve-op " * 40000)
            assert ok("ssh pve-op logs " * 20000)
            ok("pve-op" + ".a" * 100000 + "/")
            assert ok("ssh '" + "a" * 100000 + "@pve-op' logs")
            assert ok("ssh 'a@pve-op' logs " * 20000)
            assert ok("ssh 'a'@'pve-op' logs " * 20000)
            assert not ok("ssh " + "'" * 100000 + "pve-op logs")
            assert not ok("ssh pve-op logs " + "'@" * 100000 + "pve-op logs")
        """
        r = subprocess.run([sys.executable, "-c", code, str(HERE / "etap2")], capture_output=True, text=True,
                           encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-600:])

    def test_check_and_rollback_stand_on_the_line_of_their_label(self):
        """HOM-1143 B3/B5 (review B of 76170751): a later line never fills an empty part, whatever it says."""
        step = "## Wdrożenie" + NL + "`app-deploy homepage`" + NL
        later = ("Klasa: B", "**Klasa:** B", "- Klasa: B", "`Klasa: B`", "klasa: B", "Closes HOM-1", "Closes: HOM-1",
                 "closes #12", "Refs HOM-1", "Eval: run abc", "OKF-unchanged: x: y", "| A | B |", "---",
                 "zwykły tekst", "- cofnij PR", "```" + NL + "cofnij PR" + NL + "```", "<!-- jak cofnąć -->",
                 "<!--" + NL + "jak cofnąć" + NL + "-->")
        heads = ((step + "Sprawdzenie:", NL + "Wycofanie: revert", CHECK_GAP),
                 (step + "Sprawdzenie: curl" + NL + "Wycofanie:", "", ROLL_GAP))
        for head, rest, gap in heads:
            for line in later:
                for sep in (NL, NL + NL):
                    body = head + sep + line + rest + NL
                    self.assertEqual(et.plan(body, STACK, "B")["braki"], [gap], body)
        full = step + "Sprawdzenie: curl" + NL + "**Wycofanie:** revert" + NL
        for line in later:
            self.assertTrue(et.plan(full + line + NL, STACK, "B")["ok"], line)
        # a comment that spans lines does not pull the next line up to the label
        body = step + "Sprawdzenie: curl" + NL + "Wycofanie: <!--" + NL + "-->Closes HOM-1" + NL
        self.assertEqual(et.plan(body, STACK, "B")["braki"], [ROLL_GAP])

    def test_labels_on_one_line_on_separate_lines_and_in_the_section(self):
        one = "Wdrożenie: `app-deploy homepage`; Sprawdzenie: curl; Wycofanie: revert PR"
        sep = ("Closes HOM-1" + NL + "Wdrożenie: `app-deploy homepage`" + NL + "Sprawdzenie: curl" + NL
               + "Wycofanie: revert PR" + NL + "Uwagi: x" + NL)
        sec = "## Wdrożenie" + NL + "`app-deploy homepage`" + NL + "- Sprawdzenie: curl" + NL + "- Wycofanie: revert PR" + NL
        sec2 = "## Wdrożenie" + NL + "Wdrożenie: `app-deploy homepage`; Sprawdzenie: curl; Wycofanie: revert" + NL
        for body in (one + NL, sep, sec, sec2):
            self.assertTrue(et.plan(body, STACK, "B")["ok"], body)
        # a labelled line not after a `Wdrożenie:` line, outside the section, is not part of the plan
        stray = "Sprawdzenie: curl" + NL + "Wycofanie: revert" + NL + "Wdrożenie: `app-deploy homepage`" + NL
        self.assertEqual(et.plan(stray, STACK, "B")["braki"], [CHECK_GAP, ROLL_GAP])
        self.assertEqual(et.plan_text(sep).splitlines()[1:], ["Sprawdzenie: curl", "Wycofanie: revert PR"])

    def test_a_missing_or_repeated_label_is_a_gap(self):
        self.assertEqual(et.plan("Wdrożenie: `app-deploy homepage`; Sprawdzenie: curl" + NL, STACK, "B")["braki"], [ROLL_GAP])
        self.assertEqual(et.plan("Wdrożenie: `app-deploy homepage`; Wycofanie: revert" + NL, STACK, "B")["braki"], [CHECK_GAP])
        dup = "Wdrożenie: `app-deploy homepage`; Sprawdzenie: curl; Sprawdzenie: brak; Wycofanie: revert" + NL
        p = et.plan(dup, STACK, "B")
        self.assertEqual(p["braki"], ["etykieta `Sprawdzenie:` występuje więcej niż raz; zostaw jedną"])
        dup = "Wdrożenie: `app-deploy homepage`; Sprawdzenie: curl; Wycofanie: revert" + NL + "Wdrożenie: x" + NL
        self.assertEqual(et.plan(dup, STACK, "B")["braki"], ["etykieta `Wdrożenie:` występuje więcej niż raz; zostaw jedną"])
        # the command before any label of the section is the Wdrożenie part; a second label is a repeat
        sec = "## Wdrożenie" + NL + "`app-deploy homepage`; Wdrożenie: x; Sprawdzenie: curl; Wycofanie: revert" + NL
        self.assertEqual(len(et.plan(sec, STACK, "B")["braki"]), 1)

    def test_plan_method_follows_the_pve_op_policy(self):
        """HOM-1143: a stack needs app-deploy, a component deploy; the wrong one fails."""
        tail = "; Sprawdzenie: smoke OK; Wycofanie: revert" + NL
        cases = [(STACK, "deploy homepage", False), (STACK, "app-deploy homepage", True),
                 (COMP, "app-deploy smoke", False), (COMP, "deploy smoke", True),
                 ([{"filename": "deploy/nowy-x/a.yaml"}], "deploy nowy-x", False)]  # in neither list
        cases += [(STACK, "app-deploy homepage.old", False), (STACK, "app-deploy homepage.", True),
                  (STACK, "app-deploy homepage/old", False), (STACK, "`app-deploy homepage`", True),
                  (STACK, "app-deploy homepage_x", False),
                  (STACK, "app-deploy homepage:old", False), (STACK, "app-deploy homepage,old", False)]
        for files, text, ok in cases:
            self.assertEqual(et.plan("Wdrożenie: " + text + tail, files, "B")["ok"], ok, text)

    def test_method_is_judged_in_the_deployment_part_only(self):
        """HOM-1143 B5: the command of every target stands in the Wdrożenie part, with its method; the
        other method there is a gap; a command in Sprawdzenie or Wycofanie decides nothing."""
        def body(w, s="curl", r="revert"):
            return "Wdrożenie: %s; Sprawdzenie: %s; Wycofanie: %s" % (w, s, r) + NL
        cases = [
            (body("renowacja", r="`app-deploy homepage`"), STACK, False),  # only in the rollback
            (body("renowacja", s="`app-deploy homepage`"), STACK, False),
            (body("renowacja, potem `app-deploy homepage`"), STACK, True),  # no order inside the part
            (body("`deploy homepage`", r="`app-deploy homepage`"), STACK, False),  # wrong beside right in the other part
            (body("`app-deploy homepage`", r="`deploy homepage` revert"), STACK, True),
            (body("`app-deploy homepage`, `deploy homepage`"), STACK, False),  # wrong in the step
            (body("`app-deploy homepage`, `deploy smoke`"), TWO, True),
            (body("`app-deploy homepage`, `app-deploy smoke`"), TWO, False),
            (body("`app-deploy homepage`", r="`deploy smoke`"), TWO, False),  # smoke only in the rollback
            (body("komponent `smoke`: `ssh pve-op deploy smoke`"), COMP, True),  # #996
        ]
        for text, files, ok in cases:
            self.assertEqual(et.plan(text, files, "B")["ok"], ok, text)
        p = et.plan(body("renowacja", r="`app-deploy homepage`"), STACK, "B")
        self.assertEqual(p["braki"], [HINT % "app-deploy homepage"])

    def test_wrong_method_in_the_step_has_its_own_message(self):
        """HOM-1143: the right command plus the wrong one in the Wdrożenie part: remove the wrong one."""
        tail = "; Sprawdzenie: smoke OK; Wycofanie: revert" + NL
        p = et.plan("Wdrożenie: `app-deploy homepage`, `deploy homepage`" + tail, STACK, "B")
        self.assertEqual(p["braki"], ["metoda: usuń `deploy homepage` z kroku wdrożenia (wymagane `app-deploy homepage`)"])
        p = et.plan("Wdrożenie: `deploy homepage`" + tail, STACK, "B")  # right one missing
        self.assertEqual(p["braki"], [HINT % "app-deploy homepage"])

    def test_target_outside_the_policy_is_rejected(self):
        """HOM-1143: a target in neither list gets a clear message; the PR's own policy decides."""
        files = [{"filename": "deploy/nowy-x/a.yaml"}]
        text = "Wdrożenie: app-deploy nowy-x; Sprawdzenie: smoke OK; Wycofanie: revert" + NL
        p = et.plan(text, files, "B")
        self.assertEqual(p["braki"], ["nowy-x nie ma w policy.toml; dodaj go do [apps] albo [deploy]"])
        head = b'[apps]' + bytes([10]) + b'stacks = ["nowy-x"]' + bytes([10])
        self.assertTrue(et.plan(text, files, "B", head)["ok"])  # added by this PR's policy
        bad = et.plan(text.replace("app-deploy", "deploy"), files, "B", head)  # wrong method by the head
        self.assertEqual(bad["braki"], [HINT % "app-deploy nowy-x"])

    CHANGED = [{"filename": "deploy/nowy-x/a.yaml"}, {"filename": "deploy/pve-op/policy.toml"}]

    def test_the_policy_is_the_just_fetched_tip_of_main(self):
        """HOM-1143 B3: never the checkout's file, never the PR head, never a ref that was not just fetched."""
        shown = bytes([10]).join([b"[apps]", b'stacks = ["nowy-x"]', b""])
        done = mock.Mock(returncode=0, stdout=shown, stderr=b"")
        with mock.patch.object(et, "policy_at", REAL_POLICY_AT), \
                mock.patch.object(et.subprocess, "run", return_value=done) as run:
            self.assertEqual(REAL_POLICY_SOURCE(), shown)
        self.assertEqual([c[0][0] for c in run.call_args_list],
                         [["git", "fetch", "-q", "origin", "main"],
                          ["git", "show", "origin/main:deploy/pve-op/policy.toml"]])

    def test_a_failed_policy_read_raises(self):
        ok = mock.Mock(returncode=0, stdout=b"", stderr=b"")
        for failing in ("fetch", "show"):
            def run(cmd, **kw):
                text = kw.get("text")
                bad = mock.Mock(returncode=128, stdout="" if text else b"", stderr="gone" if text else b"gone")
                return bad if cmd[1] == failing else ok
            with mock.patch.object(et, "policy_at", REAL_POLICY_AT), \
                    mock.patch.object(et.subprocess, "run", side_effect=run), self.assertRaises(OSError) as c:
                REAL_POLICY_SOURCE()
            self.assertIn("gone", str(c.exception))

    def test_a_pr_that_touches_the_policy_is_never_class_b(self):
        """HOM-1143: so the plan never needs the head's own policy file."""
        path, other = "deploy/pve-op/policy.toml", {"filename": "deploy/homepage/compose.yaml", "status": "modified"}
        entries = [{"filename": path, "status": s} for s in ("added", "modified", "removed", "changed")]
        for new in ("docs/policy.md", "deploy/homepage/policy.toml", "scripts/agent/policy.toml"):
            entries.append({"filename": new, "previous_filename": path, "status": "renamed"})
        for old in ("docs/policy.toml", "deploy/homepage/policy.toml"):
            entries.append({"filename": path, "previous_filename": old, "status": "renamed"})
        self.assertEqual(et.klasa([other]), "B")
        for e in entries:
            self.assertEqual(et.klasa([other, e]), "C", e)

    def test_plan_section_counts_and_scope(self):
        body = "## Wdrożenie\n`app-deploy homepage`; Sprawdzenie: smoke; Wycofanie: poprzedni obraz\n## Uwagi\nx\n"
        self.assertTrue(et.plan(body, STACK, "B")["ok"])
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
  scripts/agent/merge_guard/web.py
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
        self.assertEqual(s["pliki"], ["scripts/agent/merge_guard/web.py",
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
        self.assertEqual(s["pliki"], ["scripts/agent/merge_guard/web.py",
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
        with mock.patch.object(et, "policy_source", return_value=other):
            res = et.wynik(7, SHA, PLAN, STACK)
        self.assertFalse(res["ok"])  # homepage is no stack by this policy
        self.assertEqual(self.spawned, [])

    BROKEN = (OSError("git fetch for deploy/pve-op/policy.toml: Could not resolve host"), b"[apps", b"\xff\xfe")

    # valid TOML, wrong shape: not a table, or not a list of strings (a plain string would match by substring)
    WRONG_SHAPE = (b"apps = 1", b"deploy = 1", b"apps = [1]", b'[apps]\nstacks = "homepage"',
                   b"[apps]\nstacks = [1]", b'[deploy]\ncomponents = "x"', b"[deploy]\ncomponents = 1")

    def broken(self, how):
        kw = {"side_effect": how} if isinstance(how, Exception) else {"return_value": how}
        return mock.patch.object(et, "policy_source", **kw)

    def test_an_unreadable_policy_blocks_and_is_not_saved(self):
        """HOM-1143 B3 (review B of b4f1437c): a failed or unparsable policy never lets the review through."""
        for how in self.BROKEN + self.WRONG_SHAPE:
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
        for cls, files in (("A", STACK), ("C", STACK), ("B", [{"filename": "scripts/agent/x"}])):
            et.write_result(result(klasa=cls, plan_wdrozenia=none, plan_key=et.plan_key(PLAN, None)))
            self.fake_spawn()
            with self.broken(AssertionError("read")) as read:
                self.assertTrue(et.wynik(7, SHA, PLAN, files)["ok"], cls)
                self.assertTrue(et.wynik(7, SHA, "inny opis", files)["ok"], cls)
            read.assert_not_called()

    def work(self, cls, read):
        """The real worker body with git, GitHub and the checks replaced; returns what it saved."""
        done = mock.Mock(returncode=0, stdout="m" * 40, stderr="")
        run = run_name(os.getpid(), "a")
        with mock.patch.object(et, "git", return_value=done) as git, \
                mock.patch.object(et, "pr_view", return_value={"body": PLAN}), \
                mock.patch.object(et, "pr_files", return_value=STACK), \
                mock.patch.object(et, "klasa", return_value=cls), \
                mock.patch.object(et, "run_checks", return_value={"ok": True, "exit": 0}), \
                mock.patch.object(et, "k1_k3", return_value={"wymagany": False, "ok": True}), \
                mock.patch.object(et, "model_prompt", return_value={"paths": [], "ok": True}), \
                mock.patch.object(et, "policy_at", **read) as at:
            et.oblicz(7, SHA, run)
        self.assertEqual([c[0] for c in git.call_args_list if c[0][0] == "fetch"],
                         [("fetch", "-q", "origin", "main"), ("fetch", "-q", "origin", SHA)])
        return et.read_result(SHA, run + ".json"), at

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
                {"return_value": x} for x in (b"[apps", b"\xff\xfe") + self.WRONG_SHAPE]:
            res, _ = self.work("B", read)
            self.assertFalse(res["ok"], read)
            self.assertIn("nie udało się odczytać policy.toml", res["findings"][0])
            self.assertIsNone(res["plan_key"])
            et.write_result(res)  # published: the next call with a readable policy judges the plan again
            self.fake_spawn()
            self.assertTrue(et.wynik(7, SHA, PLAN, STACK)["ok"], read)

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
                answer["res"] = et.wynik(7, SHA, PLAN + "\n## Uwagi\nx\n", STACK, wait=10)
            except et.Brak as e:
                answer["brak"] = str(e)
        other = threading.Thread(target=call, daemon=True)

        def plan(*args):
            if threading.current_thread() is other:
                held.set()
                release.wait(10)
            return real(*args)
        et.plan = plan
        other.start()
        self.assertTrue(held.wait(10), "the second caller never reached the plan")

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
        res = et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=10)
        self.assertTrue(res["ok"], res["findings"])
        other.join(10)
        self.assertTrue(answer["res"]["run_checks"]["ok"], answer)
        self.assertTrue(et.read_result(SHA)["run_checks"]["ok"])

    @THREADS
    def test_refresh_during_a_failed_recompute_leaves_no_result(self):
        """Review B3: a removed verdict is not saved again, also when the new run fails."""
        et.write_result(result())  # a saved PASS: pr-review would skip its checks on it
        let_it_write, other, answer = self.plan_refresher()
        self.locked_worker(let_it_write, err="2026-12-01 git fetch failed")
        with self.assertRaises(et.Brak):
            et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=10)
        other.join(10)
        self.assertIsNone(et.read_result(SHA))
        self.assertIn("brak", answer, "the second caller still got the removed verdict")

    def test_recompute_answers_only_with_the_result_of_its_own_run(self):
        other = result(run_checks={"ok": False, "exit": 1, "failed": "Failed: test_other.py"})
        self.locked_worker(lambda: et.write_result(other), res=result())
        res = et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=10)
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
        self.assertEqual(et.wynik(7, SHA, PLAN, STACK, wait=10)["run_checks"]["tail"], "newer")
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
                                self.code = et.licz(number, sha)  # publishes, removes the lock
                        running.discard(pid)
                        after()
                    return self.code
            Worker.pid = pid
            return Worker()
        et.spawn = spawn

    def call(self, nowy, body=PLAN):
        """The tail of the result a call gets, or why it got none."""
        try:
            return et.wynik(7, SHA, body, STACK, nowy=nowy, wait=10)["run_checks"]["tail"]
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
        self.runs = [("first", second_comes, lambda: other.join(10)),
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
            together.wait(10)
            try:
                res = et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=20)
                got[name] = (res["run_checks"]["tail"], res["przebieg"])
            except et.Brak as e:
                got[name] = (str(e), "")
        threads = [threading.Thread(target=call, args=(n,), name=n, daemon=True) for n in "AB"]
        for x in threads:
            x.start()
        for x in threads:
            x.join(30)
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
        end = time.time() + 10
        while time.time() < end:
            if os.path.exists(path) and Path(path).read_text().strip():
                return int(Path(path).read_text())
            time.sleep(0.05)
        self.fail("no pid in %s" % path)

    def gone(self, pid):
        end = time.time() + 5
        while time.time() < end:
            try:
                if Path("/proc/%d/stat" % pid).read_text().split(")")[-1].split()[0] == "Z":
                    return True
            except OSError:
                return True
            time.sleep(0.05)
        return False

    def sleeper(self, name="sleepy.py", ignore_term=False):
        pidfile = os.path.join(self.d, name + ".pid")
        lines = ["import os, signal, time"]
        if ignore_term:
            lines.append("signal.signal(signal.SIGTERM, signal.SIG_IGN)")
        lines += ["open(%r, 'w').write(str(os.getpid()))" % pidfile, "time.sleep(60)", ""]
        return self.write(name, "\n".join(lines)), pidfile

    def run_group(self, argv, timeout, grace):
        got = {}
        t = threading.Thread(target=lambda: got.update(r=et.run_group(argv, self.d, timeout,
                                                                      grace=grace)))
        t.start()
        return t, got

    def test_run_checks_names_the_hung_check_and_nothing_is_left(self):
        path, pidfile = self.sleeper()
        harness = self.write("harness.py", "\n".join([
            "import concurrent.futures, sys",
            "sys.path.insert(0, %r)" % str(HERE.parent / "checks"),
            "import run_checks",
            "run_checks.install_stop()",
            "with concurrent.futures.ThreadPoolExecutor(2) as pool:",
            "    pool.submit(run_checks.run_script, %r, None).result()" % path, ""]))
        t, got = self.run_group([sys.executable, "-u", harness], 1.5, 5)
        child = self.wait_pid(pidfile)
        t.join(20)
        out, rc = got["r"]
        self.assertEqual(rc, "timeout")
        self.assertIn("still running: sleepy.py", out)
        self.assertTrue(self.gone(child), "an oracle script outlived the timeout")

    def test_a_check_that_ignores_sigterm_gets_sigkill(self):
        path, pidfile = self.sleeper("stubborn.py", ignore_term=True)
        parent = self.write("parent.py", "\n".join([
            "import subprocess, sys, time",
            "subprocess.Popen([sys.executable, %r])" % path,
            "print('started', flush=True)", "time.sleep(60)", ""]))
        t, got = self.run_group([sys.executable, "-u", parent], 1.5, 0.5)
        child = self.wait_pid(pidfile)
        t.join(20)
        out, rc = got["r"]
        self.assertEqual(rc, "timeout")
        self.assertIn("started", out)
        self.assertTrue(self.gone(child), "a check ignoring SIGTERM outlived the timeout")

    def test_a_normal_end_is_unchanged(self):
        ok = self.write("ok.py", "print('fine')\n")
        self.assertEqual(et.run_group([sys.executable, ok], self.d, 10), ("fine\n", 0))


if __name__ == "__main__":
    unittest.main()
