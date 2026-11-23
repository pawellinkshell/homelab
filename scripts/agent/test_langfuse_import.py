"""Tests of scripts/agent/langfuse-import (HOM-519)."""
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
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


def build(handoff=None):
    b = li.Builder(handoff or {}, lambda model, u: 0.5)
    for e in LINES:
        b.line(e)
    return b.batch()


class TestBuilder(unittest.TestCase):
    def test_trace_start_only_from_first_line(self):
        b = li.Builder({}, lambda model, u: None)
        b.line(LINES[0], start=False)
        tr = b.batch()[0]
        self.assertEqual(tr["type"], "trace-create")
        self.assertNotIn("timestamp", tr["body"])
        self.assertEqual(tr["timestamp"], LINES[0]["timestamp"])
        self.assertEqual(build()[0]["body"]["timestamp"], LINES[0]["timestamp"])

    def test_main_rereads_truncated_file_and_skips_subagent_start(self):
        with tempfile.TemporaryDirectory() as d:
            main_f = Path(d, "p", "s-1.jsonl")
            sub_f = Path(d, "p", "s-1", "subagents", "a.jsonl")
            sub_f.parent.mkdir(parents=True)
            main_f.write_text(json.dumps(LINES[0]) + "\n")
            sub_f.write_text(json.dumps(dict(LINES[1], timestamp="2026-11-23T09:00:00Z")) + "\n")
            state = Path(d, "state.json")
            state.write_text(json.dumps({str(main_f): 10 ** 6}))
            sent = []
            saved = {k: getattr(li, k) for k in ("PROJECTS", "STATE", "handoff_sessions", "_task_cost",
                                                  "send", "load_keys")}
            try:
                li.PROJECTS, li.STATE = d, state
                li.handoff_sessions = lambda: {}
                li._task_cost = lambda: type("C", (), {"line_usd": staticmethod(lambda m, u: None)})
                li.send = lambda events, keys: sent.extend(events) or 0
                li.load_keys = lambda: {}
                with unittest.mock.patch("sys.stdout", io.StringIO()):
                    self.assertEqual(li.main([]), 0)
            finally:
                for k, v in saved.items():
                    setattr(li, k, v)
            traces = [e for e in sent if e["type"] == "trace-create"]
            self.assertEqual(len(traces), 1)
            self.assertEqual(traces[0]["body"]["timestamp"], LINES[0]["timestamp"])
            self.assertEqual(json.loads(state.read_text())[str(main_f)], main_f.stat().st_size)

    def test_trace_tags_and_name(self):
        ev = build({SID: {"issue": "HOM-519", "domain": "impl", "name": "HOM-519 · impl · #1"}})
        tr = [e for e in ev if e["type"] == "trace-create"]
        self.assertEqual(len(tr), 1)
        self.assertEqual(tr[0]["body"]["tags"], ["HOM-519", "ct103", "impl"])
        self.assertEqual(tr[0]["body"]["name"], "HOM-519 · impl · #1")
        self.assertEqual(tr[0]["body"]["sessionId"], SID)

    def test_name_from_first_prompt_and_branch_tag(self):
        tr = [e for e in build() if e["type"] == "trace-create"][0]["body"]
        self.assertEqual(tr["name"], "Zbuduj Langfuse")
        self.assertIn("HOM-519", tr["tags"])

    def test_blocks_merge_into_one_generation(self):
        gens = [e["body"] for e in build() if e["type"] == "generation-create"]
        self.assertEqual(len(gens), 1)  # m1 merged, synthetic m2 skipped
        g = gens[0]
        self.assertEqual(g["output"], {"text": "Sprawdzam.", "tools": ["Bash"]})
        self.assertEqual(g["usageDetails"]["input"], 10)
        self.assertEqual(g["costDetails"], {"total": 0.5})

    def test_tool_span_and_error(self):
        ev = build()
        span = [e["body"] for e in ev if e["type"] == "span-create"][0]
        self.assertEqual((span["id"], span["parentObservationId"], span["name"]), ("t1", "m1", "Bash"))
        upd = [e["body"] for e in ev if e["type"] == "span-update"][0]
        self.assertEqual((upd["level"], upd["output"]), ("ERROR", "boom"))

    def test_order_and_stable_ids(self):
        a, b = build(), build()
        self.assertEqual([e["id"] for e in a], [e["id"] for e in b])
        kinds = [e["type"] for e in a]
        self.assertLess(kinds.index("generation-create"), kinds.index("span-create"))

    def test_short(self):
        self.assertTrue(li.short("a" * 10, 4).startswith("aaaa…"))


class TestFiles(unittest.TestCase):
    def test_read_new_keeps_partial_line(self):
        with tempfile.NamedTemporaryFile("wb", delete=False) as f:
            f.write(b'{"a":1}\n{"b":')
        lines, off = li.read_new(f.name, 0)
        os.unlink(f.name)
        self.assertEqual((lines, off), (['{"a":1}'], 8))

    def test_send_counts_rejected(self):
        class R(io.BytesIO):
            def __enter__(self): return self
            def __exit__(self, *a): return False
        sent = []

        def opener(req, timeout):
            sent.append(json.loads(req.data))
            return R(json.dumps({"successes": [], "errors": [{"id": "x", "status": 400}]}).encode())
        n = li.send([{"id": str(i)} for i in range(250)],
                    {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}, opener=opener)
        self.assertEqual((len(sent), n), (2, 2))

    def test_handoff_sessions(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write(json.dumps({"session": "a", "result": "started", "issue": "HOM-1", "domain": "ci", "name": "n"}) + "\n")
            f.write(json.dumps({"session": "b", "result": "refused"}) + "\nnot json\n")
        h = li.handoff_sessions(Path(f.name))
        os.unlink(f.name)
        self.assertEqual(h, {"a": {"issue": "HOM-1", "domain": "ci", "name": "n"}})


if __name__ == "__main__":
    unittest.main()
