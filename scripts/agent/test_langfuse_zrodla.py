"""Tests of scripts/agent/langfuse-zrodla (HOM-520)."""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("langfuse_zrodla", str(HERE / "langfuse-zrodla"))
spec = importlib.util.spec_from_loader("langfuse_zrodla", loader)
lz = importlib.util.module_from_spec(spec)
loader.exec_module(lz)

UTC = dt.timezone.utc
RUN = {
    "id": "0a81cf25-0acd-4d38-9d57-086f4ea0164f", "title": "577: PR: #577", "workflow": "pr-review",
    "task": "PR: #577", "status": "failed", "model": "opus", "prNumber": 577, "branch": "pr-577-x",
    "createdAt": "2026-11-24T00:17:00.957Z", "startedAt": "2026-11-24T00:17:01.116Z",
    "finishedAt": "2026-11-24T00:23:20.572Z", "costUsd": 0.52, "tokensUsed": 91318,
    "error": 'check "verdict" failed', "completionReason": None,
    "steps": [
        {"id": "review", "name": "PR review", "kind": "agent", "status": "done", "inputTokens": 14,
         "outputTokens": 5831, "costUsd": 0.5269216, "startedAt": "2026-11-24T00:17:06.609Z",
         "finishedAt": "2026-11-24T00:23:20.410Z"},
        {"id": "verdict", "name": "Review verdict", "kind": "check", "status": "failed", "error": "No file",
         "startedAt": "2026-11-24T00:23:20.420Z", "finishedAt": "2026-11-24T00:23:20.500Z"},
        {"id": "fix", "name": "Fix", "kind": "agent", "status": "pending"},
    ],
    "graphState": {"outputs": {"review": {"summary": "VERDICT: pass", "costUsd": 0.5},
                               "verdict": {"exitCode": 1, "output": "No file"}}},
}


def attrs(sp):
    out = {}
    for a in sp["attributes"]:
        v = a["value"]
        out[a["key"]] = [x["stringValue"] for x in v["arrayValue"]["values"]] if "arrayValue" in v else v["stringValue"]
    return out


class Cezar(unittest.TestCase):
    def test_run_spans(self):
        root, review, verdict = lz.run_spans(RUN, "HOM-527")   # the step that never ran is left out
        a = attrs(root)
        self.assertEqual(a["langfuse.trace.name"], "pr-review · 577: PR: #577")
        self.assertEqual(set(a["langfuse.trace.tags"]), {"HOM-527", "pr-review", "cezar", "ct104"})
        self.assertEqual(a["langfuse.session.id"], "cezar:pr-577")
        self.assertEqual(a["langfuse.trace.input"], "PR: #577")
        self.assertEqual(a["langfuse.observation.level"], "ERROR")
        self.assertEqual(root["traceId"], "0a81cf250acd4d389d57086f4ea0164f")
        self.assertNotIn("parentSpanId", root)
        r = attrs(review)
        self.assertEqual(review["parentSpanId"], root["spanId"])
        self.assertEqual(r["langfuse.observation.type"], "generation")
        self.assertEqual(json.loads(r["langfuse.observation.usage_details"]), {"input": 14, "output": 5831})
        self.assertEqual(json.loads(r["langfuse.observation.cost_details"]), {"total": 0.526922})
        self.assertEqual(r["langfuse.observation.model.name"], "claude-opus-5-5")
        self.assertEqual(r["langfuse.observation.output"], "VERDICT: pass")
        self.assertNotIn("langfuse.trace.input", r)
        v = attrs(verdict)
        self.assertEqual(v["langfuse.observation.type"], "span")
        self.assertEqual(v["langfuse.observation.level"], "ERROR")
        self.assertEqual(v["langfuse.observation.status_message"], "No file")
        self.assertEqual(verdict["status"], {"code": 2})
        # fixed ids: a resend (Continue) updates the same spans
        self.assertEqual([s["spanId"] for s in lz.run_spans(RUN, "HOM-527")],
                         [root["spanId"], review["spanId"], verdict["spanId"]])

    def test_issue_from_title_before_pr(self):
        run = dict(RUN, title="HOM-520: zadanie", prNumber=None)
        a = attrs(lz.run_spans(run, "HOM-1")[0])
        self.assertIn("HOM-520", a["langfuse.trace.tags"])
        self.assertEqual(a["langfuse.session.id"], "cezar:" + RUN["id"])

    def test_select_runs(self):
        cut = dt.datetime(2026, 11, 20, tzinfo=UTC)
        old = dict(RUN, id="old", createdAt="2026-11-01T00:00:00Z")
        live = dict(RUN, id="live", status="running")
        resumed = dict(RUN, id="res", createdAt="2026-11-01T00:00:00Z")
        sent = {RUN["id"]: RUN["finishedAt"], "res": "2026-11-02T00:00:00Z"}
        got = lz.select_runs([RUN, old, live, resumed], sent, cut)
        self.assertEqual([r["id"] for r in got], ["res"])
        self.assertEqual([r["id"] for r in lz.select_runs([RUN], {}, cut)], [RUN["id"]])


