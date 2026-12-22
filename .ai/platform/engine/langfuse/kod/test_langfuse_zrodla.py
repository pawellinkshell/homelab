"""Tests of .ai/platform/engine/langfuse/kod/langfuse-zrodla (HOM-520)."""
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
def attrs(sp):
    out = {}
    for a in sp["attributes"]:
        v = a["value"]
        out[a["key"]] = [x["stringValue"] for x in v["arrayValue"]["values"]] if "arrayValue" in v else v["stringValue"]
    return out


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

    def test_select_runs(self):
        cut = dt.datetime(2026, 11, 20, tzinfo=UTC)
        old = dict(ORCA, id="old", createdAt="2026-11-01T00:00:00Z")
        live = dict(ORCA, id="live", status="running")
        resumed = dict(ORCA, id="res", createdAt="2026-11-01T00:00:00Z")
        sent = {ORCA["id"]: ORCA["finishedAt"], "res": "2026-11-02T00:00:00Z"}
        got = lz.select_runs([ORCA, old, live, resumed], sent, cut)
        self.assertEqual([r["id"] for r in got], ["res"])
        self.assertEqual([r["id"] for r in lz.select_runs([ORCA], {}, cut)], [ORCA["id"]])

    def test_missing_key_skips_and_send_failure_keeps_state(self):
        with tempfile.TemporaryDirectory() as d:
            st = Path(d) / "st.json"
            key = Path(d) / "k"
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"orca": key, "uslugi": Path(d) / "none"}), \
                    unittest.mock.patch.object(lz, "orca_runs", return_value=[ORCA]) as runs, \
                    unittest.mock.patch.object(lz, "pr_issues", return_value={}), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=OSError("down")):
                self.assertEqual(lz.main(["wszystko"]), 0)       # no key at all: nothing read
                runs.assert_not_called()
                self.assertFalse(st.exists())
                key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
                self.assertEqual(lz.main(["orca", "--dni", "100000"]), 1)
            self.assertFalse(st.exists())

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
        self.assertEqual(gen[0]["langfuse.observation.model.name"], "claude-opus-5-6")
        # HOM-1535 A2: the transcripts' usage keys, so one "by type" chart holds every source
        self.assertEqual(json.loads(gen[0]["langfuse.observation.usage_details"]),
                         {"input": 18, "output": 2919, "cache_read_input_tokens": 178015,
                          "cache_creation_input_tokens": 18320})
        c = json.loads(gen[0]["langfuse.observation.cost_details"])
        self.assertEqual(c["total"], 0.185655)
        self.assertAlmostEqual(sum(v for k, v in c.items() if k != "total"), c["total"], places=5)
        self.assertEqual(round(c["output"], 6), round(2919 * 20 / 1e6, 6))   # list price of claude-opus-5-6
        self.assertEqual(gen[0]["langfuse.observation.output"], "VERDICT: pass")
        self.assertEqual(levels(spans), [None] * 4)

    def test_orca_cost_long_step_still_adds_up(self):
        """review C1: a step sums many requests; over 100k tokens the long-prompt price must not push the types past total."""
        c = lz.orca_cost("claude-haiku-5-5", {"input": 2000, "output": 5000, "cache_read_input_tokens": 400000}, 0.02)
        self.assertEqual(c["total"], 0.02)
        self.assertTrue(all(v >= 0 for v in c.values()))
        self.assertAlmostEqual(sum(v for k, v in c.items() if k != "total"), c["total"], places=5)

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
                self.assertEqual(lz.main(["wszystko", "--dni", "100000"]), 0)   # uslugi: no key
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
        self.assertEqual(score["environment"], "orca")                  # HOM-1656 A3: not `default`
        self.assertEqual(lz.orca_scores(fail), [score])                  # stable id: a resend overwrites
        # a loop runs the verdict twice, no "run N" in the title: one score per execution
        passed = dict(fail["steps"][0], status="done", outputs={"exitCode": 0, "output": "VERDICT: pass"})
        loop = dict(fail, title="diagnoza", status="done", steps=[fail["steps"][0], passed])
        got = lz.orca_scores(loop)
        self.assertEqual([(s["value"], s["comment"]) for s in got], [("FAIL", "runda 1"), ("PASS", "runda 2")])
        self.assertNotEqual(got[0]["id"], got[1]["id"])
        broken = check_run("verdict", "No file\n")
        self.assertEqual(lz.orca_scores(broken), [])

    def test_verdict_score_skips_trailing_exit_lines_only(self):
        # HOM-1638: the session-status line after the verdict (HOM-1634) must not hide it
        def score(text, code):
            return lz.verdict_score("r1", "r1:verdict", {"exitCode": code, "output": text}, "2026-12-15T10:00:00Z")
        self.assertEqual(score("T\nVERDICT: pass\nExit yes\n", 0)["value"], "PASS")
        self.assertEqual(score("T\nVERDICT: pass\nExit yes\nExit no\n\n", 0)["value"], "PASS")
        self.assertEqual(score("T\nVERDICT: fail\nExit no\n", 1)["value"], "FAIL")
        self.assertIsNone(score("T\nVERDICT: pass\nthanks\n", 0))
        self.assertIsNone(score("T\nVERDICT: pass\nExit maybe\n", 0))
        self.assertIsNone(score("T\nVERDICT: pass\nExit yes\nthanks\n", 0))
        self.assertIsNone(score("Exit yes\n", 0))

    def test_verdict_score_takes_the_round_from_the_run_title(self):
        # HOM-1045 A7: pr-review titles end with " run N", with a note when the run is not counted
        for note in ("", ", not counted: main merge only"):
            title = "PR #901 review (HOM-928) be63f7f run 6" + note
            fail = dict(check_run("verdict", "VERDICT: fail\n"), title=title + " [start:12703972]")
            (score,) = lz.orca_scores(fail)
            self.assertEqual((score.get("comment"), score.get("metadata")), ("runda 6", {"round": 6}), title)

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
        missing = "No /home/dev/x/.git/worktrees/y/orca-review.md: the review step did not record a verdict.\n"
        self.assertEqual(levels(lz.orca_spans(check_run("verdict", missing))), ["ERROR", "ERROR"])
        # real record: the review file had no trailing newline and was for another head
        glued = "| C1 | PASS | x |\n\nVERDICT: failReview is not for HEAD b79b7b5\n"
        self.assertEqual(levels(lz.orca_spans(check_run("verdict", glued))), ["ERROR", "ERROR"])
        self.assertEqual(levels(lz.orca_spans(check_run("scope", "glowa-pr: cannot diff against origin/main\n"))),
                         ["ERROR", "ERROR"])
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
        for given, want in (("opus", "claude-opus-5-6"), ("sonnet", "claude-sonnet-5-6"),
                            ("haiku", "claude-haiku-5-5"), ("anthropic/opus", "claude-opus-5-6"),
                            ("anthropic/claude-opus-5-5", "claude-opus-5-5"), ("gpt-6.2-sol", "gpt-6.2-sol")):
            orca = attrs(lz.orca_spans(agent_run(model=given))[1])
            call = attrs(lz.call_spans("p", json.dumps({"ts": "2026-11-23T23:52:00Z", "model": given})))
            self.assertEqual([x["langfuse.observation.model.name"] for x in (orca, call)], [want] * 2)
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

    def test_missing_cost_is_unknown_not_zero(self):
        # HOM-2009 A4: null or absent cost, for a CT 101 call, a Claude step and a Codex step with tokens
        call = {"ts": "2026-12-22T10:00:00Z", "service": "x", "model": "opus", "tokens": 5}
        used = {"input": 100, "output": 5, "cacheRead": 0, "cacheWrite": 0}
        for a in [attrs(lz.call_spans("p", json.dumps(dict(call, **c)))) for c in ({}, {"total_cost_usd": None})] + [
                attrs(lz.orca_spans(agent_run(runner=r, model="opus", tokens=used, **c))[1])
                for r in ("claude", "codex") for c in ({}, {"costUsd": None})]:
            self.assertEqual(a["langfuse.observation.metadata.koszt"], "nieznany")
            self.assertNotIn("langfuse.observation.cost_details", a)
            self.assertIn("langfuse.observation.usage_details", a)  # known tokens stay

    def test_every_span_has_source_as_user_and_environment(self):
        # HOM-1007 A3, A5: userId and environment = source on every observation
        for source, spans in (("orca", lz.orca_spans(ORCA)),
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


def chunk(path, od, data):
    return json.dumps({"plik": path, "od": od, "dl": len(data)}).encode() + b"\n" + data


class Ct104Ssh(unittest.TestCase):
    """A fake `ssh` to the CT 104 reader: records the request, answers `stdout`."""

    def ssh(self, stdout, rc=0, stderr=b""):
        calls = []

        def run(cmd, **kw):
            calls.append((cmd, json.loads(kw["input"])))
            return unittest.mock.Mock(returncode=rc, stdout=stdout, stderr=stderr)
        return calls, run


class Ct104(Ct104Ssh):
    """HOM-1433: CT 104 transcripts read over ssh by the forced-command reader."""
    SID = "0f8e7d6c-5b4a-4392-8170-6f5e4d3c2b1a"
    PATH = "/home/dev/.claude/projects/-home-dev-orca-homelab/%s.jsonl" % SID
    LINES = b"".join(json.dumps(e).encode() + b"\n" for e in (
        {"type": "user", "sessionId": SID, "timestamp": "2026-12-11T10:00:00Z", "uuid": "u1",
         "gitBranch": "hom-1433-x", "message": {"content": "zrob czytnik"}},
        {"type": "assistant", "sessionId": SID, "timestamp": "2026-12-11T10:00:05Z",
         "message": {"id": "m1", "model": "claude-opus-5-5", "content": [{"type": "text", "text": "ok"}],
                     "usage": {"input_tokens": 10, "output_tokens": 2}}}))

    def test_parse_rejects_paths_outside_the_roots_and_short_data(self):
        good = chunk(self.PATH, 0, self.LINES)
        self.assertEqual(lz.parse_chunks(good, "transkrypcje"), [(self.PATH, 0, self.LINES)])
        for bad in (chunk("/home/dev/.codex/auth.json", 0, b"{}\n"),
                    chunk("/home/dev/.claude/projects/../../.ssh/x.jsonl", 0, b"{}\n"),
                    chunk(self.PATH, -1, b"{}\n"),
                    chunk(self.PATH, 0, b"{}\n")[:-2],
                    chunk(self.PATH, 0, b"{}"),
                    b"not json\n"):
            with self.assertRaises(ValueError, msg=bad):
                lz.parse_chunks(bad, "transkrypcje")
        with self.assertRaises(ValueError):
            lz.parse_chunks(chunk(self.PATH, 0, b"{}\n"), "jev")
        with self.assertRaises(ValueError):
            lz.parse_chunks(chunk(self.PATH, 0, b"{}\n" * 10), "transkrypcje", limit=8)

    def test_transcript_lines_become_a_ct104_session_trace(self):
        calls, run = self.ssh(chunk(self.PATH, 0, self.LINES))
        state = {}
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / "id"
            key.write_text("k")
            with unittest.mock.patch.object(lz, "CT104_SSH_KEY", key), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run):
                spans, scores, commit = lz.src_ct104(state, dt.datetime.now(UTC) - dt.timedelta(days=7))
        self.assertEqual(calls[0][1], {"zrodlo": "transkrypcje", "pliki": {}, "dni": 7})
        self.assertIn("BatchMode=yes", calls[0][0])
        a = [attrs(sp) for sp in spans]
        self.assertEqual({x["langfuse.environment"] for x in a}, {"ct104"})
        self.assertEqual({sp["traceId"] for sp in spans}, {lz.li.trace_id(self.SID)})
        self.assertTrue(any("HOM-1433" in x.get("langfuse.trace.tags", []) for x in a))
        self.assertEqual(state["ct104"]["pliki"], {})                # nothing saved before the send
        commit()
        self.assertEqual(state["ct104"]["pliki"], {self.PATH: len(self.LINES)})

    def test_no_ssh_key_skips_and_ssh_failure_keeps_offsets(self):
        state = {"ct104": {"pliki": {self.PATH: 5}, "pending": {}}}
        cutoff = dt.datetime.now(UTC) - dt.timedelta(days=7)
        with tempfile.TemporaryDirectory() as d:
            with unittest.mock.patch.object(lz, "CT104_SSH_KEY", Path(d) / "none"), \
                    unittest.mock.patch.object(lz.subprocess, "run") as run:
                spans, _, commit = lz.src_ct104(state, cutoff)
                run.assert_not_called()
            self.assertEqual(spans, [])
            key = Path(d) / "id"
            key.write_text("k")
            _, run = self.ssh(b"", rc=255)
            with unittest.mock.patch.object(lz, "CT104_SSH_KEY", key), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run):
                with self.assertRaises(RuntimeError):
                    lz.src_ct104(state, cutoff)
        self.assertEqual(state["ct104"]["pliki"], {self.PATH: 5})

    def test_main_sends_ct104_with_its_own_key_and_service(self):
        _, run = self.ssh(chunk(self.PATH, 0, self.LINES))
        with tempfile.TemporaryDirectory() as d:
            st, key, sk = Path(d) / "st.json", Path(d) / "k", Path(d) / "id"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            sk.write_text("k")
            sent = []
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"ct104": key}, CT104_SSH_KEY=sk), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=lambda s, k, **kw: sent.append(kw) or 0):
                self.assertEqual(lz.main(["ct104"]), 0)
            self.assertEqual([kw["service"] for kw in sent], ["ct104-claude-code"])
            self.assertEqual(json.loads(st.read_text())["ct104"]["pliki"], {self.PATH: len(self.LINES)})


