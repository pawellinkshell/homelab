#!/usr/bin/env python3
"""Tests for the Wiedza page generator (HOM-453): python3 .ai/modules/wiedza/kod/budowa/test_zbuduj.py"""
import datetime as dt
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zbuduj  # noqa: E402

NOW = dt.datetime(2026, 11, 20, tzinfo=dt.timezone.utc)


def card(domain, body, extra=""):
    return ("---\ntype: Module\ndescription: test card\n"
            f"domain: {domain}\ncode_refs: [deploy/x/**]\ndocs: []\n"
            "generated: {by: test/x, at: 2026-11-01T00:00:00Z}\n"
            "stale_after: 2027-01-01T00:00:00Z\n" + extra + "---\n" + body)


class Repo:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        for d in (".ai/okf", ".ai/domains/platform", ".ai/domains/home", ".ai/modules/svc"):
            os.makedirs(os.path.join(self.root, d))
        self.write(".ai/domains/platform/domena.yaml", "domain: platform\nname_pl: Platforma\n")
        self.write(".ai/domains/home/domena.yaml", "domain: home\nname_pl: Dom\n")

    def write(self, rel, text):
        with open(os.path.join(self.root, rel), "w", encoding="utf-8") as f:
            f.write(text)


class Markdown(unittest.TestCase):
    def test_blocks(self):
        md = "# T\n\n## Facts\n- a `x<y`\n  - nested\n- **b** [c](c.md)\n\n| h | i |\n|---|---|\n| 1 | 2 |\n\n```bash\necho <x>\n```\ntext *em*"
        out = zbuduj.markdown(md, ".ai/okf/a.md", {"c"})
        self.assertIn("<h2>T</h2>", out)
        self.assertIn("<h3>Facts</h3>", out)
        self.assertIn("<code>x&lt;y</code>", out)
        self.assertEqual(out.count("<ul>"), 2)
        self.assertIn('<a href="#karta=c" data-karta="c">c</a>', out)
        self.assertIn("<strong>b</strong>", out)
        self.assertIn("<th>h</th>", out)
        self.assertIn("<td>2</td>", out)
        self.assertIn('<pre class="jezyk-bash"><code>echo &lt;x&gt;</code></pre>', out)
        self.assertIn("<em>em</em>", out)

    def test_escapes_html(self):
        out = zbuduj.markdown("<script>alert(1)</script>", ".ai/okf/a.md", set())
        self.assertNotIn("<script>", out)

    def test_repo_link_goes_to_github(self):
        out = zbuduj.markdown("[r](../../docs/x.md#y)", ".ai/okf/a.md", set())
        self.assertIn(zbuduj.REPO_URL + "docs/x.md#y", out)
        self.assertIn('target="_blank"', out)

    def test_service_card_link(self):
        out = zbuduj.markdown("[s](../modules/svc/card.md)", ".ai/okf/a.md", {"modules/svc"})
        self.assertIn('data-karta="modules/svc"', out)


