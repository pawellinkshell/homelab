#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/enrich.py (HOM-115). Run: python3 .ai/modules/beets/kod/test_enrich.py"""
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# enrich and libnorm import beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p.decode("utf-8", "replace")

import enrich as en  # noqa: E402


class Item(types.SimpleNamespace):
    def __init__(self, artist, title="t", **kw):
        d = dict(album="", track=0, album_id=None, mb_trackid="", length=200.0, bitrate=320000,
                 format="MP3", genres=[], year=0, language="", flex={})
        d.update(kw)
        super().__init__(artist=artist, title=title, **d)

    def get(self, k, default=None):
        return self.flex.get(k, getattr(self, k, default))


def rec(artist, title, rid="r1"):
    return {"id": rid, "title": title, "artists": [{"name": artist, "id": "a1"}]}


class Genres(unittest.TestCase):
    def test_mapping_and_order(self):
        self.assertEqual(en.canon_genres(["electro house", "Dance", "pop"]), ["House", "Dance", "Pop"])
        self.assertEqual(en.canon_genres(["Rap/Hip Hop", "R&B"]), ["Hip-Hop", "R&B"])
        self.assertEqual(en.canon_genres(["disco polo", "pop"]), ["Disco Polo", "Pop"])
        self.assertEqual(en.canon_genres(["Latin Music", "reggaeton"]), ["Latin"])
        self.assertEqual(en.canon_genres(["Films/Games"]), ["Soundtrack"])

    def test_unknown_and_duplicates_dropped(self):
        self.assertEqual(en.canon_genres(["", None, "spoken word", "pop", "dance-pop"]), ["Pop", "Dance"])


class Polish(unittest.TestCase):
    def test_letters_and_words(self):
        self.assertTrue(en.polish("Piękni i Młodzi", "Niewiara"))
        self.assertTrue(en.polish("Boys", "Oj Mamo Mamo"))
        self.assertTrue(en.polish("", "Kocham cię dla ciebie"))

    def test_not_polish(self):
        self.assertFalse(en.polish("Rihanna", "Only Girl (In The World)"))
        self.assertFalse(en.polish("Mejaši", "Zavela me Ana"))
        self.assertFalse(en.polish("Gipsy Kings", "Bamboleo"))


class Agreement(unittest.TestCase):
    def test_same_artist(self):
        self.assertTrue(en.same_artist("Manian", "DJ Manian, Carlprit"))
        self.assertTrue(en.same_artist("Remady P&R", "Remady"))
        self.assertFalse(en.same_artist("Greg Cerrone", "DJ Remo"))

    def test_similar_title(self):
        self.assertTrue(en.similar_title("No Superstar (Svenstrup Vendelboe Remix)", "No Superstar"))
        self.assertFalse(en.similar_title("Pilling Me 2", "Mizar"))

    def test_credit(self):
        self.assertEqual(en.credit([{"name": "A", "joinphrase": " feat. "}, {"name": "B"}]), "A feat. B")
        self.assertEqual(en.credit([{"name": "A"}, {"name": "B"}]), "A, B")


class AcoustidPick(unittest.TestCase):
    def test_agreeing_recording(self):
        res = [{"score": 0.96, "recordings": [rec("Remady", "No Superstar (Svenstrup & Vendelboe remix)")]}]
        self.assertEqual(en.acoustid_pick("Remady P&R", "No Superstar (Svenstrup Vendelboe Remix)", res)[1], 0.96)

    def test_other_artist_rejected(self):
        res = [{"score": 0.97, "recordings": [rec("DJ Remo", "Mizar (Audiofly remix)")]}]
        self.assertIsNone(en.acoustid_pick("Greg Cerrone", "Pilling Me 2 (Klaas Mash Up)", res))

    def test_no_artist_needs_high_score(self):
        res = [{"score": 0.92, "recordings": [rec("Bez Cenzury", "Do Dupy")]}]
        self.assertEqual(en.acoustid_pick("", "19", res)[0]["title"], "Do Dupy")
        self.assertEqual(en.acoustid_pick("", "6b418dd4002750ba4b269cc5", res)[0]["title"], "Do Dupy")
        res[0]["score"] = 0.85
        self.assertIsNone(en.acoustid_pick("", "19", res))

    def test_no_artist_title_must_agree(self):
        res = [{"score": 0.99, "recordings": [rec("Rheostatics", "Trans Jam")]}]
        self.assertIsNone(en.acoustid_pick("", "s david bowie lets dance", res))
        res = [{"score": 0.96, "recordings": [rec("Akcent", "Oj mamo mamo")]}]
        self.assertEqual(en.acoustid_pick("", "oj mamo mamo akcent", res)[0]["title"], "Oj mamo mamo")

    def test_low_score_and_empty_recordings(self):
        self.assertIsNone(en.acoustid_pick("A", "B", [{"score": 0.5, "recordings": [rec("A", "B")]}]))
        self.assertIsNone(en.acoustid_pick("A", "B", [{"score": 0.99, "recordings": None}]))


