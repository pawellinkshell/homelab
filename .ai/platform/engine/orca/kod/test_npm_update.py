#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/homelab-npm-update (HOM-1036) with fake `su`, `systemctl`, `curl` and `git`.
Linux only (POSIX sh). Run: python3 .ai/platform/engine/orca/kod/test_npm_update.py"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "homelab-npm-update")

# `su - dev -c CMD`: npm and claude answer from the case; any other command runs for real.
SU = """#!/bin/sh
shift 3
case "$1" in
    'npm update'*) touch "$T/updated" ;;
    'npm ls'*) if [ -e "$T/updated" ]; then echo "$NPM_AFTER"; else echo codex@1; fi ;;
    'claude --version') if [ -e "$T/updated" ]; then echo "$CC_AFTER"; else echo '2.0.1 (Claude Code)'; fi ;;
    *) HOME="$T/home" exec sh -c "$1" ;;
esac
"""
LOG = """#!/bin/sh
echo "%s $*" >> "$T/calls"
"""
PRZEBIEG = """import os, sys
with open(os.path.join(os.environ["T"], "calls"), "a") as f:
    f.write("przebieg " + " ".join(sys.argv[1:]) + "\\n")
sys.exit(int(os.environ.get("PRZEBIEG_RC", "3")))
"""


class NpmUpdate(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t, True)
        self.write("bin/su", SU)
        for name in ("systemctl", "curl", "git"):
            self.write("bin/" + name, LOG % name)
        self.write("bin/sleep", "#!/bin/sh")
        self.write("repo/scripts/orca/przebieg", PRZEBIEG)
        self.automation(True)

    def write(self, rel, text):
        path = os.path.join(self.t, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def automation(self, on):
        self.write("repo/.ai/orca/automatyzacje.yaml",
                   "automatyzacje:\n  - nazwa: homelab/higiena\n    wlaczona: true\n"
                   "  - nazwa: homelab/agent-eval\n    wlaczona: %s\n" % str(on).lower())

    def run_script(self, npm_after="codex@2", cc_after="2.0.2 (Claude Code)", **env):
        env = dict(os.environ, T=self.t, NPM_AFTER=npm_after, CC_AFTER=cc_after,
                   ORCA_REPO=os.path.join(self.t, "repo"),
                   PATH=os.path.join(self.t, "bin") + os.pathsep + os.environ["PATH"], **env)
        p = subprocess.run(["sh", SCRIPT], env=env, capture_output=True, text=True, timeout=60)
        try:
            with open(os.path.join(self.t, "calls")) as f:
                calls = f.read().splitlines()
        except OSError:
            calls = []
        return p, calls

    def systemctl(self, calls):
        return [c for c in calls if c.startswith("systemctl ")]

    def test_package_change_restarts_no_service(self):
        # HOM-1556: the old engine service is gone, an update restarts nothing
        p, calls = self.run_script(cc_after="2.0.1 (Claude Code)")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.systemctl(calls), [])
        self.assertIn("Zmiany:", p.stdout)

    def test_no_change_touches_no_service(self):
        p, calls = self.run_script(npm_after="codex@1", cc_after="2.0.1 (Claude Code)")
        self.assertEqual((p.returncode, calls), (0, []), p.stderr)

    def test_claude_update_starts_agent_eval_in_orca_without_an_engine_api(self):
        # HOM-1036 A2
        p, calls = self.run_script()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([c for c in calls if c.startswith("curl ")], [], "engine API called")
        started = [c for c in calls if c.startswith("przebieg ")]
        self.assertEqual(len(started), 1, p.stdout + p.stderr)
        self.assertIn("start --workflow agent-eval --source automation --detach", started[0])
        self.assertIn("2.0.1 (Claude Code) -> 2.0.2 (Claude Code)", started[0])
        # a week key in the task would make `wyzwalacz` count the weekly run as done
        self.assertNotRegex(started[0], r"\d{4}-W\d\d")
        # the engine and its workflows come from main, never from a stale checkout
        self.assertLess(calls.index("git merge -q --ff-only origin/main"), calls.index(started[0]))
        self.assertIn("agent-eval uruchomiony", p.stdout)

    def test_engine_from_the_new_path_first(self):
        # HOM-1798: both paths until the move of HOM-1796 is on main
        self.write("repo/.ai/platform/engine/orca/kod/przebieg", PRZEBIEG.replace('"przebieg "', '"nowy "'))
        p, calls = self.run_script()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([c.split()[0] for c in calls if c.startswith(("przebieg ", "nowy "))], ["nowy"])
        self.assertIn("agent-eval uruchomiony", p.stdout)

    def test_disabled_automation_skips_agent_eval(self):
        self.automation(False)
        p, calls = self.run_script()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([c for c in calls if c.startswith(("przebieg ", "curl "))], [])
        self.assertIn("testy pominięte", p.stdout)

    def test_failed_start_keeps_the_update_successful_and_is_not_retried(self):
        p, calls = self.run_script(PRZEBIEG_RC="2")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(len([c for c in calls if c.startswith("przebieg ")]), 1)
        self.assertIn("testy nie ruszyły", p.stderr)
        self.assertNotIn("uruchomiony", p.stdout)

    def test_switch_exists_in_the_repo_and_detached_run_survives_the_oneshot(self):
        root = os.path.abspath(os.path.join(HERE, "../../../../.."))
        with open(os.path.join(root, ".ai", "orca", "automatyzacje.yaml"), encoding="utf-8") as f:
            self.assertIn("nazwa: homelab/agent-eval", f.read())
        # without an Orca terminal `--detach` leaves a child, which systemd would kill with the unit
        with open(os.path.join(HERE, "homelab-npm-update.service"), encoding="utf-8") as f:
            self.assertIn("KillMode=process", f.read().splitlines())


if __name__ == "__main__":
    unittest.main()
