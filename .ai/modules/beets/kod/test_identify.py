#!/usr/bin/env python3
"""Tests for .ai/modules/beets/kod/identify.py and essentia/shazam.py (HOM-127). Run: python3 .ai/modules/beets/kod/test_identify.py"""
import asyncio
import json
import os
import subprocess
import re
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "essentia"))

# The plugins import beets; tests run without it.
for name in ("beets", "beets.ui", "beets.plugins", "beets.util"):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules["beets"].ui = sys.modules["beets.ui"]
sys.modules["beets.plugins"].BeetsPlugin = object
sys.modules["beets.util"].MoveOperation = types.SimpleNamespace(MOVE=0)
sys.modules["beets.util"].displayable_path = lambda p: p

import identify as idn  # noqa: E402
import shazam  # noqa: E402


def seg(at, artist=None, title=None, key="1", error=None):
    if error:
        return {"at": at, "error": error}
    return {"at": at, "artist": artist, "title": title, "key": key} if title else {"at": at}


class Item(dict):
    """Stands in for a beets Item: fields and flexible attributes as keys and attributes."""
    __getattr__ = dict.get
    written = moved = stored = 0

    def try_write(self):
        self.written += 1

    def move(self, operation):
        self.moved += 1

    def store(self):
        self.stored += 1


class Lib:
    def __init__(self, items):
        self._items = items

    def items(self, query=None):
        return self._items


class Fit(unittest.TestCase):
    def test_full_is_artist_plus_title(self):
        self.assertEqual(idn.fit("ZERO Bania u Cygana", "ZeRO", "Bania U Cygana"), "full")
        self.assertEqual(idn.fit("PIERSI BALKANICA-2013", "Piersi", "Bałkanica"), "full")
        self.assertEqual(idn.fit("s david bowie lets dance", "David Bowie", "Let's Dance (Mixed)"), "full")
        self.assertEqual(idn.fit("big dance bando bando", "Big Dance", "Bando Bando"), "full")

    def test_title_alone(self):
        self.assertEqual(idn.fit("RYCZ MAŁA RYCZ", "Vox", "Rycz mała rycz"), "title")

    def test_part_and_none(self):
        self.assertEqual(idn.fit("Come on Riversyde Bootleg", "Someone", "Come On"), "part")
        self.assertEqual(idn.fit("big dance bando bando", "Other", "Go"), "")  # too short to mean anything
        self.assertEqual(idn.fit("ZERO Bania u Cygana", "Black & White Brothers", "Put Your Hands Up"), "")

    def test_search_text_and_wordless(self):
        self.assertEqual(idn.search_text("PIERSI BALKANICA-2013"), "PIERSI BALKANICA")
        self.assertEqual(idn.search_text("RANCZO Jola i Pietrek; Tabun dzikich koni (dłuższa wersja)"),
                         "RANCZO Jola i Pietrek Tabun dzikich koni")
        self.assertTrue(idn.wordless("19"))
        self.assertFalse(idn.wordless("smereka"))


class Offsets(unittest.TestCase):
    def test_track_mix_and_short(self):
        self.assertEqual(idn.offsets(200), [50.0, 100.0, 150.0])
        self.assertEqual(idn.offsets(30), [9.0])
        mix = idn.offsets(3510)
        self.assertEqual(mix[:2], [30.0, 90.0])
        self.assertEqual(len(mix), 58)
        self.assertLess(mix[-1] + idn.FRAGMENT, 3510)
        self.assertLessEqual(len(mix), shazam.MAX_OFFSETS)


