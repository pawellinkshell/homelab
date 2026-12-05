"""Tests of unpack() in inbox-loop.sh (HOM-1042): nothing already set aside or unpacked is overwritten.

The functions run in `sh` with /inbox, /odlozone and /dzwonki moved to a temp dir and a fake bsdtar
that writes one file `utwor.mp3` holding the archive's name.
  python3 deploy/beets/test_inbox_loop.py
"""
import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE_BSDTAR = """#!/bin/sh
# bsdtar -xf <archive> -C <dir>; an archive named *zepsute* fails like a broken RAR
case "$2" in *zepsute*) exit 1 ;; esac
basename "$2" > "$4/utwor.mp3"
"""


def script_functions(root):
    """inbox-loop.sh up to the quiet-hours block (helpers + unpack), paths moved under root."""
    with open(os.path.join(HERE, "inbox-loop.sh"), encoding="utf-8") as f:
        text = f.read().split("# Cisza nocna")[0]
    return re.sub(r"(?<![\w/])/(inbox|odlozone|dzwonki)\b", lambda m: f"{root}/{m.group(1)}", text)


class Unpack(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        for p in ("inbox/albumy", "odlozone/archiwa", "odlozone/archiwa-uszkodzone", "bin"):
            os.makedirs(os.path.join(self.d, p))
        with open(os.path.join(self.d, "bin", "bsdtar"), "w") as f:
            f.write(FAKE_BSDTAR)
        os.chmod(os.path.join(self.d, "bin", "bsdtar"), 0o755)

    def tearDown(self):
        subprocess.run(["rm", "-rf", self.d])

    def put(self, rel, text):
        with open(os.path.join(self.d, rel), "w") as f:
            f.write(text)

    def read(self, rel):
        with open(os.path.join(self.d, rel)) as f:
            return f.read()

    def unpack(self):
        env = dict(os.environ, PATH=os.path.join(self.d, "bin") + os.pathsep + os.environ["PATH"])
        r = subprocess.run(["sh", "-c", script_functions(self.d) + "\nunpack\n"], env=env,
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_set_aside_archive_with_same_name_is_kept(self):
        # HOM-1042 A1: a second archive of the same name does not replace the one already set aside.
        self.put("odlozone/archiwa/Album.zip", "stare")
        self.put("odlozone/archiwa-uszkodzone/Album zepsute.rar", "stare uszkodzone")
        self.put("inbox/Album.zip", "nowe")
        self.put("inbox/Album zepsute.rar", "nowe uszkodzone")
        self.unpack()
        self.assertEqual(self.read("odlozone/archiwa/Album.zip"), "stare")
        self.assertEqual(self.read("odlozone/archiwa/Album-1.zip"), "nowe")
        self.assertEqual(self.read("odlozone/archiwa-uszkodzone/Album zepsute.rar"), "stare uszkodzone")
        self.assertEqual(self.read("odlozone/archiwa-uszkodzone/Album zepsute-1.rar"), "nowe uszkodzone")
        self.assertFalse(os.path.exists(os.path.join(self.d, "inbox/Album.zip")))
        self.assertEqual(self.read("inbox/albumy/Album/utwor.mp3"), "Album.zip\n")

    def test_unpack_target_file_with_same_name_is_kept(self):
        # HOM-1042 A2: an unpacked file does not overwrite a file of the same name in the target folder.
        os.makedirs(os.path.join(self.d, "inbox/albumy/Album"))
        self.put("inbox/albumy/Album/utwor.mp3", "stary")
        self.put("inbox/Album.zip", "nowe")
        self.unpack()
        self.assertEqual(self.read("inbox/albumy/Album/utwor.mp3"), "stary")
        self.assertEqual(self.read("inbox/albumy/Album-1/utwor.mp3"), "Album.zip\n")
        self.assertEqual([e for e in os.listdir(os.path.join(self.d, "inbox/albumy")) if "rozpakowywanie" in e], [])

    def test_existing_staging_named_dir_is_kept(self):
        # HOM-1050 A1: a folder that happens to carry the staging name is not deleted.
        os.makedirs(os.path.join(self.d, "inbox/albumy/Album"))
        os.makedirs(os.path.join(self.d, "inbox/albumy/Album-1.rozpakowywanie"))
        self.put("inbox/albumy/Album-1.rozpakowywanie/old.mp3", "stary")
        self.put("inbox/Album.zip", "nowe")
        self.unpack()
        self.assertEqual(self.read("inbox/albumy/Album-1.rozpakowywanie/old.mp3"), "stary")
        self.assertEqual(self.read("inbox/albumy/Album-1/utwor.mp3"), "Album.zip\n")
        self.assertEqual([e for e in os.listdir(os.path.join(self.d, "inbox/albumy")) if "rozpakowywanie" in e],
                         ["Album-1.rozpakowywanie"])


if __name__ == "__main__":
    unittest.main()
