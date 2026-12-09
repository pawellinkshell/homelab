#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/discogsfill.py (HOM-118). Run: python3 .ai/modules/beets/kod/test_discogsfill.py"""
import os
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# The plugins import beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p

import discogsfill as dg  # noqa: E402


class Item(dict):
    """Stands in for a beets Item: get() reads fields and flexible attributes alike."""


SINGLE = {  # https://www.discogs.com/release/5448499 (shortened)
    "id": 5448499, "year": 2012, "artists": [{"name": "Lolita Jolie", "join": ""}],
    "styles": ["House", "Electro", "Hard Trance"], "genres": ["Electronic"],
    "labels": [{"name": "Catchy Tunes (2)"}], "images": [],
    "tracklist": [{"type_": "track", "title": "Non Non Non (Original Radio Edit)", "artists": []},
                  {"type_": "track", "title": "Non Non Non (Rob & Chris Remix)", "artists": []}],
}
COMP = {
    "id": 777, "year": 2013, "artists": [{"name": "Various", "join": ""}], "styles": ["Italo-Disco"],
    "genres": ["Electronic"], "labels": [{"name": "Not On Label"}, {"name": "Green Star"}],
    "images": [{"type": "secondary", "uri": "https://i.discogs.com/back.jpg"},
               {"type": "primary", "uri": "https://i.discogs.com/front.jpg"}],
    "tracklist": [{"type_": "heading", "title": "CD 1"},
                  {"type_": "index", "title": "Mix", "sub_tracks": [
                      {"type_": "track", "title": "Ania I Hania", "artists": [{"name": "Soleo (3)", "join": ""}]}]},
                  {"type_": "track", "title": "Lato", "artists": [{"name": "Respect*", "join": "&"},
                                                                  {"name": "Andre (2)", "join": ""}]}],
}
RESULTS = [
    {"id": 777, "title": "Various - Disco Polo Hity", "year": "2013", "cover_image": "https://x/spacer.gif"},
    {"id": 5448499, "title": "Lolita Jolie - Non Non Non", "year": "2012", "style": ["House"],
     "cover_image": "https://i.discogs.com/nonnon.jpg"},
    {"id": 9, "title": "Someone Else - Non Non Non", "year": "2010"},
]


class Names(unittest.TestCase):
    def test_clean_name(self):
        self.assertEqual(dg.clean_name("Andre (2)"), "Andre")
        self.assertEqual(dg.clean_name("Respect*"), "Respect")

    def test_credit_with_joins(self):
        self.assertEqual(dg.credit(COMP["tracklist"][2]["artists"]), "Respect & Andre")
        self.assertEqual(dg.credit([{"name": "A", "join": ","}, {"name": "B"}]), "A, B")

    def test_tracks_flatten_index_and_skip_headings(self):
        self.assertEqual([t["title"] for t in dg.tracks(COMP)], ["Ania I Hania", "Lato"])


class Match(unittest.TestCase):
    def test_same_artist_and_title_without_remix(self):
        t, exact = dg.match_track("Lolita Jolie", "Non Non Non", SINGLE)
        self.assertEqual(t["title"], "Non Non Non (Original Radio Edit)")
        self.assertFalse(exact)

    def test_exact_version(self):
        t, exact = dg.match_track("Lolita Jolie", "Non Non Non (Rob & Chris Remix)", SINGLE)
        self.assertTrue(exact)

    def test_other_title_does_not_match(self):
        self.assertIsNone(dg.match_track("Lolita Jolie", "Oui Oui Oui", SINGLE))

    def test_other_artist_does_not_match(self):
        self.assertIsNone(dg.match_track("Boys", "Non Non Non", SINGLE))

    def test_compilation_uses_track_artist(self):
        self.assertTrue(dg.match_track("Soleo", "Ania i Hania", COMP))
        self.assertIsNone(dg.match_track("Boys", "Lato", COMP))


