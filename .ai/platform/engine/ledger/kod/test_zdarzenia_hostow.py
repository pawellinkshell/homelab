#!/usr/bin/env python3
"""Tests for .ai/platform/engine/ledger/kod/zdarzenia-hostow, the HOM-386 parts of zdarzenie and
.ai/platform/services/nightly-backup/kod/kopia-zdarzenie."""
import contextlib
import datetime as dt
import io
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
REPO = next(p for p in HERE.parents if (p / ".ai").is_dir())


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


zh = load("zdarzenia_hostow", HERE / "zdarzenia-hostow")
zd = zh.zd
GNIAZDKO_FN = getattr(zh, "gniazdko", None)   # the real reader; class Alarm replaces it
kz = load("kopia_zdarzenie", REPO / ".ai/platform/services/nightly-backup/kod/kopia-zdarzenie")

DEPLOY = {"ts": "2026-11-19T15:38:40+01:00", "caller": "192.168.51.15",
          "request": "app-deploy poczta", "op": "app-deploy", "target": "101",
          "mode": "enforce", "stack": "poczta", "commit": "d8079439be83de69125b98a3534b90e02f4be92d",
          "changed": ["/opt/poczta/odsiew.py"],
          "backup": "/var/lib/pve-op/backup/app-poczta/20261119-153740-d807943",
          "decision": "executed", "rc": 0, "msg": "ok"}


def no_images(sha, stos):
    return []


def step(noc, krok, wynik, ts="2026-11-20T02:00:00+01:00"):
    t = zh.STEP_TYPES[wynik]
    return zd.make(t, source="t", ts=ts, data={"id": "%s:%s:%s" % (noc, krok, wynik),
                                               "noc": noc, "krok": krok, "wynik": wynik})


def full_night(noc, **override):
    out = []
    for k in zd.NIGHT_STEPS:
        out.append(step(noc, k, "start"))
        w = override.get(k.replace("-", "_"), "ok")
        if w:
            out.append(step(noc, k, w))
    return out


