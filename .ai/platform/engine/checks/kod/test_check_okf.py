#!/usr/bin/env python3
"""Tests for check_okf.py (HOM-185, OKF v0.3: HOM-450)."""
import datetime as dt
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_okf as c  # noqa: E402
sys.path.insert(0, c.OKF_PATH)
import indeks  # noqa: E402

CARD = """---
type: Module
description: Test card.
code_refs: [deploy/foo/**, docs/foo.md]
docs: [docs/foo.md]
generated: {by: claude-code/homelab, at: 2026-11-13T00:00:00Z}
stale_after: "2027-02-11"
---
# Foo
"""
NOW = dt.datetime(2026, 11, 13, tzinfo=dt.timezone.utc)


def cards(text=CARD, cid="foo"):
    fm, err = c.parse_card(text)
    return {cid: (fm, len(text.rstrip("\n").split("\n")), err)}


class Parse(unittest.TestCase):
    def test_flat_frontmatter(self):
        fm, err = c.parse_card(CARD)
        self.assertIsNone(err)
        self.assertEqual(fm["type"], "Module")
        self.assertEqual(fm["code_refs"], ["deploy/foo/**", "docs/foo.md"])

    def test_no_frontmatter(self):
        self.assertIsNotNone(c.parse_card("# Foo\n")[1])

    def test_instant(self):
        self.assertEqual(c.parse_instant("2027-02-11T00:00:00Z").year, 2027)
        self.assertIsNone(c.parse_instant("soon"))


class Validate(unittest.TestCase):
    tracked = ["deploy/foo/a.py", "docs/foo.md"]

    def test_valid(self):
        self.assertEqual(c.validate(cards(), ["foo"], self.tracked), [])

    def test_missing_type(self):
        errs = c.validate(cards(CARD.replace("type: Module\n", "")), ["foo"], self.tracked)
        self.assertTrue(any("type" in e for e in errs))

    def test_v02_updated_fails(self):
        errs = c.validate(cards(CARD.replace("generated:", "updated: 2026-11-13\ngenerated:")), ["foo"], self.tracked)
        self.assertTrue(any("'updated' is OKF v0.2" in e for e in errs), errs)

    def test_stale_after_date_form(self):
        """HOM-508: stale_after is a date (OKF v0.3 §5; okf validate warns on a date-time)."""
        errs = c.validate(cards(CARD.replace('"2027-02-11"', "2027-02-11T00:00:00Z")), ["foo"], self.tracked)
        self.assertTrue(any('stale_after must be a date "YYYY-MM-DD"' in e for e in errs), errs)
        self.assertEqual(c.validate(cards(CARD.replace('"2027-02-11"', "2027-02-11")), ["foo"], self.tracked), [])

    def test_generated_needs_instant_and_actor(self):
        bad = CARD.replace("claude-code/homelab, at: 2026-11-13T00:00:00Z", "claude, at: 2026-11-13")
        errs = c.validate(cards(bad), ["foo"], self.tracked)
        self.assertTrue(any("generated.by must be an actor" in e for e in errs), errs)
        self.assertTrue(any("generated.at must be" in e for e in errs), errs)
        errs = c.validate(cards(CARD.replace(", at: 2026-11-13T00:00:00Z", "")), ["foo"], self.tracked)
        self.assertTrue(any("generated.at" in e for e in errs), errs)

    def test_verified_and_status(self):
        ok = CARD.replace("stale_after", "verified:\n  - {by: \"human:pawel\", at: 2026-11-14T10:00:00Z}\nstale_after")
        self.assertEqual(c.validate(cards(ok), ["foo"], self.tracked), [])
        errs = c.validate(cards(CARD.replace("stale_after", "verified: {by: human:pawel}\nstale_after")), ["foo"], self.tracked)
        self.assertTrue(any("verified[0] needs by and at" in e for e in errs), errs)
        errs = c.validate(cards(CARD.replace("stale_after", "status: old\nstale_after")), ["foo"], self.tracked)
        self.assertTrue(any("status must be one of" in e for e in errs), errs)

    def test_too_long(self):
        errs = c.validate(cards(CARD + "x\n" * 60), ["foo"], self.tracked)
        self.assertTrue(any("limit 60" in e for e in errs))

    def test_not_in_index_and_dead_link(self):
        errs = c.validate(cards(), ["bar"], self.tracked)
        self.assertTrue(any("not listed" in e for e in errs))
        self.assertTrue(any("missing card .ai/okf/bar.md" in e for e in errs))

    def test_ref_matches_nothing(self):
        errs = c.validate(cards(), ["foo"], ["docs/foo.md"])
        self.assertTrue(any("deploy/foo/**" in e for e in errs))


class Drift(unittest.TestCase):
    def test_code_change_without_card_fails(self):
        errs, touched = c.drift(["deploy/foo/a.py"], cards(), set())
        self.assertEqual(len(errs), 1)
        self.assertIn("OKF-unchanged: foo", errs[0])
        self.assertEqual(touched, {"foo"})

    def test_code_change_with_card_passes(self):
        errs, _ = c.drift(["deploy/foo/a.py", ".ai/okf/foo.md"], cards(), set())
        self.assertEqual(errs, [])

    def test_waiver(self):
        self.assertEqual(c.drift(["deploy/foo/a.py"], cards(), {"foo"})[0], [])
        self.assertEqual(c.drift(["deploy/foo/a.py"], cards(), {"all"})[0], [])

    def test_unrelated_change(self):
        errs, touched = c.drift(["deploy/bar/a.py"], cards(), set())
        self.assertEqual((errs, touched), ([], set()))