class Uslugi(unittest.TestCase):
    LINE = json.dumps({"ts": "2026-11-23T23:52:00+00:00", "service": "paperless-terminy",
                       "model": "claude-sonnet-5-5", "tokens": 1754, "total_cost_usd": 0.0078457})

    def test_call_spans(self):
        sp = lz.call_spans("/opt/paperless/stan/claude-koszty.jsonl", self.LINE)
        a = attrs(sp)
        self.assertEqual(a["langfuse.trace.name"], "paperless-terminy")
        self.assertEqual(set(a["langfuse.trace.tags"]), {"paperless-terminy", "ct101", "claude-p"})
        self.assertTrue(a["langfuse.session.id"].startswith("ct101:paperless-terminy:2026-11-2"))
        self.assertEqual(a["langfuse.observation.type"], "generation")
        self.assertEqual(json.loads(a["langfuse.observation.usage_details"]), {"total": 1754})
        self.assertEqual(json.loads(a["langfuse.observation.cost_details"]), {"total": 0.007846})
        self.assertEqual(sp["startTimeUnixNano"], str(int(dt.datetime(2026, 11, 23, 23, 52, tzinfo=UTC).timestamp()) * 10**9))
        self.assertEqual(sp, lz.call_spans("/opt/paperless/stan/claude-koszty.jsonl", self.LINE))
        self.assertIsNone(lz.call_spans("p", "not json"))
        self.assertIsNone(lz.call_spans("p", "{}"))

    def test_select_lines(self):
        cut = dt.datetime(2026, 11, 20, tzinfo=UTC)
        old = json.dumps({"ts": "2026-11-01T00:00:00+00:00", "service": "x"})
        logs = {"a": [old, self.LINE], "b": [self.LINE, self.LINE + " "], "c": [self.LINE]}
        new, counts = lz.select_lines(logs, {"b": 1, "c": 5}, cut)
        # a: first seen, old line cut; b: after line 1; c: shorter than stored (rotated) -> all
        self.assertEqual(new, [("a", self.LINE), ("b", self.LINE + " "), ("c", self.LINE)])
        self.assertEqual(counts, {"a": 2, "b": 2, "c": 1})

    def test_service_logs_parses_markers(self):
        out = lz.MARK + "/opt/a\n" + self.LINE + "\n" + lz.MARK + "/opt/b\n"
        with unittest.mock.patch.object(lz.subprocess, "run",
                                        return_value=unittest.mock.Mock(returncode=0, stdout=out)):
            self.assertEqual(lz.service_logs(), {"/opt/a": [self.LINE], "/opt/b": []})


class Main(unittest.TestCase):
    def test_missing_key_skips_and_send_updates_state(self):
        with tempfile.TemporaryDirectory() as d:
            st = Path(d) / "st.json"
            key = Path(d) / "k"
            sent = []
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"cezar": key, "uslugi": Path(d) / "none"}), \
                    unittest.mock.patch.object(lz, "cezar_runs", return_value=[RUN]), \
                    unittest.mock.patch.object(lz, "pr_issues", return_value={"577": "HOM-527"}), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=lambda s, k, **kw: sent.append((s, kw)) or 0):
                self.assertEqual(lz.main(["wszystko"]), 0)       # no key at all: nothing read
                self.assertFalse(st.exists())
                key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
                with unittest.mock.patch.object(lz, "service_logs") as logs:
                    self.assertEqual(lz.main(["wszystko", "--dni", "100000"]), 0)
                    logs.assert_not_called()                       # uslugi key still missing
                self.assertEqual(len(sent), 1)
                self.assertEqual(sent[0][1]["service"], "ct104-cezar")
                self.assertEqual(json.loads(st.read_text())["cezar"]["sent"], {RUN["id"]: RUN["finishedAt"]})
                self.assertEqual(lz.main(["cezar", "--dni", "100000"]), 0)   # already sent
                self.assertEqual(len(sent), 1)

    def test_send_failure_keeps_state(self):
        with tempfile.TemporaryDirectory() as d:
            st = Path(d) / "st.json"
            key = Path(d) / "k"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"cezar": key, "uslugi": key}), \
                    unittest.mock.patch.object(lz, "cezar_runs", return_value=[RUN]), \
                    unittest.mock.patch.object(lz, "pr_issues", return_value={}), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=OSError("down")):
                self.assertEqual(lz.main(["cezar", "--dni", "100000"]), 1)
            self.assertFalse(st.exists())



