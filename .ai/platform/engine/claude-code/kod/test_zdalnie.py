#!/usr/bin/env python3
"""Tests of the laptop → CT 103 delegation (HOM-757): .ai/platform/engine/claude-code/kod/zdalnie.py, the forced
command .ai/platform/engine/claude-code/kod/laptop-brama and the table .ai/platform/engine/claude-code/kod/zdalne.json.

The tests copy the three files into a temporary tree with stub scripts; a fake `ssh` runs the
copied gate, so the whole path client → gate → script runs without a network."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir())
FILES = (".ai/platform/engine/claude-code/kod/zdalnie.py", ".ai/platform/engine/claude-code/kod/laptop-brama",
         ".ai/platform/engine/claude-code/kod/zdalne.json")
SESSION = "2fe35c9f-9b0c-5c28-a7e0-ab82d368c046"

# A delegated script: the delegation call, then a report of what it received.
STUB = """#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
if __name__ == "__main__":
    root = next(p for p in Path(__file__).resolve().parents if (p / ".ai/platform/engine/claude-code/kod/zdalnie.py").is_file())
    sys.path.insert(0, str(root / ".ai/platform/engine/claude-code/kod"))
    import zdalnie
    zdalnie.przekaz(NAME, sys.argv[1:])
    got = {"argv": sys.argv[1:], "where": os.environ.get("STUB_WHERE", "ct103"),
           "session": os.environ.get("CLAUDE_CODE_SESSION_ID"),
           "files": [Path(v).read_text() for f, v in zip(sys.argv, sys.argv[1:])
                     if f == "--issue-file"]}
    with open(os.environ["STUB_LOG"], "a") as log:
        log.write(json.dumps(got) + "\\n")
    print("out line")
    print("err line", file=sys.stderr)
    sys.exit(int(os.environ.get("STUB_RC", "0")))
"""
SCRIPTS = {"pr-review": ".ai/platform/engine/pr-flow/kod/pr-review", "automerge": ".ai/platform/engine/pr-flow/kod/automerge",
           "handoff": ".ai/platform/engine/handoff/kod/handoff", "wdroz": ".ai/platform/services/smoke/kod/wdroz.py"}

# The fake CT 103: `ssh … ct103` runs the gate with the environment of "CT 103".
FAKE_SSH = """#!/usr/bin/env python3
import os, subprocess, sys
open(os.environ["SSH_LOG"], "a").write(" ".join(sys.argv[1:]) + "\\n")
mode = os.environ.get("SSH_MODE", "ok")
if mode == "down":
    print("ssh: connect to host 192.168.51.15 port 22: No route to host", file=sys.stderr)
    sys.exit(255)
if mode == "dropped":
    sys.stdin.read()
    sys.stderr.write("\\x1ezdalnie start\\n")
    sys.exit(255)