class DateBump(unittest.TestCase):
    """HOM-732 A1: a card changed against the merge base must carry a newer generated.at."""
    PATH = ".ai/okf/foo.md"

    # Default clock: the check runs a day after CARD's 2026-11-13T00:00:00Z, base committed then.
    def run_bump(self, head, base, path=PATH, now=NOW + dt.timedelta(days=1), base_time=NOW):
        cs = cards(head)
        return c.date_bump([path], cs, lambda p: base if p == path else None, lambda p: head,
                           now, base_time)

    def at(self, text, stamp):
        return text.replace("2026-11-13T00:00:00Z", stamp)

    def test_future_date_fails(self):
        """HOM-1608 A1: a changed generated.at later than now (UTC) by more than the tolerance."""
        head = self.at(CARD.replace("# Foo", "# Foo\nNew fact."), "2026-11-13T01:00:00Z")
        out = self.run_bump(head, CARD, now=dt.datetime(2026, 11, 13, 0, 30, tzinfo=dt.timezone.utc))
        self.assertEqual(len(out), 1)
        self.assertIn("future", out[0])
        self.assertIn("date -u", out[0])

    def test_future_date_within_tolerance_passes(self):
        head = self.at(CARD.replace("# Foo", "# Foo\nNew fact."), "2026-11-13T00:33:00Z")
        out = self.run_bump(head, CARD, now=dt.datetime(2026, 11, 13, 0, 30, tzinfo=dt.timezone.utc))
        self.assertEqual(out, [])

    def test_new_card_with_future_date_fails(self):
        out = self.run_bump(self.at(CARD, "2026-11-14T00:00:00Z"), None, now=NOW)
        self.assertEqual(len(out), 1)
        self.assertIn("future", out[0])

    def test_future_base_accepts_current_time(self):
        """HOM-1608 A2: the base holds a future generated.at (later than its own commit); a change
        with the current UTC time passes, also when checked again after that future time."""
        base = self.at(CARD, "2026-11-13T21:00:00Z")
        head = self.at(CARD.replace("# Foo", "# Foo\nNew fact."), "2026-11-13T16:50:00Z")
        committed = dt.datetime(2026, 11, 13, 16, 20, tzinfo=dt.timezone.utc)
        for now in (dt.datetime(2026, 11, 13, 16, 51, tzinfo=dt.timezone.utc),
                    dt.datetime(2026, 11, 14, 9, 0, tzinfo=dt.timezone.utc)):
            self.assertEqual(self.run_bump(head, base, now=now, base_time=committed), [], now)

    def test_future_base_still_rejects_future_head(self):
        base = self.at(CARD, "2026-11-13T21:00:00Z")
        head = self.at(CARD.replace("# Foo", "# Foo\nNew fact."), "2026-11-13T21:00:01Z")
        out = self.run_bump(head, base, now=dt.datetime(2026, 11, 13, 16, 51, tzinfo=dt.timezone.utc),
                            base_time=dt.datetime(2026, 11, 13, 16, 20, tzinfo=dt.timezone.utc))
        self.assertEqual(len(out), 1)
        self.assertIn("future", out[0])

    def test_changed_card_without_new_date_fails(self):
        head = CARD.replace("# Foo", "# Foo\nNew fact.")
        out = self.run_bump(head, CARD)
        self.assertEqual(len(out), 1)
        self.assertIn(".ai/okf/foo.md", out[0])
        self.assertIn("generated.at", out[0])

    def test_changed_card_with_older_or_same_date_fails(self):
        head = CARD.replace("# Foo", "# Foo\nNew fact.").replace("2026-11-13T00", "2026-11-12T00")
        self.assertEqual(len(self.run_bump(head, CARD)), 1)

    def test_changed_card_with_newer_date_passes(self):
        head = CARD.replace("# Foo", "# Foo\nNew fact.").replace("2026-11-13T00", "2026-11-14T00")
        self.assertEqual(self.run_bump(head, CARD), [])

    def test_only_verified_changed_passes(self):
        head = CARD.replace("stale_after:", "verified: [{by: owner:pawel, at: 2026-11-20T00:00:00Z}]\nstale_after:")
        self.assertEqual(self.run_bump(head, CARD), [])

    def test_new_card_passes(self):
        self.assertEqual(self.run_bump(CARD, None), [])

    def test_unchanged_text_and_non_card_pass(self):
        self.assertEqual(self.run_bump(CARD, CARD), [])
        self.assertEqual(c.date_bump(["deploy/foo/x.sh"], cards(), lambda p: "x", lambda p: "y", NOW, NOW), [])

    def test_renovate_changes_nothing(self):
        with mock.patch.dict(os.environ, {"PR_AUTHOR": "renovate[bot]"}):
            self.assertEqual(c.pr_changed([self.PATH]), [])
        with mock.patch.dict(os.environ, {"PR_AUTHOR": "someone"}):
            self.assertEqual(c.pr_changed([self.PATH]), [self.PATH])

    def test_service_card(self):
        path = ".ai/platform/services/foo/agent/card.md"
        head = CARD.replace("# Foo", "# Foo\nX")
        cs = {"platform/services/foo/agent": cards(head)["foo"]}
        out = c.date_bump([path], cs, lambda p: CARD, lambda p: head, NOW + dt.timedelta(days=1), NOW)
        self.assertEqual(len(out), 1)
        self.assertIn(path, out[0])


class Staleness(unittest.TestCase):
    def test_fresh(self):
        self.assertEqual(c.staleness(cards(), {"foo"}, NOW), ([], []))

    def test_warn_within_14_days(self):
        errs, warns = c.staleness(cards(), set(), dt.datetime(2027, 2, 1, tzinfo=dt.timezone.utc))
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 1)

    def test_past_fails_only_when_touched(self):
        later = dt.datetime(2027, 3, 1, tzinfo=dt.timezone.utc)
        self.assertEqual(len(c.staleness(cards(), {"foo"}, later)[0]), 1)
        errs, warns = c.staleness(cards(), set(), later)
        self.assertEqual((len(errs), len(warns)), (0, 1))


MOVED = """---
type: Module
description: Moved.
status: deprecated
superseded_by: ../modules/foo/card.md
generated: {by: claude-code/homelab, at: 2026-11-19T00:00:00Z}
---
# Moved
"""
SERVICE_CARD = CARD
OLD_ROOT = ".ai/" + "ce" + "zar/services"  # HOM-1457: removed; split so the A1 grep stays empty