ORCA = {
    "id": "52480b6ed348", "workflow": "pr-review", "title": "PR #901 review (HOM-928) be63f7f run 2 [start:12703972]",
    "task": "PR: #901\nHead: be63f7f", "status": "done", "issue": None, "pr": 901,
    "branch": "pawellinkshell/pr-review-52480b", "end": "ok",
    "createdAt": "2026-12-04T19:42:21Z", "finishedAt": "2026-12-04T19:43:09Z",
    "costUsd": 0.185655, "tokensUsed": {"input": 196353, "output": 2919},
    "steps": [
        {"id": "checkout", "name": "Check out the PR head", "type": "check", "status": "done",
         "startedAt": "2026-12-04T19:42:26Z", "finishedAt": "2026-12-04T19:42:28Z",
         "outputs": {"exitCode": 0, "output": "HEAD is now at be63f7f"}},
        {"id": "scope", "name": "Docs-only PR?", "type": "check", "status": "failed",
         "startedAt": "2026-12-04T19:42:28Z", "finishedAt": "2026-12-04T19:42:28Z",
         "outputs": {"exitCode": 1, "output": "6 changed file(s): a, b\ndocs-only: no (Opus)\n"}},
        {"id": "review-opus", "name": "PR review (Opus)", "type": "agent", "status": "done",
         "startedAt": "2026-12-04T19:42:28Z", "finishedAt": "2026-12-04T19:43:09Z",
         "outputs": {"summary": "VERDICT: pass", "costUsd": 0.185655, "runner": "claude", "model": "opus",
                     "tokens": {"input": 196353, "output": 2919, "cacheRead": 178015, "cacheWrite": 18320}}},
        {"id": "fix", "name": "Fix", "type": "agent", "status": "pending"},
    ],
}


class Orca(unittest.TestCase):
    """HOM-976 A1: settled Orca runs from the registry become traces tagged orca/ct104/workflow/HOM-xx."""

    def test_orca_spans(self):
        spans = lz.orca_spans(ORCA)
        a = [attrs(sp) for sp in spans]
        self.assertEqual(len(spans), 4)                       # root + 3 steps that started
        root = a[0]
        self.assertEqual(set(root["langfuse.trace.tags"]), {"HOM-928", "pr-review", "orca", "ct104"})
        self.assertEqual(root["langfuse.session.id"], "orca:pr-901")
        self.assertEqual(root["langfuse.trace.name"], "pr-review · PR #901 review (HOM-928) be63f7f run 2")
        gen = [x for x in a if x["langfuse.observation.type"] == "generation"]
        self.assertEqual(len(gen), 1)
        self.assertEqual(gen[0]["langfuse.observation.model.name"], "claude-opus-5-5")
        self.assertEqual(json.loads(gen[0]["langfuse.observation.usage_details"]),
                         {"input": 196353, "output": 2919, "cache_read": 178015, "cache_write": 18320})
        self.assertEqual(json.loads(gen[0]["langfuse.observation.cost_details"]), {"total": 0.185655})
        self.assertEqual(gen[0]["langfuse.observation.output"], "VERDICT: pass")
        self.assertEqual(levels(spans), [None] * 4)

    def test_repeated_step_gets_own_stable_span(self):
        """review B5: a loop runs the same node twice; each run is its own span, ids stable."""
        again = dict(ORCA["steps"][2], startedAt="2026-12-04T19:43:10Z", finishedAt="2026-12-04T19:43:20Z")
        r = dict(ORCA, steps=ORCA["steps"] + [again])
        ids = [sp["spanId"] for sp in lz.orca_spans(r)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[:4], [sp["spanId"] for sp in lz.orca_spans(ORCA)])   # first run keeps its id
        self.assertEqual(ids, [sp["spanId"] for sp in lz.orca_spans(r)])

    def test_issue_field_and_pr_lookup(self):
        r = dict(ORCA, title="PR #5 review", issue="HOM-7")
        self.assertIn("HOM-7", attrs(lz.orca_spans(r)[0])["langfuse.trace.tags"])
        r = dict(ORCA, title="PR #5 review", pr=5)
        self.assertIn("HOM-9", attrs(lz.orca_spans(r, "HOM-9")[0])["langfuse.trace.tags"])

    def test_main_sends_orca_with_own_key_and_service(self):
        with tempfile.TemporaryDirectory() as d:
            st = Path(d) / "st.json"
            key = Path(d) / "k"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            sent = []
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"orca": key}), \
                    unittest.mock.patch.object(lz, "orca_runs", return_value=[ORCA]), \
                    unittest.mock.patch.object(lz, "pr_issues", return_value={}), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=lambda s, k, **kw: sent.append(kw) or 0):
                self.assertEqual(lz.main(["wszystko", "--dni", "100000"]), 0)   # cezar, uslugi: no key
                self.assertEqual(lz.main(["orca", "--dni", "100000"]), 0)       # already sent
            self.assertEqual([kw["service"] for kw in sent], ["ct104-orca"])
            self.assertEqual(json.loads(st.read_text())["orca"]["sent"], {ORCA["id"]: ORCA["finishedAt"]})


