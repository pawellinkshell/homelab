#!/usr/bin/env python3
"""Unit tests for eb_sync.py (HOM-150): python3 deploy/firefly/test_eb_sync.py"""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("eb_sync", os.path.join(HERE, "eb_sync.py"))
e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e)

SECRET = "s" * 32  # fake, low entropy on purpose (gitleaks)
TOKEN = "t" * 32
DAY = datetime.date(2026, 11, 20)


def bank(first="2026-11-11", currency="PLN", **cfg):
    config = {"flow": "eb", "enable_banking_sessions": ["sess"], "accounts": {"uid": 28}, "date_range": "all",
              "date_not_before": ""}
    config.update(cfg)
    return {"nazwa": "Revolut", "od": first, "waluta": currency, "zgoda_do": "2027-02-08", "config": config}


class FakeResponse:
    def __init__(self, body=b'{"message": "Seems to have worked!"}'):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Sandbox(unittest.TestCase):
    """Every path of the module points into a temporary directory."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dirs = {n: os.path.join(self.tmp.name, n) for n in ("base", "run", "jobs", "stan")}
        for d in self.dirs.values():
            os.mkdir(d)
        patch = mock.patch.multiple(e, BASE_DIR=self.dirs["base"], RUN_DIR=self.dirs["run"], JOBS_DIR=self.dirs["jobs"],
                                    STATE_FILE=os.path.join(self.dirs["stan"], "eb-sync.json"))
        patch.start()
        self.addCleanup(patch.stop)
        out = contextlib.redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def put_bank(self, name, data):
        with open(os.path.join(self.dirs["base"], name + ".json"), "w") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def put_job(self, name, conv_errors=(), subm_errors=(), messages=(), rows=()):
        job = {"conversion_status": {"errors": [list(conv_errors)] if conv_errors else []},
               "submission_status": {"errors": [list(subm_errors)] if subm_errors else [],
                                     "messages": {"1": list(messages)} if messages else []},
               "converted_transactions": [{"transactions": [r]} for r in rows]}
        with open(os.path.join(self.dirs["jobs"], name), "w") as f:
            json.dump(job, f)


class Window(unittest.TestCase):
    def test_small_range(self):
        self.assertEqual(e.window_start(DAY, "2026-01-01"), datetime.date(2026, 11, 13))

    def test_never_before_first_day(self):
        # Revolut: history up to 2026-11-10 came from statements without bank ids.
        self.assertEqual(e.window_start(datetime.date(2026, 11, 12), "2026-11-11"), datetime.date(2026, 11, 11))

    def test_run_config_keeps_sessions_and_sets_range(self):
        cfg = e.run_config(bank(), DAY)
        self.assertEqual((cfg["date_range"], cfg["date_not_before"], cfg["date_not_after"]), ("range", "2026-11-13", ""))
        self.assertEqual(cfg["enable_banking_sessions"], ["sess"])
        self.assertEqual(bank()["config"]["date_range"], "all")  # the base definition is not changed


class LoadBanks(Sandbox):
    def test_reads_valid_and_reports_broken(self):
        self.put_bank("revolut", bank())
        self.put_bank("zly", "{not json")
        self.put_bank("bez-sesji", bank(enable_banking_sessions=[]))
        self.put_bank("zla-data", dict(bank(), od="wczoraj"))
        banks, problems = e.load_banks()
        self.assertEqual(list(banks), ["revolut"])
        self.assertEqual(sorted(problems), ["bez-sesji", "zla-data", "zly"])

    def test_missing_directory(self):
        banks, problems = e.load_banks(os.path.join(self.tmp.name, "nie-ma"))
        self.assertEqual(banks, {})
        self.assertIn("*", problems)

    def test_run_config_is_readable_by_the_importer(self):
        d = e.write_run_config("revolut", {"flow": "eb"})
        path = os.path.join(d, "config.json")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o640)  # session ids: no access for others
        self.assertEqual(os.listdir(d), ["config.json"])  # a second .json would be imported too


class Adopt(Sandbox):
    def put_config_job(self, name, mtime, **cfg):
        config = {"flow": "eb", "enable_banking_bank": "Alior Bank", "enable_banking_sessions": ["s1"],
                  "accounts": {"uid": 16}, "created_at": "2026-11-20T10:00:00+01:00"}
        config.update(cfg)
        path = os.path.join(self.dirs["jobs"], name)
        with open(path, "w") as f:
            json.dump({"configuration": config}, f)
        os.utime(path, (mtime, mtime))

    def test_newest_complete_job_becomes_the_definition(self):
        self.put_config_job("old.json", 100, enable_banking_sessions=["old"])
        self.put_config_job("new.json", 200)
        self.put_config_job("unmapped.json", 300, accounts={})        # owner stopped before mapping accounts
        self.put_config_job("other.json", 400, enable_banking_bank="PKO BP")
        path = e.adopt("alior", "alior", "2026-11-20", "PLN")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        banks, problems = e.load_banks()
        self.assertEqual(problems, {})
        d = banks["alior"]
        self.assertEqual((d["nazwa"], d["od"], d["waluta"], d["zgoda_do"]), ("Alior Bank", "2026-11-20", "PLN", "2027-02-17"))
        self.assertEqual(d["config"]["enable_banking_sessions"], ["s1"])

    def test_no_matching_job(self):
        with self.assertRaises(SystemExit):
            e.adopt("alior", "alior", "2026-11-20")

    def test_bad_first_day(self):
        with self.assertRaises(ValueError):
            e.adopt("alior", "alior", "jutro")


class Importer(unittest.TestCase):
    def test_success(self):
        seen = {}

        def opener(req, timeout):
            seen["url"], seen["data"] = req.full_url, req.data.decode()
            return FakeResponse()
        self.assertIsNone(e.call_importer("/import/eb/run/ing", SECRET, opener))
        self.assertTrue(seen["url"].endswith("/autoimport"))
        self.assertIn("directory=%2Fimport%2Feb%2Frun%2Fing", seen["data"])

    def test_http_error_hides_the_secret(self):
        def opener(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 500, "x", {}, io.BytesIO(f"bad secret {SECRET}".encode()))
        text = e.call_importer("/d", SECRET, opener)
        self.assertIn("HTTP 500", text)
        self.assertNotIn(SECRET, text)

    def test_no_connection(self):
        def opener(req, timeout):
            raise OSError("connection refused")
        self.assertIn("nie odpowiada", e.call_importer("/d", SECRET, opener))

    def test_no_files_answer_is_an_error(self):
        self.assertIn("No files", e.call_importer("/d", SECRET, lambda r, timeout: FakeResponse(b'{"error": "No files found."}')))


class ReadJob(Sandbox):
    def read(self, **kw):
        self.put_job("j.json", **kw)
        return e.read_job(os.path.join(self.dirs["jobs"], "j.json"))

    def test_nothing_new_is_not_an_error(self):
        job = self.read(conv_errors=["[eb003]: No transactions were downloaded from Enable Banking."])
        self.assertEqual((job["nowe"], job["bledy"], job["zgoda"]), (0, [], False))

    def test_zero_amount_and_duplicates_are_not_errors(self):
        job = self.read(conv_errors=['Transaction #1 ("Store") has an amount of zero and has been ignored.'],
                        subm_errors=["Duplicate of transaction #12",
                                     '[a115]: There is already a transaction with external_id "6af4" (PLN 176.49).'],
                        messages=['Created withdrawal #9301 "x" (PLN 1.00)'])
        self.assertEqual((job["nowe"], job["znane"], job["bledy"]), (1, 2, []))

    def test_real_error(self):
        job = self.read(subm_errors=["Could not store transaction: account not found"])
        self.assertEqual(len(job["bledy"]), 1)
        self.assertFalse(job["zgoda"])

    def test_expired_consent(self):
        self.assertTrue(self.read(conv_errors=["Enable Banking API error: session expired"])["zgoda"])

    def test_unrelated_error_is_not_a_consent_problem(self):
        self.assertFalse(self.read(subm_errors=["HTTP 401 INVALID token for Firefly III"])["zgoda"])
        self.assertTrue(self.read(conv_errors=["EXPIRED_SESSION"])["zgoda"])

    def test_bank_rate_limit_in_plain_words(self):
        job = self.read(conv_errors=["Enable Banking API error: Client error: `GET https://api.example/accounts/x/transactions` "
                                     "resulted in a `429 Too Many Requests` response: {&quot;code&quot;:429,&quot;error_name&quot;:&quot;RateLimitException&quot;}"])
        self.assertEqual(job["bledy"], [e.RATE_LIMIT])
        self.assertFalse(job["zgoda"])

    def test_error_text_is_unescaped_and_short(self):
        job = self.read(subm_errors=["Could not store &quot;x&quot;   now" + "!" * 500])
        self.assertTrue(job["bledy"][0].startswith('Could not store "x" now!'))
        self.assertEqual(len(job["bledy"][0]), 300)

    def test_rows_are_flattened(self):
        self.assertEqual(self.read(rows=[{"external_id": "a"}, {"external_id": "b"}])["transakcje"],
                         [{"external_id": "a"}, {"external_id": "b"}])


class CleanJobs(Sandbox):
    def test_removes_only_old_files(self):
        self.put_job("old.json")
        self.put_job("new.json")
        now = time.time()
        os.utime(os.path.join(self.dirs["jobs"], "old.json"), (now - 20 * 86400,) * 2)
        self.assertEqual(e.clean_jobs(now), 1)
        self.assertEqual(e.job_files(), {"new.json"})


ROW = {"amount": "3.200000000000", "currency_code": "EUR", "external_id": "PP1", "date": "2026-10-15T00:00:00+02:00"}
SPLIT = {"transaction_journal_id": "77", "amount": "3.200000000000", "currency_code": "PLN", "foreign_amount": None,
         "tags": ["booked"]}


class ForeignCurrency(unittest.TestCase):
    def test_only_foreign_rows_with_bank_id(self):
        rows = [ROW, dict(ROW, currency_code="PLN"), dict(ROW, external_id="")]
        self.assertEqual(e.foreign_rows(rows, "PLN"), [ROW])

    def test_update_converts_and_keeps_the_foreign_amount(self):
        body = e.fx_update(SPLIT, ROW, "PLN", 4.25)
        tx = body["transactions"][0]
        self.assertEqual((tx["amount"], tx["foreign_amount"], tx["foreign_currency_code"]), ("13.60", "3.20", "EUR"))
        self.assertEqual(tx["tags"], ["booked", e.FX_TAG])

    def test_already_fixed_or_corrected_entry_is_left_alone(self):
        self.assertIsNone(e.fx_update(dict(SPLIT, foreign_amount="3.20", amount="13.60"), ROW, "PLN", 4.25))
        self.assertIsNone(e.fx_update(dict(SPLIT, amount="13.71"), ROW, "PLN", 4.25))  # statement import set the real amount
        self.assertIsNone(e.fx_update(dict(SPLIT, currency_code="EUR"), ROW, "PLN", 4.25))

    def test_fix_foreign_updates_through_the_api(self):
        calls = []

        def ff(method, path, token, body=None, **query):
            calls.append((method, path, body, query))
            if method == "GET":
                return {"data": [{"id": "9", "attributes": {"transactions": [dict(SPLIT)]}}]}
        fixed, problems = e.fix_foreign([ROW], "PLN", TOKEN, ff=ff, rate_of=lambda code, day: 4.0)
        self.assertEqual((fixed, problems), (1, []))
        self.assertEqual(calls[0][3], {"query": 'external_id_is:"PP1"'})
        self.assertEqual((calls[1][0], calls[1][1]), ("PUT", "/transactions/9"))
        self.assertEqual(calls[1][2]["transactions"][0]["amount"], "12.80")

    def test_no_rate_lookup_when_nothing_needs_a_fix(self):
        def ff(method, path, token, body=None, **query):
            self.assertEqual(method, "GET")
            return {"data": [{"id": "9", "attributes": {"transactions": [dict(SPLIT, foreign_amount="3.20", amount="13.60")]}}]}
        fixed, problems = e.fix_foreign([ROW], "PLN", TOKEN, ff=ff, rate_of=lambda c, d: self.fail("NBP must not be asked"))
        self.assertEqual((fixed, problems), (0, []))

    def test_fix_foreign_reports_a_failure_without_the_token(self):
        def ff(*a, **k):
            raise OSError(f"boom {TOKEN}")
        fixed, problems = e.fix_foreign([ROW], "PLN", TOKEN, ff=ff, rate_of=lambda c, d: 4.0)
        self.assertEqual(fixed, 0)
        self.assertEqual(len(problems), 1)
        self.assertNotIn(TOKEN, problems[0])

    def test_nbp_rate_takes_the_last_published(self):
        seen = {}

        def opener(url, timeout):
            seen["url"] = url
            return FakeResponse(json.dumps({"rates": [{"mid": 4.21}, {"mid": 4.25}]}).encode())
        self.assertEqual(e.nbp_rate("EUR", "2026-10-18", opener), 4.25)
        self.assertIn("/eur/2026-10-11/2026-10-18/", seen["url"])


class SyncBank(Sandbox):
    def importer(self, error=None, **job):
        def fake(directory, secret):
            self.assertTrue(os.path.isfile(os.path.join(directory, "config.json")))
            if job:
                self.put_job("new.json", **job)
            return error
        return fake

    def test_ok(self):
        out = e.sync_bank("revolut", bank(), DAY, SECRET, "", importer=self.importer(messages=["Created withdrawal #1"]))
        self.assertEqual((out["wynik"], out["nowe"], out["zgoda_do"]), ("ok", 1, "2027-02-08"))

    def test_importer_error(self):
        out = e.sync_bank("revolut", bank(), DAY, SECRET, "", importer=self.importer(error="importer HTTP 500"))
        self.assertEqual((out["wynik"], out["blad"]), ("blad", "importer HTTP 500"))

    def test_no_job_written(self):
        out = e.sync_bank("revolut", bank(), DAY, SECRET, "", importer=self.importer())
        self.assertEqual(out["wynik"], "blad")

    def test_job_error_and_expired_consent(self):
        out = e.sync_bank("revolut", bank(), DAY, SECRET, "", importer=self.importer(conv_errors=["session expired"]))
        self.assertEqual(out["wynik"], "blad")
        self.assertTrue(out["zgoda_wygasla"])

    def test_foreign_fix_runs_with_a_token(self):
        seen = []

        def fix(rows, currency, token):
            seen.append((rows, currency))
            return 1, []
        out = e.sync_bank("paypal", bank(), DAY, SECRET, TOKEN, importer=self.importer(rows=[ROW]), fix=fix)
        self.assertEqual((out["wynik"], out["waluta_poprawione"]), ("ok", 1))
        self.assertEqual(seen, [([ROW], "PLN")])


class Run(Sandbox):
    NOW = datetime.datetime(2026, 11, 20, 5, 30).timestamp()

    def run_with(self, sync, env=None, **kw):
        with mock.patch.dict(os.environ, env if env is not None else {"AUTO_IMPORT_SECRET": SECRET}, clear=False):
            return e.run(now=self.NOW, sync=sync, **kw)

    def test_state_file_and_last_success(self):
        self.put_bank("ing", bank())
        self.put_bank("revolut", bank())
        results = {"ing": {"nazwa": "ING", "wynik": "ok", "nowe": 2}, "revolut": {"nazwa": "Revolut", "wynik": "blad", "blad": "x"}}
        e.save_state({"ts": 1, "banki": {"revolut": {"ostatni_sukces": 123}}})
        state = self.run_with(lambda b, d, today, secret, token: dict(results[b]))
        self.assertEqual(state, e.load_state())
        self.assertEqual(state["banki"]["ing"]["ostatni_sukces"], self.NOW)
        self.assertEqual(state["banki"]["revolut"]["ostatni_sukces"], 123)
        self.assertEqual(state["ts"], self.NOW)

    def test_one_failing_bank_does_not_stop_the_others(self):
        self.put_bank("a", bank())
        self.put_bank("b", bank())

        def sync(b, d, today, secret, token):
            if b == "a":
                raise RuntimeError(f"boom {SECRET}")
            return {"nazwa": b, "wynik": "ok", "nowe": 0}
        state = self.run_with(sync)
        self.assertEqual(state["banki"]["a"]["wynik"], "blad")
        self.assertNotIn(SECRET, state["banki"]["a"]["blad"])
        self.assertEqual(state["banki"]["b"]["wynik"], "ok")

    def test_missing_secret_is_reported(self):
        self.put_bank("a", bank())
        state = self.run_with(lambda *a: self.fail("must not run"), env={"AUTO_IMPORT_SECRET": ""})
        self.assertIn("FIREFLY_AUTOIMPORT_SECRET", state["banki"]["a"]["blad"])

    def test_broken_bank_file_is_visible(self):
        self.put_bank("zly", "{")
        state = self.run_with(lambda *a: self.fail("must not run"))
        self.assertEqual(state["banki"]["zly"]["wynik"], "blad")

    def test_unwritable_state_does_not_raise(self):
        # A crash here would restart the container and download from every bank again, in a loop.
        self.put_bank("a", bank())
        with mock.patch.object(e, "save_state", side_effect=PermissionError(13, "Permission denied")):
            state = self.run_with(lambda b, *a: {"nazwa": b, "wynik": "ok"})
        self.assertEqual(state["banki"]["a"]["wynik"], "ok")
        self.assertEqual(e.load_state(), {})

    def test_safe_run_survives_any_error(self):
        def boom():
            raise RuntimeError(f"boom {SECRET}")
        with mock.patch.dict(os.environ, {"AUTO_IMPORT_SECRET": SECRET}), mock.patch.object(e, "log") as log:
            self.assertFalse(e.safe_run(boom))
        self.assertNotIn(SECRET, log.call_args[0][0])
        self.assertTrue(e.safe_run(lambda: None))

    def test_once_with_unknown_bank(self):
        self.put_bank("a", bank())
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(e.main(["--once", "b"]), 2)
        self.assertIn("nieznany bank: b", err.getvalue())

    def test_only_selected_banks_keep_the_rest(self):
        self.put_bank("a", bank())
        self.put_bank("b", bank())
        e.save_state({"ts": 1, "banki": {"b": {"nazwa": "B", "wynik": "ok", "ts": 1}}})
        state = self.run_with(lambda b, *a: {"nazwa": b, "wynik": "ok"}, only=("a",))
        self.assertEqual(state["banki"]["b"]["ts"], 1)
        self.assertEqual(state["banki"]["a"]["ts"], self.NOW)
        self.assertEqual(state["ts"], 1)  # the tile's "pobrane" time is the last run of all banks


class Schedule(unittest.TestCase):
    def test_next_run(self):
        self.assertEqual(e.seconds_until_next_run(datetime.datetime(2026, 11, 20, 5, 0)), 1800)
        self.assertEqual(e.seconds_until_next_run(datetime.datetime(2026, 11, 20, 5, 30)), 86400)


if __name__ == "__main__":
    unittest.main()
