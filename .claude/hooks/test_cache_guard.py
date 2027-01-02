#!/usr/bin/env python3
"""Tests for cache-guard.py (HOM-179, HOM-1606). Run: python3 .claude/hooks/test_cache_guard.py

A fake `claude` first on PATH stands in for Haiku: a real call would spend the 5-hour limit.
"""
import importlib.util
import json
import os
import stat
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache-guard.py")
FAKE = """#!/usr/bin/env python3
import json, os, sys
data = sys.stdin.read()
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "stdin": len(data), "child": os.environ.get("CACHE_GUARD_CHILD")}) + "\\n")
sys.stdout.write(os.environ.get("FAKE_OUT", ""))
sys.exit(int(os.environ.get("FAKE_RC", "0")))
"""
OK_OUT = json.dumps({"type": "result", "subtype": "success", "is_error": False,
                     "result": "Continue HOM-1606: finish the hook tests, then ship through CT 104."})


def entry(minutes_ago, ctx, sidechain=False, uuid="u1", model="claude-opus-5-5"):
    ts = datetime.fromtimestamp(time.time() - minutes_ago * 60, timezone.utc)
    return {"type": "assistant", "uuid": uuid, "isSidechain": sidechain,
            "timestamp": ts.isoformat().replace("+00:00", "Z"),
            "message": {"model": model, "content": [{"type": "text", "text": "Done with step 2."}],
                        "usage": {"input_tokens": 2, "cache_creation_input_tokens": 1000,
                                  "cache_read_input_tokens": ctx - 1002}}}


class CountedFile:
    """Counts the bytes read through read(); any other way of reading the file fails the test."""
    def __init__(self, f):
        self.f, self.n = f, 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.f.close()

    def __getattr__(self, name):
        return getattr(self.f, name)

    def read(self, *a):
        b = self.f.read(*a)
        self.n += len(b)
        return b


class CacheGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)  # HOM-850
        self.transcript = os.path.join(self.tmp, "t.jsonl")
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        fake = os.path.join(bindir, "claude")
        with open(fake, "w") as f:
            f.write(FAKE)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        self.log = os.path.join(self.tmp, "calls.jsonl")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CACHE_GUARD") and k != "CLAUDE_JOB_DIR"}
        self.env.update(HOME=self.tmp, PATH=bindir + os.pathsep + self.env.get("PATH", ""),
                        FAKE_LOG=self.log, FAKE_OUT=OK_OUT)
        self.state = os.path.join(self.tmp, ".cache", "claude-cache-guard")

    def write(self, *entries):
        with open(self.transcript, "w") as f:
            f.write('{"type":"user","message":{"content":"Work on HOM-1606, branch hom-1606."}}\n')
            for e in entries:
                f.write(json.dumps(e) + "\n")

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def run_hook(self, payload=None, env=None):
        payload = payload or {"transcript_path": self.transcript, "session_id": "s1"}
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True,
                           text=True, env=env or self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    # A1: block with idle time, context, cost and the summary path
    def test_blocks_once_with_summary_after_long_break_in_big_session(self):
        self.write(entry(90, 300_000))
        out = self.run_hook()
        self.assertEqual(out["decision"], "block")
        reason = out["reason"]
        self.assertIn("90 min", reason)
        self.assertIn("300 tys.", reason)
        self.assertIn("2,40 USD", reason)  # 300k x 8 USD/M, Opus 1 h cache write
        path = os.path.join(self.state, "handoff-u1.md")
        self.assertIn(path, reason)
        with open(path) as f:
            self.assertIn("Continue HOM-1606", f.read())
        self.assertIsNone(self.run_hook())  # A4: resent prompt goes through

    # A2: Haiku with an explicit model id, condensed transcript, child marked
    def test_summary_asks_haiku_with_explicit_model(self):
        self.write(entry(90, 300_000))
        self.run_hook()
        (call,) = self.calls()
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "claude-haiku-5-5")
        self.assertIn("-p", argv)
        self.assertEqual(call["child"], "1")
        self.assertGreater(call["stdin"], 0)

    def test_summary_input_is_capped(self):
        big = [entry(200 - i, 300_000, uuid="u%d" % i) for i in range(100)]
        for e in big:
            e["message"]["content"][0]["text"] = "x" * 10_000
        self.write(*big)
        self.run_hook()
        (call,) = self.calls()
        self.assertLessEqual(call["stdin"], 250_000)

    def test_child_session_never_runs(self):
        self.write(entry(90, 300_000))
        self.assertIsNone(self.run_hook(env=dict(self.env, CACHE_GUARD_CHILD="1")))
        self.assertEqual(self.calls(), [])

    def test_switch_off(self):  # A6: CACHE_GUARD=0
        self.write(entry(90, 300_000))
        self.assertIsNone(self.run_hook(env=dict(self.env, CACHE_GUARD="0")))

    # A2: no binary or an API error lets the prompt through and says why
    def assert_passes_with_reason(self, env, why):
        self.write(entry(90, 300_000))
        out = self.run_hook(env=env)
        self.assertNotIn("decision", out)
        self.assertIn(why, out["systemMessage"])
        self.assertIn("2,40 USD", out["systemMessage"])
        self.assertIsNone(self.run_hook(env=env))  # no second try for the same message

    def test_missing_claude_passes_with_reason(self):
        self.assert_passes_with_reason(dict(self.env, PATH=os.path.join(self.tmp, "none")), "claude")

    def test_api_error_passes_with_reason(self):
        out = json.dumps({"subtype": "success", "is_error": False, "api_error_status": 429,
                          "result": "You've hit your 5-hour limit"})
        self.assert_passes_with_reason(dict(self.env, FAKE_OUT=out), "429")

    def test_failed_process_passes_with_reason(self):
        self.assert_passes_with_reason(dict(self.env, FAKE_OUT="", FAKE_RC="1"), "exit 1")

    # A3: a summary for the same last message is not made twice
    def test_existing_summary_is_not_redone(self):
        self.write(entry(90, 300_000))
        self.run_hook()
        os.remove(os.path.join(self.state, "s1-u1"))
        self.run_hook()
        self.assertEqual(len(self.calls()), 1)

    def test_new_message_after_break_gets_new_summary(self):
        self.write(entry(200, 300_000, uuid="u1"))
        self.run_hook()
        self.write(entry(200, 300_000, uuid="u1"), entry(90, 300_000, uuid="u2"))
        self.assertEqual(self.run_hook()["decision"], "block")
        self.assertEqual(len(self.calls()), 2)

    def test_advisor_turn_counts_last_message_iteration(self):  # HOM-1080 A1
        e = entry(90, 180_000)  # top level adds up both message iterations
        e["message"]["usage"]["iterations"] = [
            {"type": "message", "input_tokens": 2, "cache_read_input_tokens": 119_000},
            {"type": "message", "input_tokens": 2, "cache_read_input_tokens": 60_000},
            {"type": "advisor_message", "input_tokens": 150_000}]
        self.write(e)
        self.assertIsNone(self.run_hook())  # real context is 60k, under MIN_CONTEXT

    def test_empty_iterations_keeps_top_level(self):  # HOM-1080 A2
        e = entry(90, 300_000)
        e["message"]["usage"]["iterations"] = []
        self.write(e)
        self.assertIn("300 tys.", self.run_hook()["reason"])

    # HOM-2319: nobody resends a message that no human sent, so a block would lose it
    def payload(self, prompt):
        return {"transcript_path": self.transcript, "session_id": "s1", "prompt": prompt}

    def test_task_notification_passes(self):  # A1
        self.write(entry(133, 109_000))
        note = ("<task-notification>\n<task-id>b1</task-id>\n<status>completed</status>\n"
                "</task-notification>")
        self.assertIsNone(self.run_hook(self.payload(note)))
        self.assertEqual(self.calls(), [])
        # A3: the notification did not use up the one-time stop of the human's message
        self.assertEqual(self.run_hook(self.payload("go on"))["decision"], "block")

    def test_background_session_passes_any_prompt(self):  # A2
        self.write(entry(133, 109_000))
        env = dict(self.env, CLAUDE_JOB_DIR=os.path.join(self.tmp, "jobs", "1"))
        self.assertIsNone(self.run_hook(self.payload("go on"), env=env))
        self.assertEqual(self.calls(), [])

    def test_human_prompt_is_stopped_once(self):  # A3, also when it only quotes a notification
        self.write(entry(133, 109_000))
        prompt = self.payload("what does <task-notification> mean?")
        self.assertEqual(self.run_hook(prompt)["decision"], "block")
        self.assertIsNone(self.run_hook(prompt))

    # A5: under the thresholds nothing happens and nothing is called
    def test_short_break_passes(self):
        self.write(entry(20, 300_000))
        self.assertIsNone(self.run_hook())

    def test_thresholds_are_exclusive(self):
        self.write(entry(59.9, 300_000))
        self.assertIsNone(self.run_hook())
        self.write(entry(90, 70_000))
        self.assertIsNone(self.run_hook())
        self.assertEqual(self.calls(), [])

    def test_small_context_passes(self):
        self.write(entry(90, 50_000))
        self.assertIsNone(self.run_hook())
        self.assertEqual(self.calls(), [])

    def test_fast_without_call(self):
        # Guard: a big transcript is read only from its tail, and an active session calls nothing.
        # Counts bytes, not seconds: wall-clock bounds flaked under CT 104 load (HOM-1758).
        filler = {"type": "user", "message": {"content": "y" * 1000}}
        self.write(*([filler] * 3000 + [entry(20, 300_000)]))  # ~3 MB transcript, over TAIL_BYTES
        self.assertIsNone(self.run_hook())
        self.assertEqual(self.calls(), [])
        spec = importlib.util.spec_from_file_location("cache_guard", HOOK)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        files = []
        mod.open = lambda *a, **k: files.append(CountedFile(open(*a, **k))) or files[-1]
        self.assertEqual(mod.last_entry(self.transcript)[1], 300_000)
        self.assertLessEqual(sum(f.n for f in files), mod.TAIL_BYTES)
        self.assertGreater(os.path.getsize(self.transcript), mod.TAIL_BYTES)

    def test_sidechain_entries_are_ignored(self):
        self.write(entry(90, 300_000), entry(1, 300_000, sidechain=True, uuid="side"))
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_bad_input_never_blocks(self):
        self.assertIsNone(self.run_hook({"transcript_path": "/nonexistent"}))
        self.write()
        self.assertIsNone(self.run_hook())

    def test_old_markers_are_pruned(self):
        os.makedirs(self.state)
        old = os.path.join(self.state, "old-1")
        open(old, "w").close()
        os.utime(old, (time.time() - 8 * 86400,) * 2)
        self.write(entry(90, 300_000))
        self.run_hook()
        self.assertFalse(os.path.exists(old))


if __name__ == "__main__":
    unittest.main()