class Data(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        r = self.repo
        r.write(".ai/okf/a.md", card("platform", "# A\nSee [b](b.md) and [svc](../modules/svc/card.md).\n"))
        r.write(".ai/okf/b.md", card("home", "# B\nBack to [a](a.md).\n",
                                     "verified: [{by: owner/p, at: 2026-11-10T00:00:00Z}]\n"))
        r.write(".ai/okf/old.md", "---\ntype: Module\ndescription: old\nstatus: deprecated\n"
                                  "superseded_by: a\ndomain: platform\n"
                                  "generated: {by: test/x, at: 2026-01-01T00:00:00Z}\n---\n# Old\n")
        r.write(".ai/okf/stale.md", card("home", "# S\n[a](a.md)\n").replace("2027-01-01", "2026-11-01"))
        r.write(".ai/okf/quickstart.md", card("cross-cutting", "# Q\n[a](a.md) [b](b.md)\n"))
        r.write(".ai/modules/svc/card.md", card("platform", "# Svc\n[a](../../okf/a.md)\n"))
        self.data = zbuduj.build_data(r.root, NOW)
        self.cards = {k["id"]: k for k in self.data["karty"]}

    def tearDown(self):
        self.repo.tmp.cleanup()

    def edges(self, kind="link"):
        return {(e["z"], e["do"]) for e in self.data["krawedzie"] if e["rodzaj"] == kind}

    def test_nodes(self):
        self.assertEqual(set(self.cards), {"a", "b", "old", "stale", "quickstart", "modules/svc"})
        self.assertEqual(self.cards["a"]["domena"], "platform")
        self.assertEqual(self.cards["a"]["tytul"], "A")

    def test_edges_skip_cross_cutting(self):
        e = self.edges()
        self.assertIn(("a", "b"), e)
        self.assertIn(("a", "modules/svc"), e)
        self.assertIn(("modules/svc", "a"), e)
        self.assertFalse({x for x in e if x[0] == "quickstart"})

    def test_superseded_edge(self):
        self.assertEqual(self.edges("zastapiona"), {("old", "a")})

    def test_trust_and_stale(self):
        self.assertEqual(self.cards["b"]["zaufanie"], "verified")
        self.assertEqual(self.cards["a"]["zaufanie"], "unverified")
        self.assertEqual(self.cards["old"]["zaufanie"], "deprecated")
        self.assertTrue(self.cards["stale"]["przeterminowana"])
        self.assertFalse(self.cards["a"]["przeterminowana"])

    def test_domains(self):
        names = {d["id"]: d["nazwa"] for d in self.data["domeny"]}
        self.assertEqual(names["platform"], "Platforma")
        self.assertEqual(self.data["domeny"][-1]["id"], "cross-cutting")

    def test_page(self):
        with tempfile.TemporaryDirectory() as out:
            self.assertEqual(zbuduj.main(["--out", out, "--root", self.repo.root, "--sha", "abcdef123"]), 0)
            page = open(os.path.join(out, "index.html"), encoding="utf-8").read()
            health = open(os.path.join(out, "zdrowie"), encoding="utf-8").read()
        self.assertTrue(health.startswith("ok abcdef1 "))
        self.assertIn("karty=6", health)
        self.assertNotIn("__DANE__", page)
        self.assertNotRegex(page, r"(src|href)=\"https?://(?!github\.com/pawellinkshell)")
        blob = re.search(r'<script id="dane" type="application/json">(.*?)</script>', page, re.S).group(1)
        self.assertEqual(len(json.loads(blob)["karty"]), 6)

    def test_script_close_in_card_is_escaped(self):
        self.repo.write(".ai/okf/b.md", card("home", "# B\n`</script>` [a](a.md)\n"))
        with tempfile.TemporaryDirectory() as out:
            zbuduj.main(["--out", out, "--root", self.repo.root])
            page = open(os.path.join(out, "index.html"), encoding="utf-8").read()
        self.assertEqual(page.count("</script>"), 2)


class TierCards(unittest.TestCase):
    """HOM-901: cards of the modular monolith roots (.ai/infra/...) and okf: links."""

    def setUp(self):
        self.repo = Repo()
        r = self.repo
        os.makedirs(os.path.join(r.root, ".ai/infra/nodes/n"))
        r.write(".ai/okf/a.md", card("platform", "# A\n[n](../infra/nodes/n/card.md)\n"))
        os.makedirs(os.path.join(r.root, ".ai/infra/nodes/m"))
        r.write(".ai/infra/nodes/n/card.md", card("platform", "# N\n[m](okf:infra/nodes/m) [a](../../../okf/a.md)\n"))
        r.write(".ai/infra/nodes/m/card.md", card("platform", "# M\n[n](../n/card.md)\n"))
        self.data = zbuduj.build_data(r.root, NOW)
        self.cards = {k["id"]: k for k in self.data["karty"]}

    def tearDown(self):
        self.repo.tmp.cleanup()

    def test_tier_cards_are_nodes(self):
        self.assertIn("infra/nodes/n", self.cards)
        self.assertEqual(self.cards["infra/nodes/n"]["plik"], ".ai/infra/nodes/n/card.md")

    def test_tier_links_are_edges(self):
        e = {(x["z"], x["do"]) for x in self.data["krawedzie"] if x["rodzaj"] == "link"}
        self.assertIn(("infra/nodes/n", "infra/nodes/m"), e)  # okf: id
        self.assertIn(("infra/nodes/n", "a"), e)
        self.assertIn(("a", "infra/nodes/n"), e)
        self.assertIn(("infra/nodes/m", "infra/nodes/n"), e)


class RealRepo(unittest.TestCase):
    def test_repo_builds(self):
        data = zbuduj.build_data(zbuduj.okf.ROOT, NOW)
        self.assertGreater(len(data["karty"]), 20)
        ids = {k["id"] for k in data["karty"]}
        self.assertTrue(all(e["z"] in ids and e["do"] in ids for e in data["krawedzie"]))


if __name__ == "__main__":
    unittest.main()