env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
env["ZDALNIE_OSRELEASE"] = os.environ["CT103_OSRELEASE"]
sys.exit(subprocess.run([sys.executable, os.environ["GATE"]], env=env).returncode)
"""


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.tree = self.tmp / "repo"
        for rel in FILES:
            (self.tree / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, self.tree / rel)
        for name, rel in SCRIPTS.items():
            path = self.tree / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(STUB.replace("NAME", repr(name)))
            path.chmod(0o755)
        ssh = self.tmp / "ssh"
        ssh.write_text(FAKE_SSH)
        ssh.chmod(0o755)
        (self.tmp / "wsl").write_text("6.6.87.2-microsoft-standard-WSL2\n")
        (self.tmp / "pve").write_text("7.0.14-25-pve\n")
        clean = {k: v for k, v in os.environ.items()
                 if not k.startswith(("HANDOFF_", "PR_REVIEW_", "AUTOMERGE_", "WDROZ_"))}
        self.env = {**clean, "ZDALNIE_SSH": str(ssh), "ZDALNIE_OSRELEASE": str(self.tmp / "wsl"),
                    "CT103_OSRELEASE": str(self.tmp / "pve"),
                    "GATE": str(self.tree / ".ai/platform/engine/claude-code/kod/laptop-brama"),
                    "SSH_LOG": str(self.tmp / "ssh.log"), "STUB_LOG": str(self.tmp / "stub.log"),
                    "CLAUDE_CODE_SESSION_ID": SESSION}

    def run_script(self, name, *args, cwd=None, **env):
        return subprocess.run([str(self.tree / SCRIPTS[name]), *args], capture_output=True,
                              text=True, cwd=cwd or self.tmp, env={**self.env, **env}, timeout=60)

    def gate(self, request, **env):
        data = request if isinstance(request, str) else json.dumps(request)
        return subprocess.run([sys.executable, self.env["GATE"]], input=data, capture_output=True,
                              text=True, timeout=60,
                              env={**self.env, "ZDALNIE_OSRELEASE": str(self.tmp / "pve"), **env})

    def ran(self):
        log = self.tmp / "stub.log"
        return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []

    def sshed(self):
        log = self.tmp / "ssh.log"
        return log.read_text() if log.exists() else ""


class Concurrent(Base):
    def test_two_concurrent_results_both_run_in_ct103(self):
        """HOM-758: two `pr-review --result` started at once both go over ssh; none runs locally."""
        procs = [subprocess.Popen([str(self.tree / SCRIPTS["pr-review"]), "--result", rid],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                  cwd=self.tmp, env=self.env)
                 for rid in ("556a0fb3", "596561a0")]
        for p in procs:
            p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0)
        self.assertEqual(len(self.sshed().splitlines()), 2)
        self.assertEqual(sorted(r["argv"][1] for r in self.ran()), ["556a0fb3", "596561a0"])


class A1Delegation(Base):
    def test_four_commands_run_in_ct103_with_output_and_exit_code(self):
        issue = self.tmp / "issue.md"
        issue.write_text("## Kryteria akceptacji\nzażółć\n")
        calls = {"pr-review": ["87", "--issue-file", str(issue), "--no-wait"],
                 "automerge": ["87", "--check"],
                 "handoff": ["--check", "--issue", "HOM-1"],
                 "wdroz": ["homepage"]}
        for name, args in calls.items():
            with self.subTest(name=name):
                r = self.run_script(name, *args, STUB_RC="4")
                self.assertEqual((r.returncode, r.stdout, r.stderr),
                                 (4, "out line\n", "err line\n"))
                got = self.ran()[-1]
                self.assertEqual(got["session"], SESSION)
                if name != "pr-review":
                    self.assertEqual(got["argv"], args)
        self.assertEqual(len(self.ran()), 4)
        self.assertIn("-o BatchMode=yes", self.sshed())
        self.assertTrue(self.sshed().splitlines()[0].endswith(" ct103"))

    def test_file_argument_travels_as_content(self):
        issue = self.tmp / "issue.md"
        issue.write_text("treść z laptopa\n")
        for args in (["87", "--issue-file", str(issue)], ["87", f"--issue-file={issue}"]):
            r = self.run_script("pr-review", *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            got = self.ran()[-1]
            self.assertNotIn(str(issue), " ".join(got["argv"]))
        self.assertEqual(self.ran()[0]["files"], ["treść z laptopa\n"])

    def test_unreadable_file_stops_before_ssh(self):
        r = self.run_script("pr-review", "87", "--issue-file", str(self.tmp / "brak"))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertEqual(self.sshed(), "")

    def test_ct103_runs_locally(self):
        r = self.run_script("automerge", "87", ZDALNIE_OSRELEASE=str(self.tmp / "pve"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.sshed(), "")

    def test_codeowners_help_and_stubbed_runs_stay_local(self):
        for args, env in ((["--codeowners"], {}), (["--help"], {}), ([], {}),
                          (["87"], {"AUTOMERGE_GH": "/bin/false"})):
            with self.subTest(args=args, env=env):
                self.run_script("automerge", *args, **env)
                self.assertEqual(self.sshed(), "")

    def test_ping(self):
        r = subprocess.run([sys.executable, str(self.tree / ".ai/platform/engine/claude-code/kod/zdalnie.py"), "ping"],
                           capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual((r.returncode, r.stdout), (0, "pong\n"), r.stderr)


class A2Refusals(Base):
    def refused(self, request, **env):
        r = self.gate(request, **env)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("\x1ezdalnie odmowa ", r.stderr)
        self.assertEqual(self.ran(), [])

    def req(self, cmd, *argv, **extra):
        return {"v": 1, "cmd": cmd, "argv": list(argv), "files": {}, "session": "", **extra}

    def test_gate_refuses_everything_off_the_list(self):
        cases = [self.req("bash", "-c", "id"), self.req("sekret", "pobierz"),
                 self.req("automerge", "--codeowners"), self.req("automerge", "--code"),
                 self.req("automerge", "87; id"), self.req("automerge", "87", "88"),
                 self.req("automerge", "87", "--check=1"), self.req("wdroz", "../x"),
                 self.req("wdroz", "homepage", "--help"),
                 self.req("pr-review", "--result", "../../etc/passwd"),
                 # a path on CT 103 instead of the file content
                 self.req("pr-review", "87", "--issue-file", "/etc/hostname"),
                 self.req("pr-review", "87", "--issue-file=/etc/hostname"),
                 self.req("automerge", "87", session="x; id"),
                 self.req("automerge", "87", v=2), self.req("automerge", "87", files={"0": "x"}),
                 {"v": 1, "cmd": "automerge", "argv": "87"}, "nie json", "[]"]
        for case in cases:
            with self.subTest(case=case):
                self.refused(case)

    def test_original_ssh_command_is_ignored(self):
        self.refused("", SSH_ORIGINAL_COMMAND="id")

    def test_client_refuses_before_ssh(self):
        r = self.run_script("automerge", "87", "--force")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("--force", r.stderr)
        self.assertEqual(self.sshed(), "")


class A3KillSwitch(unittest.TestCase):
    """The delegated script is the one in CT 103, so its kill switch applies unchanged."""

    def test_real_automerge_stops_on_ct103_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            switch = Path(d) / "automerge-disabled"
            switch.touch()
            (Path(d) / "pve").write_text("pve\n")
            env = {**os.environ, "AUTOMERGE_DISABLED_FILE": str(switch),
                   "AUTOMERGE_LOG": str(Path(d) / "log.jsonl"),
                   "ZDARZENIA_PLIK": str(Path(d) / "z.jsonl"),
                   "ZDALNIE_OSRELEASE": str(Path(d) / "pve")}
            r = subprocess.run([sys.executable, str(ROOT / ".ai/platform/engine/claude-code/kod/laptop-brama")],
                               input=json.dumps({"v": 1, "cmd": "automerge", "argv": ["1"],
                                                 "files": {}, "session": SESSION}),
                               capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("automerge: disabled", r.stderr)


class A4Failures(Base):
    def test_unreachable_runs_nothing_locally(self):
        r = self.run_script("automerge", "87", SSH_MODE="down")
        self.assertEqual(r.returncode, 69, r.stderr)
        self.assertIn("Remote Control", r.stderr)
        self.assertIn("Nic nie zostało uruchomione", r.stderr)
        self.assertEqual(self.ran(), [])

    def test_dropped_connection_means_unknown(self):
        r = self.run_script("automerge", "87", SSH_MODE="dropped")
        self.assertEqual(r.returncode, 75, r.stderr)
        self.assertIn("wynik nieznany", r.stderr)
        self.assertNotIn("\x1e", r.stderr)
        self.assertEqual(self.ran(), [])

    def test_child_finishes_when_the_connection_pipe_breaks(self):
        done = self.tmp / "done"
        (self.tree / SCRIPTS["automerge"]).write_text(
            "#!/usr/bin/env python3\nimport os, time\n"
            "for _ in range(200):\n    print('x' * 1000)\n"
            "time.sleep(0.2)\nopen(os.environ['DONE'], 'w').write('ok')\n")
        p = subprocess.Popen([sys.executable, self.env["GATE"]], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             env={**self.env, "DONE": str(done)})
        p.stdout.close()
        p.stderr.close()
        p.stdin.write(json.dumps({"v": 1, "cmd": "automerge", "argv": ["1"]}).encode())
        p.stdin.close()
        p.wait(timeout=30)
        self.assertEqual(done.read_text(), "ok")


class A5Handoff(Base):
    def git(self, *args, cwd=None):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       cwd=cwd or self.work, check=True, capture_output=True)

    def setUp(self):
        super().setUp()
        origin = self.tmp / "origin.git"
        self.work = self.tmp / "work"
        self.git("init", "-q", "--bare", str(origin), cwd=self.tmp)
        self.git("init", "-q", "-b", "main", str(self.work), cwd=self.tmp)
        self.git("commit", "-q", "--allow-empty", "-m", "first")
        self.git("remote", "add", "origin", str(origin))
        self.git("push", "-q", "-u", "origin", "main")

    def start(self, *args):
        return self.run_script("handoff", "--issue", "HOM-1", *args, "a prompt", cwd=self.work)

    def test_pushed_work_is_handed_off(self):
        r = self.start()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.ran()), 1)

    def test_uncommitted_work_is_refused(self):
        (self.work / "new.txt").write_text("x")
        r = self.start()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("niezapisane zmiany", r.stderr)
        self.assertEqual(self.sshed(), "")

    def test_unpushed_commit_is_refused(self):
        self.git("commit", "-q", "--allow-empty", "-m", "second")
        r = self.start()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("niewypchnięte", r.stderr)
        self.assertEqual(self.sshed(), "")

    def test_check_and_tree_do_not_need_clean_work(self):
        (self.work / "new.txt").write_text("x")
        for args in (["--check"], ["--tree"]):
            r = self.run_script("handoff", *args, cwd=self.work)
            self.assertEqual(r.returncode, 0, r.stderr)


class Wiring(unittest.TestCase):
    def test_table_matches_the_real_scripts(self):
        """Every listed flag exists in the script, and no script flag is left unlisted."""
        table = json.loads((ROOT / ".ai/platform/engine/claude-code/kod/zdalne.json").read_text())
        self.assertEqual(sorted(table["polecenia"]), sorted(SCRIPTS))
        for name, spec in table["polecenia"].items():
            with self.subTest(name=name):
                self.assertEqual(spec["skrypt"], SCRIPTS[name])
                source = (ROOT / spec["skrypt"]).read_text()
                self.assertIn(f'zdalnie.przekaz("{name}", sys.argv[1:])', source)
                declared = set(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', source))
                listed = set(spec["flagi"]) | set(spec.get("lokalne_flagi", []))
                self.assertEqual(declared, listed)


class NativeWindows(unittest.TestCase):
    """HOM-1777 A1: native Windows Python is the laptop too, not only WSL."""

    def run_guard(self, platform, osrelease):
        code = ("import sys; sys.platform = %r; sys.path.insert(0, %r); import zdalnie; "
                "zdalnie.tylko_ct103('x'); print('ran')" % (platform, str(ROOT / ".ai/platform/engine/claude-code/kod")))
        env = {k: v for k, v in os.environ.items() if k != "ZDALNIE_OSRELEASE"}
        if osrelease:
            env["ZDALNIE_OSRELEASE"] = osrelease
        return subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", code], env=env, capture_output=True,
                              text=True, encoding="utf-8", timeout=30)

    def test_native_windows_refuses_ct103_only_script(self):
        r = self.run_guard("win32", "")
        self.assertEqual(r.returncode, 69, r.stderr)
        self.assertIn("działa tylko w CT 103", r.stderr)
        self.assertNotIn("ran", r.stdout)

    def test_osrelease_file_still_decides_when_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            pve = Path(tmp) / "pve"
            pve.write_text("7.0.14-25-pve\n")
            self.assertEqual(self.run_guard("win32", str(pve)).returncode, 0)


# HOM-757 A8: every script that reads machine-local state says where it works
STATE = re.compile(r"""\.config/homelab|\.local/bin|["']\.config["'], *["']homelab|"""
                   r"""["']\.local["'] */ *["']bin|["']\.local["'], *["']bin["']""")