class ServiceFolders(unittest.TestCase):
    """HOM-380, HOM-1457: narrow agents in .ai/platform/services/<s>/agent/ and .ai/modules/<s>/;
    the old service folders are gone and nothing reads them."""

    def test_ids_and_paths(self):
        self.assertEqual(c.card_file("platform/services/foo/agent"), ".ai/platform/services/foo/agent/card.md")
        self.assertEqual(c.card_id(".ai/platform/services/foo/agent/card.md"), "platform/services/foo/agent")
        self.assertEqual(c.card_id(".ai/okf/foo.md"), "foo")
        self.assertIsNone(c.card_id(".ai/platform/services/foo/agent/generated.md"))
        self.assertIsNone(c.card_id(OLD_ROOT + "/foo/card.md"))  # HOM-1457: no longer a card

    def test_drift_counts_service_card(self):
        svc = cards(SERVICE_CARD, "platform/services/foo/agent")
        self.assertEqual(c.drift(["deploy/foo/a.py", ".ai/platform/services/foo/agent/card.md"], svc, set())[0], [])
        errs, _ = c.drift(["deploy/foo/a.py"], svc, set())
        self.assertIn(".ai/platform/services/foo/agent/card.md not updated", errs[0])

    def test_moved_card(self):
        tracked = ["deploy/foo/a.py", "docs/foo.md", ".ai/modules/foo/card.md"]
        self.assertEqual(c.validate(cards(MOVED, "old"), ["old"], tracked), [])
        errs = c.validate(cards(MOVED, "old"), ["old"], tracked[:2])
        self.assertTrue(any("superseded_by resolves to no file" in e for e in errs), errs)
        errs = c.validate(cards(MOVED.replace("status: deprecated\n", ""), "old"), ["old"], tracked)
        self.assertTrue(any("superseded_by needs status: deprecated" in e for e in errs), errs)
        self.assertEqual(c.staleness(cards(MOVED, "old"), {"old"}, NOW), ([], []))
        self.assertEqual(c.drift(["deploy/foo/a.py"], cards(MOVED, "old"), set())[0], [])

    def make(self, files):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as f:  # HOM-1121: no CRLF on Windows
                f.write(text)
        return root

    def folder(self, **over):
        base = ".ai/platform/services/foo/agent/"
        files = {base + "card.md": SERVICE_CARD, base + "generated.md": "x\n",
                 base + "invariants.yaml": "service: foo\ninvariants: []\n",
                 base + "events.yaml": "service: foo\nemits: []\n", base + "agent.yaml": "service: foo\nkind: service\n",
                 ".ai/domains/things/domena.yaml": "domain: things\nservices: [foo]\n", ".ai/okf/x.md": CARD}
        files.update({base + k.replace("_", "."): v for k, v in over.items()})
        return {k: v for k, v in files.items() if v is not None}

    def test_valid_folder(self):
        root = self.make(self.folder())
        self.assertEqual(c.validate_services(root), [])
        self.assertIn("platform/services/foo/agent", c.load_cards(root))

    def test_unit_agent(self):
        # HOM-1794 A2: an engine or compute unit keeps its card in <unit>/ and its YAML in agent/
        files = {k: v for k, v in self.folder().items() if not k.startswith(".ai/platform/services/")}
        files[".ai/domains/things/domena.yaml"] = "domain: things\nservices: [bramka, docker]\n"
        for unit in (".ai/platform/engine/bramka/", ".ai/infra/compute/docker/"):
            s = unit.rstrip("/").rsplit("/", 1)[1]
            files.update({unit + "card.md": SERVICE_CARD, unit + "agent/agent.yaml": f"service: {s}\nkind: host\n",
                          unit + "agent/events.yaml": f"service: {s}\nemits: []\n",
                          unit + "agent/invariants.yaml": f"service: {s}\ninvariants: []\n"})
        self.assertEqual(c.validate_services(self.make(files)), [])
        files[".ai/infra/compute/bramka/agent/agent.yaml"] = "service: bramka\nkind: host\n"  # one name, two roots
        errs = c.validate_services(self.make(files))
        self.assertTrue(any("bramka" in e and "two" in e for e in errs), errs)

    def test_module_agent(self):
        # HOM-1457: a module agent keeps its card in .ai/modules/<s>/ and its YAML in agent/
        files = {k: v for k, v in self.folder().items() if not k.startswith(".ai/platform/")}
        base = ".ai/modules/foo/"
        files.update({base + "card.md": SERVICE_CARD, base + "agent/agent.yaml": "service: foo\nkind: service\n",
                      base + "agent/events.yaml": "service: foo\nemits: []\n",
                      base + "agent/invariants.yaml": "service: foo\ninvariants: []\n"})
        self.assertEqual(c.validate_services(self.make(files)), [])
        del files[base + "card.md"]
        files[base + "agent/invariants.yaml"] = "service: bar\n"
        errs = c.validate_services(self.make(files))
        self.assertTrue(any(".ai/modules/foo/card.md missing" in e for e in errs), errs)
        self.assertTrue(any("agent/invariants.yaml: needs top-level 'service: foo'" in e for e in errs), errs)

    def test_old_service_folder_is_ignored(self):
        # HOM-1457 A1: a leftover old service folder neither satisfies a domain nor loads as a card
        files = {k: v for k, v in self.folder().items() if not k.startswith(".ai/platform/")}
        files[OLD_ROOT + "/foo/card.md"] = SERVICE_CARD
        root = self.make(files)
        errs = c.validate_services(root)
        self.assertTrue(any("service foo has no agent folder" in e for e in errs), errs)
        self.assertEqual([k for k in c.load_cards(root) if "foo" in k], [])

    def test_missing_file_and_wrong_service(self):
        errs = c.validate_services(self.make(self.folder(agent_yaml=None, events_yaml="service: bar\n")))
        self.assertTrue(any("agent.yaml missing" in e for e in errs), errs)
        self.assertTrue(any("events.yaml: needs top-level 'service: foo'" in e for e in errs), errs)

    def test_agent_kind(self):
        for bad in ("service: foo\n", "service: foo\nkind: domain\n"):
            errs = c.validate_services(self.make(self.folder(agent_yaml=bad)))
            self.assertTrue(any("agent.yaml: needs top-level 'kind:'" in e for e in errs), errs)
        for kind in c.AGENT_KINDS:
            self.assertEqual(c.validate_services(self.make(self.folder(agent_yaml=f"service: foo\nkind: {kind}\n"))), [])

    def test_agent_byte_budget(self):
        # HOM-517: card.md + generated.md together; at the limit passes, one byte over fails
        room = c.AGENT_MAX_BYTES - len(SERVICE_CARD.encode())
        self.assertEqual(c.validate_services(self.make(self.folder(generated_md="x" * room))), [])
        errs = c.validate_services(self.make(self.folder(generated_md="x" * (room + 1))))
        self.assertTrue(any("card.md + generated.md" in e and "limit" in e for e in errs), errs)

    def test_domain_must_list_service(self):
        files = self.folder()
        files[".ai/domains/things/domena.yaml"] = "domain: things\nservices: [bar]\n"
        errs = c.validate_services(self.make(files))
        self.assertTrue(any("bar has no agent folder" in e for e in errs), errs)

    def test_index_links_service_cards(self):
        root = self.make({".ai/okf/index.md": "* [a](a.md)\n* [foo](../platform/services/foo/agent/card.md)\n"
                                             f"* [old](../{OLD_ROOT[4:]}/old/card.md)\n"})
        self.assertEqual(c.index_links(root), ["a", "platform/services/foo/agent"])


class Bundle(ServiceFolders):
    """OKF v0.3 bundle rules (HOM-450)."""

    def test_resolve(self):
        self.assertEqual(c.resolve(".ai/okf/a.md", "b.md"), ".ai/okf/b.md")
        self.assertEqual(c.resolve(".ai/okf/a.md", "../modules/foo/card.md#x"), ".ai/modules/foo/card.md")
        self.assertEqual(c.resolve(".ai/okf/a.md", "/okf/b.md"), ".ai/okf/b.md")

    def files(self):
        f = self.folder()
        f[".ai/index.md"] = '---\nokf_version: "0.3"\n---\n* [Cards](okf/index.md)\n'
        f[".ai/okf/index.md"] = "* [x](x.md) - x\n"
        return f

    def test_valid_bundle(self):
        self.assertEqual(c.validate_bundle([], self.make(self.files())), [])

    def test_root_version_and_sub_index(self):
        f = self.files()
        f[".ai/index.md"] = "* [Cards](okf/index.md)\n"
        f[".ai/okf/index.md"] = "---\ntype: Index\n---\n* [x](x.md)\n"
        f[".ai/okf/log.md"] = "## yesterday\n"
        errs = c.validate_bundle([], self.make(f))
        self.assertTrue(any("okf_version" in e for e in errs), errs)
        self.assertTrue(any("index.md below the bundle root has no frontmatter" in e for e in errs), errs)
        self.assertTrue(any("log heading" in e for e in errs), errs)

    def test_broken_body_link(self):
        f = self.files()
        f[".ai/okf/x.md"] = CARD + "See [y](y.md), [web](https://e.x/a.md), `[c](c.md)`.\n"
        errs = c.validate_bundle([], self.make(f))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("y.md -> .ai/okf/y.md", errs[0])

    def test_anchor_without_card_ancestor_fails(self):
        # HOM-892 A2: validate_bundle reads the new roots; @/ needs an ancestor with card.md
        f = self.files()
        f[".ai/modules/m/notes.md"] = "See [d](@/deploy/DEPLOY.md).\n"
        errs = c.validate_bundle([], self.make(f))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn(".ai/modules/m/notes.md:1:", errs[0])
        f[".ai/modules/m/card.md"] = CARD
        f[".ai/modules/m/deploy/DEPLOY.md"] = "# Deploy\n"
        self.assertEqual(c.validate_bundle([], self.make(f)), [])

    def test_okf_id_link(self):
        # HOM-892 A3: okf:platform/secrets fails without the card, passes with it
        f = self.files()
        f[".ai/okf/x.md"] = CARD + "See [s](okf:platform/secrets).\n"
        errs = c.validate_bundle([], self.make(f))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("okf:platform/secrets", errs[0])
        f[".ai/platform/secrets.md"] = "# Secrets\n"
        self.assertEqual(c.validate_bundle([], self.make(f)), [])

    def test_refs_in_frontmatter(self):
        # HOM-892: code_refs, docs and superseded_by may use @/ and okf:
        base = ".ai/platform/services/foo/agent/"
        root = self.make({base + "card.md": CARD, base + "deploy/DEPLOY.md": "x\n", ".ai/platform/secrets.md": "x\n"})
        tracked = [base + "deploy/DEPLOY.md"]
        card = CARD.replace("code_refs: [deploy/foo/**, docs/foo.md]", "code_refs: [\"@/deploy/**\"]")
        card = card.replace("docs: [docs/foo.md]", "docs: [\"okf:platform/secrets\", \"@/deploy/DEPLOY.md\"]")
        cid = "platform/services/foo/agent"
        self.assertEqual(c.validate(cards(card, cid), [cid], tracked, root), [])
        bad = card.replace("okf:platform/secrets", "okf:platform/nope").replace("@/deploy/**", "@/nope/**")
        errs = c.validate(cards(bad, cid), [cid], tracked, root)
        self.assertTrue(any("okf:platform/nope" in e for e in errs), errs)
        self.assertTrue(any("@/nope/**" in e for e in errs), errs)


