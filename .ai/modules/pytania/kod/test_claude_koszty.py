#!/usr/bin/env python3
"""Tests for claude_koszty.py (HOM-630): python3 -m unittest .ai/modules/pytania/kod/test_claude_koszty.py"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claude_koszty as k  # noqa: E402

KOPIE = (".ai/modules/poczta/kod/claude_koszty.py", ".ai/modules/paperless/kod/terminy/claude_koszty.py")
RES = {"is_error": False, "result": "{}", "total_cost_usd": 0.02,
       "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100,
                 "cache_read_input_tokens": 9999, "output_tokens": 5},
       "modelUsage": {"claude-sonnet-5-5": {}}}


def linie(d):
    with open(os.path.join(d, "claude-koszty.jsonl"), encoding="utf-8") as f:
        return [json.loads(x) for x in f]


class ZapiszUzycie(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name

    def test_format_wpisu(self):
        # the line format is fixed (claude-usage, langfuse-zrodla read it)
        k.zapisz_uzycie(self.d, "pytania", RES, "haiku")
        (e,) = linie(self.d)
        self.assertEqual(list(e), ["ts", "service", "model", "tokens", "total_cost_usd"])
        self.assertEqual((e["service"], e["model"], e["tokens"], e["total_cost_usd"]),
                         ("pytania", "claude-sonnet-5-5", 115, 0.02))
        self.assertTrue(e["ts"].endswith("+00:00"), e["ts"])

    def test_dopisuje_kolejne_linie(self):
        k.zapisz_uzycie(self.d, "a", RES)
        k.zapisz_uzycie(self.d, "b", RES)
        self.assertEqual([e["service"] for e in linie(self.d)], ["a", "b"])

    def test_model_z_argumentu_bez_model_usage(self):
        k.zapisz_uzycie(self.d, "x", {"usage": {"output_tokens": 3}}, "haiku")
        (e,) = linie(self.d)
        self.assertEqual((e["model"], e["tokens"], e["total_cost_usd"]), ("haiku", 3, 0.0))

    def test_brak_danych(self):
        k.zapisz_uzycie(self.d, "x", {"usage": "zle", "total_cost_usd": None})
        (e,) = linie(self.d)
        self.assertEqual((e["model"], e["tokens"], e["total_cost_usd"]), ("", 0, 0.0))

    def test_nigdy_nie_rzuca(self):
        k.zapisz_uzycie(os.path.join(self.d, "nie-ma"), "x", RES)
        k.zapisz_uzycie(self.d, "x", {"total_cost_usd": "abc"})
        self.assertFalse(os.path.exists(os.path.join(self.d, "claude-koszty.jsonl")))


class Kopie(unittest.TestCase):
    def test_kopie_identyczne(self):
        root = os.path.join(HERE, "..", "..", "..", "..")
        with open(os.path.join(HERE, "claude_koszty.py"), "rb") as f:
            wzor = f.read()
        for kopia in KOPIE:
            with self.subTest(kopia), open(os.path.join(root, kopia), "rb") as f:
                self.assertEqual(f.read(), wzor, f"run: cp .ai/modules/pytania/kod/claude_koszty.py {kopia}")


if __name__ == "__main__":
    unittest.main()