class Decide(unittest.TestCase):
    def test_two_fragments_and_fitting_title(self):
        res = idn.decide("PIERSI BALKANICA-2013", {}, [seg(47, "Piersi", "Bałkanica"), seg(94, "Piersi", "Bałkanica"),
                                                     seg(141)])
        self.assertEqual((res["status"], res["artist"], res["title"], res["source"]),
                         ("found", "Piersi", "Bałkanica", "shazam"))
        self.assertIn("Shazam 2/3", res["note"])

    def test_one_fragment_alone_is_a_proposal(self):
        # Real case: the other two fragments of "ZERO Bania u Cygana" gave unrelated tracks.
        segs = [seg(45, "ZeRO", "Bania U Cygana", "1"), seg(90, "Black & White Brothers", "Put Your Hands Up", "2"),
                seg(135, "Sister Maso", "Erotic Holydays Packets", "3")]
        res = idn.decide("ZERO Bania u Cygana", {}, segs)
        self.assertEqual(res["status"], "proposal")
        self.assertNotIn("artist", res)

    def test_one_fragment_and_a_catalogue(self):
        segs = [seg(45, "ZeRO", "Bania U Cygana", "1"), seg(90, "Black & White Brothers", "Put Your Hands Up", "2")]
        res = idn.decide("ZERO Bania u Cygana", {"Deezer": [("Zero", "Bania u Cygana"), ("X", "Y")]}, segs)
        self.assertEqual((res["status"], res["artist"], res["title"], res["source"]),
                         ("found", "Zero", "Bania u Cygana", "shazam+deezer"))

    def test_two_catalogues_need_the_full_title(self):
        cats = {"Deezer": [("Zero", "Bania u Cygana")], "iTunes": [("ZERO", "Bania U Cygana")]}
        self.assertEqual(idn.decide("ZERO Bania u Cygana", cats, [seg(1), seg(2), seg(3)])["status"], "found")
        # The title alone does not say who plays it (covers): a proposal.
        cats = {"Deezer": [("Vox", "Rycz mała rycz")], "iTunes": [("Vox", "Rycz Mała Rycz")]}
        res = idn.decide("RYCZ MAŁA RYCZ", cats, [seg(1), seg(2), seg(3)])
        self.assertEqual(res["status"], "proposal")
        self.assertIn("Vox – Rycz mała rycz (Deezer, iTunes (sam tytuł))", res["note"])

    def test_sound_without_fitting_title_is_a_proposal(self):
        segs = [seg(60, "Kombi", "Black and White"), seg(120, "Kombi", "Black and White")]
        self.assertEqual(idn.decide("dla mnie luty dla Ciebie maj", {}, segs)["status"], "proposal")
        self.assertEqual(idn.decide("19", {}, segs)["status"], "found")  # nothing in the title to contradict

    def test_two_sure_results_are_a_proposal(self):
        segs = [seg(1, "A", "Song One", "1"), seg(2, "A", "Song One", "1"), seg(3, "B", "Song Two", "2"),
                seg(4, "B", "Song Two", "2")]
        res = idn.decide("19", {}, segs)
        self.assertEqual(res["status"], "proposal")
        self.assertIn("kilka pewnych", res["note"])

    def test_unknown_has_a_reason(self):
        res = idn.decide("smereka", {"Deezer": [("X", "Other")], "iTunes": []}, [seg(1), seg(2), seg(3)])
        self.assertEqual(res["status"], "unknown")
        self.assertIn("żadnego z 3 fragmentów", res["note"])

    def test_shazam_suffix_is_dropped(self):
        segs = [seg(1, "David Bowie", "Let's Dance (Mixed)"), seg(2, "David Bowie", "Let's Dance (Mixed)")]
        self.assertEqual(idn.decide("s david bowie lets dance", {}, segs)["title"], "Let's Dance")
        cats = {"Deezer": [("David Bowie", "Let's Dance (2018 Remaster)")]}
        self.assertEqual(idn.decide("s david bowie lets dance", cats, segs)["title"], "Let's Dance")