class Deploys(unittest.TestCase):
    def test_deployed_has_start_from_backup_stamp(self):
        ev = zh.deploy_events(DEPLOY, no_images)
        self.assertEqual([e["type"] for e in ev], ["DEPLOY_STARTED", "DEPLOYED"])
        self.assertEqual(ev[0]["ts"], "2026-11-19T15:37:40+01:00")
        d = ev[1]["data"]
        self.assertEqual((d["stos"], d["sha"][:7], d["wersja"], d["op"]),
                         ("poczta", "d807943", "d807943", "app-deploy"))
        self.assertNotEqual(ev[0]["data"]["id"], ev[1]["data"]["id"])

    def test_images_recorded_for_app_stacks(self):
        ev = zh.deploy_events(DEPLOY, lambda sha, s: ["dovecot/dovecot:2.4.5"])
        self.assertEqual(ev[1]["data"]["obrazy"], ["dovecot/dovecot:2.4.5"])

    def test_images_from_module_code_before_deploy(self):
        # HOM-1253 A2: the copy in .ai/modules/<x>/kod/ wins (D12); without it deploy/<x>/ as before
        def commit(root, files):
            for rel, text in files.items():
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
                    f.write(text)
            git = ["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(git + ["add", "."], check=True)
            subprocess.run(git + ["commit", "-qm", "x"], check=True)
            return subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True,
                                  text=True).stdout.strip()
        with tempfile.TemporaryDirectory() as root:
            subprocess.run(["git", "init", "-q", root], check=True)
            old = commit(root, {"deploy/x/docker-compose.yml": "services:\n  a:\n    image: stary:1\n"})
            new = commit(root, {".ai/modules/x/kod/docker-compose.yml":
                                "services:\n  a:\n    image: nowy:2\n"})
            saved, zh.REPO = zh.REPO, Path(root)
            try:
                self.assertEqual(zh.images(old, "x"), ["stary:1"])
                self.assertEqual(zh.images(new, "x"), ["nowy:2"])
                self.assertEqual(zh.images(new, "brak"), [])
            finally:
                zh.REPO = saved

    def test_nothing_to_do_shadow_denied_and_reads_are_no_deploy(self):
        for over in ({"changed": []}, {"mode": "shadow"}, {"decision": "denied", "rc": 3},
                     {"op": "app-diff", "mode": "read"}, {"op": "restart"}):
            self.assertEqual(zh.deploy_events({**DEPLOY, **over}, no_images), [], over)

    def test_failed_and_restored(self):
        ev = zh.deploy_events({**DEPLOY, "rc": 1, "changed": [],
                               "msg": "compose up failed; previous files restored, nothing restarted"},
                              no_images)
        self.assertEqual([e["type"] for e in ev], ["DEPLOY_STARTED", "DEPLOY_FAILED", "ROLLED_BACK"])
        ev = zh.deploy_events({**DEPLOY, "rc": 5, "msg": "files installed, then failed"}, no_images)
        self.assertEqual([e["type"] for e in ev], ["DEPLOY_STARTED", "DEPLOY_FAILED"])

    def test_failed_after_install_with_rc_3_or_4(self):
        # pve-op logs these as executed (is-active exits 3 for an inactive unit)
        for rc in (3, 4):
            ev = zh.deploy_events({**DEPLOY, "decision": "executed", "rc": rc,
                                   "msg": "files installed, then failed: systemctl is-active"},
                                  no_images)
            self.assertEqual([e["type"] for e in ev], ["DEPLOY_STARTED", "DEPLOY_FAILED"], rc)

    def test_rollback_and_component_and_self_update(self):
        ev = zh.deploy_events({**DEPLOY, "op": "app-rollback", "request": "app-rollback poczta",
                               "changed": []}, no_images)
        self.assertEqual([e["type"] for e in ev], ["ROLLED_BACK"])
        comp = {**DEPLOY, "op": "deploy", "target": "claude-usage", "request": "deploy claude-usage"}
        comp.pop("stack")
        self.assertEqual(zh.deploy_events(comp, no_images)[1]["data"]["stos"], "claude-usage")
        rb = {**comp, "op": "deploy-rollback", "request": "deploy-rollback claude-usage"}
        ev = zh.deploy_events(rb, no_images)  # HOM-581
        self.assertEqual([(e["type"], e["data"]["stos"]) for e in ev],
                         [("ROLLED_BACK", "claude-usage")])
        self.assertEqual([e["type"] for e in zh.deploy_events({**rb, "rc": 3}, no_images)],
                         ["DEPLOY_FAILED"])
        su = {**comp, "op": "self-update", "target": None}
        self.assertEqual(zh.deploy_events(su, no_images)[1]["data"]["stos"], "pve-op")

    def test_history_replay(self):
        ev = zh.deploy_events(DEPLOY, no_images)
        later = {**DEPLOY, "ts": "2026-11-20T10:00:00+01:00", "commit": "abc1234" + "0" * 33,
                 "backup": "/x/20261120-095900-abc1234"}
        other = {**DEPLOY, "stack": "pytania", "request": "app-deploy pytania"}
        allev = zh.deploy_events(later, no_images) + ev + zh.deploy_events(other, no_images)
        hist = zd.deploy_history(allev, "poczta")
        self.assertEqual([e["data"]["wersja"] for e in hist if e["type"] == "DEPLOYED"],
                         ["d807943", "abc1234"])
        self.assertEqual(len(zd.deploy_history(allev)), 6)


class Night(unittest.TestCase):
    def test_complete_night(self):
        v = zd.night(full_night("2026-11-20", poza_domem=None), "2026-11-20")
        self.assertEqual((v["brak"], v["bledy"]), ([], []))

    def test_missing_and_failed_steps(self):
        ev = [e for e in full_night("2026-11-20", vzdump="blad")
              if e["data"]["krok"] != "kopia" or e["data"]["wynik"] == "start"]
        v = zd.night(ev, "2026-11-20")
        self.assertEqual(v["brak"], ["kopia"])
        self.assertEqual(v["bledy"], ["vzdump"])

    def test_interrupted_offsite_is_fine_and_other_nights_ignored(self):
        ev = full_night("2026-11-20", poza_domem="przerwane") + [step("2026-11-19", "kopia", "blad")]
        self.assertEqual(zd.night(ev, "2026-11-20")["bledy"], [])


