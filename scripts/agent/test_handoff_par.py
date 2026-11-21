#!/usr/bin/env python3
"""Tests for scripts/agent/handoff-par (HOM-467): the parallel override, with a fake handoff."""
import importlib.machinery
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAKE = '''
BUSY = []
def active_handoffs(live=None):
    return list(BUSY)
def main():
    return 10 + len(active_handoffs())
'''


def load_par(parallel):
    os.environ["HANDOFF_PARALLEL"] = str(parallel)
    loader = importlib.machinery.SourceFileLoader("handoff_par", str(HERE / "handoff-par"))
    spec = importlib.util.spec_from_loader("handoff_par", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Override(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.fake = Path(self.d.name) / "handoff"
        self.fake.write_text(FAKE)

    def tearDown(self):
        self.d.cleanup()
        os.environ.pop("HANDOFF_PARALLEL", None)

    def test_below_limit_counts_as_free(self):
        m = load_par(4).load(str(self.fake))
        m.BUSY[:] = ["a", "b", "c"]
        self.assertEqual(m.active_handoffs(), [])
        self.assertEqual(m.main(), 10)

    def test_at_limit_keeps_the_guard(self):
        m = load_par(2).load(str(self.fake))
        m.BUSY[:] = ["a", "b"]
        self.assertEqual(m.active_handoffs(), ["a", "b"])

    def test_daily_limit_default(self):
        os.environ.pop("HANDOFF_DAILY_LIMIT", None)
        load_par(4)
        self.assertEqual(os.environ["HANDOFF_DAILY_LIMIT"], "100")

    def test_fallback_without_worktree(self):
        par = load_par(4)
        par.WT = "/nonexistent/main-ro"
        self.assertTrue(par.handoff_path().endswith("homelab/scripts/agent/handoff"))


if __name__ == "__main__":
    unittest.main()