class Pick(unittest.TestCase):
    def details(self, rid):
        self.fetched.append(rid)
        return {5448499: SINGLE, 777: COMP, 9: {"id": 9, "tracklist": []}}[rid]

    def setUp(self):
        self.fetched = []

    def test_candidates_same_artist_or_various_oldest_first(self):
        self.assertEqual([r["id"] for r in dg.candidates("Lolita Jolie", RESULTS)], [5448499, 777])

    def test_pick_verified_release(self):
        f = dg.pick("Lolita Jolie", "Non Non Non (Rob & Chris Remix)", RESULTS, self.details)
        self.assertEqual(f, {"release": 5448499, "styles": ["House", "Electro", "Hard Trance"],
                             "genres": ["Electronic"], "label": "Catchy Tunes", "year": 2012,
                             "cover": "https://i.discogs.com/nonnon.jpg"})

    def test_year_only_for_the_same_version(self):
        self.assertEqual(dg.pick("Lolita Jolie", "Non Non Non", RESULTS, self.details)["year"], 0)

    def test_compilation_primary_image_and_real_label(self):
        f = dg.pick("Respect", "Lato", RESULTS, self.details)
        self.assertEqual((f["release"], f["label"], f["cover"]), (777, "Green Star", "https://i.discogs.com/front.jpg"))

    def test_nothing_agrees(self):
        self.assertIsNone(dg.pick("Boys", "Jesteś szalona", RESULTS, self.details))
        self.assertEqual(self.fetched, [777])  # other artists' releases are not fetched

    def test_bootlegs_are_skipped(self):
        boot = [{"id": 5, "title": "Lolita Jolie - Bootleg", "year": "2011", "format": ["CDr", "Unofficial Release"]}]
        self.assertEqual(dg.pick("Lolita Jolie", "Non Non Non", boot + RESULTS, self.details)["release"], 5448499)
        self.assertNotIn(5, self.fetched)
        bad = {**SINGLE, "formats": [{"name": "CD", "descriptions": ["Unofficial Release"]}]}
        self.assertIsNone(dg.pick("Lolita Jolie", "Non Non Non", RESULTS[1:2], lambda rid: bad))

    def test_not_on_label_variants(self):
        rel = {**SINGLE, "labels": [{"name": "Not On Label (Coma (11) Self-released)"}]}
        self.assertEqual(dg.found(rel, {}, True)["label"], "")

    def test_max_details(self):
        self.assertIsNone(dg.pick("Lolita Jolie", "Lato", RESULTS, self.details, max_details=1))
        self.assertEqual(self.fetched, [5448499])


FOUND = {"release": 1, "styles": ["Italo-Disco", "Euro House"], "genres": ["Electronic"], "label": "ZYX",
         "year": 1987, "cover": "https://i.discogs.com/a.jpg"}


class Changes(unittest.TestCase):
    def test_single_without_anything(self):
        it = Item(album_id=None, genres=[], label="", year=0, cover_source=None)
        self.assertEqual(dg.changes(it, FOUND), {
            "discogs_release": 1, "discogs_style": "Italo-Disco; Euro House", "style": "Italo-Disco; Euro House",
            "genres": ["Dance", "House"], "genre_guess": False, "genre_source": "discogs", "label": "ZYX",
            "year": 1987, "cover": "https://i.discogs.com/a.jpg"})

    def test_keeps_real_genres_label_and_earlier_year(self):
        it = Item(album_id=None, genres=["Pop"], label="Sony", year=1985, cover_source="itunes")
        self.assertEqual(set(dg.changes(it, FOUND)), {"discogs_release", "discogs_style", "style"})

    def test_replaces_guessed_genre_and_later_year(self):
        it = Item(album_id=None, genres=["Pop"], genre_guess=True, year=2017, cover_source="artist")
        new = dg.changes(it, FOUND)
        self.assertEqual((new["genres"], new["year"], new["cover"]), (["Dance", "House"], 1987, FOUND["cover"]))

    def test_album_track_gets_no_year_or_cover(self):
        it = Item(album_id=5, genres=[], year=0)
        self.assertFalse({"year", "cover"} & set(dg.changes(it, FOUND)))

    def test_nothing_new(self):
        it = Item(album_id=5, genres=["House"], label="ZYX", discogs_release=1, discogs_style="Italo-Disco; Euro House",
                  style="Italo-Disco; Euro House")
        self.assertEqual(dg.changes(it, FOUND), {})