class Judge(unittest.TestCase):
    def test_not_judged_before_recording_started(self):
        self.assertIsNone(zh.judge([], "2026-11-20"))
        self.assertIsNone(zh.judge(full_night("2026-11-21"), "2026-11-20"))

    def test_whole_night_missing_after_recording_started(self):
        out = zh.judge(full_night("2026-11-20"), "2026-11-21")
        self.assertEqual([e["data"]["rule"] for e in out], ["noc-kompletna"])
        self.assertIn("wybudzenie", out[0]["data"]["detail"])

    def test_nights_to_judge(self):
        self.assertEqual(zh.nights_to_judge(dt.datetime(2026, 11, 21, 7, 0)), ["2026-11-20"])
        self.assertEqual(zh.nights_to_judge(dt.datetime(2026, 11, 21, 7, 30)),
                         ["2026-11-20", "2026-11-21"])

    def test_once_per_rule_and_night(self):
        ev = full_night("2026-11-20", kopia="blad")
        out = zh.judge(ev, "2026-11-20")
        self.assertEqual([e["data"]["rule"] for e in out], ["noc-bez-bledow"])
        self.assertEqual(zh.judge(ev + out, "2026-11-20"), [])
        self.assertEqual(zh.judge(full_night("2026-11-20"), "2026-11-20"), [])


