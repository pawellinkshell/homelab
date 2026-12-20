#!/usr/bin/env python3
"""Tests for .ai/platform/engine/handoff/kod/handoff-par (HOM-467): the parallel override, with a fake handoff."""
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
        self.fake = Path(self.d.name) / "handoff/kod/handoff"  # the brake is beside it, in tokens/kod
        self.brake = Path(self.d.name) / "tokens/kod/pojemnosc"
        self.fake.parent.mkdir(parents=True)
        self.brake.parent.mkdir(parents=True)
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
        self.assertRegex(par.handoff_path(), r"homelab/\.ai/platform/engine/handoff/kod/handoff$")


    def fake_brake(self, sloty, poziom):
        self.brake.write_text(
            "def zasoby():\n    return {}\n"
            "def hamulec(z, par):\n    return {'sloty': min(%d, par), 'poziom': %d, "
            "'powod': 'zasoby: PSI CPU 70%%'}\n" % (sloty, poziom))

    def test_brake_lowers_the_limit(self):
        """HOM-544: an overloaded CT allows only one handoff session."""
        self.fake_brake(1, 2)
        m = load_par(4).load(str(self.fake))
        m.BUSY[:] = ["a"]
        self.assertEqual(m.active_handoffs(), ["a"])
        m.BUSY[:] = []
        self.assertEqual(m.active_handoffs(), [])

    def test_brake_at_rest_keeps_the_limit(self):
        self.fake_brake(4, 0)
        m = load_par(4).load(str(self.fake))
        m.BUSY[:] = ["a", "b", "c"]
        self.assertEqual(m.active_handoffs(), [])

    def test_brake_off_or_broken_keeps_the_limit(self):
        self.fake_brake(1, 2)
        os.environ["HANDOFF_PAR_BEZ_HAMULCA"] = "1"
        try:
            m = load_par(4).load(str(self.fake))
            m.BUSY[:] = ["a", "b"]
            self.assertEqual(m.active_handoffs(), [])
        finally:
            os.environ.pop("HANDOFF_PAR_BEZ_HAMULCA")
        self.brake.write_text("raise RuntimeError('broken')\n")
        m = load_par(4).load(str(self.fake))
        m.BUSY[:] = ["a", "b"]
        self.assertEqual(m.active_handoffs(), [])


if __name__ == "__main__":
    unittest.main()
