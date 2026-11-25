#!/usr/bin/env python3
"""Tests for the weekly Docker cleanup plan (HOM-249). Run: python3 scripts/smoke/test_sprzatanie.py"""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sprzatanie as s  # noqa: E402

NOW = dt.datetime(2026, 11, 22, 7, 10)


def img(i, created, tags=(), digests=()):
    return {"Id": f"sha256:{i}", "Created": created, "RepoTags": list(tags),
            "RepoDigests": list(digests), "Size": 1e9}


class Plan(unittest.TestCase):
    def setUp(self):
        self.images = [
            img("used", "2026-11-05", tags=["gotenberg/gotenberg:8.40.0"]),
            img("prev", "2026-10-15", tags=["gotenberg/gotenberg:8.38.1"]),
            img("older", "2026-09-01", digests=["gotenberg/gotenberg@sha256:older"]),
            img("rolledback", "2026-11-13", digests=["gotenberg/gotenberg@sha256:rb"]),
            # containerd image store: digest pulls show up as "repo@sha256:…" in RepoTags
            img("hp-used", "2026-11-11", tags=["ghcr.io/gethomepage/homepage@sha256:hp"]),
            img("hp-prev", "2026-10-23", tags=["ghcr.io/gethomepage/homepage:v2.7.0"]),
            img("tool", "2026-10-21", tags=["ghcr.io/immich-app/immich-cli:latest"]),
        ]
        self.used = {"sha256:used", "sha256:hp-used"}

    def ids(self, xs):
        return sorted(x["Id"][7:] for x in xs)

    def test_now_keeps_one_rollback_image_per_repository(self):
        remove, keep = s.plan(self.images, self.used, None, NOW)
        self.assertEqual(self.ids(keep), ["hp-prev", "prev"])
        # newer than the running image = a rolled-back update; repos without a container go too
        self.assertEqual(self.ids(remove), ["older", "rolledback", "tool"])

    def test_weekly_run_waits_seven_days_from_first_seen_unused(self):
        state = {"sha256:older": "2026-11-10T07:10:00", "sha256:tool": "2026-11-20T07:10:00"}
        remove, _ = s.plan(self.images, self.used, state, NOW)
        self.assertEqual(self.ids(remove), ["older"])  # tool: 2 days; rolledback: never seen

    def test_rollback_image_goes_after_seven_days_unused(self):
        # HOM-599: prev unused since 11-15 (7 days) goes; hp-prev seen 11-20 stays.
        state = {"sha256:prev": "2026-11-15T07:10:00", "sha256:hp-prev": "2026-11-20T07:10:00"}
        remove, keep = s.plan(self.images, self.used, state, NOW)
        self.assertEqual(self.ids(keep), ["hp-prev"])
        self.assertEqual(self.ids(remove), ["prev"])

    def test_next_weekly_run_counts_as_seven_days(self):
        # first seen at 07:10:18, the next Sunday's run starts at 07:10:00
        state = {"sha256:older": "2026-11-15T07:10:18", "sha256:prev": "2026-11-15T07:10:18"}
        remove, keep = s.plan(self.images, self.used, state, NOW)
        self.assertEqual(self.ids(remove), ["older", "prev"])

    def test_state_remembers_first_seen_and_forgets_used_or_gone(self):
        old = {"sha256:older": "2026-11-01T00:00:00", "sha256:used": "2026-11-01T00:00:00",
               "sha256:gone": "2026-11-01T00:00:00"}
        st = s.update_state(old, self.images, self.used, NOW)
        self.assertEqual(st["sha256:older"], "2026-11-01T00:00:00")
        self.assertEqual(st["sha256:tool"], "2026-11-22T07:10:00")
        self.assertNotIn("sha256:used", st)
        self.assertNotIn("sha256:gone", st)

    def test_repo_names(self):
        self.assertEqual(s.repo_of(img("a", "x", tags=["localhost:5000/a/b:1.2"])), "localhost:5000/a/b")
        self.assertEqual(s.repo_of(img("a", "x", tags=["localhost:5000/a/b"])), "localhost:5000/a/b")
        self.assertEqual(s.repo_of(img("a", "x", digests=["redis@sha256:1"])), "redis")
        self.assertIsNone(s.repo_of(img("a", "x")))

    def test_rm_args_skip_digest_refs(self):
        self.assertEqual(s.rm_args(img("a", "x", tags=["python:3.13-alpine", "python@sha256:1"])),
                         ["python:3.13-alpine"])
        self.assertEqual(s.rm_args(img("a", "x", tags=["python@sha256:1"])), ["sha256:a"])


class OpMode(unittest.TestCase):
    """HOM-625: with SPRZATANIE_SSH_HOST=docker-op only ct101-op words go over ssh."""

    def test_op_words(self):
        import json
        from unittest import mock
        sent = []

        def run(cmd, **kw):
            sent.append(cmd)
            out = {"obrazy": json.dumps({"used": ["sha256:u"], "images": [
                {"Id": "sha256:u", "RepoTags": ["a:2"], "RepoDigests": [], "Created": "2026-02"}]}),
                   "df": "Use% Avail\n 40% 10G\n"}.get(cmd[2], "Total: 0B\n")
            return mock.Mock(returncode=0, stdout=out, stderr="")
        with mock.patch.object(s, "HOST", "docker-op"), mock.patch.object(s.subprocess, "run", run), \
                mock.patch("sys.stdout"):
            import tempfile
            with tempfile.TemporaryDirectory() as d:
                self.assertEqual(s.main(["--teraz", "--stan", os.path.join(d, "stan.json")]), 0)
        self.assertEqual({c[1] for c in sent}, {"docker-op"})
        self.assertEqual([c[2] for c in sent], ["obrazy", "df", "cache-prune wszystko", "df"])


if __name__ == "__main__":
    unittest.main()
