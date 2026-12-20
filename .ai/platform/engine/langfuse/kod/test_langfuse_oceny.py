"""Tests of .ai/platform/engine/langfuse/kod/langfuse-oceny (HOM-1537)."""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("langfuse_oceny", str(HERE / "langfuse-oceny"))
spec = importlib.util.spec_from_loader("langfuse_oceny", loader)
lo = importlib.util.module_from_spec(spec)
loader.exec_module(lo)

SINCE = dt.datetime(2026, 11, 13, tzinfo=dt.timezone.utc)


def pr(n, issue, created, merged=None):
    return {"number": n, "body": f"tekst\n\nCloses {issue}\n", "createdAt": created,
            "mergedAt": merged, "headRefName": f"b-{n}"}


def review(n, head, verdict, wf="pr-review"):
    out = {"exitCode": 0 if verdict == "pass" else 1, "output": f"...\nVERDICT: {verdict}\n"}
    return {"id": f"{wf}-{n}-{head}", "workflow": wf, "pr": n, "task": f"PR: #{n}\nHead: {head}\n",
            "steps": [{"id": "verdict", "outputs": out}]}


def ci(at, conclusion, attempt=1, name="Sprawdzenia PR", rid=1):
    return {"id": rid, "name": name, "created_at": at, "conclusion": conclusion, "run_attempt": attempt}


class Zadania(unittest.TestCase):
    def test_grouped_by_issue_and_windowed_by_first_pr(self):
        got = lo.tasks([pr(3, "HOM-1", "2026-12-03T00:00:00Z", "2026-12-04T00:00:00Z"),
                        pr(2, "HOM-1", "2026-12-01T00:00:00Z"),
                        pr(4, "HOM-2", "2026-12-05T00:00:00Z"),
                        pr(9, "HOM-3", "2026-12-05T00:00:00Z"),
                        pr(1, "HOM-3", "2026-10-01T00:00:00Z")], SINCE)
        self.assertEqual(sorted(got), ["HOM-1", "HOM-2"])     # HOM-3 began before the window
        self.assertEqual([p["number"] for p in got["HOM-1"]], [2, 3])

    def test_a_pr_closing_several_issues_counts_for_one(self):
        both = dict(pr(5, "HOM-7", "2026-12-01T00:00:00Z"), body="Closes HOM-8\nCloses HOM-7")
        on_branch = dict(both, headRefName="someone/hom-7-fix")
        self.assertEqual(list(lo.tasks([on_branch], SINCE)), ["HOM-7"])     # the branch decides
        self.assertEqual(list(lo.tasks([both], SINCE)), ["HOM-8"])          # else the first Closes
        epic = dict(pr(6, "HOM-9", "2026-12-01T00:00:00Z"), headRefName="hom-800-slice")
        self.assertEqual(list(lo.tasks([epic], SINCE)), ["HOM-9"])          # an epic branch does not


class Rundy(unittest.TestCase):
    def test_distinct_failed_heads_of_both_reviews(self):
        runs = [review(5, "aaa", "fail"), review(5, "aaa", "fail", "pr-review-b"), review(5, "bbb", "fail"),
                review(5, "ccc", "pass"), review(6, "ddd", "fail"),
                {"id": "x", "workflow": "higiena", "pr": 5, "steps": []}]
        self.assertEqual(lo.review_rounds(runs, {5}), 2)
        self.assertEqual(lo.review_rounds([review(5, "ccc", "pass")], {5}), 0)
        self.assertIsNone(lo.review_rounds(runs, {7}))        # no verdict: no score


class PierwszeCI(unittest.TestCase):
    CREATED = "2026-12-01T10:00:00Z"

    def test_first_finished_run_of_the_pr(self):
        runs = [ci("2026-12-01T12:00:00Z", "success"), ci("2026-12-01T10:00:05Z", "failure"),
                ci("2026-12-01T10:00:01Z", "success", name="Etykiety PR"),
                ci("2026-11-01T10:00:00Z", "success")]        # older use of the branch name
        self.assertIs(lo.first_green(runs, self.CREATED), False)
        runs = [ci("2026-12-01T10:00:05Z", "cancelled"), ci("2026-12-01T10:05:00Z", "success")]
        self.assertIs(lo.first_green(runs, self.CREATED), True)

    def test_unfinished_first_run_gives_no_answer(self):
        runs = [ci("2026-12-01T10:00:05Z", None), ci("2026-12-01T12:00:00Z", "success")]
        self.assertIsNone(lo.first_green(runs, self.CREATED))
        self.assertIsNone(lo.first_green([], self.CREATED))

    def test_rerun_counts_the_first_attempt(self):
        runs = [ci("2026-12-01T10:00:05Z", "success", attempt=2, rid=77)]
        self.assertIs(lo.first_green(runs, self.CREATED, attempt1=lambda rid: "failure"), False)


