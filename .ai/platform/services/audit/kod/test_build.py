"""Tests for .ai/modules/homepage/kod/audyt-budowa/buduj.py (HOM-415)."""
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import buduj  # noqa: E402
import kafelki  # noqa: E402
import wdrozenia  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]


class CalendarTest(unittest.TestCase):
    def test_daily_time(self):
        r = buduj.parse_calendar("*-*-* 03:30:00")
        self.assertEqual(r["at"], [[3, 30]])
        self.assertIsNone(r["days"])

    def test_weekday(self):
        r = buduj.parse_calendar("Mon *-*-* 06:40")
        self.assertEqual(r["at"], [[6, 40]])
        self.assertEqual(len(r["days"]), 1)

    def test_every(self):
        r = buduj.parse_calendar("*:00/15")
        self.assertEqual(r["every"], 15)

    def test_unknown(self):
        self.assertIsNone(buduj.parse_calendar("hourly"))

    def test_span(self):
        self.assertEqual(buduj.parse_span("15min"), 15)
        self.assertEqual(buduj.parse_span("2h"), 120)
        self.assertEqual(buduj.parse_span("900s"), 15)
        self.assertIsNone(buduj.parse_span("soon"))


class PagesTest(unittest.TestCase):
    """The small audit pages (HOM-422)."""

    @classmethod
    def setUpClass(cls):
        # the built pages (FreshnessTest proves they match the sources)
        import json
        import re
        cls.pages = []
        for f in sorted((ROOT / ".ai/modules/homepage/kod/audyt").glob("*.html")):
            m = re.search(r'<script id="dane" type="application/json">(.*?)</script>', f.read_text(encoding="utf-8"), re.S)
            if m:
                cls.pages.append(json.loads(m.group(1).replace("<\\/", "</")))
        assert len(cls.pages) >= 6, "audit pages missing"

    def test_intro_has_two_or_three_sentences(self):
        import strony
        for p in self.pages:
            texts = [(p["plik"], p["opis"])] + [(k, v["opis"]) for k, v in (p.get("warianty") or {}).items()]
            for name, text in texts:
                self.assertIn(strony.sentences(text), (2, 3), f"{name}: {text}")

    def test_every_page_has_a_diagram(self):
        for p in self.pages:
            self.assertTrue(p.get("diagramy"), p["plik"])
            for v in (p.get("warianty") or {}).values():
                self.assertTrue(v.get("diagramy"), v["tytul"])

    def test_case_links_point_to_variants(self):
        cases = next(p for p in self.pages if p["plik"] == "przypadki.html")
        for sub in cases["podstrony"]:
            name, _, cid = sub["plik"].partition("#")
            self.assertEqual(name, "przypadki.html")
            self.assertIn(cid, cases["warianty"])

    def test_every_page_file_is_deployed(self):
        import json
        manifest = json.loads((ROOT / ".ai/modules/homepage/kod/manifest.json").read_text(encoding="utf-8"))
        srcs = {f["src"] for f in manifest["files"]}
        for f in sorted((ROOT / ".ai/modules/homepage/kod/audyt").rglob("*")):
            if f.is_file():
                self.assertIn(f.relative_to(ROOT / ".ai/modules/homepage/kod").as_posix(), srcs)
        self.assertLessEqual(len(manifest["files"]), 40)  # pve-op MAX_FILES


class EscapeTest(unittest.TestCase):
    def test_msg_has_no_statement_separators(self):
        import strony
        out = strony.msg("a; b #1\nc")
        self.assertNotIn(";", out.replace("#35;", ""))
        self.assertNotIn("\n", out)

    def test_quote(self):
        import strony
        self.assertEqual(strony.q('a "b"'), "a #quot;b#quot;")


class MermaidTest(unittest.TestCase):
    def test_vendored_parts_match_pin(self):
        import mermaid
        self.assertEqual(mermaid.check(mermaid.load_pin()), [])

    def test_split_round_trip(self):
        import json
        import mermaid
        text = "x" * 2_000_000 + "ż\"\\"
        chunks = mermaid.split(text)
        self.assertEqual("".join(chunks), text)
        self.assertTrue(all(len(json.dumps(c, ensure_ascii=False).encode()) < mermaid.MAX_PART for c in chunks))

    def test_render_inserts_script_tags(self):
        import strony
        out = strony.render([{"plik": "a.html", "tytul": "A"}], {}, "__DANE__<!--__MERMAID__-->", "<s>")
        self.assertTrue(out["a.html"].endswith("<s>"))


