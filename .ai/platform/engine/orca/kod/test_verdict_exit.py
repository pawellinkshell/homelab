#!/usr/bin/env python3
"""HOM-1634: a verdict reader tolerates trailing `Exit yes|no` lines and nothing else.
Run: python3 -m unittest .ai/platform/engine/orca/kod/test_verdict_exit.py"""
import glob
import importlib.machinery
import importlib.util
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))
WORKFLOWS = os.path.join(ROOT, ".ai", "orca", "workflows")
READER = re.compile(r'^\s*(\[ "\$\(.*= "VERDICT: pass" \])\s*$', re.M)

# (review text, passes)
CASES = [
    ("T\nVERDICT: pass\n", True),
    ("T\nVERDICT: pass\nExit yes\n", True),
    ("T\nVERDICT: pass\nExit no\n\n", True),
    ("T\nVERDICT: pass\nExit yes\nExit no\n", True),
    ("T\nVERDICT: fail\nExit yes\n", False),
    ("T\nVERDICT: fail\n", False),
    ("T\nVERDICT: pass\nthanks\n", False),
    ("T\nVERDICT: pass\nExit yes\nthanks\n", False),
    ("T\nVERDICT: pass\nExit maybe\n", False),
    ("T\nVERDICT: pass\nExit yes please\n", False),
    ("T\nExit yes\nVERDICT: fail\n", False),
    ("Exit yes\n", False),
]


def load(path):
    loader = importlib.machinery.SourceFileLoader("m" + str(abs(hash(path))), path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Readers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def write(self, text, name="orca-review.md"):
        p = os.path.join(self.tmp, name)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return p

    def test_every_workflow_reader_tolerates_trailing_exit_lines(self):
        files = sorted(glob.glob(os.path.join(WORKFLOWS, "*.yaml")))
        readers = {}
        for p in files:
            with open(p, encoding="utf-8") as f:
                m = READER.search(f.read())
            if m:
                readers[os.path.basename(p)] = m.group(1)
        self.assertEqual(sorted(readers), ["homelab-pr.yaml", "host-op.yaml", "pr-review-b.yaml",
                                           "pr-review.yaml", "pve-diagnoza.yaml"])
        for name, cmd in readers.items():
            for text, ok in CASES:
                f = self.write(text)
                rc = subprocess.run(["sh", "-c", 'f="$1"; ' + cmd, "sh", f]).returncode
                self.assertEqual(rc == 0, ok, "%s: %r" % (name, text))

    def test_hostop_review_ok(self):
        hostop = load(os.path.join(ROOT, ".ai", "orca", "host-op", "hostop.py"))
        for text, ok in CASES:
            d = os.path.join(self.tmp, "h")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, hostop.REVIEW), "w", encoding="utf-8") as f:
                f.write("Plan: abc\n" + text)
            self.assertEqual(hostop.review_ok(d, "abc") is None, ok, repr(text))

    def test_weryfikatory_gate_replaces_the_verdict_before_exit_lines(self):
        w = load(os.path.join(HERE, "weryfikatory"))
        ver = self.write("| V1 docs | FAIL | a:1 |\nVERDICT: fail\n", "ver.md")
        rev = self.write("| V1 docs | PASS | a:1 |\nVERDICT: pass\nExit yes\n")
        self.assertEqual(w.gate(rev, ver), ["V1"])
        with open(rev, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[-1], "VERDICT: fail")
        self.assertNotIn("VERDICT: pass", lines)

    def test_review_prompts_forbid_an_exit_line(self):  # HOM-1637
        for name in ("pr-review.yaml", "pr-review-b.yaml"):
            with open(os.path.join(WORKFLOWS, name), encoding="utf-8") as f:
                text = " ".join(f.read().split())
            self.assertIn("never an `Exit yes` / `Exit no` line", text, name)


if __name__ == "__main__":
    unittest.main()
