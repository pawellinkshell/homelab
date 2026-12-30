#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/wyzwalacz and .ai/platform/engine/orca/kod/automatyzacje (HOM-658).
Run: python3 -m unittest .ai/platform/engine/orca/kod/test_wyzwalacz.py

Live sources (Linear, GitHub, registry, przebieg) are passed in as fakes; `automatyzacje` talks
to a fake `orca` on ORCA_BIN that keeps the automations in a JSON file."""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))


def load(name):
    loader = importlib.machinery.SourceFileLoader(name, os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


wz = load("wyzwalacz")
au = load("automatyzacje")

CFG = {"max_startow": 2, "max_prob": 2,
       "linear-agent": {"zespol": "HOM", "etykieta": "agent", "od": "2026-11-27T00:00:00Z",
                        "stany": ["triage", "backlog", "unstarted"]},
       "pr-review": {"limit_recenzji": 5}}
SHA = "a" * 40


def issue(ident, created="2026-11-28T10:00:00Z", state="backlog", labels=("agent",)):
    return {"identifier": ident, "createdAt": created, "state": {"type": state},
            "labels": [{"name": n} for n in labels]}


def pr(n, draft=False, body="Closes HOM-1", author="pawellinkshell", head=SHA, branch="x"):
    return {"number": n, "isDraft": draft, "body": body, "author": {"login": author},
            "headRefOid": head, "headRefName": branch}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["ORCA_WYZWALACZE_STAN"] = self.tmp.name
        self.started = []

    def tearDown(self):
        os.environ.pop("ORCA_WYZWALACZE_STAN", None)
        self.tmp.cleanup()

    def fake_start(self, rc=3):
        def start(workflow, *args):
            self.started.append((workflow,) + args)
            return ("%012d" % len(self.started) if rc in (0, 1, 3) else None), rc
        return start


class LinearAgent(Base):
    def run_cycle(self, issues, rc=3, runs=()):
        return wz.cykl("linear-agent", cfg=CFG, sources={"issues": lambda: issues,
                                                         "runs": lambda: list(runs),
                                                         "start": self.fake_start(rc)})

    def test_issue_with_a_registry_run_is_not_started(self):
        self.run_cycle([issue("HOM-701")], runs=[{"workflow": "homelab-pr", "issue": "HOM-701"}])
        self.assertEqual(self.started, [])

    def test_starts_new_labelled_issue_once(self):
        lines = self.run_cycle([issue("HOM-700")])
        self.assertEqual(self.started, [("homelab-pr", "--issue", "HOM-700")])
        self.assertIn("run 000000000001", lines[0])
        self.run_cycle([issue("HOM-700")])
        self.assertEqual(len(self.started), 1, "ledger must block a second start")

    def test_skips_old_started_and_unlabelled(self):
        lines = self.run_cycle([issue("HOM-1", created="2026-11-20T00:00:00Z"),
                                issue("HOM-2", state="started"),
                                issue("HOM-3", labels=("Bug",))])
        self.assertEqual(self.started, [])
        self.assertEqual(lines, ["linear-agent: nothing to do"])

    def test_bounded_starts_and_retries(self):
        lines = self.run_cycle([issue("HOM-%d" % i) for i in (10, 11, 12)])
        self.assertEqual(len(self.started), 2)
        self.assertIn("1 more wait", lines[-1])
        self.started.clear()
        # a failed start (rc 2, no run) is retried once more, then never again
        for _ in range(3):
            self.run_cycle([issue("HOM-50")], rc=2)
        self.assertEqual(len(self.started), 2)

    def test_proba_starts_and_writes_nothing(self):
        lines = wz.cykl("linear-agent", proba=True, cfg=CFG,
                        sources={"issues": lambda: [issue("HOM-700")], "runs": lambda: [],
                                 "start": self.fake_start()})
        self.assertEqual(self.started, [])
        self.assertIn("would start homelab-pr --issue HOM-700", lines[0])
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "linear-agent.json")))

    def test_lock_held_means_no_work(self):
        held = wz.Ledger("linear-agent")
        self.assertTrue(held.acquire())
        try:
            lines = self.run_cycle([issue("HOM-700")])
        finally:
            held.release()
        self.assertEqual(self.started, [])
        self.assertIn("another cycle", lines[0])


class PrReview(Base):
    def run_cycle(self, prs, runs=(), state="SUCCESS", klasa="A"):
        return wz.cykl("pr-review", cfg=CFG, sources={
            "prs": lambda: prs, "runs": lambda: list(runs), "rollup": lambda sha: state,
            "klasa": lambda n: klasa, "start": self.fake_start()})

    def test_green_ready_pr_gets_one_review_per_head(self):
        self.run_cycle([pr(5)])
        self.assertEqual(self.started, [("pr-review", "--pr", "5")])
        self.run_cycle([pr(5)])
        self.assertEqual(len(self.started), 1)
        self.run_cycle([pr(5, head="b" * 40)])
        self.assertEqual(len(self.started), 2, "a new head gets a new review")

    def test_tylko_limits_to_one_pr(self):
        wz.cykl("pr-review", cfg=CFG, tylko="#12", sources={
            "prs": lambda: [pr(11), pr(12), pr(121)], "runs": lambda: [],
            "rollup": lambda sha: "SUCCESS", "klasa": lambda n: "A", "start": self.fake_start()})
        self.assertEqual(self.started, [("pr-review", "--pr", "12")])

    def test_skips_draft_renovate_red_and_no_issue(self):
        self.run_cycle([pr(1, draft=True), pr(2, author="app/renovate"),
                        pr(3, branch="renovate/x"), pr(4, body="no issue")])
        self.run_cycle([pr(6)], state="PENDING")
        self.run_cycle([pr(7)], state="FAILURE")
        self.assertEqual(self.started, [])

    def test_review_limit_goes_to_owner(self):
        runs = [{"workflow": "pr-review", "pr": 8} for _ in range(5)]
        lines = self.run_cycle([pr(8)], runs=runs)
        self.assertEqual(self.started, [])
        self.assertTrue(any("limit 5" in ln for ln in lines))

    def test_merge_only_head_after_pass_gets_review_at_limit(self):
        """HOM-1087 A1: 4 FAILs and a PASS of X; the new head has the same own PR diff (only a
        merge of main, pr-review's HOM-1068 rule), so the limit does not stop its review."""
        x = "c" * 40
        runs = [{"workflow": "pr-review", "pr": 8, "status": "done", "createdAt": "t%d" % i,
                 "task": "PR: #8\nHead: %s\n" % (str(i) * 40)} for i in range(1, 5)]
        runs.append({"workflow": "pr-review", "pr": 8, "status": "done", "createdAt": "t5",
                     "task": "PR: #8\nHead: %s\n" % x,
                     "graphState": {"taken": ["checks.pass->scope", "verdict.pass->ok"]},
                     # HOM-805: a pass also needs a report werdykt passes
                     "steps": [{"id": "verdict", "status": "done", "outputs": {"output": "".join(
                         "| %s | PASS | a:1 |\n" % r for r in "A1 R1 R2 R3 R4 R5 R6 R7 R8 C1 C2 C3 C4".split())
                         .join(["| # | Result | Evidence |\n", "\nVERDICT: pass\n"])}}]})
        mod = wz.pr_review()
        orig = mod.own_patch_ids
        mod.own_patch_ids = lambda shas: {s: ("same" if s in (x, SHA) else None) for s in shas}
        try:
            lines = self.run_cycle([pr(8)], runs=runs)
        finally:
            mod.own_patch_ids = orig
        self.assertEqual(self.started, [("pr-review", "--pr", "8")], lines)

    def test_run_stopped_on_checks_is_not_in_the_limit(self):
        """HOM-731 A2: 4 full runs and 1 stopped on red checks still allow a review of a new
        head; the head stopped on checks counts as reviewed."""
        full = [{"workflow": "pr-review", "pr": 8, "graphState": {"taken": ["checks.pass->scope"]}}
                for _ in range(4)]
        stop = {"workflow": "pr-review", "pr": 8, "task": "Head: %s\n" % SHA,
                "graphState": {"taken": ["checkout.pass->checks", "checks.fail->failed"]}}
        self.run_cycle([pr(8)], runs=full + [stop])
        self.assertEqual(self.started, [], "the head stopped on checks was reviewed")
        lines = self.run_cycle([pr(8, head="b" * 40)], runs=full + [stop])
        self.assertEqual(self.started, [("pr-review", "--pr", "8")], lines)

    def test_class_b_second_review_after_pass_of_same_head(self):
        self.run_cycle([pr(9)], klasa="B")
        self.assertEqual(self.started, [("pr-review", "--pr", "9")])
        ok = {"workflow": "pr-review", "pr": 9, "status": "done", "end": "ok",
              "task": "PR: #9 x\nHead: %s\n" % SHA}
        self.run_cycle([pr(9)], runs=[dict(ok, end="failed", status="failed")], klasa="B")
        self.assertEqual(len(self.started), 1, "no second review after a failed first")
        self.run_cycle([pr(9)], runs=[ok], klasa="A")
        self.assertEqual(len(self.started), 1, "class A gets no second review")
        self.run_cycle([pr(9)], runs=[ok], klasa="B")
        self.assertEqual(self.started[-1], ("pr-review-b", "--pr", "9"))
        self.run_cycle([pr(9)], runs=[ok], klasa="B")
        self.assertEqual(len(self.started), 2)


    def test_registry_run_of_head_blocks_first_review_with_empty_ledger(self):
        manual = {"workflow": "pr-review", "pr": 20, "status": "running",
                  "task": "Head: %s\n" % SHA}
        self.run_cycle([pr(20)], runs=[manual])
        self.assertEqual(self.started, [])

    def test_registry_ok_review_leads_to_second_review_with_empty_ledger(self):
        ok = {"workflow": "pr-review", "pr": 21, "status": "done", "end": "ok",
              "task": "Head: %s\n" % SHA}
        self.run_cycle([pr(21)], runs=[ok], klasa="B")
        self.assertEqual(self.started, [("pr-review-b", "--pr", "21")])

    def test_registry_second_review_of_head_blocks_it(self):
        ok = {"workflow": "pr-review", "pr": 22, "status": "done", "end": "ok",
              "task": "Head: %s\n" % SHA}
        b = dict(ok, workflow="pr-review-b", status="running", end=None)
        self.run_cycle([pr(22)], runs=[ok, b], klasa="B")
        self.assertEqual(self.started, [])


class AgentEval(Base):
    def test_once_per_iso_week(self):
        mon = dt.datetime(2026, 11, 30, 3, 30, tzinfo=dt.timezone.utc)
        src = {"start": self.fake_start(), "runs": lambda: []}
        wz.cykl("agent-eval", cfg=CFG, now=mon, sources=src)
        wz.cykl("agent-eval", cfg=CFG, now=mon + dt.timedelta(days=2), sources=src)
        self.assertEqual(len(self.started), 1)
        self.assertEqual(self.started[0][:2], ("agent-eval", "--task"))
        wz.cykl("agent-eval", cfg=CFG, now=mon + dt.timedelta(days=7), sources=src)
        self.assertEqual(len(self.started), 2)

    def test_registry_run_of_the_week_blocks_it(self):
        mon = dt.datetime(2026, 11, 30, 3, 30, tzinfo=dt.timezone.utc)
        run = {"workflow": "agent-eval", "task": "Cotygodniowy agent-eval 2026-W49 (…)"}
        wz.cykl("agent-eval", cfg=CFG, now=mon, sources={"start": self.fake_start(),
                                                       "runs": lambda: [run]})
        self.assertEqual(self.started, [])


class Delegated(Base):
    """higiena and linear-triaz hand the cycle to their own script (HOM-677)."""

    def test_linear_triaz_runs_triaz_cykl(self):
        calls, envs = [], []

        def sh(cmd, cwd=None, env=None, timeout=None):
            calls.append((cmd, cwd, timeout))
            envs.append(env)
            return 0, "Run abc started: 2 to judge, 1 certain.\n"

        for proba in (False, True):
            lines = wz.delegate("linear-triaz", proba, sh=sh)
            self.assertEqual(lines, ["linear-triaz: rc 0", "Run abc started: 2 to judge, 1 certain."])
        self.assertEqual([c[0][1:] for c in calls],
                         [[os.path.join(ROOT, ".ai", "platform", "engine", "triaz", "kod", "triaz"), "cykl"],
                          [os.path.join(ROOT, ".ai", "platform", "engine", "triaz", "kod", "triaz"), "cykl", "--proba"]])
        self.assertTrue(all(cwd == ROOT and timeout < 600 for _, cwd, timeout in calls))
        self.assertTrue(os.path.isfile(calls[0][0][1]))

    def test_delegate_sets_orca_bin_without_it_on_path(self):
        """The precheck PATH lacks the orca CLI; triaz's `przebieg start` needs ORCA_BIN."""
        envs = []
        old = {k: os.environ.get(k) for k in ("ORCA_BIN", "PATH", "ORCA_TERMINAL_HANDLE")}
        try:
            os.environ.pop("ORCA_BIN", None)
            os.environ["PATH"] = "/usr/bin:/bin"
            os.environ["ORCA_TERMINAL_HANDLE"] = "t1"
            wz.delegate("linear-triaz", False,
                        sh=lambda cmd, cwd=None, env=None, timeout=None: envs.append(env) or (0, ""))
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertEqual(envs[0]["ORCA_BIN"], os.path.expanduser("~/.orca/cli/bin/orca"))
        self.assertNotIn("ORCA_TERMINAL_HANDLE", envs[0])

    def test_hom1525_a1_starts_get_npm_global_bin_on_path(self):
        """Given orcad's PATH without ~/.npm-global/bin (claude), when the cycle starts a run or
        delegates, then the child PATH has it first, once (HOM-1525)."""
        envs = []
        sh = lambda cmd, cwd=None, env=None, timeout=None: envs.append(env) or (0, "")  # noqa: E731
        npm = os.path.expanduser("~/.npm-global/bin")
        old_path, old_sh = os.environ["PATH"], wz.silnik.sh
        try:
            for path in ("/usr/bin:/bin", npm + ":/usr/bin"):
                os.environ["PATH"] = path
                wz.silnik.sh = sh
                wz.start("agent-eval")
                wz.delegate("linear-triaz", False, sh=sh)
        finally:
            os.environ["PATH"], wz.silnik.sh = old_path, old_sh
        self.assertEqual([e["PATH"] for e in envs],
                         [npm + ":/usr/bin:/bin"] * 2 + [npm + ":/usr/bin"] * 2)

    def test_cykl_delegates_without_ledger_or_starts(self):
        seen = []
        src = {"linear-triaz": lambda proba: seen.append(proba) or ["linear-triaz: rc 0"],
               "start": self.fake_start(), "runs": lambda: self.fail("registry read")}
        self.assertEqual(wz.cykl("linear-triaz", cfg=CFG, sources=src), ["linear-triaz: rc 0"])
        wz.cykl("linear-triaz", proba=True, cfg=CFG, sources=src)
        self.assertEqual(seen, [False, True])
        self.assertEqual(self.started, [])
        self.assertFalse([f for f in os.listdir(self.tmp.name) if not f.endswith(".lock")])

    def test_second_cycle_while_one_runs_does_nothing(self):
        held = wz.Ledger("linear-triaz")
        self.assertTrue(held.acquire())
        try:
            src = {"linear-triaz": lambda proba: self.fail("ran while locked")}
            self.assertEqual(wz.cykl("linear-triaz", cfg=CFG, sources=src),
                             ["linear-triaz: another cycle is running"])
        finally:
            held.release()

    def test_every_delegated_script_exists(self):
        for parts in wz.DELEGOWANE.values():
            self.assertTrue(os.path.isfile(os.path.join(ROOT, *parts)), parts)


class Main(Base):
    def test_precheck_always_exits_1(self):
        env = dict(os.environ, ORCA_WYZWALACZ_BEZ_SYNC="1", ORCA_BIN="/bin/false", GH_BIN="/bin/false")
        p = subprocess.run([sys.executable, os.path.join(HERE, "wyzwalacz"), "cykl", "pr-review"],
                           capture_output=True, text=True, env=env, cwd=ROOT)
        self.assertEqual(p.returncode, 1)
        self.assertIn("pr-review: ERROR", p.stdout)

    def test_repo_config_is_valid(self):
        cfg = wz.load_config()
        self.assertIn("od", cfg["linear-agent"])
        acfg, entries = au.load()
        kinds = {e["rodzaj"] for e in entries}
        self.assertEqual(kinds, set(wz.RODZAJE))
        self.assertEqual(set(au.RODZAJE), set(wz.RODZAJE))
        # HOM-1040: only agent-eval is on; linear-agent stays off by the owner's decision (HOM-662).
        self.assertEqual([e["nazwa"] for e in entries if e["wlaczona"]], ["homelab/agent-eval", "homelab/linear-triaz"])


FAKE_ORCA = r'''#!/usr/bin/env python3
import json, os, sys
path = os.environ["FAKE_ORCA_STATE"]
st = json.load(open(path))
a = [x for x in sys.argv[1:] if x != "--json"]
st["calls"].append(a)
def opt(name, default=None):
    for i, x in enumerate(a):
        if x == name:
            return a[i + 1]
        if x.startswith(name + "="):
            return x.split("=", 1)[1]
    return default
def fill(obj):
    for k, f in (("name", "--name"), ("rrule", "--trigger"), ("prompt", "--prompt"),
                 ("timezone", "--timezone"), ("extraAgentArgs", "--extra-agent-args")):
        if opt(f) is not None:
            obj[k] = opt(f)
    if opt("--precheck") is not None:
        obj["precheck"] = {"command": opt("--precheck"),
                           "timeoutSeconds": int(opt("--precheck-timeout", 60))}
    if opt("--missed-run-grace-minutes"):
        obj["missedRunGraceMinutes"] = int(opt("--missed-run-grace-minutes"))
    if "--enabled" in a: obj["enabled"] = True
    if "--disabled" in a: obj["enabled"] = False
    if opt("--workspace"):
        path_ = opt("--workspace")[len("path:"):]
        repo_id = [r["id"] for r in st["repos"] if r["path"] == path_][0]
        obj["workspaceId"] = repo_id + "::" + path_
def done(obj):
    json.dump(st, open(path, "w")); print(json.dumps({"ok": True, "result": obj})); sys.exit(0)
if a[:2] == ["repo", "list"]:
    done({"repos": st["repos"]})
if a[:2] == ["automations", "list"]:
    done({"automations": st["automations"]})
if a[:2] == ["automations", "create"]:
    obj = {"id": "id-%d" % len(st["calls"])}; fill(obj); st["automations"].append(obj)
    done({"automation": obj})
if a[:2] == ["automations", "edit"]:
    obj = [x for x in st["automations"] if x["id"] == a[2]][0]; fill(obj); done({"automation": obj})
if a[:2] == ["automations", "remove"]:
    st["automations"] = [x for x in st["automations"] if x["id"] != a[2]]; done({"removed": True})
print("bad call"); sys.exit(2)
'''


class Apply(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = os.path.join(self.tmp.name, "orca")
        with open(self.bin, "w") as f:
            f.write(FAKE_ORCA)
        os.chmod(self.bin, 0o755)
        self.state = os.path.join(self.tmp.name, "state.json")
        self.write({"automations": [{"id": "x1", "name": "Daily review", "rrule": "0 9 * * *"},
                                    {"id": "x2", "name": "homelab/stara", "rrule": "* * * * *"}],
                    "repos": [{"id": "repo", "path": au.load()[0]["repo"]}], "calls": []})
        # bot homes in a temp dir: apply also syncs the bots (HOM-678), never the live ones
        self.bots = os.path.join(self.tmp.name, "bots")
        for bot in os.listdir(os.path.join(ROOT, ".ai", "orca", "boty")):
            os.makedirs(os.path.join(self.bots, bot))
        os.environ.update(ORCA_BIN=self.bin, FAKE_ORCA_STATE=self.state, ORCA_BOTS_DIR=self.bots,
                          ORCA_BOT_BACKUPS=os.path.join(self.tmp.name, "backups"))
        os.environ.pop("ORCA_ENVIRONMENT", None)

    def tearDown(self):
        for k in ("ORCA_BIN", "FAKE_ORCA_STATE", "ORCA_BOTS_DIR", "ORCA_BOT_BACKUPS"):
            os.environ.pop(k, None)
        self.tmp.cleanup()

    def write(self, st):
        with open(self.state, "w") as f:
            json.dump(st, f)

    def read(self):
        with open(self.state) as f:
            return json.load(f)

    def test_dry_run_changes_nothing(self):
        self.assertEqual(au.main(["apply", "--dry-run"]), 3)
        st = self.read()
        self.assertEqual(len(st["automations"]), 2)
        self.assertTrue(all(c[1] == "list" for c in st["calls"]))

    def test_precheck_runs_wyzwalacz_of_the_clone(self):
        d = ".ai/platform/engine/orca/kod"
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, d))
            with open(os.path.join(t, d, "wyzwalacz"), "w") as f:
                f.write("import sys; print(sys.argv[0], *sys.argv[1:]); sys.exit(1)\n")
            r = subprocess.run(["sh", "-c", au.PRECHECK % "pr-review"], cwd=t,
                               capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(r.stdout.split(), [d + "/wyzwalacz", "cykl", "pr-review"])

    def test_apply_reconciles_only_managed(self):
        self.assertEqual(au.main(["apply"]), 0)
        names = sorted(a["name"] for a in self.read()["automations"])
        self.assertIn("Daily review", names, "an unmanaged automation is never touched")
        self.assertNotIn("homelab/stara", names, "a managed one the file dropped is removed")
        cfg, entries = au.load()
        for e in entries:
            self.assertIn(e["nazwa"], names)
        a = [x for x in self.read()["automations"] if x["name"] == "homelab/pr-review"][0]
        self.assertEqual(a["precheck"]["command"], au.PRECHECK % "pr-review")
        self.assertFalse(a["enabled"])
        self.assertEqual(a["extraAgentArgs"], "--model haiku")
        # second apply: in sync, no write calls
        before = len(self.read()["calls"])
        self.assertEqual(au.main(["apply", "--dry-run"]), 0)
        self.assertEqual(au.main(["apply"]), 0)
        calls = self.read()["calls"][before:]
        self.assertTrue(all(c[1] == "list" for c in calls))

    def test_drift_is_edited_back(self):
        au.main(["apply"])
        st = self.read()
        for a in st["automations"]:
            if a["name"] == "homelab/higiena":
                a["rrule"], a["enabled"] = "0 1 * * *", True
        self.write(st)
        ops = au.plan([au.desired(au.load()[0], e, "repo") for e in au.load()[1]],
                      [au.actual(a) for a in self.read()["automations"]], "homelab/")
        self.assertEqual([(o, n) for o, n, _ in ops], [("edit", "homelab/higiena")])
        self.assertEqual(set(ops[0][2]["diff"]), {"rrule", "enabled"})
        self.assertEqual(au.main(["apply"]), 0)
        a = [x for x in self.read()["automations"] if x["name"] == "homelab/higiena"][0]
        self.assertEqual((a["rrule"], a["enabled"]), ("20 6 * * *", False))

    def test_missing_project_fails_and_names_repo_add(self):
        # HOM-1175 A1
        import contextlib
        import io
        st = self.read()
        st["repos"] = [{"id": "other", "path": "/elsewhere"}]
        self.write(st)
        path = au.load()[0]["repo"]
        for argv in (["apply"], ["apply", "--dry-run"]):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(au.main(argv), 1, argv)
            self.assertIn("orca repo add --path " + path, err.getvalue())
        self.assertTrue(all(c[1] == "list" for c in self.read()["calls"]), "nothing was changed")

    def test_stale_project_id_is_relinked_and_keeps_state(self):
        # HOM-1175 A2: the project was removed and added again, so it has a new id
        au.main(["apply"])
        path = au.load()[0]["repo"]
        st = self.read()
        st["repos"] = [{"id": "new", "path": path}]
        self.write(st)
        before = {a["name"]: a["enabled"] for a in st["automations"] if "enabled" in a}
        self.assertEqual(set(before.values()), {True, False}, "both states are covered")
        self.assertEqual(au.main(["apply", "--dry-run"]), 3)
        self.assertEqual(au.main(["apply"]), 0)
        after = [a for a in self.read()["automations"] if a["name"] in before]
        self.assertEqual({a["workspaceId"] for a in after}, {"new::" + path})
        self.assertEqual({a["name"]: a["enabled"] for a in after}, before)

    def test_bad_name_is_refused(self):
        bad = os.path.join(self.tmp.name, "a.yaml")
        with open(bad, "w") as f:
            f.write("prefiks: homelab/\nrepo: /r\nautomatyzacje:\n"
                    "  - {nazwa: obca, rodzaj: higiena, harmonogram: '* * * * *', wlaczona: false}\n")
        with self.assertRaises(au.ConfigError):
            au.load(bad)
        with open(bad, "w") as f:
            f.write("prefiks: homelab/\nrepo: /r\nautomatyzacje:\n"
                    "  - {nazwa: homelab/x, rodzaj: 'higiena; rm', harmonogram: '* * * * *', "
                    "wlaczona: false}\n")
        with self.assertRaises(au.ConfigError):
            au.load(bad)


class Boty(unittest.TestCase):
    """HOM-678 A2: apply syncs SOUL.md and skills of .ai/orca/boty/<bot>/ into the bot home
    ~/.orca/bots/<bot>/ (SOUL.md, .claude/skills/), and --dry-run shows the diff."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "boty")
        self.dst = os.path.join(self.tmp.name, "bots")
        self.put(self.src, "homelab/SOUL.md", "# homelab\n\nNew soul line.\n")
        self.put(self.src, "homelab/skills/status/SKILL.md", "---\nname: status\n---\nbody\n")
        self.put(self.src, "homelab/skills/status/references/r.md", "ref\n")
        self.put(self.src, "homelab/skills/status/evals/evals.json", "{}\n")
        self.put(self.dst, "homelab/SOUL.md", "# homelab\n\nOld soul line the bot wrote.\n")
        for f in ("AGENTS.md", "CLAUDE.md", "bot.json", "MEMORY.md", "memory/x.md"):
            self.put(self.dst, "homelab/" + f, "orca owns this\n")
        self.put(self.dst, "homelab/.claude/skills/stary/SKILL.md", "old skill\n")
        self.old = au.BOTY
        au.BOTY = self.src
        self.backups = os.path.join(self.tmp.name, "backups")
        os.environ["ORCA_BOTS_DIR"] = self.dst
        os.environ["ORCA_BOT_BACKUPS"] = self.backups

    def tearDown(self):
        au.BOTY = self.old
        os.environ.pop("ORCA_BOTS_DIR", None)
        os.environ.pop("ORCA_BOT_BACKUPS", None)
        self.tmp.cleanup()

    def backed_up(self, rel):
        """Contents of every backup copy of rel (path in the bot home)."""
        out = []
        for d, _, files in os.walk(self.backups):
            for f in files:
                path = os.path.join(d, f)
                if path.replace(os.sep, "/").endswith("/" + rel):
                    with open(path, encoding="utf-8") as fh:
                        out.append(fh.read())
        return out

    def test_repo_without_soul_never_removes_the_host_soul(self):
        # review 4be22720 B2: a bot folder with only skills/ must not delete the live SOUL.md
        os.remove(os.path.join(self.src, "homelab", "SOUL.md"))
        rc, out = self.run_bots(dry_run=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.get("homelab/SOUL.md"), "# homelab\n\nOld soul line the bot wrote.\n")
        self.assertNotIn("SOUL.md", out)

    def test_update_and_remove_keep_a_backup_first(self):
        # review 4be22720 B2/B4: every overwritten or removed file is copied before it changes
        rc, out = self.run_bots(dry_run=False)
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.backed_up("homelab/SOUL.md"),
                         ["# homelab\n\nOld soul line the bot wrote.\n"])
        self.assertEqual(self.backed_up("homelab/.claude/skills/stary/SKILL.md"), ["old skill\n"])
        self.assertIn(self.backups, out, "apply names the backup folder")
        stamps = os.listdir(self.backups)
        self.put(self.dst, "homelab/SOUL.md", "edited again\n")
        rc, out = self.run_bots(dry_run=True)
        self.assertEqual(rc, 3, out)
        self.assertEqual(os.listdir(self.backups), stamps, "a dry run writes no backup")

    def put(self, root, rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def get(self, rel):
        path = os.path.join(self.dst, rel)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as f:
            return f.read()

    def run_bots(self, dry_run):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = au.sync_bots(dry_run)
        return rc, out.getvalue()

    def test_dry_run_shows_soul_diff_and_skill_changes_and_writes_nothing(self):
        rc, out = self.run_bots(dry_run=True)
        self.assertEqual(rc, 3)
        self.assertIn("-Old soul line the bot wrote.", out)
        self.assertIn("+New soul line.", out)
        self.assertIn("homelab/.claude/skills/status/SKILL.md", out)
        self.assertIn("homelab/.claude/skills/stary/SKILL.md", out)
        self.assertNotIn("evals", out)
        self.assertEqual(self.get("homelab/SOUL.md"), "# homelab\n\nOld soul line the bot wrote.\n")
        self.assertIsNone(self.get("homelab/.claude/skills/status/SKILL.md"))

    def test_apply_syncs_soul_and_skills_and_keeps_orca_files(self):
        rc, _ = self.run_bots(dry_run=False)
        self.assertEqual(rc, 0)
        self.assertEqual(self.get("homelab/SOUL.md"), "# homelab\n\nNew soul line.\n")
        self.assertEqual(self.get("homelab/.claude/skills/status/references/r.md"), "ref\n")
        self.assertIsNone(self.get("homelab/.claude/skills/status/evals/evals.json"),
                          "evals stay in the repo")
        self.assertFalse(os.path.exists(os.path.join(self.dst, "homelab/.claude/skills/stary")),
                         "a skill the repo dropped is removed")
        for f in ("AGENTS.md", "CLAUDE.md", "bot.json", "MEMORY.md", "memory/x.md"):
            self.assertEqual(self.get("homelab/" + f), "orca owns this\n", f)
        rc, out = self.run_bots(dry_run=True)
        self.assertEqual(rc, 0, out)

    def test_missing_bot_home_fails_and_creates_nothing(self):
        self.put(self.src, "diagnosta/SOUL.md", "# diagnosta\n")
        rc, out = self.run_bots(dry_run=False)
        self.assertEqual(rc, 1)
        self.assertIn("diagnosta", out)
        self.assertFalse(os.path.exists(os.path.join(self.dst, "diagnosta")))
        self.assertEqual(self.get("homelab/SOUL.md"), "# homelab\n\nNew soul line.\n",
                         "a present bot is still synced")


class CiState(unittest.TestCase):
    """HOM-1291: only the pr-checks.yml runs of the head count, not the rollup; the same rule
    as Engine.pr_head_state in silnik.py (HOM-1273)."""
    def run_(self, i, status, conclusion=None, path=".github/workflows/pr-checks.yml"):
        return {"id": i, "path": path, "status": status, "conclusion": conclusion}

    def state(self, runs, edited=()):
        return wz.ci_state(runs, lambda r: r["id"] not in edited)

    def test_green_ci_is_success_even_with_other_workflows_pending(self):
        runs = [self.run_(1, "completed", "success"), self.run_(2, "in_progress", None, "x.yml")]
        self.assertEqual(self.state(runs), "SUCCESS")

    def test_cancelled_full_run_plus_green_edited_run_is_red(self):
        runs = [self.run_(1, "completed", "cancelled"), self.run_(2, "completed", "success")]
        self.assertEqual(self.state(runs, edited=(2,)), "FAILURE")
        self.assertEqual(self.state([self.run_(2, "completed", "success")], edited=(2,)),
                         "PENDING", "a green edited run alone is never green")

    def test_late_cancel_is_ignored_when_a_full_success_exists(self):
        for runs in ([self.run_(1, "completed", "cancelled"), self.run_(2, "completed", "success")],
                     [self.run_(1, "completed", "success"), self.run_(2, "completed", "cancelled")]):
            self.assertEqual(self.state(runs), "SUCCESS")

    def test_in_flight_is_pending_and_failure_is_red(self):
        self.assertEqual(self.state([self.run_(1, "completed", "success"),
                                     self.run_(2, "in_progress")]), "PENDING")
        self.assertEqual(self.state([self.run_(1, "queued")]), "PENDING")
        for c in wz.RED:
            self.assertEqual(self.state([self.run_(1, "completed", "success"),
                                         self.run_(2, "completed", c)]), "FAILURE")

    def test_cancelled_alone_is_red_and_skipped_neutral_are_ignored(self):
        self.assertEqual(self.state([self.run_(1, "completed", "cancelled")]), "FAILURE")
        self.assertEqual(self.state([self.run_(1, "completed", "success"),
                                     self.run_(2, "completed", "skipped")]), "SUCCESS")
        self.assertEqual(self.state([self.run_(1, "completed", "skipped"),
                                     self.run_(2, "completed", "neutral")]), "PENDING")
        self.assertIsNone(self.state([self.run_(1, "completed", "success", "x.yml")]))


if __name__ == "__main__":
    unittest.main()
