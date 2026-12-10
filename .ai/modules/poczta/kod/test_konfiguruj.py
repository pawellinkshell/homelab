#!/usr/bin/env python3
"""Tests for konfiguruj.sh (HOM-123) with a fake `docker`.
Run: python3 .ai/modules/poczta/kod/test_konfiguruj.py"""
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "konfiguruj.sh")


class Konfiguruj(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dir = os.path.join(self.tmp, "poczta")
        os.makedirs(os.path.join(self.dir, "stan"))
        shutil.copy(os.path.join(HERE, ".env.example"), self.dir)
        bindir = os.path.join(self.tmp, "bin")
        os.makedirs(bindir)
        self.calls = os.path.join(self.tmp, "calls")
        with open(os.path.join(bindir, "docker"), "w") as f:
            f.write(f'#!/bin/sh\necho "docker $*" >> {self.calls}\n')
        os.chmod(os.path.join(bindir, "docker"), 0o755)
        with open(os.path.join(bindir, "sleep"), "w") as f:
            f.write("#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(bindir, "sleep"), 0o755)
        self.env = {**os.environ, "PATH": bindir + os.pathsep + os.environ["PATH"],
                    "POCZTA_DIR": self.dir, "POCZTA_OWNER": f"{os.getuid()}:{os.getgid()}"}

    def run_script(self, answers):
        r = subprocess.run(["bash", SCRIPT], input="\n".join(answers) + "\n", text=True,
                           capture_output=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def env_file(self):
        with open(os.path.join(self.dir, ".env")) as f:
            return dict(l.split("=", 1) for l in f.read().splitlines() if "=" in l and not l.startswith("#"))

    def secret(self, name):
        path = os.path.join(self.dir, "sekrety", name)
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with open(path) as f:
            return f.read()

    def test_first_run_and_rerun(self):
        out = self.run_script(["a@wp.pl", "b@gmail.com", "", "", "", "", "moje hasło", "abcd efgh ijkl mnop",
                               "", "", ""])
        env = self.env_file()
        self.assertEqual(env["POCZTA_WP_LOGIN"], "a@wp.pl")
        self.assertEqual(env["POCZTA_GMAIL_LOGIN"], "b@gmail.com")
        self.assertEqual(env["POCZTA_OUTLOOK_LOGIN"], "")
        self.assertEqual(env["POCZTA_CO_ILE"], "300")
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.dir, ".env")).st_mode), 0o600)
        self.assertEqual(self.secret("wp.haslo"), "moje hasło")      # spaces kept, no newline
        self.assertEqual(self.secret("gmail.haslo"), "abcdefghijklmnop")  # spaces removed
        self.assertNotIn("moje hasło", out)
        self.assertIn("pomijam Outlook i Hotmail", out)
        self.assertIn("wp: ? ", out)
        with open(self.calls) as f:
            calls = f.read().splitlines()
        self.assertEqual(calls, ["docker compose up -d --force-recreate", "docker restart poczta"])

        # Second run: Enter everywhere keeps every value; status lines come from the state files.
        with open(os.path.join(self.dir, "stan", "wp.json"), "w") as f:
            f.write('{\n "wynik": "blad",\n "blad": "Error: authentication failed"\n}')
        with open(os.path.join(self.dir, "stan", "gmail.json"), "w") as f:
            f.write('{\n "wynik": "w-toku"\n}')
        out = self.run_script([""] * 11)
        self.assertEqual(self.env_file()["POCZTA_WP_LOGIN"], "a@wp.pl")
        self.assertEqual(self.secret("wp.haslo"), "moje hasło")
        self.assertIn("wp: ❌ Error: authentication failed", out)
        self.assertIn("gmail: 🔄", out)

    def test_extra_gmail_password_asked_only_with_address(self):
        out = self.run_script(["", "", "e@gmail.com", "", "", "", "", "", "qrst uvwx yzab cdef", "", "", ""])
        self.assertEqual(self.env_file()["POCZTA_GMAIL2_LOGIN"], "e@gmail.com")
        self.assertEqual(self.env_file()["POCZTA_GMAIL3_LOGIN"], "")
        self.assertEqual(self.secret("gmail2.haslo"), "qrstuvwxyzabcdef")
        self.assertFalse(os.path.exists(os.path.join(self.dir, "sekrety", "gmail3.haslo")))
        self.assertIn("gmail3: ?", out)

    def test_microsoft_login_offered_with_client_id(self):
        self.run_script(["", "", "", "", "c@outlook.com", "d@hotmail.com", "", "", "cid-1", "t", "n"])
        self.assertEqual(self.env_file()["POCZTA_MS_CLIENT_ID"], "cid-1")
        with open(self.calls) as f:
            calls = f.read().splitlines()
        self.assertIn("docker compose run --rm poczta login outlook", calls)
        self.assertNotIn("docker compose run --rm poczta login hotmail", calls)

    def test_symlinked_secret_is_replaced_not_followed(self):
        target = os.path.join(self.tmp, "cel")
        with open(target, "w") as f:
            f.write("nietykalny")
        os.makedirs(os.path.join(self.dir, "sekrety"))
        os.symlink(target, os.path.join(self.dir, "sekrety", "wp.haslo"))
        self.run_script(["", "", "", "", "", "", "nowe", "", "", "", ""])
        with open(target) as f:
            self.assertEqual(f.read(), "nietykalny")
        self.assertFalse(os.path.islink(os.path.join(self.dir, "sekrety", "wp.haslo")))
        self.assertEqual(self.secret("wp.haslo"), "nowe")
        self.assertEqual([n for n in os.listdir(self.dir) if n.startswith(".poczta-konf")], [])

    def test_symlinked_env_refused(self):
        target = os.path.join(self.tmp, "cel")
        open(target, "w").close()
        os.symlink(target, os.path.join(self.dir, ".env"))
        r = subprocess.run(["bash", SCRIPT], input="\n" * 9, text=True, capture_output=True, env=self.env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("dowiązaniem", r.stderr)

    def test_env_template_not_read_from_directory(self):
        target = os.path.join(self.tmp, "tajne")
        with open(target, "w") as f:
            f.write("ROOT_ONLY_SECRET=x\n")
        os.remove(os.path.join(self.dir, ".env.example"))
        os.symlink(target, os.path.join(self.dir, ".env.example"))
        self.run_script([""] * 9)
        with open(os.path.join(self.dir, ".env")) as f:
            text = f.read()
        self.assertNotIn("ROOT_ONLY_SECRET", text)
        self.assertIn("POCZTA_WP_LOGIN=", text)

    def test_builtin_template_matches_example(self):
        with open(os.path.join(HERE, ".env.example")) as f:
            example = {l.split("=", 1)[0] for l in f if "=" in l and not l.startswith("#")}
        with open(SCRIPT) as f:
            script = f.read()
        for key in example:
            self.assertIn(f"\n{key}=", script)

    def test_drops_root_before_touching_files(self):
        with open(SCRIPT) as f:
            text = f.read()
        drop = text.index("exec setpriv --reuid=")
        self.assertLess(drop, text.index('cd "$DIR"'))
        self.assertLess(drop, text.index("mktemp"))
        self.assertIn("--init-groups", text)  # keeps the docker group of uid 1000

    def test_executable_and_syntax(self):
        self.assertTrue(os.access(SCRIPT, os.X_OK))
        self.assertEqual(subprocess.run(["bash", "-n", SCRIPT]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
