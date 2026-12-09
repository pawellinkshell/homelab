#!/usr/bin/env python3
"""Tests for find_cutoff() in analyze.py (HOM-117/118). Needs numpy, so run it in the essentia container:

  docker exec -i -e ANALYZE=/app/analyze.py essentia python3 - < .ai/modules/beets/kod/essentia/test_find_cutoff.py

Without numpy (e.g. CT 103) the tests are skipped. Only find_cutoff() is taken from analyze.py: importing the
module would load the TensorFlow models.
"""
import ast
import os
import unittest

try:
    import numpy as np
except ImportError:
    np = None

HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else "."
SOURCE = os.environ.get("ANALYZE", os.path.join(HERE, "analyze.py"))


def load_find_cutoff():
    tree = ast.parse(open(SOURCE, encoding="utf-8").read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "find_cutoff")
    scope = {"np": np}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), SOURCE, "exec"), scope)
    return scope["find_cutoff"]


BAND = 200.0  # Hz per band, as in cutoff()
BANDS = 110  # 0-22 kHz


def spectrum(edge_hz=None, cliff=40.0, slope=0.0):
    """Band levels in dB: flat at -20 dB (minus `slope` dB per kHz), `cliff` dB lower from `edge_hz` up."""
    bands = np.array([-20.0 - slope * i * BAND / 1000 for i in range(BANDS)])
    if edge_hz:
        bands[int(edge_hz / BAND):] -= cliff
    return bands


@unittest.skipIf(np is None, "numpy missing: run in the essentia container")
class FindCutoff(unittest.TestCase):
    def setUp(self):
        self.find = load_find_cutoff()

    def assertEdge(self, found, edge):
        # A step steeper than `drop` still passes one band above the edge (the window then holds one low band),
        # so the result may be up to one band (200 Hz) higher. Precise enough for the 17 kHz report threshold.
        self.assertTrue(edge <= found <= edge + BAND, f"{found} not in [{edge}, {edge + BAND}]")

    def test_128_kbps_low_pass(self):
        self.assertEdge(self.find(spectrum(16000), BAND), 16000)

    def test_320_kbps_low_pass_near_20_khz(self):
        self.assertEdge(self.find(spectrum(19800), BAND), 19800)

    def test_full_band_has_no_cutoff(self):
        self.assertEqual(self.find(spectrum(), BAND), 0)

    def test_gradual_roll_off_is_not_a_cliff(self):
        # Little treble: -3 dB per kHz is 66 dB over 22 kHz, but never 25 dB within 600 Hz.
        self.assertEqual(self.find(spectrum(slope=3.0), BAND), 0)

    def test_small_step_is_ignored(self):
        self.assertEqual(self.find(spectrum(16000, cliff=10.0), BAND), 0)

    def test_cliff_below_10_khz_is_ignored(self):
        # 8 kHz: speech or an old recording, not an MP3 encoder low-pass.
        self.assertEqual(self.find(spectrum(8000), BAND), 0)

    def test_highest_cliff_wins(self):
        bands = spectrum(19000)
        bands[int(12000 / BAND):int(19000 / BAND)] -= 30  # a dip at 12 kHz, then the real edge at 19 kHz
        bands[int(19000 / BAND):] -= 30
        self.assertEdge(self.find(bands, BAND), 19000)


if __name__ == "__main__":
    unittest.main()
