#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/orcad-start and orcad.service: the Orca server of CT 104 starts without the laptop (HOM-1186)."""
import configparser
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "orcad-start")
VERSION = "0.1.0+abc123"
SHA = "a" * 64
# Stands in for node: listens, publishes readiness on stdout like orcad, records argv and env.
FAKE_NODE = """#!%s
import json, os, socket, sys, time
s = socket.create_server(("127.0.0.1", 0))
json.dump({"argv": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd()}, open(os.environ["FAKE_LOG"], "w"))
print(json.dumps({"type": "orca_server_ready", "boundEndpoint": "ws://127.0.0.1:%%d" %% s.getsockname()[1],
                  "pairing": "SECRET"}), flush=True)
time.sleep(60)
""" % sys.executable


class StartTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.root = os.path.join(self.home, ".orca-remote")
        self.dir = os.path.join(self.root, "orcad-" + VERSION)
        node = os.path.join(self.root, "runtimes", "node-" + SHA, "bin", "node")
        os.makedirs(self.dir)
        os.makedirs(os.path.dirname(node))
        self.write(node, FAKE_NODE)
        os.chmod(node, 0o755)
        self.write(os.path.join(self.dir, ".runtime-node"), SHA + "\n")
        self.active(VERSION)
        self.log = os.path.join(self.home, "fake.json")
        self.env = dict(os.environ, HOME=self.home, FAKE_LOG=self.log)

    def write(self, path, text):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name):
        with open(os.path.join(self.dir, name), encoding="utf-8") as f:
            return f.read()

    def active(self, version):
        self.write(os.path.join(self.root, "orcad-active.json"), json.dumps({"active": version}))

    def call(self, *args, **env):
        return subprocess.run([sys.executable, "-I", SCRIPT] + list(args), env=dict(self.env, **env),
                              capture_output=True, text=True, timeout=30)

    def start(self):
        p = subprocess.Popen([sys.executable, "-I", SCRIPT, "start"], env=self.env)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        w = self.call("wait", MAINPID=str(p.pid))
        self.assertEqual(w.returncode, 0, w.stderr)
        return p

    def test_start_leaves_what_the_laptop_checks_before_reuse(self):  # A3 (and the contract behind A2)
        self.write(os.path.join(self.dir, ".orcad-stop-request"), "")
        self.write(os.path.join(self.dir, ".orcad-readiness"), "old\n")
        os.chmod(os.path.join(self.dir, ".orcad-readiness"), 0o644)
        p = self.start()
        self.assertEqual(self.read(".orcad-pid").strip(), str(p.pid))
        with open("/proc/sys/kernel/random/boot_id") as f:
            self.assertEqual(self.read(".orcad-pid-machine"), f.read() + os.uname().nodename + "\n")
        self.assertEqual(json.loads(self.read(".orcad-readiness"))["type"], "orca_server_ready")
        self.assertEqual(os.stat(os.path.join(self.dir, ".orcad-readiness")).st_mode & 0o777, 0o600)
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".orcad-stop-request")))
        with open(self.log) as f:
            seen = json.load(f)
        self.assertEqual(seen["argv"], ["--disable-wasm-trap-handler", "--wasm-max-mem-pages=1024",
                                        "--max-semi-space-size=8", self.dir + "/orcad.js",
                                        "--json", "--bind", "127.0.0.1", "--port", "6800"])
        self.assertEqual(seen["cwd"], os.path.realpath(self.dir))
        self.assertEqual(seen["env"]["ORCA_VERSION"], VERSION)
        self.assertEqual(seen["env"]["ORCA_USER_DATA"], os.path.join(self.home, ".orca"))
        self.assertEqual(seen["env"]["ORCA_ORCAD_MANAGED_ACTIVATION_ROOT"],
                         os.path.join(self.root, ".orcad-activation-transaction"))

    def test_condition_skips_only_when_a_start_would_collide(self):  # A3
        self.assertEqual(self.call("condition").returncode, 0)
        self.write(os.path.join(self.dir, ".orcad-pid"), "%d\n" % os.getpid())  # reused pid, not orcad
        self.assertEqual(self.call("condition").returncode, 0)
        self.start()
        self.assertEqual(self.call("condition").returncode, 1)
        # during an update the old version may still serve after the active pointer moved
        self.active("0.1.0+def456")
        self.assertEqual(self.call("condition").returncode, 1)

    def test_condition_skips_during_update_and_without_version(self):  # A3
        lock = os.path.join(self.root, ".orcad-activation-transaction")
        os.mkdir(lock)
        self.assertEqual(self.call("condition").returncode, 1)
        os.rmdir(lock)
        for bad in (None, "../x"):
            self.active(bad)
            self.assertEqual(self.call("condition").returncode, 1, bad)

    def test_wait_fails_at_once_when_the_server_died(self):  # A3: never holds sshd for the full limit
        p = subprocess.Popen(["true"])
        p.wait()
        t = time.monotonic()
        self.assertNotEqual(self.call("wait", MAINPID=str(p.pid)).returncode, 0)
        self.assertLess(time.monotonic() - t, 10)

    def test_health_fails_when_the_server_is_down_or_deaf(self):  # A4
        self.assertEqual(self.call("health").returncode, 1)
        p = self.start()
        h = self.call("health")
        self.assertEqual((h.returncode, h.stdout, h.stderr), (0, "", ""))
        ready = os.path.join(self.dir, ".orcad-readiness")
        good = self.read(".orcad-readiness")
        with socket.create_server(("127.0.0.1", 0)) as s:
            closed = s.getsockname()[1]
        for endpoint in ("ws://127.0.0.1:%d" % closed, "ws://127.0.0.1:x", None):  # process lives, nobody listens
            self.write(ready, json.dumps(dict(json.loads(good), boundEndpoint=endpoint)))
            h = self.call("health")
            self.assertEqual(h.returncode, 1, endpoint)
            self.assertNotIn("SECRET", h.stdout + h.stderr)
            self.assertNotIn("Traceback", h.stderr)
        self.write(ready, good)
        self.assertEqual(self.call("health").returncode, 0)
        p.kill()
        p.wait()
        self.assertEqual(self.call("health").returncode, 1)


