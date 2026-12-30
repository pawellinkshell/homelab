#!/usr/bin/env python3
"""Tests of run_checks.py: parallel oracle scripts (HOM-862 A1) and the result cache (HOM-862 A2).

Every test points RUN_CHECKS_CACHE at a temp dir: the host's cache is never read or written."""
import contextlib
import copy
import io
import os
import signal
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import matrix  # noqa: E402
import run_checks  # noqa: E402

M = matrix.load()


def script(d, name, body):
    path = os.path.join(d, name)
    with open(path, "w") as f:
        f.write(textwrap.dedent(body))
    return path


def call_main(argv, env=None):
    """(exit code, stdout) of run_checks.main() with argv, CI unset unless env sets it."""
    out = io.StringIO()
    base_env = {"CI": "", "PR_AUTHOR": ""}
    base_env.update(env or {})
    with mock.patch.dict(os.environ, base_env), \
            mock.patch.object(sys, "argv", ["run_checks.py", *argv]), \
            contextlib.redirect_stdout(out):
        rc = run_checks.main()
    return rc, out.getvalue()


class TestParallel(unittest.TestCase):
    """HOM-862 A1: oracle scripts run in a bounded pool; output, summary, exit code and ledger
    events are the same as in a serial run."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.cache = os.path.join(self.d, "cache")

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, units, jobs, record=None):
        with mock.patch.object(run_checks, "changed_files", return_value=(["README.md"], set())), \
                mock.patch.object(run_checks, "select", return_value=units), \
                mock.patch.object(run_checks, "issue_of", return_value="HOM-1"), \
                mock.patch.object(run_checks, "record", record or mock.Mock()):
            return call_main(["--base", "HEAD", "--no-cache", "--jobs", str(jobs)],
                             {"RUN_CHECKS_CACHE": self.cache})

    def test_scripts_run_concurrently(self):
        # Zakładając two scripts that each wait for the other's marker file,
        # gdy run_checks runs them with --jobs 2, wtedy both see the other (they ran at once).
        body = """\
            import os, sys, time
            me, other = sys.argv[0] + ".started", %r
            open(me, "w").close()
            end = time.time() + 5
            while time.time() < end:
                if os.path.exists(other):
                    print("saw the other script")
                    sys.exit(0)
                time.sleep(0.05)
            print("the other script never started")
            sys.exit(1)
            """
        a = os.path.join(self.d, "a.py")
        b = os.path.join(self.d, "b.py")
        script(self.d, "a.py", body % (b + ".started"))
        script(self.d, "b.py", body % (a + ".started"))
        rc, out = self.run_with([("links", a, "t"), ("links", b, "t")], 2)
        self.assertEqual(rc, 0, out)

    def test_parallel_output_equals_serial(self):
        # Zakładając three scripts that finish in the reverse order and one of them fails,
        # gdy run_checks runs them with --jobs 1 and with --jobs 3,
        # wtedy stdout, the summary, the exit code and the ledger results are identical.
        slow = script(self.d, "slow.py", """\
            import time; time.sleep(0.6); print("slow out")
            """)
        fail = script(self.d, "fail.py", """\
            import sys, time; time.sleep(0.3); print("fail line 1"); print("fail line 2"); sys.exit(3)
            """)
        fast = script(self.d, "fast.py", """\
            print("WARN fast"); print("noise"); print("fast out")
            """)
        units = [("links", slow, "t"), ("okf", fail, "t"), ("check-tests", fast, "t")]
        rec1, rec3 = mock.Mock(), mock.Mock()
        rc1, out1 = self.run_with(units, 1, rec1)
        rc3, out3 = self.run_with(units, 3, rec3)
        self.assertEqual((rc1, out1), (rc3, out3))
        self.assertEqual(rc1, 1)
        self.assertEqual(rec1.call_args, rec3.call_args)
        self.assertEqual([r[2] for r in rec1.call_args.args[0]], ["slow.py", "fail.py", "fast.py"])
        self.assertLess(out1.index("slow out"), out1.index("fail line 2"))
        self.assertLess(out1.index("fail line 2"), out1.index("fast out"))

    def test_same_script_of_two_oracles_runs_once(self):
        # A script listed by two oracles (check-tests and okf-check-tests) runs once; both get its result.
        counter = os.path.join(self.d, "count")
        s = script(self.d, "c.py", """\
            open(%r, "a").write("x")
            print("ok")
            """ % counter)
        rec = mock.Mock()
        rc, out = self.run_with([("check-tests", s, "t"), ("okf-check-tests", s, "t")], 2, rec)
        self.assertEqual(rc, 0, out)
        with open(counter) as f:
            self.assertEqual(f.read(), "x")
        self.assertEqual([r[0] for r in rec.call_args.args[0]], ["check-tests", "okf-check-tests"])

    def test_jobs_default_is_bounded(self):
        with mock.patch.dict(os.environ, {"RUN_CHECKS_JOBS": ""}):
            n = run_checks.default_jobs()
        self.assertGreaterEqual(n, 1)
        self.assertLessEqual(n, run_checks.MAX_JOBS)
        with mock.patch.dict(os.environ, {"RUN_CHECKS_JOBS": "1"}):
            self.assertEqual(run_checks.default_jobs(), 1)


class TestCache(unittest.TestCase):
    """HOM-862 A2: an oracle's PASS for the same tree, base, commit messages, script and matrix
    entry comes from the per-host cache; anything else runs the script again."""

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                              cwd=self.repo, check=True, capture_output=True, text=True).stdout

    def commit(self, path, text, msg):
        with open(os.path.join(self.repo, path), "w") as f:
            f.write(text)
        self.git("add", path)
        self.git("commit", "-qm", msg)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.repo = os.path.join(d, "repo")
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.commit("a.txt", "1", "first")
        self.commit("a.txt", "2", "second")
        self.git("checkout", "-qb", "hom-1-x")
        self.commit("b.txt", "b", "change (HOM-1)")
        self.cache = os.path.join(d, "cache")
        self.counter = os.path.join(d, "count")
        self.fail_flag = os.path.join(d, "fail")
        # the script lives outside the repo, so it does not dirty the tree
        self.script = script(d, "oracle.py", """\
            import os, sys
            open(%r, "a").write("x")
            print("WARN from oracle")
            print("oracle done")
            sys.exit(1 if os.path.exists(%r) else 0)
            """ % (self.counter, self.fail_flag))
        self.cwd = os.getcwd()
        os.chdir(self.repo)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def runs(self):
        if not os.path.exists(self.counter):
            return 0
        with open(self.counter) as f:
            return len(f.read())

    def check(self, *extra, m=None, base="main"):
        with mock.patch.object(run_checks, "select", return_value=[("links", self.script, "t")]), \
                mock.patch.object(run_checks.matrix, "load", return_value=m or M):
            return call_main(["--base", base, "--no-events", "--jobs", "2", *extra],
                             {"RUN_CHECKS_CACHE": self.cache})

    def test_changed_files_have_unquoted_names(self):
        # HOM-1149 A3: modified, deleted and untracked files whose names Git C-quotes without -z
        for name in ("ż.yml", 'del\t"ż".yml'):
            self.commit(name, "1", "base")
        self.git("branch", "-f", "main")
        self.commit("ż.yml", "2", "modify")
        self.git("rm", "-q", 'del\t"ż".yml')
        with open('new\t"ż".yml', "w") as f:
            f.write("1")
        changed, removed = run_checks.changed_files("main")
        self.assertCountEqual(changed, ["ż.yml", 'del\t"ż".yml', 'new\t"ż".yml'])
        self.assertEqual(removed, {'del\t"ż".yml'})

    def test_same_tree_uses_the_cache(self):
        # Zakładając a passing oracle on a clean tree, gdy run_checks runs twice,
        # wtedy the script runs once and the second run prints the same result from the cache.
        rc1, out1 = self.check()
        rc2, out2 = self.check()
        self.assertEqual((rc1, rc2), (0, 0), out1 + out2)
        self.assertEqual(self.runs(), 1)
        self.assertIn("oracle done", out2)
        self.assertIn("PASS  static     links: oracle.py", out2)
        self.assertTrue(os.listdir(self.cache))

    def test_changed_commit_message_misses(self):
        self.check()
        self.git("commit", "-q", "--amend", "-m", "other message (HOM-1)")
        self.check()
        self.assertEqual(self.runs(), 2)

    def test_changed_base_misses(self):
        self.check(base="main")
        self.check(base="main~1")
        self.assertEqual(self.runs(), 2)

    def test_changed_matrix_entry_misses(self):
        self.check()
        m = copy.deepcopy(M)
        m["oracles"]["links"]["what"] = "changed"
        self.check(m=m)
        self.assertEqual(self.runs(), 2)

    def test_changed_tree_misses(self):
        self.check()
        self.commit("b.txt", "b2", "change again (HOM-1)")
        self.check()
        self.assertEqual(self.runs(), 2)

    def test_dirty_tree_is_not_cached(self):
        with open(os.path.join(self.repo, "untracked.txt"), "w") as f:
            f.write("u")
        self.check()
        self.check()
        self.assertEqual(self.runs(), 2)
        self.assertFalse(os.path.isdir(self.cache) and os.listdir(self.cache))

    def test_failure_is_not_cached(self):
        open(self.fail_flag, "w").close()
        rc1, _ = self.check()
        rc2, _ = self.check()
        self.assertEqual((rc1, rc2), (1, 1))
        self.assertEqual(self.runs(), 2)

    def test_no_cache_flag_runs_again(self):
        self.check()
        self.check("--no-cache")
        self.assertEqual(self.runs(), 2)

    def test_ci_does_not_use_the_cache(self):
        self.check()
        with mock.patch.object(run_checks, "select", return_value=[("links", self.script, "t")]):
            call_main(["--base", "main", "--no-events"], {"RUN_CHECKS_CACHE": self.cache, "CI": "true"})
        self.assertEqual(self.runs(), 2)

    def test_default_dir_is_user_state_not_tmp(self):
        with mock.patch.dict(os.environ, {"RUN_CHECKS_CACHE": "", "HOME": "/home/u", "XDG_STATE_HOME": ""}):
            self.assertEqual(run_checks.cache_dir(), "/home/u/.local/state/homelab/run-checks")


def harness(d, script_path):
    """A process that runs one oracle script through run_checks.run_script after install_stop,
    as main() does: the stop handler sees what is still running."""
    return script(d, "harness.py", """\
        import concurrent.futures, sys
        sys.path.insert(0, %r)
        import run_checks
        run_checks.install_stop()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            print(pool.submit(run_checks.run_script, %r, None).result())
        """ % (HERE, script_path))


def sleeper(d, name="sleepy.py"):
    """An oracle script that writes its pid, then hangs."""
    pidfile = os.path.join(d, name + ".pid")
    return script(d, name, """\
        import os, time
        open(%r, "w").write(str(os.getpid()))
        time.sleep(60)
        """ % pidfile), pidfile


def wait_for(path, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if os.path.exists(path) and open(path).read().strip():
            return int(open(path).read())
        time.sleep(0.05)
    raise AssertionError("no %s" % path)


def gone(pid, seconds=5):
    """The process ended and is not left behind (no /proc entry, or only a zombie)."""
    end = time.time() + seconds
    while time.time() < end:
        try:
            with open("/proc/%d/stat" % pid) as f:
                if f.read().split(")")[-1].split()[0] == "Z":
                    return True
        except OSError:
            return True
        time.sleep(0.05)
    return False


@unittest.skipUnless(os.path.isdir("/proc"), "needs /proc (Linux)")
class TestStop(unittest.TestCase):
    """HOM-887 A1: stopped by SIGTERM, run_checks names the checks still running, kills them and
    exits 124."""

    def test_sigterm_names_and_kills_the_running_checks(self):
        with tempfile.TemporaryDirectory() as d:
            path, pidfile = sleeper(d)
            p = subprocess.Popen([sys.executable, harness(d, path)], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
            child = wait_for(pidfile)
            p.send_signal(signal.SIGTERM)
            out, _ = p.communicate(timeout=10)
            self.assertEqual(p.returncode, run_checks.STOP_EXIT, out)
            self.assertIn("still running: sleepy.py", out)
            self.assertTrue(gone(child), "the oracle script outlived run_checks")
            self.assertEqual(run_checks.STOP_EXIT, 124)


class TestDeployDocsUnderAll(unittest.TestCase):
    """HOM-2133: --all must not fail deploy-docs on files the normal selection would not give it."""

    def run_all(self, path):
        real = run_checks.select  # builtins only: no test scripts run here

        def builtins(*a, **k):
            return [u for u in real(*a, **k) if u[1] is None]

        with mock.patch.object(run_checks, "changed_files", return_value=([path], set())), \
                mock.patch.object(run_checks, "select", builtins):
            return call_main(["--base", "HEAD", "--all", "--no-cache", "--no-events"])

    def test_engine_file_without_docs_passes(self):
        rc, out = self.run_all(".ai/platform/engine/tokens/kod/test_task_cost.py")
        self.assertEqual(rc, 0, out)

    def test_stack_file_without_docs_still_fails(self):
        rc, out = self.run_all(".ai/modules/homepage/kod/compose.yml")
        self.assertEqual(rc, 1, out)
        self.assertIn("deploy-docs", out)


if __name__ == "__main__":
    unittest.main()
