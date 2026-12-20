"""Tests of .ai/platform/engine/langfuse/kod/langfuse-laptop (HOM-976)."""
import importlib.machinery
import importlib.util
import io
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("langfuse_laptop", str(HERE / "langfuse-laptop"))
spec = importlib.util.spec_from_loader("langfuse_laptop", loader)
ll = importlib.util.module_from_spec(spec)
loader.exec_module(ll)


class Args(unittest.TestCase):
    def test_bad_args_print_usage(self):
        with unittest.mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(ll.main([]), 2)
            self.assertEqual(ll.main(["uruchom", "ct103"]), 2)


class Install(unittest.TestCase):
    def test_refuses_without_key(self):
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.object(ll, "HOME", Path(d)), \
                unittest.mock.patch.object(ll, "checkout") as co:
            with self.assertRaises(SystemExit) as cm:
                ll.instaluj("wsl")
            self.assertIn("langfuse-wsl", str(cm.exception))
            co.assert_not_called()

    def test_systemd_units(self):
        with unittest.mock.patch.object(ll, "DIR", Path("/home/a b/ro")):
            u = ll.systemd_units("wsl")
        # review B1: the path is one quoted ExecStart argument, spaces included
        self.assertIn('ExecStart=/usr/bin/python3 "/home/a b/ro/.ai/platform/engine/langfuse/kod/langfuse-laptop" uruchom wsl',
                      u["homelab-langfuse.service"])
        self.assertIn("OnUnitActiveSec=10min", u["homelab-langfuse.timer"])
        self.assertIn("Persistent=true", u["homelab-langfuse.timer"])

    def test_windows_task_every_10_min_with_pythonw(self):
        with tempfile.TemporaryDirectory() as d:
            pyw = Path(d, "pythonw.exe")
            pyw.write_text("")
            with unittest.mock.patch.object(ll.sys, "executable", str(Path(d, "python.exe"))):
                cmd = ll.windows_task("laptop")
        self.assertEqual(cmd[:4], ["schtasks", "/Create", "/F", "/TN"])
        self.assertIn("/MO", cmd)
        self.assertEqual(cmd[cmd.index("/MO") + 1], "10")
        self.assertTrue(cmd[-1].startswith('"%s"' % pyw))
        self.assertTrue(cmd[-1].endswith("uruchom laptop"))


class Tick(unittest.TestCase):
    def test_run_sets_source_and_logs(self):
        with tempfile.TemporaryDirectory() as d:
            dir_ = Path(d, "ro")
            (dir_ / ".ai/platform/engine/langfuse/kod").mkdir(parents=True)
            (dir_ / ".ai/platform/engine/langfuse/kod/langfuse-import").write_text("")
            log = Path(d, "x.log")
            seen = {}

            def run(cmd, env=None, **kw):
                seen["env"] = env
                return unittest.mock.Mock(returncode=0, stdout="langfuse-import: 1 files", stderr="")
            with unittest.mock.patch.multiple(ll, DIR=dir_, LOG=log, checkout=lambda: "git: offline"), \
                    unittest.mock.patch.object(ll, "run", run):
                self.assertEqual(ll.uruchom("wsl"), 0)
            self.assertEqual(seen["env"]["LANGFUSE_ZRODLO"], "wsl")
            text = log.read_text(encoding="utf-8")
            self.assertIn("git: offline", text)
            self.assertIn("rc=0 langfuse-import: 1 files", text)

    def test_reverted_script_removes_its_schedule(self):
        """review B4: after a pull without this script, the tick removes the task or timer itself."""
        with tempfile.TemporaryDirectory() as d:
            removed = []
            with unittest.mock.patch.multiple(ll, DIR=Path(d, "ro"), LOG=Path(d, "x.log"), checkout=lambda: None), \
                    unittest.mock.patch.object(ll, "usun", side_effect=lambda s: removed.append(s) or 0):
                self.assertEqual(ll.uruchom("laptop"), 0)
            self.assertEqual(removed, ["laptop"])
            self.assertIn("schedule removed", Path(d, "x.log").read_text(encoding="utf-8"))

    def test_failed_self_removal_is_reported(self):
        """review B4 (round 3): a failed removal is an error, not a logged success."""
        with tempfile.TemporaryDirectory() as d:
            with unittest.mock.patch.multiple(ll, DIR=Path(d, "ro"), LOG=Path(d, "x.log"), checkout=lambda: None), \
                    unittest.mock.patch.object(ll, "usun", return_value=1):
                self.assertEqual(ll.uruchom("wsl"), 1)
            self.assertIn("removal failed", Path(d, "x.log").read_text(encoding="utf-8"))

    def test_dir_has_no_env_override(self):
        """review B1 (round 3): the schedule and the installer use one fixed checkout."""
        src = (HERE / "langfuse-laptop").read_text(encoding="utf-8")
        self.assertNotIn("LANGFUSE_LAPTOP_DIR", src)

    def test_log_is_cut(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d, "x.log")
            log.write_bytes(b"a" * (ll.LOG_MAX + 10))
            ll.log("nowa linia", path=log)
            self.assertLess(log.stat().st_size, ll.LOG_MAX)
            self.assertTrue(log.read_text().endswith("nowa linia\n"))


if __name__ == "__main__":
    unittest.main()
