"""Tests for .ai/platform/services/audit/kod/build.py (HOM-415)."""
import json
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build  # noqa: E402
import deployments  # noqa: E402
import tiles  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent


class CalendarTest(unittest.TestCase):
    def test_daily_time(self):
        r = build.parse_calendar("*-*-* 03:30:00")
        self.assertEqual(r["at"], [[3, 30]])
        self.assertIsNone(r["days"])

    def test_weekday(self):
        r = build.parse_calendar("Mon *-*-* 06:40")
        self.assertEqual(r["at"], [[6, 40]])
        self.assertEqual(len(r["days"]), 1)

    def test_every(self):
        r = build.parse_calendar("*:00/15")
        self.assertEqual(r["every"], 15)

    def test_unknown(self):
        self.assertIsNone(build.parse_calendar("hourly"))

    def test_span(self):
        self.assertEqual(build.parse_span("15min"), 15)
        self.assertEqual(build.parse_span("2h"), 120)
        self.assertEqual(build.parse_span("900s"), 15)
        self.assertIsNone(build.parse_span("soon"))


class PagesTest(unittest.TestCase):
    """The small audit pages (HOM-422)."""

    @classmethod
    def setUpClass(cls):
        # the built pages (FreshnessTest proves they match the sources)
        import json
        import re
        cls.pages = []
        for f in sorted((ROOT / ".ai/platform/services/audit/kod/www").glob("*.html")):
            m = re.search(r'<script id="dane" type="application/json">(.*?)</script>', f.read_text(encoding="utf-8"), re.S)
            if m:
                cls.pages.append(json.loads(m.group(1).replace("<\\/", "</")))
        assert len(cls.pages) >= 6, "audit pages missing"

    def test_intro_has_two_or_three_sentences(self):
        import pages
        for p in self.pages:
            texts = [(p["plik"], p["opis"])] + [(k, v["opis"]) for k, v in (p.get("warianty") or {}).items()]
            for name, text in texts:
                self.assertIn(pages.sentences(text), (2, 3), f"{name}: {text}")

    def test_every_page_has_a_diagram(self):
        for p in self.pages:
            self.assertTrue(p.get("diagramy"), p["plik"])
            for v in (p.get("warianty") or {}).values():
                self.assertTrue(v.get("diagramy"), v["tytul"])

    def test_case_links_point_to_variants(self):
        cases = next(p for p in self.pages if p["plik"] == "cases.html")
        for sub in cases["podstrony"]:
            name, _, cid = sub["plik"].partition("#")
            self.assertEqual(name, "cases.html")
            self.assertIn(cid, cases["warianty"])

    def test_every_page_file_is_deployed(self):
        import json
        manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
        srcs = {f["src"] for f in manifest["files"]}
        for f in sorted((ROOT / ".ai/platform/services/audit/kod/www").rglob("*")):
            if f.is_file():
                self.assertIn(f.relative_to(HERE).as_posix(), srcs)
        self.assertLessEqual(len(manifest["files"]), 40)  # pve-op MAX_FILES


class EscapeTest(unittest.TestCase):
    def test_msg_has_no_statement_separators(self):
        import pages
        out = pages.msg("a; b #1\nc")
        self.assertNotIn(";", out.replace("#35;", ""))
        self.assertNotIn("\n", out)

    def test_quote(self):
        import pages
        self.assertEqual(pages.q('a "b"'), "a #quot;b#quot;")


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
        import pages
        out = pages.render([{"plik": "a.html", "tytul": "A"}], {}, "__DANE__<!--__MERMAID__-->", "<s>")
        self.assertTrue(out["a.html"].endswith("<s>"))


