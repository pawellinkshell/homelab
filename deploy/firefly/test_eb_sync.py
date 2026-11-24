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
                                    STATE_FILE=os.path.join(self.dirs["stan"], "eb-sync.json"),
                                    LEDGER_FILE=os.path.join(self.dirs["stan"], "eb-przelewy.json"))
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
            kw.setdefault("merge", lambda *a: {"polaczone": 0, "powtorzone": 0, "niepewne": [], "odjete": {}})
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


# --- own transfers (HOM-545) -------------------------------------------------------

ACC_BANK = {"28": "revolut", "721": "pko", "715": "pko", "15": "erste"}
FIRST = {"28": datetime.date(2026, 11, 11), "721": datetime.date(2026, 11, 16), "715": datetime.date(2026, 11, 16),
         "15": datetime.date(2026, 11, 12)}
HINTS = {"28": {"revolut"}, "721": {"pko", "1692"}, "715": {"pko", "4455"}, "15": {"erste"}}
SINCE = datetime.datetime(2026, 11, 24, 5, 30).timestamp()


def split(jid, kind, day, amount, src, dst, text="", ext=None, url=None):
    return {"transaction_journal_id": str(jid), "type": kind, "date": f"{day}T00:00:00+01:00", "amount": amount,
            "currency_code": "PLN", "source_id": str(src), "destination_id": str(dst), "description": text,
            "source_name": "", "destination_name": "", "external_id": ext if ext is not None else f"x{jid}",
            "external_url": url}


def group(gid, *splits, created="2026-11-23T05:30:00+01:00"):
    return {"id": str(gid), "attributes": {"created_at": created, "transactions": list(splits)}}


def leg(gid, kind, day, amount, src, dst, text="", **kw):
    s = split(gid, kind, day, amount, src, dst, text, **kw)
    return e.to_leg(group(gid, s), s)


def topups():
    """The real case: Revolut top-ups with the PKO card *1692, the card books them a day later."""
    return [leg(9309, "deposit", "2026-11-16", "500", 900, 28, "Top-Up by *1692"),
            leg(9315, "deposit", "2026-11-20", "500", 900, 28, "Top-Up by *1692"),
            leg(9328, "deposit", "2026-11-22", "500", 900, 28, "Top-Up by *1692"),
            leg(9457, "withdrawal", "2026-11-17", "-500", 721, 901, "Revolut**4083*   Dublin  IR"),
            leg(9456, "withdrawal", "2026-11-21", "-500", 721, 901, "Revolut**4083*   Dublin  IR"),
            leg(9455, "withdrawal", "2026-11-23", "-500", 721, 901, "Revolut**4083*   Dublin  IR")]


def plan(legs, survivors=frozenset()):
    return e.plan_pairs(legs, ACC_BANK, FIRST, HINTS, survivors)


def pairs(merges):
    return [(m["rodzaj"], m["zostaje"]["gid"], m["usun"]["gid"]) for m in merges]


