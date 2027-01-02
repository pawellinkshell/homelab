#!/usr/bin/env python3
import datetime as dt
import json
import os
import tempfile
import unittest
from unittest import mock

import drift

NOW = dt.datetime(2026, 11, 16, 10, 0)


def row(name, state="ok", oldest=None, files=()):
    return {"name": name, "kind": "component", "state": state, "oldest": oldest,
            "files": list(files)}


class Summary(unittest.TestCase):
    def test_all_ok(self):
        out, old = drift.summarize({"commit": "a" * 40, "components": [row("a"), row("b")]}, NOW)
        self.assertEqual((out["stan"], out["wynik"], out["rozjazd"], old),
                         ("OK", "wszystko zgodne z main", 0, []))
        self.assertEqual(out["main"], "aaaaaaaa")

    def test_differs_lists_oldest_and_flags_over_24h(self):
        rows = [row("glances", "differs", "2026-11-14T08:00:00+01:00", ["pve:/x"]),
                row("smoke", "differs", "2026-11-16T09:00:00+01:00", ["103:/y"]), row("z")]
        out, old = drift.summarize({"commit": "b" * 40, "components": rows}, NOW)
        self.assertEqual(out["stan"], "rozjazd")
        self.assertIn("glances (od 14.11 08:00)", out["wynik"])
        self.assertEqual(out["najstarsza"], "14.11 08:00")
        self.assertEqual([r["name"] for r in old], ["glances"])   # smoke is only 1 h old

    def test_no_date_counts_as_old_and_errors_are_named(self):
        rows = [row("a", "differs", None, ["f"]), row("b", "error")]
        out, old = drift.summarize({"components": rows}, NOW)
        self.assertEqual(len(old), 1)
        self.assertIn("nie sprawdzono: b", out["wynik"])
        out, _ = drift.summarize({"components": [row("b", "error")]}, NOW)
        self.assertEqual(out["stan"], "błąd kontroli")


class Report(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.st = os.path.join(self.d.name, "stan.json")
        self.old = [row("glances", "differs", "2026-11-14T08:00:00+01:00", ["pve:/x"])]

    def tearDown(self):
        self.d.cleanup()

    def test_creates_once_while_open_then_again_when_closed(self):
        issue = mock.Mock(return_value=("HOM-999", "https://x"))
        opened = mock.Mock(return_value=True)
        self.assertEqual(drift.report(self.old, self.st, False, issue, opened), "HOM-999")
        self.assertIn("glances", issue.call_args[0][0])
        self.assertEqual(drift.report(self.old, self.st, False, issue, opened), None)
        self.assertEqual(issue.call_count, 1)
        opened.return_value = False
        self.assertEqual(drift.report(self.old, self.st, False, issue, opened), "HOM-999")
        self.assertEqual(issue.call_count, 2)

    def test_new_component_gets_an_issue_while_an_old_one_is_open(self):
        """HOM-1342: open HOM-497 (immich) silenced 16 days of new drift; skip only when covered."""
        issue = mock.Mock(side_effect=[("HOM-1", "u1"), ("HOM-2", "u2")])
        opened = mock.Mock(return_value=True)
        self.assertEqual(drift.report(self.old, self.st, False, issue, opened), "HOM-1")
        wiedza = row("wiedza", "differs", "2026-11-14T08:00:00+01:00", ["101:/w"])
        self.assertEqual(drift.report(self.old + [wiedza], self.st, False, issue, opened), "HOM-2")
        self.assertIsNone(drift.report([wiedza], self.st, False, issue, opened))  # covered by HOM-2
        self.assertEqual(issue.call_count, 2)

    def test_state_without_names_covers_nothing(self):
        with open(self.st, "w", encoding="utf-8") as f:
            json.dump({"zadanie": "HOM-497"}, f)   # written before HOM-1342
        issue = mock.Mock(return_value=("HOM-3", "u"))
        self.assertEqual(drift.report(self.old, self.st, False, issue, mock.Mock(return_value=True)),
                         "HOM-3")

    def test_claude_gate_row_is_deployed_like_the_others(self):
        """HOM-2269 A5: claude-gate (kind gate; owner in an older pve-op) is the agent's deploy."""
        for kind in ("gate", "owner"):
            issue = mock.Mock(return_value=("HOM-999", "https://x"))
            gate = {**row("claude-gate", "differs", "2026-11-14T08:00:00", ["pve:/x"]), "kind": kind}
            drift.report([gate], os.path.join(self.d.name, kind), False, issue, mock.Mock())
            desc = issue.call_args[0][1]
            self.assertIn("`claude-gate`: 1 plik(ów), najstarsza niewdrożona zmiana 14.11 08:00\n", desc)
            self.assertIn("ssh pve-op deploy-diff", desc)

    def test_nothing_old_or_dry_makes_no_issue(self):
        issue = mock.Mock()
        self.assertIsNone(drift.report([], self.st, False, issue, mock.Mock()))
        self.assertIsNone(drift.report(self.old, self.st, True, issue, mock.Mock()))
        issue.assert_not_called()
        self.assertFalse(os.path.exists(self.st))


class Fetch(unittest.TestCase):
    def test_retries_when_pve_op_is_busy(self):
        busy = mock.Mock(returncode=3, stdout="",
                         stderr="pve-op: denied: another pve-op operation is running")
        good = mock.Mock(returncode=0, stdout="x\n" + json.dumps({"components": []}) + "\n",
                         stderr="")
        with mock.patch("drift.subprocess.run", side_effect=[busy, good]) as run, \
                mock.patch("drift.time.sleep") as sl:
            self.assertEqual(drift.fetch(), {"components": []})
        self.assertEqual(run.call_args[0][0], ["ssh", "pve-op", "drift", "json"])
        sl.assert_called_once_with(60)

    def test_other_error_fails_at_once(self):
        bad = mock.Mock(returncode=3, stdout="", stderr="pve-op: denied: backup window")
        with mock.patch("drift.subprocess.run", return_value=bad) as run:
            with self.assertRaises(RuntimeError):
                drift.fetch()
        self.assertEqual(run.call_count, 1)

    def test_main_writes_error_state(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "drift.json")
            with mock.patch("drift.fetch", side_effect=RuntimeError("boom")):
                self.assertEqual(drift.main(["--zapisz", f]), 1)
            with open(f) as fh:
                self.assertEqual(json.load(fh)["stan"], "błąd kontroli")


if __name__ == "__main__":
    unittest.main()
