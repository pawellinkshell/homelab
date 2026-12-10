"""The .env writers in the README and the skills are safe (HOM-1050, HOM-1052, HOM-1060).

Runs each documented line that writes a key in bash, in a temp dir, with the key on stdin.
  python3 .ai/modules/navidrome/kod/test_readme_env.py
"""
import glob
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
# chown and docker are only recorded, never run for real.
STUBS = 'chown() { echo "chown $*" >> calls.log; }; docker() { echo "docker $*" >> calls.log; }; '


CD = "cd /opt/navidrome && "
README = os.path.join(HERE, "README.md")


def skill_path(skill):
    return os.path.join(HERE, "..", "..", ".ai/modules/navidrome/skills", skill, "SKILL.md")


def raw_line(path, marker):
    with open(path, encoding="utf-8") as f:
        return next(l.strip().strip("`") for l in f if marker in l)


def runnable(path, marker):
    """The documented line without its cd (the test runs it in a temp dir), behind the stubs."""
    return STUBS + raw_line(path, marker).replace(CD, "")


def readme_line(marker='read -rs -p "Klucz Tailscale'):
    return runnable(README, marker)


# (file, marker, stdin) of the four commands that rewrite navidrome's .env: two Tailscale, two Last.fm.
WRITERS = ((README, 'read -rs -p "Klucz Tailscale', "k\n"),
           (skill_path("music-node-login"), 'read -rs -p "Klucz Tailscale', "k\n"),
           (README, 'read -rs -p "API key', "k\ns\n"),
           (skill_path("lastfm-key"), 'read -rs -p "API key', "k\ns\n"))


def writers():
    return tuple((runnable(path, marker), stdin) for path, marker, stdin in WRITERS)


def backups(d):
    """(text, mode) of every .env backup in d."""
    return [(open(p).read(), os.stat(p).st_mode & 0o777) for p in sorted(glob.glob(os.path.join(d, ".env.bak.*")))]


