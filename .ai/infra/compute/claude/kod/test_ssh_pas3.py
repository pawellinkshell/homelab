"""Lane 3 aliases connect only from Claude Code in CT 103 (HOM-2064)."""
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

CONF = pathlib.Path(__file__).with_name("ssh-pas3.conf")
# Stand-in for the real aliases: a ProxyCommand of their own shows that the guard let the call through.
ALIASES = "Host pve-ask asus-ask pve-op pve\n    HostName 127.0.0.1\n    ProxyCommand sh -c 'echo PRZESZLO >&2; exit 1'\n"


@unittest.skipUnless(shutil.which("ssh"), "no ssh client")
class Pas3(unittest.TestCase):
    def ssh(self, alias, claudecode):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
        if claudecode:
            env["CLAUDECODE"] = "1"
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d, "config")
            f.write_text(CONF.read_text(encoding="utf-8") + ALIASES, encoding="utf-8")
            f.chmod(0o600)
            return subprocess.run(["ssh", "-F", str(f), alias, "true"], env=env, capture_output=True,
                                  text=True, timeout=20, stdin=subprocess.DEVNULL).stderr

    def test_refused_outside_claude_code(self):
        for alias in ("pve-ask", "asus-ask", "PVE-ASK", "Asus-Ask"):
            with self.subTest(alias):
                err = self.ssh(alias, False)
                self.assertIn("Pas 3 zablokowany", err)
                self.assertNotIn("PRZESZLO", err)

    def test_claude_code_passes(self):
        for alias in ("pve-ask", "asus-ask"):
            with self.subTest(alias):
                self.assertIn("PRZESZLO", self.ssh(alias, True))

    def test_other_aliases_untouched(self):
        for alias in ("pve-op", "pve"):
            with self.subTest(alias):
                self.assertIn("PRZESZLO", self.ssh(alias, False))


if __name__ == "__main__":
    unittest.main()