class TileMapTest(unittest.TestCase):
    """The tile map on „Panel Homepage” follows services.yaml (HOM-447)."""

    SERVICES = "# c\n- Stan:\n    - Audyt:\n        href: x\n    # - Stary:\n- Hosty:\n    - \"CT 101\":\n"
    SETTINGS = "title: x\nlayout:\n  Stan:\n    tab: Start\n  Hosty:\n    style: row\n    tab: Infra\nother:\n  Z:\n    tab: no\n"

    def test_parse(self):
        self.assertEqual(kafelki.tiles(self.SERVICES), [("Stan", "Audyt"), ("Hosty", "CT 101")])
        self.assertEqual(kafelki.tabs(self.SETTINGS), {"Stan": "Start", "Hosty": "Infra"})

    def test_rows_in_panel_order(self):
        rows = kafelki.rows({"Hosty / CT 101": ["b"], "Stan / Audyt": ["a"]}, self.SERVICES, self.SETTINGS)
        self.assertEqual(rows, [["Start", "Stan", "Audyt", "a"], ["Infra", "Hosty", "CT 101", "b"]])

    def test_drift_stops_the_build(self):
        with self.assertRaises(SystemExit) as e:
            kafelki.rows({"Stan / Audyt": ["a"], "Stan / Stary": ["x"]}, self.SERVICES, self.SETTINGS)
        self.assertIn("„Hosty / CT 101” has no entry", str(e.exception))
        self.assertIn("„Stan / Stary” is not a tile", str(e.exception))

    def test_real_config_matches_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("no PyYAML (CI has it)")
        services = yaml.safe_load(kafelki.SERVICES.read_text(encoding="utf-8"))
        want = [(g, t) for grp in services for g, ts in grp.items() for item in ts for t in item]
        self.assertEqual(kafelki.tiles(kafelki.SERVICES.read_text(encoding="utf-8")), want)
        layout = yaml.safe_load(kafelki.SETTINGS.read_text(encoding="utf-8"))["layout"]
        self.assertEqual(kafelki.tabs(kafelki.SETTINGS.read_text(encoding="utf-8")),
                         {g: v["tab"] for g, v in layout.items() if "tab" in v})

    def test_page_lists_every_tile(self):
        PagesTest.setUpClass()
        page = [p for p in PagesTest.pages if p.get("tytul") == "Panel Homepage"][0]
        table = page["tabele"][0]
        tiles = kafelki.tiles(kafelki.SERVICES.read_text(encoding="utf-8"))
        self.assertEqual([tuple(r[1:3]) for r in table["wiersze"]], tiles)