class Ct104Codex(Ct104Ssh):
    """HOM-1591: Codex sessions of CT 104 through the same reader; content invented."""
    PATH = "/home/dev/.codex/sessions/rollout-x.jsonl"
    SID = "01a2b3c4-1111-7000-8000-000000000002"
    TURN = "01a2b3c4-0000-7000-8000-000000000001"
    # pending tool calls are flushed after 2 days, so the lines must be recent (HOM-1681)
    T0 = (dt.datetime.now(UTC) - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:")

    def rows(self, *rows):
        return b"".join(json.dumps({"type": k, "timestamp": f"{self.T0}{i:02d}Z", "payload": p}).encode()
                        + b"\n" for k, i, p in rows)

    def first(self):
        return self.rows(
            ("session_meta", 0, {"session_id": self.SID, "cwd": "/home/dev/x", "git": {"branch": "hom-1591-x"}}),
            ("event_msg", 1, {"type": "task_started", "turn_id": self.TURN}),
            ("turn_context", 2, {"model": "gpt-x"}),
            ("event_msg", 3, {"type": "item_completed",
                              "item": {"type": "UserMessage", "content": [{"type": "text", "text": "zrob"}]}}),
            ("response_item", 4, {"type": "custom_tool_call", "call_id": "c1", "name": "exec", "input": "ls"}))

    def second(self):
        return self.rows(
            ("response_item", 5, {"type": "custom_tool_call_output", "call_id": "c1", "output": "a b"}),
            ("token_usage_record", 6, {"response_id": "r1", "model": "gpt-x", "usage": {
                "input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 9}}))

    def run_source(self, state, stdout, rc=0, stderr=b""):
        calls, run = self.ssh(stdout, rc, stderr)
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / "id"
            key.write_text("k")
            with unittest.mock.patch.object(lz, "CT104_SSH_KEY", key), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run):
                spans, _, commit = lz.src_codex(state, dt.datetime.now(UTC) - dt.timedelta(days=7))
        return calls, spans, commit

    # HOM-1591 A1
    def test_codex_lines_become_a_ct104_trace_with_model_and_tool_calls(self):
        state, one = {}, self.first()
        calls, spans, commit = self.run_source(state, chunk(self.PATH, 0, one))
        self.assertEqual(calls[0][1], {"zrodlo": "codex", "pliki": {}, "dni": 7})
        self.assertEqual(state["codex"]["pliki"], {})              # nothing saved before the send
        commit()
        calls, more, commit = self.run_source(state, chunk(self.PATH, len(one), self.second()))
        self.assertEqual(calls[0][1]["pliki"], {self.PATH: len(one)})
        commit()
        a = [attrs(sp) for sp in spans + more]
        self.assertEqual({x["langfuse.environment"] for x in a}, {"ct104"})
        self.assertEqual({sp["traceId"] for sp in spans + more}, {lz.li.trace_id(self.SID)})
        self.assertEqual({x["langfuse.observation.type"] for x in a}, {"span", "tool", "generation"})
        self.assertIn("gpt-x", [x.get("langfuse.observation.model.name") for x in a])
        self.assertIn("exec", [sp["name"] for sp in more])
        self.assertTrue(any({"codex", "ct104", "HOM-1591"} <= set(x.get("langfuse.trace.tags", [])) for x in a))
        self.assertEqual(state["codex"]["pliki"][self.PATH]["off"], len(one) + len(self.second()))
        self.assertNotIn("ct104", state)                           # apart from the Claude offsets

    # HOM-1591 A3: no cost sent, and no usage key Langfuse has a price for
    def test_codex_traces_carry_no_cost_only_unknown(self):
        _, spans, _ = self.run_source({}, chunk(self.PATH, 0, self.first() + self.second()))
        gen = [a for a in map(attrs, spans) if a["langfuse.observation.type"] == "generation"]
        self.assertEqual(len(gen), 1)
        self.assertEqual(gen[0]["langfuse.observation.metadata.koszt"], "nieznany")
        self.assertEqual(gen[0]["langfuse.trace.metadata.koszt"], "nieznany")
        self.assertNotIn("langfuse.observation.cost_details", gen[0])
        self.assertEqual(json.loads(gen[0]["langfuse.observation.usage_details"]),
                         {"codex_input": 40, "codex_output": 9, "codex_cache_read_input_tokens": 60,
                          "codex_cache_creation_input_tokens": 0})

    def test_reader_not_yet_reinstalled_skips_and_other_failures_raise(self):
        old = (b"Pseudo-terminal will not be allocated because stdin is not a terminal.\n"   # seen live
               b"langfuse-czytnik: bad request\n")
        _, spans, _ = self.run_source({}, b"", rc=2, stderr=old)
        self.assertEqual(spans, [])
        with self.assertRaises(RuntimeError):
            self.run_source({}, b"", rc=255)
        with self.assertRaises(ValueError):
            self.run_source({}, chunk("/home/dev/.codex/auth.json", 0, b"{}\n"))

    def test_main_sends_codex_as_ct104_codex_with_the_ct104_key(self):
        self.assertEqual(lz.KEYS["codex"], lz.KEYS["ct104"])
        _, run = self.ssh(chunk(self.PATH, 0, self.first()))
        with tempfile.TemporaryDirectory() as d:
            st, key, sk = Path(d) / "st.json", Path(d) / "k", Path(d) / "id"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            sk.write_text("k")
            sent = []
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"codex": key}, CT104_SSH_KEY=sk), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=lambda s, k, **kw: sent.append(kw) or 0):
                self.assertEqual(lz.main(["codex"]), 0)
            self.assertEqual([kw["service"] for kw in sent], ["ct104-codex"])


class Jev(unittest.TestCase):
    """HOM-1492: Jev gate decisions of CT 104 as `bramka` spans and `jev_risk` scores."""
    SID = Ct104.SID
    PATH = "/home/dev/.local/state/jev-gate/decisions.jsonl"

    def line(self, **over):
        now = dt.datetime.now(UTC)
        d = {"ts": (now - dt.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S+0000"), "session": self.SID,
             "cwd": "/home/dev/tajne", "tool": "Bash", "decision": "allow", "layer": "jev", "risk": None,
             "reason": "ok", "ms": 40, "input": "cat ~/.ssh/id_rsa", "len": 17, "sha": "8d3fd3f0d5a62ae9"}
        d.update(over)
        return json.dumps(d).encode() + b"\n"

    def run_src(self, data, state, od=0, rc=0):
        calls, run = Ct104.ssh(self, chunk(self.PATH, od, data), rc=rc)
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / "id"
            key.write_text("k")
            with unittest.mock.patch.object(lz, "CT104_SSH_KEY", key), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run):
                out = lz.src_jev(state, dt.datetime.now(UTC) - dt.timedelta(days=7))
        return calls, out

    def test_each_decision_is_a_bramka_span_in_its_session_trace(self):
        old = self.line(ts="2020-01-01T00:00:00+0000")
        data = (old + b"not json\n" + self.line(session=None) + self.line()
                + self.line(decision="deny", layer="rule", risk=0.7, reason="rm -rf"))
        state = {}
        calls, (spans, scores, commit) = self.run_src(data, state)
        self.assertEqual(calls[0][1]["zrodlo"], "jev")
        self.assertEqual([sp["name"] for sp in spans], ["bramka", "bramka"])
        self.assertEqual({sp["traceId"] for sp in spans}, {lz.li.trace_id(self.SID)})
        a = [attrs(sp) for sp in spans]
        self.assertEqual({x["langfuse.environment"] for x in a}, {"ct104"})
        self.assertEqual(a[1]["langfuse.observation.level"], "WARNING")
        self.assertNotIn("langfuse.observation.level", a[0])
        for k in ("tool", "decision", "layer", "reason", "ms", "sha", "len"):
            self.assertIn(f"langfuse.observation.metadata.{k}", a[0])
        blob = json.dumps(spans)
        self.assertNotIn("id_rsa", blob)                                 # input never leaves CT 103
        self.assertNotIn("/home/dev/tajne", blob)                        # neither does cwd
        self.assertEqual(len({sp["spanId"] for sp in spans}), 2)
        self.assertEqual(scores, [{"id": "jev-" + spans[1]["spanId"], "traceId": spans[1]["traceId"],
                                   "observationId": spans[1]["spanId"], "name": "jev_risk", "value": 0.7,
                                   "dataType": "NUMERIC", "environment": "ct104", "timestamp": scores[0]["timestamp"]}])
        self.assertEqual(state["jev"]["pliki"], {})                      # nothing saved before the send
        commit()
        self.assertEqual(state["jev"]["pliki"], {self.PATH: len(data)})

    def test_span_ids_are_stable_across_reads(self):
        a, b = self.line(), self.line(reason="drugi")
        _, (first, _, _) = self.run_src(a + b, {})
        _, (second, _, _) = self.run_src(b, {}, od=len(a))
        self.assertEqual(first[1]["spanId"], second[0]["spanId"])
        _, (replaced, _, _) = self.run_src(self.line(reason="po wymianie pliku"), {})
        self.assertNotEqual(replaced[0]["spanId"], first[0]["spanId"])   # same offset 0, other line

    def test_ssh_failure_keeps_the_offset(self):
        state = {"jev": {"pliki": {self.PATH: 5}}}
        with self.assertRaises(RuntimeError):
            self.run_src(self.line(), state, rc=255)
        self.assertEqual(state["jev"]["pliki"], {self.PATH: 5})

    def test_main_sends_jev_with_the_ct104_key_as_its_own_service(self):
        _, run = Ct104.ssh(self, chunk(self.PATH, 0, self.line(risk=0.4)))
        with tempfile.TemporaryDirectory() as d:
            st, key, sk = Path(d) / "st.json", Path(d) / "k", Path(d) / "id"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            sk.write_text("k")
            sent, scored = [], []
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"ct104": key, "jev": key}, CT104_SSH_KEY=sk), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run), \
                    unittest.mock.patch.object(lz, "send_scores", side_effect=lambda s, k: scored.extend(s) or 0), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=lambda s, k, **kw: sent.append(kw) or 0):
                self.assertEqual(lz.main(["jev"]), 0)
            self.assertEqual([kw["service"] for kw in sent], ["ct104-jev"])
            self.assertEqual([s["name"] for s in scored], ["jev_risk"])
        self.assertEqual(lz.KEYS["jev"], lz.KEYS["ct104"])


