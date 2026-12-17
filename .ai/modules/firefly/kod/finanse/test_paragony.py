#!/usr/bin/env python3
"""Unit tests for the receipt reader (HOM-158). No network and no model call: everything is made up.

Run: python3 .ai/modules/firefly/kod/finanse/test_paragony.py
"""
import datetime
import importlib.util
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal as D
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("paragony", os.path.join(HERE, "paragony.py"))
pg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pg)

TODAY = datetime.date(2026, 11, 12)


def item(name, value, discount=0, category="inne", qty=1):
    return {"nazwa": name, "ilosc": qty, "cena_jedn": value, "wartosc": value, "rabat": discount, "kategoria": category}


def receipt(**changes):
    base = {"czy_paragon": True, "sklep": "Sklep Żółw", "data": "2026-10-31", "suma": 12.48, "waluta": "PLN",
            "pozycje": [item("Chleb", 4.99, category="pieczywo"), item("Ser", 8.99, 1.5, "nabiał i jaja")], "uwagi": ""}
    base.update(changes)
    return base


def split(amount, date, description="Zakupy", destination="Sklep", **extra):
    return dict({"amount": amount, "currency_code": "PLN", "date": date + "T00:00:00+01:00", "description": description,
                 "destination_name": destination, "source_name": "Konto A", "category_name": None,
                 "foreign_amount": None, "foreign_currency_code": None}, **extra)


class FakeFirefly:
    def __init__(self, splits):
        self.groups = [{"id": str(n), "attributes": {"transactions": [s]}} for n, s in enumerate(splits, 1)]
        self.queries = []

    def pages(self, path, **query):
        self.queries.append((path, query))
        return iter(self.groups)

    def call(self, method, *args, **kwargs):
        raise AssertionError(f"the reader must only read from Firefly III, got {method}")


class CheckTest(unittest.TestCase):
    def test_consistent_receipt_has_no_reasons(self):
        self.assertEqual(pg.check(receipt(), TODAY), [])
        self.assertEqual(pg.lines_total(receipt()), D("12.48"))

    def test_float_noise_does_not_break_the_sum(self):
        rows = [item("a", 0.1), item("b", 0.2), item("c", 0.3)]
        self.assertEqual(pg.check(receipt(pozycje=rows, suma=0.6), TODAY), [])

    def test_sum_mismatch_is_reported_with_the_difference(self):
        reasons = pg.check(receipt(suma=13.48), TODAY)
        self.assertEqual(len(reasons), 1)
        self.assertIn("12.48", reasons[0])
        self.assertIn("-1.00", reasons[0])

    def test_general_discount_line_counts_as_negative(self):
        rows = [item("Chleb", 4.99), item("Kupon", -2.00, category=pg.DISCOUNTS)]
        self.assertEqual(pg.check(receipt(pozycje=rows, suma=2.99), TODAY), [])

    def test_missing_date_total_shop_and_items(self):
        reasons = " | ".join(pg.check(receipt(data="", suma=0, sklep="", pozycje=[]), TODAY))
        for text in ("brak daty", "brak sumy", "brak nazwy sklepu", "brak pozycji"):
            self.assertIn(text, reasons)

    def test_future_date_and_bad_date(self):
        self.assertIn("przyszłości", pg.check(receipt(data="2026-12-01"), TODAY)[0])
        self.assertIn("brak daty", pg.check(receipt(data="31.10.2026"), TODAY)[0])

    def test_bad_amount_and_unknown_category(self):
        rows = [item("Chleb", "4,99"), item("Coś", 1, category="kosmos")]
        reasons = " | ".join(pg.check(receipt(pozycje=rows), TODAY))
        self.assertIn("nieczytelną kwotą", reasons)
        self.assertIn("spoza listy", reasons)

    def test_not_a_receipt(self):
        self.assertEqual(pg.check(receipt(czy_paragon=False), TODAY), ["to nie wygląda na paragon"])

    def test_reader_note_alone_is_no_reason(self):
        self.assertEqual(pg.check(receipt(uwagi="Zdjęcie lekko krzywe."), TODAY), [])

    def test_schema_lists_every_category_once(self):
        enum = pg.SCHEMA["properties"]["pozycje"]["items"]["properties"]["kategoria"]["enum"]
        self.assertEqual(enum, list(pg.CATEGORIES))
        self.assertEqual(len(set(enum)), len(enum))
        self.assertIn("inne", enum)


