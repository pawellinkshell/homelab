#!/usr/bin/env python3
"""Tests for check_secrets.py (HOM-235)."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_secrets as cs  # noqa: E402


class SecretPaths(unittest.TestCase):
    def test_finds_stack_files(self):
        text = ("zapisz do /opt/paperless/.env, /opt/homepage/wud.env, /opt/immich-power-tools/power-tools.env, /opt/firefly/eb-private.pem "
                "i /opt/poczta/webmail/sekrety/webmail.passwd oraz /opt/jellyfin/admin-password.")
        self.assertEqual(cs.secret_paths(text), {
            "/opt/paperless/.env", "/opt/homepage/wud.env", "/opt/immich-power-tools/power-tools.env", "/opt/firefly/eb-private.pem",
            "/opt/poczta/webmail/sekrety/webmail.passwd", "/opt/jellyfin/admin-password"})

    def test_home_config_normalized(self):
        text = "/home/claude/.config/homelab/linear-token i ~/.config/homelab/orca-rejestr"
        self.assertEqual(cs.secret_paths(text),
                         {"~/.config/homelab/linear-token", "~/.config/homelab/orca-rejestr"})

    def test_etc_files(self):
        text = ("/etc/claude-gate/passwd /etc/pve-op/deploy_key.pub /etc/pve-op/deploy_key "
                "/etc/caddy/orca-auth.env")
        self.assertEqual(cs.secret_paths(text),
                         {"/etc/claude-gate/passwd", "/etc/pve-op/deploy_key",
                          "/etc/caddy/orca-auth.env"})

    def test_ignored(self):
        text = ("~/.config/homelab/automerge-disabled /opt/x/.env /opt/poczta/.env.example "
                "/opt/poczta/sekrety/../../../root /opt/poczta/sekrety/webmail.passwd.tmp")
        self.assertEqual(cs.secret_paths(text), set())

    def test_not_secrets(self):
        self.assertEqual(cs.secret_paths("/opt/homepage/config/services.yaml /etc/passwd"), set())


class Missing(unittest.TestCase):
    def test_exact_and_directory(self):
        reg = "| `/opt/paperless/sekrety/mcp/tokens.toml` | `~/.config/homelab/pve-token` |"
        used = {"/opt/paperless/sekrety/mcp", "/opt/paperless/sekrety/mcp/tokens.toml",
                "~/.config/homelab/pve-token", "/opt/spliit/.env"}
        self.assertEqual(cs.missing(reg, used), ["/opt/spliit/.env"])

    def test_registry_with_full_home(self):
        reg = "/home/claude/.config/homelab/linear-token"
        self.assertEqual(cs.missing(reg, {"~/.config/homelab/linear-token"}), [])


class SecretValues(unittest.TestCase):
    """HOM-524: values found, names and placeholders not. Fakes are concatenated (gitleaks)."""

    def test_value_found(self):
        tok = "gh" + "o_" + "Ab1" * 13
        self.assertEqual(cs.secret_values(f"GH_TOKEN={tok}"), [("github-token", tok)])
        self.assertEqual(cs.secret_values("DB_PASSWORD: 'q8Wn" + "2kLp9Zr4Xt7Y'"), [("assignment", "q8Wn2kLp9Zr4Xt7Y")])

    def test_names_pass(self):
        for text in ["GH_TOKEN w ~/.config/homelab/gh-token", "DB_PASSWORD=${DB_PASSWORD}",
                     "X_API_KEY={{HOMEPAGE_VAR_X_API_KEY}}", "TOKEN=$(cat /opt/x/.env)", "PASSWORD=changeme12345678"]:
            self.assertEqual(cs.secret_values(text), [], text)

    def test_redact(self):
        self.assertEqual(cs.redact("abcdefghijk"), "abcd…")


TOKEN = "gh" + "o_" + "Ab1" * 13
PASSWORD = "q8Wn" + "2kLp9Zr4Xt7Y"


class ExampleValues(unittest.TestCase):
    def test_value_is_a_finding(self):
        for line in ["DB_PASSWORD=hunter2", "export X_TOKEN='abc'", "# API_KEY=abc", "db_secret = abc # opis"]:
            self.assertEqual(len(cs.example_values([line])), 1, line)

    def test_empty_placeholder_and_id_pass(self):
        for line in ["DB_PASSWORD=", "DB_PASSWORD=   # wpisz", "DB_PASSWORD=\"\"", "DB_PASSWORD=changeme", "X_TOKEN=<token>",
                     "X_KEY=${X_KEY}", "PVE_TOKEN_ID=homepage@pve!homepage", "TZ=Europe/Warsaw"]:
            self.assertEqual(cs.example_values([line]), [], line)

    def test_current_example_files_pass(self):
        root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5))
        files = subprocess.run(["git", "-C", root, "ls-files", "-z", "*.example"], check=True,
                               capture_output=True, text=True).stdout.split("\0")[:-1]
        self.assertTrue(any(f.endswith("/.env.example") for f in files))
        for f in files:
            with open(os.path.join(root, f), encoding="utf-8") as fh:
                lines = fh.read().split("\n")
            self.assertEqual(cs.file_findings(f, list(enumerate(lines, 1)), lines), [], f)


class ChangedValues(unittest.TestCase):
    """HOM-691: the scan of a change, in a scratch repo."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(tmp.name)
        # a hook's GIT_DIR must not point these commands at the real repo
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(HOMELAB_BASE="base", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        p = mock.patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        self.git("init", "-q")
        self.write("old.txt", "a\nPASSWORD=%s\n%s" % (PASSWORD, "wiersz\n" * 20))
        self.commit()
        self.git("branch", "base")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(text if isinstance(text, bytes) else text.encode())

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def test_token_in_a_file_names_the_line_not_the_value(self):
        self.write("a/b.py", "x = 1\nt = '%s'\n" % TOKEN)
        self.write("a/.env.example", "X_TOKEN=%s\n" % TOKEN)
        for state in ("untracked", "committed"):
            if state == "committed":
                self.commit()
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cs.check_values(), 1, state)
            self.assertIn("a/b.py:2 github-token", out.getvalue())
            self.assertIn("a/.env.example:1 github-token", out.getvalue())
            self.assertNotIn(TOKEN, out.getvalue())

    def test_only_added_lines_count_and_a_move_adds_none(self):
        self.git("mv", "old.txt", "new.txt")
        with open("new.txt", "a") as fh:
            fh.write("koniec\n")
        self.commit()
        self.assertEqual(cs.changed_values("base"), [])
        with open("new.txt", "a") as fh:
            fh.write("x\x0cAPI_KEY=%s\n" % (PASSWORD + "z"))
        self.assertEqual(cs.changed_values("base"), ["new.txt:24 assignment q8Wn…"])

    def test_generic_rules_skip_tests_but_tokens_do_not(self):
        self.write("test_a.py", "PASSWORD = '%s'\n" % PASSWORD)
        self.assertEqual(cs.changed_values("base"), [])
        self.write("test_a.py", "T = '%s'\n" % TOKEN)
        self.assertEqual(len(cs.changed_values("base")), 1)

    def test_binary_and_big_files_are_refused(self):
        self.write("a.bin", b"a\0b")
        self.write("big.txt", "a\n" * cs.BLOB_LIMIT)
        self.assertEqual([f.split(":")[0] for f in cs.changed_values("base")], ["a.bin", "big.txt"])

    def test_rules_come_from_the_base(self):
        self.write(cs.SELF, "def file_findings(path, added, lines):\n    return ['base ' + path]\n")
        self.commit()
        self.git("branch", "-f", "base")
        self.write(cs.SELF, "def file_findings(path, added, lines):\n    return []\n")
        self.commit()
        self.assertEqual(cs.changed_values("base"), ["base " + cs.SELF])

    def test_unknown_base_fails(self):
        with mock.patch.dict(os.environ, {"HOMELAB_BASE": "brak"}), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cs.check_values(), 1)


if __name__ == "__main__":
    unittest.main()
