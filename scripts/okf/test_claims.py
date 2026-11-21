#!/usr/bin/env python3
"""Tests for scripts/okf/claims.py and its use in check_okf.py (HOM-455)."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "checks"))
import claims  # noqa: E402
import check_okf  # noqa: E402

URL = claims.REPO_URL + "/blob/main/deploy/foo/compose.yml"
CODE = "services:\n  app:\n    image: foo:1.2.3\n    restart: always\n"
CARD = """---
type: Module
description: Test card.
domain: platform
code_refs: [deploy/foo/**]
docs: []
generated: {by: claude-code/homelab, at: 2026-11-20T00:00:00Z}
stale_after: 2027-02-11T00:00:00Z
sources:
  - {id: c-pin, resource: "%s#L%s", x-homelab-sha: "%s"}
---
# Foo

## Facts
- The app runs foo 1.2.3[^c-pin].
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, "deploy/foo"))
        os.makedirs(os.path.join(self.root, ".ai/okf"))
        self.code = "deploy/foo/compose.yml"
        self.card = ".ai/okf/foo.md"
        self.write(self.code, CODE)
        sha = claims.digest(CODE.split("\n")[2:3])
        self.write(self.card, CARD % (URL, "3-L3", sha))
        self.sha = sha

    def write(self, rel, text):
        with open(os.path.join(self.root, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.root, rel), encoding="utf-8") as f:
            return f.read()

    def states(self):
        results, errors = claims.check([self.card], self.root)
        return [r["state"] for r in results], errors

    def run_cli(self, *argv):
        out = io.StringIO()
        with mock.patch.object(claims, "ROOT", self.root), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = claims.main(list(argv))
        return rc, out.getvalue()


class Digest(unittest.TestCase):
    def test_trailing_whitespace_ignored(self):
        self.assertEqual(claims.digest(["a  ", "b\t"]), claims.digest(["a", "b"]))
        self.assertEqual(len(claims.digest(["a"])), 12)

    def test_content_matters(self):
        self.assertNotEqual(claims.digest(["a"]), claims.digest(["b"]))


class States(Base):
    def test_ok(self):
        self.assertEqual(self.states(), (["ok"], []))

    def test_single_line_range(self):
        self.write(self.card, CARD % (URL, "3", self.sha))
        self.assertEqual(self.states(), (["ok"], []))

    def test_moved(self):
        self.write(self.code, "# header\n" + CODE)
        results, _ = claims.check([self.card], self.root)
        self.assertEqual(results[0]["state"], "moved")
        self.assertEqual(results[0]["moved_to"], "L4-L4")

    def test_stale(self):
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        self.assertEqual(self.states()[0], ["stale"])

    def test_missing_file(self):
        os.remove(os.path.join(self.root, self.code))
        self.assertEqual(self.states()[0], ["missing"])

    def test_missing_range(self):
        self.write(self.code, "services:\n")
        self.assertEqual(self.states()[0], ["missing"])


class Structure(Base):
    def test_footnote_without_source(self):
        self.write(self.card, self.read(self.card) + "- Another fact[^c-other].\n")
        _, errors = self.states()
        self.assertTrue(any("[^c-other]" in e for e in errors), errors)

    def test_source_not_cited(self):
        self.write(self.card, self.read(self.card).replace("[^c-pin]", ""))
        _, errors = self.states()
        self.assertTrue(any("not cited" in e for e in errors), errors)

    def test_footnote_in_code_span_ignored(self):
        text = self.read(self.card) + "- Write `[^c-x]` for a claim.\n"
        self.write(self.card, text)
        self.assertEqual(self.states(), (["ok"], []))

    def test_claim_without_hash(self):
        self.write(self.card, self.read(self.card).replace(f', x-homelab-sha: "{self.sha}"', ""))
        _, errors = self.states()
        self.assertTrue(any("needs x-homelab-sha" in e for e in errors), errors)

    def test_hash_without_claim_id(self):
        self.write(self.card, self.read(self.card).replace("c-pin", "pin"))
        _, errors = self.states()
        self.assertTrue(any("starts with c-" in e for e in errors), errors)

    def test_bad_resource(self):
        self.write(self.card, self.read(self.card).replace(URL + "#L3-L3", "deploy/foo/compose.yml"))
        _, errors = self.states()
        self.assertTrue(any("resource must be" in e for e in errors), errors)

    def test_memory_sources_are_not_claims(self):
        text = self.read(self.card).replace(
            "sources:\n", 'sources:\n  - {id: HOM-1, resource: "https://linear.app/x/issue/HOM-1"}\n')
        self.write(self.card, text)
        self.assertEqual(self.states(), (["ok"], []))


class OkfFindings(Base):
    def test_ok_no_findings(self):
        self.assertEqual(claims.okf_findings([self.card], [], root=self.root), ([], []))

    def test_stale_touched_evidence_fails(self):
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        err, warn = claims.okf_findings([self.card], [self.code], root=self.root)
        self.assertEqual(len(err), 1)
        self.assertEqual(warn, [])

    def test_stale_touched_card_fails(self):
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        err, _ = claims.okf_findings([self.card], [self.card], root=self.root)
        self.assertEqual(len(err), 1)

    def test_stale_untouched_warns(self):
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        err, warn = claims.okf_findings([self.card], ["docs/other.md"], root=self.root)
        self.assertEqual((len(err), len(warn)), (0, 1))

    def test_stale_renovate_warns(self):
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        err, warn = claims.okf_findings([self.card], [self.code], renovate=True, root=self.root)
        self.assertEqual((len(err), len(warn)), (0, 1))

    def test_missing_touched_fails(self):
        os.remove(os.path.join(self.root, self.code))
        err, _ = claims.okf_findings([self.card], [self.code], root=self.root)
        self.assertEqual(len(err), 1)

    def test_moved_warns_even_when_touched(self):
        self.write(self.code, "# header\n" + CODE)
        err, warn = claims.okf_findings([self.card], [self.code], root=self.root)
        self.assertEqual((len(err), len(warn)), (0, 1))
        self.assertIn("claims.py fix", warn[0])

    def test_structural_error_always_fails(self):
        self.write(self.card, self.read(self.card) + "- x[^c-nope].\n")
        err, _ = claims.okf_findings([self.card], [], renovate=True, root=self.root)
        self.assertEqual(len(err), 1)


class Commands(Base):
    def test_check_exit_codes(self):
        self.assertEqual(self.run_cli("check", self.card)[0], 0)
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        rc, out = self.run_cli("check", self.card)
        self.assertEqual(rc, 1)
        self.assertIn("stale 1", out)

    def test_check_json(self):
        rc, out = self.run_cli("check", "--json", "foo")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out)["claims"][0]["state"], "ok")

    def test_fix_rewrites_range(self):
        self.write(self.code, "# a\n# b\n" + CODE)
        rc, _ = self.run_cli("fix", self.card)
        self.assertEqual(rc, 0)
        self.assertIn("compose.yml#L5\"", self.read(self.card))
        self.assertEqual(self.states(), (["ok"], []))

    def test_fix_keeps_multi_line_range(self):
        sha = claims.digest(CODE.split("\n")[1:3])
        self.write(self.card, CARD % (URL, "2-L3", sha))
        self.write(self.code, "# a\n" + CODE)
        self.run_cli("fix", self.card)
        self.assertIn("compose.yml#L3-L4\"", self.read(self.card))
        self.assertEqual(self.states(), (["ok"], []))

    def test_pin_stores_new_hash(self):
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        rc, _ = self.run_cli("pin", self.card, "c-pin")
        self.assertEqual(rc, 0)
        self.assertNotIn(self.sha, self.read(self.card))
        self.assertEqual(self.states(), (["ok"], []))

    def test_pin_unknown_claim(self):
        self.assertEqual(self.run_cli("pin", self.card, "c-nope")[0], 2)

    def test_pin_missing_file(self):
        os.remove(os.path.join(self.root, self.code))
        self.assertEqual(self.run_cli("pin", self.card, "c-pin")[0], 1)

    def test_verify_adds_event_and_ledger(self):
        ledger = os.path.join(self.root, "zdarzenia.jsonl")
        with mock.patch.dict(os.environ, {"ZDARZENIA_PLIK": ledger}):
            rc, _ = self.run_cli("verify", self.card)
        self.assertEqual(rc, 0)
        text = self.read(self.card)
        self.assertRegex(text, r"verified: \[\{by: claude-code/homelab, at: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\}\]")
        fm, err = check_okf.parse_card(text)
        self.assertIsNone(err)
        self.assertEqual(fm["verified"][0]["by"], "claude-code/homelab")
        with open(ledger, encoding="utf-8") as f:
            ev = json.loads(f.readline())
        self.assertEqual(ev["type"], claims.EVENT)
        self.assertEqual(ev["data"]["card"], self.card)
        self.assertEqual(ev["data"]["claims"], 1)

    def test_verify_appends_to_existing_list(self):
        self.write(self.card, self.read(self.card).replace(
            "sources:", "verified: [{by: human:pawel, at: 2026-11-01T00:00:00Z}]\nsources:"))
        with mock.patch.dict(os.environ, {"ZDARZENIA_PLIK": os.path.join(self.root, "z.jsonl")}):
            self.run_cli("verify", self.card)
        fm, _ = check_okf.parse_card(self.read(self.card))
        self.assertEqual([e["by"] for e in fm["verified"]], ["human:pawel", "claude-code/homelab"])

    def test_verify_refuses_when_not_ok(self):
        self.write(self.code, CODE.replace("1.2.3", "1.2.4"))
        rc, _ = self.run_cli("verify", self.card)
        self.assertEqual(rc, 1)
        self.assertNotIn("verified:", self.read(self.card))

    def test_verify_ledger_error_only_warns(self):
        with mock.patch.dict(os.environ, {"ZDARZENIA_PLIK": "/proc/nope/z.jsonl"}):
            rc, _ = self.run_cli("verify", self.card)
        self.assertEqual(rc, 0)
        self.assertIn("verified:", self.read(self.card))


class RepoCards(unittest.TestCase):
    def test_repo_cards_have_no_claim_errors(self):
        _, errors = claims.check(claims.all_cards())
        self.assertEqual(errors, [])

    def test_check_okf_imports_claims(self):
        self.assertIs(check_okf.claims, claims)


if __name__ == "__main__":
    unittest.main()
