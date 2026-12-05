#!/usr/bin/env python3
"""Tests of deploy/cezar/cezar-npm-update (HOM-1036) with fake `su`, `systemctl`, `curl` and `git`.
Linux only (POSIX sh). Run: python3 deploy/cezar/test_cezar_npm_update.py"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "cezar-npm-update")

# `su - dev -c CMD`: npm and claude answer from the case; any other command runs for real.
SU = """#!/bin/sh
shift 3
case "$1" in
    'npm update'*) touch "$T/updated" ;;
    'npm ls'*) if [ -e "$T/updated" ]; then echo "$NPM_AFTER"; else echo cezar-run@1; fi ;;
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

    def run_script(self, npm_after="cezar-run@2", cc_after="2.0.2 (Claude Code)", **env):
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

    def test_package_change_uses_try_restart(self):
        # HOM-1036 A1: a stopped cezar.service must stay stopped after an update
        p, calls = self.run_script(cc_after="2.0.1 (Claude Code)")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.systemctl(calls), ["systemctl try-restart cezar"])

    def test_no_change_touches_no_service(self):
        p, calls = self.run_script(npm_after="cezar-run@1", cc_after="2.0.1 (Claude Code)")
        self.assertEqual((p.returncode, calls), (0, []), p.stderr)


if __name__ == "__main__":
    unittest.main()