DECISION = """---
type: Decision
description: Test decision.
generated: {by: claude-code/homelab, at: 2026-11-20T00:00:00Z}
sources:
  - {id: es, resource: "https://github.com/o/homelab/blob/main/docs/foo.md"}
  - {id: fmt, resource: /okf-format.md}
  - {id: HOM-1, resource: "https://linear.app/x/issue/HOM-1"}
---
# Decision
"""


class Memory(ServiceFolders):
    """Agent memory sub-bundles decisions/ and policies/ (HOM-452)."""
    tracked = ["docs/foo.md", ".ai/okf-format.md"]

    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"OKF_REPO_URL": "https://github.com/o/homelab"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_ids_and_paths(self):
        self.assertEqual(c.card_id(".ai/okf/decisions/foo.md"), "decisions/foo")
        self.assertEqual(c.card_file("policies/foo"), ".ai/okf/policies/foo.md")
        self.assertIsNone(c.card_id(".ai/okf/decisions/index.md"))
        self.assertIsNone(c.card_id(".ai/okf/other/foo.md"))

    def test_valid_decision(self):
        self.assertEqual(c.validate(cards(DECISION, "decisions/foo"), ["decisions/foo"], self.tracked), [])

    def test_type_and_sources(self):
        errs = c.validate(cards(DECISION, "policies/foo"), ["policies/foo"], self.tracked)
        self.assertTrue(any("has type: Policy" in e for e in errs), errs)
        errs = c.validate(cards(DECISION, "decisions/foo"), ["decisions/foo"], [])
        self.assertTrue(any("no tracked file of this repo: https://github.com/o/homelab/blob/main/docs/foo.md"
                            in e for e in errs), errs)
        bad = DECISION.replace('  - {id: es, resource: "https://github.com/o/homelab/blob/main/docs/foo.md"}\n',
                               "  - {id: es}\n")
        errs = c.validate(cards(bad, "decisions/foo"), ["decisions/foo"], self.tracked)
        self.assertTrue(any("sources[0] needs id and resource" in e for e in errs), errs)
        no_src = DECISION.split("sources:")[0] + "---\n# D\n"
        errs = c.validate(cards(no_src, "decisions/foo"), ["decisions/foo"], self.tracked)
        self.assertTrue(any("missing frontmatter keys: sources" in e for e in errs), errs)

    def test_sources_resolve_as_okf_v03(self):
        """HOM-508: a v0.2 path from the repo root resolves from the card's directory in v0.3."""
        v02 = DECISION.replace('"https://github.com/o/homelab/blob/main/docs/foo.md"', "docs/foo.md")
        errs = c.validate(cards(v02, "decisions/foo"), ["decisions/foo"], self.tracked)
        self.assertTrue(any("resource docs/foo.md resolves outside the bundle .ai/" in e for e in errs), errs)
        gone = DECISION.replace("/okf-format.md}", "/gone-hom-508.md}")
        errs = c.validate(cards(gone, "decisions/foo"), ["decisions/foo"], self.tracked)
        self.assertTrue(any("no tracked file: /gone-hom-508.md -> .ai/gone-hom-508.md" in e for e in errs), errs)
        rel = DECISION.replace("/okf-format.md}", "../../okf-format.md}")
        self.assertEqual(c.validate(cards(rel, "decisions/foo"), ["decisions/foo"], self.tracked), [])
        other = DECISION.replace("github.com/o/homelab/blob/main/docs/foo.md", "example.com/docs/gone.md")
        self.assertEqual(c.validate(cards(other, "decisions/foo"), ["decisions/foo"], self.tracked), [])

    def test_listed_in_folder_index(self):
        errs = c.validate(cards(DECISION, "decisions/foo"), [], self.tracked)
        self.assertTrue(any("not listed in .ai/okf/decisions/index.md" in e for e in errs), errs)
        root = self.make({".ai/okf/index.md": "* [d](decisions/index.md)\n",
                          ".ai/okf/decisions/index.md": "* [foo](foo.md) - x\n",
                          ".ai/okf/decisions/foo.md": DECISION})
        self.assertEqual(c.index_links(root), ["decisions/foo"])
        self.assertIn("decisions/foo", c.load_cards(root))
        self.assertNotIn("decisions/index", c.load_cards(root))

    def test_platform_ids_and_paths(self):
        # HOM-1013 A1: flat memory folders under .ai/platform/, ids as in okf:platform/policies/<x>
        for sub in ("policies", "decisions"):
            cid, path = f"platform/{sub}/foo", f".ai/platform/{sub}/foo.md"
            self.assertEqual((c.card_id(path), c.card_file(cid)), (cid, path))
            self.assertIsNone(c.card_id(f".ai/platform/{sub}/index.md"))
            self.assertIsNone(c.card_id(f".ai/platform/{sub}/log.md"))
            self.assertIsNone(c.card_id(f".ai/platform/{sub}/foo/card.md"))
        self.assertIsNone(c.card_id(".ai/platform/other/foo.md"))
        self.assertIsNone(c.card_id(".ai/modules/policies/foo.md"))

    def test_platform_same_requirements(self):
        # HOM-1013 A1: Policy and Decision cards under .ai/platform/ are held to the .ai/okf rules
        for sub, kind in (("decisions", "Decision"), ("policies", "Policy")):
            cid = f"platform/{sub}/foo"
            text = DECISION.replace("type: Decision", f"type: {kind}")
            self.assertEqual(c.validate(cards(text, cid), [cid], self.tracked), [])
            errs = c.validate(cards(text.replace(f"type: {kind}", "type: Guide"), cid), [cid], self.tracked)
            self.assertTrue(any(f"has type: {kind}" in e for e in errs), errs)
            no_src = text.split("sources:")[0] + "---\n# D\n"
            errs = c.validate(cards(no_src, cid), [cid], self.tracked)
            self.assertTrue(any("missing frontmatter keys: sources" in e for e in errs), errs)
            errs = c.validate(cards(text, cid), [], self.tracked)
            self.assertTrue(any(f"not listed in .ai/platform/{sub}/index.md" in e for e in errs), errs)
            errs = c.validate_domains(cards(text, cid), self.make({}))
            self.assertTrue(any("needs 'domain: <name>'" in e for e in errs), errs)
            self.assertEqual(c.validate_domains(
                cards(text.replace("generated:", "domain: cross-cutting\ngenerated:"), cid), self.make({})), [])

    def test_platform_loaded_with_folder_index(self):
        # HOM-1013 A1: next to the old card (distinct ids), listed in the folder index, linkable
        policy = DECISION.replace("type: Decision", "type: Policy")
        root = self.make({".ai/okf/index.md": "# i\n", ".ai/okf/policies/index.md": "* [foo](foo.md) - x\n",
                          ".ai/okf/policies/foo.md": policy,
                          ".ai/platform/policies/index.md": "* [foo](foo.md) - x\n",
                          ".ai/platform/policies/foo.md": policy,
                          ".ai/platform/card.md": CARD + "[p](okf:platform/policies/foo)\n"})
        cs = c.load_cards(root)
        self.assertEqual(sorted(cs), ["platform", "platform/policies/foo", "policies/foo"])
        self.assertIsNone(cs["platform/policies/foo"][2])
        self.assertEqual(sorted(c.index_links(root)), ["platform/policies/foo", "policies/foo"])
        self.assertEqual(c.inbound_links(cs, root)["platform/policies/foo"], {"platform"})
        self.assertEqual(c.validate_tiers(root), [])

    def test_platform_memory_folders_are_flat(self):
        # HOM-1013: a folder card there would be skipped silently, so it fails
        root = self.make({".ai/platform/decisions/foo/card.md": CARD})
        errs = c.validate_tiers(root)
        self.assertTrue(any(e.startswith(".ai/platform/decisions/foo/card.md:") and "flat" in e
                            for e in errs), errs)

    def test_bundle_checks_memory_links(self):
        f = {".ai/index.md": '---\nokf_version: "0.3"\n---\n', ".ai/okf/x.md": CARD,
             ".ai/okf/decisions/index.md": "---\ntype: Index\n---\n",
             ".ai/okf/decisions/foo.md": DECISION + "See [gone](../gone.md).\n"}
        errs = c.validate_bundle([], self.make(f))
        self.assertTrue(any("decisions/index.md: index.md below" in e for e in errs), errs)
        self.assertTrue(any("gone.md -> .ai/okf/gone.md" in e for e in errs), errs)


