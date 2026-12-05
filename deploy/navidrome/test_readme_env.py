"""The README's TS_AUTHKEY line keeps the other .env lines intact (HOM-1050 A2).

Runs the README line that writes the key in bash, in a temp dir, with the key on stdin.
  python3 deploy/navidrome/test_readme_env.py
"""
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def readme_line(marker='read -rs -p "Klucz Tailscale'):
    with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
        return next(line.strip() for line in f if marker in line)


def writers():
    """(line, stdin) of the three commands that rewrite navidrome's .env."""
    with open(os.path.join(HERE, "..", "..", ".ai/modules/navidrome/skills/lastfm-key/SKILL.md"), encoding="utf-8") as f:
        skill = next(l.strip().strip("`") for l in f if 'read -rs -p "API key' in l).replace("cd /opt/navidrome && ", "")
    return ((readme_line(), "k\n"), (readme_line('read -rs -p "API key'), "k\ns\n"), (skill, "k\ns\n"))


class TsAuthKey(unittest.TestCase):
    def run_line(self, env_text, key, line=None):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, ".env"), "w") as f:
            f.write(env_text)
        subprocess.run(["bash", "-c", line or readme_line()], cwd=d, input=key, text=True, capture_output=True, timeout=10)
        with open(os.path.join(d, ".env")) as f:
            return f.read(), os.stat(os.path.join(d, ".env")).st_mode & 0o777

    def test_last_line_without_newline_is_kept(self):
        text, mode = self.run_line("TS_AUTHKEY=stary\nND_LASTFM_APIKEY=a\nND_LASTFM_SECRET=s", "tskey-nowy\n")
        self.assertEqual(text, "ND_LASTFM_APIKEY=a\nND_LASTFM_SECRET=s\nTS_AUTHKEY=tskey-nowy\n")
        self.assertEqual(mode, 0o600)

    def test_empty_key_leaves_env_unchanged(self):
        text, _ = self.run_line("ND_LASTFM_APIKEY=a\nTS_AUTHKEY=stary\n", "\n")
        self.assertEqual(text, "ND_LASTFM_APIKEY=a\nTS_AUTHKEY=stary\n")

    def test_stale_env_new_does_not_loosen_mode(self):
        # HOM-1052 A2: a leftover .env.new with 0644 does not leave .env readable by others.
        for line, stdin in writers():
            with self.subTest(line=line[:40]):
                d = tempfile.mkdtemp()
                for name, mode in ((".env", 0o600), (".env.new", 0o644)):
                    with open(os.path.join(d, name), "w") as f:
                        f.write("X=1\n")
                    os.chmod(os.path.join(d, name), mode)
                subprocess.run(["bash", "-c", line], cwd=d, input=stdin, text=True, capture_output=True, timeout=10)
                self.assertIn("X=1\n", open(os.path.join(d, ".env")).read())
                self.assertEqual(os.stat(os.path.join(d, ".env")).st_mode & 0o777, 0o600)

    def test_grep_error_leaves_env_unchanged(self):
        # HOM-1052: a read error of grep (status 2) never replaces .env with a partial file.
        for line, stdin in writers():
            with self.subTest(line=line[:40]):
                text, _ = self.run_line("X=1\n", stdin, "grep() { return 2; }; " + line)
                self.assertEqual(text, "X=1\n")

    def test_lastfm_line_keeps_ts_key_without_newline(self):
        text, mode = self.run_line("ND_LASTFM_APIKEY=a\nTS_AUTHKEY=t", "newkey\nnewsecret\n", readme_line('read -rs -p "API key'))
        self.assertEqual(text, "TS_AUTHKEY=t\nND_LASTFM_APIKEY=newkey\nND_LASTFM_SECRET=newsecret\n")
        self.assertEqual(mode, 0o600)


if __name__ == "__main__":
    unittest.main()
