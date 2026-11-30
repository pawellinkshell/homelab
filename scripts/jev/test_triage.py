#!/usr/bin/env python3
"""Tests for triage.py (HOM-73). No network: Jev and the Cezar API are stubbed.

    python3 scripts/jev/test_triage.py
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import triage  # noqa: E402

COMPLETE = """HOM-900: Kafelek OpenRouter na Homepage
Dodaj kafelek z linkiem do panelu OpenRouter.

## Kryteria akceptacji

* Kafelek w sekcji „Usługi zewnętrzne” w deploy/homepage/config/services.yaml.
* run_checks.py przechodzi.
"""
NO_CRITERIA = "HOM-901: Popraw coś w dokumentacji\nGdzieś jest literówka, popraw ją."


def answers(wf="homelab-pr", owner=0.1, crit=0.8):
    return {"workflow": {"type": "choice", "choice": wf}, "owner": {"type": "noul", "noul": owner},
            "criteria": {"type": "noul", "noul": crit}}


def fake_decide(fwd, rev=None, calls=None):
    """Stub of jev.decide: first call answers `fwd`, second `rev`; records (options, state)."""
    calls = [] if calls is None else calls
    seq = [fwd, rev or fwd]

    def decide(questions, state, retries=2):
        calls.append((list(questions["workflow"]["criteria"]), state))
        return {"answers": seq[min(len(calls), 2) - 1], "usage": {"cost": 0.00003}}
    return decide


class Decision(unittest.TestCase):
    def test_complete_task_is_ready(self):
        d = triage.decide_triage(COMPLETE, answers(), answers(), "homelab-pr")
        self.assertEqual(d["decision"], "ready")
        self.assertTrue(d["criteria_section"])
        self.assertEqual(d["missing"], [])

    def test_no_section_would_comment(self):
        d = triage.decide_triage(NO_CRITERIA, answers(crit=0.9), answers(crit=0.9))
        self.assertEqual(d["decision"], "would-comment")
        self.assertIn("brak sekcji „Kryteria akceptacji”", d["missing"])

    def test_mention_is_not_a_section(self):
        for text in ["Każde zadanie ma sekcję „Kryteria akceptacji”. Do zrobienia: x",
                     "noul ma sprawdzalne kryteria akceptacji, noul wymaga"]:
            self.assertFalse(triage.CRIT_SECTION.search(text), text)
        for text in ["## Kryteria akceptacji\n* a", "**Kryteria akceptacji**\n- a",
                     "Kryteria akceptacji: unit i timer", "### Kryteria akceptacji (A1-A3)"]:
            self.assertTrue(triage.CRIT_SECTION.search(text), text)

    def test_uncheckable_criteria(self):
        d = triage.decide_triage(COMPLETE, answers(crit=0.1), answers(crit=0.2))
        self.assertEqual(d["decision"], "would-comment")
        self.assertTrue(any("nie są sprawdzalne" in m for m in d["missing"]))

    def test_owner_thresholds(self):
        hi = triage.decide_triage(COMPLETE, answers(owner=0.8), answers(owner=0.7))
        self.assertEqual(hi["decision"], "would-comment")
        self.assertTrue(any("właściciela" in m for m in hi["missing"]))
        mid = triage.decide_triage(COMPLETE, answers(owner=0.5), answers(owner=0.4))
        self.assertEqual(mid["decision"], "ready-low-confidence")
        self.assertTrue(any("needs owner" in n for n in mid["notes"]))

    def test_order_disagreement_is_low_confidence(self):
        d = triage.decide_triage(COMPLETE, answers(wf="homelab-pr"), answers(wf="inne"))
        self.assertEqual(d["decision"], "ready-low-confidence")
        self.assertEqual(d["workflow"], ["homelab-pr", "inne"])

    def test_inne_would_comment(self):
        d = triage.decide_triage(COMPLETE, answers(wf="inne"), answers(wf="inne"))
        self.assertEqual(d["decision"], "would-comment")

    def test_workflow_mismatch_note(self):
        d = triage.decide_triage(COMPLETE, answers(wf="pve-diagnoza"), answers(wf="pve-diagnoza"),
                                 "homelab-pr")
        self.assertEqual(d["decision"], "ready-low-confidence")
        self.assertIn("Jev suggests pve-diagnoza", d["notes"][0])


class Requests(unittest.TestCase):
    def test_two_passes_reversed_order(self):
        calls = []
        rec = triage.triage(COMPLETE, "homelab-pr", decide=fake_decide(answers(), answers(), calls))
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], list(triage.WORKFLOWS))
        self.assertEqual(calls[1][0], list(reversed(triage.WORKFLOWS)))
        self.assertEqual(calls[0][1]["title"], "HOM-900: Kafelek OpenRouter na Homepage")
        self.assertIn("Kryteria akceptacji", calls[0][1]["description"])
        self.assertEqual(rec["decision"], "ready")
        self.assertAlmostEqual(rec["cost"], 0.00006)

    def test_jev_error_is_no_triage(self):
        def boom(*a, **k):
            raise triage.jev.JevError("HTTP 503: down")
        rec = triage.triage(COMPLETE, decide=boom)
        self.assertEqual(rec["decision"], "no-triage")
        self.assertIn("503", rec["error"])

    def test_text_is_capped(self):
        title, desc = triage.split_task("T\n" + "x" * 20000)
        self.assertEqual(title, "T")
        self.assertEqual(len(desc), triage.MAX_TEXT)


class Main(unittest.TestCase):
    def setUp(self):
        # An Orca or Cezar run (e.g. pr-review running these tests) exports its own run variables.
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for var in ("ORCA_RUN_FILE", "ORCA_RUN_ID", "CEZ_RUN_ID"):
            os.environ.pop(var, None)

    def run_main(self, env, decide=None, run=None):
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, dict(env, CEZ_SHARED_CACHE_DIR=tmp), clear=False), \
                mock.patch.object(triage, "git_dir", return_value=tmp), \
                mock.patch.object(triage, "run_record", return_value=run), \
                mock.patch.object(triage.jev, "decide", decide or fake_decide(answers())), \
                redirect_stdout(out):
            rc = triage.main([])
            files = {}
            for f in os.listdir(tmp):
                with open(os.path.join(tmp, f), encoding="utf-8") as fh:
                    files[f] = fh.read()
        return rc, out.getvalue(), files

    def test_run_from_api_records_shadow(self):
        run = {"id": "r1", "task": NO_CRITERIA, "workflow": "homelab-pr"}
        rc, out, files = self.run_main({"CEZ_RUN_ID": "r1"}, run=run)
        self.assertEqual(rc, 0)
        self.assertIn("SHADOW", out)
        self.assertIn("would-comment", out)
        self.assertIn("enforcing mode would stop here", out)
        rec = json.loads(files["triage.json"])
        self.assertEqual(rec["run"], "r1")
        self.assertEqual(rec["mode"], "shadow")
        self.assertEqual(json.loads(files["triage-shadow.jsonl"].splitlines()[0])["decision"],
                         "would-comment")

    def test_run_from_orca_run_file(self):  # HOM-657: no Cezar API
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "run.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"id": "o1", "task": NO_CRITERIA, "workflow": "pve-diagnoza"}, f)
            rc, out, files = self.run_main({"ORCA_RUN_FILE": path}, run=None)
        self.assertEqual(rc, 0)
        rec = json.loads(files["triage.json"])
        self.assertEqual(rec["run"], "o1")
        self.assertEqual(rec["run_workflow"], "pve-diagnoza")

    def test_missing_run_never_fails(self):
        rc, out, _ = self.run_main({"CEZ_RUN_ID": "nope"}, run=None)
        self.assertEqual(rc, 0)
        self.assertIn("no-triage", out)

    def test_api_down_never_fails(self):
        with mock.patch.object(triage, "run_record", side_effect=OSError("refused")), \
                redirect_stdout(io.StringIO()) as out, \
                mock.patch.dict(os.environ, {"CEZ_RUN_ID": "r1"}):
            self.assertEqual(triage.main([]), 0)
        self.assertIn("cannot read the task", out.getvalue())

    def test_jev_down_never_fails(self):
        def boom(*a, **k):
            raise OSError("no key file")
        run = {"id": "r1", "task": COMPLETE, "workflow": "homelab-pr"}
        rc, out, files = self.run_main({"CEZ_RUN_ID": "r1"}, decide=boom, run=run)
        self.assertEqual(rc, 0)
        self.assertIn("no-triage", out)
        self.assertIn("run continues", out)


if __name__ == "__main__":
    unittest.main()
