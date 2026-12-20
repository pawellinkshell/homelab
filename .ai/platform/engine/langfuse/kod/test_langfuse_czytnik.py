"""Tests of .ai/platform/engine/langfuse/kod/langfuse-czytnik (HOM-1433): the forced command of CT 103's key in CT 104."""
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
loader = importlib.machinery.SourceFileLoader("langfuse_czytnik", str(HERE / "langfuse-czytnik"))
spec = importlib.util.spec_from_loader("langfuse_czytnik", loader)
lc = importlib.util.module_from_spec(spec)
loader.exec_module(lc)


def parse(raw):
    """stdout -> [(path, od, bytes)]: a JSON header line, then dl bytes."""
    out, i = [], 0
    while i < len(raw):
        j = raw.index(b"\n", i)
        h = json.loads(raw[i:j])
        out.append((h["plik"], h["od"], raw[j + 1:j + 1 + h["dl"]]))
        i = j + 1 + h["dl"]
    return out


class Czytnik(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.proj = self.home / ".claude/projects/-home-dev-x"
        self.proj.mkdir(parents=True)
        self.t = self.proj / "s1.jsonl"
        self.t.write_bytes(b'{"a":1}\n{"a":2}\n{"a":3')      # last line still being written
        jev = self.home / ".local/state/jev-gate"
        jev.mkdir(parents=True)
        self.jev = jev / "decisions.jsonl"
        self.jev.write_bytes(b'{"d":1}\n')
        secret = self.home / ".codex"
        secret.mkdir()
        (secret / "auth.json").write_bytes(b'{"token":"x"}\n')
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh/id_ed25519").write_bytes(b"KEY\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_reader(self, req, limit=lc.LIMIT):
        out = io.BytesIO()
        rc = lc.main(io.BytesIO(json.dumps(req).encode()), out, home=self.home, limit=limit)
        return rc, parse(out.getvalue())

    def test_new_file_sends_complete_lines_only(self):
        rc, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {}, "dni": 7})
        self.assertEqual(rc, 0)
        self.assertEqual(got, [(str(self.t.resolve()), 0, b'{"a":1}\n{"a":2}\n')])

    def test_known_offset_reads_only_new_bytes_and_truncated_file_restarts(self):
        p = str(self.t.resolve())
        _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {p: 8}, "dni": 7})
        self.assertEqual(got, [(p, 8, b'{"a":2}\n')])
        _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {p: 16}, "dni": 7})
        self.assertEqual(got, [])
        _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {p: 999}, "dni": 7})
        self.assertEqual(got[0][1], 0)

    def test_old_unknown_file_waits_for_a_longer_window(self):
        old = time.time() - 10 * 86400
        os.utime(self.t, (old, old))
        _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {}, "dni": 7})
        self.assertEqual(got, [])
        _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {}, "dni": 30})
        self.assertEqual(len(got), 1)

    def test_byte_limit_spreads_reading_over_calls(self):
        (self.proj / "s2.jsonl").write_bytes(b'{"b":1}\n' * 4)
        _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {}, "dni": 7}, limit=20)
        self.assertEqual(sum(len(d) for _, _, d in got), 16)
        self.assertTrue(all(d.endswith(b"\n") for _, _, d in got))

    def test_jev_reads_only_the_decision_log(self):
        _, got = self.run_reader({"zrodlo": "jev", "pliki": {}, "dni": 7})
        self.assertEqual(got, [(str(self.jev.resolve()), 0, b'{"d":1}\n')])

    def test_paths_outside_the_roots_are_never_read(self):
        for path in (self.home / ".codex/auth.json", self.home / ".ssh/id_ed25519", "/etc/passwd",
                     str(self.proj) + "/../../../.codex/auth.json"):
            _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {str(path): 0}, "dni": 7})
            self.assertEqual([g[0] for g in got], [str(self.t.resolve())], path)

    def test_symlink_out_of_the_root_is_refused(self):
        (self.proj / "link.jsonl").symlink_to(self.home / ".codex/auth.json")
        _, got = self.run_reader({"zrodlo": "transkrypcje", "pliki": {}, "dni": 7})
        self.assertEqual([g[0] for g in got], [str(self.t.resolve())])

    def codex_setup(self):
        ses = self.home / ".codex/sessions/2026/12/14"
        ses.mkdir(parents=True)
        roll = ses / "rollout-a.jsonl"
        roll.write_bytes(b'{"c":1}\n')
        (self.home / ".codex/history.jsonl").write_bytes(b'{"h":1}\n')
        (ses / "notes.txt").write_bytes(b"x\n")
        return ses, str(roll.resolve())

    def codex_paths(self, pliki=None):
        rc, got = self.run_reader({"zrodlo": "codex", "pliki": pliki or {}, "dni": 7})
        self.assertEqual(rc, 0)
        return [g[0] for g in got]

    # HOM-1591 A2: auth.json
    def test_codex_never_reads_auth_json(self):
        ses, roll = self.codex_setup()
        for path in (str(self.home / ".codex/auth.json"), str(ses) + "/../../../../auth.json"):
            self.assertEqual(self.codex_paths({path: 0}), [roll], path)

    # HOM-1591 A2: any other file outside sessions/, or not a .jsonl inside it
    def test_codex_reads_only_jsonl_under_sessions(self):
        ses, roll = self.codex_setup()
        for path in (self.home / ".codex/history.jsonl", ses / "notes.txt", self.jev, self.t):
            self.assertEqual(self.codex_paths({str(path): 0}), [roll], path)

    # HOM-1591 A2: a symlink leaving sessions/, or a .jsonl name pointing at another kind of file
    def test_codex_refuses_symlinks_leaving_sessions(self):
        ses, roll = self.codex_setup()
        (ses / "auth.jsonl").symlink_to(self.home / ".codex/auth.json")
        (ses / "history.jsonl").symlink_to(self.home / ".codex/history.jsonl")
        (ses / "up").symlink_to(self.home / ".codex")
        (ses / "text.jsonl").symlink_to(ses / "notes.txt")
        self.assertEqual(self.codex_paths(), [roll])

    # HOM-1591 A2: sessions/ itself a symlink (to the whole Codex dir) is refused
    def test_codex_refuses_a_symlinked_sessions_dir(self):
        (self.home / ".codex/history.jsonl").write_bytes(b'{"h":1}\n')
        (self.home / ".codex/sessions").symlink_to(self.home / ".codex")
        self.assertEqual(self.codex_paths(), [])

    def test_bad_request_is_refused(self):
        for req in ({"zrodlo": "/etc", "pliki": {}}, {"zrodlo": "jev", "pliki": []}, ["x"]):
            out, err = io.BytesIO(), io.StringIO()
            rc = lc.main(io.BytesIO(json.dumps(req).encode()), out, home=self.home, err=err)
            self.assertEqual((rc, out.getvalue()), (2, b""), req)


if __name__ == "__main__":
    unittest.main()