class FreshnessTest(unittest.TestCase):
    def test_page_is_up_to_date(self):
        r = subprocess.run([sys.executable, str(Path(buduj.__file__)), "--sprawdz"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class WdrozeniaTest(unittest.TestCase):
    def test_example_paths_exist(self):
        """Every example path shown on the page exists (HOM-580 review: the page names them as files)."""
        data = json.loads((ROOT / ".ai/modules/homepage/kod/audyt-budowa/wdrozenia.json").read_text(encoding="utf-8"))
        missing = [s["przyklad"] for s in data["sciezki"] if not (ROOT / s["przyklad"]).exists()]
        self.assertEqual(missing, [])

    def test_component_rollback_follows_pve_op(self):
        """HOM-581: the Wycofanie lamp of a component turns ok only once pve-op has deploy-rollback."""
        import wdrozenia
        policy = {"apps": {"stacks": []}, "deploy": {"components": ["bramka", "glances"]}}
        am = type("Am", (), {"classify": staticmethod(lambda p: "C")})
        for has, want in ((False, ("czesc", "czesc")), (True, ("ok", "czesc"))):
            with mock.patch.object(wdrozenia, "_deploy_rollback", return_value=has):
                rows = [wdrozenia.wiersz(n, policy, {"bramka": 5}, am, set())
                        for n in ("bramka", "glances")]
            self.assertEqual(tuple(r["lampy"][2]["stan"] for r in rows), want)



class ResolverTest(unittest.TestCase):
    """HOM-1153: stack paths come from .ai/platform/services/smoke/kod/stosy.py."""

    def test_a1_paths_of_today(self):
        kod = {}  # moved units, first root wins (HOM-1258, HOM-1677)
        for root in (".ai/modules", ".ai/platform/engine", ".ai/platform/services", ".ai/infra/updates", ".ai/infra/compute"):
            for p in sorted(ROOT.glob(f"{root}/*/kod")):
                if p.is_dir() and wdrozenia.ma_pliki(p):
                    kod.setdefault(p.parent.name, p)
        self.assertGreater(len(kod), 20)
        names = sorted({p.name for p in (ROOT / "deploy").glob("*") if p.is_dir() and wdrozenia.ma_pliki(p)} | set(kod))
        want = [(n, kod.get(n, ROOT / "deploy" / n)) for n in names]
        self.assertEqual(list(wdrozenia.katalogi(ROOT).items()), want)
        old = [p.relative_to(ROOT).as_posix() for pat in ("*.timer", "*.timer.conf", "*-time.conf")
               for p in sorted(f for _, d in want for f in d.glob(f"**/{pat}"))]  # moved units too (HOM-1686)
        self.assertEqual([p.relative_to(ROOT).as_posix() for p in buduj.timer_files()], old)

    def test_leftover_pycache_dir_is_not_a_stack(self):  # HOM-1365 A1
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("deploy/app/manifest.json", "deploy/x/__pycache__/a.pyc", "deploy/x/lib/__pycache__/b.pyc"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("{}", encoding="utf-8")
            self.assertEqual(list(wdrozenia.katalogi(root)), ["app"])

    def test_a2_new_place(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, text in {
                    ".ai/platform/services/pve-op/kod/policy.toml": '[apps]\nstacks = ["app"]\n[deploy]\ncomponents = ["comp"]\n',
                    ".ai/platform/services/pve-op/kod/pve-op": "",
                    ".ai/modules/homepage/kod/config/services.yaml": "",
                    "deploy/app/manifest.json": '{"ct": "999"}',
                    ".ai/modules/app/kod/manifest.json": '{"ct": "101"}',
                    ".ai/modules/app/kod/docker-compose.yml": "",
                    ".ai/modules/comp/kod/manifest.json": '{"targets": ["pve"]}',
                    ".ai/modules/comp/kod/a.timer": "OnCalendar=*-*-* 03:30\n",
                    ".ai/modules/comp/kod/b.timer": "[Timer]\nOnBootSec=3min\n",
                    ".ai/modules/karta/card.md": ""}.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")
            with mock.patch.object(buduj, "ROOT", root), mock.patch.object(wdrozenia, "ROOT", root):
                entries = buduj.timer_entries({})
                self.assertEqual([e["source"] for e in entries], [".ai/modules/comp/kod/a.timer", ".ai/modules/comp/kod/b.timer"])
                self.assertEqual(entries[1]["when"], "po starcie +3min")
                self.assertEqual(buduj.deploy_components()[0], ["comp"])
                rows = {r[0]: r for r in buduj.coverage({})["rows"]}
                self.assertEqual(sorted(rows), ["app", "comp", "homepage", "pve-op"])
                self.assertEqual((rows["app"][3], rows["app"][5]), ("app-deploy (CT 101)", "Renovate + WUD"))
                seen = []
                am = type("Am", (), {"classify": staticmethod(lambda p: seen.append(p) or "B")})
                policy = {"apps": {"stacks": ["app"]}, "deploy": {"components": []}}
                self.assertEqual(wdrozenia.wiersz("app", policy, {}, am, set())["gdzie"], "CT 101")
                self.assertEqual(seen, [".ai/modules/app/kod/plik"])


if __name__ == "__main__":
    unittest.main()
