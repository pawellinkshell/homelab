#!/usr/bin/env python3
"""Tests for .ai/platform/services/smoke/kod/renowacja.py (HOM-213). Run: python3 .ai/platform/services/smoke/kod/test_renowacja.py"""
import base64
import datetime as dt
import glob
import io
import json
import subprocess
import os
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import renowacja as r  # noqa: E402
import smoke  # noqa: E402
from stosy import KORZENIE  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5, ".ai/platform/engine/merge-guard/kod"))
from merge_guard import wdrozenie  # noqa: E402  (pure; reads renowacja's comments)

DAY = dt.datetime(2026, 11, 14, 10, 5)


def setUpModule():
    """No test reaches live Linear or pve-op: a missed mock once took the owner label off a real ask."""
    for p in (mock.patch.object(r.urllib.request, "urlopen", side_effect=OSError("network blocked in tests")),
              mock.patch.object(r, "drift_states", side_effect=r.Fail("pve-op blocked in tests"))):
        p.start()
        unittest.addModuleCleanup(p.stop)


class NoLiveCalls(unittest.TestCase):
    def test_unmocked_linear_and_drift_fail(self):
        with tempfile.NamedTemporaryFile("w") as f, mock.patch.object(r, "LINEAR_TOKEN", f.name), \
                self.assertRaisesRegex(OSError, "blocked in tests"):
            r.linear("query { viewer { id } }")
        with self.assertRaises(r.Fail):
            r.drift_states()


class AppToken(unittest.TestCase):
    """HOM-623 A1, A2: Bearer and the role signature only with the OAuth app token."""

    def sent(self, token):
        reqs = []

        def urlopen(req, timeout):
            reqs.append(req)
            return io.BytesIO(b'{"data": {"commentCreate": {"success": true}}}')
        with tempfile.NamedTemporaryFile("w") as f, mock.patch.object(r, "LINEAR_TOKEN", f.name), \
                mock.patch.object(r.urllib.request, "urlopen", urlopen):
            f.write(token)
            f.flush()
            r.linear_comment("id", "b")
        return reqs[0].get_header("Authorization"), json.loads(reqs[0].data)["variables"]["i"]

    def test_header_and_signature(self):
        self.assertEqual(self.sent("lin_api_x"), ("lin_api_x", {"issueId": "id", "body": "b"}))
        self.assertEqual(self.sent("lin_oauth_y"), (
            "Bearer lin_oauth_y", {"issueId": "id", "body": "b", "createAsUser": "Renowacja"}))


def commit(sha, msg, bot=True):
    who = r.BOT if bot else "pawellinkshell"
    return {"sha": sha, "author": {"login": who}, "commit": {"message": msg, "author": {"name": who}}}


def tree(paths, truncated=False):
    return {"truncated": truncated, "tree": [{"path": p, "type": "blob"} for p in paths]}


class FakeGH:
    """main history (newest first) + files per commit; records POSTs."""

    def __init__(self, history, files):
        self.history, self.files, self.posts = history, files, []
        self.tree = tree([f"deploy/{s}/x" for s in r.SCALENIA | r.KOMPONENTY | set(r.RECZNE)]
                         + [f for fs in files.values() for f in fs])

    def __call__(self, path, method="GET", fields=None):
        if method != "GET":
            self.posts.append((method, path, fields))
            return {"html_url": "https://github.com/x/pull/999"}
        if path.startswith(f"repos/{r.REPO}/pulls?"):
            return getattr(self, "pulls", [])
        if path.startswith(f"repos/{r.REPO}/commits?"):
            return self.history
        if path.startswith(f"repos/{r.REPO}/commits/"):
            sha = path.rsplit("/", 1)[1]
            return {"files": [{"filename": f} for f in self.files[sha]],
                    "parents": [{"sha": "parent"}]}
        if path.startswith(f"repos/{r.REPO}/contents/"):
            return {"sha": "blob", "content": "eA=="}
        if path.startswith(f"repos/{r.REPO}/git/trees/"):
            if isinstance(self.tree, Exception):
                raise self.tree
            return self.tree
        raise AssertionError(path)

    def comments(self):
        return [(p.split("/")[-2], f["body"]) for m, p, f in self.posts if p.endswith("/comments")]