class ClaudeTest(unittest.TestCase):
    def test_command_gives_only_the_read_tool_and_the_schema(self):
        cmd = pg.claude_command("paragon.jpg", "sonnet")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "Read")
        self.assertEqual(cmd[cmd.index("--allowedTools") + 1], "Read")
        self.assertEqual(json.loads(cmd[cmd.index("--json-schema") + 1]), pg.SCHEMA)
        self.assertIn("--no-session-persistence", cmd)
        self.assertIn("paragon.jpg", cmd[cmd.index("-p") + 1])
        self.assertNotIn("{", cmd[cmd.index("-p") + 1].replace('"', ""))  # every placeholder filled

    def test_reply_with_structured_output(self):
        self.assertEqual(pg.parse_reply(json.dumps({"type": "result", "structured_output": receipt()}))["sklep"], "Sklep Żółw")

    def test_reply_with_json_in_text_and_event_list(self):
        text = "Oto wynik:\n```json\n" + json.dumps(receipt()) + "\n```"
        self.assertEqual(pg.parse_reply(json.dumps({"result": text}))["suma"], 12.48)
        events = [{"type": "system"}, {"type": "result", "structured_output": receipt()}]
        self.assertEqual(pg.parse_reply(json.dumps(events))["data"], "2026-10-31")

    def test_bad_replies_raise(self):
        for stdout in ("", "not json", json.dumps({"is_error": True, "result": "limit"}),
                       json.dumps({"result": "nie umiem"}), json.dumps({"structured_output": {"sklep": "x"}}), "[]"):
            with self.assertRaises(pg.ReadError, msg=stdout):
                pg.parse_reply(stdout)

    def test_read_receipt_runs_in_a_private_copy(self):
        seen = {}

        def run(cmd, cwd, **kwargs):
            seen["files"] = os.listdir(cwd)
            seen["mode"] = stat.S_IMODE(os.stat(cwd).st_mode)
            seen["cmd"] = cmd
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"structured_output": receipt()}), "")

        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "IMG_0001.JPG")
            with open(path, "wb") as fh:
                fh.write(b"\xff\xd8")
            with open(os.path.join(folder, "inny-plik.txt"), "w") as fh:
                fh.write("x")
            got = pg.read_receipt(path, "haiku", run=run)
        self.assertEqual(got["sklep"], "Sklep Żółw")
        self.assertEqual(seen["files"], ["paragon.jpg"])
        self.assertEqual(seen["mode"], 0o700)
        self.assertEqual(seen["cmd"][seen["cmd"].index("--model") + 1], "haiku")

    def test_read_receipt_errors(self):
        def missing(*args, **kwargs):
            raise FileNotFoundError()

        def slow(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd, 1)

        def failed(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 1, "", "not logged in")

        with tempfile.NamedTemporaryFile(suffix=".png") as fh:
            for run, text in ((missing, "nie ma programu"), (slow, "nie odpowiedział"), (failed, "not logged in")):
                with self.assertRaises(pg.ReadError) as ctx:
                    pg.read_receipt(fh.name, run=run)
                self.assertIn(text, str(ctx.exception))


