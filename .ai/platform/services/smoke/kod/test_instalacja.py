#!/usr/bin/env python3
"""What the smoke manifest installs in CT 103 works on its own (HOM-174, HOM-1154, HOM-1738)."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, *[".."] * 5)  # .ai/platform/services/smoke/kod


class Copies(unittest.TestCase):
    def test_jev_client_matches_scripts_jev(self):
        # HOM-302: notatki.py imports the Jev client from its own directory once deployed.
        with open(os.path.join(HERE, "jev.py"), "rb") as a, \
                open(os.path.join(ROOT, ".ai", "platform", "engine", "jev", "kod", "jev.py"), "rb") as b:
            self.assertEqual(a.read(), b.read(), "cp .ai/platform/engine/jev/kod/jev.py .ai/platform/services/smoke/kod/")

    def test_public_text_matches_the_checks_copy(self):
        # HOM-2029: renowacja.py imports the filter from its own directory once deployed.
        with open(os.path.join(HERE, "public_text.py"), "rb") as a, \
                open(os.path.join(ROOT, ".ai", "platform", "engine", "checks", "kod", "public_text.py"), "rb") as b:
            self.assertEqual(a.read(), b.read(), "cp .ai/platform/engine/checks/kod/public_text.py .ai/platform/services/smoke/kod/")

    def test_installed_directory_imports_the_resolver(self):
        """HOM-1154: only what the manifest puts in /usr/local/lib/homelab-smoke, no repo around."""
        with open(os.path.join(HERE, "manifest.json"), encoding="utf-8") as f:
            files = json.load(f)["files"]
        with tempfile.TemporaryDirectory() as d:
            lib = os.path.join(d, "lib")
            os.mkdir(lib)
            for x in files:
                if x["dest"].startswith("/usr/local/lib/homelab-smoke/"):
                    shutil.copy(os.path.join(HERE, x["src"]), os.path.join(lib, os.path.basename(x["dest"])))
            env = dict(os.environ, HOME=d, USERPROFILE=d)

            def run(*args):
                return subprocess.run([sys.executable, "-I", "-B", *args], cwd=d, env=env,
                                      capture_output=True, text=True, timeout=60)
            out = run(os.path.join(lib, "renowacja.py"), "--help")
            self.assertEqual(out.returncode, 0, out.stderr)
            # by path, as merge-guard loads it: the script has to find stosy.py by itself
            code = ("import runpy, sys; runpy.run_path(sys.argv[1]); "
                    "print(sys.modules['stosy'].__file__)")
            for name in ("renowacja.py", "wdroz.py"):
                out = run("-c", code, os.path.join(lib, name))
                self.assertEqual(out.returncode, 0, name + out.stderr)
                self.assertEqual(os.path.realpath(out.stdout.strip()),
                                 os.path.realpath(os.path.join(lib, "stosy.py")), name)

    def test_manifest_installs_every_file_and_writes_the_tile_file(self):
        with open(os.path.join(HERE, "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(m["targets"], ["103"])
        srcs = {x["src"] for x in m["files"]}
        self.assertEqual(srcs, {"smoke.py", "smoke.json", "moduly.json", "e2e.py", "wdroz.py", "pre_deploy_dump.py", "renowacja.py",
                                "notatki.py", "jev.py", "stosy.py", "public_text.py",
                                "homelab-smoke.service",
                                "homelab-smoke.timer", "homelab-renowacja.service",
                                "homelab-renowacja.timer", "homelab-renowacja-docker-op.conf", "sprzatanie.py",
                                "homelab-sprzatanie.service", "homelab-sprzatanie.timer", "homelab-sprzatanie-docker-op.conf",
                                "drift.py", "homelab-drift.service", "homelab-drift.timer"})
        dests = {x["dest"] for x in m["files"] if x["src"].endswith(".py")}
        self.assertEqual({os.path.dirname(d) for d in dests}, {"/usr/local/lib/homelab-smoke"},
                         "renowacja.py runs wdroz.py, which imports smoke from its own directory")
        with open(os.path.join(HERE, "homelab-smoke.service"), encoding="utf-8") as f:
            unit = f.read()
        self.assertIn("--zapisz /var/lib/claude-usage/smoke.json", unit)
        self.assertIn("User=claude", unit)
        with open(os.path.join(HERE, "homelab-renowacja.service"), encoding="utf-8") as f:
            unit = f.read()
        self.assertIn("/usr/local/lib/homelab-smoke/renowacja.py", unit)
        self.assertIn("User=claude", unit)
        self.assertIn("StateDirectory=homelab-renowacja", unit)


if __name__ == "__main__":
    unittest.main()