# not scripts: systemd units and drop-ins quote the state paths they bind, .env.example is a config template (HOM-1775)
DATA = (".json", ".jsonl", ".md", ".txt", ".service", ".conf", ".example")
MODES = {"lokalnie", "przez-ct103", "tylko-ct103", "biblioteka"}
# generated pages, not scripts: the audit page quotes paths from audit.json (HOM-1716)
GENERATED = {".ai/platform/services/audit/kod/www/index.html"}


class A8Inventory(unittest.TestCase):
    def setUp(self):
        table = json.loads((ROOT / ".ai/platform/engine/claude-code/kod/zdalne.json").read_text(encoding="utf-8"))
        self.scripts = table.get("skrypty", {})
        self.delegated = {spec["skrypt"] for spec in table["polecenia"].values()}
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        (self.tmp / "wsl").write_text("6.6.87.2-microsoft-standard-WSL2\n")
        self.env = {**os.environ, "ZDALNIE_OSRELEASE": str(self.tmp / "wsl"),
                    "HOME": str(self.tmp), "PYTHONDONTWRITEBYTECODE": "1"}

    def hidden(self):
        """Tracked files an eval keeps off the disk (eval-glowa): never read from the index, the key stays hidden."""
        listed = subprocess.run(["git", "ls-files", "-v", "-z"], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout
        return {entry[2:] for entry in listed.split("\0")
                if entry.startswith("S ") and not (ROOT / entry[2:]).exists()}

    def found(self):
        listed = subprocess.run(["git", "ls-files", "-z", "--", "scripts", ".claude/hooks",
                                 ".ai/modules/*/kod/*", ".ai/platform/*/kod/*", ".ai/infra/*/kod/*"],
                                cwd=ROOT, capture_output=True, text=True, check=True).stdout
        names = set()
        for name in sorted(set(filter(None, listed.split("\0"))) - self.hidden()):
            path = Path(name)
            if (path.name.startswith("test_") or path.suffix in DATA or name in GENERATED
                    or {"data", "fixtures"} & set(path.parts)):
                continue
            if STATE.search((ROOT / path).read_text(errors="replace")):
                names.add(name)
        return names

    def test_every_script_with_local_state_has_a_mode(self):
        found = self.found()
        self.assertEqual(sorted(found - set(self.scripts)), [],
                         "add to .ai/platform/engine/claude-code/kod/zdalne.json `skrypty`")
        self.assertEqual(sorted(set(self.scripts) - found - self.delegated - self.hidden()), [],
                         "stale entry in `skrypty`")
        self.assertEqual({v for v in self.scripts.values()} - MODES, set())
        self.assertEqual({k for k, v in self.scripts.items() if v == "przez-ct103"},
                         self.delegated)

    def test_only_a_file_hidden_by_skip_worktree_is_left_out(self):
        """An eval worktree keeps grade.py off the disk (eval-glowa); no other missing file passes."""
        repo, name = self.tmp / "hidden", ".ai/modules/x/kod/grade.py"
        path = repo / name
        path.parent.mkdir(parents=True)
        path.write_text("KEY = '~/.config/homelab/key'\n")
        self.scripts = {name: "lokalnie"}

        def git(*args):
            subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

        git("init", "-q")
        git("add", ".")
        with mock.patch.dict(globals(), ROOT=repo):
            self.assertEqual(self.found(), {name})
            path.unlink()
            with self.assertRaises(FileNotFoundError):
                self.found()
            git("update-index", "--skip-worktree", "--", name)
            self.assertEqual(self.found(), set())
            self.assertEqual(self.hidden(), {name})
            path.write_text("KEY = '~/.config/homelab/key'\n")
            self.assertEqual(self.found(), {name})
            self.assertEqual(self.hidden(), set())

    def test_ct103_only_scripts_refuse_on_the_laptop(self):
        only = sorted(k for k, v in self.scripts.items() if v == "tylko-ct103")
        self.assertIn(".ai/platform/services/vaultwarden/kod/sekret", only)
        self.assertIn(".ai/platform/services/vaultwarden/kod/sejf-dostep", only)
        for name in only:
            with self.subTest(script=name):
                main = (ROOT / name).read_text().partition('\nif __name__ == "__main__":')[2]
                # checked before the run: an unguarded script must not start in a test
                self.assertIn("zdalnie.tylko_ct103(", main)
                r = subprocess.run([sys.executable, str(ROOT / name), "--help"], env=self.env,
                                   cwd=self.tmp, capture_output=True, text=True, timeout=30)
                self.assertEqual(r.returncode, 69, r.stderr)
                self.assertIn("działa tylko w CT 103", r.stderr)
                self.assertEqual(r.stdout, "")

    def test_installed_copy_without_scripts_agent_still_runs(self):
        for name in ("smoke.py", "smoke.json", "moduly.json"):
            shutil.copy(ROOT / ".ai/platform/services/smoke/kod" / name, self.tmp / name)
        r = subprocess.run([sys.executable, "-I", str(self.tmp / "smoke.py"), "--list"],
                           env=self.env, cwd=self.tmp, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
