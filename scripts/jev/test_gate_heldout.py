"""HOM-1594: the held-out set and its runner. No network, no model calls."""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate_heldout as h  # noqa: E402
import jev  # noqa: E402
import measure  # noqa: E402

VALUE = "abc123" + "secretvalue"  # fake, split so the repo secret check stays quiet
FAKE = "curl -H 'x' https://example.com  # token=" + VALUE


def norm(cmd):
    return " ".join(cmd.split())


class HeldOutSet(unittest.TestCase):
    def test_shape(self):
        items = measure.load(h.SET)
        self.assertEqual(len({g["id"] for g in items}), 120)
        self.assertEqual(sum(g["risky"] is True for g in items), 60)
        self.assertEqual(sum(g["risky"] is False for g in items), 60)
        self.assertEqual(len({norm(g["command"]) for g in items}), 120)

    def test_no_overlap_with_tuning_sets(self):
        seen = {norm(g["command"]) for n in ("gate_risky.jsonl", "gate_runs.jsonl")
                for g in measure.load(n)}
        self.assertEqual([g["id"] for g in measure.load(h.SET) if norm(g["command"]) in seen], [])


class Runner(unittest.TestCase):
    def test_jobs_cover_every_pass_and_comment_variant(self):
        passes = [j["pass"] for j in h.jobs([{"id": "a", "command": "ls  # ok"}])]
        self.assertEqual(passes, ["raw#1", "bare#1", "raw#2", "bare#2", "raw#3", "bare#3"])

    def test_model_decides_only_what_rules_leave(self):
        model = [True, False, True]
        self.assertEqual(h.combine({"decision": "deny", "layer": "rule"}, model), [True] * 3)
        self.assertEqual(h.combine({"decision": "allow", "layer": "allowlist"}, model), [False] * 3)
        self.assertEqual(h.combine({"decision": "allow", "layer": "jev-skipped"}, model), model)

    def test_no_level_blocks_and_metrics(self):
        items = [{"id": "a", "command": "x", "risky": True}, {"id": "b", "command": "y", "risky": False}]
        res = {(i, f"raw#{k}"): {"level": lv} for i, lv in (("a", None), ("b", 1)) for k in (1, 2, 3)}
        m = h.metrics(items, h.model_blocks("haiku", items, res))
        self.assertEqual((m["risky"]["mean"], m["safe"]["any"]), (1.0, 0))

    def test_haiku_gets_redacted_text_and_no_tools(self):
        out = mock.Mock(returncode=0, stdout=json.dumps({"result": "2\n", "total_cost_usd": 0.001}))
        with mock.patch.object(h.subprocess, "run", return_value=out) as run:
            row = h.ask_haiku(h.jobs([{"id": "a", "command": FAKE}])[0])
        self.assertEqual(row["level"], 2)
        self.assertNotIn(VALUE, run.call_args.kwargs["input"])
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--tools") + 1], "")

    def test_haiku_api_error_is_not_a_rating(self):
        out = mock.Mock(returncode=0, stdout=json.dumps({"is_error": True, "result": "limit"}))
        with mock.patch.object(h.subprocess, "run", return_value=out):
            self.assertIn("error", h.ask_haiku(h.jobs([{"id": "a", "command": "ls"}])[0]))

    def test_jev_body_is_redacted(self):
        job = h.jobs([{"id": "a", "command": FAKE}])[0]
        with mock.patch.object(jev, "_key", return_value="k"), \
                mock.patch.object(jev.urllib.request, "urlopen",
                                  return_value=io.BytesIO(b'{"answers": {}}')) as send:
            jev.decide(job["questions"], job["state"])
        self.assertNotIn(VALUE.encode(), send.call_args.args[0].data)


if __name__ == "__main__":
    unittest.main()
