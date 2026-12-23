#!/usr/bin/env python3
"""Tests for the weekly Docker cleanup plan (HOM-249). Run: python3 .ai/platform/services/smoke/kod/test_sprzatanie.py"""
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

    def test_images_of_a_pre_deploy_dump_stay(self):
        """HOM-1990: only pre_deploy_dump.py removes the images it tagged."""
        for tag, stays in (("homelab/x:lkg", True), ("homelab/x:lkg-20261222T010203Z", True), ("homelab/x:lkgx", False)):
            remove, _ = s.plan([img("local", "2026-09-01", tags=[tag])], self.used, None, NOW)
            self.assertEqual(self.ids(remove), [] if stays else ["local"], tag)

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

    def test_label_without_size(self):
        """HOM-1929: ct101-op `obrazy` gives no Size (a KeyError stopped the --sucho run)."""
        self.assertEqual(s.label({"Id": "sha256:" + "a" * 64, "RepoTags": ["a:1"], "RepoDigests": [],
                                  "Created": "2026-02-01T00:00:00Z"}), "a:1 (? GB, 2026-02-01)")


class Threshold(unittest.TestCase):
    """HOM-1584: at or over the df threshold the 7-day wait goes, the rollback image's 7 days stay."""

    IMAGES = [img("used", "2026-11-05", tags=["a:3"]), img("prev", "2026-10-15", tags=["a:2"]),
              img("old-rb", "2026-10-01", tags=["b:1"]), img("b-used", "2026-11-01", tags=["b:2"]),
              img("fresh", "2026-09-01", tags=["c:1"])]
    USED = ["sha256:used", "sha256:b-used"]
    # prev replaced 2 days ago (keeps its rollback days), old-rb 8 days ago, fresh seen just now
    STATE = {"sha256:prev": "2026-11-20T07:10:00", "sha256:old-rb": "2026-11-14T07:10:00"}

    def run_at(self, pcent):
        import json
        import tempfile
        from unittest import mock
        sent = []

        def run(cmd, **kw):
            sent.append(cmd[2])
            out = {"obrazy": json.dumps({"used": self.USED, "images": self.IMAGES}),
                   "df": f"Use% Avail\n {pcent} 10G\n"}.get(cmd[2], "Total: 0B\n")
            return mock.Mock(returncode=0, stdout=out, stderr="")
        with tempfile.TemporaryDirectory() as d:
            stan = os.path.join(d, "stan.json")
            with open(stan, "w", encoding="utf-8") as f:
                json.dump(self.STATE, f)
            with mock.patch.object(s, "HOST", "docker-op"), mock.patch.object(s.subprocess, "run", run), \
                    mock.patch.object(s.dt, "datetime", mock.Mock(wraps=dt.datetime, now=lambda: NOW)), \
                    mock.patch("sys.stdout"):
                self.assertEqual(s.main(["--stan", stan]), 0)
        return sent

    def test_below_threshold_waits_seven_days(self):
        sent = self.run_at("84%")
        self.assertEqual([c for c in sent if c.startswith(("usun-obraz", "cache-prune"))],
                         ["usun-obraz b:1", "cache-prune"])

    def test_at_threshold_drops_the_wait_but_keeps_recent_rollback(self):
        sent = self.run_at("85%")
        removed = [c for c in sent if c.startswith("usun-obraz")]
        self.assertEqual(sorted(removed), ["usun-obraz b:1", "usun-obraz c:1"])  # a:2 stays
        self.assertIn("cache-prune wszystko", sent)

    def test_backup_window_skips_even_over_threshold(self):
        from unittest import mock
        night = dt.datetime(2026, 11, 22, 3, 10)
        with mock.patch.object(s.dt, "datetime", mock.Mock(wraps=dt.datetime, now=lambda: night)), \
                mock.patch.object(s, "ssh", side_effect=AssertionError("no ssh in the window")), \
                mock.patch("sys.stdout"):
            self.assertEqual(s.main([]), 0)


if __name__ == "__main__":
    unittest.main()
