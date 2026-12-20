"""HOM-1820: git runs the commit-msg hook of this folder. Run: python3 .ai/platform/engine/checks/kod/test_hook.py"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class Hook(unittest.TestCase):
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