class OrcaLookup(unittest.TestCase):
    def test_run_waiting_for_pr_lookup_is_not_marked_sent(self):
        """review B5 (round 3): a failed PR lookup leaves the run unsent, so a later tick tags it."""
        untagged = dict(ORCA, id="aaaaaaaaaaaa", title="PR #5 review", pr=5)
        no_pr = {k: v for k, v in ORCA.items() if k != "pr"}   # a run without the key must not crash
        no_pr["id"] = "bbbbbbbbbbbb"
        with tempfile.TemporaryDirectory() as d:
            st = Path(d) / "st.json"
            key = Path(d) / "k"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"orca": key}), \
                    unittest.mock.patch.object(lz, "orca_runs", return_value=[ORCA, untagged, no_pr]), \
                    unittest.mock.patch.object(lz, "pr_issues", side_effect=lambda prs, known: known), \
                    unittest.mock.patch.object(lz.li, "send", return_value=0):
                self.assertEqual(lz.main(["orca", "--dni", "100000"]), 0)
            sent = json.loads(st.read_text())["orca"]["sent"]
        # ORCA has HOM-928 in its title; no_pr needs no lookup; untagged waits
        self.assertEqual(sent, {ORCA["id"]: ORCA["finishedAt"], "bbbbbbbbbbbb": ORCA["finishedAt"]})


def check_run(sid, output, **over):
    """An Orca run that ended failed on one check step with this raw output."""
    step = {"id": sid, "name": sid, "type": "check", "status": "failed",
            "startedAt": "2026-12-04T19:43:09Z", "finishedAt": "2026-12-04T19:43:10Z",
            "outputs": {"exitCode": 1, "output": output}}
    return dict(ORCA, status="failed", end="failed", error=None, steps=[step], **over)


def levels(spans):
    return [attrs(sp).get("langfuse.observation.level") for sp in spans]


