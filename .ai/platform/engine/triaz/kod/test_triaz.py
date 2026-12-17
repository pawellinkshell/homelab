#!/usr/bin/env python3
"""Tests of .ai/platform/engine/triaz/kod/triaz (HOM-673). Run: python3 .ai/platform/engine/triaz/kod/test_triaz.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("triaz", os.path.join(HERE, "triaz"))
_spec = importlib.util.spec_from_loader("triaz", _loader)
t = importlib.util.module_from_spec(_spec)
_loader.exec_module(t)

NOW = dt.datetime(2026, 11, 27, 6, 0, tzinfo=dt.timezone.utc)
OD = NOW - dt.timedelta(days=1)
TEAM = ["Bug", "Feature", "Improvement", "Pomysł", "Do sprawdzenia", "agent",
        "czeka-na-właściciela", "sieć", "backup", "lenovo-pve"]


def issue(ident, title, labels=(), priority=0, state=("Backlog", "backlog"), created=NOW,
          updated=NOW, desc=""):
    return {"identifier": ident, "title": title, "priority": priority, "description": desc,
            "labels": [{"name": n} for n in labels],
            "state": {"name": state[0], "type": state[1]},
            "createdAt": created.isoformat(), "updatedAt": updated.isoformat()}


OLD = NOW - dt.timedelta(days=30)


class Scope(unittest.TestCase):
    def test_new_issue_missing_fields(self):
        out = t.skanuj([issue("HOM-1", "Kopia zapasowa ASUS nie startuje", ["Bug"])], [], TEAM,
                       NOW, OD)
        self.assertEqual(len(out["ocena"]), 1)
        self.assertEqual(out["ocena"][0]["braki"], ["priorytet", "obszar"])

    def test_complete_issue_not_listed(self):
        out = t.skanuj([issue("HOM-1", "x", ["Bug", "backup"], priority=2)], [], TEAM, NOW, OD)
        self.assertEqual(out["ocena"], [])

    def test_old_issue_only_in_full_sweep(self):
        old = [issue("HOM-1", "stare zadanie", created=OLD)]
        self.assertEqual(t.skanuj(old, [], TEAM, NOW, OD)["ocena"], [])
        self.assertEqual(len(t.skanuj(old, [], TEAM, NOW, OD, pelny=True)["ocena"]), 1)

    def test_report_issue_skipped(self):
        out = t.skanuj([issue("HOM-674", "Triaż Linear — raporty")], [], TEAM, NOW, OD)
        self.assertEqual(out, {"ocena": [], "pewne": []})

    def test_area_labels_are_the_rest(self):
        self.assertEqual(t.area_labels(TEAM), ["backup", "lenovo-pve", "sieć"])


class Duplicates(unittest.TestCase):
    def test_similar_titles_paired_when_one_in_scope(self):
        a = issue("HOM-643", "Wdrożenie: nie udało się wdrożyć glos (#690)", ["Bug", "lenovo-pve"],
                  2)
        b = issue("HOM-644", "Wdrożenie: nie udało się wdrożyć smoke (#690)",
                  ["Bug", "lenovo-pve"], 2, created=OLD)
        out = t.skanuj([a, b], [], TEAM, NOW, OD)["ocena"]
        self.assertEqual([o["rodzaj"] for o in out], ["mozliwy-duplikat"])
        self.assertEqual([z["id"] for z in out[0]["zadania"]], ["HOM-643", "HOM-644"])

    def test_both_out_of_scope_not_paired(self):
        a = issue("HOM-1", "Wdrożenie glos nie udało", ["Bug", "sieć"], 2, created=OLD)
        b = issue("HOM-2", "Wdrożenie glos nie udało się", ["Bug", "sieć"], 2, created=OLD)
        self.assertEqual(t.skanuj([a, b], [], TEAM, NOW, OD)["ocena"], [])

    def test_unrelated_titles_not_paired(self):
        a = issue("HOM-1", "Gatus grupy według hosta", ["Bug", "sieć"], 2)
        b = issue("HOM-2", "Immich wdrożyć wersję", ["Bug", "sieć"], 2)
        self.assertEqual(t.skanuj([a, b], [], TEAM, NOW, OD)["ocena"], [])


class Certain(unittest.TestCase):
    def test_owner_label_on_closed(self):
        done = issue("HOM-659", "Orca 5/8", ["czeka-na-właściciela"], state=("Done", "completed"))
        out = t.skanuj([], [done], TEAM, NOW, OD)["pewne"]
        self.assertEqual(out[0]["rodzaj"], "etykieta-po-zamknieciu")

    def test_owner_label_on_closed_only_recent_unless_full(self):
        old = issue("HOM-10", "x", ["czeka-na-właściciela"], state=("Done", "completed"),
                    updated=OLD)
        self.assertEqual(t.skanuj([], [old], TEAM, NOW, OD)["pewne"], [])
        self.assertEqual(len(t.skanuj([], [old], TEAM, NOW, OD, pelny=True)["pewne"]), 1)

    def test_long_certain_section_is_one_line(self):
        pewne = [{"rodzaj": "etykieta-po-zamknieciu", "zadania": ["HOM-%d" % n], "tytul": "t",
                  "opis": "o"} for n in range(12)]
        body = t.report("2026-11-30", "pełny", pewne, [])
        self.assertIn("(12)", body)
        self.assertIn("- HOM-0, HOM-1,", body)
        self.assertNotIn("„t”", body)

    def test_stale_started(self):
        i = issue("HOM-5", "x", ["Bug", "sieć"], 2, state=("In Progress", "started"),
                  created=OLD, updated=NOW - dt.timedelta(days=9))
        out = t.skanuj([i], [], TEAM, NOW, OD)["pewne"]
        self.assertEqual([(o["rodzaj"], o["zadania"]) for o in out], [("zastoj", ["HOM-5"])])

    def test_agent_without_criteria(self):
        good = issue("HOM-6", "a", ["agent", "Bug", "sieć"], 2, desc="## Kryteria akceptacji\n* x")
        bad = issue("HOM-7", "b", ["agent", "Bug", "sieć"], 2, desc="zrób coś")
        out = t.skanuj([good, bad], [], TEAM, NOW, OD)["pewne"]
        self.assertEqual([o["zadania"] for o in out], [["HOM-7"]])


class Check(unittest.TestCase):
    def setUp(self):
        scan = t.skanuj([issue("HOM-1", "Kopia ASUS", ["Bug"])], [], TEAM, NOW, OD)
        self.task = t.task_text(scan, TEAM, "2026-11-27", OD, False)

    def test_valid(self):
        kept = [{"rodzaj": "uzupelnij", "zadania": ["HOM-1"], "priorytet": 2,
                 "etykiety": ["backup"], "propozycja": "Dodać obszar.", "powod": "Kopia."}]
        self.assertEqual(t.sprawdz(kept, self.task), [])

    def test_invented_label_and_issue(self):
        kept = [{"rodzaj": "uzupelnij", "zadania": ["HOM-9"], "etykiety": ["nowa"],
                 "propozycja": "x", "powod": "y"}]
        errs = t.sprawdz(kept, self.task)
        self.assertEqual(len(errs), 2)

    def test_empty_list_ok(self):
        self.assertEqual(t.sprawdz([], self.task), [])

    def test_malformed_items_are_errors_not_crashes(self):
        kept = ["HOM-1", {"rodzaj": "uzupelnij", "zadania": [["HOM-1"]], "propozycja": "x",
                          "powod": "y"},
                {"rodzaj": "uzupelnij", "zadania": ["HOM-1"], "etykiety": "backup",
                 "propozycja": "x", "powod": "y"},
                {"rodzaj": "uzupelnij", "zadania": ["HOM-1"], "etykiety": [["backup"]],
                 "propozycja": "x", "powod": "y"}]
        errs = t.sprawdz(kept, self.task)
        self.assertEqual(len(errs), 4)


class ExistingRun(unittest.TestCase):
    def test_adopts_the_days_run_from_the_registry(self):
        runs = [{"id": "old111", "workflow": "linear-triaz", "title": t.run_title("2026-11-26")},
                {"id": "rev222", "workflow": "pr-review", "title": t.run_title("2026-11-27")},
                {"id": "day333", "workflow": "linear-triaz", "title": t.run_title("2026-11-27")}]
        self.assertEqual(t.existing_run(runs, "2026-11-27"), "day333")

    def test_none_when_not_started(self):
        runs = [{"id": "old111", "workflow": "linear-triaz", "title": t.run_title("2026-11-26")}]
        self.assertIsNone(t.existing_run(runs, "2026-11-27"))


class Report(unittest.TestCase):
    def test_nothing_no_comment(self):
        self.assertIsNone(t.report("2026-11-27", "nowe", [], []))

    def test_sections_and_marker(self):
        kept = [{"rodzaj": "uzupelnij", "zadania": ["HOM-1"], "priorytet": 3,
                 "etykiety": ["backup"], "propozycja": "Uzupełnić.", "powod": "Dotyczy kopii."}]
        pewne = [{"rodzaj": "zastoj", "zadania": ["HOM-5"], "tytul": "x", "opis": "9 dni"}]
        body = t.report("2026-11-27", "nowe", pewne, kept)
        self.assertIn("### Do uzupełnienia (1)", body)
        self.assertIn("priorytet Medium; etykiety backup", body)
        self.assertIn("### Zastój (1)", body)
        self.assertTrue(body.endswith(t.marker("2026-11-27")))

    def test_failed_run_still_reports(self):
        body = t.report("2026-11-27", "nowe", [], [], "abc123", nieocenione=4)
        self.assertIn("4 kandydatów bez oceny", body)

    def test_result_from_answer(self):
        run = {"steps": [{"id": "triage", "outputs": {
            "runner": "claude", "summary": "TRIAGE: 0 of 1 kept\n```json\n[]\n```"}}]}
        kept, src = t.from_run(run)
        self.assertEqual(kept, [])
        self.assertIn("triage", src)
        self.assertIsNone(t.from_run({"steps": []})[0])

    def test_answer_parsing_takes_last_block(self):
        text = "drop HOM-2: fine\nTRIAGE: 1 of 2 kept\n```json\n[]\n```"
        self.assertEqual(t.kept_from_answer(text), [])


class Finish(unittest.TestCase):
    KEPT = [{"rodzaj": "uzupelnij", "zadania": ["HOM-1"], "priorytet": 3,
             "propozycja": "Ustawić priorytet.", "powod": "Dotyczy kopii."}]

    def run_finish(self, run, start=NOW):
        stan = {"run": "abc123", "dzien": "2026-11-27", "zakres": "nowe",
                "start": start.isoformat(), "kandydaci": 4,
                "pewne": [{"rodzaj": "zastoj", "zadania": ["HOM-5"], "tytul": "x", "opis": "9 dni"}]}
        posted, saved = [], []
        rc = t.finish(stan, NOW + dt.timedelta(hours=1), read_run=lambda _id: run,
                      poster=lambda d, b: posted.append(b) or True, save=saved.append)
        return rc, posted, saved

    def answer(self):
        return {"status": "done", "steps": [{"id": "triage", "outputs": {
            "runner": "claude",
            "summary": "TRIAGE: 1 of 4 kept\n```json\n%s\n```" % t.json.dumps(self.KEPT)}}]}

    def test_done_reports_kept_and_certain(self):
        rc, posted, saved = self.run_finish(self.answer())
        self.assertEqual(rc, 0)
        self.assertIn("HOM-1", posted[0])
        self.assertIn("HOM-5", posted[0])
        self.assertNotIn("bez oceny", posted[0])
        self.assertEqual(saved, [{"dzien": "2026-11-27", "ostatni": NOW.isoformat()}])

    def test_failed_reports_unjudged(self):
        rc, posted, _ = self.run_finish({"status": "failed", "steps": []})
        self.assertEqual(rc, 0)
        self.assertIn("4 kandydatów bez oceny", posted[0])

    def test_running_waits_then_gives_up(self):
        self.assertEqual(self.run_finish({"status": "running"})[0:2], (None, []))
        rc, posted, _ = self.run_finish({"status": "running"},
                                        start=NOW - dt.timedelta(hours=t.RUN_ZA_STARY_H))
        self.assertEqual(rc, 0)
        self.assertIn("bez oceny", posted[0])

    def test_failed_post_keeps_state(self):
        stan_saved = []
        rc = t.finish({"run": "abc123", "dzien": "d", "zakres": "z", "start": NOW.isoformat(),
                       "kandydaci": 1, "pewne": []}, NOW, read_run=lambda _id: self.answer(),
                      poster=lambda d, b: False, save=stan_saved.append)
        self.assertEqual((rc, stan_saved), (1, []))


class Due(unittest.TestCase):
    def test_weekday_once(self):
        fri = dt.datetime(2026, 11, 27, 7, 0, tzinfo=t.STREFA)
        self.assertTrue(t.due({}, fri))
        self.assertFalse(t.due({"dzien": "2026-11-27"}, fri))
        self.assertFalse(t.due({}, fri + dt.timedelta(days=1)))  # Saturday


if __name__ == "__main__":
    unittest.main()
