#!/usr/bin/env python3
"""Tests of .ai/platform/engine/raport/kod/raport (HOM-533). Run: python3 .ai/platform/engine/raport/kod/test_raport.py"""
import importlib.machinery
import importlib.util
import io
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("raport", os.path.join(HERE, "raport"))
_spec = importlib.util.spec_from_loader("raport", _loader)
r = importlib.util.module_from_spec(_spec)
_loader.exec_module(r)

ALLOWED = r.statuses(r.POLICY.read_text(encoding="utf-8"))
BASE = "**Zmiany**\n- karta OKF\n**Weryfikacja**\n- testy na 1a2b3c4, run 123\n"
RW = "**Ruch:** właściciel (merge #590)\n**Wznawia:** merge #590\n"


def problems(tail, base=BASE):
    return r.check(base + tail, ALLOWED)


class PolicyList(unittest.TestCase):
    def test_list_comes_from_policy_m6(self):
        self.assertEqual(ALLOWED, ["gotowe", "częściowo", "zablokowane: <by what>", "nieznane", "nieudane"])

    def test_missing_list_is_an_error(self):
        with self.assertRaises(ValueError):
            r.statuses("- **M6 Report.** no list here")


class Check(unittest.TestCase):
    def test_done_with_sha_passes(self):
        self.assertEqual(problems("**Status:** gotowe\n"), [])

    def test_done_without_sha_fails(self):
        base = "**Zmiany**\n- x\n**Weryfikacja**\n- testy zielone\n"
        self.assertEqual(problems("**Status:** gotowe\n", base), ["status gotowe bez SHA w **Weryfikacja** (M5)"])

    def test_sha_must_be_hex_word(self):
        base = "**Zmiany**\n- x\n**Weryfikacja**\n- HOM-1234567 przeszło\n"
        self.assertTrue(problems("**Status:** gotowe\n", base))

    def test_decimal_run_id_is_not_a_sha(self):
        base = "**Zmiany**\n- x\n**Weryfikacja**\n- CI run 12345678901 zielony\n"
        self.assertEqual(problems("**Status:** gotowe\n", base), ["status gotowe bez SHA w **Weryfikacja** (M5)"])
        base = "**Zmiany**\n- x\n**Weryfikacja**\n- CI zielone, commit 1234567\n"
        self.assertEqual(problems("**Status:** gotowe\n", base), [])

    def test_body_line_starting_with_section_word_is_text(self):
        base = "**Zmiany**\n- x\nStatusy w Linearze bez zmian\nWeryfikacja ręczna później\n**Weryfikacja**\n- abcdef1\n"
        self.assertEqual(problems("**Status:** gotowe\n", base), [])
        self.assertEqual(r.check("## Statusy\n" + BASE + "**Status:** gotowe\n", ALLOWED), [])

    def test_plain_colon_form(self):
        self.assertEqual(problems("Status: częściowo\nRuch: właściciel\nWznawia: merge #1\n"), [])

    def test_missing_status_fails(self):
        self.assertTrue(any("**Status:**" in p for p in problems("")))

    def test_status_outside_list_fails(self):
        for s in ("prawie gotowe", "gotowe do review", "do poprawy", "skutek nieznany", "częściowe"):
            out = problems("**Status:** %s\n%s" % (s, RW))
            self.assertTrue(any("spoza listy" in p for p in out), s)

    def test_partial_without_ruch_fails(self):
        out = problems("**Status:** częściowo\n**Wznawia:** merge #1\n")
        self.assertEqual(out, ["status częściowo bez **Ruch:**"])

    def test_partial_without_wznawia_fails(self):
        out = problems("**Status:** częściowo\n**Ruch:** właściciel\n")
        self.assertEqual(out, ["status częściowo bez **Wznawia:**"])

    def test_partial_with_both_passes(self):
        self.assertEqual(problems("**Status:** częściowo — kod gotowy, feature czeka\n" + RW), [])

    def test_blocked_needs_reason(self):
        self.assertTrue(any("spoza listy" in p for p in problems("**Status:** zablokowane\n" + RW)))
        self.assertEqual(problems("**Status:** zablokowane: brak tokenu\n" + RW), [])
        self.assertEqual(problems("**Status:** zablokowane: brak tokenu\n"),
                         ["status zablokowane bez **Ruch:**", "status zablokowane bez **Wznawia:**"])

    def test_unknown_and_failed_need_ruch(self):
        for s in ("nieznane", "nieudane"):
            self.assertTrue(problems("**Status:** %s\n" % s), s)
            self.assertEqual(problems("**Status:** %s\n%s" % (s, RW)), [], s)

    def test_missing_sections_fail(self):
        out = r.check("**Status:** gotowe 1a2b3c4\n", ALLOWED)
        self.assertIn("brak sekcji **Zmiany** albo jest pusta", out)
        self.assertIn("brak sekcji **Weryfikacja** albo jest pusta", out)

    def test_duplicate_status_flagged(self):
        out = problems("**Status:** gotowe\n**Status:** częściowo\n" + RW)
        self.assertIn("sekcja Status występuje więcej niż raz", out)

    def test_heading_and_colon_forms(self):
        body = "## Zmiany\n- a\n## Weryfikacja\n- b na abcdef1\n**Status**: `gotowe`\n"
        self.assertEqual(r.check(body, ALLOWED), [])

    def test_cli_exit_codes(self):
        old, out = sys.stdin, sys.stdout
        try:
            sys.stdout = io.StringIO()
            sys.stdin = io.StringIO(BASE + "**Status:** gotowe\n")
            self.assertEqual(r.main(["check", "-"]), 0)
            sys.stdin = io.StringIO(BASE + "**Status:** częściowo\n")
            self.assertEqual(r.main(["check", "-"]), 1)
        finally:
            sys.stdin, sys.stdout = old, out


if __name__ == "__main__":
    unittest.main()
