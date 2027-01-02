"""Tests of check_skills.py (HOM-740 A2). Run: python3 .ai/platform/engine/checks/kod/test_check_skills.py"""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_skills as c  # noqa: E402

GOOD = """---
name: {name}
description: {desc}
---

# Title

Output: one line `A<n>: ...`. See [cards](references/cards.md).
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo)
        self.root = os.path.join(self.repo, ".claude", "skills")
        os.makedirs(self.root)

    def skill(self, name, text=None, files=None, desc="Finds the card and returns its facts."):
        d = os.path.join(self.root, name)
        os.makedirs(os.path.join(d, "references"), exist_ok=True)
        files = {"references/cards.md": "x\n"} if files is None else files
        for rel, body in files.items():
            p = os.path.join(self.root, rel[3:]) if rel.startswith("../") else os.path.join(d, rel)
            os.makedirs(os.path.dirname(os.path.normpath(p)), exist_ok=True)
            open(os.path.normpath(p), "w", encoding="utf-8").write(body)
        open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8").write(
            text if text is not None else GOOD.format(name=name, desc=desc))

    def codes(self):
        return sorted((s, code) for s, code, _ in c.lint_repo(self.repo))


class Frontmatter(unittest.TestCase):
    def test_plain_quoted_and_block_values(self):
        fm = c.frontmatter("---\nname: a\ndescription: 'It''s here: x'\nlicense: MIT\n---\nbody")
        self.assertEqual(fm, {"name": "a", "description": "It's here: x", "license": "MIT"})
        fm = c.frontmatter('---\nname: a\ndescription: "say \\"hi\\""\n---\n')
        self.assertEqual(fm["description"], 'say "hi"')
        fm = c.frontmatter("---\nname: a\ndescription: >\n  one\n  two\n---\n")
        self.assertEqual(fm["description"], "one two")
        fm = c.frontmatter("---\nname: a\ndescription: one\n  two\n---\n")
        self.assertEqual(fm["description"], "one two")

    def test_no_frontmatter(self):
        self.assertIsNone(c.frontmatter("# just a title\n"))


class Rules(Base):
    def test_good_skill_passes(self):
        self.skill("okf")
        self.assertEqual(self.codes(), [])

    def test_name_must_match_folder(self):
        self.skill("okf", GOOD.format(name="okf-cards", desc="Returns the card."))
        self.assertEqual(self.codes(), [("okf", "name")])

    def test_missing_frontmatter(self):
        self.skill("okf", "# no frontmatter\nReturns x.\n")
        self.assertEqual(self.codes(), [("okf", "frontmatter")])

    def test_description_limit_is_1024(self):
        self.skill("a", desc="Returns x. " + "y" * (1024 - 11))
        self.assertEqual(self.codes(), [])
        self.skill("a", desc="Returns x. " + "y" * (1025 - 11))
        self.assertEqual(self.codes(), [("a", "description")])

    def test_empty_description(self):
        self.skill("a", "---\nname: a\n---\nOutput: x\n")
        self.assertEqual(self.codes(), [("a", "description")])

    def test_skill_md_limit_is_500_lines(self):
        head = GOOD.format(name="a", desc="Returns x.")
        n = head.count("\n")
        self.skill("a", head + "x\n" * (500 - n))
        self.assertEqual(self.codes(), [])
        self.skill("a", head + "x\n" * (501 - n))
        self.assertEqual(self.codes(), [("a", "length")])

    def test_broken_reference_links(self):
        self.skill("a", files={})
        self.assertEqual(self.codes(), [("a", "link")])

    def test_backticked_local_paths_are_references(self):
        text = GOOD.format(name="a", desc="Returns x.") + "Run `scripts/go.py`; see `docs/x.md`.\n"
        self.skill("a", text)
        self.assertEqual(self.codes(), [("a", "link")])   # docs/ is not checked, scripts/ is
        self.skill("a", text, files={"references/cards.md": "x", "scripts/go.py": "x"})
        self.assertEqual(self.codes(), [])

    def test_backticked_paths_may_be_repo_paths_or_placeholders(self):
        os.makedirs(os.path.join(self.repo, ".ai/platform/engine/handoff/kod"))
        open(os.path.join(self.repo, ".ai/platform/engine/handoff/kod/handoff"), "w").write("x")
        text = GOOD.format(name="a", desc="Returns x.") + (
            "Run `.ai/platform/engine/handoff/kod/handoff` and `scripts/<area>/test_<m>.py`.\n")
        self.skill("a", text)
        self.assertEqual(self.codes(), [])

    def test_links_in_code_blocks_and_urls_are_skipped(self):
        text = GOOD.format(name="a", desc="Returns x.") + (
            "[site](https://example.com) [top](#title)\n```\n[x](references/none.md)\n```\n")
        self.skill("a", text)
        self.assertEqual(self.codes(), [])

    def test_reference_files_are_checked_too(self):
        self.skill("a", files={"references/cards.md": "see [b](other.md)\n"})
        self.assertEqual(self.codes(), [("a", "link")])

    def test_returns_statement_r14(self):
        text = "---\nname: a\ndescription: Helps with things.\n---\n\n# A\n\nDo it.\n"
        self.skill("a", text)
        self.assertEqual(self.codes(), [("a", "returns")])
        self.skill("a", text + "Output: one line. It returns the plan.\n")  # HOM-1989: only the description counts
        self.assertEqual(self.codes(), [("a", "returns")])
        self.skill("a", text.replace("things.", "things. Returns the plan."))
        self.assertEqual(self.codes(), [])


class ModuleSkills(Base):  # HOM-1989 A4
    def module_skill(self, text, unit=("modules", "poczta")):
        unit = os.path.join(self.repo, ".ai", *unit)
        d = os.path.join(unit, "skills", "add")
        os.makedirs(d, exist_ok=True)
        for p, body in ((os.path.join(unit, "card.md"), "x\n"), (os.path.join(d, "SKILL.md"), text)):
            with open(p, "w", encoding="utf-8") as f:
                f.write(body)

    def test_form_errors_fail(self):
        self.module_skill("---\nname: other\ndescription: Adds a mailbox.\n---\nSee [x](references/no.md).\n")
        self.assertEqual(self.codes(), [("poczta/add", "link"), ("poczta/add", "name"), ("poczta/add", "returns")])

    def test_engine_unit_skills_are_linted_too(self):  # HOM-2192 A2
        self.module_skill("---\nname: add\ndescription: Adds a mailbox.\n---\n", ("platform", "engine", "linear"))
        self.assertEqual(self.codes(), [("linear/add", "returns")])

    def test_anchor_resolves_from_the_module(self):
        good = "---\nname: add\ndescription: Adds. Returns the name.\n---\nSee [card](@/card.md) and `@/card.md`.\n"
        self.module_skill(good)
        self.assertEqual(self.codes(), [])
        self.module_skill(good + "[gone](@/gone.md)\n")
        self.assertEqual(self.codes(), [("poczta/add", "link")])
        self.module_skill(good + "[out](@/../other/card.md)\n")
        self.assertEqual(self.codes(), [("poczta/add", "link")])


class ThirdParty(Base):
    SHA = "22f0b463e7a5e579904dd6211a520321035526f7"

    def adapted(self, notice):
        text = GOOD.format(name="debug", desc="Returns the cause.") + (
            "Adapted from obra/superpowers (MIT, see `../NOTICE-superpowers.md`).\n")
        files = {"references/cards.md": "x"}
        if notice is not None:
            files["../NOTICE-superpowers.md"] = notice
        self.skill("debug", text, files)

    def test_adapted_skill_with_pinned_notice_passes(self):
        self.adapted("`debug` from https://github.com/obra/superpowers, commit `%s`. MIT\n" % self.SHA)
        self.assertEqual(self.codes(), [])

    def test_notice_without_commit_or_name_fails(self):
        self.adapted("`debug` from https://github.com/obra/superpowers, main branch. MIT\n")
        self.assertEqual(self.codes(), [("debug", "source")])
        self.adapted("other skills from https://github.com/x/y commit %s. MIT\n" % self.SHA)
        self.assertEqual(self.codes(), [("debug", "source")])

    def test_missing_notice_is_a_link_and_source_error(self):
        self.adapted(None)
        self.assertEqual(self.codes(), [("debug", "link"), ("debug", "source")])

    def vendored(self, source, license_file=True):
        shutil.rmtree(os.path.join(self.root, "fd"), ignore_errors=True)
        files = {"SOURCE.md": source}
        if license_file:
            files["LICENSE.txt"] = "Apache"
        text = "---\nname: fd\ndescription: Guidance for design.\nlicense: LICENSE.txt\n---\n\nBody.\n"
        self.skill("fd", text, files)

    def test_vendored_copy_needs_commit_url_and_license(self):
        url = "https://github.com/anthropics/skills/tree/%s/skills/fd" % self.SHA
        self.vendored("Copied verbatim from %s\nLicense: Apache 2.0 (`LICENSE.txt`).\n" % url)
        self.assertEqual(self.codes(), [])   # verbatim copy: no R14, its text is not ours
        self.vendored("Copied verbatim from https://github.com/anthropics/skills/tree/main/x\n")
        self.assertEqual(self.codes(), [("fd", "source")])
        self.vendored("Copied verbatim from %s\n" % url, license_file=False)
        self.assertEqual(self.codes(), [("fd", "source")])


class Known(unittest.TestCase):
    def test_new_errors_fail_and_stale_entries_fail(self):
        errs = [("a", "returns", "x"), ("b", "name", "y")]
        new, stale = c.compare(errs, {"a:returns": "PR 2", "c:link": "PR 2"})
        self.assertEqual([e[:2] for e in new], [("b", "name")])
        self.assertEqual(stale, ["c:link"])

    def test_repo_skills_match_the_known_list(self):
        new, stale = c.compare(c.lint_repo(), c.known())
        self.assertEqual((new, stale), ([], []))


if __name__ == "__main__":
    unittest.main()