class OwnTransfers(unittest.TestCase):
    def test_pair_boundaries(self):
        # WF-06 (HOM-532): same grosze, same currency, PAIR_DAYS apart is still a pair
        d0 = datetime.date(2026, 11, 16)
        a = {"gr": 50000, "waluta": "PLN", "data": d0}
        self.assertTrue(e.near(a, dict(a, data=d0 + datetime.timedelta(days=e.PAIR_DAYS))))
        self.assertFalse(e.near(a, dict(a, data=d0 + datetime.timedelta(days=e.PAIR_DAYS + 1))))
        self.assertFalse(e.near(a, dict(a, waluta="EUR")))
        self.assertFalse(e.near(a, dict(a, gr=50001)))

    def test_hints(self):
        self.assertEqual(e.account_hints("PKO Bank Polski", {"name": "PKO BP – karta kredytowa *1692"}), {"pko", "1692"})
        self.assertEqual(e.account_hints("Revolut", {"name": "Revolut – PLN", "iban": "LT12 3456 7890 1234 5678"}),
                         {"revolut", "5678"})
        self.assertEqual(e.words("Revolut**4083* Dublin"), {"revolut", "4083", "dublin"})

    def test_repeated_topups_pair_in_date_order(self):
        merges, uncertain = plan(topups())
        self.assertEqual(pairs(merges), [("wd", "9457", "9309"), ("wd", "9456", "9315"), ("wd", "9455", "9328")])
        self.assertEqual(uncertain, [])
        self.assertTrue(all(m["do"] == "28" for m in merges))

    def test_missing_leg_makes_the_group_uncertain(self):
        merges, uncertain = plan(topups()[:5])  # card booking of the last top-up not downloaded yet
        self.assertEqual(merges, [])
        self.assertEqual(uncertain[0][0], "kilka kandydatów")

    def test_one_open_topup_waits(self):
        self.assertEqual(plan([leg(1, "deposit", "2026-11-22", "500", 900, 28, "Top-Up by *1692")]), ([], []))

    def test_no_hint_is_only_reported(self):
        legs = [leg(1, "withdrawal", "2026-11-20", "-80", 721, 901, "Sklep"),
                leg(2, "deposit", "2026-11-21", "80", 900, 28, "Od kolegi")]
        merges, uncertain = plan(legs)
        self.assertEqual(merges, [])
        self.assertEqual(sorted(x["gid"] for _, g in uncertain for x in g), ["1", "2"])

    def test_amount_date_and_first_day(self):
        far = [leg(1, "withdrawal", "2026-11-17", "-500", 721, 901, "Revolut"),
               leg(2, "deposit", "2026-11-21", "500", 900, 28, "Top-Up")]
        self.assertEqual(plan(far), ([], []))
        other = [leg(1, "withdrawal", "2026-11-17", "-500", 721, 901, "Revolut"),
                 leg(2, "deposit", "2026-11-17", "500.01", 900, 28, "Top-Up")]
        self.assertEqual(plan(other), ([], []))
        before = [leg(1, "withdrawal", "2026-11-15", "-500", 721, 901, "Revolut"),  # statement era of the card
                  leg(2, "deposit", "2026-11-14", "500", 900, 28, "Top-Up *1692")]
        self.assertEqual(plan(before), ([], []))

    def test_bank_name_counts_only_across_banks(self):
        same_bank = [leg(1, "withdrawal", "2026-11-20", "-300", 715, 901, "PKO przelew"),
                     leg(2, "deposit", "2026-11-20", "300", 900, 721, "Wpłata")]
        self.assertEqual(plan(same_bank)[0], [])
        by_number = [leg(1, "withdrawal", "2026-11-20", "-300", 715, 901, "Spłata karty 1692"),
                     leg(2, "deposit", "2026-11-21", "300", 900, 721, "Wpłata")]
        self.assertEqual(pairs(plan(by_number)[0]), [("wd", "1", "2")])

    def test_importer_transfer_absorbs_the_other_banks_deposit(self):
        legs = [leg(9336, "transfer", "2026-11-17", "3500.46", 15, 721, "Przelew EXPRESS ELIXIR"),
                leg(9460, "deposit", "2026-11-18", "3500.46", 900, 721, "SPŁATA NALEŻNOŚCI - DZIĘKUJEMY")]
        self.assertEqual(pairs(plan(legs)[0]), [("td", "9336", "9460")])

    def test_withdrawal_next_to_a_transfer_needs_a_hint(self):
        legs = [leg(9336, "transfer", "2026-11-17", "3500.46", 15, 721, "Przelew"),
                leg(5, "withdrawal", "2026-11-18", "-3500.46", 15, 901, "Notariusz")]
        self.assertEqual(plan(legs)[0], [])
        legs[1] = leg(5, "withdrawal", "2026-11-18", "-3500.46", 15, 901, "Spłata karty PKO")
        self.assertEqual(pairs(plan(legs)[0]), [("tw", "9336", "5")])

    def test_merged_transfer_does_not_swallow_the_next_topup(self):
        legs = [leg(9456, "transfer", "2026-11-21", "500", 721, 28, "Revolut**4083*"),
                leg(9455, "withdrawal", "2026-11-23", "-500", 721, 901, "Revolut**4083*"),
                leg(9328, "deposit", "2026-11-22", "500", 900, 28, "Top-Up by *1692")]
        self.assertEqual(pairs(plan(legs, survivors={"9456"})[0]), [("wd", "9455", "9328")])

    def test_document_link_or_missing_bank_id_blocks_the_merge(self):
        legs = [leg(1, "withdrawal", "2026-11-20", "-50", 721, 901, "Revolut"),
                leg(2, "deposit", "2026-11-20", "50", 900, 28, "Top-Up", url="http://paperless/1")]
        merges, uncertain = plan(legs)
        self.assertEqual(merges, [])
        self.assertIn("link do dokumentu", uncertain[0][0])
        legs[1] = leg(2, "deposit", "2026-11-20", "50", 900, 28, "Top-Up", ext="")
        self.assertEqual(plan(legs)[0], [])

    def test_split_groups_are_left_alone(self):
        g = group(7, split(7, "withdrawal", "2026-11-20", "-50", 721, 901, "Revolut"),
                  split(8, "withdrawal", "2026-11-20", "-10", 721, 901, "Revolut"))
        legs = [e.to_leg(g, s) for s in g["attributes"]["transactions"]]
        legs.append(leg(2, "deposit", "2026-11-20", "50", 900, 28, "Top-Up"))
        self.assertEqual(plan(legs), ([], []))


