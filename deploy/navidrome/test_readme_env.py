"""The README's TS_AUTHKEY line keeps the other .env lines intact (HOM-1050 A2).

Runs the README line that writes the key in bash, in a temp dir, with the key on stdin.
  python3 deploy/navidrome/test_readme_env.py
"""
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def readme_line():
    with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
        return next(line.strip() for line in f if 'read -rs -p "Klucz Tailscale' in line)


class TsAuthKey(unittest.TestCase):
    def run_line(self, env_text, key):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, ".env"), "w") as f:
            f.write(env_text)
        subprocess.run(["bash", "-c", readme_line()], cwd=d, input=key, text=True, capture_output=True, timeout=10)
        with open(os.path.join(d, ".env")) as f:
            return f.read(), os.stat(os.path.join(d, ".env")).st_mode & 0o777

    def test_last_line_without_newline_is_kept(self):
        text, mode = self.run_line("TS_AUTHKEY=stary\nND_LASTFM_APIKEY=a\nND_LASTFM_SECRET=s", "tskey-nowy\n")
        self.assertEqual(text, "ND_LASTFM_APIKEY=a\nND_LASTFM_SECRET=s\nTS_AUTHKEY=tskey-nowy\n")
        self.assertEqual(mode, 0o600)

    def test_empty_key_leaves_env_unchanged(self):
        text, _ = self.run_line("ND_LASTFM_APIKEY=a\nTS_AUTHKEY=stary\n", "\n")
        self.assertEqual(text, "ND_LASTFM_APIKEY=a\nTS_AUTHKEY=stary\n")


if __name__ == "__main__":
    unittest.main()