class Alarm(unittest.TestCase):
    """HOM-2267: one phone notice for an unreachable plug and one for a bad night."""
    NOC = "2027-01-01"
    ZANIK = dt.datetime(2026, 12, 31, 18, 33, 26, tzinfo=dt.timezone.utc)   # the real fault
    CET = dt.timezone(dt.timedelta(hours=1))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.sent, self.err, self.plug = [], None, ("off", self.ZANIK)
        self.linear = []
        nothing = lambda a, ev: 0
        for name, value in {
                "STAN": Path(self.tmp.name) / "stan.json", "cmd_wdrozenia": nothing,
                "cmd_kopie": nothing, "cmd_orca": nothing, "wyslij": self.wyslij,
                "gniazdko": lambda: self.plug, "teraz": lambda: self.now,
                "notify": lambda *a, **k: self.linear.append(a[0])}.items():
            p = mock.patch.object(zh, name, value)
            p.start()
            self.addCleanup(p.stop)
        zd.PATH = os.path.join(self.tmp.name, "z.jsonl")

    def wyslij(self, payload):
        if not self.err:
            self.sent.append(payload)
        return self.err

    def cykl(self, now, events=(), dry=False):
        self.now = now
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            rc = zh.cmd_cykl(type("A", (), {"dry_run": dry})(), events)
        self.out = out.getvalue()
        return rc

    def at(self, day, hour, minute=0):
        return dt.datetime(2026, 12, 31, hour, minute, tzinfo=self.CET) + dt.timedelta(days=day)

    # --- plug (A1, A3)
    def test_plug_replay_of_the_real_fault(self):
        self.plug = ("unavailable", self.ZANIK)
        for hour, minute in ((19, 45), (20, 0), (20, 15)):
            self.cykl(self.at(0, hour, minute))
        self.assertEqual(self.sent, [])
        self.cykl(self.at(0, 20, 30))
        self.cykl(self.at(0, 20, 45))
        self.assertEqual(len(self.sent), 1)
        for text in ("31.12 19:33", "Popraw gniazdko", "przycisk", "listwa ma prąd"):   # cause and fix, 02.01
            self.assertIn(text, self.sent[0]["message"])

    def test_plug_once_a_day(self):
        self.plug = ("unavailable", self.ZANIK)
        for day in (1, 2):
            self.cykl(self.at(day, 17, 45))
            self.assertEqual(len(self.sent), day - 1)
            self.cykl(self.at(day, 18))
            self.cykl(self.at(day, 18, 15))
            self.assertEqual(len(self.sent), day)

    def test_plug_off_or_on_is_silent(self):
        for state in ("off", "on"):
            self.plug = (state, self.ZANIK)
            self.assertEqual(self.cykl(self.at(0, 23)), 0)
        self.assertEqual(self.sent, [])

    def test_plug_unreadable_fails_the_job_and_night_still_judged(self):
        def bad():
            raise zh.Fail("HTTP 502")
        with mock.patch.object(zh, "gniazdko", bad):
            self.assertEqual(self.cykl(self.at(1, 20), full_night("2026-12-30")), 3)
        self.assertEqual(self.linear, ["2026-12-31", self.NOC])

    def test_plug_state_from_ha(self):
        """The real reader, over a fake ha-admin: exact entity only; missing = (None, None)."""
        states = [{"entity_id": zh.GNIAZDKO + "_moc", "state": "1", "last_changed": "x"},
                  {"entity_id": zh.GNIAZDKO, "state": "unavailable",
                   "last_changed": "2026-12-31T18:33:26.910608+00:00"}]
        ha = load("ha_admin_cli", REPO / ".ai/platform/engine/bramka/kod/ha-admin")
        ha.call = lambda cmd: states
        with mock.patch.object(zh, "_modul", lambda name, path: ha):
            state, since = GNIAZDKO_FN()
            self.assertEqual((state, since.replace(microsecond=0)), ("unavailable", self.ZANIK))
            states.pop()
            self.assertEqual(GNIAZDKO_FN(), (None, None))

            def down(cmd):
                raise ha.Error("HTTP 502")
            ha.call = down
            with self.assertRaises(zh.Fail):
                GNIAZDKO_FN()

    def test_plug_unknown_to_ha_is_told_once(self):
        self.plug = (None, None)
        self.cykl(self.at(0, 18))
        self.cykl(self.at(0, 18, 15))
        self.assertEqual(len(self.sent), 1)

    def test_plug_is_the_one_the_gate_switches(self):
        ha = load("ha_admin_gate", REPO / ".ai/platform/engine/bramka/kod/ha_admin.py")
        self.assertEqual(zh.GNIAZDKO, ha.ASUS_LISTWA_PLUG)

    # --- night (A2, A3)
    def bad_night(self):
        ok = [e for d in ("2026-12-30", "2026-12-31") for e in full_night(d)]
        return ok + [step(self.NOC, "wybudzenie", "blad"), step(self.NOC, "sprawdzenie", "blad"),
                     step(self.NOC, "poza-domem", "start")]

    def test_bad_night_one_notice_even_when_already_recorded(self):
        ev = self.bad_night()
        ev += zh.judge(ev, self.NOC)      # the ledger and Linear already know
        self.cykl(self.at(1, 7, 15), ev)
        self.assertEqual(self.sent, [])
        self.cykl(self.at(1, 7, 30), ev)
        self.cykl(self.at(1, 7, 45), ev)
        self.cykl(self.at(2, 7, 15), ev)
        self.assertEqual(len(self.sent), 1)
        for word in (self.NOC, "vzdump, kopia", "wybudzenie, sprawdzenie"):
            self.assertIn(word, self.sent[0]["title"] + self.sent[0]["message"])
        self.assertEqual(self.linear, [])

    def test_first_run_after_the_merge_tells_only_today_and_yesterday(self):
        """No saved keys yet, nights 01.01 and 02.01 both bad: which old nights the phone still gets."""
        ev = self.bad_night() + [step("2027-01-02", "wybudzenie", "blad")]
        ev += [e for d in ("2027-01-03", "2027-01-04") for e in full_night(d)]
        for day, hour, nights in ((2, 7, []), (2, 8, [self.NOC, "2027-01-02"]), (3, 7, []),
                                  (3, 8, ["2027-01-02"]), (4, 8, [])):
            with self.subTest(day=day, hour=hour):
                self.sent.clear()
                zh.STAN.with_name("zdarzenia-hostow-alarmy.json").unlink(missing_ok=True)
                self.cykl(self.at(day, hour), ev)
                self.assertEqual([n for n in (self.NOC, "2027-01-02", "2027-01-03", "2027-01-04")
                                  if any(n in m["title"] for m in self.sent)], nights)
                self.assertEqual(len(self.sent), len(nights))

    def test_second_rule_later_is_no_second_notice(self):
        ev = full_night("2026-12-31") + full_night(self.NOC, kopia="blad", poza_domem=None)
        self.cykl(self.at(1, 8), ev)
        ev.append(step(self.NOC, "poza-domem", "blad"))
        self.cykl(self.at(1, 9), ev)
        self.assertEqual(len(self.sent), 1)

    def test_failed_send_is_retried(self):
        ev = self.bad_night()
        self.err = "webhook: URLError"
        self.assertEqual(self.cykl(self.at(1, 7, 30), ev), 1)     # the night's result, not the notice's
        self.assertIn("telefon noc:%s: webhook: URLError" % self.NOC, self.out)
        self.err = None
        self.assertEqual(self.cykl(self.at(1, 7, 45), ev), 1)
        self.assertEqual(len(self.sent), 1)

    def test_failed_plug_send_keeps_the_result_and_is_retried(self):
        self.plug = ("unavailable", self.ZANIK)
        self.err = "webhook: URLError"
        self.assertEqual(self.cykl(self.at(0, 20, 30)), 0)
        self.assertIn("telefon gniazdko:", self.out)
        self.err = None
        self.assertEqual(self.cykl(self.at(0, 20, 45)), 0)
        self.assertEqual(len(self.sent), 1)

    def test_linear_down_does_not_stop_the_notice(self):
        def down(*a, **k):
            raise RuntimeError("linear")
        with mock.patch.object(zh, "notify", down):
            self.cykl(self.at(1, 7, 30), self.bad_night())
        self.assertEqual(len(self.sent), 1)

    def test_no_notice_when_steps_could_not_be_read(self):
        def down(a, ev):
            raise zh.Fail("ssh docker-op")
        with mock.patch.object(zh, "cmd_kopie", down):
            self.assertEqual(self.cykl(self.at(1, 7, 30), self.bad_night()), 3)
        self.assertEqual(self.sent, [])

    def test_complete_night_and_dry_run_send_nothing(self):
        ok = full_night("2026-12-31") + full_night(self.NOC)
        self.assertEqual(self.cykl(self.at(1, 12), ok), 0)
        self.cykl(self.at(1, 12), self.bad_night(), dry=True)
        self.assertEqual(self.sent, [])
        self.cykl(self.at(1, 12), self.bad_night())     # a dry run marks nothing as sent
        self.assertEqual(len(self.sent), 1)


