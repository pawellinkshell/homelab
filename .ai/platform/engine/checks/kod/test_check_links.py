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
        self.write("x/b.md", "# Tytuł\n\n## Druga część\n")
        self.assertEqual(self.links("x/a.md", "b.md#druga-część", "#tutaj", body="\n## Tutaj\n"), [])

    def test_missing_anchor_is_reported(self):
        # HOM-753 A1, A2
        self.write("x/b.md", "## Jest\n")
        self.assertEqual(self.links("x/a.md", "b.md#nie-ma", "#też-nie", "b.md#jest"), ["b.md#nie-ma", "#też-nie"])

    def test_polish_letters_are_kept_and_lowercased(self):
        # HOM-753 A2: the slug keeps Polish letters
        self.write("x/b.md", "## Łącze — Źródło i `app-deploy` (Tailscale)\n")
        ok = "b.md#łącze--źródło-i-app-deploy-tailscale"
        encoded = "b.md#%C5%82%C4%85cze--%C5%BAr%C3%B3d%C5%82o-i-app-deploy-tailscale"
        folded = "b.md#lacze--zrodlo-i-app-deploy-tailscale"
        self.assertEqual(self.links("x/a.md", ok, encoded, folded), [folded])

    def test_heading_markup_is_not_part_of_the_slug(self):
        # HOM-753 A1: the slug is made from the rendered text of the heading
        self.write("x/b.md", "## [Opis](https://example.org/x) **pasa** _drugiego_: a_b &amp; <b>c</b>  d ##\n")
        self.assertEqual(self.links("x/a.md", "b.md#opis-pasa-drugiego-a_b--c--d"), [])

    def test_html_id_is_an_anchor(self):
        # HOM-753 A1: explicit ids outside headings; the MkDocs `{ #id }` is none (HOM-1874)
        self.write("x/b.md", 'Akapit.\n{ #akapit }\n\n<a id="incydent-2026-11-06"></a>\n')
        self.assertEqual(self.links("x/a.md", "b.md#akapit", "b.md#incydent-2026-11-06"), ["b.md#akapit"])

    def test_duplicate_headings_get_github_suffix(self):
        # HOM-753 A2: GitHub numbers duplicates -1, -2
        self.write("deploy/x/README.md", "## Test\n## Test\n## Test\n## Z id { #moje }\n")
        self.assertEqual(
            self.links("README.md", "deploy/x/README.md#test", "deploy/x/README.md#test-1",
                       "deploy/x/README.md#test-2", "deploy/x/README.md#z-id--moje-",
                       "deploy/x/README.md#test_1", "deploy/x/README.md#moje"),
            ["deploy/x/README.md#test_1", "deploy/x/README.md#moje"])

    def test_link_in_code_block_is_skipped(self):
        # HOM-753 A2
        body = "```\n[t](#nie-ma)\n```\n~~~~md\n~~~\n[t](#też-nie)\n~~~~\n`[t](#w-linii)`\n"
        self.assertEqual(self.links("x/a.md", body=body), [])

    def test_heading_in_code_block_is_no_anchor(self):
        # HOM-753 A1
        self.write("x/b.md", "````md\n```\n## W bloku\n```\n````\n```bash\n# komentarz\n```\n## Po bloku\n")
        self.assertEqual(
            self.links("x/a.md", "b.md#w-bloku", "b.md#komentarz", "b.md#po-bloku"),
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
        self.assertEqual(self.dead(f"[a]({bad[0]}), zob. {ok[0]}. Adres `{bad[1]}`\n", "x/a.md"), bad[:2])

    def test_line_anchors_other_refs_and_repos_are_skipped(self):
        self.write("a.py", "x = 1\n")
        urls = (self.BLOB + "a.py#L10", check_links.GITHUB + "/blob/abc123/m.md#x",
                "https://github.com/inny/repo/blob/main/m.md#x", self.BLOB + "m.md")
        self.assertEqual(self.dead("\n".join(urls)), [])


class TestDocsRefs(AnchorCase):
    """HOM-1874: docs/ is gone, no tracked text file points at a page in it."""

    def dead(self, text, path="m/README.md"):
        self.write(path, text)
        return [e.split(": ", 1)[1].split(" ", 1)[0] for e in check_links.check_docs_refs(path)]

    def test_reference_to_a_removed_page_is_reported(self):
        url = check_links.GITHUB + "/blob/main/docs/b.md"
        self.assertEqual(self.dead("Opis w `docs/b.md`\n[t](../../docs/d/c.md#x)\n"),
                         ["docs/b.md", "../../docs/d/c.md"])
        self.assertEqual(self.dead("href: %s#x\n" % url, "config/services.yaml"), [url + "#x"])
        self.assertEqual(self.dead("# see docs/b.md\n", "kod/run.sh"), ["docs/b.md"])

    def test_other_paths_and_history_are_allowed(self):
        self.assertEqual(self.dead("no links to `docs/`; https://example.org/docs/b.md; x/docs/b.md; docs/a.png\n"), [])
        for path in ("kod/test_x.py", "knowledge/x/a.md", "kod/log.jsonl"):
            self.assertEqual(self.dead("docs/b.md\n", path), [], path)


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