class FakeFirefly:
    """Firefly API in memory: a deleted group vanishes from every query."""

    def __init__(self, groups, accounts):
        self.groups = {g["id"]: g for g in groups}
        self.accounts = accounts
        self.calls = []

    def __call__(self, method, path, token, body=None, **query):
        self.calls.append((method, path, body))
        parts = path.strip("/").split("/")
        if method == "GET" and parts[0] == "accounts" and len(parts) == 2:
            return {"data": {"attributes": self.accounts[parts[1]]}}
        if method == "GET" and parts[0] == "accounts":
            data = [g for g in self.groups.values()
                    if any(parts[1] in (s["source_id"], s["destination_id"])
                           and query["start"] <= s["date"][:10] <= query["end"] for s in g["attributes"]["transactions"])]
            return {"data": data, "meta": {"pagination": {"total_pages": 1}}}
        if method == "GET" and parts[0] == "search":
            ext = query["query"].split('"')[1]
            return {"data": [g for g in self.groups.values()
                             if any(s["external_id"] == ext for s in g["attributes"]["transactions"])]}
        if method == "PUT":
            new = body["transactions"][0]
            self.groups[parts[1]]["attributes"]["transactions"][0].update(
                type=new["type"], source_id=new["source_id"], destination_id=new["destination_id"])
            return {}
        if method == "DELETE":
            del self.groups[parts[1]]
            return None
        raise AssertionError((method, path))


def ff_groups():
    return [group(9309, split(9310, "deposit", "2026-11-16", "500", 900, 28, "Top-Up by *1692", ext="rev-a")),
            group(9457, split(9458, "withdrawal", "2026-11-17", "-500", 721, 901, "Revolut**4083*", ext="E;55:1"),
                  created="2026-11-24T05:31:00+01:00")]