class Token(unittest.TestCase):
    def test_reads_file_next_to_config(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("PyYAML missing (beets has it)")
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(dg.token(d), "")
            with open(os.path.join(d, "discogs.yaml"), "w") as f:
                f.write("discogs:\n  user_token: abc\n")
            self.assertEqual(dg.token(d), "abc")


class Track(Item):
    """An Item with the methods step_discogs() calls."""
    __getattr__ = dict.get
    written = stored = 0

    def try_write(self):
        self.written += 1

    def store(self):
        self.stored += 1


class Lib:
    def __init__(self, items):
        self._items = items

    def items(self, query=None):
        return self._items


class Step(unittest.TestCase):
    """step_discogs(): what is written, when the track counts as checked."""

    def setUp(self):
        self.saved = dg.token, dg.lookup, dg.ex.embed, dg.ex.has_art
        self.embedded = []
        dg.token = lambda: "t"
        dg.lookup = lambda tok, artist, title: dict(FOUND)
        dg.ex.embed = lambda log, it, url: self.embedded.append(url)
        dg.ex.has_art = lambda it: False
        self.it = Track(id=1, artist="Savage", title="Only You", album_id=None, genres=[], label="", year=0)

    def tearDown(self):
        dg.token, dg.lookup, dg.ex.embed, dg.ex.has_art = self.saved

    def test_apply_writes_tags_and_cover(self):
        dg.step_discogs(Lib([self.it]), True, None)
        it = self.it
        self.assertEqual((it["label"], it["year"], it["style"], it["cover_source"]),
                         ("ZYX", 1987, "Italo-Disco; Euro House", "discogs"))
        self.assertEqual(self.embedded, [FOUND["cover"]])
        self.assertTrue(it["discogs_checked"])
        self.assertEqual((it.written, it.stored), (1, 1))

    def test_dry_run_writes_nothing(self):
        dg.step_discogs(Lib([self.it]), False, None)
        self.assertEqual((self.it.written, self.it.stored, self.embedded), (0, 0, []))
        self.assertNotIn("discogs_checked", self.it)

    def test_no_release_is_marked_checked(self):
        dg.lookup = lambda tok, artist, title: None
        dg.step_discogs(Lib([self.it]), True, None)
        self.assertTrue(self.it["discogs_checked"])
        self.assertEqual((self.it.written, self.it.stored), (0, 1))

    def test_network_error_is_not_marked(self):
        def down(tok, artist, title):
            raise OSError("timed out")
        dg.lookup = down
        dg.step_discogs(Lib([self.it]), True, None)
        self.assertNotIn("discogs_checked", self.it)
        self.assertEqual(self.it.stored, 0)

    def test_a_bug_is_not_swallowed(self):
        def bug(tok, artist, title):
            raise AttributeError("bug")
        dg.lookup = bug
        with self.assertRaises(AttributeError):
            dg.step_discogs(Lib([self.it]), True, None)

    def test_failed_cover_is_tried_again_then_given_up(self):
        def broken(log, it, url):
            raise OSError("503")
        dg.ex.embed = broken
        for run in range(1, dg.COVER_TRIES + 1):
            dg.step_discogs(Lib([self.it]), True, None)
            self.assertEqual(self.it["discogs_cover_fails"], run)
            self.assertEqual(bool(self.it.get("discogs_checked")), run == dg.COVER_TRIES)
        self.assertEqual(self.it["label"], "ZYX")  # the tags were written all the same
        self.assertIsNone(self.it.get("cover_source"))

    def test_cover_fails_read_back_as_text(self):
        # An untyped flexible field comes back from library.db as a string in the next `beet` process.
        def broken(log, it, url):
            raise OSError("503")
        dg.ex.embed = broken
        self.it["discogs_cover_fails"] = "1"
        dg.step_discogs(Lib([self.it]), True, None)
        self.assertEqual(self.it["discogs_cover_fails"], 2)


if __name__ == "__main__":
    unittest.main()