class Import(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        zd.PATH = os.path.join(self.tmp.name, "z.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_import_is_idempotent(self):
        new = zh.deploy_events(DEPLOY, no_images)
        events = []
        self.assertEqual(zh.importuj(new, events, False), 2)
        self.assertEqual(zh.importuj(zh.deploy_events(DEPLOY, no_images), events, False), 0)
        self.assertEqual(len(zd.read()[0]), 2)

    def test_backup_lines(self):
        e = kz.zdarzenie("vzdump", "blad", "job-abort",
                         dt.datetime(2026, 11, 20, 3, 0, tzinfo=dt.timezone.utc))
        ev = zh.backup_event(e)
        self.assertEqual((ev["type"], ev["data"]["noc"], ev["data"]["opis"]),
                         ("BACKUP_STEP_FAILED", "2026-11-20", "job-abort"))
        self.assertIsNone(zh.backup_event({**e, "krok": "inny"}))
        self.assertIsNone(zh.backup_event({**e, "wynik": "?"}))

    def test_notify_new_issue_then_comment_while_open(self):
        calls = []
        zh.STAN = Path(self.tmp.name) / "stan.json"
        args = dict(issue_fn=lambda t, d, labels, key: calls.append(("issue", key)) or ("HOM-9", "u"),
                    open_fn=lambda i: True, comment_fn=lambda i, b, key: calls.append(("comment", key)))
        v = zd.night([], "2026-11-21")
        out = [zd.make("INVARIANT_VIOLATED", data={"rule": "noc-kompletna", "noc": "2026-11-21",
                                                   "detail": "kopia"})]
        self.assertEqual(zh.notify("2026-11-21", out, v, False, **args), "HOM-9")
        self.assertEqual(zh.notify("2026-11-22", out, v, False, **args), "HOM-9")
        self.assertEqual([c[0] for c in calls], ["issue", "comment"])
        args["open_fn"] = lambda i: False
        zh.notify("2026-11-23", out, v, False, **args)
        self.assertEqual([c[0] for c in calls], ["issue", "comment", "issue"])
        self.assertEqual([c[1] for c in calls], ["kopia:2026-11-21", "kopia:2026-11-22", "kopia:2026-11-23"])


class RunIdentity(unittest.TestCase):
    """HOM-595: account and profile of a run."""
    RUN = {"id": "99b89ac2-2696-4588-86d3-fecf5f436d13", "title": "HOM-389: webhooki",
           "task": "Fix HOM-180 rules", "workflow": "homelab-pr", "model": "opus",
           "status": "failed", "createdAt": "2026-11-23T01:06:32.241Z",
           "startedAt": "2026-11-23T01:06:32.400Z", "finishedAt": "2026-11-23T01:16:32.400Z",
           "costUsd": 0.50667, "prNumber": 512, "completionReason": None,
           "prRefs": [{"number": 512, "origin": "marker", "at": "2026-11-23T01:08:00.000Z"},
                      {"number": 512, "origin": "url"}],
           "steps": [{"id": "impl", "status": "done"}, {"id": "verdict", "status": "failed"}]}

    def test_identity(self):
        """HOM-595: every run event names the account and the profile of the run."""
        cfg = zh.tozsamosci()
        self.assertEqual(cfg.get("konto"), "dev")
        evs = zh.orca_run_events({**self.RUN, "workflow": "pr-review"}, cfg)
        self.assertTrue(all((e["data"]["konto"], e["data"]["profil"], e["data"]["tokeny_rozdzielone"])
                            == ("dev", "recenzent", False) for e in evs))
        pr = zh.orca_run_events({**self.RUN, "task": "Fix it.\nObszar: paperless\n"}, cfg)
        self.assertEqual(pr[0]["data"]["profil"], "agent/paperless")
        dom = zh.orca_run_events({**self.RUN, "task": "Obszar: smart-home"}, cfg)
        self.assertEqual(dom[0]["data"]["profil"], "domena/home")
        self.assertEqual(zh.orca_run_events({**self.RUN, "task": "no area"}, cfg)[0]["data"]["profil"], "zmiana")
        self.assertEqual(zh.orca_run_events({**self.RUN, "workflow": "nowy"}, cfg)[0]["data"]["profil"], "inny")
        self.assertEqual(zh.orca_run_events(self.RUN, {})[0]["data"]["konto"], "nieznane")
        qt = zh.orca_run_events({**self.RUN, "workflow": "quick-task", "task": "Obszar: paperless"}, cfg)
        self.assertEqual(qt[0]["data"]["profil"], "zmiana", "only homelab-pr resolves a domain agent")

    def test_profiles_consistent(self):
        """Every profile token and add-on is a known name."""
        cfg = zh.tozsamosci()
        prof = cfg["profile"]
        names = set(cfg["tokeny_ct104"]) | {"gh-odczyt-ct104"}
        for p in prof.values():
            self.assertLessEqual(set(p.get("tokeny") or []), names)
        for k, v in (cfg.get("dodatki") or {}).items():
            kind, name = k.split("/", 1)
            if kind == "agent":  # agent homes since HOM-1457
                found = [p for p in (zh.REPO / ".ai/modules" / name / "agent",
                                     zh.REPO / ".ai/platform/services" / name / "agent") if p.is_dir()]
            else:
                found = [p for p in [zh.REPO / ".ai/domains" / name / "domena.yaml"] if p.is_file()]
            self.assertTrue(found, k)
            self.assertLessEqual(set(v), names)


class OrcaRuns(unittest.TestCase):
    """HOM-809: Orca runs from the run registry (.ai/platform/engine/orca/kod/rejestr.py) into the ledger."""
    RUN = {"id": "3f2a9c1be4d07a55", "workflow": "pr-review", "title": "pr-review: PR #812",
           "task": "Review PR. HOM-180 rules", "issue": "HOM-809", "pr": 812, "status": "failed",
           "createdAt": "2026-12-01T10:00:00Z", "finishedAt": "2026-12-01T10:12:30Z",
           "costUsd": 0.81234, "error": "check failed",
           "steps": [{"id": "checks", "type": "check", "status": "done", "outputs": {}},
                     {"id": "review", "type": "agent", "status": "failed",
                      "outputs": {"runner": "claude", "model": "opus", "summary": "x"}}]}

    def test_failed_run(self):
        evs = zh.orca_run_events(self.RUN, {})
        self.assertEqual([e["type"] for e in evs], ["execution.orca_run.started",
                                                    "execution.orca_pr.linked",
                                                    "execution.orca_run.failed"])
        self.assertTrue(all(e["issue"] == "HOM-809" for e in evs), "issue from the run record")
        end = evs[-1]["data"]
        self.assertEqual((end["run"], end["koszt_usd"], end["min"], end["krok"], end["pr"],
                          end["powod"], end["model"], end["silnik"]),
                         ("3f2a9c1b", 0.8123, 12.5, "review", 812, "check failed", "opus", "orca"))
        self.assertEqual(evs[0]["data"]["id"], "orca:3f2a9c1be4d07a55:started")
        self.assertEqual(len({e["data"]["id"] for e in evs}), 3)

    def test_unknown_cost_stays_unknown(self):
        # HOM-2009 A4: null cost is not 0 in the ledger; a partial one says how many steps have none
        for cost, want in (({"costUsd": None, "stepsWithoutCost": 2}, (None, 2)),
                           ({"stepsWithoutCost": 1}, (0.8123, 1)), ({}, (0.8123, None))):
            end = zh.orca_run_events({**self.RUN, **cost}, {})[-1]["data"]
            self.assertEqual((end.get("koszt_usd"), end.get("steps_without_cost")), want)

    def test_issue_from_title_when_record_has_none(self):
        run = {**self.RUN, "issue": None, "title": "HOM-77: fix"}
        self.assertEqual(zh.orca_run_events(run, {})[0]["issue"], "HOM-77")
        run = {**self.RUN, "issue": None}
        self.assertIsNone(zh.orca_run_events(run, {})[0]["issue"], "HOM-180 in the task is not it")

    def test_running_then_end_and_cancel(self):
        run = {**self.RUN, "status": "running", "finishedAt": None, "pr": None}
        evs = zh.orca_run_events(run, {})
        self.assertEqual([e["type"] for e in evs], ["execution.orca_run.started"])
        for status, t in (("waiting", None), ("done", "finished"), ("cancelled", "cancelled")):
            out = zh.orca_run_events({**run, "status": status, "finishedAt": "2026-12-01T10:05:00Z"}, {})
            self.assertEqual(out[-1]["type"], "execution.orca_run." + t if t else
                             "execution.orca_run.started")

    def test_cmd_orca_idempotent_and_registry_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            zd.PATH = os.path.join(tmp, "z.jsonl")
            zh.orca_registry_runs = lambda: [self.RUN, {"bad": 1}]
            a = type("A", (), {"dry_run": False})()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(zh.cmd_orca(a, []), 0)
                self.assertEqual(zh.cmd_orca(a, zd.read()[0]), 0)
            self.assertEqual(len(zd.read()[0]), 3)

            def broken():
                raise zh.rejestr.RejestrError("down")
            zh.orca_registry_runs = broken
            with self.assertRaises(zh.Fail):
                zh.cmd_orca(a, [])

    def test_cykl_runs_every_import_despite_one_failure(self):
        calls = []

        def ok(name):
            return lambda a, ev: calls.append(name) or 0

        def bad(a, ev):
            calls.append("orca")
            raise zh.Fail("registry down")
        saved = (zh.cmd_wdrozenia, zh.cmd_kopie, zh.cmd_orca, zh.nights_to_judge)
        try:
            zh.cmd_wdrozenia, zh.cmd_kopie = ok("wdrozenia"), ok("kopie")
            zh.cmd_orca, zh.nights_to_judge = bad, lambda now: []
            with contextlib.redirect_stderr(io.StringIO()), \
                    mock.patch.object(zh, "alarm_gniazdka", lambda now, dry: None):
                rc = zh.cmd_cykl(type("A", (), {"dry_run": True})(), [])
        finally:
            zh.cmd_wdrozenia, zh.cmd_kopie, zh.cmd_orca, zh.nights_to_judge = saved
        self.assertEqual(rc, 3)
        self.assertEqual(calls, ["wdrozenia", "kopie", "orca"])

    def test_event_types_described(self):
        for t in ("execution.orca_run.started", "execution.orca_run.finished",
                  "execution.orca_run.failed", "execution.orca_run.cancelled",
                  "execution.orca_pr.linked"):
            self.assertIn(t, zd.TYPES)


class KopiaZdarzenie(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "kopia-zdarzenia.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, **env):
        e = {"PATH": "/usr/bin:/bin", "KOPIA_ZDARZENIA_PLIK": self.path, **env}
        return subprocess.run([sys.executable, str(REPO / ".ai/platform/services/nightly-backup/kod/kopia-zdarzenie"),
                               *args], capture_output=True, text=True, env=e)

    def lines(self):
        with open(self.path) as f:
            return [json.loads(x) for x in f]

    def test_night_boundary(self):
        tz = dt.timezone(dt.timedelta(hours=1))
        for when, noc in ((dt.datetime(2026, 11, 20, 1, 55, tzinfo=tz), "2026-11-20"),
                          (dt.datetime(2026, 11, 21, 1, 30, tzinfo=tz), "2026-11-20"),
                          (dt.datetime(2026, 11, 20, 6, 0, tzinfo=tz), "2026-11-20")):
            self.assertEqual(kz.zdarzenie("poza-domem", "ok", teraz=when)["noc"], noc, when)

    def test_night_boundary_wake_at_one(self):
        # HOM-1470: the wake starts at 01:00; the offsite copy may still end at 01:30
        tz = dt.timezone(dt.timedelta(hours=1))
        for krok, hm, noc in (("wybudzenie", (1, 0), "2026-11-21"), ("vzdump", (2, 0), "2026-11-21"),
                              ("sprawdzenie", (6, 0), "2026-11-21"), ("poza-domem", (1, 30), "2026-11-20")):
            when = dt.datetime(2026, 11, 21, *hm, tzinfo=tz)
            self.assertEqual(kz.zdarzenie(krok, "ok", teraz=when)["noc"], noc, krok)

    def test_systemd_result(self):
        self.assertEqual(self.run_cli("wybudzenie", "start").returncode, 0)
        self.run_cli("wybudzenie", SERVICE_RESULT="success")
        self.run_cli("poza-domem", SERVICE_RESULT="timeout")
        self.run_cli("kopia", SERVICE_RESULT="exit-code", EXIT_STATUS="1")
        got = [(x["krok"], x["wynik"], x.get("opis")) for x in self.lines()]
        self.assertEqual(got, [("wybudzenie", "start", None), ("wybudzenie", "ok", None),
                               ("poza-domem", "przerwane", "timeout"),
                               ("kopia", "blad", "exit-code 1")])
        self.assertEqual(oct(os.stat(self.path).st_mode & 0o777), "0o644")

    def test_never_fails(self):
        for args, env in ((("nieznany", "ok"), {}), (("kopia",), {}),
                          (("kopia", "ok"), {"KOPIA_ZDARZENIA_PLIK": "/nie/ma/katalogu/x.jsonl"})):
            r = self.run_cli(*args, **env)
            self.assertEqual(r.returncode, 0, args)
            self.assertTrue(r.stderr, args)
        self.assertFalse(os.path.exists(self.path))

    def test_units_and_hook_wired(self):
        nb = REPO / ".ai/platform/services/nightly-backup/kod"
        for unit, krok in (("wake-pbs-for-backup.service", "wybudzenie"),
                           ("immich-library-backup.service", "kopia"),
                           ("kopia-poza-domem.service", "poza-domem")):
            text = (nb / unit).read_text()
            self.assertIn("ExecStartPre=-/usr/local/sbin/kopia-zdarzenie %s start" % krok, text)
            self.assertIn("ExecStopPost=-/usr/local/sbin/kopia-zdarzenie %s\n" % krok, text)
        ib = (nb / "immich-library-backup.service").read_text()
        self.assertLess(ib.index("kopia-zdarzenie kopia\n"), ib.index("ExecStopPost=-/usr/local/sbin/pbs-poweroff"))
        self.assertIn("ExecStopPost=-/usr/local/sbin/kopia-zdarzenie sprawdzenie",
                      (REPO / ".ai/platform/services/vzdump-check/kod/vzdump-check.service").read_text())
        man = json.loads((nb / "manifest.json").read_text())
        self.assertIn("kopia-zdarzenie", [f["src"] for f in man["files"]])
        self.assertEqual(set(kz.KROKI), set(zd.NIGHT_STEPS))

    def test_hook_emits_vzdump_steps(self):
        fake = os.path.join(self.tmp.name, "fake")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\necho \"$@\" >> %s.log\n" % fake)
        os.chmod(fake, 0o755)
        # job-end/job-abort would call the real systemctl: only job-start runs, the rest is read
        for phase in ("job-start",):
            subprocess.run(["bash", str(REPO / ".ai/platform/services/nightly-backup/kod/immich-after-vzdump"), phase],
                           env={"PATH": "/usr/bin:/bin", "STOREID": "pbs-wd12",
                                "KOPIA_ZDARZENIE": fake, "VW_BACKUP": "/bin/true",
                                "ZRZUTY": "/bin/true"}, capture_output=True, text=True)
        with open(fake + ".log") as f:
            self.assertEqual(f.read(), "vzdump start\n")
        hook = (REPO / ".ai/platform/services/nightly-backup/kod/immich-after-vzdump").read_text()
        self.assertIn('if [[ "$phase" == "job-end" ]]; then zdarzenie ok; else zdarzenie blad '
                      'job-abort; fi', hook)





class OpMode(unittest.TestCase):
    """HOM-625: ZDARZENIA_SSH_HOST=docker-op reads the backup log with `czytaj <path>`."""

    def test_kopie(self):
        from unittest import mock
        seen = []

        def ssh(*args):
            seen.append(args)
            return ""
        a = mock.Mock(dry_run=True)
        with mock.patch.object(zh, "SSH_HOST", "docker-op"), mock.patch.object(zh, "ssh", ssh), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(zh.cmd_kopie(a, []), 0)
        self.assertEqual(seen, [("docker-op", "czytaj " + zh.PLIK_KOPII)])
        self.assertIn("0 nowych", out.getvalue())


if __name__ == "__main__":
    unittest.main()