class FakeResponse:
    def __init__(self, body, kind):
        self.body, self.headers = body, {"Content-Type": kind}

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class PaperlessTest(unittest.TestCase):
    def test_download_sends_the_token_and_writes_a_private_file(self):
        seen = {}

        def opener(req, timeout):
            seen["url"], seen["auth"], seen["method"] = req.full_url, req.get_header("Authorization"), req.get_method()
            return FakeResponse(b"%PDF-1.7", "application/pdf; charset=binary")

        with tempfile.TemporaryDirectory() as folder:
            path = pg.fetch_document(42, "t" * 32, folder, opener)
            self.assertEqual(os.path.basename(path), "dokument-42.pdf")
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), b"%PDF-1.7")
        self.assertTrue(seen["url"].endswith("/api/documents/42/download/?original=true"))
        self.assertEqual(seen["auth"], "Token " + "t" * 32)
        self.assertEqual(seen["method"], "GET")

    def test_unsupported_type_and_http_error_exit_without_the_token(self):
        def html(req, timeout):
            return FakeResponse(b"<html>", "text/html")

        def denied(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b""))

        with tempfile.TemporaryDirectory() as folder:
            for opener, text in ((html, "text/html"), (denied, "HTTP 403")):
                with self.assertRaises(SystemExit) as ctx:
                    pg.fetch_document(7, "t" * 32, folder, opener)
                self.assertIn(text, str(ctx.exception))
                self.assertNotIn("t" * 32, str(ctx.exception))
            self.assertEqual(os.listdir(folder), [])


class MatchTest(unittest.TestCase):
    def test_words_drop_diacritics_and_company_noise(self):
        self.assertEqual(pg.words("Sklep ŻÓŁW Sp. z o.o. Łódź"), {"zolw", "lodz"})

    def test_single_candidate_by_amount_within_the_window(self):
        ff = FakeFirefly([split("12.480000000000", "2026-11-02", "ZAKUP KARTA 1234"), split("12.49", "2026-10-31"),
                          split("12.48", "2026-11-06"), split("12.48", "2026-10-29")])
        found = pg.candidates(ff, receipt())
        self.assertEqual([(c["id"], c["dni_po_zakupie"]) for c in found], [("1", 2)])
        self.assertEqual(ff.queries, [("/transactions", {"type": "withdrawal", "start": "2026-10-30", "end": "2026-11-05"})])
        chosen, verdict = pg.choose(found)
        self.assertEqual(chosen["id"], "1")
        self.assertIn("jedna", verdict)

    def test_shop_name_decides_between_equal_amounts(self):
        ff = FakeFirefly([split("12.48", "2026-10-31", "Apteka"), split("12.48", "2026-11-01", "ZOLW WROCLAW PL", "Żółw")])
        found = pg.candidates(ff, receipt())
        self.assertEqual([c["id"] for c in found], ["2", "1"])  # the named one first
        self.assertEqual(pg.choose(found)[0]["id"], "2")

    def test_ambiguous_when_the_name_does_not_decide(self):
        both = FakeFirefly([split("12.48", "2026-10-31", "Żółw"), split("12.48", "2026-11-01", "Żółw")])
        neither = FakeFirefly([split("12.48", "2026-10-31", "Apteka"), split("12.48", "2026-11-01", "Kiosk")])
        for ff in (both, neither):
            chosen, verdict = pg.choose(pg.candidates(ff, receipt()))
            self.assertIsNone(chosen)
            self.assertIn("niejednoznaczne: 2", verdict)

    def test_no_candidate_and_unusable_receipt(self):
        self.assertEqual(pg.choose(pg.candidates(FakeFirefly([split("99.00", "2026-10-31")]), receipt()))[0], None)
        ff = FakeFirefly([split("12.48", "2026-10-31")])
        self.assertEqual(pg.candidates(ff, receipt(data="")), [])
        self.assertEqual(pg.candidates(ff, receipt(suma=0)), [])
        self.assertEqual(ff.queries, [])

    def test_foreign_currency_receipt_matches_the_foreign_amount(self):
        ff = FakeFirefly([split("54.10", "2026-10-31", foreign_amount="12.480000", foreign_currency_code="EUR"),
                          split("12.48", "2026-10-31")])
        self.assertEqual([c["id"] for c in pg.candidates(ff, receipt(waluta="EUR"))], ["1"])
        self.assertEqual([c["id"] for c in pg.candidates(ff, receipt())], ["2"])