class Mix(unittest.TestCase):
    SEGS = [seg(30, "A", "One", "1"), seg(90, "A", "One", "1"), seg(150, "Noise", "Once", "9"), seg(210),
            seg(3630, "B", "Two (Mixed)", "2"), seg(3690, "B", "Two (Mixed)", "2")]

    def test_tracklist_needs_two_fragments(self):
        self.assertEqual(idn.tracklist(self.SEGS), [(30, "A", "One"), (3630, "B", "Two")])

    def test_decide_mix(self):
        res = idn.decide_mix("Firmowy Hot Mix vol 186", self.SEGS)
        self.assertEqual((res["status"], res["artist"], res["title"]),
                         ("found", "Firmowy Hot Mix", "Firmowy Hot Mix vol 186"))
        self.assertEqual(res["comments"], "Tracklista (Shazam):\n0:30 A – One\n1:00:30 B – Two")
        self.assertEqual(idn.decide_mix("Mix 7", [seg(30), seg(90, "A", "One")])["status"], "unknown")

    def test_mix_artist(self):
        self.assertEqual(idn.mix_artist("Firmowy Hot Mix vol 186"), "Firmowy Hot Mix")
        self.assertEqual(idn.mix_artist("Summer Set #3"), "Summer Set")
        self.assertEqual(idn.mix_artist("19"), "19")

    def test_comment_survives_the_zero_plugin(self):
        # config.yaml: zero removes every comment that matches its pattern.
        with open(os.path.join(HERE, "config", "config.yaml"), encoding="utf-8") as f:
            conf = f.read()
        pattern = re.search(r"^  comments: \['(.+)'\]$", conf, re.M).group(1)
        self.assertIsNone(re.search(pattern, idn.mix_comment([(30, "A", "One")])))
        self.assertIsNotNone(re.search(pattern, "Pobrano z www.example.pl"))
        self.assertIsNotNone(re.search(pattern, ""))

    def test_errors(self):
        self.assertTrue(idn.too_many_errors([seg(1, error="RateLimited"), seg(2), seg(3)], mix=False))
        self.assertFalse(idn.too_many_errors([seg(1), seg(2)], mix=False))
        mix = [seg(i, error="x") for i in range(2)] + [seg(i) for i in range(8)]
        self.assertFalse(idn.too_many_errors(mix, mix=True))
        self.assertTrue(idn.too_many_errors(mix + [seg(9, error="x")], mix=True))


