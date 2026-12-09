"""Tests of unpack() in inbox-loop.sh (HOM-1042): nothing already set aside or unpacked is overwritten.

The functions run in `sh` with /inbox, /odlozone and /dzwonki moved to a temp dir and a fake bsdtar
that writes one file `utwor.mp3` holding the archive's name; the full-loop test adds a fake `beet`
that logs its arguments and a no-op `python3` (preclean), and `sleep` ends the pass.
  python3 .ai/modules/beets/kod/test_inbox_loop.py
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


# Moves a directory onto inbox/albumy/Album only after creating that folder: the name got taken in between.
RACING_MV = """#!/bin/sh
for last; do :; done
case "$last" in */inbox/albumy/Album) mkdir "$last" && echo cudzy > "$last/cudzy.mp3" ;; esac
exec /bin/mv "$@"
"""
FAKE_BEET = '#!/bin/sh\nprintf "%s\\n" "$*" >> "$BEET_LOG"\n'


def script_functions(root, full=False):
    """inbox-loop.sh (helpers + unpack, or the whole loop when full), paths moved under root."""
    with open(os.path.join(HERE, "inbox-loop.sh"), encoding="utf-8") as f:
        text = f.read()
    text = text.replace("while :; do", "sleep() { exit 0; }  # test: one pass\nwhile :; do", 1) if full \
        else text.split("# Cisza nocna")[0]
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

    def tool(self, name, text):
        with open(os.path.join(self.d, "bin", name), "w") as f:
            f.write(text)
        os.chmod(os.path.join(self.d, "bin", name), 0o755)

    def unpack(self, full=False):
        env = dict(os.environ, PATH=os.path.join(self.d, "bin") + os.pathsep + os.environ["PATH"],
                   BEET_LOG=os.path.join(self.d, "beet.log"), BEETS_CISZA_OD="0000", BEETS_CISZA_DO="0000")
        script = script_functions(self.d, full) + ("" if full else "\nunpack\n")
        r = subprocess.run(["sh", "-c", script], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def staging(self):
        return sorted(e for e in os.listdir(os.path.join(self.d, "inbox/albumy")) if "rozpakowywanie" in e)

    def test_target_taken_during_move_gets_nothing_inside(self):
        # HOM-1052 A1: the target folder appears between choosing its name and the move.
        self.tool("mv", RACING_MV)
        self.put("inbox/Album.zip", "nowe")
        out = self.unpack()
        self.assertEqual(os.listdir(os.path.join(self.d, "inbox/albumy/Album")), ["cudzy.mp3"])
        self.assertEqual(self.read("inbox/albumy/.rozpakowywanie/utwor.mp3"), "Album.zip\n")
        self.assertEqual(self.read("inbox/Album.zip"), "nowe")
        self.assertIn("ERR archiwum", out)

    def test_hidden_staging_left_over_is_kept_on_broken_archive(self):
        # HOM-1052 A1: a broken archive removes only its own staging dir, not an older one.
        os.makedirs(os.path.join(self.d, "inbox/albumy/.rozpakowywanie"))
        self.put("inbox/albumy/.rozpakowywanie/x.mp3", "stary")
        self.put("inbox/Album zepsute.rar", "nowe")
        self.unpack()
        self.assertEqual(self.read("inbox/albumy/.rozpakowywanie/x.mp3"), "stary")
        self.assertEqual(self.staging(), [".rozpakowywanie"])

    def test_full_loop_imports_visible_staging_named_album(self):
        # HOM-1052 A3: a whole pass keeps Album-1.rozpakowywanie/, imports it like any album, leaves no staging.
        self.tool("beet", FAKE_BEET)
        self.tool("python3", "#!/bin/sh\n")  # preclean.py
        os.makedirs(os.path.join(self.d, "inbox/albumy/Album"))
        os.makedirs(os.path.join(self.d, "inbox/albumy/Album-1.rozpakowywanie"))
        self.put("inbox/albumy/Album/a.mp3", "inny")
        self.put("inbox/albumy/Album-1.rozpakowywanie/old.mp3", "stary")
        self.put("inbox/Album.zip", "nowe")
        for top, _, files in os.walk(os.path.join(self.d, "inbox")):
            for n in files:
                os.utime(os.path.join(top, n), (0, 0))  # no upload in progress
        self.unpack(full=True)
        self.assertEqual(self.read("inbox/albumy/Album-1.rozpakowywanie/old.mp3"), "stary")
        self.assertEqual(self.read("inbox/albumy/Album-1/utwor.mp3"), "Album.zip\n")
        with open(os.path.join(self.d, "beet.log")) as f:
            imports = [line.split(" ", 1)[1].strip() for line in f if line.startswith("import ")]
        albumy = os.path.join(self.d, "inbox/albumy")
        self.assertEqual(sorted(imports), [f"{albumy}/Album-1.rozpakowywanie/", f"{albumy}/Album-1/", f"{albumy}/Album/"])
        self.assertEqual(self.staging(), ["Album-1.rozpakowywanie"])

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
        self.assertEqual(self.staging(), ["Album-1.rozpakowywanie"])


if __name__ == "__main__":
    unittest.main()