class Poziomy(unittest.TestCase):
    def test_review_verdict_becomes_trace_score(self):
        # HOM-1005 A2: verdict and round go to Langfuse as a Score; a FAIL verdict is not an ERROR
        fail = check_run("verdict", "| C1 | FAIL | x |\n\nVERDICT: fail\n")
        self.assertEqual(levels(lz.orca_spans(fail)), [None, None])
        (score,) = lz.orca_scores(fail)
        self.assertEqual(
            (score["traceId"], score["name"], score["value"], score["dataType"], score["comment"]),
            (lz.li.trace_id(fail["id"]), "verdict", "FAIL", "CATEGORICAL", "runda 2"))   # title: "run 2"
        self.assertEqual(score["timestamp"], "2026-12-04T19:43:10Z")
        self.assertEqual(lz.orca_scores(fail), [score])                  # stable id: a resend overwrites
        # a loop runs the verdict twice, no "run N" in the title: one score per execution
        passed = dict(fail["steps"][0], status="done", outputs={"exitCode": 0, "output": "VERDICT: pass"})
        loop = dict(fail, title="diagnoza", status="done", steps=[fail["steps"][0], passed])
        got = lz.orca_scores(loop)
        self.assertEqual([(s["value"], s["comment"]) for s in got], [("FAIL", "runda 1"), ("PASS", "runda 2")])
        self.assertNotEqual(got[0]["id"], got[1]["id"])
        broken = check_run("verdict", "No file\n")
        self.assertEqual(lz.orca_scores(broken), [])
        # Cezar: `error` only names the check that answered; its title has no round
        cezar = dict(RUN, graphState={"outputs": {"verdict": {"exitCode": 1, "output": "x\nVERDICT: fail"}}})
        self.assertEqual(levels(lz.run_spans(cezar)), [None, None, None])
        (score,) = lz.cezar_scores(cezar)
        self.assertEqual((score["value"], score.get("comment")), ("FAIL", None))

    def test_verdict_score_takes_the_round_from_the_run_title(self):
        # HOM-1045 A7: pr-review titles end with " run N", with a note when the run is not counted
        outputs = {"verdict": {"exitCode": 1, "output": "x\nVERDICT: fail"}}
        for note in ("", ", not counted: main merge only"):
            title = "PR #901 review (HOM-928) be63f7f run 6" + note
            cezar = dict(RUN, title=title, graphState={"outputs": outputs})
            (score,) = lz.cezar_scores(cezar)
            self.assertEqual((score.get("comment"), score.get("metadata")), ("runda 6", {"round": 6}), title)
            fail = dict(check_run("verdict", "VERDICT: fail\n"), title=title + " [start:12703972]")
            self.assertEqual([x["comment"] for x in lz.orca_scores(fail)], ["runda 6"], title)

    def test_scores_are_sent_and_a_failed_send_keeps_the_run(self):
        # HOM-1005 A2: the Score reaches /api/public/ingestion; a server failure is retried next tick
        run = check_run("verdict", "VERDICT: fail\n")
        requests, errors = [], []

        def opener(req, timeout):
            requests.append(req)
            body = json.dumps({"successes": [], "errors": errors}).encode()
            return contextlib.closing(io.BytesIO(body))
        keys = {"LANGFUSE_PUBLIC_KEY": "p", "LANGFUSE_SECRET_KEY": "s"}
        self.assertEqual(lz.send_scores(lz.orca_scores(run), keys, opener=opener), 0)
        self.assertTrue(requests[0].full_url.endswith("/api/public/ingestion"))
        (event,) = json.loads(requests[0].data)["batch"]
        self.assertEqual((event["type"], event["body"]["value"]), ("score-create", "FAIL"))
        self.assertNotIn("timestamp", event["body"])
        errors.append({"status": 400, "message": "Invalid request data"})
        self.assertEqual(lz.send_scores(lz.orca_scores(run), keys, opener=opener), 1)
        errors[0] = {"status": 500, "message": "down"}
        with self.assertRaises(OSError):
            lz.send_scores(lz.orca_scores(run), keys, opener=opener)
        with tempfile.TemporaryDirectory() as d:
            st, key = Path(d) / "st.json", Path(d) / "k"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"orca": key}), \
                    unittest.mock.patch.object(lz, "orca_runs", return_value=[run]), \
                    unittest.mock.patch.object(lz, "pr_issues", return_value={}), \
                    unittest.mock.patch.object(lz.li, "send", return_value=0), \
                    unittest.mock.patch.object(lz, "send_scores", side_effect=OSError("down")) as send:
                self.assertEqual(lz.main(["orca", "--dni", "100000"]), 1)
            self.assertEqual([s["value"] for s in send.call_args[0][0]], ["FAIL"])
            self.assertFalse(st.exists())

    def test_docs_only_no_answer_is_default_with_output(self):
        # HOM-1005 A1: a check that answers "no" is level DEFAULT and keeps its output
        scope = lz.orca_spans(ORCA)[2]
        a = attrs(scope)
        self.assertNotIn("langfuse.observation.level", a)
        self.assertNotIn("status", scope)
        self.assertIn("docs-only: no (Opus)", a["langfuse.observation.output"])
        self.assertEqual(a["langfuse.observation.metadata.status"], "failed")

    def test_technical_failure_stays_error(self):
        # HOM-1005 A3: a run that broke keeps level ERROR on the step and on the run
        missing = "No /home/dev/x/.git/worktrees/y/cezar-review.md: the review step did not record a verdict.\n"
        self.assertEqual(levels(lz.orca_spans(check_run("verdict", missing))), ["ERROR", "ERROR"])
        # real record: the review file had no trailing newline and was for another head
        glued = "| C1 | PASS | x |\n\nVERDICT: failReview is not for HEAD b79b7b5\n"
        self.assertEqual(levels(lz.orca_spans(check_run("verdict", glued))), ["ERROR", "ERROR"])
        self.assertEqual(levels(lz.orca_spans(check_run("scope", "glowa-pr: cannot diff against origin/main\n"))),
                         ["ERROR", "ERROR"])
        self.assertEqual(levels(lz.run_spans(RUN)), ["ERROR", None, "ERROR"])
        # an answered check before a broken agent step does not hide the failure
        run = check_run("scope", "docs-only: no (Opus)\n")
        run["steps"].append({"id": "review-opus", "type": "agent", "status": "failed",
                             "startedAt": "2026-12-04T19:43:11Z", "outputs": {"exitCode": 1, "summary": "limit"}})
        got = levels(lz.orca_spans(run))
        self.assertEqual((got[0], got[2]), ("ERROR", "ERROR"))


