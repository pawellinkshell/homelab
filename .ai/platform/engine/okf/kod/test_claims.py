#!/usr/bin/env python3
"""Tests for .ai/platform/engine/okf/kod/claims.py and its use in check_okf.py (HOM-455)."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
REPO_DIR = next(p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir())
# both places until HOM-1821, the new one first
sys.path[:0] = [str(REPO_DIR / d) for d in (".ai/platform/engine/checks/kod", "scripts/checks")]
import claims  # noqa: E402
import check_okf  # noqa: E402

REPO = "https://github.com/o/homelab"
CODE = "a = 1\nb = 2  \nc = 3\nd = 4\n"
CARD = """---
type: Module
description: test card
generated: {by: claude-code/homelab, at: 2026-11-20T00:00:00Z}
sources:
  - {id: c-bc, resource: "%s/blob/main/x.py#L2-L3", x-homelab-sha: "%s"}
---
# T

## Facts
- b and c are set.[^c-bc]
"""


def sha(*lines):
    return claims.digest(list(lines))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, ".ai", "okf"))
        self.write("x.py", CODE)
        self.card = ".ai/okf/t.md"
        self.write(self.card, CARD % (REPO, sha("b = 2", "c = 3")))

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, text):
        with open(os.path.join(self.root, path), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, path):
        with open(os.path.join(self.root, path), encoding="utf-8") as f:
            return f.read()

    def check(self):
        return claims.check([self.card], self.root, REPO)

    def states(self):
        results, errors = self.check()
        self.assertEqual(errors, [])
        return [(r["id"], r["state"]) for r in results]


class TestStates(Base):
    def test_ok_ignores_trailing_whitespace(self):
        self.assertEqual(self.states(), [("c-bc", "ok")])

    def test_moved(self):
        self.write("x.py", "# new\n# lines\n" + CODE)
        results, _ = self.check()
        self.assertEqual(results[0]["state"], "moved")
        self.assertEqual(results[0]["now"], (4, 5))

    def test_changed(self):
        self.write("x.py", CODE.replace("c = 3", "c = 30"))
        self.assertEqual(self.states(), [("c-bc", "changed")])

    def test_range_past_end_is_changed(self):
        self.write("x.py", "a = 1\n")
        self.assertEqual(self.states(), [("c-bc", "changed")])

    def test_missing(self):
        os.remove(os.path.join(self.root, "x.py"))
        self.assertEqual(self.states(), [("c-bc", "missing")])

    def test_moved_picks_nearest_window(self):
        self.write("x.py", "b = 2\nc = 3\nx\nb = 2\nc = 3\n")
        results, _ = self.check()
        self.assertEqual(results[0]["now"], (1, 2))

    def test_single_line_range(self):
        self.write(self.card, CARD.replace("#L2-L3", "#L1") % (REPO, sha("a = 1")))
        self.assertEqual(self.states(), [("c-bc", "ok")])


class TestAllCards(Base):
    def test_stale_claim_in_module_card_is_checked(self):
        # HOM-1073 A2
        os.makedirs(os.path.join(self.root, ".ai", "modules", "m"))
        self.write(".ai/modules/m/card.md", CARD % (REPO, sha("b = 2", "c = 30")))
        results, errors = claims.check(claims.all_cards(self.root), self.root, REPO)
        self.assertEqual(errors, [])
        self.assertIn((".ai/modules/m/card.md", "changed"), [(r["card"], r["state"]) for r in results])
        self.assertEqual(claims.card_path("modules/m", self.root), ".ai/modules/m/card.md")


class TestStructure(Base):
    def errors(self, text):
        self.write(self.card, text)
        return self.check()[1]

    def test_ref_without_source(self):
        e = self.errors(CARD % (REPO, sha("b = 2", "c = 3")) + "- more[^c-zz]\n")
        self.assertTrue(any("[^c-zz]" in x and "no sources entry" in x for x in e), e)

    def test_source_without_ref(self):
        e = self.errors((CARD % (REPO, sha("b = 2", "c = 3"))).replace("[^c-bc]", ""))
        self.assertTrue(any("has no [^c-bc]" in x for x in e), e)

    def test_ref_in_code_fence_ignored(self):
        text = CARD % (REPO, sha("b = 2", "c = 3")) + "```\nexample[^c-zz]\n```\n"
        self.assertEqual(self.errors(text), [])

    def test_bad_resource_and_other_repo(self):
        e = self.errors(CARD % ("https://github.com/x/other", sha("b = 2", "c = 3")))
        self.assertTrue(any("not in this repo" in x for x in e), e)
        e = self.errors((CARD % (REPO, sha("b = 2", "c = 3"))).replace("#L2-L3", ""))
        self.assertTrue(any("resource is no" in x for x in e), e)

    def test_bad_sha(self):
        e = self.errors(CARD % (REPO, "XYZ"))
        self.assertTrue(any("x-homelab-sha must be" in x for x in e), e)

    def test_source_without_sha_is_not_a_claim(self):
        text = CARD.replace(', x-homelab-sha: "%s"', "").replace("[^c-bc]", "") % REPO
        self.write(self.card, text)
        self.assertEqual(self.check(), ([], []))

    def test_block_style_entry(self):
        text = CARD.replace('  - {id: c-bc, resource: "%s/blob/main/x.py#L2-L3", x-homelab-sha: "%s"}',
                            '  - id: c-bc\n    resource: "%s/blob/main/x.py#L2-L3"\n    x-homelab-sha: "%s"')
        self.write(self.card, text % (REPO, "0" * 12))
        self.assertEqual(self.states(), [("c-bc", "changed")])
        claims.pin(self.card, "c-bc", self.root, REPO)
        self.assertEqual(self.states(), [("c-bc", "ok")])


class TestCommands(Base):
    def test_fix_rewrites_range(self):
        self.write("x.py", "# new\n" + CODE)
        moved, errors = claims.fix([self.card], self.root, REPO)
        self.assertEqual((len(moved), errors), (1, []))
        self.assertIn("x.py#L3-L4", self.read(self.card))
        self.assertEqual(self.states(), [("c-bc", "ok")])

    def test_fix_leaves_changed(self):
        self.write("x.py", CODE.replace("c = 3", "c = 30"))
        moved, _ = claims.fix([self.card], self.root, REPO)
        self.assertEqual(moved, [])
        self.assertIn("x.py#L2-L3", self.read(self.card))

    def test_pin_after_check(self):
        self.write("x.py", CODE.replace("c = 3", "c = 30"))
        new = claims.pin(self.card, "c-bc", self.root, REPO)
        self.assertEqual(new, sha("b = 2", "c = 30"))
        self.assertIn(f'x-homelab-sha: "{new}"', self.read(self.card))
        self.assertEqual(self.states(), [("c-bc", "ok")])

    def test_pin_missing_file_or_claim(self):
        with self.assertRaises(ValueError):
            claims.pin(self.card, "c-nope", self.root, REPO)
        os.remove(os.path.join(self.root, "x.py"))
        with self.assertRaises(ValueError):
            claims.pin(self.card, "c-bc", self.root, REPO)


class TestVerify(Base):
    def setUp(self):
        super().setUp()
        self.ledger = os.path.join(self.root, "zdarzenia.jsonl")
        env = mock.patch.dict(os.environ, {"ZDARZENIA_PLIK": self.ledger})
        env.start()
        self.addCleanup(env.stop)

    def test_verify_adds_event_and_ledger(self):
        import datetime as dt
        now = dt.datetime(2026, 11, 21, 10, 0, tzinfo=dt.timezone.utc)
        ok, _, _ = claims.verify(self.card, root=self.root, repo=REPO, now=now)
        self.assertTrue(ok)
        text = self.read(self.card)
        self.assertIn("verified: [{by: claude-code/homelab, at: 2026-11-21T10:00:00Z}]", text)
        fm, err = check_okf.parse_card(text)
        self.assertIsNone(err)
        self.assertEqual(fm["verified"][0]["by"], "claude-code/homelab")
        with open(self.ledger) as f:
            ev = json.loads(f.readline())
        self.assertEqual(ev["type"], "factory.okf_card.verified")
        self.assertEqual(ev["data"]["card"], self.card)
        self.assertEqual(ev["data"]["claims"], 1)
        # a second verify appends to the same flow list
        claims.verify(self.card, by="human:pawel", root=self.root, repo=REPO, now=now)
        self.assertIn(", {by: human:pawel, at: 2026-11-21T10:00:00Z}]", self.read(self.card))

    def test_verify_refuses_when_not_ok(self):
        self.write("x.py", CODE.replace("c = 3", "c = 30"))
        before = self.read(self.card)
        ok, _, _ = claims.verify(self.card, root=self.root, repo=REPO)
        self.assertFalse(ok)
        self.assertEqual(self.read(self.card), before)
        self.assertFalse(os.path.exists(self.ledger))

    def test_ledger_error_only_warns(self):
        err = io.StringIO()
        with mock.patch.object(claims, "ZDARZENIE", os.path.join(self.root, "nope")), \
                contextlib.redirect_stderr(err):
            ok, _, _ = claims.verify(self.card, root=self.root, repo=REPO)
        self.assertTrue(ok)
        self.assertIn("WARN ledger", err.getvalue())
        self.assertIn("verified:", self.read(self.card))


class TestCheckOkf(Base):
    def setUp(self):
        super().setUp()
        self.cards = {"t": (None, 0, None)}
        self.write("x.py", CODE.replace("c = 3", "c = 30"))

    def test_untouched_only_warns(self):
        errors, warnings = check_okf.claim_check(self.cards, [], self.root, REPO)
        self.assertEqual(errors, [])
        self.assertTrue(any("c-bc changed" in w for w in warnings), warnings)

    def test_touched_evidence_or_card_fails(self):
        for changed in (["x.py"], [self.card]):
            errors, warnings = check_okf.claim_check(self.cards, changed, self.root, REPO)
            self.assertTrue(any("c-bc changed" in e for e in errors), (changed, errors))
            self.assertEqual(warnings, [])

    def test_structure_error_always_fails(self):
        self.write(self.card, (CARD % (REPO, sha("b = 2", "c = 3"))).replace("[^c-bc]", ""))
        errors, _ = check_okf.claim_check(self.cards, [], self.root, REPO)
        self.assertTrue(errors)

    def test_platform_memory_cards_are_cards(self):
        # HOM-1026: the owner's policies and decisions that apply live under .ai/platform/
        for sub in ("decisions", "policies"):
            os.makedirs(os.path.join(self.root, ".ai", "platform", sub))
            self.write(f".ai/platform/{sub}/x.md", "# x\n")
            self.write(f".ai/platform/{sub}/index.md", "# i\n")
            self.assertEqual(claims.card_path(f"platform/{sub}/x"), f".ai/platform/{sub}/x.md")
        self.assertEqual([p.replace(os.sep, "/") for p in claims.all_cards(self.root)],
                         [self.card, ".ai/platform/decisions/x.md", ".ai/platform/policies/x.md"])

    def test_repo_url_normalised(self):
        with mock.patch.object(claims, "git", return_value="git@github.com:o/homelab.git"), \
                mock.patch.dict(os.environ, {"OKF_REPO_URL": ""}):
            self.assertEqual(claims.repo_url(), REPO)
        with mock.patch.object(claims, "git", return_value="https://x-access-token:t@github.com/o/homelab"), \
                mock.patch.dict(os.environ, {"OKF_REPO_URL": ""}):
            self.assertEqual(claims.repo_url(), REPO)


if __name__ == "__main__":
    unittest.main()
