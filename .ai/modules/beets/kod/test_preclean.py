#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/preclean.py (HOM-104). Run: python3 .ai/modules/beets/kod/test_preclean.py"""
import importlib.util
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


class FakeTags(dict):
    pass


class FakeFile:
    def __init__(self, tags):
        self.tags = FakeTags({k: [v] for k, v in tags.items()})


FILES = {}
fake_mutagen = types.ModuleType("mutagen")
fake_mutagen.File = lambda path, easy=True: FILES[path]
sys.modules["mutagen"] = fake_mutagen

spec = importlib.util.spec_from_file_location("preclean", os.path.join(HERE, "preclean.py"))
pc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pc)


def plan(path, tags, glued=False):
    FILES[path] = FakeFile(tags)
    return pc.plan(path, glued)[1]


class Clean(unittest.TestCase):
    def test_keeps_names_made_of_digits(self):
        for v in ("1989", "21", "1999", "95-2003", "12-2013"):
            self.assertEqual(pc.clean(v), v)

    def test_junk_only_value_becomes_empty(self):
        self.assertEqual(pc.clean("www.4clubbers.com.pl"), "")

    def test_keeps_real_names(self):
        for v in ("3OH!3", "Boney M.", "C-Bool", "50 Cent", "Hello...", "Ob-La-Di, Ob-La-Da"):
            self.assertEqual(pc.clean(v), v)

    def test_trailing_single_dot_removed(self):
        self.assertEqual(pc.clean("Song."), "Song")

    def test_cp1250_mojibake(self):
        self.assertEqual(pc.clean("bêdê"), "będę")

    def test_utf8_mojibake(self):
        self.assertEqual(pc.clean("MejaÅ¡i"), "Mejaši")

    def test_url_encoding(self):
        self.assertEqual(pc.clean("Moja%20piosenka"), "Moja piosenka")

    def test_video_junk(self):
        self.assertEqual(pc.clean("Ona jest taka cudowna (Oficjalny teledysk)"), "Ona jest taka cudowna")
        self.assertEqual(pc.clean("Niespodziewanie [Full HD]"), "Niespodziewanie")
        self.assertEqual(pc.clean("GDZIE MOJA WOLNO (OFICJALNY TELEDYSK) 1996.avi"), "GDZIE MOJA WOLNO 1996")
        self.assertEqual(pc.clean("Plastikowa Biedronka - Official Music Video"), "Plastikowa Biedronka")

    def test_mix_names_stay(self):
        self.assertEqual(pc.clean("Ghetto Supastar (Video Edit)"), "Ghetto Supastar (Video Edit)")


class FromFilename(unittest.TestCase):
    def test_artist_title(self):
        self.assertEqual(pc.from_filename("/x/C-Bool - House Baby.mp3"), ("C-Bool", "House Baby"))

    def test_artist_title_without_spaces(self):
        self.assertEqual(pc.from_filename("/x/EDWARD MAYA-THIS IS MY LIFE.mp3"), ("EDWARD MAYA", "THIS IS MY LIFE"))

    def test_hyphen_inside_word_not_split(self):
        self.assertEqual(pc.from_filename("/x/Czy chcia-a by Pani.mp3"), (None, "Czy chcia-a by Pani"))

    def test_track_number_prefixes(self):
        self.assertEqual(pc.from_filename("/x/#01. Scotty - The Black Pearl.mp3"), ("Scotty", "The Black Pearl"))
        self.assertEqual(pc.from_filename("/x/( 0)alicia - stereo love.mp3"), ("alicia", "stereo love"))

    def test_digit_only_titles(self):
        self.assertEqual(pc.from_filename("/x/01 - 1999.mp3"), (None, "1999"))
        self.assertEqual(pc.from_filename("/x/95-2003.mp3"), (None, "95-2003"))
        self.assertEqual(pc.from_filename("/x/1989.mp3"), (None, "1989"))

    def test_glued_rating_digit(self):
        self.assertEqual(pc.from_filename("/x/2Akcent - Gwiazda.mp3", glued=True), ("Akcent", "Gwiazda"))
        self.assertEqual(pc.from_filename("/x/3OH!3 - Starstrukk.mp3"), ("3OH!3", "Starstrukk"))


class GluedDir(unittest.TestCase):
    def test_folder_with_rating_digits(self):
        files = [f"{i % 6 + 1}Band{i} - Song.mp3" for i in range(6)] + ["Other - Song.mp3"] * 10
        self.assertTrue(pc.glued_dir(files))

    def test_single_band_name_is_not_a_pattern(self):
        self.assertFalse(pc.glued_dir(["3OH!3 - Starstrukk.mp3", "4Ever - Song.mp3"] + ["A - B.mp3"] * 20))


class Archive(unittest.TestCase):
    def test_archive_posing_as_mp3(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            rar, mp3, zipf = (os.path.join(d, n) for n in ("Dzwonki.rar.mp3", "song.mp3", "pack.mp3"))
            open(rar, "wb").write(b"Rar!\x1a\x07\x00rest")
            open(mp3, "wb").write(b"ID3\x04\x00rest")
            open(zipf, "wb").write(b"PK\x03\x04rest")
            self.assertEqual(pc.archive_name(rar), os.path.join(d, "Dzwonki.rar"))
            self.assertEqual(pc.archive_name(zipf), os.path.join(d, "pack.archiwum"))
            self.assertIsNone(pc.archive_name(mp3))
            open(os.path.join(d, "Dzwonki.rar"), "wb").close()  # left from an earlier upload
            self.assertEqual(pc.archive_name(rar), os.path.join(d, "Dzwonki (2).rar"))


class Plan(unittest.TestCase):
    def test_glued_artist_tag_stripped(self):
        new = plan("/x/2Akcent - Gwiazda.mp3", {"artist": "2Akcent", "title": "Gwiazda"}, glued=True)
        self.assertEqual(new, {"artist": "Akcent"})

    def test_digit_album_and_title_kept(self):
        self.assertEqual(plan("/x/01 - 21.mp3", {"artist": "Adele", "title": "21", "album": "21"}), {})
        self.assertEqual(plan("/x/1989.mp3", {"artist": "Taylor Swift", "title": "1989", "album": "1989"}), {})
        self.assertEqual(plan("/x/a.mp3", {"artist": "Piotr Rogucki", "title": "Kot", "album": "95-2003"}), {})

    def test_track_number_title_replaced_from_filename(self):
        new = plan("/x/03 - Akcent - Gwiazda.mp3", {"artist": "Akcent", "title": "03"})
        self.assertEqual(new, {"title": "Gwiazda"})

    def test_missing_artist_from_filename(self):
        new = plan("/x/Bratanki-czerwone korale.mp3", {"title": "Bratanki-czerwone korale"})
        self.assertEqual(new, {"artist": "Bratanki", "title": "czerwone korale"})

    def test_placeholder_album_removed(self):
        new = plan("/x/A - B.mp3", {"artist": "A", "title": "B", "album": "Nieznany album"})
        self.assertEqual(new, {"album": ""})


if __name__ == "__main__":
    unittest.main(verbosity=1)