class Scorecard(unittest.TestCase):
    """Advisory okf-agent-memory scorecard (HOM-452): summary lines only, never an error."""

    def fake(self, body):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        path = os.path.join(d, "okf")
        with open(path, "w") as f:
            f.write("#!/bin/sh\n" + body)
        os.chmod(path, 0o755)
        return path

    def test_summary_lines(self):
        out = self.fake("echo 'warn  x.md: orphan'\necho 'OKF v0.3 check: 3 concept(s)'\n"
                        "echo 'Quality Scorecard: Grade C (Score: 70/100)'\necho '  - 1 broken link(s)'\nexit 1\n")
        lines = c.scorecard(out)
        self.assertEqual(len(lines), 4, lines)  # HOM-508: validator warn lines are shown too
        self.assertIn("warn  x.md: orphan", lines[0])
        self.assertTrue(all(ln.startswith("okf scorecard (advisory): ") for ln in lines))

    def test_missing_or_off(self):
        self.assertEqual(c.scorecard("/nonexistent/okf"), [])
        os.environ["OKF_SCORECARD"] = "0"
        self.addCleanup(os.environ.pop, "OKF_SCORECARD", None)
        self.assertEqual(c.scorecard(self.fake("echo 'OKF v0.2'\n")), [])


class Domains(ServiceFolders):
    """Domain sections, orphans and trust tiers (HOM-451)."""

    def card(self, dom, body=""):
        return CARD.replace("description: Test card.\n", f"description: Test card.\ndomain: {dom}\n") + body

    def files(self):
        return {".ai/domains/things/domena.yaml": "domain: things\nservices: []\n",
                ".ai/domains/sub/domena.yaml": "domain: sub\nparent: things\nservices: []\n",
                ".ai/okf/a.md": self.card("things", "See [b](b.md).\n"),
                ".ai/okf/b.md": self.card("sub", "See [a](a.md).\n"),
                ".ai/okf/q.md": self.card("cross-cutting", "[a](a.md) [b](b.md) [c](c.md)\n"),
                ".ai/okf/c.md": self.card("things"),
                ".ai/okf/index.md": "## Cross-cutting\n\n* [q](q.md)\n\n## Things (`things`)\n\n"
                                    "* [a](a.md)\n* [b](b.md)\n* [c](c.md)\n"}

    def test_sections_follow_parent(self):
        root = self.make(self.files())
        self.assertEqual(c.domain_sections(root)["sub"], "things")
        self.assertEqual(c.index_sections(root), {"q": "cross-cutting", "a": "things", "b": "things", "c": "things"})
        self.assertEqual(c.validate_domains(c.load_cards(root), root), [])

    def test_wrong_section_and_missing_domain(self):
        f = self.files()
        f[".ai/okf/index.md"] = "## Cross-cutting\n\n* [a](a.md)\n"
        f[".ai/okf/c.md"] = CARD
        f[".ai/okf/b.md"] = self.card("nowhere")
        root = self.make(f)
        errs = c.validate_domains(c.load_cards(root), root)
        self.assertTrue(any("a.md: listed in index section `cross-cutting`" in e for e in errs), errs)
        self.assertTrue(any("c.md: frontmatter needs 'domain" in e for e in errs), errs)
        self.assertTrue(any("domain nowhere has no" in e for e in errs), errs)

    def test_orphans_ignore_cross_cutting_links(self):
        root = self.make(self.files())
        warns = c.orphans(c.load_cards(root), root)
        self.assertEqual(len(warns), 1, warns)
        self.assertIn(".ai/okf/c.md: orphan", warns[0])

    def test_trust_tiers(self):
        fresh = CARD.replace("stale_after", "verified: [{by: 'human:pawel', at: 2026-11-14T00:00:00Z}]\nstale_after")
        old = CARD.replace("stale_after", "verified: [{by: 'human:pawel', at: 2026-11-01T00:00:00Z}]\nstale_after")
        all_cards = {**cards(fresh, "f"), **cards(old, "o"), **cards(MOVED, "m"), **cards()}
        self.assertEqual(c.trust_tiers(all_cards), {"verified": 1, "unverified": 2, "deprecated": 1})

    def test_guide_without_code_refs(self):
        guide = CARD.replace("type: Module", "type: Guide").replace("[deploy/foo/**, docs/foo.md]", "[]")
        self.assertEqual(c.validate(cards(guide), ["foo"], []), [])
        self.assertTrue(c.validate(cards(guide.replace("Guide", "Module")), ["foo"], []))


MODULE = CARD
WIRING = "domain: d\nmodules: [a, b]\nevents: []\n"


