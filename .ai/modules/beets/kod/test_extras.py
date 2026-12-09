#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/extras.py (HOM-116). Run: python3 .ai/modules/beets/kod/test_extras.py"""
import collections
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# extras, enrich and libnorm import beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p.decode("utf-8", "replace")

import extras as ex  # noqa: E402


class Item(types.SimpleNamespace):
    def __init__(self, artist, title="t", **kw):
        d = dict(flex={})
        d.update(kw)
        super().__init__(artist=artist, title=title, **d)

    def get(self, k, default=None):
        return self.flex.get(k, getattr(self, k, default))


def song(artist, title, genre="Dance", date="2010-05-01T07:00:00Z", art="https://x/100x100bb.jpg"):
    return {"artistName": artist, "trackName": title, "primaryGenreName": genre,
            "releaseDate": date, "artworkUrl100": art}


class Tidy(unittest.TestCase):
    def test_urls(self):
        self.assertEqual(ex.strip_urls("Ghost Busters (Housebrothers V.I.P Mix) www.music4you.hu"),
                         "Ghost Busters (Housebrothers V.I.P Mix)")
        self.assertEqual(ex.strip_urls("Try To Stand Freeze (Radio Lopez) .pl"), "Try To Stand Freeze (Radio Lopez)")
        self.assertEqual(ex.strip_urls("Crazy in the Night (Darius & Finlay Remix)(UpByDOMINICO)"),
                         "Crazy in the Night (Darius & Finlay Remix)")
        self.assertEqual(ex.strip_urls("www.djwitek.prv.pl"), "")
        self.assertEqual(ex.strip_urls("Dot Com Love"), "Dot Com Love")

    def test_genres(self):
        self.assertIsNone(ex.tidy_genres(["Dance", "House"]))
        self.assertIsNone(ex.tidy_genres([]))
        self.assertEqual(ex.tidy_genres(["Other"]), [])
        self.assertEqual(ex.tidy_genres(["www.MegaMuza.net"]), [])
        self.assertEqual(ex.tidy_genres(["Electro House", "Dance"]), ["House", "Dance"])

    def test_search_title(self):
        self.assertEqual(ex.search_title("Umbrella (DJ Nejtrino & DJ Stranger Remix) feat. X"), "Umbrella")
        self.assertEqual(ex.search_title("Back Then [Groovemix] www.megamuza.net"), "Back Then")


class Itunes(unittest.TestCase):
    def test_original_year_and_genre(self):
        hits = [song("Rihanna", "Umbrella (feat. JAŸ-Z)", "Pop", "2007-03-29T07:00:00Z"),
                song("Rihanna", "Umbrella (feat. JAŸ-Z) [The Lindbergh Palace]", "R&B/Soul", "2009-01-27T12:00:00Z")]
        genre, year, art = ex.itunes_pick("Rihanna", "Umbrella", hits)
        self.assertEqual((genre, year), ("Pop", 2007))
        self.assertEqual(art, "https://x/1000x1000bb.jpg")

    def test_remix_gets_genre_and_cover_but_not_original_year(self):
        hits = [song("Rihanna", "Umbrella (feat. JAŸ-Z)", "Pop", "2007-03-29T07:00:00Z")]
        genre, year, art = ex.itunes_pick("Rihanna", "Umbrella (DJ Nejtrino Remix)", hits)
        self.assertEqual((genre, year), ("Pop", 0))
        self.assertTrue(art)

    def test_other_artist_or_title_ignored(self):
        hits = [song("Someone Else", "Umbrella"), song("Rihanna", "Unfaithful")]
        self.assertEqual(ex.itunes_pick("Rihanna", "Umbrella", hits), ("", 0, ""))


class Lyrics(unittest.TestCase):
    H = {"artistName": "Rihanna", "trackName": "Umbrella", "duration": 276.0,
         "syncedLyrics": "[00:01.00] Uh-huh", "plainLyrics": "Uh-huh", "instrumental": False}

    def test_synced_when_length_agrees(self):
        self.assertEqual(ex.lrclib_pick("Rihanna", "Umbrella", 270, [self.H]), ("[00:01.00] Uh-huh", True, False))

    def test_remix_gets_plain_original(self):
        self.assertEqual(ex.lrclib_pick("Rihanna", "Umbrella (Bootleg)", 400, [self.H]), ("Uh-huh", False, False))

    def test_instrumental(self):
        h = dict(self.H, syncedLyrics=None, plainLyrics=None, instrumental=True)
        self.assertEqual(ex.lrclib_pick("Rihanna", "Umbrella", 276, [h]), ("", False, True))

    def test_no_match(self):
        self.assertIsNone(ex.lrclib_pick("Fragma", "Umbrella", 276, [self.H]))
        self.assertIsNone(ex.lrclib_pick("Rihanna", "Unfaithful", 276, [self.H]))


class Misc(unittest.TestCase):
    def test_fold_bpm(self):
        self.assertEqual(ex.fold_bpm(64.0), 64)
        self.assertEqual(ex.fold_bpm(127.6), 128)
        self.assertEqual(ex.fold_bpm(256.2), 128)
        self.assertEqual(ex.fold_bpm(43.0), 86)
        self.assertEqual(ex.fold_bpm(0), 0)

    def test_beats_bpm(self):
        times = [i * 0.468 for i in range(40)] + [40 * 0.468 + 0.9]  # 128.2 BPM and one dropout
        self.assertEqual(ex.fold_bpm(ex.beats_bpm(times)), 128)
        self.assertEqual(ex.beats_bpm([0.0, 0.5]), 0.0)

    def test_key_format(self):
        for k in ("Am", "F#", "Bbm", "C"):
            self.assertTrue(ex.KEY.match(k))
        self.assertFalse(ex.KEY.match("Unable to decode packet"))

    def test_artist_photo_guard(self):
        pic = "https://cdn/images/artist/abc/1000x1000.jpg"
        ex.en.dz = lambda path, **kw: {"data": [{"name": kw["q"], "picture_xl": pic}]}
        self.assertEqual(ex.deezer_artist_photo("Fragma"), pic)
        self.assertEqual(ex.deezer_artist_photo("As"), "")
        self.assertEqual(ex.deezer_artist_photo("Time"), "")
        ex.en.dz = lambda path, **kw: {"data": [{"name": kw["q"], "picture_xl": "https://cdn/images/artist//1000x1000.jpg"}]}
        self.assertEqual(ex.deezer_artist_photo("Fragma"), "")

    def test_guess_genre(self):
        by_artist = {"rihanna": collections.Counter({"Pop": 3, "R&B": 2, "Dance": 1})}
        self.assertEqual(ex.guess_genre(Item("Rihanna"), by_artist), ["Pop", "R&B"])
        self.assertEqual(ex.guess_genre(Item("Nobody", flex={"skladanka": "Składanka House"}), by_artist), ["House"])
        self.assertEqual(ex.guess_genre(Item("Nobody", flex={"skladanka": "Składanka Różności"}), by_artist), [])


if __name__ == "__main__":
    unittest.main()