def agent_run(**outputs):
    """An Orca run with one agent step with these outputs."""
    return dict(ORCA, steps=[dict(ORCA["steps"][2], outputs=outputs)])


class Modele(unittest.TestCase):
    def test_model_aliases_become_full_ids(self):
        # HOM-1007 A1: one model has one name in every source
        for given, want in (("opus", "claude-opus-5-5"), ("sonnet", "claude-sonnet-5-5"),
                            ("haiku", "claude-haiku-5-5"), ("anthropic/opus", "claude-opus-5-5"),
                            ("anthropic/claude-opus-5-5", "claude-opus-5-5"), ("gpt-6.2-sol", "gpt-6.2-sol")):
            orca = attrs(lz.orca_spans(agent_run(model=given))[1])
            cezar = attrs(lz.run_spans(dict(RUN, model=given))[1])
            call = attrs(lz.call_spans("p", json.dumps({"ts": "2026-11-23T23:52:00Z", "model": given})))
            self.assertEqual([x["langfuse.observation.model.name"] for x in (orca, cezar, call)], [want] * 3)
        self.assertNotIn("langfuse.observation.model.name", attrs(lz.orca_spans(agent_run())[1]))

    def test_codex_step_without_cost_is_marked_unknown(self):
        # HOM-1007 A2: silnik.py writes cost 0.0 and zero tokens for Codex; that is "unknown", not free
        zero = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}
        a = attrs(lz.orca_spans(agent_run(runner="codex", model="gpt-6.2-sol", costUsd=0.0, tokens=zero))[1])
        self.assertEqual(a["langfuse.observation.metadata.koszt"], "nieznany")
        self.assertNotIn("langfuse.observation.cost_details", a)
        self.assertNotIn("langfuse.observation.usage_details", a)
        paid = attrs(lz.orca_spans(agent_run(runner="codex", costUsd=0.1, tokens=zero))[1])
        self.assertEqual(json.loads(paid["langfuse.observation.cost_details"]), {"total": 0.1})
        self.assertNotIn("langfuse.observation.metadata.koszt", paid)

    def test_every_span_has_source_as_user_and_environment(self):
        # HOM-1007 A3, A5: userId and environment = source on every observation
        for source, spans in (("cezar", lz.run_spans(RUN)), ("orca", lz.orca_spans(ORCA)),
                              ("ct101", [lz.call_spans("p", Uslugi.LINE)])):
            for sp in spans:
                a = attrs(sp)
                self.assertEqual((a.get("langfuse.user.id"), a.get("langfuse.environment")), (source, source))


class OpMode(unittest.TestCase):
    """HOM-625: LANGFUSE_SSH_HOST=docker-op reads each cost log with `czytaj <path>`; empty = skipped."""

    def test_service_logs(self):
        sent = []

        def run(cmd, **kw):
            sent.append(cmd)
            return unittest.mock.Mock(returncode=0, stdout="" if len(sent) > 1 else "x\ny\n", stderr="")
        with unittest.mock.patch.object(lz, "SSH_HOST", "docker-op"), \
                unittest.mock.patch.object(lz.subprocess, "run", run):
            self.assertEqual(lz.service_logs(), {lz.SERVICE_LOGS[0]: ["x", "y"]})
        self.assertEqual([c[3:] for c in sent], [["docker-op", "czytaj " + p] for p in lz.SERVICE_LOGS])


if __name__ == "__main__":
    unittest.main()
