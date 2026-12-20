#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/analysis.py (HOM-117). Run: python3 .ai/modules/beets/kod/test_analysis.py"""
import os
import sys
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# analysis and enrich import beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p

import analysis as an  # noqa: E402


class Item(dict):
    """Stands in for a beets Item: get() reads fields and flexible attributes alike."""


class Moods(unittest.TestCase):
    def test_thresholds(self):
        probs = {"mood_party": 0.995, "mood_happy": 0.69, "mood_relaxed": 0.1, "mood_sad": None,
                 "mood_aggressive": 0.6, "danceability": 0.9995, "voice": 0.9}
        self.assertEqual(an.mood_words(probs), ["Impreza", "Agresywne", "Taneczne"])

    def test_instrumental(self):
        self.assertEqual(an.mood_words({"voice": 0.05}), ["Instrumentalne"])
        self.assertEqual(an.mood_words({"voice": None}), [])


class Styles(unittest.TestCase):
    RAW = [["Electronic---Electro House", 0.41], ["Electronic---House", 0.25], ["Pop---Europop", 0.12]]

    def test_roundtrip(self):
        enc = an.encode_styles(self.RAW)
        self.assertEqual(enc, "Electronic---Electro House=0.410; Electronic---House=0.250; Pop---Europop=0.120")
        self.assertEqual(an.decode_styles(enc), [tuple(s) for s in self.RAW])
        self.assertEqual(an.decode_styles(None), [])

    def test_pick(self):
        self.assertEqual(an.pick_styles(self.RAW), ["Electronic---Electro House", "Electronic---House"])
        # the best style counts from a lower threshold, the rest do not
        self.assertEqual(an.pick_styles([("Rock---Punk", 0.15), ("Rock---Grunge", 0.14)]), ["Rock---Punk"])
        self.assertEqual(an.pick_styles([("Rock---Punk", 0.05)]), [])

    def test_names_and_genres(self):
        labels = ["Electronic---Italo-Disco", "Electronic---Euro-Disco", "Pop---Italo-Disco"]
        self.assertEqual(an.style_names(labels), ["Italo-Disco", "Euro-Disco"])
        self.assertEqual(an.genres_from_styles(["Electronic---Italo-Disco"]), ["Dance"])
        # a style the short list does not know falls back to its parent genre
        self.assertEqual(an.genres_from_styles(["Electronic---Ambient", "Hip Hop---Boom Bap"]),
                         ["Electronic", "Hip-Hop"])


class Derive(unittest.TestCase):
    def item(self, **kw):
        d = {"mood_party": 0.995, "danceability": 0.9995, "voice": 0.9,
             "styles_raw": "Electronic---Electro House=0.410; Electronic---House=0.250", "genres": ["House"]}
        d.update(kw)
        return Item(d)

    def test_tags(self):
        self.assertEqual(an.derive(self.item()), {"mood": "Impreza; Taneczne", "style": "Electro House; House"})

    def test_unchanged(self):
        self.assertEqual(an.derive(self.item(mood="Impreza; Taneczne", style="Electro House; House")), {})

    def test_fills_missing_genre_only(self):
        new = an.derive(self.item(genres=[]))
        self.assertEqual(new["genres"], ["House"])  # Electro House and House both map to House
        self.assertEqual(new["genre_source"], "essentia")
        self.assertNotIn("genres", an.derive(self.item(genres=["Pop"])))

    def test_discogs_style_wins(self):
        # HOM-118: discogsfill.py found the release; the sound-based guess must not overwrite its styles.
        new = an.derive(self.item(discogs_style="Italo-Disco", style="Italo-Disco"))
        self.assertNotIn("style", new)
        self.assertEqual(an.derive(self.item(discogs_style="Italo-Disco"))["style"], "Italo-Disco")


