#!/usr/bin/env python3
"""Tests for scripts/agent/pr-etykiety (HOM-462): pure functions, no GitHub or Linear."""
import importlib.machinery
import importlib.util
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_loader = importlib.machinery.SourceFileLoader("pr_etykiety", str(HERE / "pr-etykiety"))
_spec = importlib.util.spec_from_loader("pr_etykiety", _loader)
pe = importlib.util.module_from_spec(_spec)
_loader.exec_module(pe)

SHA = "a" * 40


def f(name, status="modified", **kw):
    return {"filename": name, "status": status, **kw}


def marker(sha, verdict):
    return "**Recenzja**\n<!-- cezar-pr-review run=r1 sha=%s verdict=%s -->" % (sha, verdict)


class Klasa(unittest.TestCase):
    def test_docs_and_scripts_are_a(self):
        self.assertEqual(pe.klasa([f("docs/x.md"), f("scripts/okf/claims.py"), f(".ai/okf/media.md")]), "A")

    def test_stack_file_is_b(self):
        self.assertEqual(pe.klasa([f("deploy/homepage/config/services.yaml"), f("docs/x.md")]), "B")

    def test_compose_is_b_tailscale_goes_to_owner(self):  # HOM-584
        self.assertEqual(pe.klasa([f("deploy/immich/docker-compose.yml")]), "B")
        self.assertEqual(pe.klasa([f("deploy/immich/ts-config/serve.json")]), "C")

    def test_class_c_and_unclassified(self):
        self.assertEqual(pe.klasa([f("CLAUDE.md")]), "C")
        self.assertEqual(pe.klasa([f("scripts/agent/automerge")]), "C")
        self.assertEqual(pe.klasa([f("deploy/unknown-thing/x.conf")]), "C")

    def test_removal_outside_docs(self):
        self.assertEqual(pe.klasa([f("scripts/x.py", "removed")]), "C")
        self.assertEqual(pe.klasa([f("docs/old.md", "removed")]), "A")
        self.assertEqual(pe.klasa([f("scripts/y.py", "renamed", previous_filename="scripts/x.py")]), "C")

    def test_empty_pr(self):
        self.assertEqual(pe.klasa([]), "C")


class Obszar(unittest.TestCase):
    PATS = [("agent-workflow", "scripts/agent/**"), ("token-economy", "scripts/agent/handoff"),
            ("media", "deploy/jellyfin/**"), ("homepage", "deploy/homepage/**"),
            ("monitoring", "docs/monitoring.md")]

    def test_most_specific_wins(self):
        self.assertEqual(pe.area_of("scripts/agent/handoff", self.PATS), "token-economy")
        self.assertEqual(pe.area_of("scripts/agent/automerge", self.PATS), "agent-workflow")

    def test_globs_and_exact(self):
        self.assertEqual(pe.area_of("deploy/jellyfin/a/b.yml", self.PATS), "media")
        self.assertEqual(pe.area_of("docs/monitoring.md", self.PATS), "monitoring")
        self.assertIsNone(pe.area_of("docs/other.md", self.PATS))

    def test_card_files_and_okf_tooling(self):
        self.assertEqual(pe.area_of(".ai/okf/media.md", []), "media")
        self.assertEqual(pe.area_of(".ai/cezar/services/paperless/agent.yaml", []), "paperless")
        for p in (".ai/okf/index.md", ".ai/okf/policies/x.md", "scripts/okf/claims.py",
                  "scripts/checks/check_okf.py", ".ai/okf-format.md"):
            self.assertEqual(pe.area_of(p, []), "okf", p)

    def test_card_patterns_from_front_matter(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".ai/okf").mkdir(parents=True)
            (root / ".ai/cezar/services/svc").mkdir(parents=True)
            (root / ".ai/okf/media.md").write_text(
                "---\ntype: Module\ncode_refs: [deploy/jellyfin/**, 'deploy/beets/**']\n"
                "docs: [deploy/jellyfin/README.md]\n---\n# Media\ncode_refs: [ignored/**]\n")
            (root / ".ai/okf/old.md").write_text("---\nstatus: deprecated\ncode_refs: [x/**]\n---\n")
            (root / ".ai/okf/quickstart.md").write_text("---\ndocs: [CLAUDE.md]\n---\n")
            (root / ".ai/cezar/services/svc/card.md").write_text("---\ncode_refs: [deploy/svc/**]\n---\n")
            pats = pe.card_patterns(root)
        self.assertEqual(sorted(pats), sorted([
            ("media", "deploy/jellyfin/**"), ("media", "deploy/beets/**"),
            ("media", "deploy/jellyfin/README.md"), ("okf", "CLAUDE.md"), ("svc", "deploy/svc/**")]))

    def test_real_cards_parse(self):
        names = {n for n, _ in pe.card_patterns()}
        self.assertIn("homepage", names)
        self.assertNotIn("documents", names)  # deprecated card


