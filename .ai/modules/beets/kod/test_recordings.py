#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/recordings.py (HOM-189). Run: python3 .ai/modules/beets/kod/test_recordings.py"""
import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# The plugins import beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p if isinstance(p, str) else p.decode("utf-8", "replace")

import recordings as rc  # noqa: E402


class Item(types.SimpleNamespace):
    def __init__(self, id, artist, title, **kw):
        d = dict(album="", album_id=None, mb_trackid="", length=200.0, bitrate=320000, format="MP3", flex={})
        d.update(kw)
        super().__init__(id=id, artist=artist, title=title, **d)

    def get(self, k, default=None):
        return self.flex.get(k, getattr(self, k, default))


class FakeFile(types.SimpleNamespace):
    """MediaFile stand-in: tags from a dict keyed by file name, save() records the change."""
    def __init__(self, tags, **kw):
        d = dict(encoder="", isrc="", length=200.0, artist="", albumartist="", album="", title="", lyrics=None, label=None,
                 disc=1, disctotal=1, art=None, mgfile=types.SimpleNamespace(tags=tags))
        d.update(kw)
        super().__init__(**d)
        self.saved = False

    def save(self):
        self.saved = True


class Titles(unittest.TestCase):
    def test_version_suffix_in_brackets(self):
        self.assertEqual(rc.tidy_title("I Will Be Here - Wolfgang Gartner Remix"), "I Will Be Here (Wolfgang Gartner Remix)")
        self.assertEqual(rc.tidy_title('True Survivor - From "Kung Fury"'), 'True Survivor (From "Kung Fury")')
        self.assertEqual(rc.tidy_title("Song - Radio Edit"), "Song (Radio Edit)")
        self.assertEqual(rc.tidy_title("Kocham Cię - Live"), "Kocham Cię (Live)")

    def test_remaster_dropped(self):
        self.assertEqual(rc.tidy_title("Bohemian Rhapsody - Remastered 2011"), "Bohemian Rhapsody")
        self.assertEqual(rc.tidy_title("Song - 2015 Remaster"), "Song")
        self.assertEqual(rc.tidy_title("Song - Edit - 2011 Remaster"), "Song (Edit)")

    def test_other_dashes_stay(self):
        self.assertEqual(rc.tidy_title("Jest taki samotny dom (Live)"), "Jest taki samotny dom (Live)")
        self.assertEqual(rc.tidy_title("Part 1 - The Beginning"), "Part 1 - The Beginning")
        self.assertEqual(rc.tidy_title(""), "")


class Helpers(unittest.TestCase):
    def test_safe_folder_names(self):
        self.assertEqual(rc.safe('True Survivor (From "Kung Fury")'), "True Survivor (From _Kung Fury_)")
        self.assertEqual(rc.safe("AC/DC"), "AC_DC")
        self.assertEqual(rc.safe(" .. "), "_")

    def test_recorder(self):
        self.assertTrue(rc.is_recording(types.SimpleNamespace(encoder="Resona 0.4.1")))
        self.assertFalse(rc.is_recording(types.SimpleNamespace(encoder="LAME3.100")))
        self.assertFalse(rc.is_recording(types.SimpleNamespace(encoder=None)))

    def test_organization(self):
        self.assertEqual(rc.organization(FakeFile({"organization": ["Musical Freedom"]})), "Musical Freedom")
        self.assertEqual(rc.organization(FakeFile({})), "")