class TsAuthKey(unittest.TestCase):
    def run_line(self, env_text, key, line=None):
        d = tempfile.mkdtemp()
        with open(os.path.join(d, ".env"), "w", encoding="utf-8") as f:
            f.write(env_text)
        subprocess.run(["bash", "-c", line or readme_line()], cwd=d, input=key, text=True, capture_output=True, timeout=10)
        with open(os.path.join(d, ".env"), encoding="utf-8") as f:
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
        old = "X=1\nTS_AUTHKEY=old\nND_LASTFM_APIKEY=old\nND_LASTFM_SECRET=old\n"
        ts = "X=1\nND_LASTFM_APIKEY=old\nND_LASTFM_SECRET=old\nTS_AUTHKEY=k\n"
        lastfm = "X=1\nTS_AUTHKEY=old\nND_LASTFM_APIKEY=k\nND_LASTFM_SECRET=s\n"
        for (line, stdin), expected in zip(writers(), (ts, ts, lastfm, lastfm)):
            with self.subTest(line=line[:40]):
                d = tempfile.mkdtemp()
                for name, text, mode in ((".env", old, 0o600), (".env.new", "X=1\n", 0o644)):
                    with open(os.path.join(d, name), "w") as f:
                        f.write(text)
                    os.chmod(os.path.join(d, name), mode)
                subprocess.run(["bash", "-c", line], cwd=d, input=stdin, text=True, capture_output=True, timeout=10)
                self.assertEqual(open(os.path.join(d, ".env")).read(), expected)
                self.assertEqual(os.stat(os.path.join(d, ".env")).st_mode & 0o777, 0o600)

    def test_restrictive_umask_keeps_env_and_backup_0600(self):
        # HOM-1060 B5 (run 82374ddd7c55): an inherited umask 0777 still gives a readable 0600 .env and backup.
        for (line, stdin), key in zip(writers(), ("TS_AUTHKEY=k", "TS_AUTHKEY=k", "ND_LASTFM_APIKEY=k", "ND_LASTFM_APIKEY=k")):
            with self.subTest(line=line[-60:]):
                d = tempfile.mkdtemp()
                env = os.path.join(d, ".env")
                with open(env, "w") as f:
                    f.write("X=1\n")
                os.chmod(env, 0o600)
                subprocess.run(["bash", "-c", "umask 0777; " + line], cwd=d, input=stdin, text=True,
                               capture_output=True, timeout=10)
                self.assertEqual(os.stat(env).st_mode & 0o777, 0o600)
                self.assertIn(key + "\n", open(env).read())
                self.assertEqual(backups(d), [("X=1\n", 0o600)])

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
                # HOM-1060: the backup is read under the same lock
                self.assertEqual([t for t, _ in backups(d)], ["X=1\nY=2\n"])

    def test_lastfm_line_keeps_ts_key_without_newline(self):
        text, mode = self.run_line("ND_LASTFM_APIKEY=a\nTS_AUTHKEY=t", "newkey\nnewsecret\n", readme_line('read -rs -p "API key'))
        self.assertEqual(text, "TS_AUTHKEY=t\nND_LASTFM_APIKEY=newkey\nND_LASTFM_SECRET=newsecret\n")
        self.assertEqual(mode, 0o600)

    def test_chown_and_compose_need_a_successful_write(self):
        # HOM-1060 A3: every writer starts with cd and runs nothing after a failed cd, empty key or failed write.
        chown = "chown claude:claude .env\n"
        node, lastfm = chown + "docker compose up -d\n", chown + "docker compose up -d navidrome\n"
        for (path, marker, stdin), done in zip(WRITERS, (node, node, lastfm, lastfm)):
            line = raw_line(path, marker)
            empty = "\n" * stdin.count("\n")
            for name, prefix, keys, calls in (("cd", "cd() { return 1; }; ", stdin, ""),
                                              ("write", "cd() { :; }; grep() { return 2; }; ", stdin, ""),
                                              ("move", "cd() { :; }; mv() { return 1; }; ", stdin, ""),
                                              ("empty key", "cd() { :; }; ", empty, ""),
                                              ("success", "cd() { :; }; ", stdin, done)):
                with self.subTest(case=name, path=os.path.basename(os.path.dirname(path)), marker=marker):
                    self.assertTrue(line.startswith(CD), line[:60])
                    d = tempfile.mkdtemp()
                    with open(os.path.join(d, ".env"), "w") as f:
                        f.write("X=1\n")
                    # the stubs come first so a failed cd cannot leave the real chown in place
                    subprocess.run(["bash", "-c", prefix + STUBS + line], cwd=d, input=keys, text=True,
                                   capture_output=True, timeout=10)
                    log = os.path.join(d, "calls.log")
                    self.assertEqual(open(log).read() if os.path.exists(log) else "", calls)
                    if name == "cd":
                        self.assertEqual(os.listdir(d), [".env"])
                    if name != "success":
                        self.assertEqual(open(os.path.join(d, ".env")).read(), "X=1\n")

    def test_every_documented_chown_and_compose_follows_cd(self):
        # HOM-1060 A3: no chown or compose line in the README or the skills runs after a failed cd.
        for path in (README, skill_path("music-node-login"), skill_path("lastfm-key")):
            with open(path, encoding="utf-8") as f:
                for line in f:
                    if "docker compose up" in line or "chown claude" in line:
                        with self.subTest(line=line.strip()[:60]):
                            self.assertIn(CD, line)

    def test_failed_chown_stops_compose(self):
        # HOM-1060 A3: compose never runs after a failed step.
        for path, marker, stdin in WRITERS:
            with self.subTest(path=os.path.basename(os.path.dirname(path)), marker=marker):
                d = tempfile.mkdtemp()
                cmd = "cd() { :; }; " + STUBS + "chown() { return 1; }; " + raw_line(path, marker)
                subprocess.run(["bash", "-c", cmd], cwd=d, input=stdin, text=True, capture_output=True, timeout=10)
                self.assertFalse(os.path.exists(os.path.join(d, "calls.log")))

    def test_writers_refuse_env_they_cannot_rewrite(self):
        # HOM-1060 B5: a line the filter would miss or cut means no change at all, with a message.
        for path, marker, stdin in WRITERS:
            line = STUBS + "cd() { :; }; " + raw_line(path, marker)
            keys = ("TS_AUTHKEY",) if "Tailscale" in marker else ("ND_LASTFM_APIKEY", "ND_LASTFM_SECRET")
            bad = [t.format(k) for k in keys for t in ("{} = x", "export {}=x", "  {}=x", "{}: x")]
            bad += ['X="a\n%s=in\nb"' % keys[0], "X='a\nb'", 'X="a \\"\nb"', "X='a # b\nc'", "X= 'a\nb'",
                    "X='a\\'\n%s=in\nb'" % keys[0],
                    "X=\u00a0'a\n%s=in\nb'" % keys[0], "X=\t\u0085\"a\n%s=in\nb\"" % keys[0]]
            for text in bad:
                with self.subTest(line=line[-60:], env=text):
                    d = tempfile.mkdtemp()
                    env = "A=1\n" + text + "\n"
                    with open(os.path.join(d, ".env"), "w", encoding="utf-8") as f:
                        f.write(env)
                    r = subprocess.run(["bash", "-c", line], cwd=d, input=stdin, text=True,
                                       capture_output=True, timeout=10)
                    self.assertEqual(open(os.path.join(d, ".env"), encoding="utf-8").read(), env)
                    self.assertEqual(os.listdir(d), [".env"])
                    self.assertIn("nic nie zmieniono", r.stderr)

    def test_writers_never_touch_env_they_do_not_replace(self):
        # HOM-1060 B5: a refused .env keeps its timestamps, and a failed write never creates an absent one.
        for path, marker, stdin in WRITERS:
            line = STUBS + "cd() { :; }; " + raw_line(path, marker)
            with self.subTest(path=os.path.basename(os.path.dirname(path)), marker=marker, case="refused"):
                d = tempfile.mkdtemp()
                env = os.path.join(d, ".env")
                with open(env, "w") as f:
                    f.write("A=1\nX='a\n")
                os.utime(env, (1000000000, 1000000000))
                subprocess.run(["bash", "-c", line], cwd=d, input=stdin, text=True, capture_output=True, timeout=10)
                self.assertEqual(os.stat(env).st_mtime, 1000000000)
            with self.subTest(path=os.path.basename(os.path.dirname(path)), marker=marker, case="absent"):
                d = tempfile.mkdtemp()
                subprocess.run(["bash", "-c", "mv() { return 1; }; " + line], cwd=d, input=stdin, text=True,
                               capture_output=True, timeout=10)
                self.assertFalse(os.path.exists(os.path.join(d, ".env")))
            with self.subTest(path=os.path.basename(os.path.dirname(path)), marker=marker, case="absent ok"):
                d = tempfile.mkdtemp()
                subprocess.run(["bash", "-c", line], cwd=d, input=stdin, text=True, capture_output=True, timeout=10)
                text = open(os.path.join(d, ".env")).read()
                self.assertTrue(text.startswith("TS_AUTHKEY=k" if "Tailscale" in marker else "ND_LASTFM_APIKEY=k"), text)
                self.assertEqual(os.stat(os.path.join(d, ".env")).st_mode & 0o777, 0o600)

    def test_writers_accept_a_normal_env(self):
        # HOM-1060 B5: comments, closed quotes and other keys do not block a write.
        env = ("# it's ND_LASTFM_APIKEY and TS_AUTHKEY\n\nND_LASTFM_APIKEY=a\nND_LASTFM_SECRET=b\n"
               "ND_LASTFM_LANGUAGE=pl\nTS_AUTHKEY=t\nQ=\"x y\"\nR='z'\nS=\"say \\\"hi\"\n"
               "ND_LASTFM_SECRET_FILE=x\nTS_AUTHKEY_X=y\nOLD_TS_AUTHKEY=z\nOLD_ND_LASTFM_APIKEY=w\n"
               "ND_A=pl # requires ND_LASTFM_APIKEY and ND_LASTFM_SECRET\nTS_B=1 # not TS_AUTHKEY\n"
               # HOM-1060 B5 (run 5ebe1b4e86cd): quotes count only where a value opens with one
               "ND_LASTFM_LANGUAGE=pl # user's preference\nT=it's\nQ=\"it's\"\nR='say \"hi\"'\nU=x # \"odd\n"
               "\u00a0# TS_AUTHKEY ND_LASTFM_APIKEY ND_LASTFM_SECRET\n\t\u2003# 'x\n")
        for path, marker, stdin in WRITERS:
            with self.subTest(path=os.path.basename(os.path.dirname(path)), marker=marker):
                text, _ = self.run_line(env, stdin, runnable(path, marker))
                new = ("TS_AUTHKEY=k\n",) if "Tailscale" in marker else ("ND_LASTFM_APIKEY=k\n", "ND_LASTFM_SECRET=s\n")
                self.assertTrue(text.endswith("".join(new)), text)
                for kept in ("ND_LASTFM_LANGUAGE=pl", "ND_LASTFM_SECRET_FILE=x", "TS_AUTHKEY_X=y",
                             "OLD_TS_AUTHKEY=z", "OLD_ND_LASTFM_APIKEY=w",
                             "ND_A=pl # requires ND_LASTFM_APIKEY and ND_LASTFM_SECRET", "TS_B=1 # not TS_AUTHKEY",
                             "ND_LASTFM_LANGUAGE=pl # user's preference", "T=it's", "Q=\"it's\"",
                             "R='say \"hi\"'", "U=x # \"odd",
                             "\u00a0# TS_AUTHKEY ND_LASTFM_APIKEY ND_LASTFM_SECRET", "\t\u2003# 'x"):
                    self.assertIn(kept + "\n", text)

    def test_blanks_and_escapes_follow_compose(self):
        # HOM-1060 B5 (run b7b3215ca5d9): blanks and \ as compose-go dotenv/parser.go reads them:
        # unicode.IsSpace before a comment #, isSpace (\t \v \f \r space NEL NBSP) before a quote, \ escapes any next char.
        comment_blanks = (" ", "\t", "\v", "\f", "\u00a0", "\u0085", "\u2003", "\u3000")
        quote_blanks = (" ", "\t", "\v", "\f", "\u00a0", "\u0085")
        letters = ("\u00c9", "\u0141", "\u00d3")
        for path, marker, stdin in WRITERS:
            key = "TS_AUTHKEY" if "Tailscale" in marker else "ND_LASTFM_APIKEY"
            line = STUBS + "cd() { :; }; " + raw_line(path, marker)
            ok = [c + "# %s X='a" % key for c in comment_blanks] + ["X=%s'a" % c for c in ("\u2003",) + letters]
            ok += ["X=\u00d3'Brien", 'X="a\\\\"', "X='a\\\\'", 'X="a\\\\"\nb"', "X='a\\\\' # it's"]
            refused = [c + "# X='a" for c in letters] + ["X=%s'a\n%s=in\nb'" % (c, key) for c in quote_blanks]
            for text, accept in [(t, True) for t in ok] + [(t, False) for t in refused]:
                with self.subTest(path=os.path.basename(os.path.dirname(path)), marker=marker, env=text):
                    d = tempfile.mkdtemp()
                    env = "A=1\n" + text + "\n"
                    with open(os.path.join(d, ".env"), "w", encoding="utf-8", newline="") as f:
                        f.write(env)
                    r = subprocess.run(["bash", "-c", line], cwd=d, input=stdin, text=True,
                                       capture_output=True, timeout=10)
                    with open(os.path.join(d, ".env"), encoding="utf-8", newline="") as f:
                        new = f.read()
                    if accept:
                        self.assertTrue(new.startswith(env) and new.endswith("=s\n" if "API" in marker else "=k\n"),
                                        (new, r.stderr))
                    else:
                        self.assertEqual(new, env)
                        self.assertIn("nic nie zmieniono", r.stderr)

    def test_writers_back_up_env_first(self):
        # HOM-1060 A3: each run keeps the old .env in a new 0600 file and never overwrites an earlier copy.
        old_env = "ND_LASTFM_APIKEY=a\n"
        for line, stdin in writers():
            for env_text, fail in ((old_env, ""), (old_env, "cp() { return 1; }; "), (None, "")):
                with self.subTest(line=line[-60:], env=env_text, fail=fail):
                    d = tempfile.mkdtemp()
                    env, earlier = os.path.join(d, ".env"), os.path.join(d, ".env.bak.earlier")
                    for path, text in ((env, env_text), (earlier, "earlier\n")):
                        if text is not None:
                            with open(path, "w") as f:
                                f.write(text)
                            os.chmod(path, 0o600)
                    for _ in range(2):
                        subprocess.run(["bash", "-c", fail + line], cwd=d, input=stdin, text=True,
                                       capture_output=True, timeout=10)
                    self.assertEqual(open(earlier).read(), "earlier\n")
                    if fail:
                        self.assertEqual(open(env).read(), old_env)
                    elif env_text:
                        self.assertIn((old_env, 0o600), backups(d))
                        self.assertEqual(len(backups(d)), 3)


if __name__ == "__main__":
    unittest.main()
