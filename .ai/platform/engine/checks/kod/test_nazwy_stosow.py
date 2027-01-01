#!/usr/bin/env python3
"""Every stack of pve-op [apps] passes the refusals of `pve-op app-deploy` before the merge (HOM-2182).

Calls app_files() of pve-op itself (manifest plus .ai/domains/_spiecie/<stack>/) on a git tree of the
working copy, so a refused name (secret, data directory) is red here and not first on the host.

    python3 .ai/platform/engine/checks/kod/test_nazwy_stosow.py
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import check_manifests
import matrix

ROOT = check_manifests.ROOT
SCRIPT = ".ai/platform/engine/checks/kod/test_nazwy_stosow.py"
po = check_manifests.load_pve_op()
POL = po.load_policy(os.path.join(ROOT, ".ai/platform/services/pve-op/kod/policy.toml"))
STACKS = POL["apps"]["stacks"]


def git(*args, **kw):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True, **kw).stdout.strip()


def snapshot(extra=()):
    """Tree SHA of the working copy (uncommitted and untracked files too, as run_checks counts them)
    plus an empty file at every path of `extra`. Works on a copy of the index, never on the real one."""
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmp, "index"))
        shutil.copy(git("rev-parse", "--path-format=absolute", "--git-path", "index"), env["GIT_INDEX_FILE"])
        # only what app_files reads: other tests may create and delete files meanwhile
        git("add", "-A", "--", po.WIRING_DIR, ":(glob)**/manifest.json", env=env)
        for path in extra:
            blob = git("hash-object", "-w", "--stdin", input="")
            git("update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, path), env=env)
        return git("write-tree", env=env)


def refusals(tree):
    """['<stack>: <reason of pve-op>'] of the stacks app-deploy would refuse at `tree`."""
    out = []
    for stack in STACKS:
        try:
            po.app_files(tree, stack, POL)
        except (po.Deny, po.Usage, po.DeployError) as e:
            out.append("%s: %s" % (stack, e))
    return out


class TestStackNames(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(po, "REPO_DIR", git("rev-parse", "--absolute-git-dir"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_every_stack_passes_pve_op(self):  # A2
        self.assertTrue(STACKS)
        self.assertEqual(refusals(snapshot()), [])
        print("OK   %d stacks of [apps] pass app_files()" % len(STACKS))

    def test_refused_wiring_file_names_stack_and_file(self):  # A1
        for stack in STACKS:
            with self.subTest(stack):
                tree = snapshot(["%s/%s/conf/nazwa.env" % (po.WIRING_DIR, stack)])
                found = [r for r in refusals(tree) if r.startswith(stack + ": ")]
                self.assertEqual(len(found), 1)
                self.assertIn("conf/nazwa.env", found[0])

    def test_matrix_runs_this_check_for_stack_files(self):  # A1: run_checks.py selects it
        tree = git("rev-parse", "HEAD^{tree}")
        m = matrix.load()
        for stack in STACKS:
            for path in ("%s/%s/conf/nazwa.env" % (po.WIRING_DIR, stack),
                         po.stack_dir(tree, stack) + "/manifest.json"):
                with self.subTest(path):
                    full = matrix.expand(m, [path])
                    run = [s for _, o, _ in matrix.oracles_for(full, matrix.types_for(full, [path]), stage="checks")
                           for s in matrix.resolve(o)]
                    self.assertIn(SCRIPT, run)


if __name__ == "__main__":
    unittest.main()