class Compilation(unittest.TestCase):
    def test_priority(self):
        c = en.compilation
        self.assertEqual(c(["Disco Polo", "Pop"], 2013, True, "x"), "Składanka Disco Polo")
        self.assertEqual(c(["Dance"], 2014, True, "Ruda tańczy jak szalona", "Czadoman"), "Składanka Disco Polo")
        self.assertEqual(c([], 1997, True, "Rybki", "Tarzan Boy"), "Składanka Disco Polo")
        self.assertEqual(c(["Rock"], 1989, True, "Tylko ja i ty", "Dżem"), "Składanka Polski Rock")
        self.assertEqual(c(["Hip-Hop"], 2005, True, "Świadomość", "WWO"), "Składanka Polski Hip-Hop")
        self.assertEqual(c(["Pop"], 2000, True, "Zawsze z Tobą chciałbym być", "Ich Troje"), "Składanka Polska")
        self.assertEqual(c(["Dance", "Electronic"], 2009, True, "Put Ur Hands Up (radio cut)", "Wet Fingers"),
                         "Składanka Elektroniczna")
        self.assertEqual(c(["Dance"], 1995, False, "x"), "Składanka lat 90")
        self.assertEqual(c(["Pop"], 1984, False, "x"), "Składanka lat 80")
        self.assertEqual(c(["Pop"], 1972, False, "x"), "Składanka Klasyki")
        self.assertEqual(c(["Latin", "Pop"], 2010, False, "x"), "Składanka Latino")
        self.assertEqual(c(["Hip-Hop"], 2010, False, "x"), "Składanka Hip-Hop")
        self.assertEqual(c(["Pop"], 2010, False, "Song (Club Mix)"), "Składanka Klubowa")
        self.assertEqual(c(["House", "Dance"], 0, False, "x"), "Składanka House")
        self.assertEqual(c(["Electronic"], 0, False, "x"), "Składanka Elektroniczna")
        self.assertEqual(c(["Dance"], 2011, False, "x"), "Składanka Taneczna")
        self.assertEqual(c(["Pop"], 2011, False, "x"), "Składanka Pop")
        self.assertEqual(c([], 0, False, "x"), "Składanka Różności")

    def test_wants_compilation(self):
        self.assertTrue(en.wants_compilation(Item("A", "Song")))
        self.assertTrue(en.wants_compilation(Item("A", "Song", album="Song")))
        self.assertFalse(en.wants_compilation(Item("A", "Song", album="Only By The Night")))
        self.assertFalse(en.wants_compilation(Item("A", "Song", album_id=3, album="Granda")))
        self.assertTrue(en.wants_compilation(Item("A", "S", album="Składanka Pop", flex={"skladanka": "Składanka Pop"})))


class TrackNumbers(unittest.TestCase):
    def test_members_keep_numbers_new_appended(self):
        a = Item("A", "x", id=1, track=1, flex={"skladanka": "S"})
        b = Item("C", "x", id=2, track=2, flex={"skladanka": "S"})
        new = Item("B", "x", id=3, track=7, flex={"skladanka": "Other"})
        self.assertEqual(en.track_numbers([a, b, new], "S"), {1: 1, 2: 2, 3: 3})

    def test_duplicates_renumbered(self):
        a = Item("B", "x", id=1, track=1, flex={"skladanka": "S"})
        b = Item("A", "x", id=2, track=1, flex={"skladanka": "S"})
        self.assertEqual(en.track_numbers([a, b], "S"), {2: 1, 1: 2})


class Copies(unittest.TestCase):
    def test_exact_copies_and_best(self):
        a = Item("As", "Na Zamku", bitrate=128000, length=200)
        b = Item("AS", "Na Zamku [2]", bitrate=192000, length=201)
        c = Item("As", "Na Zamku", length=320)  # extended version: not a copy
        groups = en.exact_copies([a, b, c])
        self.assertEqual(len(groups), 1)
        best, others = en.keep_best(groups[0])
        self.assertIs(best, b)
        self.assertEqual(others, [a])

    def test_lossless_wins_and_album_tracks_skipped(self):
        a = Item("X", "Y", format="FLAC", bitrate=900000)
        b = Item("X", "Y", bitrate=320000)
        self.assertIs(en.keep_best([b, a])[0], a)
        t1 = Item("X", "Ścieżka", album="A", track=1, album_id=5)
        t2 = Item("X", "Ścieżka", album="A", track=2, album_id=5)
        self.assertEqual(en.exact_copies([t1, t2]), [])


class Playlists(unittest.TestCase):
    def test_rules(self):
        out = en.nsp_rules({1990: 12, 2010: 300, 1980: 3}, {"House": 40, "Jazz": 2, "Other": 50})
        self.assertEqual(sorted(out), ["Gatunek - House.nsp", "Lata 2010.nsp", "Lata 90.nsp"])
        self.assertEqual(out["Lata 90.nsp"]["all"], [{"inTheRange": {"year": [1990, 1999]}}])
        self.assertEqual(out["Gatunek - House.nsp"]["all"], [{"is": {"genre": "House"}}])


class FirstYear(unittest.TestCase):
    def rec(self, artist, title, date):
        return {"title": title, "first-release-date": date, "artist-credit": [{"name": artist}]}

    def test_earliest_agreeing_recording(self):
        recs = [self.rec("ABBA", "The Winner Takes It All", "1999-01-01"),
                self.rec("ABBA", "The Winner Takes It All", "1980-07-21"),
                self.rec("Other", "The Winner Takes It All", "1970")]
        self.assertEqual(en.first_year("ABBA", "The Winner Takes It All", recs), 1980)

    def test_remix_must_match(self):
        recs = [self.rec("Boney M.", "Daddy Cool", "1976")]
        self.assertEqual(en.first_year("Boney M.", "Daddy Cool 2015 (Jepetto Retro Disco Club Mix)", recs), 0)

    def test_feat_ignored(self):
        recs = [self.rec("Remady", "Do It on My Own", "2013")]
        self.assertEqual(en.first_year("Remady", "Do It on My Own feat. Craig David", recs), 2013)


class Misc(unittest.TestCase):
    def test_year_of(self):
        self.assertEqual(en.year_of("2013-05-01"), 2013)
        self.assertEqual(en.year_of(""), 0)
        self.assertEqual(en.year_of(None), 0)


if __name__ == "__main__":
    unittest.main(verbosity=1)
