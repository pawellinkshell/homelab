"""The README's TS_AUTHKEY line keeps the other .env lines intact (HOM-1050 A2).

Runs the README line that writes the key in bash, in a temp dir, with the key on stdin.
  python3 deploy/navidrome/test_readme_env.py
"""
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
# chown and docker are only recorded, never run for real.
STUBS = 'chown() { echo "chown $*" >> calls.log; }; docker() { echo "docker $*" >> calls.log; }; '


def readme_line(marker='read -rs -p "Klucz Tailscale'):
    with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
        return next(line.strip() for line in f if marker in line)


def skill_line(skill, marker):
    path = os.path.join(HERE, "..", "..", ".ai/modules/navidrome/skills", skill, "SKILL.md")
    with open(path, encoding="utf-8") as f:
        line = next(l.strip().strip("`") for l in f if marker in l).replace("cd /opt/navidrome && ", "")
    return STUBS + line


def writers():
    """(line, stdin) of the four commands that rewrite navidrome's .env: two Tailscale, two Last.fm."""
    return ((readme_line(), "k\n"), (skill_line("music-node-login", 'read -rs -p "Klucz Tailscale'), "k\n"),
            (readme_line('read -rs -p "API key'), "k\ns\n"), (skill_line("lastfm-key", 'read -rs -p "API key'), "k\ns\n"))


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

    def test_lastfm_lines_keep_other_lastfm_keys(self):
        # HOM-1052 B2: only ND_LASTFM_APIKEY and ND_LASTFM_SECRET are replaced.
        for line, stdin in writers()[2:]:
            with self.subTest(line=line[:40]):
                text, _ = self.run_line("ND_LASTFM_APIKEY=a\nND_LASTFM_LANGUAGE=pl\nND_LASTFM_SECRET=b\n", stdin, line)
                self.assertEqual(text, "ND_LASTFM_LANGUAGE=pl\nND_LASTFM_APIKEY=k\nND_LASTFM_SECRET=s\n")

    def test_writers_wait_for_the_shared_lock(self):
        # HOM-1052 B2: no writer reads .env while another holds the lock on its directory.
        import fcntl  # Linux only, like the commands under test
        for line, stdin in writers():
            with self.subTest(line=line[:40]):
                d = tempfile.mkdtemp()
                env = os.path.join(d, ".env")
                with open(env, "w") as f:
                    f.write("X=1\n")
                fd = os.open(d, os.O_RDONLY)
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                    p = subprocess.Popen(["bash", "-c", line], cwd=d, stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    with self.assertRaises(subprocess.TimeoutExpired):
                        p.communicate(stdin, timeout=1)
                    with open(env, "a") as f:
                        f.write("Y=2\n")
                finally:
                    os.close(fd)
                p.communicate(timeout=10)
                with open(env) as f:
                    self.assertTrue(f.read().startswith("X=1\nY=2\n"))

    def test_lastfm_line_keeps_ts_key_without_newline(self):
        text, mode = self.run_line("ND_LASTFM_APIKEY=a\nTS_AUTHKEY=t", "newkey\nnewsecret\n", readme_line('read -rs -p "API key'))
        self.assertEqual(text, "TS_AUTHKEY=t\nND_LASTFM_APIKEY=newkey\nND_LASTFM_SECRET=newsecret\n")
        self.assertEqual(mode, 0o600)

    def test_chown_and_compose_need_a_successful_write(self):
        # HOM-1052 B3: no chown or compose after a failed cd, empty key or failed write.
        chown = "chown claude:claude .env\n"
        for (line, stdin), done in zip(writers()[1::2], (chown + "compose", chown)):
            done = done.replace("compose", "docker compose up -d\n")
            empty = "\n" * stdin.count("\n")
            for name, prefix, keys, calls in (("cd", "cd() { return 1; }; ", stdin, ""),
                                              ("write", "cd() { :; }; grep() { return 2; }; ", stdin, ""),
                                              ("empty key", "cd() { :; }; ", empty, ""),
                                              ("success", "cd() { :; }; ", stdin, done)):
                with self.subTest(case=name, line=done):
                    d = tempfile.mkdtemp()
                    with open(os.path.join(d, ".env"), "w") as f:
                        f.write("X=1\n")
                    # the stubbed cd stands in for "cd /opt/navidrome", which skill_line strips;
                    # the stubs come first so a failed cd cannot leave the real chown in place
                    cmd = prefix + STUBS + "cd /opt/navidrome && " + line[len(STUBS):]
                    subprocess.run(["bash", "-c", cmd], cwd=d, input=keys, text=True, capture_output=True, timeout=10)
                    log = os.path.join(d, "calls.log")
                    self.assertEqual(open(log).read() if os.path.exists(log) else "", calls)


if __name__ == "__main__":
    unittest.main()
