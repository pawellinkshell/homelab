#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/owner-inbox with a fake Linear API and a fake claude, no network (HOM-220)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("owner-inbox")

GOOD = """**Dla właściciela**
**Co:** scal PR #5. Recenzja PASS, CI zielone (commit abc1234).
**Po co:** bez scalenia skrzynka nie działa.
**Kroki:**
1. Otwórz https://github.com/pawellinkshell/homelab/pull/5 i kliknij „Merge pull request”.
**Jak sprawdzić:** PR ma status Merged.
**Co agent zrobi potem:** sprawdzi sesję skrzynki."""


def load():
    loader = importlib.machinery.SourceFileLoader("owner_inbox", str(SCRIPT))
    spec = importlib.util.spec_from_loader("owner_inbox", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def issue(ident, comments, prio=0, title="T"):
    return {"identifier": ident, "title": title, "url": f"https://linear.app/x/{ident}",
            "priority": prio, "state": {"name": "Todo", "type": "unstarted"}, "project": None,
            "comments": {"nodes": comments}}


def comment(cid, body, at="2026-11-13T10:00:00Z"):
    return {"id": cid, "body": body, "createdAt": at, "updatedAt": at, "user": {"name": "a"}}


class OwnerInboxTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["OWNER_INBOX_STATE"] = os.path.join(self.tmp.name, "state.json")
        self.m = load()
        self.m.TIDY = os.path.join(self.tmp.name, "no-such-script")  # no real run in tests
        self.issues = []
        self.calls = []

        def gql(q, v=None):
            self.calls.append((q, v))
            return {"issues": {"nodes": self.issues}}
        self.m.linear.gql = gql
        self.eval = {}  # HOM-788: PR number → problem; no network in tests
        self.m.eval_problem = lambda n: self.eval.get(n)
        # shared module object: patched per test, so nothing leaks and nothing reaches GitHub
        gh = mock.patch.object(self.m.ewaluacja_pr, "_gh", side_effect=self.m.ewaluacja_pr.Blad("no network"))
        self.gh = gh.start()
        self.addCleanup(gh.stop)

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("OWNER_INBOX_STATE", None)

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = self.m.main(list(argv))
        return rc, out.getvalue()

    # --- shape ---
    def test_good_ask_passes(self):
        self.assertEqual(self.m.lint_body(GOOD), [])

    def test_missing_sections_and_docs_ref(self):
        bad = "**Dla właściciela**\n**Co:** x\n**Po co:** a. b. c.\n**Kroki:** kliknij\nPatrz docs/x.md"
        errs = self.m.lint_body(bad)
        self.assertTrue(any("Jak sprawdzić" in e for e in errs))
        self.assertTrue(any("one short sentence" in e for e in errs))
        self.assertTrue(any("numbered" in e for e in errs))
        self.assertTrue(any("docs/" in e for e in errs))

    def test_url_with_docs_path_is_not_flagged_only_repo_docs(self):
        body = GOOD.replace("PR ma status Merged.", "PR ma status Merged, docs/ nie potrzebne.")
        self.assertTrue(self.m.lint_body(body))           # a bare docs/ path is flagged
        self.assertEqual(self.m.lint_body(GOOD.replace("x/y", "docs-site/y")), [])

    def test_merge_ask_needs_review_pass_and_green_ci(self):  # HOM-564
        bare = GOOD.replace(" Recenzja PASS, CI zielone (commit abc1234).", " Scal po zielonym CI.")
        self.assertTrue(any("review PASS" in e for e in self.m.lint_body(bare)))
        no_ci = GOOD.replace("CI zielone", "testy ok")
        self.assertTrue(any("review PASS" in e for e in self.m.lint_body(no_ci)))
        other = GOOD.replace("scal PR #5. Recenzja PASS, CI zielone (commit abc1234).", "włącz przełącznik.")
        other = other.replace("kliknij „Merge pull request”", "kliknij przełącznik")
        self.assertEqual(self.m.lint_body(other), [])           # „bez scalenia” in Po co is no ask

    def test_owner_creates_pr_ask_waits_for_merge_guard(self):  # HOM-1694 A1, A2
        ask = ("**Dla właściciela**\n**Co:** utwórz PR i scal go.\n**Po co:** workflow zmienia tylko właściciel.\n"
               "**Kroki:**\n1. `gh pr create --title 'ci: x (HOM-1)' --body-file /tmp/b.md`\n"
               "2. Poczekaj na zielony `merge-guard`, dopiero wtedy scal.\n"
               "**Jak sprawdzić:** PR scalony.\n**Co agent zrobi potem:** sprawdzi.")
        self.assertEqual(self.m.lint_body(ask) + self.m.merge_ask_problems(ask), [])
        for text in (ask.replace("zielony `merge-guard`", "CI"),       # no wait for merge-guard
                     ask.replace("gh pr create", "git push"),          # not a PR-creation ask
                     ask.replace("i scal go", "i scal PR #5")):        # the PR already exists
            self.assertTrue(any("review PASS" in e for e in self.m.lint_body(text)), text)

    def test_no_ask(self):
        self.assertEqual(self.m.lint_body(None), ["no comment starting with **Dla właściciela**"])

    def test_renovate_merge_ask_needs_green_ci_and_jev_result_not_review(self):  # HOM-1361 A1
        ask = GOOD.replace("Recenzja PASS, CI zielone (commit abc1234)",
                           "CI zielone (commit abc1234), bramka Jev czerwona (wynik 0.76)")
        renovate = {5}
        self.m.pr_is_renovate = lambda n: n in renovate
        self.assertEqual(self.m.lint_body(ask), [])
        for text in (ask.replace("CI zielone", "testy ok"),                      # no green CI
                     ask.replace("bramka Jev czerwona (wynik 0.76)", "po Jev"),  # no Jev result
                     ask.replace("bramka Jev czerwona (wynik 0.76)", "Jev czeka, kod zielony"),
                     ask.replace("scal PR #5", "scal PR #5 i #6"),               # #6 has no link
                     ask.replace("pawellinkshell/homelab/pull/5", "someone/else/pull/5"),
                     ask.replace("/pull/5 ", "/pull/5 i https://github.com/pawellinkshell/homelab/pull/6 ")):
            with self.subTest(text.splitlines()[1]):
                self.assertTrue(any("review PASS" in e for e in self.m.lint_body(text)))
        renovate.clear()                                                         # same ask, an agent's PR
        self.assertTrue(any("review PASS" in e for e in self.m.lint_body(ask)))

    def test_renovate_pr_is_by_author_or_branch(self):  # HOM-1361 A1
        m = load()
        def pr(login, ref, repo="pawellinkshell/homelab"):
            return {"user": {"login": login}, "head": {"ref": ref, "repo": {"full_name": repo}}}
        for data, want in ((pr("renovate[bot]", "x"), True), (pr("a", "renovate/x"), True),
                           (pr("a", "renovate/x", "someone/else"), False), (pr("a", "hom-1-x"), False)):
            with self.subTest(data), mock.patch.object(m.ewaluacja_pr, "_gh", return_value=data):
                self.assertEqual(m.pr_is_renovate(5), want)
        with mock.patch.object(m.ewaluacja_pr, "_gh", side_effect=m.ewaluacja_pr.Blad("gh down")):
            self.assertFalse(m.pr_is_renovate(5))

    def test_step_number_after_a_pr_url_is_not_a_pr(self):  # HOM-1380 A1
        self.m.eval_problem = lambda n: None
        ask = ("**Dla właściciela**\n\n**Co:** scalić PR https://github.com/pawellinkshell/homelab/pull/5\n"
               "**Kroki:**\n1. Squash and merge\n")
        self.assertEqual(self.m.merge_ask_problems(ask), [])
        self.assertTrue(any("names #6" in e for e in self.m.merge_ask_problems(ask + "Potem PR 6\n")))

    # --- fetch / render ---
    def test_latest_ask_wins_and_sorting(self):
        self.issues = [issue("HOM-9", [comment("c1", GOOD.replace("#5", "#1"), "2026-11-12T00:00:00Z"),
                                       comment("c2", GOOD, "2026-11-13T00:00:00Z"),
                                       comment("c3", "zwykły komentarz", "2026-11-14T00:00:00Z")]),
                       issue("HOM-3", [], prio=1)]
        items = self.m.fetch()
        self.assertEqual([i["id"] for i in items], ["HOM-3", "HOM-9"])
        self.assertIn("#5", items[1]["ask"])
        self.assertEqual(items[1]["ask_id"], "c2")
        flt = self.calls[0][1]["f"]
        self.assertEqual(flt["labels"]["some"]["name"]["eqIgnoreCase"], "czeka-na-właściciela")

    def test_list_groups_by_issue_and_flags_missing(self):
        self.issues = [issue("HOM-1", [comment("c", GOOD)], title="Skrzynka"), issue("HOM-2", [])]
        rc, out = self.run_cli("list")
        self.assertEqual(rc, 0)
        self.assertIn("## Do zrobienia: 2", out)
        self.assertIn("### HOM-1 · Skrzynka", out)
        self.assertIn("**Kroki:**", out)
        self.assertNotIn("**Dla właściciela**", out)
        self.assertIn("AGENT: ask shape problems (`owner-inbox lint`): HOM-2", out)

    def test_empty_list(self):
        rc, out = self.run_cli("list")
        self.assertIn("nic", out)

    def test_lint_exit_codes(self):
        self.issues = [issue("HOM-1", [comment("c", GOOD)])]
        self.assertEqual(self.run_cli("lint")[0], 0)
        self.issues.append(issue("HOM-2", []))
        rc, out = self.run_cli("lint")
        self.assertEqual(rc, 1)
        self.assertIn("HOM-2\tBAD", out)

    def test_check_draft(self):
        p = Path(self.tmp.name, "draft.md")
        p.write_text(GOOD)
        self.assertEqual(self.run_cli("check", str(p)), (0, "ok\n"))

    def test_check_refuses_commands_an_agent_can_run(self):
        """HOM-2247 A3: pve-op and the agent accounts need no owner; a secret or a login does."""
        p = Path(self.tmp.name, "draft.md")
        base = GOOD.replace("scal PR #5. Recenzja PASS, CI zielone (commit abc1234).", "uruchom polecenie.")
        step = base[base.index("1. Otw"):base.index("\n**Jak")]

        def check(kroki):
            p.write_text(base.replace(step, kroki))
            return self.run_cli("check", str(p))
        block = "1. Uruchom:\n```bash\n%s\n```"
        for cmd in ("ssh pve-op deploy orca", "ssh -t pve-op self-update", "ssh ct103-orca 'ls'", "ssh ct104-orca",
                    "pct enter 103\nsu - claude\n~/homelab/x", "pct exec 104 -- su - dev -c 'x'",
                    "read -rs K\nssh pve-op deploy orca"):
            with self.subTest(cmd=cmd):
                rc, out = check(block % cmd)
                self.assertEqual(rc, 1)
                self.assertIn("an agent can run", out)
        self.assertEqual(check("1. Uruchom `ssh pve-op deploy orca`.")[0], 1)
        for cmd in ("pct enter 103\nsu - claude\nread -rs K", "pct enter 104\nsu - dev\ncodex login --device-auth",
                    "pct enter 104\nsu - dev\ngh pr create --fill", "pct exec 104 -- python3 /root/x.py",
                    "pve-op deploy-diff jev", "systemctl restart merge-guard"):
            with self.subTest(cmd=cmd):
                self.assertEqual(check(block % cmd), (0, "ok\n"))
        self.assertEqual(check("1. Agent robi wcześniej `ssh pve-op self-update`, kliknij przełącznik."), (0, "ok\n"))

    def test_check_refuses_merge_ask_without_passed_eval(self):
        """HOM-788 A7 (HOM-761 B2): the eval of the PR head is checked by the script."""
        p = Path(self.tmp.name, "draft.md")
        p.write_text(GOOD)
        self.eval[5] = "PR #5: agent-eval-rfc still running"
        rc, out = self.run_cli("check", str(p))
        self.assertEqual(rc, 1)
        self.assertIn("still running", out)
        p.write_text(GOOD.replace("/pull/5 ", "/pulls "))          # nothing to check it against
        rc, out = self.run_cli("check", str(p))
        self.assertEqual(rc, 1)
        self.assertIn("PR URL", out)
        self.eval.clear()                                          # #5 of this repo is fine, but it is not that PR
        p.write_text(GOOD.replace("pawellinkshell/homelab/pull/5", "someone/else/pull/5"))
        rc, out = self.run_cli("check", str(p))
        self.assertEqual(rc, 1)
        self.assertIn("someone/else", out)
        other = GOOD.replace("scal PR #5. Recenzja PASS, CI zielone (commit abc1234).",
                             "włącz przełącznik.")
        p.write_text(other.replace("kliknij „Merge pull request”", "kliknij przełącznik"))
        self.assertEqual(self.run_cli("check", str(p)), (0, "ok\n"))  # not a merge ask: not asked

    def test_check_refuses_merge_ask_naming_another_pr(self):
        """A7 (review 23164258 B3): every PR the ask names needs its own URL."""
        p = Path(self.tmp.name, "draft.md")
        for name in ("scal PR #6", "scal PR-a #6", "scal PR 6", "scal #6", "scal PR nr 6",
                     "scal pawellinkshell/homelab#6",
                     "scal [PR #6](https://github.com/pawellinkshell/homelab/pull/5)",
                     "scal PR #5 i #6", "scal PR #5 i 6", "scal PR #5, 6"):
            with self.subTest(name):
                p.write_text(GOOD.replace("scal PR #5", name))
                rc, out = self.run_cli("check", str(p))
                self.assertEqual(rc, 1)
                self.assertIn("#6", out)
        both = GOOD.replace("scal PR #5", "scal PR #5 i PR #6").replace(
            "/pull/5 ", "/pull/5 i https://github.com/pawellinkshell/homelab/pull/6 ")
        for text in (GOOD, both):
            p.write_text(text)
            self.assertEqual(self.run_cli("check", str(p))[0], 0)

    def test_przebieg_run_id_is_not_a_pr_name(self):
        """HOM-1243 A1: „przebieg 7fc27ed8” is a run id, not PR #7; A2: real PR names still fail."""
        names = lambda s: [n for g in self.m.PR_NAMES.findall(s) for n in __import__("re").findall(r"\d+", g)]
        self.assertEqual(names("scal PR #5, przebieg 7fc27ed8"), ["5"])
        self.assertEqual(names("przebieg 7fc27ed8"), [])
        p = Path(self.tmp.name, "draft.md")
        p.write_text(GOOD.replace("(commit abc1234)", "(przebieg 7fc27ed8)"))
        self.assertEqual(self.run_cli("check", str(p)), (0, "ok\n"))
        self.assertEqual(names("scal PR #5 i _#1096_"), ["5", "1096"])  # B3: markdown italics
        self.assertEqual(names("scal PR #5 oraz PR: 1096"), ["5", "1096"])  # B3 round 2: PR: in a list
        for spelled in ("PR: 1096", "PR-a: 1096", "PR-em 1096"):  # B3 round 3: one label pattern for head and tail
            self.assertEqual(names("scal " + spelled), ["1096"])
            self.assertEqual(names("scal PR #5 oraz " + spelled), ["5", "1096"])
        for name in ("scal PR 1096", "scal #1096", "scal PR #5 i _#1096_", "scal PR #5 oraz PR: 1096",
                     "scal PR #5 oraz PR-a: 1096", "scal PR-em 1096", "scal PR: 1096"):
            with self.subTest(name):
                p.write_text(GOOD.replace("scal PR #5", name))
                rc, out = self.run_cli("check", str(p))
                self.assertEqual(rc, 1)
                self.assertIn("#1096", out)

    def test_pr_label_without_hyphen(self):
        """HOM-1270 A1: „PRa 1096” / „PRami 1096” are PR names, „przebieg 7fc27ed8” still is not."""
        p = Path(self.tmp.name, "draft.md")
        for name in ("scal PR #5 i PRa 1096", "scal PR #5 i PRami 1096", "scal PR #5 i PRem 1096"):
            with self.subTest(name):
                p.write_text(GOOD.replace("scal PR #5", name).replace("(commit abc1234)", "(przebieg 7fc27ed8)"))
                rc, out = self.run_cli("check", str(p))
                self.assertEqual(rc, 1)
                self.assertIn("#1096", out)
                self.assertNotIn("7fc27ed8", out)

    def test_eval_problem_states(self):
        """A7: only „not needed” and „passed” let the ask through; an open PR only."""
        m = load()
        e = m.ewaluacja_pr
        for state, ok in ((e.NIEPOTRZEBNA, True), (e.PRZESZLA, True), (e.BRAK, False),
                          (e.TRWA, False), (e.ODMOWA, False), (e.NIECZYTELNE, False)):
            with self.subTest(state), mock.patch.object(e, "glowica", return_value=("OPEN", "a" * 40)), \
                    mock.patch.object(e, "stan", return_value=e.Wynik(state, "why")):
                self.assertEqual(m.eval_problem(5) is None, ok)
        with mock.patch.object(e, "glowica", return_value=("MERGED", "a" * 40)), \
                mock.patch.object(e, "stan", side_effect=AssertionError):
            self.assertIsNone(m.eval_problem(5))
        with mock.patch.object(e, "glowica", side_effect=e.Blad("gh down")):
            self.assertIn("gh down", m.eval_problem(5))

    # --- sweep ---
    def test_sweep_new_changed_gone_without_repeats(self):
        self.issues = [issue("HOM-1", [comment("c", GOOD)]), issue("HOM-2", [])]
        self.assertEqual(self.run_cli("sweep")[1].split("\n")[:2], ["NEW HOM-1 T", "NEW HOM-2 T"])
        self.assertEqual(self.run_cli("sweep")[1], "")    # nothing repeats
        self.issues = [issue("HOM-2", [comment("d", GOOD, "2026-11-13T11:00:00Z")])]
        self.assertEqual(self.run_cli("sweep")[1].splitlines(), ["GONE HOM-1", "CHANGED HOM-2 T"])

    # --- batched notification for class C merge asks (HOM-2088) ---
    def fake_prs(self, prs):
        """PR number → (state, labels); a missing number is a GitHub error."""
        def gh(_gh, *args):
            n = int(args[1].rsplit("/", 1)[1])
            if n not in prs:
                raise self.m.ewaluacja_pr.Blad("gh down")
            return {"state": prs[n][0], "labels": [{"name": x} for x in prs[n][1]]}
        self.gh.side_effect = gh

    def test_class_c_merge_ask_is_swept_as_batched(self):  # HOM-2088 A1
        self.fake_prs({5: ("open", ["klasa:C"])})
        self.issues = [issue("HOM-1", [comment("c1", GOOD)], prio=2)]
        self.assertEqual(self.run_cli("sweep")[1], "NEW-ZBIORCZE HOM-1 T\n")
        self.assertEqual(self.run_cli("sweep")[1], "")
        self.assertIn("NEW-ZBIORCZE", self.m.PROMPT)

    def test_urgent_and_other_asks_are_swept_as_immediate(self):  # HOM-2088 A2
        self.fake_prs({5: ("open", ["klasa:C"]), 6: ("open", ["klasa:B"]), 7: ("closed", ["klasa:C"])})
        other = GOOD.replace("scal PR #5.", "wklej token.").replace("kliknij „Merge pull request”", "wklej")
        cases = {"urgent": (GOOD, 1), "not a merge": (other, 2),
                 "class B": (GOOD.replace("5", "6"), 2), "closed PR": (GOOD.replace("5", "7"), 2),
                 "GitHub down": (GOOD.replace("5", "8"), 2),
                 "fails check": (GOOD.replace("CI zielone", "testy ok"), 2),
                 "B and C": (GOOD.replace("#5.", "#5 i #6.").replace(
                     "/pull/5 ", "/pull/5 i https://github.com/pawellinkshell/homelab/pull/6 "), 2)}
        for name, (body, prio) in cases.items():
            with self.subTest(name):
                self.issues = [issue("HOM-1", [comment("c1", body)], prio=prio)]
                self.m.save_state({})
                self.assertEqual(self.run_cli("sweep")[1], "NEW HOM-1 T\n")
        self.m.save_state({})
        self.eval = {5: "no eval"}
        self.issues = [issue("HOM-1", [comment("c1", GOOD)])]
        self.assertEqual(self.run_cli("sweep")[1], "NEW HOM-1 T\n")

    def fake_send(self, error=None):
        sent = []
        channel = mock.Mock(webhook_url=lambda: ("http://ha/api/webhook/x", None),
                            send=lambda url, payload: sent.append(payload) or error)
        self.m._load_pr_pow = lambda: channel
        return sent

    def test_digest_sends_one_notice_with_list_and_links(self):  # HOM-2088 A3
        self.fake_prs({5: ("open", ["klasa:C"]), 6: ("open", ["klasa:C"]), 7: ("closed", ["klasa:C"])})
        self.issues = [issue("HOM-1", [comment("c1", GOOD)]),
                       issue("HOM-2", [comment("c2", GOOD.replace("5", "6"))]),
                       issue("HOM-3", [comment("c3", GOOD.replace("5", "7"))]),
                       issue("HOM-4", [comment("c4", GOOD)], prio=1),
                       issue("HOM-9", [])]
        sent = self.fake_send()
        self.assertEqual(self.run_cli("digest")[0], 0)
        self.assertEqual(len(sent), 1)
        self.assertIn("2", sent[0]["title"])
        for text in ("#5", "#6", "HOM-1", "HOM-2", "/pull/5", "/pull/6"):
            self.assertIn(text, sent[0]["message"])
        for text in ("HOM-3", "HOM-4", "/pull/7"):
            self.assertNotIn(text, sent[0]["message"])
        self.assertTrue(sent[0]["url"].startswith("https://github.com/pawellinkshell/homelab/pulls"))

    def test_digest_carries_the_linear_state_line(self):  # HOM-2192 A3
        self.fake_prs({5: ("open", ["klasa:C"])})
        self.issues = [issue("HOM-1", [comment("c1", GOOD)])]
        script = os.path.join(self.tmp.name, "porzadek")
        self.m.TIDY = script
        for code, line in (("print('Linear: 90 aktywnych')", "Linear: 90 aktywnych"),
                           ("raise SystemExit(1)", None), (None, None)):  # broken or missing: the notice still goes
            with self.subTest(code):
                if code:
                    with open(script, "w", encoding="utf-8") as f:
                        f.write(code)
                else:
                    os.unlink(script)
                sent = self.fake_send()
                self.assertEqual(self.run_cli("digest")[0], 0)
                self.assertIn("/pull/5", sent[0]["message"])
                self.assertEqual(sent[0]["message"].split("\n")[1:], [line] if line else [])

    def test_digest_empty_sends_nothing_and_failures_are_errors(self):  # HOM-2088 A3
        self.fake_prs({5: ("open", ["klasa:C"])})
        sent = self.fake_send()
        self.assertEqual(self.run_cli("digest")[0], 0)
        self.assertEqual(sent, [])
        self.issues = [issue("HOM-1", [comment("c1", GOOD)])]
        self.fake_send("webhook: URLError")
        self.assertNotEqual(self.run_cli("digest")[0], 0)
        self.fake_prs({})                                    # GitHub down: never a silent „nothing”
        sent = self.fake_send()
        self.assertNotEqual(self.run_cli("digest")[0], 0)
        self.assertEqual(sent, [])

    def test_batched_ask_that_stops_qualifying_is_notified_at_once(self):  # HOM-2088 A2
        prs = {5: ("open", ["klasa:C"])}
        self.fake_prs(prs)
        other = GOOD.replace("scal PR #5.", "wklej token.").replace("kliknij „Merge pull request”", "wklej")
        ask = [issue("HOM-1", [comment("c1", GOOD)])]
        changes = {"urgent": lambda: [issue("HOM-1", [comment("c1", GOOD)], prio=1)],
                   "other ask": lambda: [issue("HOM-1", [comment("c2", other)])],
                   "class B": lambda: prs.update({5: ("open", ["klasa:B"])}) or ask}
        for name, change in changes.items():
            with self.subTest(name):
                prs[5] = ("open", ["klasa:C"])
                self.m.save_state({})
                self.issues = ask
                self.assertEqual(self.run_cli("sweep")[1], "NEW-ZBIORCZE HOM-1 T\n")
                self.issues = change()
                self.assertEqual(self.run_cli("sweep")[1], "NEW HOM-1 T\n")
                self.assertEqual(self.run_cli("sweep")[1], "")

    def test_batched_ask_stays_quiet_when_merged_sent_or_github_down(self):  # HOM-2088 A1
        prs = {5: ("open", ["klasa:C"])}
        self.fake_prs(prs)
        self.issues = [issue("HOM-1", [comment("c1", GOOD)])]
        self.run_cli("sweep")
        prs.clear()                                          # GitHub down: ask again next sweep
        self.assertEqual(self.run_cli("sweep")[1], "")
        prs[5] = ("closed", ["klasa:C"])
        self.assertEqual(self.run_cli("sweep")[1], "")
        prs[5] = ("open", ["klasa:C"])
        self.fake_send()
        self.run_cli("digest")
        self.issues = [issue("HOM-1", [comment("c1", GOOD)], prio=1)]
        self.assertEqual(self.run_cli("sweep")[1], "")       # already notified by the digest

    def test_watch_reports_error_once_after_three_failures(self):
        def boom(q, v=None):
            raise self.m.Fail(3, "down")
        self.m.linear.gql = boom
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()), \
                mock.patch.object(self.m.time, "sleep", side_effect=[None, None, None, KeyboardInterrupt]):
            with self.assertRaises(KeyboardInterrupt):
                self.m.main(["watch", "--interval", "1"])
        self.assertEqual(out.getvalue().count("ERROR"), 1)

    # --- done / sessions ---
    def test_done_removes_label_comments_and_suggests_handoff(self):
        self.issues = [issue("HOM-7", [comment("c", GOOD)])]
        calls = []
        self.m.linear.main = lambda argv: calls.append(argv) or 0
        self.m.agents = lambda: []
        rc, out = self.run_cli("done", "HOM-7", "--note", "PR scalony")
        self.assertEqual(rc, 0)
        self.assertEqual(calls[0], ["update", "HOM-7", "--remove-label", "czeka-na-właściciela"])
        self.assertEqual(calls[1][:2], ["comment", "HOM-7"])
        self.assertIn("Sprawdzone w skrzynce: PR scalony", calls[1][2])
        self.assertIn(".ai/platform/engine/handoff/kod/handoff --model opus --issue HOM-7", out)
        self.assertIn("sprawdzi sesję skrzynki", out)
        self.assertIn("HOM-7", json.loads(Path(os.environ["OWNER_INBOX_STATE"]).read_text())["wake"])
        self.run_cli("woke", "HOM-7")
        self.assertEqual(json.loads(Path(os.environ["OWNER_INBOX_STATE"]).read_text())["wake"], {})

    def test_done_prefers_live_session(self):
        self.issues = [issue("HOM-7", [comment("c", GOOD)])]
        self.m.linear.main = lambda argv: 0
        self.m.agents = lambda: [{"name": "HOM-7 · impl · #2", "state": "idle"},
                                 {"name": "HOM-70 · impl · #1", "state": "working"}]
        rc, out = self.run_cli("done", "HOM-7")
        self.assertIn("SendMessage to „HOM-7 · impl · #2”", out)
        self.assertNotIn("HOM-70", out)

    def test_done_without_open_ask(self):
        self.assertIn("nie ma otwartej prośby", self.run_cli("done", "HOM-7")[1])

    def test_bad_issue_id(self):
        self.assertEqual(self.run_cli("show", "7")[0], 2)

    def test_ensure_starts_only_when_needed(self):
        started = []
        self.m.start = lambda replace=False: started.append(replace) or 0
        self.m._load_pr_pow = lambda: mock.Mock(webhook_url=lambda: ("u", None), send=lambda url, p: None)
        self.m.agents = lambda: []
        self.run_cli("ensure")
        self.assertEqual(started, [])                    # no asks: nothing to start
        self.issues = [issue("HOM-1", [comment("c", GOOD)])]
        self.m.agents = lambda: [{"name": "Właściciel · do zrobienia", "state": "idle"}]
        self.m.save_state({"watched": self.m.time.time()})
        self.run_cli("ensure")
        self.assertEqual(started, [])                    # inbox alive
        self.m.agents = lambda: [{"name": "Właściciel · do zrobienia", "state": "done"}]
        self.run_cli("ensure")
        self.assertEqual(started, [False])

    def outage(self, asks, **state):
        """A dead inbox session and `asks` open issues; returns (started, notices, run mock)."""
        self.issues = [issue("HOM-%d" % n, [comment("c%d" % n, GOOD.replace("scal PR #5", "sprawdź kopię")
                                                    .replace("Merge pull request", "OK"))]) for n in range(1, asks + 1)]
        self.m.agents = lambda: [{"name": self.m.TITLE, "state": "blocked", "id": "7e6fe350", "sessionId": "7e6fe350-1"}]
        self.m.save_state(state)
        notices = []
        self.m._load_pr_pow = lambda: mock.Mock(webhook_url=lambda: ("u", None),
                                                send=lambda url, p: notices.append(p))
        run = mock.patch.object(self.m.subprocess, "run").start()
        self.addCleanup(mock.patch.stopall)
        run.return_value = mock.Mock(returncode=0, stdout="", stderr="")
        return notices, run

    def test_ensure_replaces_a_session_that_does_not_watch(self):  # HOM-2268 A1
        now = self.m.time.time()
        _, run = self.outage(1, watched=now - 2 * 86400)
        self.assertEqual(self.run_cli("ensure")[0], 0)
        self.assertEqual([c[0][0][1] for c in run.call_args_list], ["--bg"])   # started; the old one is not stopped
        self.run_cli("ensure")
        self.assertEqual(run.call_count, 1)              # the new session gets time to come up

    def test_ensure_leaves_a_watching_blocked_session(self):  # HOM-2268 A1: `blocked` is its normal state
        notices, run = self.outage(1, watched=self.m.time.time() - 600)
        self.run_cli("ensure")
        self.assertEqual((notices, run.call_count), ([], 0))

    def test_ensure_notifies_but_does_not_pile_up_sessions(self):  # HOM-2268 A1
        notices, run = self.outage(1, started=self.m.time.time() - 2 * 3600)
        self.run_cli("ensure")
        self.run_cli("ensure")
        self.assertEqual((len(notices), run.call_count), (1, 0))

    def test_ensure_after_an_outage_sends_one_summary(self):  # HOM-2268 A3
        notices, _ = self.outage(43, seen={"HOM-1": "c1@2026-11-13T10:00:00Z"}, watched=0)
        self.run_cli("ensure")
        self.assertEqual(len(notices), 1)
        self.assertIn("42", notices[0]["title"])
        self.assertEqual(self.run_cli("sweep")[1], "")   # the new session has nothing left to push

    def test_ensure_keeps_new_asks_when_the_notice_fails(self):  # HOM-2268 A3
        _, run = self.outage(2, watched=0)
        self.m._load_pr_pow = lambda: mock.Mock(webhook_url=lambda: ("u", None), send=lambda url, p: "webhook: URLError")
        self.assertEqual(self.run_cli("ensure")[0], 3)
        self.assertEqual(run.call_count, 1)              # a dead webhook does not block the new session
        self.assertEqual(len(self.run_cli("sweep")[1].splitlines()), 2)
        self.assertIn("more than one NEW line", run.call_args[0][0][-1])   # which then sends one push, not two

    def test_watch_leaves_a_heartbeat_even_when_linear_is_down(self):  # HOM-2268 A1
        self.m.sweep = mock.Mock(side_effect=self.m.Fail(3, "down"))
        self.run_cli("watch", "--once")
        self.assertAlmostEqual(self.m.load_state()["watched"], self.m.time.time(), delta=60)

    def test_ensure_ignores_wake_only(self):
        started = []
        self.m.start = lambda replace=False: started.append(replace) or 0
        self.m.agents = lambda: []
        self.m.save_state({"wake": {"HOM-7": {"when": "x", "next": ["NEXT: a"]}}})
        self.run_cli("ensure")
        self.assertEqual(started, [])

    def test_empty_list_still_shows_pending_wake(self):
        self.m.save_state({"wake": {"HOM-7": {"when": "x", "next": ["NEXT: .ai/platform/engine/handoff/kod/handoff x"]}}})
        rc, out = self.run_cli("list")
        self.assertIn("nic", out)
        self.assertIn("<!-- agent -->", out)
        self.assertIn("AGENT: still to wake HOM-7: NEXT: .ai/platform/engine/handoff/kod/handoff x", out)

    def test_handoff_line_is_shell_quoted(self):
        import shlex
        evil = GOOD.replace("sprawdzi sesję skrzynki.", "uruchomi `rm -rf x` i $(touch y); 'q'")
        self.issues = [issue("HOM-7", [comment("c", evil)])]
        self.m.linear.main = lambda argv: 0
        self.m.agents = lambda: []
        rc, out = self.run_cli("done", "HOM-7")
        line = [x for x in out.splitlines() if x.startswith("NEXT: .ai/platform/engine/handoff/kod/handoff")][0]
        argv = shlex.split(line[len("NEXT: "):])
        self.assertEqual(argv[:7], [".ai/platform/engine/handoff/kod/handoff", "--model", "opus", "--issue", "HOM-7",
                                    "--domain", "impl"])
        self.assertEqual(len(argv), 8)                   # the whole prompt is one argument
        self.assertIn("`rm -rf x` i $(touch y); 'q'", argv[7])
        self.assertNotIn('"', line.split("impl", 1)[1][:2])   # single-quoted, no command substitution

    def test_show_counts_toward_restart_under_agent_marker(self):
        self.issues = [issue("HOM-1", [comment("c", GOOD)])]
        self.m.agents_is_inbox = lambda: True
        self.m.save_state({"renders": self.m.RESTART_AFTER - 1})
        rc, out = self.run_cli("show", "HOM-1")
        self.assertIn("<!-- agent -->\nRESTART:", out)
        self.assertLess(out.index("<!-- agent -->"), out.index("RESTART:"))

    def test_start_runs_claude_bg_with_title_and_model(self):
        self.m.agents = lambda: []
        with mock.patch.object(self.m.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="backgrounded · ab12", stderr="")
            rc, out = self.run_cli("start")
        cmd = run.call_args[0][0]
        self.assertEqual(rc, 0)
        self.assertIn("--bg", cmd)
        self.assertEqual(cmd[cmd.index("--name") + 1], "Właściciel · do zrobienia")
        self.assertEqual(cmd[cmd.index("--model") + 1], "sonnet")
        self.assertIn("PushNotification", cmd[-1])
        # HOM-467: the session starts in the main checkout, not in the worktree the timer uses.
        self.assertEqual(run.call_args[1]["cwd"], self.m.MAIN)
        self.assertEqual(self.m.MAIN, Path.home() / "homelab")


if __name__ == "__main__":
    unittest.main()
