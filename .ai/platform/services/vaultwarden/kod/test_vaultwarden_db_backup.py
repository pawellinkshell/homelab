#!/usr/bin/env python3
"""Tests for vaultwarden-db-backup (HOM-227). Run: python3 .ai/platform/services/vaultwarden/kod/test_vaultwarden_db_backup.py"""
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "vaultwarden-db-backup")
NIGHTLY = os.path.join(HERE, "../../nightly-backup/kod")


class VaultwardenCopy(unittest.TestCase):
    """vaultwarden-db-backup with a fake pct: docker prints the CLI line, python3 runs locally."""

    def run_copy(self, cli_line="Backup to 'data/{name}' was successful", users=1, keep=2,
                 old=("db_20261101_010000.sqlite3", "db_20261102_010000.sqlite3")):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        data = os.path.join(tmp, "vw-data")
        os.makedirs(os.path.join(data, "kopie"))
        for n in old:
            open(os.path.join(data, "kopie", n), "w").close()
        name = "db_20261114_010000.sqlite3"
        con = sqlite3.connect(os.path.join(tmp, name))
        con.execute("CREATE TABLE users (uuid TEXT)")
        con.execute("CREATE TABLE ciphers (uuid TEXT)")
        con.executemany("INSERT INTO users VALUES (?)", [("u%d" % i,) for i in range(users)])
        con.commit()
        con.close()
        pct = os.path.join(tmp, "pct")
        with open(pct, "w") as f:
            f.write("#!/bin/bash\nshift 3\n"
                    'if [[ "$1" == docker ]]; then mv %s %s/; echo "%s"; exit 0; fi\n'
                    'args=("${@//\\/opt\\/vaultwarden\\/vw-data/%s}")\nexec "${args[@]}"\n'
                    % (os.path.join(tmp, name), data, cli_line.format(name=name),
                       data.replace("/", "\\/")))
        os.chmod(pct, 0o755)
        env = {**os.environ, "NB_PCT": pct, "VW_KEEP": str(keep)}
        r = subprocess.run(["bash", SCRIPT], capture_output=True,
                           text=True, env=env)
        return r, data, name

    def test_copy_moved_checked_and_pruned(self):
        r, data, name = self.run_copy()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("integrity ok, użytkownicy 1", r.stdout)
        self.assertEqual(sorted(os.listdir(os.path.join(data, "kopie"))),
                         ["db_20261102_010000.sqlite3", name])
        self.assertFalse(os.path.exists(os.path.join(data, name)))
        self.assertEqual(os.stat(os.path.join(data, "kopie")).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(data, "kopie", name)).st_mode & 0o777, 0o600)

    def test_empty_users_is_an_error(self):
        r, _, _ = self.run_copy(users=0)
        self.assertEqual(r.returncode, 1)
        self.assertIn("BŁĄD", r.stderr)

    def test_runs_in_ct_109(self):   # HOM-370: vault moved to CT 109 krytyczne
        with open(SCRIPT, encoding="utf-8") as f:
            self.assertIn('\nCT="109"', f.read())

    def test_unexpected_cli_output_is_an_error(self):
        r, _, _ = self.run_copy(cli_line="Something else")
        self.assertEqual(r.returncode, 1)
        self.assertIn("nieoczekiwany", r.stderr)

    def test_bash_syntax(self):
        r = subprocess.run(["bash", "-n", SCRIPT], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class Owner(unittest.TestCase):
    """HOM-1785: one manifest installs the script, at the path the vzdump hook calls."""

    DEST = "/usr/local/sbin/vaultwarden-db-backup"

    def files(self, folder):
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_vaultwarden_installs_only_the_script(self):
        m = self.files(HERE)
        self.assertEqual(m["targets"], ["pve"])
        self.assertEqual(m["files"], [{"src": "vaultwarden-db-backup", "dest": self.DEST, "mode": "0700"}])

    def test_nightly_backup_no_longer_installs_it_but_calls_it(self):
        self.assertNotIn(self.DEST, [f["dest"] for f in self.files(NIGHTLY)["files"]])
        with open(os.path.join(NIGHTLY, "immich-after-vzdump"), encoding="utf-8") as f:
            self.assertIn(self.DEST, f.read())


if __name__ == "__main__":
    unittest.main()
