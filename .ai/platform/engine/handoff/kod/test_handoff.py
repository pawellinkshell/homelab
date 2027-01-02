#!/usr/bin/env python3
"""Tests for .ai/platform/engine/handoff/kod/handoff with a fake `claude` binary (HOM-85, HOM-218)."""
import datetime as dt
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HANDOFF = Path(__file__).resolve().with_name("handoff")

FAKE_CLAUDE = """#!/bin/sh
case "$1" in
  --bg) echo "$@" >> "$FAKE_ARGS"; [ -n "$FAKE_FAIL" ] && exit 1; echo "backgrounded · abc123" ;;
  agents) cat "$FAKE_AGENTS" 2>/dev/null || echo "[]" ;;
  logs) printf '\\033[38m/rc active\\033[39m https://claude.ai/code/session_01XYZ\\n' ;;
esac
"""

FAKE_GIT = """#!/bin/sh
[ -n "$FAKE_GIT_FAIL" ] && exit 128
if [ "$1" = worktree ]; then cat "$FAKE_WORKTREES" 2>/dev/null; exit 0; fi
cat "$FAKE_HEADS" 2>/dev/null
exit 0
"""

# Linear CLI stand-in (HOM-343): answer from $FAKE_LINEAR, or fail like the real one.
FAKE_LINEAR = """#!/bin/sh
[ -f "$FAKE_LINEAR" ] || { echo "linear: no key file" >&2; exit 4; }
cat "$FAKE_LINEAR"
"""


def literal(path, var):
    """Value of a top-level literal assignment, read without running the file."""
    import ast
    for node in ast.parse(Path(path).read_text()).body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == var for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"{var} not found in {path}")


