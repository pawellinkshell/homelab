#!/usr/bin/env python3
"""Tests of scripts/triage/zbierz and scripts/triage/triage (HOM-689).
Run: python3 scripts/triage/test_triage.py"""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


z = load("zbierz")
t = load("triage")


def digest(fixture):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = z.main(["--fixture", os.path.join(FIX, fixture)])
    assert rc == 0
    return out.getvalue()


class Collector(unittest.TestCase):
    def test_every_source_has_a_status_line(self):
        d = digest("brak-zrodel")
        for s in z.SOURCES:
            self.assertRegex(d, r"(?m)^- %s: (ok|niedostępne)" % s)
        self.assertIn("- gatus: niedostępne: brak w fixture", d)
        self.assertIn("- pve-backup: niedostępne", d)

    def test_zapisz_writes_the_same_digest_it_prints(self):
        """HOM-690: the session skill saves the digest without a shell redirect (needs approval)."""
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "skrot.md")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = z.main(["--fixture", os.path.join(FIX, "awaria-backupu"), "--zapisz", path])
        self.assertEqual(rc, 0)
        with open(path, encoding="utf-8") as f:
            saved = f.read()
        self.assertEqual(saved, out.getvalue())
        self.assertEqual(saved, digest("awaria-backupu"))
        self.assertFalse(os.path.exists(path + ".tmp"))

    def test_backup_failure_is_one_signature_with_count_and_detail(self):
        d = digest("awaria-backupu")
        line = [l for l in d.splitlines() if "| pve-backup |" in l]
        self.assertEqual(len(line), 1)
        self.assertIn("x3", line[0])
        self.assertIn("No route to host", d)

    def test_guard_never_drops_failing_signatures_over_the_size_cap(self):
        since = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        recs = [z.rec("gatus", "endpoint-%03d down" % i, since, "x" * 400, "") for i in range(300)]
        probs = z.group(recs + recs[:5])    # repeats merge, never vanish
        self.assertEqual(len(probs), 300)
        for p in probs:
            p["stan"] = "nowy"
        text = z.fit({"teraz": "t", "okno_h": 72}, {}, probs, ["c"] * 100)
        for p in probs:
            self.assertIn("[%s]" % p["id"], text)
        self.assertIn("pominięto 100", text)

    def test_drift_components_are_problems(self):
        d = digest("awaria-backupu")
        self.assertIn("drift: nightly-backup niezgodny z repo", d)

    def test_repeats_merge_and_newest_is_the_sample(self):
        a = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        b = a + dt.timedelta(hours=5)
        p, = z.group([z.rec("ci", "main: X", a, "old", ""), z.rec("ci", "main: X", b, "new", "")])
        self.assertEqual((p["liczba"], p["probka"], p["pierwszy"], p["ostatni"]), (2, "new", a, b))

    def test_fingerprint_is_stable_and_marks_ongoing(self):
        self.assertEqual(z.fingerprint("ci", "main: X"), z.fingerprint("ci", "main: X"))
        rd = z.Reader(os.path.join(FIX, "awaria-backupu"))
        teraz = z.parse_ts(open(os.path.join(FIX, "awaria-backupu", "teraz.txt")).read())
        _, _, first, _ = z.collect(rd, 72, set(), teraz)
        _, _, again, _ = z.collect(rd, 72, {p["id"] for p in first}, teraz)
        self.assertTrue(all(p["stan"] == "trwa" for p in again))

    def test_parser_error_marks_source_unavailable_not_crash(self):
        class Bad(z.Reader):
            def gatus(self):
                return [{"results": "not a list"}]
        _, status, _, _ = z.collect(Bad(os.path.join(FIX, "brak-zrodel")), 72, set())
        self.assertTrue(status["gatus"].startswith("niedostępne: błąd parsera"))


