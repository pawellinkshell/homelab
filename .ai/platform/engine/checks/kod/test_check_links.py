#!/usr/bin/env python3
"""Tests of the anchor check in check_links.py (HOM-753). Run: python3 .ai/platform/engine/checks/kod/test_check_links.py"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_links  # noqa: E402


class AnchorCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def broken(self, path):
        """Link targets reported for `path`."""
        return [e.split(": ", 1)[1].split(" ", 1)[0] for e in check_links.check_file(path)]

    def links(self, path, *targets, body=""):
        self.write(path, "".join(f"[t]({t})\n" for t in targets) + body)
        return self.broken(path)


class TestAnchors(AnchorCase):
    def test_existing_anchor_passes(self):
        # HOM-753 A1, A2: other file and the same file
        self.write("docs/b.md", "# Tytuł\n\n## Druga część\n")
        self.assertEqual(self.links("docs/a.md", "b.md#druga-część", "#tutaj", body="\n## Tutaj\n"), [])

    def test_missing_anchor_is_reported(self):
        # HOM-753 A1, A2
        self.write("docs/b.md", "## Jest\n")
        self.assertEqual(self.links("docs/a.md", "b.md#nie-ma", "#też-nie", "b.md#jest"), ["b.md#nie-ma", "#też-nie"])

    def test_polish_letters_are_kept_and_lowercased(self):
        # HOM-753 A2: pymdownx slugify(case=lower) keeps Polish letters
        self.write("docs/b.md", "## Łącze — Źródło i `app-deploy` (Tailscale)\n")
        ok = "b.md#łącze--źródło-i-app-deploy-tailscale"
        encoded = "b.md#%C5%82%C4%85cze--%C5%BAr%C3%B3d%C5%82o-i-app-deploy-tailscale"
        folded = "b.md#lacze--zrodlo-i-app-deploy-tailscale"
        self.assertEqual(self.links("docs/a.md", ok, encoded, folded), [folded])

    def test_heading_markup_is_not_part_of_the_slug(self):
        # HOM-753 A1: the slug is made from the rendered text of the heading
        self.write("docs/b.md", "## [Opis](https://example.org/x) **pasa** _drugiego_: a_b &amp; <b>c</b>  d ##\n")
        self.assertEqual(self.links("docs/a.md", "b.md#opis-pasa-drugiego-a_b--c-d"), [])

    def test_explicit_id_replaces_the_heading_slug(self):
        # HOM-753 A1, A2 (case of PR #719)
        self.write("docs/b.md", "## Wyłączanie listwy { #wylaczanie-listwy }\n\n## Inne {: .x #inne-id }\n")
        self.assertEqual(
            self.links("docs/a.md", "b.md#wylaczanie-listwy", "b.md#inne-id", "b.md#wyłączanie-listwy"),
            ["b.md#wyłączanie-listwy"])

    def test_standalone_attr_list_and_html_id_are_anchors(self):
        # HOM-753 A1: explicit ids outside headings, as used in docs/
        self.write("docs/b.md", 'Akapit.\n{ #akapit }\n\n<a id="incydent-2026-11-06"></a>\n')
        self.assertEqual(self.links("docs/a.md", "b.md#akapit", "b.md#incydent-2026-11-06"), [])

    def test_duplicate_headings_in_docs_get_mkdocs_suffix(self):
        # HOM-753 A2: MkDocs (Python-Markdown toc) numbers duplicates _1, _2
        self.write("docs/b.md", "## Test\n## Test\n## Test\n")
        self.assertEqual(
            self.links("docs/a.md", "b.md#test", "b.md#test_1", "b.md#test_2", "b.md#test-1", "b.md#test_3"),
            ["b.md#test-1", "b.md#test_3"])

    def test_duplicate_headings_outside_docs_get_github_suffix(self):
        # HOM-753 A2: files outside docs/ are rendered by GitHub only (-1, -2; no attr_list)
        self.write("deploy/x/README.md", "## Test\n## Test\n## Test\n## Z id { #moje }\n")
        self.assertEqual(
            self.links("README.md", "deploy/x/README.md#test", "deploy/x/README.md#test-1",
                       "deploy/x/README.md#test-2", "deploy/x/README.md#z-id--moje-",
                       "deploy/x/README.md#test_1", "deploy/x/README.md#moje"),
            ["deploy/x/README.md#test_1", "deploy/x/README.md#moje"])

    def test_link_in_code_block_is_skipped(self):
        # HOM-753 A2
        body = "```\n[t](#nie-ma)\n```\n~~~~md\n~~~\n[t](#też-nie)\n~~~~\n`[t](#w-linii)`\n"
        self.assertEqual(self.links("docs/a.md", body=body), [])

    def test_heading_in_code_block_is_no_anchor(self):
        # HOM-753 A1
        self.write("docs/b.md", "````md\n```\n## W bloku\n```\n````\n```bash\n# komentarz\n```\n## Po bloku\n")
        self.assertEqual(
            self.links("docs/a.md", "b.md#w-bloku", "b.md#komentarz", "b.md#po-bloku"),
            ["b.md#w-bloku", "b.md#komentarz"])

    def test_anchor_of_a_non_markdown_target_is_not_checked(self):
        self.write("deploy/x/run.sh", "echo\n")
        self.assertEqual(self.links("README.md", "deploy/x/run.sh#L1"), [])


class TestGithubUrls(AnchorCase):
    """HOM-1806 A2: anchors in full GitHub URLs to files of this repo, in every tracked text file.
    The URLs are built from GITHUB, so the check does not read these fixtures as real links."""
    BLOB = check_links.GITHUB + "/blob/main/"
    TREE = check_links.GITHUB + "/tree/main/"

    def dead(self, text, path="config/services.yaml"):
        self.write(path, text)
        return [e.split(": ", 1)[1].split(" ", 1)[0] for e in check_links.check_github_urls(path, {})]

    def test_github_url_with_missing_anchor_is_reported(self):
        # Zakładając plik bez nagłówka, gdy adres GitHub wskazuje jego kotwicę, wtedy jest błąd
        self.write("m/README.md", '<a id="stara"></a>\n## Nastrój i style (HOM-117)\n')
        ok = [self.BLOB + "m/README.md#nastrój-i-style-hom-117", self.BLOB + "m/README.md?plain=1#stara",
              self.BLOB + "m/README.md#nastr%C3%B3j-i-style-hom-117", self.TREE + "m#stara"]
        bad = [self.BLOB + "m/README.md#nastrój-i-style", self.TREE + "m/#nie-ma", self.BLOB + "m/brak.md#x"]
        self.assertEqual(self.dead("".join(f"href: {u}\n" for u in ok + bad)), bad)
        self.assertEqual(self.dead(f"[a]({bad[0]}), zob. {ok[0]}. Adres `{bad[1]}`\n", "docs/a.md"), bad[:2])

    def test_github_url_to_docs_uses_github_slugs(self):
        # GitHub ignores the MkDocs `{ #id }`, the relative link in docs/ needs it
        self.write("docs/b.md", "## Wyłączanie { #wylaczanie }\n")
        self.assertEqual(self.dead(self.BLOB + "docs/b.md#wylaczanie"), [self.BLOB + "docs/b.md#wylaczanie"])
        self.assertEqual(self.links("docs/a.md", "b.md#wylaczanie"), [])

    def test_line_anchors_other_refs_and_repos_are_skipped(self):
        self.write("a.py", "x = 1\n")
        urls = (self.BLOB + "a.py#L10", check_links.GITHUB + "/blob/abc123/m.md#x",
                "https://github.com/inny/repo/blob/main/m.md#x", self.BLOB + "m.md")
        self.assertEqual(self.dead("\n".join(urls)), [])


class TestRefs(AnchorCase):
    """HOM-892: the anchor @/ and the id okf:<root>/<path> (spec .ai/okf-format.md)."""

    def test_anchor(self):
        # HOM-892 A1, A2: from the nearest ancestor with card.md; none is an error
        self.write(".ai/modules/m/card.md", "# M\n")
        self.write(".ai/modules/m/deploy/DEPLOY.md", "## Krok\n")
        self.assertEqual(self.links(".ai/modules/m/skills/s/SKILL.md", "@/deploy/DEPLOY.md#krok",
                                    "@/deploy/DEPLOY.md#brak", "@/nope.md"),
                         ["@/deploy/DEPLOY.md#brak", "@/nope.md"])
        self.assertEqual(self.links(".ai/x.md", "@/deploy/DEPLOY.md"), ["@/deploy/DEPLOY.md"])

    def test_okf_id(self):
        # HOM-892 A3
        self.assertEqual(self.links("README.md", "okf:platform/secrets"), ["okf:platform/secrets"])
        self.write(".ai/platform/secrets/card.md", "# S\n")
        self.assertEqual(self.links("README.md", "okf:platform/secrets"), [])


if __name__ == "__main__":
    unittest.main()