class Step(unittest.TestCase):
    def setUp(self):
        self.saved = idn.listen, idn.search
        self.item = Item(id=7, artist="", title="PIERSI BALKANICA-2013", length=189.0, path="/music/x.mp3",
                         meta_checked=123)

    def tearDown(self):
        idn.listen, idn.search = self.saved

    def run_step(self, segments, catalogs=None, apply=True, items=None):
        idn.listen = lambda path, at: segments(at) if callable(segments) else segments
        idn.search = lambda title: catalogs or {}
        idn.step_identify(Lib(items or [self.item]), apply)

    def test_found_writes_and_moves(self):
        self.run_step([seg(47, "Piersi", "Bałkanica"), seg(94, "Piersi", "Bałkanica"), seg(141)])
        it = self.item
        self.assertEqual((it["artist"], it["title"], it["artists"], it["identify_source"]),
                         ("Piersi", "Bałkanica", ["Piersi"], "shazam"))
        self.assertNotIn("meta_checked", it)  # deleted: a stored 0 would read back as the truthy "0"
        self.assertTrue(it["identify_checked"])
        self.assertEqual((it.written, it.moved, it.stored), (1, 1, 1))

    def test_dry_run_changes_nothing(self):
        self.run_step([seg(47, "Piersi", "Bałkanica"), seg(94, "Piersi", "Bałkanica")], apply=False)
        self.assertEqual((self.item["artist"], self.item.stored), ("", 0))
        self.assertNotIn("identify_checked", self.item)

    def test_proposal_keeps_tags_and_stores_the_note(self):
        self.run_step([seg(47, "Piersi", "Bałkanica"), seg(94), seg(141)])
        it = self.item
        self.assertEqual((it["artist"], it["title"], it.written, it.moved, it.stored),
                         ("", "PIERSI BALKANICA-2013", 0, 0, 1))
        self.assertTrue(it["identify_note"].startswith("propozycje"))
        self.assertTrue(it["identify_checked"])

    def test_shazam_error_means_not_checked(self):
        self.run_step([seg(47, "Piersi", "Bałkanica"), seg(94, "Piersi", "Bałkanica"),
                       seg(141, error="RateLimited: 429")])
        self.assertEqual((self.item["artist"], self.item.stored), ("", 0))
        self.assertNotIn("identify_checked", self.item)

    def test_service_down_stops_the_run(self):
        def down(at):
            raise OSError("connection refused")
        other = Item(id=8, artist="", title="smereka", length=200.0, path="/music/y.mp3")
        self.run_step(down, items=[self.item, other])
        self.assertEqual((self.item.stored, other.stored), (0, 0))

    def test_checked_and_with_artist_are_skipped(self):
        done = Item(id=1, artist="", title="x", length=100.0, identify_checked=5)
        known = Item(id=2, artist="Boys", title="y", length=100.0)
        self.run_step(lambda at: self.fail("asked"), items=[done, known])

    def test_various_artists_counts_as_no_artist(self):
        self.assertTrue(all(idn.no_artist(a) for a in (None, "", "  ", "Various Artists", "VARIOUS")))
        self.assertFalse(idn.no_artist("Various Artists Band"))
        mix = Item(id=9, artist="Various Artists", title="Firmowy Hot Mix vol 187", length=3558.0,
                   path="/music/m.mp3")
        self.run_step(lambda at: [seg(a, "A", "One") if a < 100 else seg(a) for a in at], items=[mix])
        self.assertEqual(mix["artist"], "Firmowy Hot Mix")

    def test_mix_resumes_from_fragments_heard_before(self):
        mix = Item(id=9, artist="", title="Firmowy Hot Mix vol 186", length=3510.0, path="/music/m.mp3")
        other = Item(id=10, artist="", title="smereka", length=200.0, path="/music/y.mp3")
        at = idn.offsets(mix.length)
        asked = []

        def first(offs):  # Shazam answers 3 fragments, then the quota is spent
            asked.append(list(offs))
            return [seg(a, "A", "One") if i < 3 else seg(a, error="RateLimited: 429") for i, a in enumerate(offs)]
        self.run_step(first, items=[mix, other])
        self.assertEqual((len(asked), mix.stored, other.stored), (1, 1, 0))  # 429: `other` waits for next hour
        self.assertNotIn("identify_checked", mix)
        self.assertEqual([s["at"] for s in json.loads(mix["identify_partial"])], at[:3])

        asked.clear()
        self.run_step(lambda offs: asked.append(list(offs)) or [seg(a) for a in offs], items=[mix])
        self.assertEqual(asked, [at[3:]])  # only the missing fragments
        self.assertEqual((mix["artist"], mix["comments"]), ("Firmowy Hot Mix", "Tracklista (Shazam):\n0:30 A – One"))
        self.assertTrue(mix["identify_checked"])
        self.assertNotIn("identify_partial", mix)

    def test_partial_is_not_stored_in_a_dry_run_or_without_progress(self):
        mix = Item(id=9, artist="", title="Hot Mix 1", length=3510.0, path="/music/m.mp3")
        self.run_step(lambda offs: [seg(offs[0], "A", "One")] + [seg(a, error="RateLimited") for a in offs[1:]],
                      items=[mix], apply=False)
        self.assertEqual((mix.stored, "identify_partial" in mix), (0, False))
        self.run_step(lambda offs: [seg(a, error="RateLimited") for a in offs], items=[mix])
        self.assertEqual(mix.stored, 0)

    def test_bad_partial_counts_as_nothing_heard(self):
        self.assertEqual(idn.load_partial("not json"), {})
        self.assertEqual(idn.load_partial('[{"at": 30, "error": "x"}, {"at": 90}]'), {90.0: {"at": 90}})

    def test_unreadable_file_gets_a_note_once(self):
        def cut(path, at):  # what essentia/shazam.py fragment() raises when ffmpeg cannot decode the file
            raise subprocess.CalledProcessError(1, ["ffmpeg"], stderr=b"Invalid data found when processing input")

        async def never(audio):
            raise AssertionError("asked Shazam")

        def unreadable(at):
            return asyncio.run(shazam.run("/music/x.mp3", at, never, (Limited,), gap=0, rate_wait=0, cut=cut))
        for _ in range(2):
            self.run_step(unreadable)
        self.assertTrue(self.item["identify_checked"])
        self.assertEqual(self.item["identify_note"],
                         "nierozpoznany: nie da się odczytać pliku (ffmpeg: Invalid data found when processing input)")
        self.assertEqual((self.item["artist"], self.item.stored), ("", 1))  # checked once, then skipped

    def test_rate_limited_mix_waits_and_its_track_list_reaches_the_end(self):
        mix = Item(id=9, artist="", title="Hot Mix 1", length=3510.0, path="/music/m.mp3")
        other = Item(id=10, artist="", title="smereka", length=200.0, path="/music/y.mp3")
        at = idn.offsets(mix.length)
        asked = []

        def five_an_hour(offs):  # the quota: 5 answers, then 429 for the rest (as shazam.run returns them)
            asked.append(list(offs))
            return [seg(a, f"A{int(a) // 600}", "One", key=str(int(a) // 600)) if i < 5 else seg(a, error="RateLimited: 429")
                    for i, a in enumerate(offs)]
        self.run_step(five_an_hour, items=[mix, other])
        self.assertNotIn("identify_checked", mix)  # 53 of 58 missing is not "a quarter failed"
        self.assertEqual((len(asked), other.stored), (1, 0))  # 429 ends the run: `other` waits
        runs = 1
        while "identify_checked" not in mix:
            self.run_step(five_an_hour, items=[mix])
            runs += 1
        self.assertEqual(runs, -(-len(at) // 5))
        self.assertEqual(sum(len(a) for a in asked), sum(len(at) - 5 * n for n in range(runs)))
        self.assertTrue(mix["comments"].endswith("50:30 A5 – One"))  # the last ten minutes are in the list
        self.assertNotIn("identify_partial", mix)

    def test_a_failed_fragment_within_a_quarter_does_not_hold_a_mix(self):
        mix = Item(id=9, artist="", title="Hot Mix 1", length=3510.0, path="/music/m.mp3")
        self.run_step(lambda at: [seg(a, "A", "One") if i % 8 else seg(a, error="TimeoutError: ")
                                  for i, a in enumerate(at)], items=[mix])
        self.assertTrue(mix["identify_checked"])

    def test_lucene_escapes_quotes(self):
        self.assertEqual(idn.lucene('12" Mix \\ A'), '12\\" Mix \\\\ A')

    def test_mix_gets_the_tracklist_comment(self):
        mix = Item(id=9, artist="", title="Firmowy Hot Mix vol 186", length=3510.0, path="/music/m.mp3")
        self.run_step(lambda at: [seg(a, "A", "One") if a < 100 else seg(a) for a in at], items=[mix])
        self.assertEqual((mix["artist"], mix["title"], mix["identify_source"]),
                         ("Firmowy Hot Mix", "Firmowy Hot Mix vol 186", "shazam-mix"))
        self.assertEqual(mix["comments"], "Tracklista (Shazam):\n0:30 A – One")


class Limited(Exception):
    pass


class ShazamRun(unittest.TestCase):
    """essentia/shazam.py run(): gaps, one wait after a 429, the rest as errors."""

    def run_it(self, answers, offsets=(10, 20, 30)):
        calls = []

        async def recognize(audio):
            calls.append(audio)
            a = answers[len(calls) - 1]
            if isinstance(a, Exception):
                raise a
            return a

        out = asyncio.run(shazam.run("/music/x.mp3", list(offsets), recognize, (Limited,), gap=0, rate_wait=0,
                                     cut=lambda path, at: at))
        return out, calls

    def test_match_no_match_and_error(self):
        hit = {"track": {"title": "Bałkanica", "subtitle": "Piersi", "key": 92575810}}
        out, calls = self.run_it([hit, {"matches": []}, ValueError("bad audio")])
        self.assertEqual(out[0], {"at": 10, "artist": "Piersi", "title": "Bałkanica", "key": "92575810"})
        self.assertEqual(out[1], {"at": 20})
        self.assertEqual(out[2]["error"], "ValueError: bad audio")
        self.assertEqual(calls, [10, 20, 30])

    def test_one_wait_after_rate_limit_then_same_fragment_again(self):
        out, calls = self.run_it([Limited("429"), {"matches": []}, {"matches": []}, {"matches": []}])
        self.assertEqual(out, [{"at": 10}, {"at": 20}, {"at": 30}])
        self.assertEqual(calls, [10, 10, 20, 30])

    def test_second_rate_limit_stops_asking(self):
        out, calls = self.run_it([Limited("429"), Limited("429")])
        self.assertEqual(calls, [10, 10])
        self.assertTrue(all(s["error"].startswith("Limited") for s in out))
        self.assertEqual(len(out), 3)


if __name__ == "__main__":
    unittest.main()
