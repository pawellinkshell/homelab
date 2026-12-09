#!/usr/bin/env python3
"""HOM-1276 A1 (HOM-662 K8): nothing in scripts/ or deploy/ reads Cezar runs any more.

Cezar (CT 104, API 127.0.0.1:4321) stopped on 2026-12-09. A reader shape is: the API address,
running the client `~/.local/bin/cezar-api` (also as argv `["cezar-api", "GET", …]`),
a `cezar_*` reader function, the `cezar-idle` precondition, or `cezar` as the value of a
`*_SILNIK` engine variable. Not readers, so not
matched: the login file ~/.config/homelab/cezar-api (Orca registry login), output field names
such as `cezar_runs` (renamed in HOM-661), ledger event names, review markers and statuses."""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
READER = re.compile(r"""(?:127\.0\.0\.1|localhost):4321|bin/cezar-api|\bdef cezar_\w*\(|"""
                    r"""\bcezar_(?:runs|messages|last_marked|task|rows)\(|cezar-idle|"""
                    r"""SILNIK\b[^\n]*["']cezar["']|"""
                    r"""["']cezar-api["']\s*,\s*["'](?:GET|POST|PUT|DELETE)\b""")
SKIP = {"scripts/agent/test_bez_cezara.py",
        "deploy/homepage/hoststats/test_bez_panelu_cezara.py"}  # asserts the panel is gone
# Readers removed by the next PRs of HOM-1276; the list must be empty when it closes.
LATER = {
    "scripts/agent/pr-review", "scripts/agent/test_pr_review.py",  # HOM-1326
    "scripts/agent/automerge", "scripts/agent/zdarzenia-hostow", "scripts/cezar/archiwizuj",
    "scripts/orca/rejestr.py", "scripts/orca/test_rejestr.py",
    "scripts/tokeny/baseline.py", "scripts/tokeny/test_baseline.py",
    "deploy/pve-op/pve-op", "deploy/pve-op/test_pve_op.py", "deploy/pve-op/policy.toml",
    "deploy/orca/cezar-api", "deploy/orca/cezar-repo-sync", "deploy/orca/Caddyfile",
}


def readers():
    listed = subprocess.run(["git", "ls-files", "-z", "--", "scripts", "deploy"], cwd=ROOT,
                            capture_output=True, text=True, check=True).stdout
    found = set()
    for name in filter(None, listed.split("\0")):
        path = Path(name)
        if name in SKIP or path.suffix in (".md", ".jsonl") or "data" in path.parts:
            continue
        if READER.search((ROOT / path).read_text(errors="replace")):
            found.add(name)
    return found


class BezCezara(unittest.TestCase):
    def test_no_cezar_run_reader_in_scripts_or_deploy(self):
        """HOM-1276 A1: only the files listed for the later PRs still read Cezar runs."""
        self.assertEqual(sorted(readers() - LATER), [])

    def test_reader_shapes(self):
        """An argv call of the client is a reader; the login file name is not."""
        self.assertTrue(READER.search('run(["cezar-api", "GET", "/runs"])'))
        self.assertFalse(READER.search('os.path.join(TOKEN_DIR, "cezar-api")'))

    def test_later_list_has_no_finished_files(self):
        """A file cleaned early leaves LATER, so the list shows what is left."""
        self.assertEqual(sorted(LATER - readers()), [])


if __name__ == "__main__":
    unittest.main()
