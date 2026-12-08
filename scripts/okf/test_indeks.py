#!/usr/bin/env python3
"""Tests for indeks.py: .ai/okf/index.md generated from the cards of every root (HOM-1113)."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import indeks  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
STAMP = "generated: {by: claude-code/homelab, at: 2026-12-06T12:00:00Z}\nstale_after: \"2027-03-01\"\n"


def card(fm):
    return f"---\n{fm}code_refs: []\ndocs: []\n{STAMP}---\n# Card\n"


class Tree(unittest.TestCase):
    """A fixture repo: one domain (home), a quickstart card, no .ai/cezar/services."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.put(".ai/cezar/domains/home.yaml", "domain: home\nname_pl: Dom\n")
        self.put(".ai/okf/quickstart.md", card("type: Guide\ndescription: task to card map\ndomain: cross-cutting\n"))
        self.put(".ai/okf/smart-home.md", card("type: Module\ndescription: hubs on the LAN\ndomain: home\n"))
        self.put(".ai/domains/home/card.md", card("type: Domain\ndescription: the home domain\ndomain: home\n"))

    def put(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def section(self, text, heading):
        """Lines of one `## ` section of the generated index."""
        out, inside = [], False
        for line in text.split("\n"):
            if line.startswith("## "):
                inside = line == heading
            elif inside:
                out.append(line)
        return out

    def test_new_module_card_appears_in_its_domain_section(self):
        # HOM-1113 A1: a new module card with parent: <domain> is listed without a manual edit
        self.put(".ai/modules/beets/card.md", card("type: Module\ndescription: music import inbox\nparent: home\n"))
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(indeks.main(["--write"], self.root), 0)
        with open(os.path.join(self.root, ".ai/okf/index.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("* [beets](../modules/beets/card.md) - music import inbox",
                      self.section(text, "## Dom (`home`)"))

    def test_platform_agent_card_takes_its_section_from_agent_yaml(self):
        # HOM-1137 moved agent cards to .ai/platform/services/<s>/agent/; they carry no domain
        self.put(".ai/platform/services/pbs/agent/card.md", card("type: Module\ndescription: backup host\n"))
        self.put(".ai/platform/services/pbs/agent/agent.yaml", "domain: home\n")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(indeks.main(["--write"], self.root), 0)
        with open(os.path.join(self.root, ".ai/okf/index.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("* [pbs](../platform/services/pbs/agent/card.md) - backup host",
                      self.section(text, "## Dom (`home`)"))

    def test_works_without_service_folders_and_links_resolve(self):
        # HOM-1113 A3: no .ai/cezar/services/ (after HOM-1127): runs, every link points to a file
        self.assertFalse(os.path.exists(os.path.join(self.root, ".ai/cezar/services")))
        text = indeks.generate(self.root)
        links = [line.split("](", 1)[1].split(")", 1)[0] for line in text.split("\n") if line.startswith("* [")]
        self.assertIn("quickstart.md", links)
        for link in links:
            self.assertTrue(os.path.exists(os.path.join(self.root, ".ai/okf", link)), link)

    def test_platform_flow_card_is_listed_without_generator_change(self):
        # HOM-1113 A4: a card in .ai/platform/flows/ (T7b, HOM-1114) is picked up by its domain
        self.put(".ai/platform/flows/x/card.md", card("type: Flow\ndescription: a flow\ndomain: home\n"))
        self.assertIn("* [x](../platform/flows/x/card.md) - a flow",
                      self.section(indeks.generate(self.root), "## Dom (`home`)"))

    def test_card_without_section_fails_naming_it(self):
        self.put(".ai/modules/lost/card.md", card("type: Module\ndescription: no domain\n"))
        err = io.StringIO()
        with contextlib.redirect_stdout(err):
            self.assertEqual(indeks.main([], self.root), 1)
        self.assertIn(".ai/modules/lost/card.md", err.getvalue())

    def test_check_mode_reports_the_fix_command(self):
        with contextlib.redirect_stdout(io.StringIO()):
            indeks.main(["--write"], self.root)
        self.put(".ai/okf/index.md", "# hand edited\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(indeks.main([], self.root), 1)
        self.assertIn("(run: python3 scripts/okf/indeks.py --write)", out.getvalue())


class RepoIndex(unittest.TestCase):
    def test_repo_index_equals_generator_output(self):
        # PR 1 of HOM-1113 holds this in tests; PR 2 moves it into check_okf
        with open(os.path.join(ROOT, ".ai/okf/index.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), indeks.generate(ROOT))


if __name__ == "__main__":
    unittest.main()
