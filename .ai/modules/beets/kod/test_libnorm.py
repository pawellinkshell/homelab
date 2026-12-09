#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/libnorm.py (HOM-104). Run: python3 .ai/modules/beets/kod/test_libnorm.py"""
import importlib.util
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

# libnorm imports beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p.decode("utf-8", "replace")

spec = importlib.util.spec_from_file_location("libnorm", os.path.join(HERE, "libnorm.py"))
ln = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ln)


class Item(types.SimpleNamespace):
    def __init__(self, artist, title="t", **kw):
        d = dict(albumartist="", album="", track=0, album_id=None, mb_trackid="", mb_albumid="", artists=[],
                 length=200.0, bitrate=320000, path=b"/music/x.mp3")
        d.update(kw)
        super().__init__(artist=artist, title=title, **d)


def changes(items, *steps):
    return {it.artist + "|" + it.title: new for it, new in ln.plan(items, set(steps))}


class Case(unittest.TestCase):
    def test_mixed_case_beats_frequency(self):
        items = [Item("TAITO"), Item("TAITO"), Item("Taito")]
        self.assertEqual(changes(items, "case")["TAITO|t"], {"artist": "Taito"})

    def test_matched_spelling_wins(self):
        items = [Item("Charli XCX"), Item("Charli XCX"), Item("Charli xcx", mb_trackid="x")]
        self.assertEqual(changes(items, "case")["Charli XCX|t"], {"artist": "Charli xcx"})

    def test_diacritics_and_dot(self):
        items = [Item("boney m"), Item("Boney M."), Item("Tiesto"), Item("Tiësto", mb_trackid="x")]
        c = changes(items, "case")
        self.assertEqual(c["boney m|t"]["artist"], "Boney M.")
        self.assertEqual(c["Tiesto|t"]["artist"], "Tiësto")

    def test_single_spelling_untouched(self):
        self.assertEqual(changes([Item("ANDRE")], "case"), {})


class Artists(unittest.TestCase):
    def test_split_when_part_is_known(self):
        items = [Item("Avicii"), Item("Avicii & Aloe Blacc", "Wake")]
        self.assertEqual(changes(items, "artists")["Avicii & Aloe Blacc|Wake"],
                         {"artists": ["Avicii", "Aloe Blacc"]})

    def test_no_split_when_no_part_known(self):
        self.assertEqual(changes([Item("Simon & Garfunkel")], "artists"), {})

    def test_no_split_inside_names(self):
        items = [Item("AC/DC"), Item("AC"), Item("Earth, Wind & Fire")]
        self.assertEqual(changes(items, "artists"), {})

    def test_matched_items_keep_musicbrainz_artists(self):
        items = [Item("Avicii"), Item("Avicii & Aloe Blacc", mb_trackid="x")]
        self.assertEqual(changes(items, "artists"), {})

    def test_parts_get_canonical_case(self):
        items = [Item("Taito"), Item("Nicole & TAITO", "n"), Item("Nicole")]
        new = changes(items, "case", "artists")["Nicole & TAITO|n"]
        self.assertEqual(new["artists"], ["Nicole", "Taito"])

    def test_separators(self):
        items = [Item("A"), Item("A vs. B", "1"), Item("A feat. B", "2"), Item("A x B", "3"),
                 Item("A, B & C", "4"), Item("A / B", "5")]
        c = changes(items, "artists")
        for t in "1235":
            self.assertEqual(c["%s|%s" % ([i.artist for i in items if i.title == t][0], t)]["artists"], ["A", "B"])
        self.assertEqual(c["A, B & C|4"]["artists"], ["A", "B", "C"])


class Singles(unittest.TestCase):
    def test_single_gets_own_release(self):
        new = changes([Item("Weekend", "Ona tańczy dla mnie")], "singles")["Weekend|Ona tańczy dla mnie"]
        self.assertEqual(new["album"], "Ona tańczy dla mnie")
        self.assertEqual(new["albumartist"], "Weekend")
        self.assertEqual(new["albumtype"], "single")

    def test_album_tracks_untouched(self):
        self.assertEqual(changes([Item("Brodka", album="Granda", album_id=3)], "singles"), {})


def hit(artist, title, cover="http://c/1.jpg"):
    return {"artist": {"name": artist}, "title": title, "album": {"cover_xl": cover}}


class Covers(unittest.TestCase):
    def cover(self, artist, title, hits):
        return ln.deezer_cover(artist, title, get=lambda url: {"data": hits})

    def test_same_song_other_mix_accepted(self):
        self.assertEqual(self.cover("Marc Korn", "Till the End (Disco Freak Remix)",
                                    [hit("Marc Korn", "Till The End (Radio Edit)")]), "http://c/1.jpg")

    def test_featuring_and_collab_accepted(self):
        self.assertTrue(self.cover("Avicii & Aloe Blacc", "Wake Me Up feat. X",
                                   [hit("Avicii", "Wake Me Up")]))

    def test_other_song_or_artist_rejected(self):
        self.assertIsNone(self.cover("Weekend", "Ona tańczy dla mnie", [hit("Weekend", "Ona jest zakochana")]))
        self.assertIsNone(self.cover("Weekend", "Ona tańczy dla mnie", [hit("Cover Band", "Ona tańczy dla mnie")]))


class Report(unittest.TestCase):
    def test_exact_duplicates_vs_versions(self):
        items = [Item("Afrojack", "Doing It Right"), Item("Afrojack", "Doing It Right [2]"),
                 Item("Basto", "Hold You (extended mix)"), Item("Basto", "Hold You (radio edit)"),
                 Item("", "x"), Item("Ring", "tone", length=20.0)]
        items += [Item("Inkanto", "Ścieżka 1", album="Fiesta", track=1), Item("Inkanto", "Ścieżka 2", album="Fiesta", track=2)]
        r = ln.report(items)
        self.assertIn("Duplikaty (ten sam utwór): 1 grup", r)
        self.assertIn("Różne wersje (remiks, edit): 1 grup", r)
        self.assertIn("Bez wykonawcy: 1", r)
        self.assertIn("(dzwonki?): 1", r)


if __name__ == "__main__":
    unittest.main()
