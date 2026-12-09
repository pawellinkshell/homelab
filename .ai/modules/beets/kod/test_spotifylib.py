#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/spotifylib.py (HOM-184). Run: python3 .ai/modules/beets/kod/test_spotifylib.py

Fixtures are synthetic, in the documented shape of the Spotify "Account data" export
(YourLibrary.json, Playlist1.json); check the real file's shape when the owner's export arrives.
"""
import json
import os
import sys
import tempfile
import types
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# The plugins import beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p if isinstance(p, str) else p.decode("utf-8", "replace")

import spotifylib as sp  # noqa: E402

LIBRARY = {
    "tracks": [
        {"artist": "Daft Punk", "album": "Discovery", "track": "One More Time", "uri": "spotify:track:1"},
        {"artist": "Tiësto", "album": "Kaleidoscope", "track": "Escape Me - Remastered 2011", "uri": "spotify:track:2"},
        {"artist": "Kult", "album": "Spokojnie", "track": "Arahja", "uri": "spotify:track:3"},
        {"artist": "Nobody", "album": "Nothing", "track": "Lost Song", "uri": "spotify:track:4"},
    ],
    "albums": [
        {"artist": "Daft Punk", "album": "Discovery", "uri": "spotify:album:a"},
        {"artist": "Massive Attack", "album": "Mezzanine", "uri": "spotify:album:b"},
    ],
    "shows": [], "episodes": [], "bannedTracks": [], "artists": [],
}
PLAYLISTS = {"playlists": [
    {"name": "Impreza", "lastModifiedDate": "2026-01-01", "items": [
        {"track": {"trackName": "One More Time", "artistName": "Daft Punk", "albumName": "Discovery",
                   "trackUri": "spotify:track:1"}, "episode": None, "localTrack": None},
        {"track": {"trackName": "Levels - Radio Edit", "artistName": "Avicii", "albumName": "Levels",
                   "trackUri": "spotify:track:5"}},
        {"track": None, "episode": {"episodeName": "Podcast"}},
        {"track": {"trackName": "Lost Song", "artistName": "Nobody", "albumName": "Nothing",
                   "trackUri": "spotify:track:4"}},
    ]},
    {"name": "Spokój/noc", "items": [
        {"track": {"trackName": "Teardrop", "artistName": "Massive Attack", "albumName": "Mezzanine",
                   "trackUri": "spotify:track:6"}},
    ]},
    {"name": "Impreza", "items": []},
]}


ROOT = "/music"  # Run tests point it at a temporary folder


def item(path, artist, title, album="", **kw):
    d = dict(path=(ROOT + path[len("/music"):]).encode(), artist=artist, title=title, album=album, albumartist=kw.pop("albumartist", artist),
             data_source="", format="MP3", bitrate=320000, isrc="", spotify_track_id="")
    d.update(kw)
    return types.SimpleNamespace(get=lambda k, default=None, d=d: d.get(k, default), **d)


def lib():
    return [
        item("/music/Daft Punk/Discovery/01 One More Time.mp3", "Daft Punk", "One More Time", "Discovery"),
        item("/music/Daft Punk/Discovery/01 One More Time.flac", "Daft Punk", "One More Time", "Discovery",
             data_source="Spotify", format="FLAC", bitrate=900000),
        item("/music/Tiësto/Single/Escape Me.mp3", "Tiësto feat. C.C. Sheffield", "Escape Me"),
        item("/music/Kult/Single/Arahja (Live).mp3", "Kult", "Arahja (Live)"),
        item("/music/Avicii/Single/Levels.mp3", "Avicii", "Levels"),
        item("/music/Massive Attack/Mezzanine/03 Teardrop.flac", "Massive Attack", "Teardrop", "Mezzanine"),
    ]


class Matching(unittest.TestCase):
    def setUp(self):
        self.idx = sp.Index(lib())

    def m(self, artist, title, uri="", isrc=""):
        it, how = self.idx.match(sp._track(artist, title, "", uri, isrc))
        return (os.path.basename(it.path.decode()) if it else None), how

    def test_exact_prefers_spotify_flac(self):
        self.assertEqual(self.m("Daft Punk", "One More Time"), ("01 One More Time.flac", "exact"))

    def test_case_accents_punctuation(self):
        self.assertEqual(self.m("daft punk", "One more time!")[1], "exact")
        self.assertEqual(self.m("Tiesto", "Escape Me"), ("Escape Me.mp3", "exact"))

    def test_remaster_suffix_dropped_and_feat_artist(self):
        self.assertEqual(self.m("Tiësto", "Escape Me - Remastered 2011"), ("Escape Me.mp3", "exact"))
        self.assertEqual(self.m("C.C. Sheffield", "Escape Me")[0], "Escape Me.mp3")

    def test_feat_in_spotify_title(self):
        self.assertEqual(self.m("Tiësto", "Escape Me (feat. C.C. Sheffield)")[0], "Escape Me.mp3")

    def test_plain_title_matches_library_version_loosely(self):
        self.assertEqual(self.m("Kult", "Arahja"), ("Arahja (Live).mp3", "loose"))

    def test_spotify_version_does_not_match_original(self):
        self.assertEqual(self.m("Avicii", "Levels - Radio Edit"), (None, ""))
        self.assertEqual(self.m("Avicii", "Levels - Remastered"), ("Levels.mp3", "exact"))

    def test_other_artist_no_match(self):
        self.assertEqual(self.m("Someone Else", "Levels"), (None, ""))

    def test_uri_and_isrc(self):
        items = lib() + [item("/music/X/Single/Different Name.flac", "X", "Different Name",
                              spotify_track_id="abc", isrc="plx001")]
        idx = sp.Index(items)
        it, how = idx.match(sp._track("Y", "Whatever", "", "spotify:track:abc"))
        self.assertEqual((it.title, how), ("Different Name", "uri"))
        it, how = idx.match(sp._track("Y", "Whatever", "", "", "PLX001"))
        self.assertEqual((it.title, how), ("Different Name", "uri"))

    def test_album_presence(self):
        self.assertTrue(self.idx.has_album({"artist": "Daft Punk", "album": "Discovery"}))
        self.assertFalse(self.idx.has_album({"artist": "Daft Punk", "album": "Homework"}))


class Export(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src = os.path.join(self.tmp.name, "spotify")
        os.makedirs(self.src)

    def tearDown(self):
        self.tmp.cleanup()

    def test_zip(self):
        with zipfile.ZipFile(os.path.join(self.src, "my_spotify_data.zip"), "w") as z:
            z.writestr("Spotify Account Data/YourLibrary.json", json.dumps(LIBRARY))
            z.writestr("Spotify Account Data/Playlist1.json", json.dumps(PLAYLISTS))
            z.writestr("Spotify Account Data/Userdata.json", "{}")
        e = sp.read_export(self.src)
        self.assertEqual((len(e["tracks"]), len(e["albums"])), (4, 2))
        self.assertEqual([n for n, _ in e["playlists"]], ["Impreza", "Spokój/noc", "Impreza"])
        self.assertEqual(len(e["playlists"][0][1]), 3)  # the podcast episode is skipped

    def test_loose_json_and_playlist_order(self):
        for n, data in (("YourLibrary.json", LIBRARY), ("Playlist2.json", {"playlists": [{"name": "B", "items": []}]}),
                        ("Playlist10.json", {"playlists": [{"name": "C", "items": []}]}),
                        ("Playlist1.json", {"playlists": [{"name": "A", "items": []}]})):
            with open(os.path.join(self.src, n), "w") as f:
                json.dump(data, f)
        self.assertEqual([n for n, _ in sp.read_export(self.src)["playlists"]], ["A", "B", "C"])


class Run(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.src, self.pdir = os.path.join(t, "spotify"), os.path.join(t, "music", "Playlists")
        self.report, self.stats = os.path.join(t, "music", "braki.md"), os.path.join(t, "spotify.json")
        os.makedirs(self.src)
        for n, data in (("YourLibrary.json", LIBRARY), ("Playlist1.json", PLAYLISTS)):
            with open(os.path.join(self.src, n), "w") as f:
                json.dump(data, f)
        self.log = []
        global ROOT
        ROOT = os.path.join(t, "music")

    def tearDown(self):
        global ROOT
        ROOT = "/music"
        self.tmp.cleanup()

    def run_it(self, items, apply=True):
        self.log.clear()
        return sp.run(items, apply, src=self.src, pdir=self.pdir, report_path=self.report,
                      stats_path=self.stats, log=self.log.append)

    def read(self, name):
        with open(os.path.join(self.pdir, name), encoding="utf-8") as f:
            return f.read().splitlines()

    def test_playlists_report_and_rerun(self):
        p = self.run_it(lib())
        self.assertEqual(sorted(os.listdir(self.pdir)), [
            "Spotify - Impreza (2).m3u8", "Spotify - Impreza.m3u8", "Spotify - Polubione.m3u8",
            "Spotify - Spokój_noc.m3u8"])
        self.assertEqual(self.read("Spotify - Polubione.m3u8"), [
            "#EXTM3U", "../Daft Punk/Discovery/01 One More Time.flac", "../Tiësto/Single/Escape Me.mp3",
            "../Kult/Single/Arahja (Live).mp3"])
        self.assertEqual(self.read("Spotify - Impreza.m3u8"), ["#EXTM3U", "../Daft Punk/Discovery/01 One More Time.flac"])
        self.assertEqual(self.read("Spotify - Impreza (2).m3u8"), ["#EXTM3U"])
        s = p["stats"]
        self.assertEqual((s["tracks"], s["present"], s["missing"], s["loose"]), (6, 4, 2, 1))
        self.assertEqual((s["albums"], s["albums_present"], s["playlists"]), (2, 2, 4))
        with open(self.report, encoding="utf-8") as f:
            md = f.read()
        self.assertIn("### Nobody – Nothing", md)
        self.assertIn("https://bandcamp.com/search?q=Avicii+Levels", md)
        self.assertIn("- Levels - Radio Edit", md)
        self.assertNotIn("Teardrop", md.split("## Brakuje")[1])
        with open(self.stats) as f:
            self.assertEqual(json.load(f)["missing"], 2)

        # Rerun: nothing changes on disk.
        mtimes = {n: os.stat(os.path.join(self.pdir, n)).st_mtime_ns for n in os.listdir(self.pdir)}
        self.run_it(lib())
        self.assertTrue(all(line.startswith("bez zmian") for line in self.log if not line.startswith("#")))
        self.assertEqual(mtimes, {n: os.stat(os.path.join(self.pdir, n)).st_mtime_ns for n in os.listdir(self.pdir)})

        # A bought track arrives: the playlist fills, the list shrinks, no new playlist files.
        p = self.run_it(lib() + [item("/music/Nobody/Nothing/01 Lost Song.flac", "Nobody", "Lost Song", "Nothing")])
        self.assertEqual(len(os.listdir(self.pdir)), 4)
        self.assertIn("../Nobody/Nothing/01 Lost Song.flac", self.read("Spotify - Impreza.m3u8"))
        self.assertEqual(p["stats"]["missing"], 1)

    def test_missing_saved_album_listed(self):
        items = [i for i in lib() if "Massive" not in i.artist]
        p = self.run_it(items, apply=False)
        self.assertIn("### Massive Attack – Mezzanine (zapisany album)", p["report"])
        self.assertFalse(os.path.exists(self.pdir))  # dry run writes nothing

    def test_old_playlist_kept(self):
        os.makedirs(self.pdir)
        with open(os.path.join(self.pdir, "Spotify - Stara.m3u8"), "w") as f:
            f.write("#EXTM3U\n")
        self.run_it(lib())
        self.assertTrue(os.path.exists(os.path.join(self.pdir, "Spotify - Stara.m3u8")))
        self.assertIn("# nie ma jej w eksporcie, zostaje: Spotify - Stara.m3u8", self.log)

    def test_no_export(self):
        self.assertIsNone(sp.run([], True, src=os.path.join(self.tmp.name, "nope"), log=self.log.append))


if __name__ == "__main__":
    unittest.main()