def good_report(d):
    ids = t.PID.findall(d)
    pid = next(l for l in d.splitlines() if "| pve-backup |" in l)[1:8]
    ev = next(l.strip()[2:] for l in d.splitlines() if l.strip().startswith("> TASK ERROR"))
    return {"problemy": [{"id": pid, "ranga": 1, "waga": "krytyczna", "tytul": "Nocny backup nie działa",
                          "przyczyna": "PBS na ASUS nieosiągalny o 02:00.", "dowody": [ev], "obszar": "backup",
                          "karta": ".ai/okf/backup.md", "kroki": ["pve-diag backups"]}],
            "pozostale": [{"id": i, "powod": "szum"} for i in ids if i != pid],
            "brak_danych": ["glances: brak"]}


class Check(unittest.TestCase):
    def setUp(self):
        self.d = digest("awaria-backupu")

    def test_valid_report_passes(self):
        self.assertEqual(t.sprawdz(self.d, good_report(self.d)), [])

    def test_invented_evidence_fails(self):
        r = good_report(self.d)
        r["problemy"][0]["dowody"] = ["PBS datastore corrupted on disk sdb, SMART errors 512"]
        self.assertTrue(any("not in the digest" in e for e in t.sprawdz(self.d, r)))

    def test_silently_dropped_problem_fails(self):
        r = good_report(self.d)
        r["pozostale"].pop()
        self.assertTrue(any("neither ranked nor" in e for e in t.sprawdz(self.d, r)))

    def test_unknown_area_and_missing_card_fail(self):
        r = good_report(self.d)
        r["problemy"][0].update(obszar="kopie", karta=".ai/okf/nie-ma.md")
        errs = t.sprawdz(self.d, r)
        self.assertTrue(any("obszar" in e for e in errs) and any("does not exist" in e for e in errs))

    def test_more_than_five_ranked_fails(self):
        r = good_report(self.d)
        p = r["problemy"][0]
        moved = r["pozostale"][:5]
        r["pozostale"] = r["pozostale"][5:]
        r["problemy"] = [p] + [dict(p, id=m["id"], ranga=i) for i, m in enumerate(moved, 2)]
        self.assertTrue(any("at most 5" in e for e in t.sprawdz(self.d, r)))

    def test_draft_mode_writes_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = t.zglos(good_report(self.d), tak=False)
        self.assertEqual(rc, 0)
        self.assertIn("SZKIC", out.getvalue())


class FakeRejestr:
    """Stub of scripts/orca/rejestr.py for cykl."""
    FINISHED = ("done", "failed", "cancelled")

    class RejestrError(RuntimeError):
        pass

    def __init__(self, run, answer):
        self._run, self._answer, self.started = run, answer, []

    def run(self, rid):
        return self._run

    def last_marked(self, run, marker):
        return self._answer

    def start(self, wf, task=None, title=None):
        self.started.append(wf)
        return "abcdef123456"


