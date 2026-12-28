#!/usr/bin/env python3
"""Tests for linear-token (HOM-623 A5): fake Linear, temp files, no network."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import stat
import tempfile
import unittest
import urllib.parse
from pathlib import Path

SCRIPT = str(Path(__file__).with_name("linear-token"))


def load():
    loader = importlib.machinery.SourceFileLoader("linear_token", SCRIPT)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("linear_token", loader))
    loader.exec_module(mod)
    return mod


class RenewTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.m = load()
        self.m.DIR = self.dir
        self.target = self.dir / "linear-token"
        self.target.write_text("old")
        self.token = {"access_token": "NEW-SECRET", "expires_in": 2591999}
        self.viewer = {"data": {"viewer": {"app": True}}}
        self.sent = []

        def fake(url, data, headers):
            self.sent.append((url, data, headers))
            answer = self.token if url == self.m.OAUTH else self.viewer
            if isinstance(answer, Exception):
                raise answer
            return answer
        self.m._post = fake

    def app(self):
        (self.dir / "linear-aplikacja-id").write_text("ID\n")
        (self.dir / "linear-aplikacja-sekret").write_text("APP-SECRET\n")

    def run_main(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = self.m.main()
        self.assertNotIn("SECRET", out.getvalue())
        return code

    def test_no_app_files_changes_nothing(self):
        self.assertEqual(self.run_main(), 0)
        self.assertEqual((self.target.read_text(), self.sent), ("old", []))

    def test_new_token_replaces_file(self):
        self.app()
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(self.target.read_text(), "NEW-SECRET")
        self.assertEqual(stat.S_IMODE(os.stat(self.target).st_mode), 0o600)
        self.assertEqual(dict(urllib.parse.parse_qsl(self.sent[0][1].decode())), {
            "grant_type": "client_credentials", "scope": "read,write",
            "client_id": "ID", "client_secret": "APP-SECRET"})
        self.assertEqual(self.sent[1][2]["Authorization"], "Bearer NEW-SECRET")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()),
                         ["linear-aplikacja-id", "linear-aplikacja-sekret", "linear-token"])

    def test_any_error_keeps_the_old_file(self):
        self.app()
        good = (self.token, self.viewer)
        for token, viewer in ((OSError("down"), good[1]), ({"error": "invalid_client"}, good[1]),
                              (good[0], OSError("down")), (good[0], {"errors": [{"message": "x"}]}),
                              (good[0], {"data": {"viewer": {"app": False}}})):
            with self.subTest(token=token, viewer=viewer):
                self.token, self.viewer = token, viewer
                self.assertEqual(self.run_main(), 1)
                self.assertEqual(self.target.read_text(), "old")

    def test_half_configured_app_is_an_error(self):
        (self.dir / "linear-aplikacja-id").write_text("ID")
        self.assertEqual(self.run_main(), 1)
        self.assertEqual((self.target.read_text(), self.sent), ("old", []))


if __name__ == "__main__":
    unittest.main()
