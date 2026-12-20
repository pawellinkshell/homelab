"""Tests of .ai/platform/engine/langfuse/kod/langfuse-cache-raport (HOM-1611 A4)."""
import importlib.machinery
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("langfuse_cache_raport", str(HERE / "langfuse-cache-raport"))
spec = importlib.util.spec_from_loader("langfuse_cache_raport", loader)
cr = importlib.util.module_from_spec(spec)
loader.exec_module(cr)


def gen(sid, at, ctx, read, write, env="laptop", **meta):
    return {"environment": env, "sessionId": sid, "model": "claude-opus-5-5",
            "startTime": f"2026-12-14T{at}Z", "endTime": f"2026-12-14T{at}Z",
            "metadata": dict(meta, context_tokens=ctx),
            "usageDetails": {"cache_read_input_tokens": read, "cache_creation_input_tokens": write}}


class Report(unittest.TestCase):
    def test_figures_per_source(self):
        obs = [
            gen("a", "08:00:00", 50_000, 0, 50_000),                     # before the window
            gen("a", "10:00:00", 100_000, 0, 100_000),                   # no cache_lost: classified here
            gen("b", "10:00:00", 30_000, 0, 30_000),                     # first of a session
            gen("b", "10:01:00", 40_000, 30_000, 10_000, cache_lost=20_000, cache_event="prefix_change"),
            gen("o", "10:00:00", 9, 9, 9, env="orca"),
            # sent before the importer stored cache_lost: a subagent turn is counted, not judged
            gen("s", "10:00:00", 9, 0, 0, env="ct103", sidechain=True, agent_id="x"),
            gen("s", "10:01:00", 9, 0, 0, env="ct103", sidechain=True, agent_id="x"),
        ]
        got = cr.report(obs, "2026-12-14T09:00:00Z", cr.li._task_cost())
        f = got["laptop"]
        # a's second turn: 2 h gap, 50k lost, at 8 - 0.2 USD per million
        self.assertEqual(f["events"]["cold_resume"][0], 1)
        self.assertAlmostEqual(f["events"]["cold_resume"][1], 50_000 * 7.8 / 1e6)
        self.assertEqual(f["cold"]["<70 tys."][0], 1)
        # stored values win; the surcharge is capped at what was written again
        self.assertEqual(f["events"]["prefix_change"][0], 1)
        self.assertAlmostEqual(f["events"]["prefix_change"][1], 10_000 * 7.8 / 1e6)
        self.assertEqual((f["read"], f["write"], f["prefix"]), (30_000, 140_000, [30_000]))
        self.assertEqual(got["ct104"]["gens"], 0)
        self.assertEqual(got["ct103"]["unclassified"], 1)
        self.assertIn("amortyzacja zapisu 0.2", cr.text(got, 1))


if __name__ == "__main__":
    unittest.main()