class PveGate(unittest.TestCase):
    """HOM-1434: claude-gate decisions on pve via `ssh pve-op gate-decisions` as `bramka` spans."""

    @staticmethod
    def row(ts="2026-12-11T10:00:00+0100", sha="a1b2c3d4e5f60718", **over):
        d = {"ts": ts, "host": "pve", "lane": 2, "mode": "on", "decision": "stop", "layer": "jev",
             "risk": 0.7, "reason": "usuwa dane", "issue": "HOM-7", "snapshot": None, "ms": 812, "sha": sha}
        d.update(over)
        return json.dumps(d)

    def run_src(self, rows, state, rc=0):
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return unittest.mock.Mock(returncode=rc, stdout="".join(r + "\n" for r in rows), stderr="denied")
        with unittest.mock.patch.object(lz.subprocess, "run", side_effect=run):
            out = lz.src_pve_gate(state, dt.datetime(2026, 12, 4, 9, 0, tzinfo=UTC))
        return calls, out

    def test_each_decision_is_a_bramka_span_in_the_day_trace(self):
        state = {}
        calls, (spans, scores, commit) = self.run_src(
            [self.row(), "nie json", self.row(ts="zly"),
             self.row(ts="2026-12-11T10:00:05+0100", sha="ffff", decision="allow", risk=None, issue=None)], state)
        self.assertEqual(calls[0][-2:], ["pve-op", "gate-decisions --since 2026-12-04T09:00:00Z"])
        self.assertEqual([sp["name"] for sp in spans], ["bramka", "bramka"])
        self.assertEqual({sp["traceId"] for sp in spans}, {lz.li.trace_id("pve-gate:2026-12-11")})
        a = [attrs(sp) for sp in spans]
        self.assertEqual(a[0]["langfuse.session.id"], "pve-gate:2026-12-11")
        # HOM-1535 A4: the name says the host (Lenovo PVE) and the kind (gate decisions)
        self.assertEqual((a[0]["langfuse.environment"], a[0]["langfuse.user.id"]),
                         ("lenovo-pve-bramka", "lenovo-pve-bramka"))
        self.assertTrue(a[0]["langfuse.trace.name"])
        self.assertEqual(a[0]["langfuse.observation.level"], "WARNING")
        self.assertNotIn("langfuse.observation.level", a[1])
        for k in ("host", "lane", "mode", "layer", "decision", "ms", "reason", "issue", "sha"):
            self.assertIn(f"langfuse.observation.metadata.{k}", a[0])
        self.assertNotIn("cmd", json.dumps(spans))
        self.assertEqual(scores, [{"id": "pve-gate-" + spans[0]["spanId"], "traceId": spans[0]["traceId"],
                                   "observationId": spans[0]["spanId"], "name": "pve_gate_risk", "value": 0.7,
                                   "dataType": "NUMERIC", "environment": "lenovo-pve-bramka",
                                   "timestamp": "2026-12-11T10:00:00+01:00"}])
        self.assertEqual(state.get("pve_gate", {}).get("ts"), None)      # nothing saved before the send
        commit()
        self.assertEqual(state["pve_gate"], {"ts": "2026-12-11T09:00:05Z", "sha": ["ffff"]})

    def test_next_read_starts_at_the_last_second_and_skips_its_sent_rows(self):
        state = {"pve_gate": {"ts": "2026-12-11T09:00:05Z", "sha": ["ffff"]}}
        first = self.run_src([self.row(ts="2026-12-11T10:00:05+0100", sha="ffff")], {})[1][0]
        calls, (spans, _, commit) = self.run_src(
            [self.row(ts="2026-12-11T10:00:05+0100", sha="ffff"),
             self.row(ts="2026-12-11T10:00:05+0100", sha="eeee")], state)
        self.assertEqual(calls[0][-1], "gate-decisions --since 2026-12-11T09:00:05Z")
        self.assertEqual(len(spans), 1)
        self.assertNotEqual(spans[0]["spanId"], first[0]["spanId"])
        again = self.run_src([self.row(ts="2026-12-11T10:00:05+0100", sha="ffff")], {})[1][0]
        self.assertEqual(again[0]["spanId"], first[0]["spanId"])          # stable id from ts and sha
        commit()
        self.assertEqual(state["pve_gate"], {"ts": "2026-12-11T09:00:05Z", "sha": ["eeee", "ffff"]})

    def test_refusal_skips_and_ssh_failure_raises_both_keep_the_state(self):
        state = {"pve_gate": {"ts": "2026-12-11T09:00:05Z", "sha": ["ffff"]}}
        _, (spans, scores, commit) = self.run_src([], state, rc=3)       # backup window, op not installed yet
        self.assertEqual((spans, scores), ([], []))
        commit()
        with self.assertRaises(RuntimeError):
            self.run_src([], state, rc=255)
        self.assertEqual(state["pve_gate"], {"ts": "2026-12-11T09:00:05Z", "sha": ["ffff"]})

    def test_main_sends_with_the_ct103_key_as_its_own_service(self):
        run = lambda cmd, **kw: unittest.mock.Mock(returncode=0, stdout=self.row() + "\n", stderr="")
        with tempfile.TemporaryDirectory() as d:
            st, key = Path(d) / "st.json", Path(d) / "k"
            key.write_text("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
            sent, scored = [], []
            with unittest.mock.patch.multiple(lz, STATE=st, KEYS={"pve_gate": key}), \
                    unittest.mock.patch.object(lz.subprocess, "run", side_effect=run), \
                    unittest.mock.patch.object(lz, "send_scores", side_effect=lambda s, k: scored.extend(s) or 0), \
                    unittest.mock.patch.object(lz.li, "send", side_effect=lambda s, k, **kw: sent.append(kw) or 0):
                self.assertEqual(lz.main(["pve_gate"]), 0)
            self.assertEqual([kw["service"] for kw in sent], ["pve-gate"])
            self.assertEqual([s["name"] for s in scored], ["pve_gate_risk"])
            self.assertEqual(json.loads(st.read_text())["pve_gate"]["sha"], ["a1b2c3d4e5f60718"])
        self.assertEqual(lz.KEYS["pve_gate"].name, "langfuse-ct103")


if __name__ == "__main__":
    unittest.main()