class ReportTest(unittest.TestCase):
    def test_report_with_match(self):
        out = pg.report(receipt(), FakeFirefly([split("12.48", "2026-10-31")]), 42, TODAY)
        self.assertFalse(out["do_sprawdzenia"])
        self.assertEqual(out["dokument"], 42)
        self.assertEqual(out["transakcja"]["id"], "1")
        self.assertEqual(out["suma_pozycji"], "12.48")
        self.assertEqual(out["paragon"]["suma"], "12.48")
        self.assertEqual(out["paragon"]["pozycje"][1]["rabat"], "1.50")
        json.dumps(out)  # serialisable

    def test_report_without_match_needs_review(self):
        out = pg.report(receipt(), FakeFirefly([]), None, TODAY)
        self.assertTrue(out["do_sprawdzenia"])
        self.assertIn("transakcja w Firefly III", out["powody"][0])

    def test_report_without_firefly_and_for_a_non_receipt(self):
        out = pg.report(receipt(), None, None, TODAY)
        self.assertFalse(out["do_sprawdzenia"])
        self.assertIn("pominięte", out["dopasowanie"])
        ff = FakeFirefly([split("12.48", "2026-10-31")])
        out = pg.report(receipt(czy_paragon=False, pozycje=[]), ff, None, TODAY)
        self.assertTrue(out["do_sprawdzenia"])
        self.assertEqual(ff.queries, [])


class MainTest(unittest.TestCase):
    def run_main(self, argv, env):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), redirect_stdout(out), redirect_stderr(err):
            try:
                pg.main(argv)
                code = 0
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue()

    def test_paperless_access_prefers_user_token_then_gate(self):
        with mock.patch.dict(os.environ, {"PAPERLESS_TOKEN": "u"}, clear=True):
            self.assertEqual(pg.paperless_access(), (pg.PAPERLESS, "Token u"))
        with tempfile.NamedTemporaryFile("w", suffix=".token") as fh:
            fh.write("g\n")
            fh.flush()
            with mock.patch.dict(os.environ, {"BRAMKA_TOKEN_FILE": fh.name}, clear=True):
                self.assertEqual(pg.paperless_access(), (pg.PAPERLESS_BRAMKA, "Bearer g"))

    def test_missing_paperless_token_and_bad_file(self):
        code, _ = self.run_main(["--dokument", "5"], {"BRAMKA_TOKEN_FILE": "/nie/ma/tokenu"})
        self.assertIn("PAPERLESS_TOKEN", code)
        self.assertIn("bramki", code)
        code, _ = self.run_main(["--plik", "/nie/ma/takiego.jpg"], {})
        self.assertIn("Nie ma pliku", code)
        with tempfile.NamedTemporaryFile(suffix=".txt") as fh:
            code, _ = self.run_main(["--plik", fh.name], {})
        self.assertIn("tylko PDF i zdjęcia", code)

    def test_file_run_prints_json_and_skips_firefly_without_a_token(self):
        with tempfile.NamedTemporaryFile(suffix=".jpeg") as fh, \
                mock.patch.object(pg, "read_receipt", return_value=receipt()) as reader:
            code, out = self.run_main(["--plik", fh.name, "--model", "opus"], {})
        self.assertEqual(code, 0)
        self.assertEqual(reader.call_args[0][1], "opus")
        data = json.loads(out)
        self.assertEqual(data["paragon"]["sklep"], "Sklep Żółw")
        self.assertIsNone(data["transakcja"])

    def test_reader_failure_is_a_friendly_error(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as fh, \
                mock.patch.object(pg, "read_receipt", side_effect=pg.ReadError("limit")):
            code, out = self.run_main(["--plik", fh.name], {})
        self.assertIn("Odczyt paragonu nie powiódł się: limit", code)
        self.assertEqual(out, "")


if __name__ == "__main__":
    unittest.main()