class Stage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.inbox = os.path.join(self.tmp.name, "inbox")
        self.aside = os.path.join(self.tmp.name, "odl")
        self.files = {}
        os.makedirs(os.path.join(self.inbox, "albumy", "A"))

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, **tags):
        p = os.path.join(self.inbox, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as f:
            f.write("x")
        self.files[os.path.basename(p)] = FakeFile(tags.pop("raw", {}), **tags)
        return p

    def run_stage(self, apply=True):
        rc.step_stage(apply, inbox=self.inbox, stage=os.path.join(self.inbox, "nagrania"), aside=self.aside,
                      open_file=lambda p: self.files[os.path.basename(p)])

    def test_recording_staged_with_lyrics_label_cover(self):
        self.put("Tiësto/Kaleidoscope_ Remixed/T - Song - X Remix.flac", encoder="Resona 0.4.1", artist="Tiësto",
                 album="Kaleidoscope: Remixed", art=b"jpg", raw={"organization": ["Musical Freedom"]})
        with open(os.path.join(self.inbox, "Tiësto/Kaleidoscope_ Remixed/T - Song - X Remix.lrc"), "w") as f:
            f.write("[00:01.00] la\n")
        self.run_stage()
        d = os.path.join(self.inbox, "nagrania", "Tiësto", "Kaleidoscope_ Remixed")
        self.assertTrue(os.path.isfile(os.path.join(d, "T - Song - X Remix.flac")))
        with open(os.path.join(d, "cover.jpg"), "rb") as f:
            self.assertEqual(f.read(), b"jpg")
        mf = self.files["T - Song - X Remix.flac"]
        self.assertEqual((mf.lyrics, mf.label, mf.saved), ("[00:01.00] la", "Musical Freedom", True))
        self.assertTrue(os.path.isfile(os.path.join(self.aside, "lrc", "Tiësto", "Kaleidoscope_ Remixed",
                                                    "T - Song - X Remix.lrc")))

    def test_disc_total_raised(self):
        self.put("b.flac", encoder="Resona 0.4.1", artist="B", album="Live", disc=2, disctotal=0)
        self.run_stage()
        self.assertEqual(self.files["b.flac"].disctotal, 2)

    def test_loose_music_to_single_album_folders_stay(self):
        self.put("x.mp3", encoder="LAME")
        self.put("Folder/y.mp3", encoder="LAME")
        self.put("albumy/A/z.mp3", encoder="LAME")
        self.put(".stversions/w.flac", encoder="Resona 0.4.1", album="Old")
        self.run_stage()
        self.assertTrue(os.path.isfile(os.path.join(self.inbox, "single", "x.mp3")))
        self.assertTrue(os.path.isfile(os.path.join(self.inbox, "single", "Folder", "y.mp3")))
        self.assertTrue(os.path.isfile(os.path.join(self.inbox, "albumy", "A", "z.mp3")))
        self.assertTrue(os.path.isfile(os.path.join(self.inbox, ".stversions", "w.flac")))

    def test_emptied_source_folders_removed(self):
        self.put("Tiësto/Kaleidoscope_ Remixed/a.flac", encoder="Resona 0.4.1", album="K")
        self.put("Mix/Part/b.mp3", encoder="LAME")
        self.put("Mix/keep.txt")
        os.makedirs(os.path.join(self.inbox, "spotify"))
        self.run_stage()
        self.assertFalse(os.path.exists(os.path.join(self.inbox, "Tiësto")))
        self.assertFalse(os.path.exists(os.path.join(self.inbox, "Mix", "Part")))
        self.assertTrue(os.path.isfile(os.path.join(self.inbox, "Mix", "keep.txt")))
        self.assertTrue(os.path.isdir(os.path.join(self.inbox, "spotify")))
        self.assertTrue(os.path.isdir(os.path.join(self.inbox, "albumy", "A")))

    def test_same_track_twice_keeps_longest(self):
        self.put("F/Felicità/a.flac", encoder="Resona 0.4.1", artist="F", album="Felicità", isrc="USBI10000114", length=191.0,
                 track=2, raw={"tracknumber": ["2"]})
        open(os.path.join(self.inbox, "F/Felicità/a.lrc"), "w").close()
        self.put("F/Felicità/a (2).flac", encoder="Resona 0.4.1", artist="F", album="Felicità", isrc="USBI10000114",
                 length=192.0, track=1, raw={"tracknumber": ["1"], "discnumber": ["1"]})
        self.put("F/Felicità/b.flac", encoder="Resona 0.4.1", album="Felicità", isrc="", artist="F", title="B",
                 length=100.0)
        self.put("F/Felicità/b (2).flac", encoder="Resona 0.4.1", album="Felicità", isrc="", artist="F",
                 title="B", length=100.0)
        self.put("F/Felicità/c.flac", encoder="Resona 0.4.1", album="Felicità", isrc="", artist="F", title="B",
                 length=300.0)
        self.run_stage()
        d = os.path.join(self.inbox, "nagrania", "F", "Felicità")
        self.assertEqual(sorted(os.listdir(d)), ["a (2).flac", "b.flac", "c.flac"])
        dup = os.path.join(self.aside, "duplikaty-nagran", "F", "Felicità")
        self.assertEqual(sorted(os.listdir(dup)), ["a.flac", "a.lrc", "b (2).flac"])
        self.assertFalse(os.path.exists(os.path.join(self.inbox, "F")))

    def test_dry_run_changes_nothing(self):
        p = self.put("r.flac", encoder="Resona 0.4.1", album="A")
        self.run_stage(apply=False)
        self.assertTrue(os.path.isfile(p))
        self.assertFalse(self.files["r.flac"].saved)

    def test_clean_stage_keeps_pending_albums(self):
        stage = os.path.join(self.inbox, "nagrania")
        done, pending = os.path.join(stage, "A", "Done"), os.path.join(stage, "B", "Pending")
        for d in (done, pending):
            os.makedirs(d)
            open(os.path.join(d, "cover.jpg"), "w").close()
        open(os.path.join(pending, "1.flac"), "w").close()
        rc.clean_stage(stage)
        self.assertFalse(os.path.exists(os.path.join(stage, "A")))
        self.assertTrue(os.path.isfile(os.path.join(pending, "cover.jpg")))


class Copies(unittest.TestCase):
    def rec(self, **kw):
        d = dict(album="Kaleidoscope: Remixed", album_id=3, format="FLAC", bitrate=1700000, length=493.0,
                 flex={"data_source": "Spotify"})
        d.update(kw)
        return Item(10, "Tiësto", "I Will Be Here (Wolfgang Gartner Remix)", **d)

    def test_mp3_single_replaced(self):
        old = Item(1, "Tiesto", "I Will Be Here (Wolfgang Gartner remix)", length=493.5)
        self.assertTrue(rc.replaceable(old, self.rec()))

    def test_track_of_other_album_kept(self):
        old = Item(1, "Tiësto", "I Will Be Here (Wolfgang Gartner Remix)", album="Other", album_id=7)
        self.assertFalse(rc.replaceable(old, self.rec()))

    def test_same_album_copy_replaced(self):
        old = Item(1, "Tiësto", "I Will Be Here (Wolfgang Gartner Remix)", album="Kaleidoscope: Remixed",
                   album_id=7, length=493.0)
        self.assertTrue(rc.replaceable(old, self.rec()))

    def test_other_version_or_better_file_kept(self):
        self.assertFalse(rc.replaceable(Item(1, "Tiësto", "I Will Be Here", length=493.0), self.rec()))
        self.assertFalse(rc.replaceable(Item(1, "Tiësto", "I Will Be Here (Wolfgang Gartner Remix)",
                                             length=300.0), self.rec()))
        better = Item(1, "Tiësto", "I Will Be Here (Wolfgang Gartner Remix)", format="FLAC", bitrate=2300000,
                      length=493.0)
        self.assertFalse(rc.replaceable(better, self.rec()))
        other_rec = self.rec()
        other_rec.id = 11
        self.assertFalse(rc.replaceable(other_rec, self.rec()))


class Playlists(unittest.TestCase):
    def test_relative_and_absolute_lines(self):
        with tempfile.TemporaryDirectory() as music:
            pdir = os.path.join(music, "Playlists")
            os.makedirs(pdir)
            old, new = os.path.join(music, "T", "Single", "a.mp3"), os.path.join(music, "T", "Album", "14 a.flac")
            with open(os.path.join(pdir, "rel.m3u8"), "w") as f:
                f.write("#EXTM3U\n../T/Single/a.mp3\n../T/Single/b.mp3\n")
            with open(os.path.join(pdir, "abs.m3u"), "w") as f:
                f.write(old + "\n")
            with open(os.path.join(pdir, "none.m3u8"), "w") as f:
                f.write("#EXTM3U\n../X/c.mp3\n")
            self.assertEqual(rc.repoint_playlists(old, new, pdir), 2)
            with open(os.path.join(pdir, "rel.m3u8")) as f:
                self.assertEqual(f.read(), "#EXTM3U\n../T/Album/14 a.flac\n../T/Single/b.mp3\n")
            with open(os.path.join(pdir, "abs.m3u")) as f:
                self.assertEqual(f.read(), new + "\n")


if __name__ == "__main__":
    unittest.main()
