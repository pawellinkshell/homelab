"""Tests of .ai/platform/engine/langfuse/kod/langfuse_codex.py (HOM-1435); invented content in real rollout line shapes."""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import langfuse_codex as lc  # noqa: E402

loader = importlib.machinery.SourceFileLoader("langfuse_import_codex", str(HERE / "langfuse-import"))
spec = importlib.util.spec_from_loader("langfuse_import_codex", loader)
li = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = li  # --codex hands the module itself to the parser
with unittest.mock.patch.dict(os.environ, {"LANGFUSE_ZRODLO": "laptop"}):
    loader.exec_module(li)


def line(kind, second, **payload):
    return {"type": kind, "timestamp": f"2026-12-11T10:00:{second:02d}Z", "payload": payload}


def message(second, role, text):
    return line("response_item", second, type="message", role=role, content=[{"type": "output_text", "text": text}])


def prompt(second, text):
    return line("event_msg", second, type="item_completed",
                item={"type": "UserMessage", "content": [{"type": "text", "text": text}]})


LINES = [
    line("session_meta", 0, session_id="01a2-s", cwd="C:\\x", git={"branch": "pawel/hom-1435-codex"}),
    line("event_msg", 0, type="task_started", turn_id="external-import-turn-1"),
    prompt(1, "zaimportowane z Claude"),
    message(1, "assistant", "stara odpowiedź"),
    line("event_msg", 2, type="task_complete"),
    line("event_msg", 2, type="task_started", turn_id="rollout-255"),   # HOM-1495: also an import
    message(2, "assistant", "[external_agent_tool_call: Bash] z Claude"),
    line("event_msg", 2, type="task_complete"),
    line("event_msg", 3, type="task_started", turn_id="01a2b3c4-0000-7000-8000-000000000001"),
    line("turn_context", 3, model="gpt-x"),
    message(3, "user", "<environment_context>"),
    prompt(4, "Sprawdź wersję gita\nszczegóły"),
    message(5, "assistant", "Sprawdzam."),
    line("response_item", 6, type="custom_tool_call", call_id="c1", name="exec", input="git --version"),
    line("token_usage_record", 7, response_id="r1", model="gpt-x",
         usage={"input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 9}),
    line("event_msg", 8, type="item_completed", item={"type": "CommandExecution", "id": "e1"}),
    line("response_item", 9, type="custom_tool_call_output", call_id="c1",
         output=[{"type": "input_text", "text": "git version 2"}]),
    message(10, "assistant", "Gotowe."),
    line("event_msg", 11, type="task_complete"),
]


def attrs(sp):
    out = {}
    for a in sp["attributes"]:
        v = a["value"]
        out[a["key"]] = [x["stringValue"] for x in v["arrayValue"]["values"]] if "arrayValue" in v else v["stringValue"]
    return out


class TestCodex(unittest.TestCase):
    def run_build(self, chunks):
        """Write the chunks one by one, building after each, as the scheduled runs do."""
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "rollout-x.jsonl"
            state, spans = {}, []
            with unittest.mock.patch.object(lc, "SESSIONS", d):
                for chunk in chunks:
                    with open(path, "a", encoding="utf-8") as f:
                        f.writelines(json.dumps(e) + "\n" for e in chunk)
                    b, state, _ = lc.build(li, state, 7)
                    spans += b.batch()
                    state = json.loads(json.dumps(dict(state, _pending=b.pending)))
            return spans

    def check(self, spans):
        got = [attrs(sp) for sp in spans]
        text = json.dumps(got, ensure_ascii=False)
        for absent in ("zaimportowane", "stara odpowiedź", "environment_context"):
            self.assertNotIn(absent, text)
        by = {t: [a for a in got if a["langfuse.observation.type"] == t] for t in ("span", "generation", "tool")}
        self.assertEqual([len(by["span"]), len(by["generation"]), len(by["tool"])], [1, 2, 1])
        first = by["generation"][0]
        self.assertEqual(first["langfuse.observation.model.name"], "gpt-x")
        self.assertEqual(json.loads(first["langfuse.observation.usage_details"]),
                         {"input": 40, "output": 9, "cache_read_input_tokens": 60, "cache_creation_input_tokens": 0})
        for a in got:
            self.assertNotIn("langfuse.observation.cost_details", a)
            self.assertEqual(a["langfuse.environment"], "laptop")
            self.assertEqual(a["langfuse.trace.metadata.koszt"], "nieznany")
            self.assertEqual(a["langfuse.trace.tags"], ["HOM-1435", "codex", "laptop"])
        tool = by["tool"][0]
        self.assertEqual((tool["langfuse.observation.input"], tool["langfuse.observation.output"]),
                         ("git --version", "git version 2"))
        parent = [sp for sp in spans if sp["name"] == "exec"][0]["parentSpanId"]
        self.assertEqual(parent, li.span_id("r1"))

    def test_one_run(self):
        spans = self.run_build([LINES])
        self.check(spans)
        self.assertEqual(attrs(spans[-1])["langfuse.observation.type"], "tool")

    def test_split_between_runs(self):
        # the call, its usage record and its output arrive in separate ticks
        self.check(self.run_build([LINES[:11], LINES[11:13], LINES[13:]]))

    def test_run_sends_as_laptop_codex_with_own_state(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "rollout-x.jsonl").write_text("".join(json.dumps(e) + "\n" for e in LINES), encoding="utf-8")
            with unittest.mock.patch.object(lc, "SESSIONS", d), \
                    unittest.mock.patch.object(li, "STATE", Path(d) / "langfuse-import.json"), \
                    unittest.mock.patch.object(li, "load_keys", return_value={}), \
                    unittest.mock.patch.object(li, "send", return_value=0) as send:
                self.assertEqual(li.main(["--codex"]), 0)
            self.assertEqual(send.call_args.kwargs["service"], "laptop-codex")
            self.assertTrue((Path(d) / "langfuse-codex.json").exists())
            self.assertFalse((Path(d) / "langfuse-import.json").exists())


if __name__ == "__main__":
    unittest.main()