class RodzajRecenzja(unittest.TestCase):
    def test_rodzaj_priority(self):
        self.assertEqual(pe.rodzaj(["agent", "Improvement", "Bug"]), "bug")
        self.assertEqual(pe.rodzaj(["Obszar/dokumentacja"]), "docs")
        self.assertIsNone(pe.rodzaj(["agent"]))

    def test_recenzja_only_for_head(self):
        self.assertEqual(pe.recenzja([marker("b" * 40, "pass")], SHA), None)
        self.assertEqual(pe.recenzja([marker(SHA, "fail"), marker(SHA, "pass")], SHA), "pass")
        self.assertEqual(pe.recenzja([marker(SHA, "pass"), marker(SHA, "fail")], SHA), "fail")
        self.assertEqual(pe.recenzja(["no marker"], SHA), None)


class Plan(unittest.TestCase):
    def pr(self, state="OPEN", labels=()):
        return {"headRefOid": SHA, "state": state, "labels": [{"name": n} for n in labels]}

    def test_open_pr(self):
        want = pe.desired(self.pr(), [f("scripts/okf/claims.py")], [marker(SHA, "pass")],
                          ["Feature", "czeka-na-właściciela"], [])
        self.assertEqual(want, {"klasa": {"klasa:A"}, "obszar": {"obszar:okf"},
                                "recenzja": {"recenzja:pass"}, "rodzaj": {"rodzaj:feature"},
                                "czeka": {"czeka-na-właściciela"}})

    def test_linear_unknown_leaves_groups(self):
        want = pe.desired(self.pr(), [f("docs/x.md")], [], None, [])
        self.assertNotIn("rodzaj", want)
        self.assertNotIn("czeka", want)
        add, remove = pe.plan({"rodzaj:bug", "czeka-na-właściciela", "recenzja:pass", "renovate"}, want)
        self.assertEqual(add, ["klasa:A"])
        self.assertEqual(remove, ["recenzja:pass"])  # new push without review

    def test_deploy_labels(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "deploy/homepage").mkdir(parents=True)
            (root / "deploy/homepage/manifest.json").write_text("{}")
            files = [f("deploy/homepage/config/services.yaml")]
            merged = pe.desired(self.pr("MERGED"), files, [], [], [], root=root)
            self.assertEqual(merged["wdrozenie"], {"do-wdrożenia"})
            done = pe.desired(self.pr("MERGED"), files, [], [], [], wdrozone=True, root=root)
            self.assertEqual(done["wdrozenie"], {"wdrożone"})
            sticky = pe.desired(self.pr("MERGED", ["wdrożone"]), files, [], [], [], root=root)
            self.assertEqual(sticky["wdrozenie"], {"wdrożone"})
            rolled = pe.desired(self.pr("MERGED", ["wycofane", "do-wdrożenia"]), files, [], [], [], root=root)
            self.assertEqual(rolled["wdrozenie"], {"wycofane"})  # HOM-582: stays until redeployed
            self.assertEqual(pe.plan({"wycofane", "do-wdrożenia"}, {"wdrozenie": rolled["wdrozenie"]}), ([], ["do-wdrożenia"]))
            again = pe.desired(self.pr("MERGED", ["wycofane"]), files, [], [], [], wdrozone=True, root=root)
            self.assertEqual(pe.plan({"wycofane"}, {"wdrozenie": again["wdrozenie"]}), (["wdrożone"], ["wycofane"]))
            self.assertNotIn("wdrozenie", pe.desired(self.pr(), files, [], [], [], root=root))
            self.assertNotIn("wdrozenie", pe.desired(self.pr("MERGED"), [f("docs/a.md")], [], [], [], root=root))

    def test_drift_marks_deployed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for x in ("homepage", "wiedza"):
                (root / "deploy" / x).mkdir(parents=True)
                (root / "deploy" / x / "manifest.json").write_text("{}")
            files = [f("deploy/homepage/a.yaml"), f("deploy/wiedza/b.conf")]
            ok = {"components": [{"name": "homepage", "state": "ok"}, {"name": "wiedza", "state": "ok"}]}
            behind = {"components": [{"name": "homepage", "state": "ok"}, {"name": "wiedza", "state": "drift"}]}
            pr = self.pr("MERGED")
            self.assertEqual(pe.desired(pr, files, [], [], [], root=root, drift=ok)["wdrozenie"], {"wdrożone"})
            self.assertEqual(pe.desired(pr, files, [], [], [], root=root, drift=behind)["wdrozenie"], {"do-wdrożenia"})

    def test_plan_swaps_within_group_only(self):
        add, remove = pe.plan({"klasa:C", "obszar:media", "do-wdrożenia", "bug"},
                              {"klasa": {"klasa:A"}, "obszar": {"obszar:okf"}, "wdrozenie": {"wdrożone"}})
        self.assertEqual(add, ["klasa:A", "obszar:okf", "wdrożone"])
        self.assertEqual(remove, ["do-wdrożenia", "klasa:C", "obszar:media"])



class OrcaMarkerTest(unittest.TestCase):
    """HOM-659: an Orca review comment counts like a Cezar one; a second review (-b) does not."""

    def test_orca_marker(self):
        sha = "c" * 40
        orca = "**Recenzja Orca**\n<!-- orca-pr-review run=0123456789ab sha=%s verdict=pass -->" % sha
        self.assertEqual(pe.recenzja([marker(sha, "fail"), orca], sha), "pass")
        second = "<!-- orca-pr-review-b run=0123456789ab sha=%s verdict=fail -->" % sha
        self.assertEqual(pe.recenzja([orca, second], sha), "pass")

if __name__ == "__main__":
    unittest.main()
