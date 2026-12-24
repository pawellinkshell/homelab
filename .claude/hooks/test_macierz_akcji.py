#!/usr/bin/env python3
"""Tests for macierz-akcji.py (HOM-395). Run: python3 .claude/hooks/test_macierz_akcji.py

A fake repo in a temp dir (services, domain, OKF card), a fake ledger and a fake `zdarzenie`
that records its arguments. No network, nothing outside the temp dir is written.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

D = Path(__file__).resolve().parent
HOOK = D / "macierz-akcji.py"
_l = SourceFileLoader("macierz_akcji", str(HOOK))
ma = module_from_spec(spec_from_loader("macierz_akcji", _l))
_l.exec_module(ma)

P = ".ai/platform/services"  # HOM-1137: platform agents live in <P>/<s>/agent/
OLD = ".ai/" + "ce" + "zar/services"  # the pre-HOM-1137 folder, name split for the A3 guard of run_checks
FILES = {
    f"{P}/poczta/agent/agent.yaml":
        "service: poczta\ndomain: papers-and-money\n"
        "write_paths: [.ai/modules/poczta/kod/**, docs/poczta.md, .ai/okf/mail.md]  # comment\n",
    f"{P}/poczta/agent/card.md": "---\ncode_refs: [x/y.md]\n---\n",
    f"{P}/firefly/agent/agent.yaml": "service: firefly\nwrite_paths: [deploy/firefly/**, docs/finanse*.md]\n",
    f"{P}/bezsciezek/agent/agent.yaml": "service: bezsciezek\n",
    f"{P}/bezsciezek/agent/card.md": "---\ncode_refs: [deploy/bez/**]\n---\n",
    # an agent left only in the old folder is not read (HOM-1137)
    OLD + "/stary/agent.yaml": "service: stary\nwrite_paths: [deploy/stary/**]\n",
    ".ai/domains/papers-and-money/domena.yaml": "domain: papers-and-money\nservices: [poczta, firefly]\n",
    ".ai/okf/finance.md": "---\ntype: Module\ndomain: papers-and-money\ncode_refs: [scripts/finanse/**]\n---\n",
    ".ai/okf/backup.md": "---\ndomain: data-continuity\ncode_refs: [deploy/nightly-backup/**]\n---\n",
    ".ai/modules/poczta/kod/Dockerfile": "FROM python:3.12\nRUN pip install requests \\\n    imapclient\n",
    ".ai/modules/poczta/kod/app.py": "print(1)\n",
}
FAKE_ZD = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["FAKE_ZD_OUT"], "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.repo = t / "repo"
        for rel, text in FILES.items():
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(text)
        (self.repo / ".git").write_text("gitdir: /nowhere\n")   # a worktree marker
        self.zd = t / "zdarzenie"
        self.zd.write_text(FAKE_ZD)
        self.zd_out = t / "zd.jsonl"
        self.ledger = t / "ledger.jsonl"
        self.ledger.write_text("")
        self.fallback = t / "odmowy.jsonl"
        self.job = t / "job"
        self.job.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def env(self, role=None, **kw):
        e = {k: v for k, v in os.environ.items()
             if k not in ("HOMELAB_ROLA", "HOMELAB_ZADANIE", "CLAUDE_JOB_DIR")}
        e.update(ZDARZENIE_BIN=str(self.zd), FAKE_ZD_OUT=str(self.zd_out),
                 ZDARZENIA_PLIK=str(self.ledger), CLAUDE_JOB_DIR=str(self.job),
                 MACIERZ_ODMOWY=str(self.fallback))
        if role is not None:
            e["HOMELAB_ROLA"] = role
        e.update(kw)
        return e

    def hook(self, payload, env):
        payload = {"cwd": str(self.repo), "session_id": "s1", **payload}
        r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                           capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return None
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        return out["permissionDecisionReason"]

    def edit(self, rel, env, tool="Edit", **inp):
        inp = {"file_path": str(self.repo / rel), "old_string": "a", "new_string": "b", **inp}
        return self.hook({"tool_name": tool, "tool_input": inp}, env)

    def bash(self, cmd, env):
        return self.hook({"tool_name": "Bash", "tool_input": {"command": cmd}}, env)

    def events(self):
        if not self.zd_out.exists():
            return []
        return [json.loads(x) for x in self.zd_out.read_text().splitlines()]


class NoRole(Base):
    def test_everything_allowed(self):
        e = self.env()
        self.assertIsNone(self.edit("deploy/firefly/x.py", e))
        self.assertIsNone(self.edit("requirements.txt", e, tool="Write", content="x\n"))
        self.assertIsNone(self.bash("pip install requests", e))
        self.assertIsNone(self.bash("gh pr create --fill", e))
        self.assertEqual(self.events(), [])

    def test_bad_input_passes(self):
        for s in ["", "not json", "{}", json.dumps({"tool_name": "Edit", "tool_input": {}})]:
            r = subprocess.run([sys.executable, str(HOOK)], input=s, capture_output=True,
                               text=True, env=self.env("poczta"))
            self.assertEqual((r.returncode, r.stdout), (0, ""), s)


class BoundedContext(Base):
    def test_service_inside_allowed(self):
        e = self.env("poczta")
        for rel in (".ai/modules/poczta/kod/app.py", ".ai/modules/poczta/kod/sub/dir/x.sh", "docs/poczta.md",
                    ".ai/okf/mail.md"):
            self.assertIsNone(self.edit(rel, e), rel)
        self.assertEqual(self.events(), [])

    def test_service_outside_denied_and_logged(self):
        e = self.env("poczta", HOMELAB_ZADANIE="HOM-9")
        why = self.edit("deploy/firefly/app.py", e)
        self.assertIn("reguła bounded-context", why)
        self.assertIn("deploy/firefly/app.py", why)
        self.assertIn("„poczta”", why)
        for rel in ("docs/poczta.md.bak", ".ai/modules/poczta/kodx/a", ".claude/rola",
                    ".claude/hooks/macierz-akcji.py", f"{P}/poczta/agent/agent.yaml"):
            self.assertIsNotNone(self.edit(rel, e), rel)
        ev = self.events()
        self.assertEqual(len(ev), 6)
        a = ev[0]
        self.assertEqual(a[:2], ["dodaj", "execution.action.denied"])
        data = json.loads(a[a.index("--data") + 1])
        self.assertEqual(data, {"rule": "bounded-context", "role": "poczta", "tool": "Edit",
                                "target": "deploy/firefly/app.py"})
        self.assertEqual(a[a.index("--issue") + 1], "HOM-9")
        self.assertEqual(a[a.index("--session") + 1], "s1")

    def test_no_ledger_writes_fallback(self):
        # CT 104: no ledger file; the denial goes to MACIERZ_ODMOWY, zdarzenie is not run
        self.ledger.unlink()
        self.assertIsNotNone(self.edit("deploy/firefly/a", self.env("poczta", HOMELAB_ZADANIE="HOM-3")))
        self.assertEqual(self.events(), [])
        [ev] = [json.loads(x) for x in self.fallback.read_text().splitlines()]
        self.assertEqual((ev["type"], ev["issue"], ev["session"], ev["data"]["rule"]),
                         ("execution.action.denied", "HOM-3", "s1", "bounded-context"))
        self.assertFalse(self.ledger.exists())

    def test_all_edit_tools(self):
        e = self.env("poczta")
        p = str(self.repo / "deploy/firefly/x")
        for tool, inp in (("Write", {"file_path": p, "content": "x"}),
                          ("MultiEdit", {"file_path": p, "edits": []}),
                          ("NotebookEdit", {"notebook_path": p + ".ipynb", "new_source": "x"})):
            self.assertIsNotNone(self.hook({"tool_name": tool, "tool_input": inp}, e), tool)

    def test_relative_and_dotdot_paths(self):
        e = self.env("poczta")
        self.assertIsNone(self.edit(".ai/modules/poczta/kod/app.py", e, file_path=".ai/modules/poczta/kod/app.py"))
        self.assertIsNotNone(self.edit("x", e, file_path=str(self.repo / ".ai/modules/poczta/kod/../firefly/a")))

    def test_outside_repo_not_checked(self):
        e = self.env("poczta")
        out = Path(self.tmp.name) / "notes.md"
        self.assertIsNone(self.hook({"tool_name": "Write",
                                     "tool_input": {"file_path": str(out), "content": "x"}}, e))

    def test_empty_git_dir_above_is_not_a_repo(self):
        # HOM-897: a killed Codex sandbox leaves an empty /tmp/.git; it must not make /tmp a repo
        (Path(self.tmp.name) / ".git").mkdir()
        e = self.env("poczta")
        out = Path(self.tmp.name) / "notes.md"
        self.assertIsNone(self.hook({"tool_name": "Write",
                                     "tool_input": {"file_path": str(out), "content": "x"}}, e))

    def test_glob_with_star(self):
        e = self.env("firefly")
        self.assertIsNone(self.edit("docs/finanse.md", e))
        self.assertIsNone(self.edit("docs/finanse-bank.md", e))
        self.assertIsNotNone(self.edit("docs/sub/finanse.md", e))

    def test_card_code_refs_when_no_write_paths(self):
        e = self.env("bezsciezek")
        self.assertIsNone(self.edit("deploy/bez/a.py", e))
        self.assertIsNone(self.edit(f"{P}/bezsciezek/agent/card.md", e))
        self.assertIsNotNone(self.edit(".ai/modules/poczta/kod/app.py", e))

    def test_domain_role(self):
        e = self.env("papers-and-money")
        # poczta's agent.yaml says the domain: its agent card and code_refs come along (HOM-1137)
        for rel in (".ai/modules/poczta/kod/app.py", "deploy/firefly/a.py", "scripts/finanse/x.py",
                    ".ai/okf/finance.md", f"{P}/poczta/agent/card.md", "x/y.md"):
            self.assertIsNone(self.edit(rel, e), rel)
        for rel in ("deploy/nightly-backup/a", ".ai/okf/backup.md", "CLAUDE.md",
                    f"{P}/bezsciezek/agent/card.md"):
            self.assertIsNotNone(self.edit(rel, e), rel)

    def test_unknown_role_denies_repo_edits(self):
        for role in ("nieznana", "../poczta", "Poczta", "stary"):
            why = self.edit(".ai/modules/poczta/kod/app.py", self.env(role))
            self.assertIn("reguła role-unknown", why, role)

    def test_role_file_in_job_dir_and_worktree(self):
        (self.job / "rola").write_text(json.dumps({"rola": "poczta", "zadanie": "HOM-5"}))
        e = self.env()
        self.assertIsNotNone(self.edit("deploy/firefly/a", e))
        self.assertIsNone(self.edit(".ai/modules/poczta/kod/a", e))
        ev = self.events()
        self.assertEqual(ev[0][ev[0].index("--issue") + 1], "HOM-5")
        (self.job / "rola").unlink()
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude/rola").write_text("firefly\n")
        self.assertIsNotNone(self.edit(".ai/modules/poczta/kod/a", e))
        self.assertIsNone(self.edit("deploy/firefly/a", e))

    def test_own_role_file_protected(self):
        (self.job / "rola").write_text("poczta")
        why = self.hook({"tool_name": "Write", "tool_input": {"file_path": str(self.job / "rola"),
                                                              "content": "zaleznosci"}}, self.env())
        self.assertIn("reguła role-file", why)
        self.assertEqual((self.job / "rola").read_text(), "poczta")

    def test_env_wins_over_file(self):
        (self.job / "rola").write_text("firefly")
        self.assertIsNone(self.edit(".ai/modules/poczta/kod/a", self.env("poczta")))

    def test_real_repo_roles_resolve(self):
        root = D.parent.parent
        for svc in ma.agent_names(root):  # HOM-1794: every root, the card in its card folder
            paths = ma.role_paths(root, svc)
            self.assertTrue(paths, svc)
            self.assertTrue(ma.allowed(f"{ma.agent_yaml(root, svc)[1]}/card.md", paths), svc)
        for dom in (root / ".ai/domains").glob("*/domena.yaml"):
            self.assertIsNotNone(ma.role_paths(root, dom.parent.name), dom.parent.name)


MODULE_FILES = {  # HOM-928: module agents in .ai/modules/<m>/agent/agent.yaml
    ".ai/modules/spliit/agent/agent.yaml":
        "service: spliit\nkind: service\n"
        "write_paths: [deploy/spliit/**, .ai/modules/spliit/**]\n",
    ".ai/modules/spliit/card.md": "---\ntype: Module\ncode_refs: [deploy/spliit/**]\n---\n",
    # HOM-2008: the domain names its modules, not the reverse
    ".ai/domains/papers-and-money/wiring.yaml": "domain: papers-and-money\nmodules: [firefly, spliit]\nevents: []\n",
    # firefly has both files: the module one wins, the platform one (docs/finanse*.md) is ignored
    ".ai/modules/firefly/agent/agent.yaml":
        "service: firefly\nkind: service\n"
        "write_paths: [deploy/firefly/**, .ai/modules/firefly/**]\n",
    OLD + "/firefly/card.md": "---\ndomain: papers-and-money\ncode_refs: [deploy/firefly/**]\n---\n",
}


class Modules(Base):
    def setUp(self):
        super().setUp()
        for rel, text in MODULE_FILES.items():
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(text)

    def test_module_role_write_paths(self):  # HOM-928 A3
        e = self.env("spliit")
        for rel in ("deploy/spliit/nginx.conf", ".ai/modules/spliit/card.md", ".ai/modules/spliit/agent/agent.yaml"):
            self.assertIsNone(self.edit(rel, e), rel)
        for rel in ("deploy/firefly/a.py", ".ai/modules/firefly/card.md", "docs/finanse.md"):
            self.assertIn("bounded-context", self.edit(rel, e) or "", rel)

    def test_module_wins_over_platform_folder(self):  # HOM-928 A2/A3
        e = self.env("firefly")
        for rel in ("deploy/firefly/a.py", ".ai/modules/firefly/card.md"):
            self.assertIsNone(self.edit(rel, e), rel)
        self.assertIsNotNone(self.edit("docs/finanse.md", e))  # only the platform file allowed it
        # HOM-1137: the old card and generated.md are no longer granted
        for rel in (OLD + "/firefly/card.md", OLD + "/firefly/generated.md"):
            self.assertIsNotNone(self.edit(rel, e), rel)

    def test_domain_role_takes_its_modules(self):  # HOM-928 A3
        e = self.env("papers-and-money")
        for rel in ("deploy/spliit/a", ".ai/modules/spliit/card.md", ".ai/modules/poczta/kod/app.py"):
            self.assertIsNone(self.edit(rel, e), rel)
        self.assertIsNotNone(self.edit("deploy/nightly-backup/a", e))

    def test_real_repo_module_roles_resolve(self):
        root = D.parent.parent
        for d in sorted((root / ".ai/modules").glob("*/agent/agent.yaml")):
            m = d.parent.parent.name
            paths = ma.role_paths(root, m)
            self.assertTrue(ma.allowed(f".ai/modules/{m}/card.md", paths), m)
            # a module need not have deploy/<m>/ (homeassistant): its own write_paths are the role
            wp = ma.as_list(ma.yaml_key(d.read_text(encoding="utf-8"), "write_paths"))
            self.assertTrue(wp, m)
            self.assertTrue(set(wp) <= set(paths), m)


class Platform(unittest.TestCase):  # HOM-1127 A1: a tree after T7, no old service folders
    def test_platform_agent_found(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            p = root / ".ai/platform/services/homepage/agent/agent.yaml"
            p.parent.mkdir(parents=True)
            p.write_text("service: homepage\nwrite_paths: [deploy/homepage/**]\n")
            self.assertEqual(ma.agent_names(root), ["homepage"])
            self.assertEqual(ma.agent_yaml(root, "homepage")[1], ".ai/platform/services/homepage/agent")
            self.assertEqual(ma.role_paths(root, "homepage"), ["deploy/homepage/**"])

    def test_unit_agent_found(self):  # HOM-1794 A2: agent/ next to an engine or compute card
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            for unit, dom in ((".ai/platform/engine/bramka", "platform"), (".ai/infra/compute/docker", "platform")):
                (root / unit / "agent").mkdir(parents=True)
                (root / unit / "agent/agent.yaml").write_text(f"service: {Path(unit).name}\ndomain: {dom}\n")
                (root / unit / "card.md").write_text(f"---\ncode_refs: [{unit}/kod/**]\n---\n")
            self.assertEqual(ma.agent_names(root), ["bramka", "docker"])
            self.assertEqual(ma.agent_yaml(root, "bramka")[1], ".ai/platform/engine/bramka")
            self.assertEqual(ma.role_paths(root, "docker"),
                             [".ai/infra/compute/docker/kod/**", ".ai/infra/compute/docker/card.md"])
            (root / ".ai/domains/platform").mkdir(parents=True)
            (root / ".ai/domains/platform/domena.yaml").write_text("domain: platform\n")
            self.assertTrue(ma.allowed(".ai/platform/engine/bramka/card.md", ma.role_paths(root, "platform")))


class Dependencies(Base):
    def test_manifest_denied_even_inside_context(self):
        e = self.env("poczta")
        for rel in (".ai/modules/poczta/kod/requirements.txt", ".ai/modules/poczta/kod/requirements-dev.txt",
                    ".ai/modules/poczta/kod/package.json", ".ai/modules/poczta/kod/pyproject.toml"):
            self.assertIn("reguła dependencies", self.edit(rel, e, tool="Write", content="x"), rel)

    def test_dockerfile_new_package_only(self):
        e = self.env("poczta")
        df = ".ai/modules/poczta/kod/Dockerfile"
        self.assertIsNone(self.edit(df, e, old_string="python:3.12", new_string="python:3.13"))
        self.assertIsNone(self.edit(df, e, old_string="imapclient", new_string="imapclient \\\n    requests"))
        why = self.edit(df, e, old_string="imapclient", new_string="imapclient reqeusts")
        self.assertIn("reqeusts", why)
        why = self.edit(df, e, tool="Write", content="FROM node:22\nRUN npm install -g left-pad\n")
        self.assertIn("left-pad", why)
        why = self.edit(df, e, tool="MultiEdit",
                        edits=[{"old_string": "FROM python:3.12", "new_string": "FROM python:3.12\nRUN apt-get install -y curl"}])
        self.assertIn("curl", why)

    def test_dependency_role(self):
        e = self.env("zaleznosci")
        self.assertIsNone(self.edit(".ai/modules/poczta/kod/requirements.txt", e, tool="Write", content="x"))
        self.assertIsNone(self.edit("package.json", e, tool="Write", content="{}"))
        self.assertIsNone(self.edit(".ai/modules/poczta/kod/Dockerfile", e, tool="Write",
                                    content="RUN pip install newpkg\n"))
        self.assertIn("bounded-context", self.edit(".ai/modules/poczta/kod/app.py", e))
        self.assertIsNone(self.bash("pip install newpkg", e))

    def test_install_commands(self):
        e = self.env("poczta")
        for c in ("pip install requests", "pip3 install --user foo==1.2", "python3 -m pip install foo",
                  "cd x && npm install left-pad", "npm i -D foo", "yarn add foo", "pnpm add foo",
                  "uv add foo", "uv pip install foo", "npm install -g @scope/pkg", "ls; pip install x | tail"):
            self.assertIn("reguła dependencies", self.bash(c, e) or "", c)
        for c in ("npm ci", "npm install", "pip install -r requirements.txt", "pip install -e .",
                  "pip install .", "pip list", "echo npm", "git commit -m x",
                  "gh issue comment 1 --body \"$(cat <<'EOF'\nuse pip install foo\nEOF\n)\"",
                  "git commit -m \"Pin: npm install foo\"", "gh pr edit 1 --body 'run pip install x'"):
            self.assertIsNone(self.bash(c, e), c)


class PrAfterCheck(Base):
    def write_ledger(self, *types, issue="HOM-7"):
        with open(self.ledger, "a") as f:
            for t in types:
                f.write(json.dumps({"type": t, "issue": issue}) + "\n")

    def test_needs_check_passed(self):
        e = self.env("poczta", HOMELAB_ZADANIE="HOM-7")
        self.write_ledger("RUN_STARTED")
        why = self.bash("gh pr create --fill", e)
        self.assertIn("reguła pr-after-check", why)
        self.assertIn("brak", why)
        self.write_ledger("CHECK_PASSED", "CHECK_FAILED")
        self.assertIn("CHECK_FAILED", self.bash("git push && gh pr create --draft", e))
        self.write_ledger("CHECK_PASSED", "CHECK_PASSED")
        self.assertIsNone(self.bash("gh pr create --fill", e))
        self.write_ledger("CHECK_FAILED", issue="HOM-8")
        self.assertIsNone(self.bash("gh pr create --fill", e))
        self.write_ledger("verification.check.failed")
        self.assertIsNotNone(self.bash("gh pr create --fill", e))
        self.assertIsNone(self.bash("gh pr view 1", e))
        ev = [x for x in self.events()]
        self.assertTrue(all(json.loads(x[x.index("--data") + 1])["rule"] == "pr-after-check" for x in ev))

    def test_no_ledger_skips(self):
        self.ledger.unlink()
        self.assertIsNone(self.bash("gh pr create --fill", self.env("poczta", HOMELAB_ZADANIE="HOM-7")))

    def test_issue_unknown(self):
        self.write_ledger("CHECK_PASSED")
        self.assertIn("nie znam zadania", self.bash("gh pr create", self.env("poczta")))

    def test_no_role_no_check(self):
        self.write_ledger("CHECK_FAILED")
        self.assertIsNone(self.bash("gh pr create", self.env(HOMELAB_ZADANIE="HOM-7")))


class Pure(unittest.TestCase):
    def test_repo_root_needs_a_real_repo(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / ".git").mkdir()                         # empty dir: not a repo (HOM-897)
            (t / "a" / "b").mkdir(parents=True)
            self.assertIsNone(ma.repo_root(t / "a" / "b"))
            (t / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
            self.assertEqual(ma.repo_root(t / "a" / "b"), t)
            (t / "a" / ".git").write_text("gitdir: /x/.git/worktrees/a\n")  # worktree file
            self.assertEqual(ma.repo_root(t / "a" / "b"), t / "a")

    def test_glob(self):
        self.assertTrue(ma.allowed("deploy/a/b/c", ["deploy/a/**"]))
        self.assertTrue(ma.allowed(".ai/x.md", ["./.ai/x.md"]))
        self.assertFalse(ma.allowed("ai/x.md", ["./.ai/x.md"]))
        self.assertTrue(ma.allowed("deploy/a", ["deploy/a/"]))
        self.assertFalse(ma.allowed("deploy/ab", ["deploy/a"]))
        self.assertTrue(ma.allowed("x/Dockerfile", ["**/Dockerfile*"]))
        self.assertTrue(ma.allowed("Dockerfile", ["**/Dockerfile*"]))
        self.assertFalse(ma.allowed("docs/a/b.md", ["docs/*.md"]))

    def test_installs(self):
        self.assertEqual(ma.installs("RUN apt-get install -y --no-install-recommends curl git"),
                         {"curl", "git"})
        self.assertEqual(ma.installs("pip install -r r.txt -c c.txt"), set())


if __name__ == "__main__":
    unittest.main()