def ledger(path):
    """Events written to the HOM-379 ledger during a test."""
    p = Path(path)
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(_mkdtemp())
        fake = self.tmp / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        git = self.tmp / "git"
        git.write_text(FAKE_GIT)
        git.chmod(0o755)
        lin = self.tmp / "linear"
        lin.write_text(FAKE_LINEAR)
        lin.chmod(0o755)
        (self.tmp / "mem").mkdir()
        self.env = {**os.environ,
                    "HANDOFF_CLAUDE": str(fake),
                    "HANDOFF_GIT": str(git),
                    "FAKE_HEADS": str(self.tmp / "heads"),
                    "FAKE_WORKTREES": str(self.tmp / "worktrees"),
                    "HANDOFF_LINEAR": str(lin),
                    "FAKE_LINEAR": str(self.tmp / "linear.json"),
                    "HANDOFF_MEMORY_DIR": str(self.tmp / "mem"),
                    "KONTEKST_MEMORY_DIR": str(self.tmp / "agents"),  # HOM-514, created per test
                    "HANDOFF_DISABLED_FILE": str(self.tmp / "disabled"),
                    "HANDOFF_LOG": str(self.tmp / "log.jsonl"),
                    "HANDOFF_DAILY_LIMIT": "2",
                    "FAKE_ARGS": str(self.tmp / "args"),
                    "FAKE_AGENTS": str(self.tmp / "agents.json"),
                    "HANDOFF_USAGE_FILE": str(self.tmp / "usage.json"),
                    "LIMIT_GUARD_STATE": str(self.tmp / "lg"),
                    "LIMIT_GUARD_LOG": str(self.tmp / "lg/decisions.jsonl"),
                    "ZDARZENIA_PLIK": str(self.tmp / "zdarzenia.jsonl"),
                    "CLAUDE_CODE_SESSION_ID": "me000000-0000"}

    def test_sprzataj_runs_before_start(self):
        """HOM-648 A1: handoff cleans the issue's finished worktrees and branches first."""
        fake = self.tmp / "sprzataj"
        fake.write_text("#!/bin/sh\necho \"$@\" > \"$FAKE_SPRZ\"\n"
                        "echo 'worktree  /w/x: zostaw: brudny'\necho 'sprzataj zadanie HOM-82: ok'\n")
        fake.chmod(0o755)
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests",
                       HANDOFF_SPRZATAJ=str(fake), FAKE_SPRZ=str(self.tmp / "sprz"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.tmp / "sprz").read_text().split(), ["zadanie", "HOM-82", "--wykonaj"])
        self.assertIn("sprzataj zadanie HOM-82: ok", r.stderr)
        self.assertIn("zostaw: brudny", r.stderr)

    def test_fresh_start_names_branch(self):
        """HOM-648 A4: the first session gets a hom-xx-<slug> branch, not worktree-*."""
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 0, r.stderr)
        args = (self.tmp / "args").read_text()
        self.assertIn("-b hom-82-<slug> origin/main", args)
        # absolute path under the main checkout, never nested in the caller's worktree
        common = subprocess.run(["git", "-C", str(Path(HANDOFF).resolve().parent), "rev-parse",
                                 "--path-format=absolute", "--git-common-dir"],
                                capture_output=True, text=True).stdout.strip()
        main = str(Path(common).parent)
        self.assertIn(f"git -C {main} worktree add {main}/.claude/worktrees/hom-82 ", args)

    def run_h(self, *args, **env):
        return subprocess.run([str(HANDOFF), *args], capture_output=True, text=True,
                              env={**self.env, **env})

    def log(self):
        p = self.tmp / "log.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def test_starts_session_and_logs_url(self):
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["id"], "abc123")
        self.assertEqual(out["url"], "https://claude.ai/code/session_01XYZ")
        self.assertEqual(out["name"], "HOM-82 · impl · #1")
        args = (self.tmp / "args").read_text()
        self.assertIn("--remote-control", args)
        self.assertIn("--name HOM-82 · impl · #1", args)  # sets the claude.ai title
        self.assertIn("--permission-mode auto", args)
        # preamble: identity first, names the parent, no stale HOM-85 reference
        prompt = args.split("--model opus ", 1)[1]
        self.assertTrue(prompt.startswith("Session HOM-82 · impl · #1: impl work on HOM-82"))
        self.assertIn("interactive session me000000", prompt)
        self.assertNotIn("HOM-85", prompt)
        e = self.log()[0]
        self.assertEqual(e["result"], "started")
        self.assertEqual((e["domain"], e["seq"], e["parent"]), ("impl", 1, "me000000-0000"))
        self.assertEqual(e["session"], "abc123")  # not in `claude agents`: short id
        [z] = ledger(self.tmp / "zdarzenia.jsonl")  # HOM-379
        self.assertEqual((z["type"], z["issue"], z["session"], z["source"]),
                         ("RUN_STARTED", "HOM-82", "abc123", "handoff"))
        self.assertEqual((z["data"]["parent"], z["data"]["model"], z["data"]["seq"]),
                         ("me000000-0000", "opus", 1))

    def test_role_file_and_prompt_line(self):
        # HOM-395: --rola writes the job role file the action matrix hook reads
        r = self.run_h("--issue", "HOM-82", "--rola", "poczta", "Continue HOM-82: PR 2 deploy manifests",
                       HANDOFF_JOBS_DIR=str(self.tmp / "jobs"))
        self.assertEqual(r.returncode, 0, r.stderr)
        role = json.loads((self.tmp / "jobs/abc123/rola").read_text())
        self.assertEqual(role, {"rola": "poczta", "zadanie": "HOM-82"})
        self.assertIn("Role: poczta (HOM-395)", self.prompt_of())

    def test_unknown_role_refused(self):
        r = self.run_h("--issue", "HOM-82", "--rola", "nieznana", "Continue HOM-82: PR 2 deploy manifests",
                       HANDOFF_JOBS_DIR=str(self.tmp / "jobs"))
        self.assertEqual(r.returncode, 2)
        self.assertIn("HOM-395", r.stderr)
        for p in (".ai/modules/nieznana/agent/agent.yaml", ".ai/platform/services/nieznana/agent/agent.yaml",
                  ".ai/domains/nieznana/domena.yaml"):  # HOM-993: every place a role can live
            self.assertIn(p, r.stderr)
        self.assertFalse((self.tmp / "args").exists())

    def test_run_cause_is_parent_run_or_env(self):  # HOM-404
        pid = "11111111-2222-4333-8444-555555555555"
        parent = {"v": 1, "id": pid, "ts": "2026-11-23T01:00:00+01:00", "type": "RUN_STARTED",
                  "issue": "HOM-82", "session": "p1", "source": "handoff", "przyczyna": None,
                  "data": {"session_uuid": "me000000-0000"}}
        (self.tmp / "zdarzenia.jsonl").write_text(json.dumps(parent) + "\n")
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 0, r.stderr)
        z = ledger(self.tmp / "zdarzenia.jsonl")[-1]
        self.assertEqual((z["przyczyna"], z["klucz"]), (pid, "RUN_STARTED:session=abc123"))
        # an explicit cause (pr-powiadomienia: the red CI) wins; the same session is not
        # recorded twice (idempotency key), so start from an empty ledger
        (self.tmp / "zdarzenia.jsonl").write_text("")
        cid = "99999999-2222-4333-8444-555555555555"
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests",
                       ZDARZENIE_PRZYCZYNA=cid)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(ledger(self.tmp / "zdarzenia.jsonl")[-1]["przyczyna"], cid)

    def test_ledger_failure_does_not_break_start(self):
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests",
                       ZDARZENIA_PLIK="/proc/nope/zdarzenia.jsonl")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("handoff: ledger RUN_STARTED", r.stderr)
        self.assertEqual(self.log()[0]["result"], "started")

    def prompt_of(self, n=1):
        """Prompt passed to the n-th `claude --bg` call."""
        calls = (self.tmp / "args").read_text().split("--bg ")[1:]  # the prompt has blank lines
        return calls[n - 1].split("--model opus ", 1)[1].rstrip("\n")

    def test_preamble_first_session_starts_fresh(self):
        # HOM-222: #1 without a branch has nothing to resume
        self.assertEqual(self.run_h("--issue", "HOM-82", "Implement HOM-82 now").returncode, 0)
        p = self.prompt_of()
        self.assertIn("First session on HOM-82: no checkpoint and no branch yet.", p)
        self.assertIn(".claude/worktrees/hom-82", p)
        self.assertNotIn("Resume", p)
        # scope, explicit model of the next handoff, limit-guard stages, owner asks
        self.assertIn("Other issues: comments only, and only where this prompt asks", p)
        self.assertIn("--model <opus|sonnet> --issue HOM-82 --domain <kind>", p)
        self.assertIn("(plan, implement, tests, pr, ci, review, merge, deploy, done)", p)
        self.assertIn("„Dla właściciela”", p)
        self.assertTrue(p.endswith("Implement HOM-82 now"))

    def test_preamble_resumes_from_issue_branch(self):
        (self.tmp / "heads").write_text(
            "a1\trefs/heads/main\n"
            "b2\trefs/heads/pawellinkshell/hom-82-deploy\n"
            "c3\trefs/heads/hom-820-other\n")
        self.assertEqual(self.run_h("--issue", "HOM-82", "--domain", "ci",
                                    "Fix CI of the HOM-82 PR").returncode, 0)
        p = self.prompt_of()
        self.assertIn("Resume from the checkpoint", p)
        self.assertIn("branch pawellinkshell/hom-82-deploy (", p)
        self.assertNotIn("hom-820", p)  # HOM-820 is another issue
        self.assertNotIn("First session", p)

    def test_preamble_second_session_without_branch(self):
        self.run_h("--issue", "HOM-82", "--domain", "research", "Research HOM-82 options")
        self.run_h("--issue", "HOM-82", "Implement HOM-82 from the research")
        p = self.prompt_of(2)
        self.assertIn("Resume from the checkpoint", p)
        self.assertIn("no branch is pushed yet", p)

    def test_preamble_when_git_fails_names_both_ways(self):
        self.assertEqual(self.run_h("--issue", "HOM-82", "Implement HOM-82 now",
                                    FAKE_GIT_FAIL="1").returncode, 0)
        p = self.prompt_of()
        self.assertIn("If a branch for HOM-82 exists, resume from the checkpoint", p)
        self.assertIn("otherwise: Start from the issue", p)
        # #2+ always resumes from the checkpoint, branch or not
        self.run_h("--issue", "HOM-82", "--domain", "ci", "Fix CI of the HOM-82 PR", FAKE_GIT_FAIL="1")
        p = self.prompt_of(2)
        self.assertIn("Resume from the checkpoint", p)
        self.assertIn("the branch of HOM-82 if one is pushed", p)

    def linear_answer(self, comments, description="## Cel\n\nTaniej."):
        nodes = [{"createdAt": ts, "body": b, "user": {"name": "agent"}} for ts, b in comments]
        (self.tmp / "linear.json").write_text(json.dumps({"issue": {
            "title": "Tańszy start", "description": description,
            "state": {"name": "In Progress"}, "comments": {"nodes": nodes}}}))

    def test_issue_state_first_session(self):
        # HOM-343: the new session gets the issue state instead of fetching it
        self.linear_answer([])
        (self.tmp / "mem" / "hom-82-deploy.md").write_text("x")
        (self.tmp / "mem" / "hom-820-other.md").write_text("HOM-820")
        (self.tmp / "mem" / "MEMORY.md").write_text("HOM-82")
        self.assertEqual(self.run_h("--issue", "HOM-82", "Implement HOM-82 now").returncode, 0)
        p = self.prompt_of()
        self.assertIn("Issue state, collected by handoff", p)
        self.assertIn("do not fetch it again", p)
        self.assertIn("- Linear: HOM-82 „Tańszy start”, status In Progress.", p)
        self.assertIn("- Description:\n  > ## Cel\n  >\n  > Taniej.", p)
        self.assertIn("- Comments: none.", p)
        self.assertIn("hom-82-deploy.md", p)
        self.assertNotIn("hom-820", p)
        self.assertNotIn("MEMORY.md", p)
        self.assertIn("- Branch: none pushed.", p)
        self.assertTrue(p.endswith("\n\nImplement HOM-82 now"))

    def test_issue_state_names_the_app_author(self):
        # HOM-623 A4: a comment of the OAuth app has botActor, no user
        self.linear_answer([("2026-12-27T10:00:00Z", "Checkpoint")])
        d = json.loads((self.tmp / "linear.json").read_text())
        d["issue"]["comments"]["nodes"][0].update(
            user=None, botActor={"name": "Agenci homelab", "userDisplayName": "Sesja"})
        (self.tmp / "linear.json").write_text(json.dumps(d))
        self.assertEqual(self.run_h("--issue", "HOM-82", "Implement HOM-82 now").returncode, 0)
        self.assertIn("2026-12-27 10:00, Sesja (via Agenci homelab))", self.prompt_of())

    def test_issue_state_resume(self):
        self.linear_answer([
            ("2026-11-17T10:00:00Z", "Checkpoint 1"),
            ("2026-11-17T12:00:00Z", "Checkpoint 2: PR #9 green " + "x" * 3000),
            ("2026-11-17T13:00:00Z", "**Dla właściciela**\n**Co:** merge"),
        ])
        (self.tmp / "mem" / "notes.md").write_text("see HOM-82 for PR 9")
        (self.tmp / "heads").write_text("b2\trefs/heads/hom-82-deploy\n")
        (self.tmp / "worktrees").write_text(
            "worktree /r\nHEAD 1\nbranch refs/heads/main\n\n"
            "worktree /r/.claude/worktrees/hom-82\nHEAD 2\nbranch refs/heads/hom-82-deploy\n")
        self.run_h("--issue", "HOM-82", "--domain", "research", "Research HOM-82 options")
        self.run_h("--issue", "HOM-82", "--domain", "ci", "Fix CI of the HOM-82 PR")
        p = self.prompt_of(2)
        self.assertIn("Last comment (2026-11-17 12:00, agent):\n  > Checkpoint 2: PR #9", p)
        self.assertIn("(trimmed, ", p)
        self.assertLess(len(p), 4500)
        self.assertNotIn("Checkpoint 1", p)
        self.assertNotIn("- Description", p)  # only the first session gets it
        self.assertIn("Open owner ask since 2026-11-17", p)
        self.assertIn("- Memory file: " + str(self.tmp / "mem" / "notes.md"), p)
        self.assertIn("- Branch: hom-82-deploy.", p)
        self.assertIn("- Worktree: /r/.claude/worktrees/hom-82 (hom-82-deploy).", p)

    def write_ledger(self, *events):
        (self.tmp / "zdarzenia.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events))

    def ev(self, n, etype, ts, **data):
        return {"v": 1, "id": "%08d-2222-4333-8444-555555555555" % n, "ts": ts, "type": etype,
                "issue": "HOM-82", "session": None, "source": "t", "przyczyna": None, "data": data}

    def test_issue_state_names_last_good_state(self):  # HOM-396
        self.run_h("--issue", "HOM-82", "Implement HOM-82 now")
        self.assertIn("- Last good state: none in the ledger yet.", self.prompt_of())
        self.write_ledger(self.ev(1, "REVIEW_PASS", "2026-11-23T10:00:00+01:00", pr=9, run="r",
                                  sha="abcdef1234567890"),
                          self.ev(2, "REVIEW_FAIL", "2026-11-23T11:00:00+01:00", pr=9, run="r2",
                                  sha="fff"))
        self.run_h("--issue", "HOM-82", "--domain", "ci", "Fix CI of the HOM-82 PR")
        p = self.prompt_of(2)
        self.assertIn("- Last good state (ledger): REVIEW_PASS 2026-11-23 10:00 sha abcdef123456 PR #9 "
                      "(event 00000001-", p)
        self.assertIn("git log --oneline abcdef123456..HEAD", p)
        self.assertNotIn("Replay from", p)

    def test_replay_from_chosen_event(self):  # HOM-396 --od
        plan = self.ev(3, "execution.stage.reached", "2026-11-23T09:00:00+01:00", stage="plan",
                       sha="1234567abcdef", branch="hom-82-x")
        good = self.ev(4, "PR_MERGED", "2026-11-23T10:00:00+01:00", pr=9, sha="9999999aaaa")
        self.write_ledger(plan, good)
        r = self.run_h("--issue", "HOM-82", "--od", "execution.stage.reached stage=plan",
                       "Redo the plan of HOM-82 without the DB change")
        self.assertEqual(r.returncode, 0, r.stderr)
        p = self.prompt_of()
        self.assertIn("Replay from ledger event execution.stage.reached 2026-11-23 09:00 stage plan "
                      "sha 1234567abcde branch hom-82-x", p)
        self.assertIn("git restore --source=1234567abcdef --staged --worktree :/", p)
        self.assertIn("no force-push", p)
        self.assertTrue(p.endswith("Redo the plan of HOM-82 without the DB change"))
        z = ledger(self.tmp / "zdarzenia.jsonl")[-1]
        self.assertEqual((z["type"], z["przyczyna"], z["data"]["od"], z["data"]["od_sha"]),
                         ("RUN_STARTED", plan["id"], plan["id"], "1234567abcdef"))
        self.assertEqual(self.log()[-1]["od"], plan["id"])
        # unknown point or bad selector: usage error, nothing started
        n = len(self.log())
        self.assertEqual(self.run_h("--issue", "HOM-82", "--od", "execution.stage.reached stage=pr",
                                    "Redo HOM-82 from the PR stage").returncode, 2)
        self.assertEqual(self.run_h("--issue", "HOM-82", "--od", "NOPE",
                                    "Redo HOM-82 from the PR stage").returncode, 2)
        self.assertEqual(len(self.log()), n)

    def test_bounded_context_from_label(self):
        # HOM-381: label Obszar/paperless → service folder in the prompt, other MCP denied
        (self.tmp / "agents").mkdir()
        (self.tmp / "agents" / "paperless.md").write_text("trap: consume/poczta must exist\n")
        self.linear_answer([])
        d = json.loads((self.tmp / "linear.json").read_text())
        d["issue"]["labels"] = {"nodes": [{"name": "paperless", "parent": {"name": "Obszar"}},
                                          {"name": "Bug", "parent": None}]}
        (self.tmp / "linear.json").write_text(json.dumps(d))
        self.assertEqual(self.run_h("--issue", "HOM-82", "Implement HOM-82 now").returncode, 0)
        p = self.prompt_of()
        self.assertIn("Bounded Context (HOM-381): Obszar/paperless → service `paperless`", p)
        self.assertIn("--- .ai/modules/paperless/card.md ---", p)  # HOM-928: module agent.yaml wins
        self.assertIn("- Never: read or print .env", p)
        self.assertTrue(p.endswith("--- end of Bounded Context (HOM-381) ---\n\nImplement HOM-82 now"))
        args = (self.tmp / "args").read_text()
        self.assertIn("--disallowedTools mcp__przegladarka", args)
        self.assertNotIn("mcp__paperless", args)
        self.assertLess(args.index("--disallowedTools"), args.index("--model opus"))
        self.assertEqual(self.log()[-1]["context"], ["service:paperless"])
        # HOM-514: a service agent gets its own memory, not the global MEMORY.md
        self.assertIn("--- agent memory (HOM-514) ---", p)
        self.assertIn('--settings {"autoMemoryEnabled": false}', args)
        self.assertLess(args.index("--settings"), args.index("--model opus"))
        self.assertIn("trap: consume/poczta must exist", p)

    def test_no_memory_dir_keeps_global_memory(self):
        # HOM-514 review: without the agent memory dir, the block has no memory part and
        # the session keeps the global MEMORY.md (no --settings)
        self.linear_answer([], description="Obszar: paperless\n")
        self.run_h("--issue", "HOM-82", "Implement HOM-82 now")
        self.assertIn("service `paperless`", self.prompt_of())
        self.assertNotIn("agent memory", self.prompt_of())
        self.assertNotIn("--settings", (self.tmp / "args").read_text())

    def test_bounded_context_from_description_and_none(self):
        self.linear_answer([], description="Opis\nObszar: smart-home\n")
        self.run_h("--issue", "HOM-82", "Implement HOM-82 now")
        p = self.prompt_of()
        self.assertIn("Obszar/smart-home → domain `home`", p)
        self.assertIn("--disallowedTools mcp__paperless mcp__przegladarka", (self.tmp / "args").read_text())
        self.assertNotIn("--settings", (self.tmp / "args").read_text())  # domain: global memory stays
        self.linear_answer([])
        self.run_h("--issue", "HOM-83", "Implement HOM-83 now")
        self.assertNotIn("Bounded Context", self.prompt_of(2))
        self.assertEqual((self.tmp / "args").read_text().count("--disallowedTools"), 1)

    def test_bounded_context_candidates(self):
        # HOM-514: several agents fit → the session is told and the log lists them
        self.linear_answer([], description="Zmiana .ai/modules/paperless/kod/a i .ai/modules/firefly/kod/b\n")
        self.run_h("--issue", "HOM-82", "Implement HOM-82 now")
        self.assertIn("several agents fit this task (firefly, paperless)", self.prompt_of())
        self.assertEqual(self.log()[-1]["context"], ["candidates:firefly", "candidates:paperless"])
        self.assertNotIn("--settings", (self.tmp / "args").read_text())

    def test_issue_state_when_linear_fails(self):
        # no answer file: the fake CLI fails; the handoff still starts
        r = self.run_h("--issue", "HOM-82", "Implement HOM-82 now")
        self.assertEqual(r.returncode, 0, r.stderr)
        p = self.prompt_of()
        self.assertIn("- Linear: unavailable (linear: no key file); read the issue", p)
        self.assertIn("- Memory file: none for HOM-82 yet.", p)

    def test_stages_match_limit_guard(self):
        guard = literal(next(p for p in HANDOFF.resolve().parents if (p / ".ai").is_dir()) / ".claude/hooks/limit-guard.py", "STAGES")
        self.assertEqual(literal(HANDOFF, "STAGES"), tuple(guard))

    def test_issue_required(self):
        r = self.run_h("Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--issue", r.stderr)
        self.assertFalse((self.tmp / "args").exists())

    def test_domain_and_sequence(self):
        self.assertEqual(self.run_h("--issue", "HOM-82", "--domain", "ci",
                                    "Fix CI of PR 2 for HOM-82 now").returncode, 0)
        self.assertEqual(self.run_h("--issue", "HOM-82", "--domain", "deploy",
                                    "Deploy PR 2 for HOM-82 to CT 101").returncode, 0)
        names = [e["name"] for e in self.log()]
        self.assertEqual(names, ["HOM-82 · ci · #1", "HOM-82 · deploy · #2"])
        r = self.run_h("--issue", "HOM-82", "--domain", "testing", "Some prompt long enough here")
        self.assertEqual(r.returncode, 2)
        # failed starts do not take a number
        self.run_h("--issue", "HOM-90", "Continue HOM-90: first unit here", FAKE_FAIL="1")
        self.run_h("--issue", "HOM-90", "Continue HOM-90: first unit here",
                   HANDOFF_DAILY_LIMIT="9")
        self.assertEqual(self.log()[-1]["name"], "HOM-90 · impl · #1")

    def test_lineage_and_tree(self):
        self.agents({"id": "abc123", "sessionId": "abc123-full", "kind": "background",
                     "state": "working"})
        self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests",
                   HANDOFF_DAILY_LIMIT="9")
        self.assertEqual(self.log()[0]["session"], "abc123-full")
        # the child hands off: it is the parent of the next session
        self.agents()
        r = self.run_h("--issue", "HOM-82", "--domain", "review", "Run pr-review for HOM-82 PR 2",
                       CLAUDE_CODE_SESSION_ID="abc123-full", HANDOFF_DAILY_LIMIT="9")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.log()[1]["parent"], "abc123-full")
        self.assertIn("from session HOM-82 · impl · #1 (abc123-f)",
                      (self.tmp / "args").read_text())
        t = self.run_h("--tree", "HOM-82")
        self.assertEqual(t.returncode, 0, t.stderr)
        lines = t.stdout.splitlines()
        self.assertEqual(lines[0], "HOM-82")
        self.assertIn("from session me000000", lines[1])
        self.assertIn("└─ HOM-82 · impl · #1  abc123  closed", lines[2])
        self.assertTrue(lines[3].startswith("      └─ HOM-82 · review · #2"))
        self.assertIn("no sessions", self.run_h("--tree", "HOM-1").stdout)
        self.assertEqual(self.run_h("--tree", "x; rm").returncode, 2)

    def test_duplicate_issue(self):
        self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "idle"})
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 3 the rest of it")
        self.assertEqual(r.returncode, 8)
        # names the session, its state and the next move
        self.assertIn("HOM-82 · impl · #1 (abc123) is idle", r.stderr)
        self.assertIn("claude logs abc123", r.stderr)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background",
                     "state": "working", "name": "HOM-82 · impl · #1"})
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 3 the rest of it")
        self.assertEqual(r.returncode, 8)  # checked before "busy" (6)
        self.assertIn("is working: send it your next step (SendMessage", r.stderr)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "blocked"})
        self.assertIn("czeka-na-właściciela", self.run_h("--check", "--issue", "HOM-82").stderr)
        self.assertEqual(self.run_h("--check", "--issue", "HOM-82").returncode, 8)
        # another issue is fine (the session is idle, not busy)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "idle"})
        self.assertEqual(self.run_h("--check", "--issue", "HOM-83").returncode, 0)
        # finished or the caller itself: no duplicate
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "done"})
        self.assertEqual(self.run_h("--check", "--issue", "HOM-82").returncode, 0)
        self.agents({"id": "abc123", "sessionId": "me000000-0000-x", "kind": "background",
                     "state": "working"})
        self.assertEqual(self.run_h("--check", "--issue", "HOM-82").returncode, 0)

    def test_model_flag(self):
        r = self.run_h("--issue", "HOM-95", "--model", "sonnet", "Continue HOM-95: docs page for model routing")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--model sonnet", (self.tmp / "args").read_text())
        self.assertEqual(self.log()[0]["model"], "sonnet")
        r = self.run_h("--issue", "HOM-95", "--model", "gpt", "Continue HOM-95: docs page for model routing")
        self.assertEqual(r.returncode, 2)

    def test_opus_by_default(self):
        # HOM-178: never rely on the CLI default model
        self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertIn("--model opus", (self.tmp / "args").read_text())
        self.assertEqual(self.log()[0]["model"], "opus")

    def test_kill_switch(self):
        (self.tmp / "disabled").touch()
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 3)
        self.assertFalse((self.tmp / "args").exists())

    def test_daily_limit(self):
        for _ in range(2):
            self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(self.run_h("--check").returncode, 4)

    def test_daily_limit_boundary(self):
        """HOM-551: `n >= HANDOFF_DAILY_LIMIT` → 4; one under passes, equal and one over stop."""
        for _ in range(2):
            self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        for limit, code in (("3", 0), ("2", 4), ("1", 4)):
            with self.subTest(limit=limit):
                self.assertEqual(self.run_h("--check", HANDOFF_DAILY_LIMIT=limit).returncode, code)

    def test_on_demand_skips_daily_limit(self):
        """HOM-774: the owner asked (--on-demand) → no daily limit; --urgent alone still stops at 4."""
        for _ in range(2):
            self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        self.assertEqual(self.run_h("--check", "--urgent").returncode, 4)
        self.assertEqual(self.run_h("--check", "--on-demand").returncode, 0)
        r = self.run_h("--on-demand", "--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 0, r.stderr)

    def started_today(self, n):
        """n sessions in today's log: one real start, its entry repeated."""
        log = self.tmp / "log.jsonl"
        self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        line = [x for x in log.read_text().splitlines() if x][-1]
        log.write_text((line + "\n") * n)

    def test_on_demand_has_a_backstop(self):
        """HOM-774, HOM-783: --on-demand passes the daily limit of 10 and stops at 30."""
        for n, code in ((29, 0), (30, 4), (31, 4)):
            with self.subTest(n=n):
                (self.tmp / "log.jsonl").unlink(missing_ok=True)
                self.started_today(n)
                r = self.run_h("--check", "--on-demand", HANDOFF_DAILY_LIMIT="10")
                self.assertEqual(r.returncode, code, r.stderr)
                self.assertEqual(self.run_h("--check", HANDOFF_DAILY_LIMIT="10").returncode, 4)

    def test_on_demand_never_lowers_the_daily_limit(self):
        """HOM-783 A1: handoff-par sets the daily limit 100; --on-demand stops there, not at 30."""
        for n, code in ((30, 0), (99, 0), (100, 4), (101, 4)):
            with self.subTest(n=n):
                (self.tmp / "log.jsonl").unlink(missing_ok=True)
                self.started_today(n)
                r = self.run_h("--check", "--on-demand", HANDOFF_DAILY_LIMIT="100")
                self.assertEqual(r.returncode, code, r.stderr)

    def test_on_demand_backstop_ignores_the_environment(self):
        """HOM-783 A2: the caller cannot raise the backstop with HANDOFF_ON_DEMAND_LIMIT."""
        self.started_today(30)
        r = self.run_h("--check", "--on-demand", HANDOFF_DAILY_LIMIT="10", HANDOFF_ON_DEMAND_LIMIT="100")
        self.assertEqual(r.returncode, 4)

    def test_bad_input(self):
        self.assertEqual(self.run_h("too short").returncode, 2)
        self.assertEqual(self.run_h("--issue", "rm -rf /", "Continue HOM-82: PR 2 deploy").returncode, 2)
        self.assertFalse((self.tmp / "args").exists())

    def test_failed_start_not_counted(self):
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests", FAKE_FAIL="1")
        self.assertEqual(r.returncode, 5)
        self.assertEqual(self.log()[0]["result"], "failed")
        self.assertEqual(self.run_h("--check").returncode, 0)

    def agents(self, *rows):
        (self.tmp / "agents.json").write_text(json.dumps(list(rows)))

    def test_one_background_session_at_a_time(self):
        self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "working"})
        r = self.run_h("--issue", "HOM-83", "Continue HOM-83: next unit of work here")
        self.assertEqual(r.returncode, 6)
        self.assertIn("abc123", r.stderr)
        # blocked counts too; idle or done does not
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "blocked"})
        self.assertEqual(self.run_h("--check").returncode, 6)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "done"})
        self.assertEqual(self.run_h("--check").returncode, 0)
        # the calling session itself never blocks its own handoff
        self.agents({"id": "abc123", "sessionId": "me000000-0000-x", "kind": "background", "state": "working"})
        self.assertEqual(self.run_h("--check").returncode, 0)
        # sessions not started by handoff are ignored
        self.agents({"id": "zzz999", "sessionId": "zzz", "kind": "background", "state": "working"})
        self.assertEqual(self.run_h("--check").returncode, 0)

    def test_blocked_session_of_done_issue_does_not_count(self):
        # HOM-1541 A2: a dead `blocked` record of a Done issue refused every handoff
        self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        self.linear_answer([])
        answer = self.tmp / "linear.json"
        answer.write_text(answer.read_text().replace("In Progress", "Done"))
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "blocked"})
        r = self.run_h("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("abc123", r.stderr)
        self.assertIn("HOM-82", r.stderr)
        # a working session counts whatever the issue says
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "working"})
        self.assertEqual(self.run_h("--check").returncode, 6)

    def test_stuck_session_is_named_in_the_message(self):
        # HOM-2319 A4: 1acfe352 stayed `working` for days after a hook erased its notification
        self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        job = self.tmp / "jobs/abc123"
        job.mkdir(parents=True)
        row = {"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "working"}

        def check(hours, *args, tasks=0, **extra):
            at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
            (job / "state.json").write_text(json.dumps({
                "updatedAt": at.isoformat().replace("+00:00", "Z"), "inFlight": {"tasks": tasks}}))
            self.agents({**row, **extra})
            return self.run_h(*(args or ("--check",)), HANDOFF_JOBS_DIR=str(self.tmp / "jobs"))

        for extra, process in (({}, "no process"), ({"pid": 7, "status": "idle"}, "process 7 idle")):
            r = check(50, **extra)
            self.assertEqual(r.returncode, 6)  # only the message changes
            self.assertIn("abc123 looks stuck", r.stderr)
            self.assertIn(process, r.stderr)
            self.assertIn("50 h", r.stderr)
        # the same issue (exit 8) says it too
        r = check(50, "--issue", "HOM-82", "Continue HOM-82: PR 3 after the deploy")
        self.assertEqual(r.returncode, 8)
        self.assertIn("abc123 looks stuck", r.stderr)
        # a short pause, a long background task, a turn in progress, a waiting approval: not stuck
        for r in (check(3, pid=7, status="idle"), check(50, pid=7, status="idle", tasks=1),
                  check(50, pid=7, status="busy"), check(50, state="blocked")):
            self.assertEqual(r.returncode, 6)
            self.assertNotIn("stuck", r.stderr)
        (job / "state.json").unlink()  # age unknown: no claim
        self.agents(row)
        r = self.run_h("--check", HANDOFF_JOBS_DIR=str(self.tmp / "jobs"))
        self.assertEqual(r.returncode, 6)
        self.assertNotIn("stuck", r.stderr)

    def test_broken_agents_output_does_not_block(self):
        self.assertEqual(self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        (self.tmp / "agents.json").write_text("not json")
        self.assertEqual(self.run_h("--check").returncode, 0)
        (self.tmp / "agents.json").write_text("null")
        self.assertEqual(self.run_h("--check").returncode, 0)
        (self.tmp / "usage.json").write_text(json.dumps({"limit_5h": 91}))
        self.assertEqual(self.run_h("--check").returncode, 0)

    def test_five_hour_limit_boundary(self):
        """HOM-551: `pct >= HANDOFF_MAX_5H` (default 85) → 7; 84 % passes, 85 % and 86 % stop."""
        u = self.tmp / "usage.json"
        env = {k: v for k, v in self.env.items() if k != "HANDOFF_MAX_5H"}
        for pct, code in ((84, 0), (85, 7), (86, 7)):
            with self.subTest(pct=pct):
                u.write_text(json.dumps({"limit_5h": f"{pct}% · odnowienie 21:10"}))
                r = subprocess.run([str(HANDOFF), "--check"], capture_output=True, text=True, env=env)
                self.assertEqual(r.returncode, code, r.stderr)

    def test_five_hour_limit(self):
        u = self.tmp / "usage.json"
        u.write_text(json.dumps({"limit_5h": "91% · odnowienie 21:10"}))
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 7)
        self.assertIn("91%", r.stderr)
        u.write_text(json.dumps({"limit_5h": "40% · odnowienie 21:10"}))
        self.assertEqual(self.run_h("--check").returncode, 0)
        u.write_text(json.dumps({"limit_5h": "brak danych"}))
        self.assertEqual(self.run_h("--check").returncode, 0)
        u.write_text(json.dumps({"limit_5h": "99%"}))
        old = 1_000_000_000
        os.utime(u, (old, old))  # stale file is ignored
        self.assertEqual(self.run_h("--check").returncode, 0)
        # HOM-1646 A1: a fresh file whose `ts` (time of the reading) is stale is ignored too
        u.write_text(json.dumps({"limit_5h": "99%", "ts": int(time.time()) - 3 * 3600}))
        self.assertEqual(self.run_h("--check").returncode, 0)
        u.write_text(json.dumps({"limit_5h": "99%", "ts": int(time.time()) - 60}))
        self.assertEqual(self.run_h("--check").returncode, 7)

    def test_usage_5h_ts_age_boundary(self):
        """HOM-1646: usage_5h keeps a reading exactly USAGE_MAX_AGE old by its `ts`, drops one
        second older (module loaded with a fixed clock; the CLI reads the real one)."""
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("handoff_mod", str(HANDOFF))
        h = importlib.util.module_from_spec(importlib.util.spec_from_loader("handoff_mod", loader))
        loader.exec_module(h)
        u = self.tmp / "usage.json"
        now = float(int(time.time())) + 10   # later than the file's mtime
        h.USAGE, h.time = u, type("Clock", (), {"time": staticmethod(lambda: now)})
        for age, want in ((h.USAGE_MAX_AGE - 1, 99), (h.USAGE_MAX_AGE, 99), (h.USAGE_MAX_AGE + 1, None)):
            with self.subTest(age=age):
                u.write_text(json.dumps({"limit_5h": "99%", "ts": int(now - age)}))
                self.assertEqual(h.usage_5h(), want)

    def week_usage(self, pct):
        # The week started 121 h ago and resets in 47 h (as on 2026-11-17).
        import datetime as dt
        reset = (dt.datetime.now() + dt.timedelta(hours=47)).strftime("czw %d.%m %H:%M")
        (self.tmp / "usage.json").write_text(json.dumps(
            {"limit_5h": "10% · odnowienie 21:10", "limit_tydzien": f"{pct}% · odnowienie {reset}"}))

    def decisions(self):
        p = self.tmp / "lg/decisions.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def test_weekly_limit_refuses_non_urgent(self):
        self.week_usage(87)
        r = self.run_h("--issue", "HOM-82", "--model", "opus", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 9)
        self.assertIn("weekly Claude limit", r.stderr)
        self.assertIn("--urgent", r.stderr)
        self.assertFalse((self.tmp / "args").exists())
        d = [x for x in self.decisions() if x["kind"] == "handoff"]
        self.assertEqual((d[0]["decision"], d[0]["issue"]), ("refused", "HOM-82"))
        self.assertEqual(self.run_h("--check").returncode, 9)

    def test_weekly_limit_urgent_runs_on_sonnet(self):
        self.week_usage(87)
        r = self.run_h("--issue", "HOM-82", "--urgent", "--model", "opus",
                       "Continue HOM-82: roll back the broken deploy")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--model sonnet", (self.tmp / "args").read_text())
        self.assertEqual(self.log()[0]["model"], "sonnet")
        self.assertEqual([x["decision"] for x in self.decisions() if x["kind"] == "handoff"],
                         ["urgent-sonnet"])

    def test_weekly_limit_on_demand_keeps_model(self):
        self.week_usage(87)
        r = self.run_h("--issue", "HOM-82", "--on-demand", "--model", "opus",
                       "Continue HOM-82: the owner asked for this session")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--model opus", (self.tmp / "args").read_text())
        self.assertEqual(self.log()[0]["model"], "opus")
        self.assertEqual([x["decision"] for x in self.decisions() if x["kind"] == "handoff"],
                         ["on-demand"])

    def test_weekly_limit_ok_or_off(self):
        self.week_usage(40)
        r = self.run_h("--check")
        self.assertEqual(r.returncode, 0)
        self.assertIn("week 40%", r.stdout)
        self.week_usage(87)
        r = self.run_h("--issue", "HOM-82", "--model", "opus", "Continue HOM-82: PR 2 deploy manifests",
                       HANDOFF_WEEK_GUARD="0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--model opus", (self.tmp / "args").read_text())

    def test_check_ok(self):
        r = self.run_h("--check")
        self.assertEqual(r.returncode, 0)
        self.assertIn("0/2", r.stdout)


if __name__ == "__main__":
    unittest.main()