class TileMapTest(unittest.TestCase):
    """The tile map on „Panel Homepage” follows services.yaml (HOM-447)."""

    SERVICES = "# c\n- Stan:\n    - Audyt:\n        href: x\n    # - Stary:\n- Hosty:\n    - \"CT 101\":\n"
    SETTINGS = "title: x\nlayout:\n  Stan:\n    tab: Start\n  Hosty:\n    style: row\n    tab: Infra\nother:\n  Z:\n    tab: no\n"

    def test_parse(self):
        self.assertEqual(tiles.tiles(self.SERVICES), [("Stan", "Audyt"), ("Hosty", "CT 101")])
        self.assertEqual(tiles.tabs(self.SETTINGS), {"Stan": "Start", "Hosty": "Infra"})

    def test_rows_in_panel_order(self):
        rows = tiles.rows({"Hosty / CT 101": ["b"], "Stan / Audyt": ["a"]}, self.SERVICES, self.SETTINGS)
        self.assertEqual(rows, [["Start", "Stan", "Audyt", "a"], ["Infra", "Hosty", "CT 101", "b"]])

    def test_drift_stops_the_build(self):
        with self.assertRaises(SystemExit) as e:
            tiles.rows({"Stan / Audyt": ["a"], "Stan / Stary": ["x"]}, self.SERVICES, self.SETTINGS)
        self.assertIn("„Hosty / CT 101” has no entry", str(e.exception))
        self.assertIn("„Stan / Stary” is not a tile", str(e.exception))

    def test_real_config_matches_yaml(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("no PyYAML (CI has it)")
        services = yaml.safe_load(tiles.SERVICES.read_text(encoding="utf-8"))
        want = [(g, t) for grp in services for g, ts in grp.items() for item in ts for t in item]
        self.assertEqual(tiles.tiles(tiles.SERVICES.read_text(encoding="utf-8")), want)
        layout = yaml.safe_load(tiles.SETTINGS.read_text(encoding="utf-8"))["layout"]
        self.assertEqual(tiles.tabs(tiles.SETTINGS.read_text(encoding="utf-8")),
                         {g: v["tab"] for g, v in layout.items() if "tab" in v})

    def test_page_lists_every_tile(self):
        PagesTest.setUpClass()
        page = [p for p in PagesTest.pages if p.get("tytul") == "Panel Homepage"][0]
        table = page["tabele"][0]
        want = tiles.tiles(tiles.SERVICES.read_text(encoding="utf-8"))
        self.assertEqual([tuple(r[1:3]) for r in table["wiersze"]], want)


class FreshnessTest(unittest.TestCase):
    def test_page_is_up_to_date(self):
        r = subprocess.run([sys.executable, str(Path(build.__file__)), "--sprawdz"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class WdrozeniaTest(unittest.TestCase):
    def test_example_paths_exist(self):
        """Every example path shown on the page exists (HOM-580 review: the page names them as files)."""
        data = json.loads((ROOT / ".ai/platform/services/audit/kod/deployments.json").read_text(encoding="utf-8"))
        missing = [s["przyklad"] for s in data["sciezki"] if not (ROOT / s["przyklad"]).exists()]
        self.assertEqual(missing, [])

    def test_component_rollback_follows_pve_op(self):
        """HOM-581: the Wycofanie lamp of a component turns ok only once pve-op has deploy-rollback."""
        import deployments
        policy = {"apps": {"stacks": []}, "deploy": {"components": ["bramka", "glances"]}}
        am = type("Am", (), {"classify": staticmethod(lambda p: "C")})
        for has, want in ((False, ("czesc", "czesc")), (True, ("ok", "czesc"))):
            with mock.patch.object(deployments, "_deploy_rollback", return_value=has):
                rows = [deployments.wiersz(n, policy, {"bramka": 5}, am, set())
                        for n in ("bramka", "glances")]
            self.assertEqual(tuple(r["lampy"][2]["stan"] for r in rows), want)


    def test_a1_nop_smoke_is_no_check(self):
        """HOM-2015 A1: a smoke that can only SKIP gives no green control and no rollback after smoke."""
        import deployments
        import smoke
        am = type("Am", (), {"classify": staticmethod(lambda p: "B")})
        nop = [("NOP: nic do sprawdzenia", None)]
        for kind, name in (("komponent", "iphone-kopia"), ("stos", "jellyfin")):
            policy = {"apps": {"stacks": []}, "deploy": {"components": []}}
            policy["apps" if kind == "stos" else "deploy"]["stacks" if kind == "stos" else "components"] = [name]
            with mock.patch.dict(smoke.STACKS, {name: nop}), \
                    mock.patch.object(deployments, "_deploy_rollback", return_value=True):
                _, smk, wyc, _, _ = deployments.wiersz(name, policy, deployments._smoke_stacks(), am, set())["lampy"]
            self.assertEqual(smk, {"stan": "brak", "tekst": "brak"}, kind)
            self.assertEqual(wyc["stan"], "czesc", kind)
            self.assertNotIn("smoke", wyc["tekst"], kind)


    def page(self, files, smoke):
        """Rows of the page of a small repo: {label: row}."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel, text in {
                    ".ai/platform/services/pve-op/kod/policy.toml": '[apps]\nstacks = ["same"]\n[deploy]\ncomponents = []\n',
                    ".ai/platform/services/pve-op/kod/pve-op": "",
                    ".ai/platform/services/smoke/kod/smoke.py": 'STACKS = {"same": [("a", f)], "nop": [("NOP: b", f)]}\n',
                    ".ai/modules/same/kod/manifest.json": '{"ct": "101"}',
                    **files}.items():
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text(text, encoding="utf-8")
            am = type("Am", (), {"classify": staticmethod(lambda p: "B")})
            with mock.patch.object(deployments, "ROOT", root), \
                    mock.patch.object(deployments, "_smoke_stacks", return_value=smoke), \
                    mock.patch.object(deployments, "_automerge", return_value=am):
                return {r["nazwa"]: r for r in deployments.page()["wiersze"]}

    @staticmethod
    def unit(folder, smoke):
        return {f"{folder}/kod/README.md": "",
                f"{folder}/deploy-exception.yaml": "policy:\n  none: 'why not'\n  deployed_by: 'by hand'\n"
                f"smoke:\n  {smoke}\nrollback: {folder}/kod/README.md\n"}

    def test_exception_is_justified_not_green_not_missing(self):
        """HOM-2017: no check with a reason is neither "ok" nor "brak"; without a valid record it is "brak"."""
        part = ".ai/platform/engine/part"
        row = self.page(self.unit(part, "none: 'no process'"), {"same": 1})["part"]
        self.assertEqual(row["rodzaj"], "wyjątek")
        self.assertEqual(row["lampy"][1], {"stan": "uzas", "tekst": "brak kontroli, uzasadniony", "powod": "no process"})
        self.assertEqual([x["stan"] for x in row["lampy"]], ["uzas", "uzas", "czesc", "uzas", "ok"])
        self.assertEqual((row["gotowe"], row["braki"]), (False, False))
        covered = self.page(self.unit(part, "stack: same"), {"same": 2})["part"]
        self.assertEqual(covered["lampy"][1], {"stan": "ok", "tekst": "2 kontrole (same)"})
        for bad in ("none: ''", "stack: nop", "stack: gone"):
            row = self.page(self.unit(part, bad), {"same": 1, "nop": 0})["part"]
            self.assertEqual((row["rodzaj"], row["lampy"][1]["stan"], row["braki"]), ("ręczny", "brak", True), bad)

    def test_units_of_one_name_are_separate_rows(self):
        """HOM-2017: a compute unit named like a deployed module has its own row, record and lamps."""
        host = ".ai/infra/compute/same"
        rows = self.page(self.unit(host, "none: 'no process'"), {"same": 1})
        self.assertEqual((rows["same"]["rodzaj"], rows["same (infra/compute)"]["rodzaj"]), ("stos", "wyjątek"))
        rows = self.page({f"{host}/kod/x": ""}, {"same": 1})   # no record: the module's smoke is not its smoke
        row = rows["same (infra/compute)"]
        self.assertEqual((row["rodzaj"], row["lampy"][1]["stan"]), ("ręczny", "brak"))
        self.assertEqual(rows["same"]["lampy"][1]["stan"], "ok")


class ResolverTest(unittest.TestCase):
    """HOM-1153: stack paths come from .ai/platform/services/smoke/kod/stosy.py."""

    def test_a1_paths_of_today(self):
        kod = {}  # moved units, first root wins (HOM-1258, HOM-1677)
        for root in (".ai/modules", ".ai/platform/engine", ".ai/platform/services", ".ai/infra/updates", ".ai/infra/compute"):
            for p in sorted(ROOT.glob(f"{root}/*/kod")):
                if p.is_dir() and deployments.ma_pliki(p):
                    kod.setdefault(p.parent.name, p)
        self.assertGreater(len(kod), 20)
        names = sorted({p.name for p in (ROOT / "deploy").glob("*") if p.is_dir() and deployments.ma_pliki(p)} | set(kod))
        want = [(n, kod.get(n, ROOT / "deploy" / n)) for n in names]
        self.assertEqual(list(deployments.katalogi(ROOT).items()), want)
        old = [p.relative_to(ROOT).as_posix() for pat in ("*.timer", "*.timer.conf", "*-time.conf")
               for p in sorted(f for _, d in want for f in d.glob(f"**/{pat}"))]  # moved units too (HOM-1686)
        self.assertEqual([p.relative_to(ROOT).as_posix() for p in build.timer_files()], old)

    def test_leftover_pycache_dir_is_not_a_stack(self):  # HOM-1365 A1
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rel in ("deploy/app/manifest.json", "deploy/x/__pycache__/a.pyc", "deploy/x/lib/__pycache__/b.pyc"):
                (root / rel).parent.mkdir(parents=True, exist_ok=True)
                (root / rel).write_text("{}", encoding="utf-8")
            self.assertEqual(list(deployments.katalogi(root)), ["app"])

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
            with mock.patch.object(build, "ROOT", root), mock.patch.object(deployments, "ROOT", root):
                entries = build.timer_entries({})
                self.assertEqual([e["source"] for e in entries], [".ai/modules/comp/kod/a.timer", ".ai/modules/comp/kod/b.timer"])
                self.assertEqual(entries[1]["when"], "po starcie +3min")
                self.assertEqual(build.deploy_components()[0], ["comp"])
                rows = {r[0]: r for r in build.coverage({})["rows"]}
                self.assertEqual(sorted(rows), ["app", "comp", "homepage", "pve-op"])
                self.assertEqual((rows["app"][3], rows["app"][5]), ("app-deploy (CT 101)", "Renovate + WUD"))
                seen = []
                am = type("Am", (), {"classify": staticmethod(lambda p: seen.append(p) or "B")})
                policy = {"apps": {"stacks": ["app"]}, "deploy": {"components": []}}
                self.assertEqual(deployments.wiersz("app", policy, {}, am, set())["gdzie"], "CT 101")
                self.assertEqual(seen, [".ai/modules/app/kod/plik"])


if __name__ == "__main__":
    unittest.main()
