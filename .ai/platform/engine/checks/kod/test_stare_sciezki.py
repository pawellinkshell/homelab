"""HOM-1820: each stub in scripts/checks runs the file in its new folder. Run: python3 .ai/platform/engine/checks/kod/test_stare_sciezki.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
STUBS = sorted(p.relative_to(ROOT / "scripts/checks").as_posix() for p in (ROOT / "scripts/checks").rglob("*")
               if p.is_file() and "__pycache__" not in p.parts)


class Stubs(unittest.TestCase):
    def test_forwards_argv_and_exit_code(self):
        self.assertEqual(STUBS, ['check_forma.py', 'check_homepage.py', 'check_ip_map.py', 'check_pr_ci_claim.py'])
        for n in STUBS:
            with self.subTest(n), tempfile.TemporaryDirectory() as d:
                old, new = Path(d, "scripts/checks", n), Path(d, ".ai/platform/engine/checks/kod", n)
                for p in (old, new):
                    p.parent.mkdir(parents=True)
                shutil.copy(ROOT / "scripts/checks" / n, old)
                new.write_text("import sys\nprint(len(sys.argv) - 1, *sys.argv[1:], sep=':')\nsys.exit(7)\n")
                r = subprocess.run([sys.executable, str(old), "--x", "a b"], cwd=d, capture_output=True, text=True, timeout=60)
                self.assertEqual((r.returncode, r.stdout.strip()), (7, "2:--x:a b"), r.stderr)

    def test_hook_rejects_a_bad_commit(self):
        """A2: a real commit in a clone with core.hooksPath on the new folder."""
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(HERE, Path(d, ".ai/platform/engine/checks/kod"), ignore=shutil.ignore_patterns("__pycache__"))
            git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t.invalid", *a],
                                            cwd=d, env=env, capture_output=True, text=True, timeout=60)
            git("init", "-q")
            git("config", "core.hooksPath", ".ai/platform/engine/checks/kod/hooks")
            bad = git("commit", "--allow-empty", "-m", "bez typu")
            self.assertNotEqual(bad.returncode, 0, bad.stdout)
            self.assertNotEqual(git("rev-parse", "-q", "--verify", "HEAD").returncode, 0)
            good = git("commit", "--allow-empty", "-m", "feat: hook path (HOM-1820)")
            self.assertEqual(good.returncode, 0, good.stderr)


if __name__ == "__main__":
    unittest.main()
