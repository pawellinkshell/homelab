"""Tests for scripts/cezar/archiwizuj (HOM-410)."""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import os
import unittest

_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "archiwizuj")
_loader = importlib.machinery.SourceFileLoader("archiwizuj", _path)
_spec = importlib.util.spec_from_loader("archiwizuj", _loader)
m = importlib.util.module_from_spec(_spec)
_loader.exec_module(m)

NOW = dt.datetime(2026, 11, 20, 12, 0, tzinfo=dt.timezone.utc)


def run(i, status, finished, archived=False):
    return {"id": i, "status": status, "finishedAt": finished, "archived": archived}


class ToArchive(unittest.TestCase):
    def test_finished_and_old(self):
        runs = [run("a", "done", "2026-11-18T10:00:00.000Z"),
                run("b", "failed", "2026-11-19T11:00:00Z"),
                run("c", "cancelled", "2026-11-01T00:00:00Z")]
        self.assertEqual([r["id"] for r in m.to_archive(runs, NOW, 24)], ["a", "b", "c"])

    def test_skips_running_recent_archived_and_no_timestamp(self):
        runs = [run("run", "running", "2026-11-01T00:00:00Z"),
                run("new", "failed", "2026-11-20T01:00:00Z"),
                run("arch", "done", "2026-11-01T00:00:00Z", archived=True),
                {"id": "nots", "status": "done"},
                run("bad", "done", "not a date")]
        self.assertEqual(m.to_archive(runs, NOW, 24), [])

    def test_zero_hours_takes_recent(self):
        runs = [run("new", "failed", "2026-11-20T11:59:00Z")]
        self.assertEqual(len(m.to_archive(runs, NOW, 0)), 1)


class CezarDown(unittest.TestCase):
    def main(self, client):
        saved, m.CEZAR = m.CEZAR, client
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                rc = m.main(["--tak"])
        finally:
            m.CEZAR = saved
        return rc, err.getvalue()

    def test_missing_client_only_warns(self):
        # HOM-1032 A1
        rc, err = self.main(os.path.join(os.path.dirname(_path), "no-cezar-api"))
        self.assertEqual(rc, 0)
        self.assertIn("archiwizuj:", err)

    def test_api_down_only_warns(self):
        # HOM-1032 A1: the client runs but the API does not answer
        rc, err = self.main("/bin/false")
        self.assertEqual(rc, 0)
        self.assertIn("archiwizuj:", err)


if __name__ == "__main__":
    unittest.main()
