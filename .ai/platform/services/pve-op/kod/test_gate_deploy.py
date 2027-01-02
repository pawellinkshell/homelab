#!/usr/bin/env python3
"""deploy claude-gate with the real gate files of this checkout (HOM-2269 A2). Linux only, no host access.

Not part of the self-update temp copy (test_pve_op.py is), which has no claude-gate files.
"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_pve_op as t  # noqa: E402

po = t.po


def real(path):
    with open(os.path.join(t.ROOT, path), encoding="utf-8") as f:
        return f.read()


class RealGate(t.DeployBase):
    """The gate's own tests and the two probe instances run for real; systemd and the live port do not."""

    def setUp(self):
        super().setUp()
        for name, value in (("SLEEP", time.sleep), ("GATE_RUN_DIR", self.d), ("gate_up", lambda: True)):
            p = mock.patch.object(po, name, value, create=True)
            p.start()
            self.patches.append(p)
        self.files = {s: real(s) for s in [*(s for s, _, _ in po.GATE_FILES), *po.GATE_TESTS, *po.GATE_TEST_DATA]}
        self.old = {}
        for s, d, m in po.GATE_FILES:
            self.old[d] = f"# old {d}\n"
            os.makedirs(os.path.dirname(self.host(d)), exist_ok=True)
            with open(self.host(d), "w") as f:
                f.write(self.old[d])
            os.chmod(self.host(d), int(m, 8))

    def fake_run(self, argv, timeout, capture=False, env=None, text=True):
        if argv[0] in ("python3", "bash"):
            return t.REAL_RUN(argv, timeout, capture, env, text)
        return super().fake_run(argv, timeout, capture, env, text)

    def installed(self):
        out = {}
        for _, d, _ in po.GATE_FILES:
            with open(self.host(d), encoding="utf-8") as f:
                out[d] = f.read()
        return out

    def deploy(self, old="", new=""):
        """Deploy the real files, with `old` replaced by `new` in the one file that has it."""
        files = {s: x.replace(old, new) if old and s in dict.fromkeys(x[0] for x in po.GATE_FILES) else x
                 for s, x in self.files.items()}
        if old:
            self.assertNotEqual(files, self.files, old)
        self.commit(files)
        return (*self.main("deploy", "claude-gate"), files)

    def test_real_gate_passes_its_tests_and_the_probe(self):
        rc, out, files = self.deploy()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.installed(), {d: files[s] for s, d, _ in po.GATE_FILES})
        self.assertFalse([x for x in os.listdir(self.d) if x.startswith("pve-op-gate-")])   # state removed

    def test_gate_that_lets_through_or_cannot_judge_is_rolled_back(self):
        """A2: a gate deaf to the toggle, one without rules and one that does not start."""
        for old, new, text in (
                ("return u if u > time.time() else 0", "return time.time() + 60", "toggle off"),
                ("import pve_gate\n", "import no_such_rules\n", "hard rule"),
                ('if __name__ == "__main__":\n    main()', 'if __name__ == "__main__":\n    sys.exit(1)', "no answer")):
            with self.subTest(text=text), mock.patch.object(po, "self_tests", lambda *a, **k: (True, "")):
                rc, out, _ = self.deploy(old, new)
                self.assertEqual(rc, 1, out)
                self.assertIn(text, self.last()["msg"])
                self.assertEqual(self.installed(), self.old)


if __name__ == "__main__":
    unittest.main()