class Cycle(unittest.TestCase):
    RUN = {"status": "done", "graphState": {"taken": ["pusty.fail->owner", "owner.approve->ok"]}}

    def run_for(self, report):
        run = json.loads(json.dumps(self.RUN))
        run["graphState"]["outputs"] = {"check": {"exitCode": 0, "output": "TRIAGE-SHA: %s\ntriage sprawdz: ok" % t.kanon(report)}}
        return run

    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp()
        self.stan = os.path.join(self.dir, "triage.json")
        with open(self.stan, "w") as f:
            json.dump({"run": "abcdef123456", "slot": "2026-11-27 07:15"}, f)
        self.saved = (t.STAN, t._rejestr, t.zglos)
        t.STAN = self.stan
        self.filed = []

    def tearDown(self):
        t.STAN, t._rejestr, t.zglos = self.saved

    def answer(self, report):
        return "1. x\nTRIAGE: 1 z 1 problemów\n```json\n%s\n```" % json.dumps(report)

    def go(self, answer, zglos_rc=0, run=None):
        run = run or self.run_for(self.report())
        t._rejestr = lambda: FakeRejestr(run, answer)
        t.zglos = lambda w, tak=False: (self.filed.append(w), zglos_rc)[1]
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            rc = t.cykl()
        return rc, json.load(open(self.stan)), err.getvalue()

    def report(self):
        return good_report(digest("awaria-backupu"))

    def test_approved_valid_report_is_filed_and_run_cleared(self):
        rc, stan, _ = self.go(self.answer(self.report()))
        self.assertEqual((rc, len(self.filed)), (0, 1))
        self.assertNotIn("run", stan)

    def test_malformed_report_is_not_filed_and_run_cleared(self):
        bad = {"problemy": [{"id": "P123456", "tytul": "x"}]}
        rc, stan, err = self.go(self.answer(bad))
        self.assertEqual((rc, self.filed), (1, []))
        self.assertNotIn("run", stan)
        self.assertIn("not filed", err)

    def test_broken_json_is_not_filed_and_run_cleared(self):
        rc, stan, _ = self.go('TRIAGE: 1\n```json\n{"problemy": [\n```')
        self.assertEqual((rc, self.filed), (1, []))
        self.assertNotIn("run", stan)

    def test_linear_error_keeps_run_for_retry(self):
        rc, stan, _ = self.go(self.answer(self.report()), zglos_rc=3)
        self.assertEqual(rc, 3)
        self.assertEqual(stan["run"], "abcdef123456")

    def test_linear_retries_are_bounded(self):
        for i in range(t.MAX_PROB_ZGLOSZENIA - 1):
            rc, stan, _ = self.go(self.answer(self.report()), zglos_rc=3)
            self.assertEqual(stan.get("proby"), i + 1)
        rc, stan, err = self.go(self.answer(self.report()), zglos_rc=3)
        self.assertNotIn("run", stan)
        self.assertIn("dropped", err)

    def test_id_must_match_exactly(self):
        r = self.report()
        r["problemy"][0]["id"] = r["problemy"][0]["id"] + "]x"
        self.assertTrue(any("bad id" in e for e in t.ksztalt(r)))

    def test_answer_differing_from_checked_report_is_not_filed(self):
        other = self.report()
        other["problemy"][0]["dowody"] = ["invented line"]
        rc, stan, err = self.go(self.answer(other))
        self.assertEqual((rc, self.filed), (1, []))
        self.assertIn("TRIAGE-SHA", err)

    def test_rejected_gate_files_nothing(self):
        run = {"status": "done", "graphState": {"taken": ["owner.reject->rejected"]}}
        rc, stan, _ = self.go(self.answer(self.report()), run=run)
        self.assertEqual((rc, self.filed), (0, []))
        self.assertNotIn("run", stan)


class Sources(unittest.TestCase):
    since = dt.datetime(2026, 11, 20, tzinfo=dt.timezone.utc)

    def test_ci_timeouts_and_startup_failures_count(self):
        runs = [{"conclusion": c, "name": c, "createdAt": "2026-11-26T10:00:00Z"}
                for c in ("failure", "timed_out", "startup_failure", "success", "cancelled")]
        _, out = z.det_ci(runs, self.since)
        self.assertEqual(sorted(r["obiekt"] for r in out), ["failure", "startup_failure", "timed_out"])

    def test_capped_source_is_marked_truncated(self):
        runs = [{"conclusion": "success", "name": "x", "createdAt": "2026-11-26T10:00:00Z"}] * z.LIMIT_CI
        summary, _ = z.det_ci(runs, self.since)
        self.assertIn("UCIĘTE", summary)
        summary, _ = z.det_ci(runs[:5], self.since)
        self.assertNotIn("UCIĘTE", summary)

    def test_blind_key_source_is_a_problem_live(self):
        class Blind(z.Reader):
            pass
        for m in ("gatus", "metryki", "glances", "pve_backup", "pve_zadania", "pve_op", "orca", "ci"):
            setattr(Blind, m, lambda self: (_ for _ in ()).throw(z.Niedostepne("timeout")))
        Blind.git = lambda self, since: ""
        _, status, probs, _ = z.collect(Blind(None), 72, set())
        blind = sorted(p["obiekt"] for p in probs if p["zrodlo"] == "zrodla")
        self.assertEqual(blind, sorted(z.KLUCZOWE))