class Reconcile(Sandbox):
    BANKS = {"revolut": bank(first="2026-11-11", accounts={"uid": 28}),
             "pko": dict(bank(first="2026-11-16", accounts={"k": 721}), nazwa="PKO Bank Polski")}
    ACCOUNTS = {"28": {"name": "Revolut – PLN"}, "721": {"name": "PKO BP – karta kredytowa *1692"}}
    TODAY = datetime.date(2026, 11, 24)

    def test_merge_then_the_copy_comes_back_and_is_deleted(self):
        ff = FakeFirefly(ff_groups(), self.ACCOUNTS)
        out = e.reconcile(self.BANKS, self.TODAY, TOKEN, SINCE, ff=ff)
        self.assertEqual((out["polaczone"], out["niepewne"]), (1, []))
        self.assertEqual(out["odjete"], {})  # the deleted deposit came from an earlier run
        put = [c for c in ff.calls if c[0] == "PUT"][0]
        self.assertEqual(put[1], "/transactions/9457")
        self.assertEqual(put[2]["transactions"][0], {"transaction_journal_id": "9458", "type": "transfer",
                                                      "source_id": "721", "destination_id": "28"})
        self.assertFalse(put[2]["apply_rules"])
        self.assertEqual(sorted(ff.groups), ["9457"])
        self.assertEqual(e.load_ledger(), {"rev-a": {"konto": "28", "data": "2026-11-16", "grupa": "9457",
                                                     "dodano": "2026-11-24"}})
        # Next day the importer downloads the Revolut deposit again.
        ff.groups["9999"] = group(9999, split(10000, "deposit", "2026-11-16", "500", 900, 28, "Top-Up by *1692",
                                              ext="rev-a"), created="2026-11-25T05:30:10+01:00")
        out = e.reconcile(self.BANKS, self.TODAY + datetime.timedelta(days=1), TOKEN, SINCE + 86400, ff=ff)
        self.assertEqual(sorted(ff.groups), ["9457"])
        self.assertEqual((out["polaczone"], out["powtorzone"], out["odjete"]), (0, 1, {"revolut": 1}))

    def test_merge_of_legs_from_this_run_is_subtracted(self):
        groups = ff_groups()
        groups[0]["attributes"]["created_at"] = "2026-11-24T05:30:30+01:00"
        out = e.reconcile(self.BANKS, self.TODAY, TOKEN, SINCE, ff=FakeFirefly(groups, self.ACCOUNTS))
        self.assertEqual(out["odjete"], {"revolut": 1})

    def test_dry_run_changes_nothing(self):
        ff = FakeFirefly(ff_groups(), self.ACCOUNTS)
        out = e.reconcile(self.BANKS, self.TODAY, TOKEN, SINCE, ff=ff, dry=True)
        self.assertEqual(out["polaczone"], 0)
        self.assertEqual([c for c in ff.calls if c[0] != "GET"], [])
        self.assertFalse(os.path.exists(e.LEDGER_FILE))

    def test_old_ledger_entries_are_dropped(self):
        e.save_ledger({"old": {"konto": "28", "data": "2026-09-01", "grupa": "1", "dodano": "2026-09-02"}})
        ff = FakeFirefly([], self.ACCOUNTS)
        e.reconcile(self.BANKS, self.TODAY, TOKEN, SINCE, ff=ff)
        self.assertEqual(e.load_ledger(), {})
        self.assertFalse(any(c[1].startswith("/search") for c in ff.calls))

    def test_run_subtracts_merged_legs_from_the_tile(self):
        self.put_bank("revolut", bank())
        self.put_bank("pko", bank())
        merge = lambda *a: {"polaczone": 1, "powtorzone": 2, "niepewne": ["5"], "odjete": {"revolut": 3, "pko": 1}}
        with mock.patch.dict(os.environ, {"AUTO_IMPORT_SECRET": SECRET, "FIREFLY_TOKEN": TOKEN}):
            state = e.run(now=SINCE, sync=lambda b, *a: {"nazwa": b, "wynik": "ok", "nowe": 2}, merge=merge)
        self.assertEqual((state["banki"]["revolut"]["nowe"], state["banki"]["pko"]["nowe"]), (0, 1))
        self.assertEqual(state["przelewy"], {"polaczone": 1, "powtorzone": 2, "niepewne": ["5"]})

    def test_run_survives_a_merge_error(self):
        self.put_bank("revolut", bank())

        def boom(*a):
            raise RuntimeError(f"HTTP 500 {TOKEN}")
        with mock.patch.dict(os.environ, {"AUTO_IMPORT_SECRET": SECRET, "FIREFLY_TOKEN": TOKEN}):
            state = e.run(now=SINCE, sync=lambda b, *a: {"nazwa": b, "wynik": "ok", "nowe": 2}, merge=boom)
        self.assertEqual(state["banki"]["revolut"]["nowe"], 2)
        self.assertNotIn(TOKEN, state["przelewy"]["blad"])
        self.assertTrue(os.path.exists(e.STATE_FILE))


