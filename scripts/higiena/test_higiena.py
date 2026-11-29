#!/usr/bin/env python3
"""Tests of scripts/higiena/higiena (HOM-405). Run: python3 scripts/higiena/test_higiena.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("higiena", os.path.join(HERE, "higiena"))
_spec = importlib.util.spec_from_loader("higiena", _loader)
h = importlib.util.module_from_spec(_spec)
_loader.exec_module(h)

BLOCK = "\n".join("value_%d = compute_something(%d, other)" % (i, i) for i in range(8)) + "\n"


class Duplicates(unittest.TestCase):
    def test_shared_block_in_two_files(self):
        files = {"scripts/a/x.py": "import os\n" + BLOCK, "deploy/b/y.py": "# y\n" + BLOCK + "z()\n"}
        out = h.duplicates(files)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["rodzaj"], "duplikat")
        self.assertEqual(out[0]["gdzie"], ["deploy/b/y.py:2", "scripts/a/x.py:2"])
        self.assertIn("~8", out[0]["opis"])

    def test_identical_mirror_tests_and_out_of_scope_skipped(self):
        files = {"scripts/smoke/s.py": BLOCK, "deploy/smoke/s.py": BLOCK,
                 "scripts/a/test_x.py": "x = 1\n" + BLOCK, ".claude/hooks/h.py": "y = 2\n" + BLOCK,
                 "docs/a.md": BLOCK}
        self.assertEqual(h.duplicates(files), [])

    def test_short_or_comment_lines_do_not_count(self):
        short = "\n".join(["x = 1", "# a long comment line here", "", "fi"] * 5)
        self.assertEqual(h.duplicates({"scripts/a.sh": short, "deploy/b.sh": short}), [])

    def test_shebang_file_without_extension_is_code(self):
        files = {"scripts/agent/tool": "#!/usr/bin/env python3\n" + BLOCK,
                 "deploy/x/other.py": BLOCK}
        self.assertEqual(len(h.duplicates(files)), 1)


class Unused(unittest.TestCase):
    def test_named_file_is_used_unnamed_is_not(self):
        files = {"deploy/x/manifest.json": '{"src": "run.sh"}', "deploy/x/run.sh": "echo",
                 "deploy/x/orphan.sh": "echo", "deploy/x/README.md": "x",
                 "scripts/a/test_q.py": "", "docs/z.md": "nothing"}
        out = h.unused(files)
        self.assertEqual([c["gdzie"] for c in out], [["deploy/x/orphan.sh"]])

    def test_python_module_imported_by_stem(self):
        files = {"deploy/p/helper.py": "x = 1", "deploy/p/main.py": "from helper import x\n",
                 "deploy/p/README.md": "main.py"}
        self.assertEqual(h.unused(files), [])

    def test_stem_alone_is_not_a_reference_for_other_files(self):
        files = {"scripts/q/report.sh": "echo", "docs/a.md": "the report is weekly"}
        self.assertEqual(len(h.unused(files)), 1)


class Stale(unittest.TestCase):
    def test_past_date_only(self):
        card = "---\ntype: Module\nstale_after: %s\n---\n# x\n"
        files = {".ai/okf/old.md": card % "2026-01-01T00:00:00Z", ".ai/okf/new.md": card % "2027-01-01",
                 ".ai/cezar/services/s/card.md": card % "'2026-05-01'", "docs/old.md": card % "2020-01-01",
                 ".ai/okf/none.md": "# no frontmatter\n"}
        out = h.stale_cards(files, dt.date(2026, 11, 23))
        self.assertEqual([c["gdzie"][0] for c in out],
                         [".ai/cezar/services/s/card.md", ".ai/okf/old.md"])


class Names(unittest.TestCase):
    FILES = {
        ".ai/cezar/services/a/card.md": "# A\n## Glossary\n- **Takeover** („przejęcie”): a voice "
        "command executed by Claude\n- noc: one nightly backup run of the chain\n## Do\n- x: y\n",
        ".ai/cezar/services/b/card.md": "# B\n## Glossary\n- przejęcie: a voice command executed by "
        "Claude through HA\n- kolejka: nightly backup chain single run record\n",
        ".ai/cezar/domains/d.yaml": "domain: d\nglossary:\n  noc: the darkness between dusk and dawn "
        "outdoors\n  sesja: a session\nservices: []\n",
    }

    def test_parse(self):
        g = h.glossary(self.FILES)
        self.assertIn(("services/a", "takeover", {"przejęcie"}, "a voice command executed by Claude"), g)
        self.assertIn(("domains/d", "sesja", set(), "a session"), g)
        self.assertNotIn("x", [t for _, t, _, _ in g])  # outside ## Glossary

    def test_conflicts(self):
        out = h.names(h.glossary(self.FILES))
        opis = [c["opis"] for c in out]
        self.assertIn("ten sam termin „noc”, różne znaczenia", opis)
        # takeover has the alias przejęcie: the same concept named consistently, not a conflict
        self.assertFalse(any("takeover" in o for o in opis))
        self.assertTrue(any("„noc” i „kolejka”" in o for o in opis), opis)


class Result(unittest.TestCase):
    def test_parse_result(self):
        good = 'dropped x: mirror\nHYGIENE: 1 of 2 kept\n```json\n[{"rodzaj": "duplikat", ' \
               '"gdzie": ["a.py:1"], "opis": "o"}]\n```'
        self.assertEqual(h.parse_result(good)[0]["gdzie"], ["a.py:1"])
        self.assertEqual(h.parse_result("HYGIENE: 0 of 3 kept\n```json\n[]\n```"), [])
        self.assertIsNone(h.parse_result("no marker\n```json\n[]\n```"))
        self.assertIsNone(h.parse_result("HYGIENE: x\n```json\n{bad\n```"))
        self.assertIsNone(h.parse_result('HYGIENE: x\n```json\n[{"opis": "no kind"}]\n```'))

    def test_issue_text(self):
        t = h.issue_text("2026-11-23-abc1234", "run1", [
            {"rodzaj": "nazwy", "gdzie": ["services/a: noc"], "opis": "o", "propozycja": "p"},
            {"rodzaj": "duplikat", "gdzie": ["a.py:1", "b.py:2"], "opis": "d"}], 5)
        self.assertLess(t.index("Zduplikowana logika (1)"), t.index("Sprzeczne nazwy pojęć (1)"))
        self.assertIn("`a.py:1`, `b.py:2`: d", t)
        self.assertIn("Propozycja: p", t)
        self.assertIn("## Kryteria akceptacji", t)
        self.assertIn("2 of 5 candidates", t)

    def test_build_task(self):
        t = h.build_task("s", "f" * 40, [{"rodzaj": "nazwy", "gdzie": ["x"], "opis": "o"}])
        self.assertTrue(t.startswith("Skan: s\nHead: " + "f" * 40 + "\nKandydaci: 1\n\n```json\n"))


class Due(unittest.TestCase):
    NOW = dt.datetime(2026, 11, 23, 7, 10, tzinfo=dt.timezone.utc)

    def test_rules(self):
        self.assertTrue(h.due({}, self.NOW, None)[0])
        week = (self.NOW - dt.timedelta(days=7)).isoformat()
        self.assertTrue(h.due({"ostatni": week}, self.NOW, 0)[0])
        two = (self.NOW - dt.timedelta(days=2)).isoformat()
        self.assertFalse(h.due({"ostatni": two}, self.NOW, 9)[0])
        self.assertTrue(h.due({"ostatni": two}, self.NOW, 10)[0])
        self.assertFalse(h.due({"ostatni": two}, self.NOW, None)[0])


class Cykl(unittest.TestCase):
    """The cycle with every outside effect replaced."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.calls = []
        self.ledger_keys = set()
        self.saved = {}
        patch = {
            "STAN": os.path.join(self.tmp.name, "higiena.json"),
            "SILNIK": "cezar",  # HOM-728: Orca is the default; these tests pin Cezar
            "merged_since": lambda iso: 0,
            "load_files": lambda: {},
            "head_sha": lambda: "abcdef1234567890" + "0" * 24,
            "scan": lambda files, today: list(self.cands),
            "cezar": self.fake_cezar,
            "find_run": lambda rid, silnik="cezar": self.cur,
            "run_text": lambda rid, silnik="cezar", run=None: self.text,
            "create_issue": self.fake_issue,
            "ledger": self.fake_ledger,
            "reported": lambda skan: skan in self.ledger_keys,
        }
        for k, v in patch.items():
            self.saved[k] = getattr(h, k)
            setattr(h, k, v)
        self.cands, self.cur, self.text = [], None, ""

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(h, k, v)
        self.tmp.cleanup()

    def fake_cezar(self, method, path, body=None):
        self.calls.append(("cezar", method, path, body))
        return json.dumps({"id": "run-1"})

    def fake_issue(self, title, body, key):
        self.calls.append(("issue", title))
        self.keys = getattr(self, "keys", []) + [key]
        return "HOM-999"

    def fake_ledger(self, skan, **data):
        self.calls.append(("ledger", skan, data))
        self.ledger_keys.add(skan)

    def state(self):
        with open(h.STAN) as f:
            return json.load(f)

    def test_default_engine_is_orca(self):
        """HOM-728 A1: no engine variable → Orca; HOMELAB_SILNIK=cezar or HIGIENA_SILNIK=cezar → Cezar."""
        self.assertEqual(h.silnik({}), "orca")
        self.assertEqual(h.silnik({"HOMELAB_SILNIK": "cezar"}), "cezar")
        self.assertEqual(h.silnik({"HIGIENA_SILNIK": "cezar", "HOMELAB_SILNIK": "orca"}), "cezar")

    def test_orca_run_started_and_finished_on_orca(self):
        """HOM-659: with HIGIENA_SILNIK=orca the run starts in the Orca registry and the state
        remembers the engine, so the next cycle reads that run there."""
        self.cands = [{"rodzaj": "nieuzywany", "gdzie": ["deploy/x"], "opis": "o"}]
        started, seen = [], []
        old = (h.SILNIK, h.rejestr.start)
        h.SILNIK = "orca"
        h.rejestr.start = lambda wf, **kw: started.append((wf, kw)) or "0123456789ab"
        h.find_run = lambda rid, silnik="cezar": seen.append((rid, silnik)) or self.cur
        try:
            self.assertEqual(h.cykl(), 0)
        finally:
            h.SILNIK, h.rejestr.start = old
        self.assertEqual(started[0][0], "higiena")
        self.assertTrue(started[0][1]["task"].startswith("Skan: "))
        self.assertEqual((self.state()["run"], self.state()["silnik"]), ("0123456789ab", "orca"))
        self.assertEqual(self.calls, [])  # no Cezar call
        self.cur = {"id": "0123456789ab", "status": "done"}
        self.text = 'HYGIENE: 1 of 1 kept\n```json\n[{"rodzaj": "nieuzywany", "gdzie": ["deploy/x"], "opis": "o"}]\n```'
        self.assertEqual(h.cykl(), 0)
        self.assertEqual(seen[-1], ("0123456789ab", "orca"))
        self.assertEqual([c[0] for c in self.calls], ["issue", "ledger"])

    def test_orca_missing_run_is_none_local_and_http(self):
        find = self.saved["find_run"]
        old = h.rejestr.run
        try:
            for msg in ("no single Orca run matches 'x'", "orca-rejestr GET /runs/x: HTTP 404 {}"):
                def gone(rid, msg=msg):
                    raise h.rejestr.RejestrError(msg)
                h.rejestr.run = gone
                self.assertIsNone(find("0123456789ab", "orca"))
            h.rejestr.run = lambda rid: (_ for _ in ()).throw(h.rejestr.RejestrError("HTTP 502"))
            with self.assertRaises(RuntimeError):
                find("0123456789ab", "orca")
        finally:
            h.rejestr.run = old

    def test_orca_run_text_from_agent_steps(self):
        run = {"id": "0123456789ab", "steps": [{"outputs": {"runner": "claude", "summary": "HYGIENE: 0 of 1 kept\n```json\n[]\n```"}}]}
        self.assertTrue(self.saved["run_text"]("0123456789ab", "orca", run).startswith("HYGIENE: 0 of 1"))

    def test_no_candidates_event_only(self):
        self.assertEqual(h.cykl(), 0)
        kinds = [c[0] for c in self.calls]
        self.assertEqual(kinds, ["ledger"])
        self.assertEqual(self.calls[0][2]["potwierdzone"], 0)
        self.assertNotIn("issue", self.calls[0][2])
        self.assertIn("ostatni", self.state())

    def test_candidates_start_run_then_report(self):
        self.cands = [{"rodzaj": "nieuzywany", "gdzie": ["deploy/x"], "opis": "o"}]
        self.assertEqual(h.cykl(), 0)
        c = self.calls[0]
        self.assertEqual((c[0], c[1], c[2]), ("cezar", "POST", "/runs"))
        self.assertEqual((c[3]["workflow"], c[3]["model"]), ("higiena", "sonnet"))
        st = self.state()
        self.assertEqual((st["run"], st["kandydaci"]), ("run-1", 1))
        # still running: nothing happens
        self.cur = {"id": "run-1", "status": "running"}
        self.assertEqual(h.cykl(), 0)
        self.assertEqual(len(self.calls), 1)
        # done with one confirmed: one issue, one event, state cleared
        self.cur = {"id": "run-1", "status": "done"}
        self.text = 'HYGIENE: 1 of 1 kept\n```json\n[{"rodzaj": "nieuzywany", "gdzie": ["deploy/x"], "opis": "o"}]\n```'
        self.assertEqual(h.cykl(), 0)
        kinds = [c[0] for c in self.calls]
        self.assertEqual(kinds, ["cezar", "issue", "ledger"])
        self.assertTrue(self.keys[0].startswith("higiena:"))
        ev = self.calls[-1][2]
        self.assertEqual((ev["issue"], ev["potwierdzone"], ev["run"]), ("HOM-999", 1, "run-1"))
        self.assertNotIn("run", self.state())
        # not due again the same day
        self.assertEqual(h.cykl(), 0)
        self.assertEqual(len(self.calls), 3)

    def test_done_none_confirmed_no_issue(self):
        h.save_state({"skan": "s1", "run": "run-1", "start": "2026-11-23T07:10:00+01:00",
                      "kandydaci": 3})
        self.cur = {"id": "run-1", "status": "done"}
        self.text = "HYGIENE: 0 of 3 kept\n```json\n[]\n```"
        self.assertEqual(h.cykl(), 0)
        self.assertEqual([c[0] for c in self.calls], ["ledger"])
        self.assertIsNone(self.calls[0][2]["issue"])

    def test_already_reported_no_duplicate(self):
        self.ledger_keys.add("s1")
        h.save_state({"skan": "s1", "run": "run-1", "start": "2026-11-23T07:10:00+01:00"})
        self.cur = {"id": "run-1", "status": "done"}
        self.text = 'HYGIENE: 1\n```json\n[{"rodzaj": "nazwy", "gdzie": ["x"], "opis": "o"}]\n```'
        self.assertEqual(h.cykl(), 0)
        self.assertEqual(self.calls, [])

    def test_failed_run_clears_state(self):
        h.save_state({"ostatni": "2026-11-01T07:10:00+01:00", "skan": "s1", "run": "run-1",
                      "start": "2026-11-23T07:10:00+01:00"})
        self.cur = {"id": "run-1", "status": "failed"}
        self.assertEqual(h.cykl(), 1)
        self.assertEqual(self.state(), {"ostatni": "2026-11-01T07:10:00+01:00"})
        self.assertEqual(self.calls, [])

    def test_limit_paused_run_waits(self):
        h.save_state({"skan": "s1", "run": "run-1", "start": "2026-11-23T07:10:00+01:00"})
        self.cur = {"id": "run-1", "status": "attention_required"}
        self.assertEqual(h.cykl(), 0)
        self.assertEqual(self.state()["run"], "run-1")

    def test_proba_starts_nothing(self):
        self.cands = [{"rodzaj": "nazwy", "gdzie": ["x"], "opis": "o"}]
        h.save_state({"ostatni": dt.datetime.now().astimezone().isoformat()})
        self.assertEqual(h.cykl(proba=True), 0)
        self.assertEqual(self.calls, [])


class Workflow(unittest.TestCase):
    def test_workflow_matches_script(self):
        root = os.path.dirname(os.path.dirname(HERE))
        with open(os.path.join(root, ".ai/cezar/workflows/higiena.yaml"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn("name: %s\n" % h.WORKFLOW, text)
        self.assertIn("model: %s\n" % h.MODEL, text)
        self.assertIn("HYGIENE: <kept> of <n> kept", text)
        for kind in h.LABELS:
            self.assertIn(kind, text)


if __name__ == "__main__":
    unittest.main()