class MoreSources(unittest.TestCase):
    since = dt.datetime(2026, 11, 20, tzinfo=dt.timezone.utc)

    def test_pve_op_limit_is_accepted_by_pve_op(self):
        self.assertTrue(1 <= z.LIMIT_PVE_OP <= 999)

    def test_orca_cap_is_marked_truncated(self):
        runs = [{"status": "done", "createdAt": "2026-11-26T10:00:00Z"}] * z.LIMIT_ORCA
        summary, out = z.det_orca(runs, self.since)
        self.assertIn("UCIĘTE", summary)
        self.assertEqual(out, [])

    def test_can_i_answer_is_not_a_problem(self):
        line = json.dumps({"ts": "2026-11-26T10:00:00+01:00", "request": "can-i deploy x", "op": "can-i",
                           "decision": "checked", "rc": 0, "msg": "allowed"})
        _, out = z.det_pve_op(line, self.since)
        self.assertEqual(out, [])

    def test_backup_outside_window_or_running_is_ignored(self):
        text = "\n".join([
            "2026-11-10 02:00  vzdump  -  root@pam  some old error  UPID:pve:1:vzdump::root@pam:",
            "2026-11-26 02:00  vzdump  -  root@pam  w toku  UPID:pve:2:vzdump::root@pam:",
            "2026-11-26 03:00  vzdump  -  root@pam  new error  UPID:pve:3:vzdump::root@pam:"])
        _, out = z.det_pve_backup(text, self.since)
        self.assertEqual([r["linia"].split(": ", 1)[1] for r in out], ["new error"])


    def test_gatus_recovered_endpoint_still_reports_failures(self):
        res = [{"success": False, "errors": ["connection refused"], "timestamp": "2026-11-26T10:%02d:00Z" % i}
               for i in range(19)] + [{"success": True, "errors": [], "timestamp": "2026-11-26T10:30:00Z"}]
        summary, out = z.det_gatus([{"group": "G", "name": "N", "results": res}], self.since)
        self.assertEqual(len(out), 19)
        self.assertIn("teraz OK", out[0]["linia"])
        self.assertIn("0 czerwonych teraz", summary)

    def test_backup_cap_is_marked_truncated(self):
        rows = ["2026-11-26 %02d:%02d  vzdump  -  root@pam  OK  UPID:pve:%d:vzdump::root@pam:" % (i // 60, i % 60, i)
                for i in range(z.LIMIT_BACKUP)]
        summary, _ = z.det_pve_backup("\n".join(rows), self.since)
        self.assertIn("UCIĘTE", summary)


    def test_gatus_short_history_is_marked_truncated(self):
        # a full page of green results that starts after the window start: part of 72 h unseen
        res = [{"success": True, "errors": [], "timestamp": "2026-11-26T10:%02d:00Z" % (i % 60)}
               for i in range(z.GATUS_PAGE)]
        summary, out = z.det_gatus([{"group": "G", "name": "N", "results": res}], self.since)
        self.assertEqual(out, [])
        self.assertIn("UCIĘTE", summary)
        # a heartbeat with few results is complete, not truncated
        summary, _ = z.det_gatus([{"group": "G", "name": "H", "results": res[:2]}], self.since)
        self.assertNotIn("UCIĘTE", summary)

    def test_unreadable_rows_are_counted(self):
        summary, _ = z.det_pve_backup("2026-11-26 02:00 garbage without upid", self.since)
        self.assertIn("pominięto 1", summary)
        summary, _ = z.det_pve_op('not json\n{"ts": "2026-11-26T10:00:00+01:00", "rc": 0, "decision": "executed"}', self.since)
        self.assertIn("pominięto 1", summary)

    def test_backup_keeps_per_guest_errors(self):
        text = "\n".join([
            "2026-11-26 02:00  vzdump  -  root@pam  job errors  UPID:pve:3:vzdump::root@pam:",
            "  ERROR: Backup of VM 105 failed - unable to open file",
            "  TASK ERROR: job errors"])
        _, out = z.det_pve_backup(text, self.since)
        self.assertIn("ERROR: Backup of VM 105 failed", out[0]["szczegol"])

    def test_short_commit_hashes_merge(self):
        self.assertEqual(z.normalize("fix a1b2c3d broke"), z.normalize("fix f9e8d7c broke"))
        self.assertIn("facade", z.normalize("facade error"))   # a word without digits stays

    def test_every_source_has_a_coverage_contract(self):
        import inspect
        self.assertEqual(set(z.POKRYCIE), set(z.SOURCES))
        for src, (kind, cap) in z.POKRYCIE.items():
            self.assertIn(kind, ("window+cap", "snapshot", "context"))
            if kind == "window+cap":
                self.assertIsInstance(getattr(z, cap), int, src)
                det = z.DETECTORS[src][1]
                self.assertIn("UCIĘTE" if src == "gatus" else "uciete(", inspect.getsource(det), src)


    def test_cap_hit_is_truncated_even_with_an_old_record(self):
        # PVE orders by end time: one long task that started before the window must not hide the cap
        rows = ["2026-11-10 02:00  vncshell  -  root@pam  unexpected status  UPID:pve:0:vncshell::root@pam:"]
        rows += ["2026-11-26 10:00  vzstart  101  root@pam  failed  UPID:pve:%d:vzstart:101:root@pam:" % i
                 for i in range(1, z.LIMIT_ZADANIA)]
        summary, _ = z.det_pve_zadania("\n".join(rows), self.since)
        self.assertIn("UCIĘTE", summary)
        runs = [{"status": "done", "createdAt": "2026-11-26T10:00:00Z"}] * (z.LIMIT_ORCA - 1)
        runs.append({"status": "done", "createdAt": "2026-11-01T10:00:00Z"})
        summary, _ = z.det_orca(runs, self.since)
        self.assertIn("UCIĘTE", summary)

    def test_metrics_without_age_is_unhealthy(self):
        _, out = z.det_metryki((200, {}), self.since)
        self.assertEqual(len(out), 1)


class DigestIntegrity(unittest.TestCase):
    def run_file(self, sha):
        import tempfile
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump({"graphState": {"outputs": {"collect": {"output": "...\nSKROT-SHA: %s\n" % sha}}}}, f)
        f.close()
        return f.name

    def test_unchanged_digest_passes_and_edited_fails(self):
        import hashlib
        d = "digest\n"
        good = self.run_file(hashlib.sha256(d.encode()).hexdigest())
        self.assertEqual(t.skrot_nietkniety(d, good), "")
        self.assertIn("changed after collect", t.skrot_nietkniety(d + "forged line\n", good))


class Slots(unittest.TestCase):
    def test_slots(self):
        tz = dt.timezone(dt.timedelta(hours=1))
        at = lambda h, m: dt.datetime(2026, 11, 27, h, m, tzinfo=tz)
        self.assertEqual(t.slot_teraz(at(7, 15)), "2026-11-27 07:15")
        self.assertEqual(t.slot_teraz(at(9, 0)), "2026-11-27 07:15")
        self.assertIsNone(t.slot_teraz(at(9, 15)))
        self.assertEqual(t.slot_teraz(at(17, 30)), "2026-11-27 17:15")
        self.assertIsNone(t.slot_teraz(at(3, 0)))

    def test_areas_are_read_from_obszary_yaml(self):
        self.assertIn("backup", t.obszary())
        self.assertIn("lenovo-pve", t.obszary())


if __name__ == "__main__":
    unittest.main()
