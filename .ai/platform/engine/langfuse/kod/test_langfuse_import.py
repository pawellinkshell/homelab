"""Tests of .ai/platform/engine/langfuse/kod/langfuse-import (HOM-519)."""
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("langfuse_import", str(HERE / "langfuse-import"))
spec = importlib.util.spec_from_loader("langfuse_import", loader)
li = importlib.util.module_from_spec(spec)
loader.exec_module(li)

SID = "s-1"
LINES = [
    {"type": "user", "sessionId": SID, "timestamp": "2026-11-23T10:00:00Z", "gitBranch": "hom-519-langfuse",
     "cwd": "/x", "message": {"role": "user", "content": "Zbuduj Langfuse\nszczegóły"}},
    {"type": "assistant", "sessionId": SID, "timestamp": "2026-11-23T10:00:05Z", "gitBranch": "hom-519-langfuse",
     "message": {"id": "m1", "model": "claude-opus-4-1", "content": [{"type": "text", "text": "Sprawdzam."}],
                 "usage": {"input_tokens": 10, "output_tokens": 5}}},
    {"type": "assistant", "sessionId": SID, "timestamp": "2026-11-23T10:00:06Z", "gitBranch": "hom-519-langfuse",
     "message": {"id": "m1", "model": "claude-opus-4-1",
                 "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}],
                 "usage": {"input_tokens": 10, "output_tokens": 5}}},
    {"type": "user", "sessionId": SID, "timestamp": "2026-11-23T10:00:07Z",
     "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "boom", "is_error": True}]}},
    {"type": "assistant", "sessionId": SID, "timestamp": "2026-11-23T10:00:08Z",
     "message": {"id": "m2", "model": "<synthetic>", "content": [{"type": "text", "text": "x"}]}},
]


def build(handoff=None, start=True):
    b = li.Builder(handoff or {}, lambda model, u, day=None: 0.5)
    for e in LINES:
        b.line(e, start=start)
    return b, b.batch()


def attrs(sp):
    out = {}
    for a in sp["attributes"]:
        v = a["value"]
        out[a["key"]] = [x["stringValue"] for x in v["arrayValue"]["values"]] if "arrayValue" in v else v["stringValue"]
    return out


def by_type(spans, kind):
    return [sp for sp in spans if attrs(sp)["langfuse.observation.type"] == kind]


class TestCostByType(unittest.TestCase):
    """HOM-1535 A2: task-cost's line_usd split by token type adds up to line_usd."""
    tc = li._task_cost()
    CASES = {
        "split 5m/1h": ("claude-opus-5-5", {"input_tokens": 3, "output_tokens": 400, "cache_read_input_tokens": 9000,
                                            "cache_creation_input_tokens": 3000, "cache_creation": {
                                                "ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 1500}}),
        "haiku long prompt": ("claude-haiku-5-5", {"input_tokens": 5, "output_tokens": 50,
                                                   "cache_read_input_tokens": 120_000}),
        "advisor": ("claude-sonnet-5-5", {"input_tokens": 20, "output_tokens": 30, "iterations": [
            {"type": "message", "input_tokens": 10, "output_tokens": 10, "cache_creation_input_tokens": 200},
            {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 7000,
             "cache_read_input_tokens": 500, "output_tokens": 300},
            {"type": "message", "input_tokens": 10, "output_tokens": 20}]}),
    }

    def test_types_add_up_to_line_usd(self):
        for name, (model, u) in self.CASES.items():
            with self.subTest(name):
                c = self.tc.line_usd_by_type(model, u)
                self.assertAlmostEqual(sum(c.values()), self.tc.line_usd(model, u), places=12)

    def test_keys_are_langfuse_usage_keys(self):
        model, u = self.CASES["split 5m/1h"]
        c = self.tc.line_usd_by_type(model, u)
        # 5 min write 1000 x 5, 1 h write 1500 + 500 unsplit x 8 per million
        self.assertEqual({k: round(v, 9) for k, v in c.items()},
                         {"input": 12e-6, "output": 8000e-6, "cache_read_input_tokens": 1800e-6,
                          "cache_creation_input_tokens": 21000e-6})
        self.assertEqual(set(self.tc.line_usd_by_type(*self.CASES["advisor"])),
                         {"input", "output", "cache_read_input_tokens", "cache_creation_input_tokens",
                          "advisor_input", "advisor_output", "advisor_cache_read_input_tokens",
                          "advisor_cache_creation_input_tokens"})

    def test_unpriced_model_is_none(self):
        self.assertIsNone(self.tc.line_usd_by_type("gpt-x", {"input_tokens": 1}))

    def test_generation_sends_types_and_total(self):
        model, u = self.CASES["split 5m/1h"]
        b = li.Builder({}, self.tc.line_usd, by_type=self.tc.line_usd_by_type)
        b.line(dict(LINES[1], message=dict(LINES[1]["message"], model=model, usage=u)), start=True)
        gen, = by_type(b.batch(), "generation")
        c = json.loads(attrs(gen)["langfuse.observation.cost_details"])
        # Langfuse 4 leaves totalCost empty without "total" (tested on CT 110, 2026-12-13)
        self.assertEqual(c["total"], 0.030812)
        self.assertAlmostEqual(sum(v for k, v in c.items() if k != "total"), c["total"], places=6)


class TestBuilder(unittest.TestCase):
    def test_trace_attrs_on_every_span(self):
        _, spans = build({SID: {"issue": "HOM-519", "domain": "impl", "name": "HOM-519 · impl · #1"}})
        self.assertTrue(spans)
        for sp in spans:
            a = attrs(sp)
            self.assertEqual(a["langfuse.trace.tags"], ["HOM-519", "ct103", "impl"])
            self.assertEqual(a["langfuse.trace.name"], "HOM-519 · impl · #1")
            self.assertEqual(a["langfuse.session.id"], SID)
            self.assertEqual(sp["traceId"], li.trace_id(SID))
            self.assertEqual(len(sp["traceId"]), 32)
            self.assertEqual(len(sp["spanId"]), 16)

    def test_every_span_has_machine_as_user_and_environment(self):
        # HOM-1007 A3, A5: also a pending tool call flushed without trace data
        b = li.Builder({}, lambda model, u, day=None: 0.5, source="laptop")
        for e in LINES:
            b.line(e, start=True)
        flushed = li.Builder({}, None, {"t9": {"id": "t9", "sid": SID, "type": "tool", "parent": "m1",
                                               "name": "Bash", "start": "2026-11-01T00:00:00Z"}}, source="wsl")
        flushed.flush_stale("2026-11-02T00:00:00Z")
        for source, spans in (("laptop", b.batch()), ("wsl", flushed.batch())):
            self.assertTrue(spans)
            for sp in spans:
                a = attrs(sp)
                self.assertEqual((a.get("langfuse.user.id"), a.get("langfuse.environment")), (source, source))

    def test_trace_id_from_uuid_session(self):
        self.assertEqual(li.trace_id("A3F0C2D1-0000-4000-8000-0000000000AB"), "a3f0c2d1000040008000" + "0000000000ab")

    def test_name_and_input_from_first_prompt_only_at_start(self):
        _, spans = build()
        a = attrs(by_type(spans, "span")[0])
        self.assertEqual(a["langfuse.trace.name"], "Zbuduj Langfuse")
        self.assertEqual(a["langfuse.trace.input"], "Zbuduj Langfuse\nszczegóły")
        self.assertIn("HOM-519", a["langfuse.trace.tags"])
        _, later = build(start=False)
        for sp in later:
            self.assertNotIn("langfuse.trace.name", attrs(sp))
            self.assertNotIn("langfuse.trace.input", attrs(sp))

    def test_blocks_merge_into_one_generation(self):
        _, spans = build()
        gens = by_type(spans, "generation")
        self.assertEqual(len(gens), 1)  # m1 merged, synthetic m2 skipped
        a = attrs(gens[0])
        self.assertEqual(json.loads(a["langfuse.observation.output"]), {"text": "Sprawdzam.", "tools": ["Bash"]})
        self.assertEqual(json.loads(a["langfuse.observation.usage_details"])["input"], 10)
        self.assertEqual(json.loads(a["langfuse.observation.cost_details"]), {"total": 0.5})
        self.assertEqual(a["langfuse.observation.model.name"], "claude-opus-4-1")
        self.assertEqual(a["langfuse.trace.output"], "Sprawdzam.")
        self.assertEqual(gens[0]["startTimeUnixNano"], str(1795428005 * 10 ** 9))

    def test_advisor_iterations_in_usage_details(self):
        # HOM-1095 A1: advisor tokens are not in the top-level usage; they get advisor_* keys.
        b = li.Builder({}, lambda model, u, day=None: 0.5)
        u = {"input_tokens": 20, "output_tokens": 30, "iterations": [
            {"type": "message", "input_tokens": 10, "output_tokens": 10},
            {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 7000,
             "cache_read_input_tokens": 500, "output_tokens": 300},
            {"type": "message", "input_tokens": 10, "output_tokens": 20}]}
        b.line(dict(LINES[1], message=dict(LINES[1]["message"], usage=u)), start=True)
        gen, = by_type(b.batch(), "generation")
        self.assertEqual(json.loads(attrs(gen)["langfuse.observation.usage_details"]),
                         {"input": 20, "output": 30, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
                          "advisor_input": 7000, "advisor_output": 300, "advisor_cache_read_input_tokens": 500,
                          "advisor_cache_creation_input_tokens": 0})

    def test_context_is_last_message_iteration_billing_unchanged(self):
        # HOM-1536 A1: the top level sums both "message" iterations; the context is the last one.
        it = lambda kind, read: {"type": kind, "input_tokens": 1, "cache_read_input_tokens": read,
                                 "cache_creation_input_tokens": 100, "output_tokens": 5}
        u = {"input_tokens": 2, "output_tokens": 10, "cache_read_input_tokens": 9000,
             "cache_creation_input_tokens": 200,
             "iterations": [it("message", 4000), it("advisor_message", 7000), it("message", 5000)]}
        entry = dict(LINES[1], message=dict(LINES[1]["message"], usage=u))
        for side, extra in ((False, {}), (True, {"isSidechain": True})):
            b = li.Builder({}, lambda model, u, day=None: 0.5)
            b.line(dict(entry, **extra), start=True)
            a = attrs(by_type(b.batch(), "generation")[0])
            self.assertEqual(a.get("langfuse.observation.metadata.context_tokens"), "5101")
            self.assertEqual("langfuse.observation.metadata.sidechain" in a, side)
            self.assertEqual(json.loads(a["langfuse.observation.usage_details"]),
                             {"input": 2, "output": 10, "cache_read_input_tokens": 9000,
                              "cache_creation_input_tokens": 200, "advisor_input": 1, "advisor_output": 5,
                              "advisor_cache_read_input_tokens": 7000,
                              "advisor_cache_creation_input_tokens": 100})
            self.assertEqual(json.loads(a["langfuse.observation.cost_details"]), {"total": 0.5})

    def test_cache_write_ttl_split_in_metadata(self):
        # HOM-1604 A1: 5 min / 1 h cache writes go to metadata; usage_details keeps its keys.
        def gen(u):
            b = li.Builder({}, lambda model, u, day=None: 0.5)
            b.line(dict(LINES[1], message=dict(LINES[1]["message"], usage=u)), start=True)
            return attrs(by_type(b.batch(), "generation")[0])
        a = gen({"input_tokens": 2, "output_tokens": 10, "cache_creation_input_tokens": 300,
                 "cache_creation": {"ephemeral_5m_input_tokens": 100, "ephemeral_1h_input_tokens": 200}})
        self.assertEqual((a.get("langfuse.observation.metadata.cache_write_5m"),
                          a.get("langfuse.observation.metadata.cache_write_1h")), ("100", "200"))
        self.assertEqual(set(json.loads(a["langfuse.observation.usage_details"])),
                         {"input", "output", "cache_read_input_tokens", "cache_creation_input_tokens"})
        a = gen({"input_tokens": 2, "output_tokens": 10, "cache_creation_input_tokens": 300})
        self.assertEqual((a.get("langfuse.observation.metadata.cache_write_5m"),
                          a.get("langfuse.observation.metadata.cache_write_1h")), ("0", "300"))

    def test_main_reads_advisor_usage_from_transcript(self):
        # HOM-1095 A1: the whole reader, from a transcript file to the sent generation span.
        u = {"input_tokens": 20, "output_tokens": 30, "iterations": [
            {"type": "message", "input_tokens": 10, "output_tokens": 10},
            {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 7000, "output_tokens": 300},
            {"type": "message", "input_tokens": 10, "output_tokens": 20}]}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "p", "s-1.jsonl")
            f.parent.mkdir()
            f.write_text("\n".join(json.dumps(e) for e in [LINES[0], dict(
                LINES[1], message=dict(LINES[1]["message"], usage=u))]) + "\n")
            sent = []
            saved = {k: getattr(li, k) for k in ("PROJECTS", "STATE", "handoff_sessions", "_task_cost",
                                                  "send", "load_keys")}
            try:
                li.PROJECTS, li.STATE = d, Path(d, "state.json")
                li.handoff_sessions = lambda: {}
                li._task_cost = lambda: type("C", (), {"line_usd": staticmethod(lambda m, u, day=None: None),
                                                       "line_usd_by_type": staticmethod(lambda m, u, day=None: None)})
                li.send = lambda spans, keys: sent.extend(spans) or 0
                li.load_keys = lambda: {}
                with unittest.mock.patch("sys.stdout", io.StringIO()):
                    self.assertEqual(li.main([]), 0)
            finally:
                for k, v in saved.items():
                    setattr(li, k, v)
        gen, = by_type(sent, "generation")
        usage = json.loads(attrs(gen)["langfuse.observation.usage_details"])
        self.assertEqual((usage["advisor_input"], usage["advisor_output"]), (7000, 300))

    def test_tool_span_with_result_and_error(self):
        b, spans = build()
        tool = by_type(spans, "tool")[0]
        a = attrs(tool)
        self.assertEqual((tool["name"], tool["parentSpanId"]), ("Bash", li.span_id("m1")))
        self.assertEqual((a["langfuse.observation.level"], a["langfuse.observation.output"]), ("ERROR", "boom"))
        self.assertEqual(tool["status"], {"code": 2})
        self.assertEqual(b.pending, {})

    def test_tool_without_result_waits_then_flushes(self):
        b = li.Builder({}, lambda m, u, day=None: None)
        b.line(LINES[2])
        self.assertEqual(by_type(b.batch(), "tool"), [])
        self.assertIn("t1", b.pending)
        b2 = li.Builder({}, lambda m, u, day=None: None, b.pending)   # next run, from the state
        b2.line(LINES[3])
        tool = by_type(b2.batch(), "tool")[0]
        self.assertEqual((tool["name"], tool["startTimeUnixNano"]), ("Bash", li.ns(LINES[2]["timestamp"])))
        b3 = li.Builder({}, lambda m, u, day=None: None, b.pending)
        b3.flush_stale("2026-11-24T00:00:00")
        flushed = attrs(by_type(b3.batch(), "tool")[0])
        self.assertEqual(flushed["langfuse.observation.level"], "WARNING")
        self.assertNotIn("langfuse.trace.tags", flushed)   # no session data in this run
        self.assertNotIn("langfuse.trace.name", flushed)
        self.assertEqual(b3.pending, {})

    def test_stable_ids_and_parents_first(self):
        _, a = build()
        _, b = build()
        self.assertEqual([sp["spanId"] for sp in a], [sp["spanId"] for sp in b])
        kinds = [attrs(sp)["langfuse.observation.type"] for sp in a]
        self.assertLess(kinds.index("generation"), kinds.index("tool"))

    def test_short(self):
        self.assertTrue(li.short("a" * 10, 4).startswith("aaaa…"))

    def test_main_rereads_truncated_file_and_skips_subagent_start(self):
        with tempfile.TemporaryDirectory() as d:
            main_f = Path(d, "p", "s-1.jsonl")
            sub_f = Path(d, "p", "s-1", "subagents", "a.jsonl")
            sub_f.parent.mkdir(parents=True)
            main_f.write_text(json.dumps(LINES[0]) + "\n")
            sub_f.write_text(json.dumps(dict(LINES[0], uuid="u-sub", isSidechain=False,
                                             message={"content": "podagent"})) + "\n")
            state = Path(d, "state.json")
            state.write_text(json.dumps({str(main_f): 10 ** 6}))
            sent = []
            saved = {k: getattr(li, k) for k in ("PROJECTS", "STATE", "handoff_sessions", "_task_cost",
                                                  "send", "load_keys")}
            try:
                li.PROJECTS, li.STATE = d, state
                li.handoff_sessions = lambda: {}
                li._task_cost = lambda: type("C", (), {"line_usd": staticmethod(lambda m, u, day=None: None),
                                                       "line_usd_by_type": staticmethod(lambda m, u, day=None: None)})
                li.send = lambda spans, keys: sent.extend(spans) or 0
                li.load_keys = lambda: {}
                with unittest.mock.patch("sys.stdout", io.StringIO()):
                    self.assertEqual(li.main([]), 0)
            finally:
                for k, v in saved.items():
                    setattr(li, k, v)
            names = {attrs(sp).get("langfuse.trace.name") for sp in sent}
            self.assertEqual(names, {"Zbuduj Langfuse"})   # not "podagent"
            st = json.loads(state.read_text())
            self.assertEqual(st[str(main_f)], main_f.stat().st_size)
            self.assertEqual(st["_pending"], {})


def reply(mid, ts, read, write, model="claude-opus-5-5", agent=None, its=None):
    """One assistant line; its context is read + write."""
    u = {"input_tokens": 0, "output_tokens": 1, "cache_read_input_tokens": read,
         "cache_creation_input_tokens": write}
    if its:
        u["iterations"] = its
        u["cache_read_input_tokens"] = sum(i["cache_read_input_tokens"] for i in its)
    e = {"type": "assistant", "sessionId": SID, "timestamp": ts,
         "message": {"id": mid, "model": model, "content": [{"type": "text", "text": "x"}], "usage": u}}
    if agent:
        e.update(isSidechain=True, agentId=agent)
    return e


class TestCacheLoss(unittest.TestCase):
    """HOM-1611 A1: cache_lost and cache_event of a generation against the one before it."""
    FIRST = reply("a", "2026-12-14T10:00:00Z", 0, 100_000)

    def run_lines(self, lines, last=None):
        """-> ({span id: (cache_lost, cache_event, version)}, state for the next run)."""
        b = li.Builder({}, lambda model, u, day=None: None, last=last)
        for e in lines:
            b.line(e)
        out = {}
        for sp in by_type(b.batch(), "generation"):
            a = attrs(sp)
            out[sp["spanId"]] = tuple(a.get(k) for k in (
                "langfuse.observation.metadata.cache_lost",
                "langfuse.observation.metadata.cache_event", "langfuse.version"))
        return out, json.loads(json.dumps(b.last))

    def second(self, e):
        return self.run_lines([self.FIRST, e])[0][li.span_id("b")]

    def test_second_generation_gets_cache_lost_and_event(self):
        at = "2026-12-14T10:01:00Z"
        cases = {
            "cold_resume": (reply("b", "2026-12-14T11:00:01Z", 0, 101_000), "100000", "cold_resume"),
            "model_switch": (reply("b", at, 0, 101_000, model="claude-sonnet-5-5"), "100000", "model_switch"),
            "compaction": (reply("b", at, 20_000, 10_000), "80000", "compaction"),
            "prefix_change": (reply("b", at, 89_999, 12_000), "10001", "prefix_change"),
            "small loss": (reply("b", at, 90_000, 11_000), "10000", ""),
            "read above the context": (reply("b", at, 100_500, 500), "0", ""),
        }
        for name, (e, lost, event) in cases.items():
            with self.subTest(name):
                self.assertEqual(self.second(e), (lost, event, event or None))
        self.assertEqual(self.run_lines([self.FIRST])[0][li.span_id("a")], (None, None, None))

    def test_advisor_turn_reads_from_first_message_iteration(self):
        it = lambda kind, read: {"type": kind, "input_tokens": 0, "cache_read_input_tokens": read,
                                 "cache_creation_input_tokens": 0, "output_tokens": 1}
        e = reply("b", "2026-12-14T10:01:00Z", 0, 0,
                  its=[it("message", 60_000), it("advisor_message", 1), it("message", 100_000)])
        self.assertEqual(self.second(e)[0], "40000")

    def test_previous_generation_survives_runs_and_split_replies(self):
        b_line = reply("b", "2026-12-14T11:30:00Z", 0, 101_000)
        _, last = self.run_lines([self.FIRST])
        got, last = self.run_lines([b_line], last)
        self.assertEqual(got[li.span_id("b")][:2], ("100000", "cold_resume"))
        # the rest of reply b in the next run: compared with a, not with itself
        got, last = self.run_lines([dict(b_line, timestamp="2026-12-14T11:30:02Z")], last)
        self.assertEqual(got[li.span_id("b")][:2], ("100000", "cold_resume"))
        # a transcript read again from the start is not compared with a later generation
        got, _ = self.run_lines([self.FIRST], last)
        self.assertEqual(got[li.span_id("a")][:2], (None, None))

    def test_subagent_is_its_own_thread(self):
        sub = reply("s", "2026-12-14T10:00:30Z", 0, 9_000, model="claude-haiku-5-5", agent="x1")
        got, _ = self.run_lines([self.FIRST, sub, reply("b", "2026-12-14T10:01:00Z", 100_000, 500)])
        self.assertEqual(got[li.span_id("s")][:2], (None, None))
        self.assertEqual(got[li.span_id("b")][:2], ("0", ""))


class TestForkedSession(unittest.TestCase):
    """HOM-1957 A2: `claude --resume --fork-session` copies the lines since the last compaction into
    a new transcript: same message.id, uuid and timestamps, only sessionId differs."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir, self.sent = Path(d.name, "p"), []
        self.dir.mkdir()
        self.state = Path(d.name, "state.json")
        cost = type("C", (), {"line_usd": staticmethod(lambda m, u, day=None: 0.5),
                              "line_usd_by_type": staticmethod(lambda m, u, day=None: None)})
        for k, v in {"PROJECTS": d.name, "STATE": self.state, "handoff_sessions": lambda: {},
                     "_task_cost": lambda: cost, "load_keys": lambda: {},
                     "send": lambda spans, keys: self.sent.extend(spans) or 0}.items():
            patch = unittest.mock.patch.object(li, k, v)
            patch.start()
            self.addCleanup(patch.stop)

    @staticmethod
    def lines(sid, n, first=0):
        """Turns first..n-1 of a session: prompt, reply with a tool call, tool result."""
        out = []
        for i in range(first, n):
            at = "2026-12-18T10:%02d:" % i
            out += [{"type": "user", "uuid": "u%d" % i, "sessionId": sid, "timestamp": at + "00Z",
                     "gitBranch": "hom-%d" % (i + 1), "message": {"content": "prompt %d" % i}},
                    dict(reply("m%d" % i, at + "05Z", 50_000 * i, 50_000), sessionId=sid),
                    {"type": "user", "uuid": "r%d" % i, "sessionId": sid, "timestamp": at + "07Z",
                     "message": {"content": [{"type": "tool_result", "tool_use_id": "t%d" % i, "content": "ok"}]}}]
            out[-2]["message"]["content"].append({"type": "tool_use", "id": "t%d" % i, "name": "Bash", "input": {}})
        return out

    def write(self, name, lines, mtime):
        p = self.dir / (name + ".jsonl")
        p.write_text("".join(json.dumps(e) + "\n" for e in lines))
        mtime += time.time() - 10_000
        os.utime(p, (mtime, mtime))

    def tick(self):
        self.sent.clear()
        with unittest.mock.patch("sys.stdout", io.StringIO()):
            self.assertEqual(li.main([]), 0)
        return {(sp["spanId"], sp["traceId"]) for sp in self.sent}

    def ids(self, sid, turns):
        return {(li.span_id(k + str(i)), li.trace_id(sid)) for i in turns for k in "umt"}

    def fork(self):
        """The fork copies turns 1-2 of the original and goes on with its own turn 3."""
        return self.lines("fork", 3, first=1) + [dict(e, sessionId="fork") for e in self.lines("x", 4, first=3)]

    def test_fork_in_a_later_run_sends_only_its_own_lines(self):
        self.write("orig", self.lines("orig", 3), 1000)
        self.assertEqual(self.tick(), self.ids("orig", (0, 1, 2)))
        self.write("fork", self.fork(), 2000)
        self.assertEqual(self.tick(), self.ids("fork", (3,)))
        a = attrs(by_type(self.sent, "generation")[0])
        self.assertEqual(a["langfuse.trace.name"], "prompt 3")
        self.assertEqual(a["langfuse.trace.tags"], ["HOM-4", "ct103"])   # not the branches it copied
        # the copied reply is still the predecessor for cache_lost (context 150000, read 150000)
        self.assertEqual(a["langfuse.observation.metadata.cache_lost"], "0")
        self.assertEqual(self.tick(), set())

    def test_fork_and_original_new_in_one_run(self):
        # "a-fork" sorts first by name; the original was written last before the fork
        self.write("a-fork", self.fork(), 2000)
        self.write("orig", self.lines("orig", 3), 1000)
        self.assertEqual(self.tick(), self.ids("orig", (0, 1, 2)) | self.ids("fork", (3,)))
        texts = [json.loads(attrs(sp)["langfuse.observation.output"])["text"] for sp in by_type(self.sent, "generation")]
        self.assertEqual(texts, ["x"] * 4)   # the copy is not merged into the original's reply

    def test_state_from_before_the_fix_learns_the_ids_already_sent(self):
        self.write("orig", self.lines("orig", 3), 1000)
        size = (self.dir / "orig.jsonl").stat().st_size
        self.state.write_text(json.dumps({str(self.dir / "orig.jsonl"): size}))
        self.write("fork", self.fork(), 2000)
        self.assertEqual(self.tick(), self.ids("fork", (3,)))

    def test_same_session_read_again_is_sent_again(self):
        self.write("orig", self.lines("orig", 3), 1000)
        self.tick()
        self.write("orig", self.lines("orig", 2), 3000)   # shorter: read from the start
        self.assertEqual(self.tick(), self.ids("orig", (0, 1)))


class TestSource(unittest.TestCase):
    """HOM-976 A2/A3: LANGFUSE_ZRODLO names the machine (tag, service, key file); Windows paths."""

    def test_source_tag_replaces_ct103(self):
        b = li.Builder({}, lambda model, u, day=None: None, source="laptop")
        for e in LINES:
            b.line(e)
        tags = {t for sp in b.batch() for t in attrs(sp).get("langfuse.trace.tags", [])}
        self.assertIn("laptop", tags)
        self.assertNotIn("ct103", tags)

    def test_default_source_is_ct103(self):
        _, spans = build()
        self.assertIn("ct103", attrs(spans[0])["langfuse.trace.tags"])

    def test_source_from_env(self):
        self.assertEqual(li.source_of({}), "ct103")
        self.assertEqual(li.source_of({"LANGFUSE_ZRODLO": "wsl"}), "wsl")
        self.assertEqual(li.source_of({"LANGFUSE_ZRODLO": "laptop"}), "laptop")
        for bad in ("../x", "ct104", "orca"):        # only the listed machines lift the guard
            with self.assertRaises(SystemExit):
                li.source_of({"LANGFUSE_ZRODLO": bad})
        self.assertEqual(li.keys_path("wsl", {}).name, "langfuse-wsl")
        self.assertEqual(li.keys_path("ct103", {"LANGFUSE_KEYS": "/k"}), Path("/k"))
        # review B5: a named machine always reads its own key, never the override
        self.assertEqual(li.keys_path("wsl", {"LANGFUSE_KEYS": "/k"}).name, "langfuse-wsl")

    def test_guard_only_for_ct103(self):
        self.assertTrue(li.needs_ct103("ct103"))
        self.assertFalse(li.needs_ct103("wsl"))

    def test_windows_paths(self):
        self.assertTrue(li.is_subagent(r"C:\Users\p\.claude\projects\x\s-1\subagents\a.jsonl"))
        self.assertTrue(li.is_subagent("/home/c/.claude/projects/x/s-1/subagents/a.jsonl"))
        self.assertFalse(li.is_subagent(r"C:\Users\p\.claude\projects\x\s-1.jsonl"))
        self.assertEqual(li.issue_of({"cwd": r"C:\repo\.claude\worktrees\hom-976"}), "HOM-976")


class TestFiles(unittest.TestCase):
    def test_read_new_keeps_partial_line(self):
        with tempfile.NamedTemporaryFile("wb", delete=False) as f:
            f.write(b'{"a":1}\n{"b":')
        lines, off = li.read_new(f.name, 0)
        os.unlink(f.name)
        self.assertEqual((lines, off), (['{"a":1}'], 8))

    def test_send_otlp_batches_and_counts_rejected(self):
        class R(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        sent = []

        def opener(req, timeout):
            sent.append((req.full_url, json.loads(req.data)))
            return R(json.dumps({"partialSuccess": {"rejectedSpans": 2, "errorMessage": "x"}}).encode())
        with unittest.mock.patch("sys.stderr", io.StringIO()):
            n = li.send([{"spanId": str(i)} for i in range(250)],
                        {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}, opener=opener)
        self.assertEqual((len(sent), n), (2, 4))
        self.assertTrue(sent[0][0].endswith("/api/public/otel/v1/traces"))
        self.assertEqual(len(sent[0][1]["resourceSpans"][0]["scopeSpans"][0]["spans"]), 200)

    def test_handoff_sessions(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write(json.dumps({"session": "a", "result": "started", "issue": "HOM-1", "domain": "ci", "name": "n"}) + "\n")
            f.write(json.dumps({"session": "b", "result": "refused"}) + "\nnot json\n")
        h = li.handoff_sessions(Path(f.name))
        os.unlink(f.name)
        self.assertEqual(h, {"a": {"issue": "HOM-1", "domain": "ci", "name": "n"}})


if __name__ == "__main__":
    unittest.main()