class AccountSummary(Sandbox):
    """List of linked accounts for the Homepage tile (HOM-538): names and last 4 digits only."""
    BANKS = {"ing": bank(accounts={"u1": 28, "u2": 5}), "pko": bank(accounts={"k": 721})}
    ACCOUNTS = {"28": {"name": "ING Konto Direct 12 1050 0000 1111 2222 3333 4444", "iban": "PL12105000001111222233334444"},
                "5": {"name": "ING oszczędności", "account_number": "98 7654"},
                "721": {"name": "PKO BP – karta kredytowa *1692"}}

    def test_names_and_last_digits_only(self):
        out = e.account_summary(self.BANKS, TOKEN, ff=FakeFirefly([], self.ACCOUNTS))
        self.assertEqual(out["ing"], [{"konto": "ING oszczędności", "koncowka": "7654"},
                                      {"konto": "ING Konto Direct …4444", "koncowka": "4444"}])
        self.assertEqual(out["pko"], [{"konto": "PKO BP – karta kredytowa *1692", "koncowka": ""}])
        self.assertNotIn("1111", json.dumps(out))

    def test_without_token_or_api_the_firefly_id_is_shown(self):
        self.assertEqual(e.account_summary({"pko": self.BANKS["pko"]}, ""),
                         {"pko": [{"konto": "konto Firefly #721", "koncowka": ""}]})

        def down(*a, **k):
            raise OSError("connection refused")
        self.assertEqual(e.account_summary({"pko": self.BANKS["pko"]}, TOKEN, ff=down)["pko"][0]["konto"],
                         "konto Firefly #721")

    def test_run_writes_the_list_and_keeps_the_old_one_on_error(self):
        self.put_bank("ing", self.BANKS["ing"])
        sync = lambda b, *a: {"nazwa": b, "wynik": "ok", "nowe": 0}
        with mock.patch.dict(os.environ, {"AUTO_IMPORT_SECRET": SECRET}):
            state = e.run(now=SINCE, sync=sync, merge=lambda *a: {}, accounts=lambda banks, t: {"ing": [{"konto": "A", "koncowka": ""}],
                                                                                    "stary": []})
            self.assertEqual(state["konta"], {"ing": [{"konto": "A", "koncowka": ""}]})

            def boom(*a):
                raise RuntimeError(f"x {SECRET}")
            state = e.run(now=SINCE, sync=sync, merge=lambda *a: {}, accounts=boom)
        self.assertEqual(e.load_state()["konta"], {"ing": [{"konto": "A", "koncowka": ""}]})
        self.assertNotIn(SECRET, json.dumps(state))

    def test_bank_file_never_reaches_the_state(self):
        self.put_bank("ing", self.BANKS["ing"])
        with mock.patch.dict(os.environ, {"AUTO_IMPORT_SECRET": SECRET}):
            e.run(now=SINCE, sync=lambda b, *a: {"nazwa": b, "wynik": "ok", "nowe": 0}, merge=lambda *a: {})
        with open(e.STATE_FILE) as f:
            text = f.read()
        self.assertNotIn("sess", text)
        self.assertNotIn("u1", text)


class Lock(unittest.TestCase):
    """HOM-549: a second run while the lock is held does nothing."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.lock = os.path.join(self.dir.name, "eb-sync.lock")
        patcher = mock.patch.dict(os.environ, {"EB_LOCK_FILE": self.lock})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_second_lock_refused_and_released(self):
        with e.run_lock():
            with self.assertRaises(e.Busy):
                with e.run_lock():
                    pass
        with e.run_lock():  # free again after the first run
            pass

    def test_once_and_przelewy_do_nothing_when_locked(self):
        with e.run_lock(), mock.patch.object(e, "run") as run, mock.patch.object(e, "reconcile") as rec, \
                mock.patch.object(e, "load_banks", return_value=({}, {})), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(e.main(["--once"]), 3)
            self.assertEqual(e.main(["--przelewy", "--proba"]), 3)
        run.assert_not_called()
        rec.assert_not_called()
        self.assertIn("blokada", err.getvalue())

    def test_loop_skips_run_when_locked(self):
        calls = []
        with e.run_lock(), mock.patch.object(e, "log"):
            self.assertFalse(e.safe_run(lambda: calls.append(1)))
        self.assertEqual(calls, [])
        self.assertTrue(e.safe_run(lambda: calls.append(1)))
        self.assertEqual(calls, [1])


class Schedule(unittest.TestCase):
    def test_next_run(self):
        self.assertEqual(e.seconds_until_next_run(datetime.datetime(2026, 11, 20, 5, 0)), 1800)
        self.assertEqual(e.seconds_until_next_run(datetime.datetime(2026, 11, 20, 5, 30)), 86400)


if __name__ == "__main__":
    unittest.main()