class Tiers(ServiceFolders):
    """HOM-871 (T1b): cards of .ai/{infra,platform,domains,modules} and Invariant 1."""

    def files(self, **extra):
        f = {".ai/okf/index.md": "", ".ai/modules/a/card.md": MODULE, ".ai/modules/b/card.md": MODULE,
             ".ai/domains/d/card.md": CARD, ".ai/domains/d/domena.yaml": "domain: d\nservices: []\n",
             ".ai/domains/d/wiring.yaml": WIRING, ".ai/platform/secrets.md": "# Secrets\n", ".ai/infra/compute/103/card.md": CARD}
        f.update(extra)
        return f

    def test_ids_and_paths(self):
        self.assertEqual(c.card_file("modules/a"), ".ai/modules/a/card.md")
        self.assertEqual(c.card_id(".ai/modules/a/card.md"), "modules/a")
        self.assertEqual(c.card_id(".ai/infra/compute/103/card.md"), "infra/compute/103")
        self.assertIsNone(c.card_id(".ai/modules/a/generated.md"))
        self.assertIsNone(c.card_id(".ai/modules/a/skills/s/card.md"))

    def test_load_and_validate_tier_cards(self):
        # scope 1: the new roots' cards follow the frontmatter and 60-line rules, no okf index entry
        root = self.make(self.files())
        cs = c.load_cards(root)
        self.assertEqual(sorted(cs), ["domains/d", "infra/compute/103", "modules/a", "modules/b"])
        tracked = ["deploy/foo/a.py", "docs/foo.md"]
        self.assertEqual(c.validate(cs, sorted(cs), tracked, root), [])
        self.assertEqual(c.validate_domains(cs, root), [])
        self.assertEqual(c.validate_tiers(root), [])
        cs["modules/a"] = cards(MODULE + "x\n" * 60)["foo"]
        self.assertTrue(any(".ai/modules/a/card.md" in e and "limit 60" in e for e in c.validate(cs, [], tracked, root)))

    def test_tier_card_must_be_listed_in_index(self):
        # HOM-1113: the index is generated, so tier cards lose their exemption and index_links reads their rows
        index = ("* [a](../modules/a/card.md) - a\n* [103](../infra/compute/103/card.md) - 103\n"
                 "* [platform](../platform/card.md) - root\n* [d](../platform/decisions/index.md) - sub-index\n")
        root = self.make(self.files(**{".ai/okf/index.md": index}))
        self.assertEqual(sorted(c.index_links(root)), ["infra/compute/103", "modules/a", "platform"])
        cs = c.load_cards(root)
        errs = c.validate(cs, ["infra/compute/103", "modules/a"], ["deploy/foo/a.py", "docs/foo.md"], root)
        self.assertTrue(any(".ai/modules/b/card.md: not listed in .ai/okf/index.md" in e for e in errs), errs)
        self.assertFalse(any("modules/a/card.md: not listed" in e for e in errs), errs)

    def test_module_code_is_not_a_card(self):
        # HOM-1254 A1: stack code under .ai/modules/<x>/kod/ (D12) is code, not module text or a card
        kod = {".ai/modules/a/kod/README.md": "See okf:modules/b and [x](../../../../docs/nope.md).\n",
               ".ai/modules/a/kod/card.md": "no frontmatter\n"}
        root = self.make(self.files(**kod))
        self.assertFalse([p for p in c.tier_files(root) if "/kod/" in p])
        self.assertEqual(c.validate_tiers(root), [])
        self.assertEqual(sorted(c.load_cards(root)), ["domains/d", "infra/compute/103", "modules/a", "modules/b"])

    def test_empty_roots_pass(self):
        self.assertEqual(c.validate_tiers(self.make({".ai/okf/index.md": ""})), [])

    def test_module_names_other_module_once(self):
        # HOM-871 A1: a/card.md links okf:modules/b -> one error naming both
        root = self.make(self.files(**{".ai/modules/a/card.md": MODULE + "See [b](okf:modules/b), okf:modules/b.\n"}))
        errs = c.validate_tiers(root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("module a names module b", errs[0])

    def test_other_horizontal_forms(self):
        root = self.make(self.files(**{
            ".ai/modules/a/agent/AGENT.md": "See [b](../../b/card.md).\n",
            ".ai/modules/a/skills/s/SKILL.md": "Read .ai/modules/bb/agent/events.yaml and .ai/modules/a/card.md.\n",
            ".ai/modules/ab/card.md": MODULE + "Own: okf:modules/ab, okf:platform/secrets.\n",
            ".ai/domains/d/wiring.yaml": WIRING.replace("[a, b]", "[a, ab, b]")}))
        errs = c.validate_tiers(root)
        self.assertEqual(len(errs), 2, errs)
        self.assertTrue(any("AGENT.md" in e and "module b" in e for e in errs), errs)
        self.assertTrue(any("SKILL.md" in e and "module bb" in e for e in errs), errs)

    def test_module_events_without_consumers(self):
        # HOM-871 A2: a/agent/events.yaml with consumers: [b] -> error
        root = self.make(self.files(**{".ai/modules/a/agent/events.yaml": "consumers: [b]\n"}))
        errs = c.validate_tiers(root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("consumers", errs[0])
        nested = "emits:\n  - name: x.y.done\n    producer: a\n"
        errs = c.validate_tiers(self.make(self.files(**{".ai/modules/a/agent/events.yaml": nested})))
        self.assertTrue(any("producer" in e for e in errs), errs)

    def test_links_to_platform_and_parent_pass(self):
        # HOM-871 A3: links to okf:platform/secrets and the parent domain are allowed
        root = self.make(self.files(**{".ai/modules/a/card.md": MODULE + "[s](okf:platform/secrets) [d](okf:domains/d)\n"}))
        self.assertEqual(c.validate_tiers(root), [])
        self.assertEqual(c.validate_bundle([], root), [".ai/index.md (bundle root) is missing"])

    def test_parent_and_domain_yaml(self):
        # HOM-2008: a module names its domain neither in card.md nor in agent.yaml
        f = self.files(**{".ai/modules/a/card.md": MODULE.replace("type:", "parent: d\ntype:"),
                          ".ai/modules/b/agent/agent.yaml": "service: b\ndomain: d\n",
                          ".ai/domains/e/card.md": CARD.replace("type:", "parent: nope\ntype:")})
        errs = c.validate_tiers(self.make(f))
        self.assertTrue(any("modules/a/card.md" in e and "drop 'parent:'" in e for e in errs), errs)
        self.assertTrue(any("modules/b/agent/agent.yaml" in e and "drop 'domain:'" in e for e in errs), errs)
        self.assertTrue(any("domains/e/card.md" in e and "parent nope" in e for e in errs), errs)
        self.assertTrue(any("domains/e/card.md" in e and ".ai/domains/e/domena.yaml" in e for e in errs), errs)

    def test_domain_without_wiring_fails(self):
        # HOM-2008 A1: every domain has a wiring.yaml with a modules: list, also one without a card
        f = self.files(**{".ai/domains/e/domena.yaml": "domain: e\nservices: []\n"})
        errs = c.validate_tiers(self.make(f))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn(".ai/domains/e/wiring.yaml", errs[0])
        for text in ("domain: e\nevents: []\n", "domain: e\nmodules: a\n", ""):
            f[".ai/domains/e/wiring.yaml"] = text
            errs = c.validate_tiers(self.make(f))
            self.assertEqual(len(errs), 1, errs)
            self.assertIn("modules:", errs[0])
        f[".ai/domains/e/wiring.yaml"] = "domain: e\nmodules: []\nevents: []\n"
        self.assertEqual(c.validate_tiers(self.make(f)), [])

    def test_module_belongs_to_exactly_one_domain(self):
        # HOM-2008 A2: a module in no modules: list, or in two, is an error
        errs = c.validate_tiers(self.make(self.files(**{".ai/domains/d/wiring.yaml": "domain: d\nmodules: [a]\n"})))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("module b is in no", errs[0])
        errs = c.validate_tiers(self.make(self.files(**{
            ".ai/domains/e/domena.yaml": "domain: e\nservices: []\n", ".ai/domains/e/card.md": CARD,
            ".ai/domains/e/wiring.yaml": "domain: e\nmodules: [b]\n"})))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("module b is in more than one", errs[0])

    def test_wiring_names_own_modules_only(self):
        wiring = "modules: [a, b]\nevents:\n  - name: x.y.done\n    producer: a\n    consumers: [b, c]\n"
        errs = c.validate_tiers(self.make(self.files(**{".ai/domains/d/wiring.yaml": wiring})))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("module c", errs[0])

    def test_modules_list_form(self):
        # HOM-2008: only the top-level key counts (papers-and-money has `modules:` under `cycles:`), on one line
        # (the hook reads one line); a listed name needs its card, a domain with modules needs its own
        nested = "cycles:\n  - name: x\n    modules: [c]\n"
        f = self.files(**{".ai/domains/d/wiring.yaml": WIRING + nested})
        self.assertEqual(c.validate_tiers(self.make(f)), [])
        f[".ai/domains/d/wiring.yaml"] = nested
        errs = c.validate_tiers(self.make(f))
        self.assertTrue(any("wiring.yaml: needs a top-level" in e for e in errs), errs)
        f[".ai/domains/d/wiring.yaml"] = "modules:\n  - a\n  - b\n"
        errs = c.validate_tiers(self.make(f))
        self.assertTrue(any("wiring.yaml: needs a top-level" in e for e in errs), errs)
        f[".ai/domains/d/wiring.yaml"] = "modules: [a, b, c]\n"
        errs = c.validate_tiers(self.make(f))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("modules: names c", errs[0])
        f = self.files()
        del f[".ai/domains/d/card.md"]
        errs = c.validate_tiers(self.make(f))
        self.assertEqual(len(errs), 1, errs)
        self.assertIn("no card .ai/domains/d/card.md", errs[0])

    def test_root_cards_of_tier_0(self):
        # HOM-904 A1: .ai/infra/card.md and .ai/platform/card.md are cards infra and platform
        root = self.make(self.files(**{".ai/infra/card.md": CARD, ".ai/platform/card.md": CARD}))
        self.assertEqual((c.card_id(".ai/infra/card.md"), c.card_id(".ai/platform/card.md")), ("infra", "platform"))
        self.assertEqual(c.card_file("infra"), ".ai/infra/card.md")
        cs = c.load_cards(root)
        self.assertIn("infra", cs)
        self.assertIn("platform", cs)
        self.assertEqual(c.validate(cs, sorted(cs), ["deploy/foo/a.py", "docs/foo.md"], root), [])
        self.assertEqual(c.validate_tiers(root), [])
        # an .ai/okf card with the same id is an error, not a silent overwrite
        root = self.make(self.files(**{".ai/infra/card.md": CARD, ".ai/okf/infra.md": CARD}))
        self.assertIn("infra", c.load_cards(root)["infra"][2])

    def test_bare_okf_root_id_links_root_card(self):
        # HOM-904 A2: okf:infra and okf:platform resolve to the root cards
        body = MODULE + "[i](okf:infra) [p](okf:platform)\n"
        root = self.make(self.files(**{".ai/infra/card.md": CARD, ".ai/platform/card.md": CARD,
                                       ".ai/modules/a/card.md": body}))
        self.assertEqual(c.validate_bundle([], root), [".ai/index.md (bundle root) is missing"])
        inbound = c.inbound_links(c.load_cards(root), root)
        self.assertEqual((inbound["infra"], inbound["platform"]), ({"modules/a"}, {"modules/a"}))

    def test_root_card_only_in_tier_0(self):
        # HOM-904 A3: card.md directly in .ai/domains/ or .ai/modules/ is an error
        root = self.make(self.files(**{".ai/domains/card.md": CARD, ".ai/modules/card.md": CARD}))
        errs = c.validate_tiers(root)
        self.assertEqual(len(errs), 2, errs)
        self.assertTrue(any(e.startswith(".ai/domains/card.md:") for e in errs), errs)
        self.assertTrue(any(e.startswith(".ai/modules/card.md:") for e in errs), errs)

    def test_drift_expands_anchor(self):
        # handover from HOM-892: an @/ code_ref matches the changed file
        card = MODULE.replace("code_refs: [deploy/foo/**, docs/foo.md]", 'code_refs: ["@/agent/**"]')
        root = self.make(self.files(**{".ai/modules/a/card.md": card}))
        errs, touched = c.drift([".ai/modules/a/agent/x.yaml"], {"modules/a": cards(card)["foo"]}, set(), root)
        self.assertEqual(len(errs), 1, errs)
        self.assertIn(".ai/modules/a/card.md not updated", errs[0])


class GeneratedIndex(ServiceFolders):
    """HOM-1113 A2: index.md must equal the output of .ai/platform/engine/okf/kod/indeks.py."""

    def test_hand_edited_index_fails_with_fix_command(self):
        stamp = "code_refs: []\ndocs: []\ngenerated: {by: claude-code/homelab, at: 2026-12-08T00:00:00Z}\n"
        root = self.make({".ai/domains/home/domena.yaml": "domain: home\nname_pl: Dom\n",
                          ".ai/okf/quickstart.md": f"---\ntype: Guide\ndescription: map\ndomain: cross-cutting\n{stamp}---\n",
                          ".ai/okf/hub.md": f"---\ntype: Module\ndescription: hubs\ndomain: home\n{stamp}---\n"})
        index = os.path.join(root, ".ai/okf/index.md")
        with open(index, "w", encoding="utf-8", newline="\n") as f:
            f.write(indeks.generate(root))
        self.assertEqual(c.index_generated(root), [])
        with open(index, "a", encoding="utf-8", newline="\n") as f:
            f.write("* [extra](extra.md) - added by hand\n")
        errs = c.index_generated(root)
        self.assertEqual(errs, [f".ai/okf/index.md differs from the cards {indeks.FIX}"])

    def test_card_without_section_fails(self):
        root = self.make({".ai/okf/index.md": "", ".ai/okf/x.md": "---\ntype: Module\ndescription: x\n---\n"})
        self.assertTrue(any(".ai/okf/x.md" in e for e in c.index_generated(root)))


class Leaf(ServiceFolders):
    """HOM-1989: size of a module's start context and the form of AGENT.md and DEPLOY.md."""
    AGENT = "---\ntype: Agent\ndescription: d\n---\n# A\n\n## Role\n\nr\n\n## Steps\n\ns\n\n## Escalate\n\ne\n"
    DEPLOY = "---\ntype: Deploy\ndescription: d\n---\n# D\n\n## Deploy\n\n## Verify\n\n## Rollback\n\n## Traps\n"
    YAML = ("service: m\nkind: service\ncontext:\n  - .ai/modules/m/card.md\n"
            "reference:\n  - .ai/modules/m/generated.md\nwrite_paths: [.ai/modules/m/**]\nnever: []\n")

    def module(self, card="# M\n", **over):
        m = ".ai/modules/m/"
        files = {m + "card.md": card, m + "generated.md": "x" * 40000, m + "agent/agent.yaml": self.YAML,
                 m + "agent/AGENT.md": self.AGENT, m + "deploy/DEPLOY.md": self.DEPLOY,
                 m + "agent/invariants.yaml": "service: m\ninvariants: []\n"}
        files.update({m + k: v for k, v in over.items()})
        return self.make(files)

    def test_small_block_passes_and_reference_is_not_counted(self):
        errors, warnings, sizes = c.leaf_sizes(self.module())
        self.assertEqual((errors, warnings), ([], []))
        self.assertLess(sizes["m"][0], 2000)

    def test_block_over_16_kib_fails(self):  # A1
        errors, _, sizes = c.leaf_sizes(self.module(card="a" * c.LEAF_CHARS))
        self.assertGreater(sizes["m"][0], c.LEAF_CHARS)
        self.assertTrue(any("start context" in e and ".ai/modules/m" in e for e in errors), errors)

    def test_polish_block_fails_on_tokens_alone_and_warns(self):
        errors, warnings, sizes = c.leaf_sizes(self.module(card="ą " * 7400))
        self.assertLess(sizes["m"][0], c.LEAF_CHARS)
        self.assertGreater(sizes["m"][1], c.LEAF_TOKENS)
        self.assertEqual(len(errors), 1, errors)
        self.assertIn("Polish letters", warnings[0])

    def sized(self, chars, head=""):
        """leaf_sizes of a module whose start context has exactly this many characters."""
        base = c.leaf_sizes(self.module(card=head + "a"))[2]["m"][0]
        errors, _, sizes = c.leaf_sizes(self.module(card=head + "a" * (chars - base + 1)))
        self.assertEqual(sizes["m"][0], chars)
        return errors, sizes["m"][1]

    def test_character_limit_boundary(self):  # English text: the token limit is not reached
        for delta, fails in ((-1, 0), (0, 0), (1, 1)):
            with self.subTest(delta=delta):
                errors, tokens = self.sized(c.LEAF_CHARS + delta)
                self.assertLess(tokens, c.LEAF_TOKENS)
                self.assertEqual(["start context" in e for e in errors], [True] * fails)

    def test_token_limit_boundary(self):  # Polish text, 1.8 characters a token: the character limit is not reached
        for delta, fails in ((-1, 0), (0, 0), (1, 1)):
            with self.subTest(delta=delta):
                chars = int((c.LEAF_TOKENS + delta) * 1.8)
                self.assertLess(chars, c.LEAF_CHARS)
                errors, tokens = self.sized(chars, head="\u0105" * 200)
                self.assertEqual(tokens, c.LEAF_TOKENS + delta)
                self.assertEqual(["start context" in e for e in errors], [True] * fails)

    def test_left_out_file_fails(self):
        errors, _, _ = c.leaf_sizes(self.module(card="a" * 60000))
        self.assertTrue(any("leaves a context file out" in e for e in errors), errors)

    def test_missing_reference_file_fails(self):
        root = self.module(**{"agent/agent.yaml": self.YAML.replace("generated.md", "nope.md")})
        self.assertEqual(c.leaf_sizes(root)[0], [".ai/modules/m/agent/agent.yaml: no file .ai/modules/m/nope.md"])

    def test_format(self):
        self.assertEqual(c.leaf_format(self.module()), {})
        for name, text in (("agent/AGENT.md", self.AGENT.replace("## Escalate", "## Other")),
                           ("agent/AGENT.md", self.AGENT.replace("type: Agent", "type: Module")),
                           ("agent/AGENT.md", self.AGENT.replace("description: d\n", "")),
                           ("deploy/DEPLOY.md", self.DEPLOY.replace("## Rollback\n\n", "")),
                           ("deploy/DEPLOY.md", "# D\n")):
            with self.subTest(name=name, text=text):
                self.assertEqual(list(c.leaf_format(self.module(**{name: text}))), [f".ai/modules/m/{name}"])

    def test_known_list_only_shrinks(self):
        self.assertEqual(c.leaf_format_errors({"a": "bad"}, {"a": "why"}), [])
        self.assertEqual(c.leaf_format_errors({"a": "bad"}, {}), ["a: bad"])
        self.assertIn("remove the entry", c.leaf_format_errors({}, {"a": "why"})[0])


class RepoCards(unittest.TestCase):
    def test_repo_leaves_fit_and_keep_the_format(self):  # HOM-1989
        errors, _, sizes = c.leaf_sizes()
        self.assertEqual(errors, [])
        self.assertGreaterEqual(len(sizes), 24)
        self.assertEqual(c.leaf_format_errors(c.leaf_format(), c.leaf_known()), [])

    def test_repo_no_old_service_root(self):
        # HOM-1457 A1: the old service folders are gone and no tracked file names them
        self.assertFalse(os.path.exists(os.path.join(c.ROOT, OLD_ROOT)))
        self.assertEqual([p for p in c.git("ls-files").splitlines() if p.startswith(OLD_ROOT + "/")], [])
        hits = c.subprocess.run(["git", "-C", c.ROOT, "grep", "-l", "-F", OLD_ROOT],
                                capture_output=True, text=True).stdout.split()
        self.assertEqual(hits, [])

    def test_repo_index_lists_every_agent_card(self):
        # HOM-1457 A3: each of the 45 agents (43 domain services + spliit, wiedza) keeps its card in the index
        okf = os.path.join(c.ROOT, ".ai/okf")
        with open(os.path.join(okf, "index.md"), encoding="utf-8") as f:
            linked = {os.path.relpath(os.path.normpath(os.path.join(okf, line.split("](", 1)[1].split(")", 1)[0])), c.ROOT)
                      .replace(os.sep, "/") for line in f if line.startswith("* [")}
        homes = c.agent_homes()
        self.assertGreaterEqual(len(homes), 45)
        self.assertEqual(sorted(s for s, (k, _) in homes.items() if f"{k}/card.md" not in linked), [])

    def test_repo_index_generated(self):
        self.assertEqual(c.index_generated(), [])

    def test_repo_tiers_valid(self):
        self.assertEqual(c.validate_tiers(), [])

    def test_repo_cards_valid(self):
        tracked = c.git("ls-files").splitlines()
        self.assertEqual(c.validate(c.load_cards(), c.index_links(), tracked), [])

    def test_repo_bundle_valid(self):
        self.assertEqual(c.validate_bundle(c.git("ls-files").splitlines()), [])

    def test_repo_service_folders_valid(self):
        self.assertEqual(c.validate_services(), [])

    def test_repo_domains_and_no_orphans(self):
        cards_ = c.load_cards()
        self.assertEqual(c.validate_domains(cards_), [])
        self.assertEqual(c.orphans(cards_), [])


if __name__ == "__main__":
    unittest.main()