class Oceny(unittest.TestCase):
    PRS = [pr(2, "HOM-1", "2026-12-01T00:00:00Z"), pr(3, "HOM-1", "2026-12-03T00:00:00Z", "2026-12-04T00:00:00Z")]

    def test_values_ids_and_stable_timestamp(self):
        got = {s["name"]: s for s in lo.scores("HOM-1", self.PRS, rounds=2, green=False, usd=1.234567)}
        self.assertEqual({n: s["value"] for n, s in got.items()},
                         {"pr_scalony": 1, "rundy_recenzji": 2, "ci_pierwsze_zielone": 0,
                          "koszt_zadania_usd": 1.2346})
        s = got["pr_scalony"]
        self.assertEqual(s["id"], "zadanie-HOM-1-pr_scalony")
        self.assertEqual(s["dataType"], "BOOLEAN")
        self.assertEqual(s["traceId"], lo.lz.li.trace_id("zadanie:HOM-1"))
        self.assertEqual(s["timestamp"], "2026-12-01T00:00:00Z")   # never moves: a resend overwrites
        self.assertEqual(s["environment"], "zadania")

    def test_unknown_values_send_nothing(self):
        got = lo.scores("HOM-1", self.PRS[:1], rounds=None, green=None, usd=None)
        self.assertEqual([(s["name"], s["value"]) for s in got], [("pr_scalony", 0)])

    def test_span_has_no_cost(self):
        sp = lo.task_span("HOM-1", self.PRS)
        keys = {a["key"] for a in sp["attributes"]}
        self.assertFalse(keys & {"langfuse.observation.cost_details", "langfuse.observation.usage_details"})
        self.assertEqual(sp["traceId"], lo.lz.li.trace_id("zadanie:HOM-1"))


class Koszty(unittest.TestCase):
    def test_cost_comes_from_the_full_history(self):
        """HOM-1560: tasks.json holds only the tasks closed in the report window."""
        with tempfile.TemporaryDirectory() as d:
            for name, rows in (("tasks.json", [("HOM-1", 1.0)]),
                               ("tasks-all.json", [("HOM-1", 5.0), ("HOM-2", 3.0)])):
                (Path(d) / name).write_text(json.dumps({"tasks": [{"issue": i, "usd": u} for i, u in rows]}))
            with unittest.mock.patch.dict("os.environ", {"CU_TASKS_OUT": str(Path(d) / "tasks.json")}):
                fresh = importlib.util.module_from_spec(spec)     # the path is read at import
                loader.exec_module(fresh)
            self.assertEqual(fresh.task_costs(), {"HOM-1": 5.0, "HOM-2": 3.0})


class Przebieg(unittest.TestCase):
    def test_second_run_sends_nothing_and_a_change_only_itself(self):
        prs = [pr(2, "HOM-1", "2026-12-01T00:00:00Z")]
        sent = []
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "s.json"

            def run():
                sent.clear()
                lo.cycle(state, SINCE, keys={}, prs=prs, runs=[], ci_runs=lambda p: [ci("2026-12-01T00:00:09Z", "success")],
                         costs={"HOM-1": 2.0}, send=lambda spans, scores, keys: sent.append((spans, scores)))
                return sent

            spans, scores = run()[0]
            self.assertEqual(len(spans), 1)
            self.assertEqual(len(scores), 3)
            self.assertEqual(run(), [])
            prs[0]["mergedAt"] = "2026-12-02T00:00:00Z"
            spans, scores = run()[0]
            self.assertEqual((spans, [s["name"] for s in scores]), ([], ["pr_scalony"]))
            self.assertIs(json.loads(state.read_text())["ci"]["HOM-1"], True)

    def test_failed_history_read_keeps_the_sent_cost(self):
        """HOM-1565 A2: an unreadable tasks-all.json sends no cost score and forgets none."""
        with tempfile.TemporaryDirectory() as d:
            state, sent = Path(d) / "s.json", []
            broken = Path(d) / "tasks-all.json"
            broken.write_text('{"tasks": [')
            for costs in ({"HOM-1": 2.0}, lo.task_costs(broken)):
                lo.cycle(state, SINCE, keys={}, prs=[pr(2, "HOM-1", "2026-12-01T00:00:00Z")], runs=[],
                         ci_runs=lambda p: [], costs=costs, send=lambda spans, scores, keys: sent.append(scores))
            self.assertEqual(len(sent), 1)     # the second run had nothing to send
            self.assertEqual(json.loads(state.read_text())["sent"]["zadanie-HOM-1-koszt_zadania_usd"], 2.0)


if __name__ == "__main__":
    unittest.main()