class UnitTest(unittest.TestCase):
    def test_unit_runs_as_dev_with_bounded_restarts(self):  # A3
        unit = configparser.ConfigParser(strict=False, interpolation=None)
        unit.optionxform = str
        unit.read(os.path.join(HERE, "orcad.service"), encoding="utf-8")
        s = unit["Service"]
        self.assertEqual((s["User"], s["Restart"], s["KillMode"]), ("dev", "on-failure", "process"))
        self.assertGreater(int(unit["Unit"]["StartLimitBurst"]), 0)
        # every attempt, even one that runs into the start timeout, must fit in the window
        self.assertGreater(int(unit["Unit"]["StartLimitIntervalSec"]),
                           int(unit["Unit"]["StartLimitBurst"]) * (int(s["TimeoutStartSec"]) + int(s["RestartSec"])))
        self.assertEqual(s["EnvironmentFile"], "-/etc/environment")
        # ssh.socket starts before basic.target, so naming it here would be an ordering cycle at boot
        self.assertEqual(unit["Unit"]["Before"], "ssh.service")
        for key, cmd in (("ExecCondition", "condition"), ("ExecStart", "start"), ("ExecStartPost", "wait")):
            self.assertEqual(s[key], "/usr/bin/python3 -I /usr/local/lib/orca-rejestr/orcad-start " + cmd)

    def test_deploy_enables_but_never_restarts_the_server(self):  # A3: a restart would cut live reviews
        with open(os.path.join(HERE, "manifest.json")) as f:
            entries = json.load(f)["files"]
        files = {e["src"]: e for e in entries}
        self.assertEqual(files["orcad-start"]["dest"], "/usr/local/lib/orca-rejestr/orcad-start")
        self.assertEqual(files["orcad.service"]["enable"], ["orcad.service"])
        self.assertFalse([e["src"] for e in entries if "orcad.service" in e.get("restart", [])])


if __name__ == "__main__":
    unittest.main()