class Pass(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(r, "STATE_DIR", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)

    def state(self, **kw):
        s = {"ostatni": "old", "czeka": {}, "wstrzymane": {}}
        s.update(kw)
        r.save(s)

    def go(self, history, files, wdroz=(0, "ok"), now=DAY, linear_open=True, clock=None, drift=None,
           grafana=False, main=None):
        fake = FakeGH(history, files)
        fake.tree = fake.tree if main is None else main
        calls = []
        self.drift_calls = []

        def fake_drift():
            self.drift_calls.append(1)
            if isinstance(drift, Exception):
                raise drift
            return drift if drift is not None else {s: "ok" for s in calls}

        self.wdroz_flags = []

        def fake_wdroz(stack, renovate=False):
            self.wdroz_flags.append(renovate)
            calls.append(stack)
            return wdroz
        with mock.patch.object(r, "gh", side_effect=fake), \
                mock.patch.object(r, "clock", side_effect=clock or (lambda: now)), \
                mock.patch.object(r, "wdroz", side_effect=fake_wdroz), \
                mock.patch.object(r, "grafana_bez_zmian", return_value=grafana), \
                mock.patch.object(r, "zamknij_prosby") as self.closed, \
                mock.patch.object(r, "prosby_jev") as self.jev_asks, \
                mock.patch.object(r, "linear_issue", return_value=("HOM-900", "https://l/HOM-900")) as li, \
                mock.patch.object(r, "linear_open", return_value=linear_open), \
                mock.patch.object(r, "drift_states", side_effect=fake_drift), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rc = r.one_pass(now)
        self.linear = li
        return rc, calls, fake, r.load()

    def test_backup_window_does_nothing(self):
        self.state()
        for t in (dt.datetime(2026, 11, 14, 1, 30), dt.datetime(2026, 11, 14, 4, 59)):
            rc, calls, fake, st = self.go([commit("a", "x (#1)")], {"a": []}, now=t)
            self.assertEqual((rc, calls, fake.posts, st["ostatni"]), (0, [], [], "old"))

    def test_first_pass_only_records_head(self):
        rc, calls, fake, st = self.go([commit("h", "x")], {})
        self.assertEqual((calls, st["ostatni"]), ([], "h"))
        self.closed.assert_called_once_with(False)  # HOM-1613 A3: every pass outside the window
        self.jev_asks.assert_called_once()  # HOM-2199: also when jev_pass fails

    def test_renovate_merge_deploys_once_per_stack_and_comments(self):
        self.state()
        hist = [commit("c3", "Aktualizacje: b (#12)"), commit("c2", "zwykły (#11)", bot=False),
                commit("c1", "Aktualizacje: a (#10)"), commit("old", "")]
        files = {"c1": ["deploy/homepage/docker-compose.yml"],
                 "c3": ["deploy/homepage/docker-compose.yml"], "c2": ["docs/x.md"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual(calls, ["homepage"])
        self.assertEqual([n for n, _ in fake.comments()], ["10", "12"])
        self.assertTrue(all(b.startswith("✅") for _, b in fake.comments()))
        self.assertEqual((st["ostatni"], st["czeka"]), ("c3", {}))

    def test_db_migration_stack_is_not_deployed_and_asks_owner(self):
        """HOM-1192 A2: a Renovate update of Immich, Pocket ID or Langfuse waits for the owner."""
        self.state()
        hist = [commit("c3", "z (#22)"), commit("c2", "y (#21)"), commit("c1", "x (#20)"),
                commit("old", "")]
        files = {"c1": ["deploy/immich/docker-compose.yml"],
                 "c2": ["deploy/langfuse/docker-compose.yml"],
                 "c3": ["deploy/pocket-id/docker-compose.yml"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual((calls, st["czeka"]), ([], {}))
        self.assertEqual(self.linear.call_count, 3)
        for args, kw in self.linear.call_args_list:
            self.assertIn("czeka-na-właściciela", kw["labels"])
            self.assertNotIn("Bug", kw["labels"])
            self.assertTrue(args[2].startswith("**Dla właściciela**"), args[2])
            for part in ("**Co:**", "**Po co:**", "**Kroki:**", "**Jak sprawdzić:**",
                         "**Co agent zrobi potem:**"):
                self.assertIn(part, args[2])
            self.assertTrue(kw["key"].startswith("renowacja-reczne:"), kw["key"])
        bodies = dict(fake.comments())
        self.assertIn("app-rollback nie cofa bazy", bodies["20"])     # HOM-420: the reason
        self.assertIn("ClickHouse", bodies["21"])
        for n in ("20", "21", "22"):
            self.assertIn("Zadanie: https://l/HOM-900", bodies[n])
            self.assertEqual(wdrozenie.verdict(bodies[n])[1]["deploy"], "manual")
            self.assertEqual(wdrozenie.verdict(bodies[n])[1]["issue"], "https://l/HOM-900")
        self.assertEqual(self.labels(fake), [])                       # `do-wdrożenia` stays

    def test_owner_ask_linear_down_retries_then_comments(self):
        """HOM-1192 A2: Linear down keeps the stack pending, at most MAX_TRIES passes."""
        self.state()
        hist = [commit("c1", "x (#23)"), commit("old", "")]
        fake = FakeGH(hist, {"c1": ["deploy/immich/docker-compose.yml"]})
        for i in range(1, r.MAX_TRIES + 1):
            with mock.patch.object(r, "gh", side_effect=fake), \
                    mock.patch.object(r, "clock", return_value=DAY), \
                    mock.patch.object(r, "wdroz", side_effect=AssertionError("no deploy")), \
                    mock.patch.object(r, "linear_issue", side_effect=r.Fail("Linear: boom")), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(r.main([]), 0)
            st = r.load()
            if i < r.MAX_TRIES:
                self.assertEqual((fake.comments(), st["czeka"]["immich"]["proby"]), ([], i))
        self.assertEqual(st["czeka"], {})
        body = dict(fake.comments())["23"]
        self.assertIn("bez automatycznego wdrożenia", body)
        self.assertIn("nie powstało", body)

    def test_renovate_deploys_compose_only_of_auto_stacks(self):
        """HOM-1192 (narrow): Renovate deploys AUTO stacks, compose file only;
        Dockerfile/requirements, beets and tailnet only get a comment."""
        self.state()
        hist = [commit("c3", "z (#26)"), commit("c2", "y (#25)"), commit("c1", "x (#24)"),
                commit("old", "")]
        files = {"c1": ["deploy/jellyfin/Dockerfile", "deploy/jellyfin/docker-compose.yml"],
                 "c2": ["deploy/beets/essentia/requirements.txt", "deploy/tailnet/docker-compose.yml"],
                 "c3": ["deploy/vaultwarden/docker-compose.yml"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual(calls, [])
        self.assertIn("docker-compose.yml", dict(fake.comments())["24"])
        # a smoke ❌ rolls back and labels `wycofane`, as for every automatic stack
        self.state()
        rc, calls, fake, st = self.go([commit("c1", "x (#24)"), commit("old", "")],
                                      {"c1": ["deploy/jellyfin/docker-compose.yml"]},
                                      wdroz=(1, "smoke ❌ → wycofuję"))
        self.assertIn(("POST", "24/labels", {"labels[]": "wycofane"}), self.labels(fake))
        self.assertEqual(st["wstrzymane"], {"jellyfin": "HOM-900"})

    def test_legacy_queue_entry_keeps_renovate_provenance(self):
        """HOM-1192: an entry queued without flags is Renovate's; an agent merge joining it keeps that."""
        pending = {"immich": {"prs": [1], "commits": ["old"], "files": ["deploy/immich/docker-compose.yml"]}}
        with mock.patch.object(r, "gh", side_effect=lambda path: {"sha": path.rsplit("/", 1)[1],
                                                                 "files": [{"filename": "deploy/immich/README.md"}],
                                                                 "commit": {"message": "x (#1)"}}), \
                mock.patch.object(r, "pr_number", return_value=2), \
                mock.patch.object(r, "is_renovate", side_effect=lambda c: c["sha"] == "old"):
            r.collect([{"sha": "new", "commit": {"message": "x (#2)"}}], pending)
        self.assertEqual(r.tryb("immich", pending["immich"])[0], "wlasciciel")
        self.assertIn("library.db", r.BACKUP["beets"])

    def test_legacy_inne_entry_provenance_from_commit_shas(self):
        """HOM-1192 B4/B5: a queue entry saved before the flags is classified from its commits, not guessed."""
        def legacy():
            return {"smoke": {"prs": [3, 5], "commits": ["a", "b"], "files": ["deploy/smoke/x.py"], "inne": True}}

        def commit(sha):
            return {"commit": {"message": "x (#%d)" % {"a": 3, "b": 5}[sha]}, "files": []}
        with mock.patch.object(r, "gh", side_effect=lambda path: commit(path.rsplit("/", 1)[1])):
            with mock.patch.object(r, "is_renovate", return_value=False):  # the agent's own merges only
                p = r.collect([], legacy())
            self.assertEqual(r.tryb("smoke", p["smoke"]), ("wdroz", None))
            with mock.patch.object(r, "is_renovate", side_effect=lambda c: "#5" in c["commit"]["message"]):
                p = r.collect([], legacy())
        self.assertEqual(r.tryb("smoke", p["smoke"])[0], "komentarz")  # Renovate's part is in it
        self.assertEqual(p["smoke"]["rprs"], [5])
        for err in (r.Fail("down"), subprocess.TimeoutExpired("gh", 120), OSError("gh")):
            with mock.patch.object(r, "gh", side_effect=err):  # unknown stays conservative, the pass goes on
                self.assertNotIn("renovate", r.collect([], legacy())["smoke"])  # unresolved, retried next pass

    def test_unresolved_provenance_stays_queued(self):
        """HOM-1192 B4 (round 7): while the SHA lookup fails, a queued entry is neither commented away
        nor deployed, and a new commit does not guess its flags."""
        entry = {"prs": [3], "commits": ["a"], "files": ["deploy/smoke/x.py"], "inne": True}
        self.state(czeka={"smoke": dict(entry)})
        with mock.patch.object(r, "provenance"):  # lookup keeps failing
            rc, calls, fake, st = self.go([commit("old", "")], {})
            self.assertEqual(calls, [])
            self.assertEqual(fake.comments(), [])
            self.assertIn("smoke", st["czeka"])
            fake = FakeGH([], {"n": ["deploy/smoke/y.py"]})
            with mock.patch.object(r, "gh", side_effect=fake):
                p = r.collect([commit("n", "y (#4)", bot=False)], {"smoke": dict(entry)})
        self.assertNotIn("renovate", p["smoke"])
        self.assertEqual(p["smoke"]["commits"], ["a", "n"])

    def test_provenance_lookup_gives_up_after_max_tries(self):
        """HOM-1192 V10 (round 8): the unresolved-provenance retry is counted; after MAX_TRIES the entry
        counts Renovate in (the conservative branch) instead of waiting forever."""
        entry = {"prs": [3], "commits": ["a"], "files": ["deploy/smoke/x.py"], "inne": True}
        self.state(czeka={"smoke": dict(entry)})
        with mock.patch.object(r, "provenance"):
            for i in range(1, r.MAX_TRIES):
                rc, calls, fake, st = self.go([commit("old", "")], {})
                self.assertEqual((calls, fake.comments(), st["czeka"]["smoke"]["proby"]), ([], [], i))
            rc, calls, fake, st = self.go([commit("old", "")], {})
        self.assertEqual(calls, [])
        self.assertEqual(len(fake.comments()), 1)  # a Renovate part in a component batch: comment path
        self.assertNotIn("smoke", st["czeka"])

    def test_pve_op_precondition_exit_stays_in_the_retry_queue(self):
        """HOM-1192 B1 (round 9): pve-op deploy exits 4 on a failed precondition: not manual files."""
        self.state()
        hist = [commit("c1", "x (#22)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/homepage/docker-compose.yml"]},
                                      wdroz=(4, "pve-op: precondition failed"))
        self.assertEqual(fake.comments(), [])
        self.assertEqual(st["czeka"]["homepage"]["proby"], 1)

    def test_manual_files_exit_is_a_comment_not_a_retry(self):
        """HOM-1192 B5 (round 8): wdroz.py exit 4 = files besides docker-compose.yml wait: PR comment, no retry, no issue."""
        self.state()
        hist = [commit("c1", "x (#22)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/homepage/docker-compose.yml"]},
                                      wdroz=(r.MANUAL_FILES, "ręczne pliki: Dockerfile"))
        self.assertEqual((calls, self.wdroz_flags), (["homepage"], [True]))  # Renovate-only run
        self.assertEqual(len(fake.comments()), 1)
        self.assertNotIn("homepage", st["czeka"])
        self.linear.assert_not_called()

    MIXED_HIST = [commit("c2", "Aktualizacje: x (#31)"), commit("c1", "agent (#30)", bot=False),
                  commit("old", "")]

    def test_mixed_batch_comment_path_opens_agent_issue(self):
        """HOM-1256 A1: a mixed batch (agent merge + Renovate with files besides docker-compose.yml)
        is not deployed: besides the PR comment, an agent issue (MAX_TRIES call) says so."""
        self.state()
        rc, calls, fake, st = self.go(self.MIXED_HIST, {"c1": ["deploy/homepage/docker-compose.yml"],
                                                        "c2": ["deploy/homepage/Dockerfile"]})
        self.assertEqual(calls, [])
        self.assertEqual(self.linear.call_count, 1)
        self.assertEqual(self.linear.call_args.kwargs["labels"], r.AGENT_LABELS)
        self.assertTrue(self.linear.call_args.kwargs["key"].startswith("renowacja-partia:homepage:"))
        self.assertEqual([n for n, _ in fake.comments()], ["30", "31"])
        self.assertTrue(all("https://l/HOM-900" in b for _, b in fake.comments()))
        self.assertNotIn("homepage", st["czeka"])

    def test_mixed_batch_manual_files_exit_opens_agent_issue(self):
        """HOM-1256 A1: wdroz.py exit 6 in a mixed batch: PR comment and an agent issue."""
        self.state()
        rc, calls, fake, st = self.go(self.MIXED_HIST, {"c1": ["deploy/homepage/docker-compose.yml"],
                                                        "c2": ["deploy/homepage/docker-compose.yml"]},
                                      wdroz=(r.MANUAL_FILES, "ręczne pliki: Dockerfile"))
        self.assertEqual(calls, ["homepage"])
        self.assertEqual(self.linear.call_count, 1)
        self.assertEqual(self.linear.call_args.kwargs["labels"], r.AGENT_LABELS)
        self.assertTrue(all("https://l/HOM-900" in b for _, b in fake.comments()))
        self.assertNotIn("homepage", st["czeka"])

    def test_renovate_only_dockerfile_opens_agent_issue(self):
        """HOM-1524 A1: a Renovate-only batch with a Dockerfile change of an AUTO stack (#1251) is
        not deployed: besides the PR comment, an agent issue says the agent deploys it."""
        self.state()
        rc, calls, fake, st = self.go([commit("c1", "Aktualizacje: claude (#40)"), commit("old", "")],
                                      {"c1": [".ai/modules/poczta/kod/Dockerfile"]})
        self.assertEqual(calls, [])
        self.assertEqual(self.linear.call_count, 1)
        self.assertEqual(self.linear.call_args.kwargs["labels"], r.AGENT_LABELS)
        self.assertTrue(self.linear.call_args.kwargs["key"].startswith("renowacja-partia:poczta:"))
        self.assertNotIn("spoza Renovate", self.linear.call_args.args[1])
        (n, body), = fake.comments()
        self.assertEqual(n, "40")
        self.assertIn("https://l/HOM-900", body)
        self.assertNotIn("spoza Renovate w tej partii", body)
        self.assertNotIn("poczta", st["czeka"])

    def test_mixed_batch_issue_waits_for_linear(self):
        """HOM-1256 A1: Linear down → no PR comment, the batch stays queued; after MAX_TRIES the
        comment goes without the issue and the batch leaves the queue."""
        self.state()
        files = {"c1": ["deploy/homepage/docker-compose.yml"], "c2": ["deploy/homepage/Dockerfile"]}
        with mock.patch.object(r, "agent_issue", side_effect=r.Fail("Linear down")):
            rc, calls, fake, st = self.go(self.MIXED_HIST, files)
            self.assertEqual(fake.comments(), [])
            self.assertEqual(st["czeka"]["homepage"]["proby"], 1)
            for _ in range(2, r.MAX_TRIES + 1):
                rc, calls, fake, st = self.go([commit("c2", ""), commit("old", "")], {})
        self.assertEqual(len(fake.comments()), 2)
        self.assertTrue(all("nie powstało" in b for _, b in fake.comments()))
        self.assertNotIn("homepage", st["czeka"])

    def test_killed_wdroz_holds_the_stack(self):
        """HOM-1241 p.1: wdroz.py killed at WDROZ_TIMEOUT = state unknown: a smoke ❌ (issue, hold),
        never a retry that deploys again; its partial output keeps the rollback marker."""
        err = subprocess.TimeoutExpired("wdroz.py", r.WDROZ_TIMEOUT, output=b"wdroz: x " + r.ROLLED.encode())
        with mock.patch.object(r.subprocess, "run", side_effect=err):
            rc, out = r.wdroz("homepage")
        self.assertEqual(rc, 1)
        self.assertIn(r.ROLLED, out)
        self.assertIn(r.KILLED, out)
        self.assertIsNone(r.rollback_state(out))  # killed mid-rollback: no „wycofany”, no revert PR
        with mock.patch.object(r, "linear_issue", return_value=("HOM-1", "u")) as li,                 mock.patch.object(r, "revert_pr") as rp:
            _, _, revert = r.fail_report("homepage", {"prs": [1], "commits": ["a"]}, out, "h", False)
        rp.assert_not_called()
        self.assertIsNone(revert)
        self.assertIn("stan nieznany", li.call_args[0][1])
        self.assertIn("PR cofającego nie ma: stan po przerwaniu", li.call_args[0][1])

    def test_killed_after_the_dump_gives_no_old_version_advice(self):
        """HOM-2059: killed between the dump and leave(): the database may be migrated."""
        with mock.patch.object(r, "linear_issue") as li, mock.patch.object(r, "revert_pr") as rp:
            for out, held in ((f'wdroz: dump firefly: {{"id": "x"}}\n{r.KILLED}', r.NO_ISSUE),
                              (f"wdroz: x: {r.LEFT} (zrzut x)\nwdroz: decyzja właściciela: HOM-7 u\n{r.KILLED}", "HOM-7")):
                self.assertEqual(r.fail_report("firefly", {"prs": [1], "commits": ["a"]}, out, "h", False)[::2],
                                 (held, None))
        li.assert_not_called()
        rp.assert_not_called()

    def test_silent_ssh_holds_the_stack(self):
        """HOM-1265 A4: wdroz.py exit 1 with the unknown-state marker: issue and hold, no
        „wycofany”, no revert PR, no claim that the smoke ran."""
        out = f"wdroz: app-rollback x: {r.UNKNOWN_STATE}\n{r.ROLLED}"
        self.assertIsNone(r.rollback_state(out))
        with mock.patch.object(r, "linear_issue", return_value=("HOM-1", "u")) as li, \
                mock.patch.object(r, "revert_pr") as rp:
            _, _, revert = r.fail_report("homepage", {"prs": [1], "commits": ["a"]}, out, "h", False)
        rp.assert_not_called()
        self.assertIsNone(revert)
        self.assertIn("stan nieznany", li.call_args[0][1])
        self.assertNotIn("Test działania miał", li.call_args[0][1])
        self.assertIn("stan stosu jest nieznany", li.call_args[0][2])

    def test_owner_ask_links_the_renovate_pr(self):
        """HOM-1192 B5: in a mixed batch the release notes are the Renovate PR's."""
        with mock.patch.object(r, "linear_issue", return_value=("HOM-1", "u")) as li:
            r.owner_ask("immich", {"prs": [3, 5], "rprs": [5], "files": []}, "migracja", False)
        self.assertIn("/pull/5\n", li.call_args[0][2])
        self.assertNotIn("/pull/3\n", li.call_args[0][2])

    def test_stack_outside_apps_says_so(self):
        """HOM-1192 A4: no app-deploy pipeline → no deploy, a reason, no owner issue."""
        self.state()
        hist = [commit("c1", "x (#22)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/nowystos/docker-compose.yml"]})
        self.assertEqual(calls, [])
        self.assertFalse(self.linear.called)
        self.assertIn("brak potoku `app-deploy`", dict(fake.comments())["22"])

    def test_one_list_splits_every_apps_stack(self):
        """HOM-1192 A3: each pve-op `[apps]` stack is either deployed or manual, never both;
        manual = a database migrated on start (or no pipeline)."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5,
                               ".ai", "platform", "services", "pve-op", "kod", "policy.toml"), "rb") as f:
            stacks = set(tomllib.load(f)["apps"]["stacks"])
        self.assertEqual(r.SCALENIA | (set(r.RECZNE) - r.KOMPONENTY), stacks)
        self.assertFalse(set(r.RECZNE) & r.SCALENIA)
        self.assertEqual(set(r.RECZNE) - r.KOMPONENTY,
                         {"immich", "pocket-id", "langfuse", "zdrowie", "beets", "firefly", "paperless", "spliit",
                          "gniazdo-110"})

    def test_ledger_and_documents_updates_only_ask_the_owner(self):
        """HOM-1985 A1: Firefly and Paperless migrate their database on start: never deployed by renowacja."""
        for n, stack, copy in ((81, "firefly", "bazy"), (82, "paperless", "bazy i plików dokumentów"),
                               (83, "spliit", "bazy")):
            with self.subTest(stack):
                self.state()
                hist = [commit("c1", f"Aktualizacje: x (#{n})"), commit("old", "")]
                rc, calls, fake, st = self.go(hist, {"c1": [f".ai/modules/{stack}/kod/docker-compose.yml"]})
                self.assertEqual((calls, st["czeka"]), ([], {}))
                title, _, ask = self.linear.call_args.args
                self.assertEqual(self.linear.call_args.kwargs["labels"], r.OWNER_LABELS)
                self.assertIn(f"(#{n})", title)
                self.assertIn(f"(#{n})", ask)
                self.assertIn(r.RECZNE[stack], ask)
                self.assertIn(f"zrobi kopię {copy},", ask)
                self.assertNotIn("wycofanie przy ❌", ask)   # HOM-1990: no automatic rollback after a migration

    def test_accepted_risk_stacks_stay_automatic(self):
        """HOM-1985 A2 (owner decisions D2, D3 of HOM-1984): regression, these stay `auto`."""
        self.assertLessEqual({"jellyfin", "navidrome", "poczta", "homepage"}, r.AUTO)
        self.assertNotIn("spliit", r.AUTO)   # D3 ended with HOM-1990: manual until a proven restore

    def test_auto_stacks_have_the_jev_rule(self):
        """HOM-1217: a stack renowacja deploys after Renovate has its compose in the automerge
        rule of renovate.json (label `automerge` = Jev reads the release notes first, HOM-302)."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5,
                               "renovate.json"), encoding="utf-8") as f:
            rules = [p for p in json.load(f)["packageRules"] if "automerge" in p.get("addLabels", [])]
        names = {n for p in rules for n in p.get("matchFileNames", [])}
        self.assertIn("wud-krytyczne", r.AUTO)
        for st in r.AUTO:
            self.assertTrue(f".ai/modules/{st}/kod/docker-compose.yml" in names
                            or f".ai/infra/compute/{st}/kod/docker-compose.yml" in names
                            or f"deploy/{st}/docker-compose.yml" in names, st)

    def test_tryb_branches(self):
        """HOM-1192 A3: the one branching of renowacja."""
        bot = {"files": ["deploy/x/docker-compose.yml"], "renovate": True}
        other = {"files": [], "inne": True, "renovate": False}
        self.assertEqual(r.tryb("homepage", bot), ("wdroz", None))
        self.assertEqual(r.tryb("jellyfin", {"files": ["deploy/jellyfin/Dockerfile"], "renovate": True})[0], "komentarz")
        self.assertEqual(r.tryb("beets", bot)[0], "wlasciciel")         # no backup before deploy
        wud = {"files": ["deploy/wud-krytyczne/docker-compose.yml"]}
        self.assertEqual(r.tryb("wud-krytyczne", wud | {"renovate": True}), ("wdroz", None))  # HOM-1217: Jev rule
        self.assertEqual(r.tryb("wud-krytyczne", wud | {"inne": True, "renovate": False}), ("wdroz", None))
        queued = {"files": [".ai/modules/poczta/kod/Dockerfile"]}  # persisted before HOM-1192: no flags at all
        self.assertEqual(r.tryb("poczta", queued)[0], "komentarz")
        # Renovate's part of a mixed batch is not deployed
        self.assertEqual(r.tryb("tailnet", {"files": [], "inne": True, "renovate": True})[0], "komentarz")
        self.assertEqual(r.tryb("smoke", {"files": [], "inne": True, "renovate": True})[0], "komentarz")  # component
        self.assertEqual(r.tryb("smoke", {"files": [], "inne": True, "renovate": False}), ("wdroz", None))
        for st in ("smoke", "poczta", "tailnet"):  # HOM-1192 B5: saved before the flag existed, provenance unknown
            self.assertEqual(r.tryb(st, {"files": [".ai/modules/poczta/kod/Dockerfile"], "inne": True})[0], "komentarz")
        batch = {"files": [".ai/modules/poczta/kod/Dockerfile"], "inne": True, "renovate": True}
        self.assertEqual(r.tryb("poczta", batch)[0], "komentarz")        # mixed batch, Renovate Dockerfile
        self.assertEqual(r.tryb("zdrowie", bot)[0], "wlasciciel")  # Grafana migrates its DB
        self.assertEqual(r.tryb("tailnet", bot)[0], "komentarz")        # Serve routes: by hand
        self.assertEqual(r.tryb("tailnet", other), ("wdroz", None))
        self.assertEqual(r.tryb("bramka", other), ("wdroz", None))
        self.assertEqual(r.tryb("immich", bot)[0], "wlasciciel")
        self.assertEqual(r.tryb("langfuse", bot)[0], "wlasciciel")
        self.assertEqual(r.tryb("immich", other)[0], "komentarz")      # the agent merged it
        mixed = {"files": [], "inne": True, "renovate": True}                # Renovate and the agent in one batch
        self.assertEqual(r.tryb("immich", mixed)[0], "wlasciciel")
        for st in ("docker", "krytyczne", "zapora-agentow"):  # HOM-2248 A4: firewall files, never by itself
            for entry in (bot, other, mixed, {"files": []}):
                self.assertEqual(r.tryb(st, entry)[0], "komentarz", (st, entry))
            self.assertIn("zapor", r.RECZNE[st])
        self.assertEqual(r.tryb("merge-guard", other), ("wdroz", None))
        self.assertEqual(r.tryb("bramka", bot)[0], "komentarz")        # Renovate in a component
        self.assertEqual(r.tryb("vaultwarden", bot)[0], "komentarz")
        self.assertEqual(r.tryb("vaultwarden", other)[0], "komentarz")  # HOM-1785: never deployed by itself

    # --- HOM-1613/HOM-1625: zdrowie with and without a Grafana change ----------------------
    ZDROWIE = {"c1": [".ai/modules/zdrowie/kod/docker-compose.yml"]}

    def test_zdrowie_without_grafana_change_is_deployed_without_an_ask(self):
        """HOM-1625 A1."""
        self.state()
        hist = [commit("c1", "Aktualizacje: garmin (#1249)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, self.ZDROWIE, grafana=True)
        self.assertEqual((calls, self.wdroz_flags, st["czeka"]), (["zdrowie"], [True], {}))
        self.assertEqual(self.linear.call_count, 0)
        self.assertTrue(dict(fake.comments())["1249"].startswith("✅"))

    def test_zdrowie_without_grafana_change_failing_smoke_is_held_not_asked(self):
        """HOM-1625 A1: ❌ after the deploy = wdroz.py rolled back, the stack is held like any AUTO one."""
        self.state()
        hist = [commit("c1", "Aktualizacje: garmin (#1249)"), commit("old", "")]
        out = "wdroz: smoke ma ❌ po wdrożeniu → wycofuję\n$ ssh pve-op app-rollback zdrowie\nrolled back"
        rc, calls, fake, st = self.go(hist, self.ZDROWIE, wdroz=(1, out), grafana=True)
        self.assertEqual(calls, ["zdrowie"])
        self.assertIn("zdrowie", st["wstrzymane"])
        self.assertIn("nie przeszedł testu działania", self.linear.call_args.args[0])

    def test_zdrowie_local_build_files_go_to_the_agent_not_the_owner(self):
        """HOM-1625 A1: no Grafana change = no owner ask, also when wdroz.py cannot deploy."""
        dockerfile = {"c1": [".ai/modules/zdrowie/kod/Dockerfile"]}
        for files, wdroz in ((dockerfile, (0, "ok")), (self.ZDROWIE, (r.MANUAL_FILES, "zbieracz"))):
            self.state()
            hist = [commit("c1", "Aktualizacje: x (#60)"), commit("old", "")]
            rc, calls, fake, st = self.go(hist, files, wdroz=wdroz, grafana=True)
            self.assertEqual(st["czeka"], {})
            self.assertEqual(self.linear.call_args.kwargs["labels"], r.AGENT_LABELS)
            self.assertIn("#60", self.linear.call_args.args[0])

    def test_tryb_zdrowie(self):
        """HOM-1625 A1: only a verified unchanged Grafana opens the automatic path."""
        ok = {"files": [".ai/modules/zdrowie/kod/docker-compose.yml"], "renovate": True, "grafana_ok": True}
        self.assertEqual(r.tryb("zdrowie", ok), ("wdroz", None))
        self.assertEqual(r.tryb("zdrowie", ok | {"inne": True})[0], "komentarz")
        self.assertEqual(r.tryb("zdrowie", ok | {"inne": True, "renovate": False})[0], "komentarz")
        self.assertEqual(r.tryb("zdrowie", ok | {"grafana_ok": False})[0], "wlasciciel")
        self.assertEqual(r.tryb("immich", ok)[0], "wlasciciel")

    def test_grafana_compare_fails_closed(self):
        """HOM-1625 A1: the running image against main's compose; any doubt = changed."""
        ref = "grafana/grafana:13.4.0@sha256:aaa"
        compose = base64.b64encode(f"  grafana:\n    image: {ref}\n".encode()).decode()
        for content, ssh, want in (
                (compose, (0, ref), True),
                (compose, (0, "grafana/grafana:13.3.0@sha256:bbb"), False),
                (compose, (255, ref), False),
                (compose, (0, ""), False),
                ("eA==", (0, ref), False)):
            with mock.patch.object(r, "gh", return_value={"content": content}), \
                    mock.patch.object(smoke, "CT101", "docker"), mock.patch.object(smoke, "ssh", return_value=ssh):
                self.assertEqual(r.grafana_bez_zmian(), want, (content, ssh))
        op = json.dumps([{"ConfigImage": ref}])
        with mock.patch.object(r, "gh", return_value={"content": compose}), \
                mock.patch.object(smoke, "CT101", "docker-op"), \
                mock.patch.object(smoke, "ssh", return_value=(0, op)) as ssh:
            self.assertTrue(r.grafana_bez_zmian())  # HOM-625 closed list: `inspect <kontener>`
        self.assertEqual(ssh.call_args.args, ("docker-op", ["inspect", r.GRAFANA]))
        with mock.patch.object(r, "gh", side_effect=r.Fail("GitHub down")), redirect_stderr(io.StringIO()):
            self.assertFalse(r.grafana_bez_zmian())

    def test_zdrowie_grafana_ask_has_backup_and_restore(self):
        """HOM-1613 A2: a zdrowie update asks the owner, with the grafana-dane backup and restore."""
        self.state()
        hist = [commit("c1", "Aktualizacje: grafana (#61)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, self.ZDROWIE, grafana=False)
        self.assertEqual(calls, [])
        ask = self.linear.call_args.args[2]
        self.assertIn("czeka-na-właściciela", self.linear.call_args.kwargs["labels"])
        for part in ("docker compose stop grafana", "tar -czpf grafana-dane.pre-c1.tar.gz grafana-dane",
                     "tar -xzpf grafana-dane.pre-c1.tar.gz", "ssh pve-op app-rollback zdrowie"):
            self.assertIn(part, ask)

    # --- HOM-582: every merge, not only Renovate's ------------------------------------------
    def labels(self, fake):
        return [(m, p.split("/issues/")[1], f) for m, p, f in fake.posts if "/labels" in p]

    def test_other_merge_deploys_any_file_and_labels_after_drift(self):
        self.state()
        hist = [commit("c1", "Homepage: kafelek (#50)", bot=False), commit("old", "")]
        files = {"c1": ["deploy/homepage/config/services.yaml", "docs/x.md"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual((calls, self.drift_calls), (["homepage"], [1]))
        body = dict(fake.comments())["50"]
        self.assertTrue(body.startswith("✅"))
        self.assertIn("zgodny z `main`", body)
        lb = self.labels(fake)
        self.assertEqual(lb[0], ("POST", "50/labels", {"labels[]": "wdrożone"}))
        self.assertIn(("DELETE", "50/labels/do-wdro%C5%BCenia", None), lb)
        self.assertEqual(st["czeka"], {})

    def test_other_merge_without_pipeline_is_ignored_manual_stack_says_so(self):
        self.state()
        hist = [commit("c2", "y (#52)", bot=False), commit("c1", "x (#51)", bot=False),
                commit("old", "")]
        files = {"c1": [".ai/platform/engine/claude-gate/kod/README.md", ".ai/platform/services/pve-op/kod/pve-op", "docs/a.md"],
                 "c2": ["deploy/langfuse/docker-compose.yml"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual((calls, self.drift_calls), ([], []))
        self.assertEqual([n for n, _ in fake.comments()], ["52"])
        self.assertIn("ClickHouse", dict(fake.comments())["52"])

    def test_claude_gate_is_never_deployed_by_renowacja(self):
        """HOM-2269 A5: an agent deploys the lane 2 gate after the owner's merge; drift shows it until then."""
        self.assertNotIn("claude-gate", r.SCALENIA | r.KOMPONENTY | set(r.RECZNE))
        self.state()
        hist = [commit("c1", "x (#55)", bot=False), commit("old", "")]
        files = {"c1": [".ai/platform/engine/claude-gate/kod/claude-gate.py",
                        ".ai/platform/engine/claude-gate/kod/claude-gate.service",
                        ".ai/platform/engine/jev/kod/pve_gate.py", ".ai/platform/engine/jev/kod/gate.py"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual(calls, [])

    def test_components_after_stacks_smoke_last(self):
        self.state()
        hist = [commit("c1", "x (#53)", bot=False), commit("old", "")]
        files = {"c1": ["deploy/smoke/renowacja.py", ".ai/platform/engine/bramka/kod/x.py",
                        "deploy/tailnet/docker-compose.yml", "deploy/homepage/a.py"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual(calls, ["homepage", "tailnet", "bramka", "smoke"])
        self.assertEqual(self.drift_calls, [1])  # one drift call per pass

    def test_drift_not_ok_or_down_keeps_label(self):
        for drift, text in (({"homepage": "differs"}, "stan `differs`"),
                            (RuntimeError("busy"), "nie odpowiedziała")):
            self.state()
            hist = [commit("c1", "x (#54)", bot=False), commit("old", "")]
            rc, calls, fake, st = self.go(hist, {"c1": ["deploy/homepage/a.py"]}, drift=drift)
            body = dict(fake.comments())["54"]
            self.assertTrue(body.startswith("⚠️"))
            self.assertIn(text, body)
            self.assertEqual(self.labels(fake), [])

    def test_other_merge_rolled_back_label_no_revert_pr(self):
        self.state()
        out = "smoke ❌\nwdroz: smoke ma ❌ po wdrożeniu → wycofuję"
        hist = [commit("c1", "x (#55)", bot=False), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": [".ai/platform/engine/bramka/kod/x.py"]}, wdroz=(1, out))
        self.assertEqual(st["wstrzymane"], {"bramka": "HOM-900"})
        self.assertTrue(self.linear.call_args[0][0].startswith("Wdrożenie: bramka po scaleniu"))
        self.assertFalse(any(p.endswith("/refs") for _, p, _ in fake.posts))  # no revert branch
        self.assertIn(("POST", "55/labels", {"labels[]": "wycofane"}), self.labels(fake))
        self.assertEqual(self.drift_calls, [])

    def test_failed_component_rollback_is_not_wycofane(self):
        """wdroz.py prints `deploy-rollback nie zadziałał` for a component (HOM-581)."""
        self.state()
        out = ("wdroz: smoke ma ❌ po wdrożeniu → wycofuję\n"
               "wdroz: deploy-rollback nie zadziałał (kod 1): popraw ręcznie")
        self.assertEqual(r.rollback_state(out), "failed")
        hist = [commit("c1", "x (#56)", bot=False), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": [".ai/platform/engine/bramka/kod/x.py"]}, wdroz=(1, out))
        ask = self.linear.call_args[0][2]
        self.assertIn("na hoście komponentu działa nowa wersja", ask)
        self.assertNotIn("CT 101", ask)
        self.assertIn("`deploy-rollback` się nie udał", self.linear.call_args[0][1])
        self.assertEqual(self.labels(fake), [])
        self.assertIn("wycofanie się nie udało", dict(fake.comments())["56"])

    def test_label_once_per_pr_over_all_its_dirs(self):
        rolled = "wdroz: smoke ma ❌ po wdrożeniu → wycofuję"
        hist = [commit("c1", "x (#57)", bot=False), commit("old", "")]
        files = {"c1": ["deploy/homepage/a.py", ".ai/platform/engine/bramka/kod/x.py"]}
        # one dir rolled back, the other deployed and ok → wycofane, never wdrożone
        self.state()
        fake = FakeGH(hist, files)
        res = {"homepage": (0, "ok"), "bramka": (1, rolled)}
        with mock.patch.object(r, "gh", side_effect=fake), \
                mock.patch.object(r, "clock", return_value=DAY), \
                mock.patch.object(r, "wdroz", side_effect=lambda s, renovate=False: res[s]), \
                mock.patch.object(r, "linear_issue", return_value=("HOM-900", "u")), \
                mock.patch.object(r, "drift_states", return_value={"homepage": "ok"}), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            r.one_pass(DAY)
        posts = [f for m, p, f in fake.posts if m == "POST" and p.endswith("/labels")]
        self.assertEqual(posts, [{"labels[]": "wycofane"}])
        # both deployed, one dir drift `differs` → no label
        self.assertIsNone(r.pr_label(["homepage", "bramka"], {"homepage": "wdrozony",
                                     "bramka": "wdrozony"}, {"homepage": "ok", "bramka": "differs"}))
        self.assertEqual(r.pr_label(["homepage", "bramka"], {"homepage": "wdrozony",
                                    "bramka": "wdrozony"}, {"homepage": "ok", "bramka": "ok"}),
                         "wdrożone")
        # one dir still pending (pve-op busy) → no label
        self.assertIsNone(r.pr_label(["homepage", "bramka"], {"homepage": "wdrozony"},
                                     {"homepage": "ok"}))

    def test_component_and_stack_sets_match_pve_op(self):
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5,
                               ".ai", "platform", "services", "pve-op", "kod", "policy.toml"), "rb") as f:
            pol = tomllib.load(f)
        self.assertEqual(r.KOMPONENTY, set(pol["deploy"]["components"]) - {"pve-op", "claude-gate"})
        self.assertLessEqual(r.SCALENIA, set(pol["apps"]["stacks"]))
        self.assertFalse(set(r.RECZNE) & r.SCALENIA)

    def test_busy_pve_op_keeps_stack_pending(self):
        self.state()
        hist = [commit("c1", "x (#30)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/jellyfin/docker-compose.yml"]},
                                      wdroz=(3, "denied: another pve-op operation is running"))
        self.assertEqual((calls, fake.posts), (["jellyfin"], []))
        self.assertEqual(st["czeka"]["jellyfin"]["prs"], [30])
        rc, calls, fake, st = self.go([commit("c1", "x (#30)")], {})
        self.assertEqual((calls, st["czeka"]), (["jellyfin"], {}))

    def removed_stack(self, main):
        """One pass with queued `homepage` (gone from main) and `jellyfin`; `main`: the tree GitHub returns."""
        self.state(czeka={s: {"prs": [n], "commits": [f"c{n}"], "files": [f"deploy/{s}/docker-compose.yml"],
                              "renovate": False, "inne": True} for s, n in (("jellyfin", 30), ("homepage", 31))})
        return self.go([commit("old", "")], {}, wdroz=(3, "denied"), main=main)

    def test_stack_removed_from_main_leaves_the_queue(self):  # HOM-2203 A1
        rc, calls, fake, st = self.removed_stack(tree(["README.md", "deploy/jellyfin/docker-compose.yml"]))
        self.assertEqual((rc, calls, list(st["czeka"])), (0, ["jellyfin"], ["jellyfin"]))
        self.linear.assert_not_called()
        (pr, body), = fake.comments()
        self.assertEqual(pr, "31")
        self.assertIn("nie ma już w `main`", body)
        self.assertEqual(wdrozenie.verdict(body)[0], "homepage")

    def test_unread_main_never_empties_the_queue(self):  # HOM-2203
        for main in (r.Fail("gh down"), subprocess.TimeoutExpired("gh", 120), ValueError("bad JSON"), {"message": "x"},
                     [], tree([]), tree(["README.md"]), tree(["deploy/jellyfin/x"], truncated=True)):
            with self.subTest(main=main):
                rc, calls, fake, st = self.removed_stack(main)
                self.assertEqual((rc, calls), (0, ["homepage", "jellyfin"]))
                self.assertEqual((sorted(st["czeka"]), fake.comments()), (["homepage", "jellyfin"], []))

    def test_removed_stack_is_off_the_saved_queue_before_its_comment(self):  # HOM-2203: no repeat after a cut pass
        with mock.patch.object(r, "comment", side_effect=r.Fail("gh down")), self.assertRaises(r.Fail):
            self.removed_stack(tree(["deploy/jellyfin/docker-compose.yml"]))
        self.assertEqual(list(r.load()["czeka"]), ["jellyfin"])

    def test_deploy_error_is_not_a_smoke_failure(self):
        self.state()
        hist = [commit("c1", "x (#50)"), commit("old", "")]
        files = {"c1": ["deploy/homepage/docker-compose.yml"]}
        rc, calls, fake, st = self.go(hist, files, wdroz=(5, "git fetch failed: x"))
        self.assertEqual((fake.posts, st["wstrzymane"]), ([], {}))
        self.assertFalse(self.linear.called)
        self.assertEqual(st["czeka"]["homepage"]["proby"], 1)
        for _ in range(r.MAX_TRIES - 1):
            rc, calls, fake, st = self.go([commit("c1", "")], {}, wdroz=(5, "git fetch failed"))
        self.assertEqual((st["czeka"], st["wstrzymane"]), ({}, {}))
        self.assertEqual(self.linear.call_args[1]["labels"], r.AGENT_LABELS)
        self.assertTrue(dict(fake.comments())["50"].startswith("⚠️"))

    def test_no_deploy_starts_near_the_backup_window(self):
        self.state()
        hist = [commit("c2", "y (#71)"), commit("c1", "x (#70)"), commit("old", "")]
        files = {"c1": ["deploy/homepage/docker-compose.yml"],
                 "c2": ["deploy/jellyfin/docker-compose.yml"]}
        start = dt.datetime(2026, 11, 13, 23, 50)  # LEAD 95 min before 01:30
        times = [start, start, dt.datetime(2026, 11, 13, 23, 56)]  # homepage, its ✅, jellyfin
        rc, calls, fake, st = self.go(hist, files, now=start,
                                      clock=lambda: times.pop(0) if len(times) > 1 else times[0])
        self.assertEqual(calls, ["homepage"])
        self.assertEqual(list(st["czeka"]), ["jellyfin"])
        # a pass that ran too long also stops
        self.state(czeka={"jellyfin": {"prs": [71], "commits": ["c2"], "files": [], "renovate": True}})
        late = DAY + r.PASS_BUDGET
        rc, calls, fake, st = self.go([commit("c2", "")], {}, clock=lambda: late)
        self.assertEqual((calls, list(st["czeka"])), ([], ["jellyfin"]))

    def test_linear_down_still_holds_the_stack(self):
        self.state()
        hist = [commit("c1", "x (#80)"), commit("old", "")]
        files = {"c1": ["deploy/homepage/docker-compose.yml"]}
        with mock.patch.object(r, "revert_pr", return_value=None):
            fake = FakeGH(hist, files)
            with mock.patch.object(r, "gh", side_effect=fake), \
                    mock.patch.object(r, "clock", return_value=DAY), \
                    mock.patch.object(r, "wdroz", return_value=(1, "smoke ❌ → wycofuję")), \
                    mock.patch.object(r, "linear_issue", side_effect=OSError("down")), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(r.one_pass(DAY), 0)
        st = r.load()
        self.assertEqual((st["wstrzymane"], st["czeka"]), ({"homepage": r.NO_ISSUE}, {}))
        self.assertIn("Linear niedostępny", dict(fake.comments())["80"])
        # the hold is not released through Linear and the next merge is not deployed
        rc, calls, fake, st = self.go([commit("c2", "y (#81)"), commit("c1", "")],
                                      {"c2": ["deploy/homepage/docker-compose.yml"]},
                                      linear_open=False)
        self.assertEqual((calls, st["wstrzymane"]), ([], {"homepage": r.NO_ISSUE}))

    def test_owner_ask_says_whether_it_was_rolled_back(self):
        self.state()
        hist = [commit("c1", "x (#60)"), commit("old", "")]
        files = {"c1": ["deploy/homepage/docker-compose.yml"]}
        self.go(hist, files, wdroz=(1, "nic nie wdrożono, a smoke ma ❌"))
        ask = self.linear.call_args[0][2]
        self.assertIn("nic nie wycofano", ask)
        self.assertNotIn("wycofana w CT 101", ask)

    def test_failure_files_issue_revert_pr_and_holds_stack(self):
        self.state()
        out = "smoke ❌\nwdroz: smoke ma ❌ po wdrożeniu → wycofuję"
        hist = [commit("c1", "x (#40)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/jellyfin/docker-compose.yml"]},
                                      wdroz=(1, out))
        self.assertEqual(st["wstrzymane"], {"jellyfin": "HOM-900"})
        title, desc, ask = self.linear.call_args[0]
        self.assertTrue(ask.startswith("**Dla właściciela**"))
        for part in ("**Co:**", "**Po co:**", "**Kroki:**", "**Jak sprawdzić:**",
                     "**Co agent zrobi potem:**"):
            self.assertIn(part, ask)
        self.assertIn("https://github.com/x/pull/999", ask)
        posts = [p for _, p, _ in fake.posts]
        self.assertIn(f"repos/{r.REPO}/git/refs", posts)
        self.assertIn(f"repos/{r.REPO}/pulls", posts)
        self.assertTrue(dict(fake.comments())["40"].startswith("❌"))
        # next Renovate merge for the held stack: comment only, no deploy
        hist = [commit("c2", "y (#41)"), commit("c1", "")]
        rc, calls, fake, st = self.go(hist, {"c2": ["deploy/jellyfin/docker-compose.yml"]})
        self.assertEqual(calls, [])
        self.assertTrue(dict(fake.comments())["41"].startswith("⏸️"))
        # Linear issue closed: hold ends, the next merge deploys
        hist = [commit("c3", "z (#42)"), commit("c2", "")]
        rc, calls, fake, st = self.go(hist, {"c3": ["deploy/jellyfin/docker-compose.yml"]},
                                      linear_open=False)
        self.assertEqual((calls, st["wstrzymane"]), (["jellyfin"], {}))

    def test_hold_is_saved_before_the_pr_comments(self):
        """HOM-1241, review B round 2: a failing PR comment after a smoke ❌ keeps the hold."""
        self.state()

        class BrokenComments(FakeGH):
            def __call__(self, path, method="GET", fields=None):
                if method == "POST" and path.endswith("/comments"):
                    raise r.Fail("gh api POST comments: 502")
                return super().__call__(path, method, fields)
        hist = [commit("c1", "x (#43)"), commit("old", "")]
        with mock.patch.object(r, "revert_pr", return_value=None),                 mock.patch.object(r, "gh", side_effect=BrokenComments(hist, {"c1": ["deploy/jellyfin/docker-compose.yml"]})),                 mock.patch.object(r, "clock", return_value=DAY),                 mock.patch.object(r, "wdroz", return_value=(1, "smoke ❌ → wycofuję")),                 mock.patch.object(r, "linear_issue", return_value=("HOM-900", "https://l/HOM-900")),                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            try:
                r.one_pass(DAY)
            except r.Fail:
                pass
        self.assertEqual(r.load()["wstrzymane"], {"jellyfin": "HOM-900"})

    def test_failed_rollback_no_revert_pr_and_ask_says_new_version(self):
        self.state()
        out = ("wdroz: smoke ma ❌ po wdrożeniu → wycofuję\n"
               "wdroz: app-rollback nie zadziałał (kod 3): popraw ręcznie")
        hist = [commit("c1", "x (#45)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/navidrome/docker-compose.yml"]},
                                      wdroz=(1, out))
        self.assertEqual(st["wstrzymane"], {"navidrome": "HOM-900"})
        posts = [p for _, p, _ in fake.posts]
        self.assertNotIn(f"repos/{r.REPO}/git/refs", posts)
        self.assertNotIn(f"repos/{r.REPO}/pulls", posts)
        title, desc, ask = self.linear.call_args[0]
        self.assertIn("w CT 101 działa nowa wersja", ask)
        self.assertNotIn("wycofana w CT 101", ask)
        self.assertNotIn("przywrócił", desc)
        body = dict(fake.comments())["45"]
        self.assertIn("wycofanie się nie udało", body)
        self.assertNotIn("wycofany w CT 101", body)

    def test_rollback_state(self):
        self.assertEqual(r.rollback_state("x → wycofuję"), "ok")
        self.assertEqual(r.rollback_state("x → wycofuję\napp-rollback nie zadziałał (kod 1)"),
                         "failed")
        self.assertIsNone(r.rollback_state("smoke ❌"))

    def test_linear_down_after_max_tries_keeps_stack_pending(self):
        entry = {"prs": [55], "commits": ["c1"], "files": ["deploy/homepage/docker-compose.yml"],
                 "proby": r.MAX_TRIES - 1, "renovate": True}
        self.state(ostatni="c1", czeka={"homepage": entry})
        fake = FakeGH([commit("c1", "")], {})
        with mock.patch.object(r, "gh", side_effect=fake), \
                mock.patch.object(r, "clock", return_value=DAY), \
                mock.patch.object(r, "wdroz", return_value=(5, "git fetch failed")), \
                mock.patch.object(r, "linear_issue", side_effect=r.Fail("Linear: boom")), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(r.main([]), 0)
        self.assertIn("nie powstało", err.getvalue())
        st = r.load()
        self.assertEqual((fake.posts, list(st["czeka"])), ([], ["homepage"]))
        self.assertEqual(st["czeka"]["homepage"]["proby"], r.MAX_TRIES)
        # Linear back: the next pass files the issue and the stack leaves the queue
        rc, calls, fake, st = self.go([commit("c1", "")], {}, wdroz=(5, "git fetch failed"))
        self.assertTrue(self.linear.called)
        self.assertEqual(st["czeka"], {})
        self.assertTrue(dict(fake.comments())["55"].startswith("⚠️"))

    def test_match_in_smoke_output_is_withheld(self):
        """HOM-2029: the first line stays, so merge-guard still reads the result; the output does not go out."""
        value = "1 234,56 zł"
        for body in ("❌ `renowacja`: `jellyfin` po wdrożeniu nie przeszedł testu działania, wycofany. Zadanie: https://l/HOM-900.",
                     "✅ `renowacja`: `jellyfin` wdrożony, test działania w porządku."):
            fake = FakeGH([], {})
            with mock.patch.object(r, "gh", side_effect=fake):
                r.comment(40, body + r.block("saldo " + value), False)
                r.comment(41, body + r.block("ok 12/12"), False)
            sent, clean = (b for _, b in fake.comments())
            self.assertNotIn(value, sent)
            self.assertIn("Treść wstrzymana (HOM-2029): kwota (wiersz ", sent)
            self.assertIsNotNone(wdrozenie.verdict(clean))
            self.assertEqual(wdrozenie.verdict(sent), wdrozenie.verdict(clean))
            self.assertEqual(clean, body + r.block("ok 12/12"))

    def test_match_in_status_is_withheld(self):
        fake = FakeGH([], {})
        with mock.patch.object(r, "gh", side_effect=fake):
            r.status("a" * 40, "failure", "umowa nr 98/7654/X", False)
        sent = str(fake.posts)
        self.assertIn("Treść wstrzymana (HOM-2029): numer umowy (wiersz 1)", sent)
        self.assertIn("failure", sent)
        self.assertNotIn("98/7654", sent)

    def test_match_in_revert_pr_sends_nothing(self):
        value = "1 234,56 zł"
        fake = FakeGH([], {"c1": ["deploy/homepage/docker-compose.yml"]})
        with mock.patch.object(r, "gh", side_effect=fake), self.assertRaises(r.Fail) as e:
            r.revert_pr("homepage " + value, {"commits": ["c1"], "prs": [40]}, "head", False)
        self.assertEqual(fake.posts, [])
        self.assertIn("kwota (wiersz 1)", str(e.exception))
        self.assertNotIn(value, str(e.exception))

    def test_no_revert_pr_when_files_changed_since(self):
        entry = {"prs": [1], "commits": ["c1"], "files": []}
        fake = FakeGH([], {"c1": ["deploy/homepage/docker-compose.yml"]})
        shas = iter(["new", "old"])
        orig = fake.__call__

        def gh(path, method="GET", fields=None):
            if "/contents/" in path and method == "GET":
                return {"sha": next(shas), "content": ""}
            return orig(path, method, fields)
        with mock.patch.object(r, "gh", side_effect=gh):
            self.assertIsNone(r.revert_pr("homepage", entry, "head", False))
        self.assertIsNone(r.revert_pr("homepage", {"commits": ["a", "b"]}, "head", False))

    def test_pr_number(self):
        self.assertEqual(r.pr_number("Aktualizacje: Update Immich to v3.4.1 (#189)\n\nbody"), 189)
        self.assertIsNone(r.pr_number("Merge branch main"))
        self.assertIsNone(r.pr_number(""))

    def test_state_file_is_json(self):
        self.state(czeka={"x": {"prs": [1], "commits": ["a"], "files": []}})
        with open(os.path.join(self.tmp.name, "stan.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["czeka"]["x"]["prs"], [1])


def pr(num, sha, labels=("automerge",), user=None, body="This PR contains x", draft=False):
    return {"number": num, "node_id": f"PR_{num}", "head": {"sha": sha}, "draft": draft,
            "user": {"login": user or r.BOT}, "labels": [{"name": n} for n in labels],
            "body": body}


class Stosy(unittest.TestCase):
    """HOM-1154: collect() takes the stack of a file from stosy.py."""

    def collect(self, files):
        with mock.patch.object(r, "gh", side_effect=FakeGH([], {"c1": files})):
            return r.collect([commit("c1", "x (#1)")], {})

    def test_a1_same_stacks_and_files_as_before(self):
        # both shapes of every stack with a manifest: history has deploy/<x>/, the tree kod/ (HOM-1783)
        root = os.path.join(r.HERE, *[".."] * 5)
        want = {}
        for pattern in KORZENIE:
            at = pattern.split("/").index("{x}")
            for path in glob.glob(os.path.join(root, *pattern.format(x="*").split("/"), "manifest.json")):
                d = os.path.dirname(os.path.relpath(path, root)).replace(os.sep, "/")
                name = d.split("/")[at]
                want.setdefault(name, set()).update(f"{p}/{f}" for p in (d, f"deploy/{name}")
                                                    for f in ("manifest.json", "a/b"))
        self.assertGreater(len(want), 20)
        got = self.collect(["deploy/README.md", "docs/deploy/x/y"] + [f for fs in want.values() for f in fs])
        self.assertEqual({stack: e["files"] for stack, e in got.items()},
                         {stack: sorted(fs) for stack, fs in want.items()})

    def test_a2_module_code_counts_for_its_stack(self):
        moved = ".ai/modules/homepage/kod/docker-compose.yml"
        got = self.collect([moved, ".ai/modules/homepage/card.md"])
        self.assertEqual(list(got), ["homepage"])
        self.assertEqual(got["homepage"]["files"], [moved])


class JevNotes(unittest.TestCase):
    """HOM-302: Jev reads release notes of open automerge PRs and sets a commit status."""

    def run_pass(self, pulls, ocena, state=None):
        fake = FakeGH([], {})
        fake.pulls = pulls
        st = state if state is not None else {"ostatni": "old", "czeka": {}, "wstrzymane": {}}
        with mock.patch.object(r, "gh", side_effect=fake), \
                mock.patch.object(r, "save"), redirect_stdout(io.StringIO()):
            r.jev_pass(st, False, ocena=ocena)
        statuses = [(p.rsplit("/", 1)[1], f["state"]) for m, p, f in fake.posts if "/statuses/" in p]
        self.drafts = [f["query"] for m, p, f in fake.posts if p == "graphql"]
        return st, statuses, fake.comments()

    def test_low_score_success_high_score_failure_and_comment(self):
        scores = {"a": 0.1, "b": 0.8}
        st, statuses, comments = self.run_pass(
            [pr(1, "sha1", body="a"), pr(2, "sha2", body="b")],
            lambda body: (scores[body], "### v2"))
        self.assertEqual(statuses, [("sha1", "pending"), ("sha1", "success"),
                                    ("sha2", "pending"), ("sha2", "failure")])
        self.assertEqual([c[0] for c in comments], ["2"])
        self.assertIn("0.80", comments[0][1])
        self.assertEqual(st["jev"], {"1": {"sha": "sha1", "wynik": "ok"},
                                     "2": {"sha": "sha2", "wynik": "stop", "stop": True}})
        self.assertEqual(len(self.drafts), 1)
        self.assertIn('convertPullRequestToDraft(input: {pullRequestId: "PR_2"})', self.drafts[0])
        self.assertIn("szkicem", comments[0][1])

    def test_rebased_held_pr_is_red_again_without_second_comment(self):
        st = {"jev": {"9": {"sha": "old", "wynik": "stop"}}}
        st, statuses, comments = self.run_pass([pr(9, "new", draft=True)], lambda b: (0.9, ""),
                                               state=st)
        self.assertEqual(statuses[-1], ("new", "failure"))
        self.assertEqual((comments, self.drafts), ([], []))

    def test_failed_draft_says_so(self):
        def fake(path, method="GET", fields=None):
            if path == "graphql":
                raise r.Fail("403")
            if path.startswith(f"repos/{r.REPO}/pulls?"):
                return [pr(10, "s10")]
            return {}
        with mock.patch.object(r, "gh", side_effect=fake), mock.patch.object(r, "save"), \
                mock.patch.object(r, "comment") as c, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            r.jev_pass({}, False, ocena=lambda b: (0.9, ""))
        self.assertIn("nie przeszedł w szkic", c.call_args[0][1])

    def test_jev_error_is_failure_fail_closed(self):
        def boom(body):
            raise OSError("no key file")
        st, statuses, comments = self.run_pass([pr(3, "sha3")], boom)
        self.assertEqual(statuses[-1], ("sha3", "failure"))
        self.assertIn("nie ocenił", comments[0][1])
        self.assertEqual(st["jev"]["3"]["wynik"], "blad")

    def test_error_is_retried_on_same_head_without_second_comment(self):
        def boom(body):
            raise OSError("API key expired")
        st = {"jev": {"3": {"sha": "sha3", "wynik": "blad"}}}
        st, statuses, comments = self.run_pass([pr(3, "sha3", draft=True)], boom, state=st)
        self.assertEqual(statuses, [("sha3", "pending"), ("sha3", "failure")])
        self.assertEqual((comments, self.drafts), ([], []))

    def test_retry_after_error_ok_marks_draft_ready(self):  # HOM-1563
        st = {"jev": {"3": {"sha": "sha3", "wynik": "blad"}}}
        st, statuses, comments = self.run_pass([pr(3, "sha3", draft=True)],
                                               lambda b: (0.1, ""), state=st)
        self.assertEqual(statuses[-1], ("sha3", "success"))
        self.assertEqual(comments, [])
        self.assertEqual(len(self.drafts), 1)
        self.assertIn('markPullRequestReadyForReview(input: {pullRequestId: "PR_3"})', self.drafts[0])
        self.assertEqual(st["jev"]["3"], {"sha": "sha3", "wynik": "ok"})

    def test_stop_then_rebase_error_then_ok_stays_draft(self):  # review V5/C1
        def boom(body):
            raise OSError("API key expired")
        st = {"jev": {"9": {"sha": "old", "wynik": "stop", "stop": True}}}
        st, _, _ = self.run_pass([pr(9, "new", draft=True)], boom, state=st)
        self.assertTrue(st["jev"]["9"]["stop"])
        st, statuses, _ = self.run_pass([pr(9, "new", draft=True)], lambda b: (0.1, ""), state=st)
        self.assertEqual(statuses[-1], ("new", "success"))
        self.assertEqual(self.drafts, [])

    def test_error_retry_stops_at_limit_until_key_changes(self):  # review V8
        calls = []

        def boom(body):
            calls.append(body)
            raise OSError("API key expired")
        st = {"jev": {}}
        with tempfile.TemporaryDirectory() as tmp:
            key = os.path.join(tmp, "k")
            with open(key, "w") as f:
                f.write("old")
            with mock.patch.object(r, "JEV_KEY", key):
                for _ in range(r.MAX_TRIES + 2):
                    st, _, comments = self.run_pass([pr(3, "sha3")], boom, state=st)
                self.assertEqual(len(calls), r.MAX_TRIES)
                self.assertEqual(st["jev"]["3"]["proby"], r.MAX_TRIES)
                os.utime(key, ns=(1, 1))  # the owner replaces the key
                st, _, _ = self.run_pass([pr(3, "sha3")], boom, state=st)
                self.assertEqual(len(calls), r.MAX_TRIES + 1)
                st, _, _ = self.run_pass([pr(3, "sha3")], boom, state=st)
                self.assertEqual(len(calls), r.MAX_TRIES + 1)

    def test_legacy_stop_entry_then_rebase_error_then_ok_stays_draft(self):  # review run 2 V5/C1
        def boom(body):
            raise OSError("API key expired")
        st = {"jev": {"9": {"sha": "old", "wynik": "stop"}}}
        st, _, _ = self.run_pass([pr(9, "new", draft=True)], boom, state=st)
        self.assertTrue(st["jev"]["9"]["stop"])
        _, statuses, _ = self.run_pass([pr(9, "new", draft=True)], lambda b: (0.1, ""), state=st)
        self.assertEqual(statuses[-1], ("new", "success"))
        self.assertEqual(self.drafts, [])

    def test_ok_after_stop_stays_draft(self):
        st = {"jev": {"9": {"sha": "old", "wynik": "stop"}}}
        _, statuses, _ = self.run_pass([pr(9, "new", draft=True)], lambda b: (0.1, ""), state=st)
        self.assertEqual(statuses[-1], ("new", "success"))
        self.assertEqual(self.drafts, [])

    def test_threshold_is_inclusive(self):
        _, statuses, _ = self.run_pass([pr(4, "s4")], lambda b: (0.5, ""))
        self.assertEqual(statuses[-1], ("s4", "failure"))

    def test_same_head_scored_once_new_head_again(self):
        calls = []

        def ocena(body):
            calls.append(body)
            return 0.1, ""
        st = {"jev": {"5": {"sha": "old", "wynik": "ok"}, "6": {"sha": "s6", "wynik": "ok"},
                      "99": {"sha": "gone", "wynik": "stop"}}}
        st, statuses, _ = self.run_pass([pr(5, "new"), pr(6, "s6")], ocena, state=st)
        self.assertEqual(len(calls), 1)
        self.assertEqual({s for s, _ in statuses}, {"new"})
        self.assertNotIn("99", st["jev"])  # closed PRs leave the state

    def test_only_renovate_prs_with_automerge_label(self):
        _, statuses, _ = self.run_pass(
            [pr(7, "s7", labels=("renovate",)), pr(8, "s8", user="pawellinkshell")],
            lambda b: (0.9, ""))
        self.assertEqual(statuses, [])

    def test_github_down_does_not_stop_deploys(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(r, "STATE_DIR", tmp), \
                mock.patch.object(r, "jev_pass", side_effect=r.Fail("gh down")), \
                mock.patch.object(r, "gh", side_effect=FakeGH([commit("h", "x")], {})), \
                mock.patch.object(r, "clock", return_value=DAY), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(r.one_pass(DAY), 0)
            self.assertEqual(r.load()["ostatni"], "h")


class JevAsks(unittest.TestCase):
    """HOM-2199: one owner ask in Linear per Renovate PR that Jev stopped, closed with the PR."""

    def setUp(self):
        self.issues, self.updates, self.down = [], [], None
        self.pr = {"number": 7, "state": "open", "merged": False, "draft": True, "head": {"sha": "abcdef1234"},
                   "title": "Aktualizacje: Update x to v2", "html_url": f"https://github.com/{r.REPO}/pull/7"}
        self.ci = [{"name": "Sprawdzenia PR", "id": 20, "run_number": 2, "status": "completed", "conclusion": "success"},
                   {"name": "Sprawdzenia PR", "id": 10, "run_number": 1, "status": "completed", "conclusion": "failure"}]
        self.edited = set()  # ids of runs after a title or body edit: every code step skipped
        self.jev = {"context": r.JEV_CONTEXT, "state": "failure", "description": "Jev 0.69 ≥ 0.5: możliwe ręczne kroki"}
        self.mg, self.listed, self.scores, self.state = None, [], [], {}

    def linear(self, query, variables=None):
        if self.down and self.down in query:
            raise r.Fail("Linear: exceeded the free issue limit")
        if "states" in query:
            return {"team": {"states": {"nodes": [{"id": "D", "name": "Done"}, {"id": "C", "name": "Canceled"}]}}}
        if "issues(filter: $f" in query:
            m, only_open = variables["f"]["description"]["contains"], "state" in variables["f"]
            return {"issues": {"nodes": [i for i in self.issues if m in i["description"]
                                         and not (only_open and i["closed"])]}}
        if "team(id:" in query:
            return {"team": {"id": "t", "labels": {"nodes": [{"id": "L", "name": "czeka-na-właściciela"}]}}}
        if "issueCreate" in query:
            n = len(self.issues) + 1
            self.issues.append({"id": f"id{n}", "identifier": f"HOM-{n}", "url": f"u{n}", "comments": [],
                                "closed": False, **{k: variables["i"][k] for k in ("title", "description")},
                                "labels": {"nodes": [{"id": x, "name": "czeka-na-właściciela"}
                                                     for x in variables["i"]["labelIds"]]}})
            return {"issueCreate": {"issue": self.issues[-1]}}
        issue = next(i for i in self.issues if i["id"] == (variables.get("id") or variables["i"].get("issueId")))
        if "comments(first" in query:
            return {"issue": {"comments": {"nodes": [{"body": b} for b in issue["comments"]]}}}
        if "commentCreate" in query:
            issue["comments"].append(variables["i"]["body"])
            return {"commentCreate": {"success": True}}
        if "issueUpdate" in query:
            self.updates.append(variables["i"])
            issue["closed"] = True
            return {"issueUpdate": {"success": True}}
        raise AssertionError(query)

    def gh(self, path, method="GET", fields=None):
        self.assertEqual(method, "GET", path)
        if isinstance(self.pr, Exception):
            raise self.pr
        if "/pulls?state=open" in path:
            if isinstance(self.listed, Exception):
                raise self.listed
            return self.listed
        if "/actions/runs?" in path:
            return {"workflow_runs": self.ci}
        if path.endswith("/status"):
            return {"statuses": [x for x in (self.jev, self.mg) if x]}
        if path.endswith("/jobs"):
            code = "skipped" if int(path.split("/")[-2]) in self.edited else "success"
            return {"jobs": [{"steps": [{"name": "Opis PR (Closes HOM-xx, bez WIP)", "conclusion": "success"},
                                        {"name": "Pobierz repozytorium", "conclusion": code}]}]}
        return self.pr

    def ocena(self, body):
        self.scores.append(body)
        if isinstance(self.score, Exception):
            raise self.score
        return self.score, "x"

    score = 0.1

    def go(self, entry=None, dry=False):
        st = self.state
        st["jev"] = {} if entry is None else {"7": entry}
        import notatki
        with mock.patch.object(r, "gh", side_effect=self.gh), \
                mock.patch.object(notatki, "ocena", side_effect=self.ocena), \
                mock.patch.object(r, "linear", side_effect=self.linear), mock.patch.object(r, "save"), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            r.prosby_jev(st, dry)
        return err.getvalue()

    STOP = {"sha": "abcdef1234", "wynik": "stop", "stop": True}

    def test_stop_creates_one_owner_ask(self):  # A1, A5: an entry from before the change, same head
        self.go({"sha": "abcdef1234", "wynik": "stop"})
        issue, = self.issues
        self.assertEqual(issue["labels"]["nodes"][0]["name"], "czeka-na-właściciela")
        ask, = issue["comments"]
        self.assertTrue(ask.startswith("**Dla właściciela**\n"))
        for part in ("**Co:**", "**Po co:**", "**Kroki:**\n\n1. ", "**Jak sprawdzić:**", "**Co agent zrobi potem:**",
                     "https://github.com/pawellinkshell/homelab/pull/7", "Jev 0.69 ≥ 0.5", "CI zielone (commit abcdef1)",
                     "ręcznej migracji", "Ready for review"):
            self.assertIn(part, ask)

    def test_ask_waits_for_ci_and_red_ci_asks_no_merge(self):  # A1
        self.ci[0].update(status="in_progress", conclusion=None)
        self.go(self.STOP)
        self.assertEqual(self.issues, [])
        for runs, text in (([{**self.ci[1], "run_number": 3}], "CI czerwone"), ([], "CI nie ruszyło")):
            self.issues, self.ci = [], runs
            self.go(self.STOP)
            ask, = self.issues[0]["comments"]
            self.assertIn(text, ask)
            self.assertNotRegex(ask.split("**Jak sprawdzić:**")[0], r"(?i)\bscal|Ready for review")

    def test_ask_promises_no_automatic_deploy_of_a_manual_stack(self):  # A1: every branch of tryb(), e.g. RECZNE
        self.go(self.STOP)
        after = self.issues[0]["comments"][0].split("**Co agent zrobi potem:**")[1]
        for text in ("Jeśli sam wdraża tę usługę", "Jeśli nie, napisze to pod PR-em", "założy osobną prośbę"):
            self.assertIn(text, after)

    def test_description_only_run_never_hides_the_full_checks(self):  # A1
        self.edited = {20}  # the newest run is green, but only read the PR description
        self.ci[1].update(status="in_progress", conclusion=None)
        self.go(self.STOP)
        self.assertEqual(self.issues, [])  # the full checks still run
        for full, text in (("failure", "CI czerwone"), ("success", "CI zielone")):
            self.issues = []
            self.ci[1].update(status="completed", conclusion=full)
            self.go(self.STOP)
            self.assertIn(text, self.issues[0]["comments"][0])
        self.issues, self.ci = [], self.ci[:1]
        self.go(self.STOP)
        self.assertIn("CI nie ruszyło", self.issues[0]["comments"][0])

    def test_next_passes_and_new_heads_create_no_second_ask(self):  # A2
        self.go(self.STOP)
        self.pr["head"]["sha"] = "bbbbbbb999"
        for wynik in ("stop", "blad", "ok"):  # the draft stays the owner's after a later ok (HOM-1563)
            self.go({"sha": "bbbbbbb999", "wynik": wynik, "stop": True})
        self.issues[0]["closed"] = True  # closed by hand: not asked again
        self.go(self.STOP)
        self.assertEqual((len(self.issues), len(self.issues[0]["comments"]), self.updates), (1, 1, []))

    def test_missing_ask_comment_is_added_next_pass(self):  # A2, A4
        self.down = "commentCreate"
        self.go(self.STOP)
        self.assertEqual(self.issues[0]["comments"], [])
        self.down = None
        self.go(self.STOP)
        self.assertEqual((len(self.issues), len(self.issues[0]["comments"])), (1, 1))

    def test_merged_or_closed_pr_closes_the_ask(self):  # A3
        for merged, state in ((True, "D"), (False, "C")):
            self.setUp()
            self.go(self.STOP)
            self.pr.update(state="closed", merged=merged)
            self.go()  # jev_pass has dropped the entry
            self.go()
            self.assertEqual(self.updates, [{"removedLabelIds": ["L"], "stateId": state}])
            self.assertEqual(len(self.issues[0]["comments"]), 2)

    def test_open_or_unreadable_pr_keeps_the_ask(self):  # A3
        self.go(self.STOP)
        self.pr["draft"] = False  # „Ready for review” clicked, not merged yet
        self.go()
        self.pr = r.Fail("gh down")
        self.assertIn("#7", self.go())
        self.assertEqual(self.updates, [])

    def test_linear_refusal_is_retried_next_pass(self):  # A4
        for down in ("issues(filter", "issueCreate"):
            self.setUp()
            self.down = down
            self.assertIn("free issue limit", self.go(self.STOP))
            self.assertEqual(self.issues, [])
            self.down = None
            self.go(self.STOP)
            self.assertEqual(len(self.issues), 1)

    def test_error_without_a_stop_and_dry_run_write_nothing(self):
        self.go({"sha": "abcdef1234", "wynik": "blad"})
        self.go({"sha": "abcdef1234", "wynik": "ok"})
        self.go(self.STOP, dry=True)
        self.assertEqual(self.issues, [])
        self.go(self.STOP)
        self.pr["state"] = "closed"
        self.go(dry=True)
        self.assertEqual(self.updates, [])

    ERR = {"sha": "abcdef1234", "wynik": "blad", "proby": r.MAX_TRIES}

    def test_jev_error_past_the_last_try_still_creates_one_owner_ask(self):  # HOM-2225 A1
        past = {**self.ERR, "proby": r.MAX_TRIES + 1}  # Linear was down at the last try, then the key file changed
        self.go(past)
        self.go(past)
        issue, = self.issues
        self.assertIn("błąd Jev", issue["title"])
        self.assertEqual(len(issue["comments"]), 1)

    def test_exhausted_jev_error_creates_one_owner_ask(self):  # HOM-2225 A1
        self.go({**self.ERR, "proby": r.MAX_TRIES - 1})
        self.assertEqual(self.issues, [])  # still retried
        self.go(self.ERR)
        self.go(self.ERR)
        self.pr["head"]["sha"] = "bbbbbbb999"  # a rebase: the error goes on, no second ask
        self.go({"sha": "bbbbbbb999", "wynik": "blad", "proby": 1})
        self.go({**self.ERR, "sha": "bbbbbbb999"})
        issue, = self.issues
        self.assertIn("błąd Jev", issue["title"])
        self.assertIn("PR #7", issue["title"])
        self.assertEqual(issue["labels"]["nodes"][0]["name"], "czeka-na-właściciela")
        ask, = issue["comments"]
        self.assertTrue(ask.startswith("**Dla właściciela**\n"))
        for part in ("**Co:**", "**Po co:**", "**Kroki:**\n\n1. ", "**Jak sprawdzić:**", "**Co agent zrobi potem:**",
                     "https://github.com/pawellinkshell/homelab/pull/7", "Jev"):
            self.assertIn(part, ask)
        self.assertNotRegex(self.co_i_kroki(ask), r"(?i)squash|\bscal|Ready for review")
        self.assertEqual(self.updates, [])

    def test_jev_error_ask_is_the_only_ask_and_survives_linear_down(self):  # HOM-2225 A1
        self.go(self.ERR, dry=True)
        self.assertEqual(self.issues, [])
        for down in ("issueCreate", "commentCreate"):
            self.setUp()
            self.waiting("Czeka na właściciela: pytanie do właściciela", jev=self.jev)
            self.down = down
            self.go(self.ERR)
            self.down = None
            self.go(self.ERR)
            self.assertEqual([len(i["comments"]) for i in self.issues], [1])
            self.assertIn("błąd Jev", self.issues[0]["title"])
        self.setUp()
        self.go({**self.ERR, "stop": True})  # an earlier score holds the PR: the HOM-2199 ask only
        self.go({**self.ERR, "stop": True})
        self.assertEqual([i["title"] for i in self.issues], ["Renovate: PR #7 zatrzymany przez Jev czeka na właściciela"])

    def test_later_score_closes_the_error_ask(self):  # HOM-2225 A2
        ready = self.enterContext(mock.patch.object(r, "to_ready"))
        ok = {"sha": "abcdef1234", "wynik": "ok"}
        self.go(self.ERR)
        self.go(ok, dry=True)
        self.assertEqual(self.updates, [])
        self.go(ok)  # still a draft: jev_pass did not get it out, so the ask stays until this works
        ready.assert_called_with(self.pr, False)
        self.assertEqual(self.updates, [])
        self.pr["draft"] = False
        self.go(ok)
        self.assertEqual(self.updates, [{"removedLabelIds": ["L"], "stateId": "D"}])
        self.assertIn("Jev ocenił", self.issues[0]["comments"][-1])
        self.pr.update(draft=True, head={"sha": "ccccccc777"})  # a new head fails again: a new ask
        self.go({**self.ERR, "sha": "ccccccc777"})
        self.assertEqual([i["closed"] for i in self.issues], [True, False])

    def test_result_of_an_older_head_changes_nothing(self):  # HOM-2225: jev_pass failed after a new push
        ready = self.enterContext(mock.patch.object(r, "to_ready"))
        self.pr["head"]["sha"] = "bbbbbbb999"
        self.go(self.ERR)
        self.assertEqual(self.issues, [])
        self.pr["head"]["sha"] = "abcdef1234"
        self.go(self.ERR)
        self.pr["head"]["sha"] = "bbbbbbb999"
        for draft in (True, False):
            self.pr["draft"] = draft
            self.go({"sha": "abcdef1234", "wynik": "ok"})
        ready.assert_not_called()
        self.assertEqual((len(self.issues), len(self.issues[0]["comments"]), self.updates), (1, 1, []))

    def test_draft_that_stays_after_all_tries_goes_to_the_owner(self):  # HOM-2225
        ready = self.enterContext(mock.patch.object(r, "to_ready"))
        self.go(self.ERR)
        ok = {"sha": "abcdef1234", "wynik": "ok"}
        for _ in range(r.MAX_TRIES + 3):
            self.go(ok)
        self.assertEqual(ready.call_count, r.MAX_TRIES)
        _, ask = self.issues[0]["comments"]  # one more ask in the same issue, not one per pass
        self.assertTrue(ask.startswith("**Dla właściciela**\n"))
        self.assertIn("Ready for review", ask)
        self.assertEqual(self.updates, [])
        self.pr["draft"] = False
        self.go(ok)
        self.assertEqual(self.updates, [{"removedLabelIds": ["L"], "stateId": "D"}])

    def test_error_ask_joins_an_open_merge_guard_ask(self):  # HOM-2225 A1, A2: that ask names no Jev error
        self.waiting("Czeka na właściciela: pytanie do właściciela", jev=self.jev)
        self.go()
        for _ in range(2):
            self.go(self.ERR)
        self.assertEqual([i["title"] for i in self.issues],
                         ["Renovate: PR #7 czeka na właściciela", "Renovate: PR #7 bez oceny (błąd Jev)"])
        self.go({"sha": "abcdef1234", "wynik": "ok"})
        self.assertEqual([i["closed"] for i in self.issues], [False, True])

    def test_later_stop_replaces_the_error_ask(self):  # HOM-2225 A2: the owner decides now, HOM-2199
        ready = self.enterContext(mock.patch.object(r, "to_ready"))
        self.go(self.ERR)
        self.go(self.STOP)
        self.go(self.STOP)
        self.assertEqual([(i["title"], i["closed"]) for i in self.issues],
                         [("Renovate: PR #7 bez oceny (błąd Jev)", True),
                          ("Renovate: PR #7 zatrzymany przez Jev czeka na właściciela", False)])
        ready.assert_not_called()

    def test_closed_pr_closes_the_error_ask_and_a_lost_comment_comes_back(self):  # HOM-2225
        for merged, state in ((True, "D"), (False, "C")):
            self.setUp()
            self.go(self.ERR)
            self.issues[0]["comments"].clear()
            self.pr["head"]["sha"] = "bbbbbbb999"
            self.go({"sha": "bbbbbbb999", "wynik": "blad", "proby": 1})
            self.assertEqual([len(i["comments"]) for i in self.issues], [1])
            self.pr.update(state="closed", merged=merged)
            self.go()
            self.assertEqual(self.updates, [{"removedLabelIds": ["L"], "stateId": state}])

    @staticmethod
    def co_i_kroki(ask):  # the sections owner-inbox reads for a merge ask
        return ask.split("**Po co:**")[0] + ask.split("**Kroki:**")[1].split("**Jak sprawdzić:**")[0]

    def waiting(self, description=r.MG_OWNER_MERGE, jev=None):
        """An open Renovate PR that merge-guard leaves to the owner; Jev never held it."""
        self.pr.update(draft=False, user={"login": r.BOT}, labels=[])
        self.listed, self.jev = [self.pr], jev
        self.mg = {"context": "merge-guard", "state": "success", "description": description}

    def test_owner_merge_pr_gets_one_ask_closed_with_the_pr(self):  # HOM-2221 A1, A3
        self.waiting()
        self.go()
        self.pr["head"]["sha"] = "bbbbbbb999"
        self.go()
        issue, = self.issues
        ask, = issue["comments"]
        self.assertIn("renowacja-jev:7", issue["description"])
        for part in ("**Dla właściciela**", "CI zielone (commit abcdef1)", "bramka Jev zielona (wynik 0.10",
                     "Squash and merge", r.MG_OWNER_MERGE):
            self.assertIn(part, ask)
        self.pr.update(state="closed", merged=True)
        self.listed = []
        self.go()
        self.assertEqual(self.updates, [{"removedLabelIds": ["L"], "stateId": "D"}])

    def test_escalated_pr_asks_for_a_new_commit_not_a_merge(self):  # HOM-2221 A2
        self.waiting("Czeka na właściciela: pytanie do właściciela", jev={**self.jev, "state": "success"})
        self.go()
        ask, = self.issues[0]["comments"]
        self.assertIn("rebase/retry", ask)
        self.assertIn("bramka Jev zielona", ask)
        self.assertNotIn("Squash and merge", ask)

    def test_unknown_ci_result_is_a_technical_block_not_a_decision(self):  # HOM-2317 A1
        self.waiting("Czeka na właściciela: nieznany wynik CI")
        self.go()
        self.go()
        issue, = self.issues
        ask, = issue["comments"]
        self.assertTrue(ask.startswith("**Dla właściciela**\n"))
        for part in ("**Co:**", "**Po co:**", "**Kroki:**\n\n1. ", "**Jak sprawdzić:**",
                     "**Co agent zrobi potem:**", "blokada techniczna"):
            self.assertIn(part, ask)
        self.assertNotRegex(ask, r"(?i)decyzj|zdecyduj|rebase|retry|Jev nie ocenił|squash")
        self.assertNotRegex(self.co_i_kroki(ask), r"(?i)\bscal")
        self.assertEqual(self.scores, [])

    def test_the_technical_ask_hides_no_later_merge_ask(self):  # HOM-2317 A2
        self.waiting("Czeka na właściciela: nieznany wynik CI")
        self.go()
        self.waiting()
        self.go()
        self.assertEqual(len(self.issues), 2)
        self.assertIn("Squash and merge", self.issues[1]["comments"][0])
        self.pr.update(state="closed", merged=True)
        self.listed = []
        self.go()
        self.assertEqual(self.updates, [{"removedLabelIds": ["L"], "stateId": "D"}] * 2)

    def test_waiting_pr_with_red_ci_or_unscored_by_jev(self):  # HOM-2221 A1
        self.waiting()
        self.pr["labels"] = [{"name": r.AUTOMERGE_LABEL}]
        self.go()  # labelled, Jev has not scored yet
        self.assertEqual(self.issues, [])
        self.pr["labels"], self.ci = [], [self.ci[1]]
        self.go()
        ask, = self.issues[0]["comments"]
        self.assertNotRegex(self.co_i_kroki(ask), r"(?i)squash|\bscal")
        self.assertEqual(self.scores, [])  # nothing to score without a merge ask

    def test_unlabelled_pr_is_scored_once_per_head_without_writes(self):  # HOM-2221, gh() allows GET only
        self.waiting()
        self.down = "issueCreate"
        self.go()
        self.go()
        self.assertEqual(len(self.scores), 1)
        self.pr["head"]["sha"], self.down, self.score = "bbbbbbb999", None, 0.9
        self.go()
        self.assertEqual(len(self.scores), 2)
        self.assertIn("bramka Jev czerwona (wynik 0.90", self.issues[0]["comments"][0])

    def test_jev_error_status_asks_for_a_decision_not_a_merge(self):  # HOM-2221 A1
        self.waiting(jev={**self.jev, "description": "Jev nie odpowiedział, PR dla właściciela"})
        self.pr["labels"] = [{"name": r.AUTOMERGE_LABEL}]
        self.go()
        ask, = self.issues[0]["comments"]
        self.assertIn("Jev nie ocenił tego PR-a", ask)
        self.assertNotRegex(self.co_i_kroki(ask), r"(?i)squash|\bscal")
        self.assertEqual(self.scores, [])

    def test_ask_closed_by_hand_never_rescores(self):  # HOM-2221
        for score in (0.1, OSError("no key")):
            self.setUp()
            self.waiting()
            self.score = score
            self.go()
            self.issues[0]["closed"] = True
            self.go()
            self.go()
            self.assertEqual((len(self.scores), len(self.issues)), (1, 1))

    def test_jev_error_asks_for_a_decision_not_a_merge(self):  # HOM-2221
        self.waiting()
        self.score = OSError("no key")
        self.assertIn("Jev nie ocenił", self.go())
        ask, = self.issues[0]["comments"]
        self.assertIn("Jev nie ocenił tego PR-a", ask)
        self.assertNotRegex(self.co_i_kroki(ask), r"(?i)squash|\bscal")

    def test_jev_pr_made_ready_keeps_its_one_ask(self):  # HOM-2221 A3
        self.go(self.STOP)
        self.waiting(jev=self.jev)
        self.go(self.STOP)
        self.go()
        self.assertEqual((len(self.issues), len(self.issues[0]["comments"])), (1, 1))
        self.assertIn("zatrzymany przez Jev", self.issues[0]["title"])

    def test_pr_not_waiting_for_the_owner_gets_no_ask(self):  # HOM-2221 A5
        for description in ("Wszystkie bramy zaliczone", "W toku: czeka (ci)", "FAIL: PR wraca do poprawki",
                            "Wstrzymany: szkic (Draft): oznacz jako gotowy do recenzji"):
            self.waiting(description)
            self.go()
        self.waiting()
        self.pr["user"] = {"login": "pawellinkshell"}
        self.go()
        self.assertEqual(self.issues, [])

    def test_linear_down_and_unreadable_list_are_retried(self):  # HOM-2221 A4
        self.waiting()
        self.down = "issueCreate"
        self.assertIn("free issue limit", self.go())
        self.down = None
        self.go()
        self.assertEqual(len(self.issues), 1)
        self.pr["state"], self.listed = "closed", r.Fail("gh down")
        self.assertIn("nieodczytana", self.go())
        self.assertEqual(len(self.updates), 1)


class LinearKey(unittest.TestCase):
    """HOM-548: same key twice = one issue and one ask; a timeout after the write does not repeat."""

    def fake_linear(self, timeout_once=False):
        issues, comments, state = [], [], {"timeout": timeout_once}

        def linear(query, variables=None):
            if "issues(filter: $f" in query:
                m = variables["f"]["description"]["contains"]
                return {"issues": {"nodes": [i for i in issues if m in i["description"]]}}
            if "team(id:" in query:
                return {"team": {"id": "t", "labels": {"nodes": []}}}
            if "issueCreate" in query:
                n = len(issues) + 1
                issues.append({"id": f"id{n}", "identifier": f"HOM-{n}", "url": f"u{n}",
                               "description": variables["i"]["description"]})
                return {"issueCreate": {"issue": issues[-1]}}
            if "comments(first" in query:
                return {"issue": {"comments": {"nodes": [{"body": b} for i, b in comments
                                                         if i == variables["id"]]}}}
            if "commentCreate" in query:
                comments.append((variables["i"]["issueId"], variables["i"]["body"]))
                if state.pop("timeout", False):
                    raise TimeoutError("timed out")
                return {"commentCreate": {"success": True}}
            raise AssertionError(query)
        return linear, issues, comments

    def test_same_key_one_issue_one_ask(self):
        linear, issues, comments = self.fake_linear(timeout_once=True)
        with mock.patch.object(r, "linear", linear):
            with self.assertRaises(TimeoutError):
                r.linear_issue("T", "D", "ask", key="renowacja:x:abc")
            self.assertEqual(r.linear_issue("T", "D", "ask", key="renowacja:x:abc"), ("HOM-1", "u1"))
            self.assertEqual(r.linear_issue("T", "D", "ask", key="renowacja:x:abc"), ("HOM-1", "u1"))
            r.linear_issue("T", "D", key="renowacja:x:def")
        self.assertEqual(len(issues), 2)
        self.assertEqual(len(comments), 1)
        self.assertTrue(issues[0]["description"].endswith("`agent-key: renowacja:x:abc`"))

    def test_rejected_comment_is_a_failure_in_both_paths(self):
        """HOM-1192 B (round 6): commentCreate.success == false is a failed ask (callers retry or
        fall back to the PR comment), in the new-issue path and in the reused-issue path."""
        linear, issues, comments = self.fake_linear()

        def rejecting(query, variables=None):
            if "commentCreate" in query:  # rejected: nothing is stored
                return {"commentCreate": {"success": False}}
            return linear(query, variables)
        with mock.patch.object(r, "linear", rejecting):
            with self.assertRaises(r.Fail):  # new issue, ask rejected
                r.linear_issue("T", "D", "ask", key="renowacja:x:rej")
            self.assertEqual(len(issues), 1)
            with self.assertRaises(r.Fail):  # reused issue, ask still missing and rejected again
                r.linear_issue("T", "D", "ask", key="renowacja:x:rej")
        with mock.patch.object(r, "linear", linear):  # accepted at last: no second issue
            self.assertEqual(r.linear_issue("T", "D", "ask", key="renowacja:x:rej"), ("HOM-1", "u1"))
        self.assertEqual(len(issues), 1)

    def test_issue_create_without_issue_is_a_fail(self):
        """HOM-1260: `issue: null` without a GraphQL error takes the callers' „Linear down” path."""
        linear, _, comments = self.fake_linear()

        def empty(query, variables=None):
            if "issueCreate" in query:
                return {"issueCreate": {"issue": None}}
            return linear(query, variables)
        with mock.patch.object(r, "linear", empty), self.assertRaises(r.Fail):
            r.linear_issue("T", "D", "ask", key="renowacja:x:null")
        self.assertEqual(comments, [])

    def test_stack_key_uses_newest_commit(self):
        self.assertEqual(r.stack_key("renowacja", "jellyfin", {"commits": ["a" * 40, "b" * 40]}),
                         "renowacja:jellyfin:" + "b" * 12)


class OpenAsks(unittest.TestCase):
    """HOM-1613 A3: an open `renowacja-reczne` ask whose stack matches main loses the owner label."""

    NODE = {"id": "i1", "identifier": "HOM-1", "description": "x `agent-key: renowacja-reczne:zdrowie:abc123`",
            "labels": {"nodes": [{"id": "L", "name": "czeka-na-właściciela"}, {"id": "M", "name": "Bug"}]}}

    def run_pass(self, state="ok", nodes=None, commented=False, dry=False, drift=None):
        writes = []

        def linear(query, variables=None):
            if query.lstrip().startswith("mutation"):
                writes.append(variables)
                return {"issueUpdate": {"success": True}, "commentCreate": {"success": True}}
            return {"issues": {"nodes": [self.NODE] if nodes is None else nodes}}
        with mock.patch.object(r, "linear", side_effect=linear), \
                mock.patch.object(r, "linear_has_comment", return_value=commented), \
                mock.patch.object(r, "drift_states", side_effect=drift, return_value={"zdrowie": state}) as d, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            r.zamknij_prosby(dry)
        return writes, d

    def test_matching_stack_gets_a_note_and_loses_the_label(self):
        writes, _ = self.run_pass()
        self.assertEqual(len(writes), 2)
        self.assertIn("zgodny z `main`", writes[0]["i"]["body"])
        self.assertEqual((writes[1]["id"], writes[1]["i"]), ("i1", {"removedLabelIds": ["L"]}))

    def test_note_is_not_repeated(self):
        writes, _ = self.run_pass(commented=True)
        self.assertEqual([w["i"] for w in writes], [{"removedLabelIds": ["L"]}])

    def test_differs_dry_run_or_drift_down_write_nothing(self):
        for kw in ({"state": "differs"}, {"dry": True}, {"drift": r.Fail("pve-op busy")}):
            self.assertEqual(self.run_pass(**kw)[0], [], kw)

    def test_no_open_ask_no_drift_call(self):
        writes, drift = self.run_pass(nodes=[])
        self.assertEqual((writes, drift.call_count), ([], 0))


if __name__ == "__main__":
    unittest.main()