class Playlists(unittest.TestCase):
    def test_minimum_and_rules(self):
        now = time.time()
        items = [Item(bpm=128, mood="Impreza; Taneczne", lyrics="x", added=now) for _ in range(10)]
        items += [Item(bpm=118, mood="Spokojne") for _ in range(9)]
        files = an.nsp_files(items)
        self.assertIn("Tempo - Klubowe.nsp", files)
        self.assertNotIn("Tempo - Rozgrzewka.nsp", files)  # 9 tracks
        self.assertIn("Nastrój - Impreza.nsp", files)
        self.assertNotIn("Nastrój - Spokojne.nsp", files)
        self.assertEqual(files["Nastrój - Taneczne.nsp"]["all"], [{"contains": {"mood": "Taneczne"}}])
        self.assertEqual(files["Z tekstem.nsp"]["all"], [{"contains": {"lyrics": "line"}}])
        self.assertIn("any", files["Dawno niesłuchane.nsp"])
        self.assertEqual(files["Ostatnio dodane.nsp"]["order"], "desc")

    def test_tempo_bounds(self):
        items = [Item(bpm=b) for b in (114, 115, 124, 125, 135, 136, 139, 140)]
        self.assertEqual(an.count("Tempo - Rozgrzewka.nsp", items), 2)
        self.assertEqual(an.count("Tempo - Klubowe.nsp", items), 2)
        self.assertEqual(an.count("Tempo - Szybkie.nsp", items), 1)


class Quality(unittest.TestCase):
    def test_lists(self):
        items = [
            Item(artist="A", format="MP3", bitrate=96000, cutoff=15000),     # low bitrate
            Item(artist="B", format="MP3", bitrate=125000, cutoff=16000),    # VBR around 128: fine
            Item(artist="C", format="MP3", bitrate=320000, cutoff=16100),    # made from 128 kbps
            Item(artist="D", format="MP3", bitrate=320000, cutoff=20300),    # fine
            Item(artist="E", format="MP3", bitrate=320000),                  # not analysed yet
            Item(artist="", format="FLAC", bitrate=900000, cutoff=12000),    # lossless: only no artist
        ]
        q = an.quality(items)
        self.assertEqual([i["artist"] for i in q["niski bitrate (< 128 kbps)"]], ["A"])
        self.assertEqual([i["artist"] for i in q["podbite z niższego bitrate'u"]], ["C"])
        self.assertEqual([i["format"] for i in q["bez wykonawcy"]], ["FLAC"])


class Cutoff(unittest.TestCase):
    """step_cutoff(): the summary counts the tracks really measured, also when the service goes down."""

    class Track(Item):
        __getattr__ = dict.get
        stored = 0

        def store(self):
            self.stored += 1

    def test_count_after_break(self):
        import contextlib
        import io
        items = [self.Track(format="MP3", path=f"/music/{n}.mp3", length=100.0) for n in range(3)]
        answers = [{"cutoff": 16000}, OSError("connection refused")]

        def ask(path, length, endpoint="analyze"):
            a = answers.pop(0)
            if isinstance(a, Exception):
                raise a
            return a

        saved, an.ask = an.ask, ask
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                an.step_cutoff(types.SimpleNamespace(items=lambda: items), True)
        finally:
            an.ask = saved
        self.assertIn("cutoff: checked=1/3 apply=True", err.getvalue())
        self.assertEqual([i.get("cutoff") for i in items], [16000, None, None])
        self.assertEqual([i.stored for i in items], [1, 0, 0])


class MediaFields(unittest.TestCase):
    """HOM-1850: mediafile 0.18 has `mood` built in and refuses a second one."""

    def load(self, builtin):
        fields, item = set(builtin), types.SimpleNamespace(_media_fields=set())

        class Plugin(an.Analysis):
            def add_media_field(self, name, _descriptor):
                if name in fields:
                    raise ValueError(f'property "{name}" already exists on MediaFile')
                fields.add(name)
                item._media_fields.add(name)

        mediafile = mock.MagicMock()
        mods = {"mediafile": mediafile, "beets.dbcore": mock.MagicMock(),
                "beets.library": types.SimpleNamespace(Item=item)}
        with mock.patch.dict(sys.modules, mods):
            Plugin()
        return item._media_fields

    def test_mood_synced_with_and_without_the_builtin_field(self):
        self.assertEqual(self.load([]), {"mood", "style"})
        self.assertEqual(self.load(["mood"]), {"mood", "style"})


if __name__ == "__main__":
    unittest.main()
