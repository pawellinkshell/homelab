"""beets plugin `analysis` (HOM-117): mood and Discogs style from the sound, smart playlists.

Steps (beet analysis [--apply] [step ...], default: all in this order):
  essentia   tracks without `essentia_checked` are sent to the essentia service of the same Docker stack
             (essentia/analyze.py: Discogs-EffNet models). Raw probabilities are stored as flexible
             attributes (mood_party, mood_happy, mood_sad, mood_relaxed, mood_aggressive, danceability, voice,
             styles_raw), so the thresholds below can change without analysing again. From them, for every
             track: `mood` (MOOD/TMOO tag, Polish words, e.g. "Impreza; Taneczne") and `style` (STYLE tag,
             Discogs styles, e.g. "Electro House; Italo-Disco", unless discogsfill.py found the release; Navidrome reads it as extra genres, see
             navidrome.toml of the navidrome stack). Tracks without any genre get one from the styles (GENRES short
             list in enrich.py, genre_guess = True, genre_source = essentia).
  playlists  Navidrome smart playlists (.nsp in /music/Playlists): tempo, mood, with lyrics, recently added,
             not played for long. A playlist needs at least 10 tracks; Navidrome evaluates the rules itself.
  cutoff     (only on request) measure the encoder low-pass of every lossy track again (essentia /cutoff).
  report     (only on request, read-only) quality list in Markdown: lossy files under 128 kbps, MP3 files of
             192 kbps or more whose sound stops below 17 kHz (`cutoff` from essentia: made from a 128 kbps
             file), tracks without artist.

Default is a dry run; --apply stores and writes tags. Each track is analysed once.
"""
import collections
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:  # under beets the plugin directory is the beetsplug package
    from beetsplug import enrich as en
except ImportError:  # tests
    import enrich as en

from beets import ui
from beets.plugins import BeetsPlugin
from beets.util import displayable_path

SERVICE = os.environ.get("ESSENTIA_URL", "http://essentia:8000")
MOODS = [  # (probability field, threshold, mood word)
    # Calibrated on the whole collection (2026-11-11, 1198 tracks). It is mostly club music, so party and
    # danceability are near 1 for most tracks: at 0.6/0.8 "Impreza" and "Taneczne" had 82% of the collection.
    # These thresholds keep each word to roughly 10-20% of it.
    ("mood_party", 0.99, "Impreza"),
    ("mood_happy", 0.7, "Wesołe"),
    ("mood_relaxed", 0.6, "Spokojne"),
    ("mood_sad", 0.35, "Smutne"),
    ("mood_aggressive", 0.6, "Agresywne"),
    ("danceability", 0.999, "Taneczne"),
]
INSTRUMENTAL = 0.2  # voice probability below this -> "Instrumentalne"
STYLE_MIN, STYLE_TOP, STYLE_MAX = 0.2, 0.1, 3  # style probability; the best one counts from STYLE_TOP
RAW_FIELDS = [f for f, _, _ in MOODS] + ["voice"]


# ---------------------------------------------------------------- pure helpers (tested)

def mood_words(probs):
    """Probabilities {field: 0..1} -> mood words in MOODS order (+ "Instrumentalne")."""
    out = [word for field, limit, word in MOODS if probs.get(field) is not None and probs[field] >= limit]
    if probs.get("voice") is not None and probs["voice"] < INSTRUMENTAL:
        out.append("Instrumentalne")
    return out


def encode_styles(styles):
    """[["Electronic---House", 0.61], ...] -> "Electronic---House=0.61; ..." (flexible attributes are text)."""
    return "; ".join(f"{label}={p:.3f}" for label, p in styles)


def decode_styles(raw):
    out = []
    for part in (raw or "").split("; "):
        label, _, p = part.rpartition("=")
        if label:
            out.append((label, float(p)))
    return out


def pick_styles(styles):
    """Discogs labels with probabilities -> chosen labels: the best one from STYLE_TOP, more from STYLE_MIN."""
    styles = sorted(styles, key=lambda s: -s[1])
    out = [label for i, (label, p) in enumerate(styles) if p >= (STYLE_TOP if i == 0 else STYLE_MIN)]
    return out[:STYLE_MAX]


def style_names(labels):
    """"Electronic---Italo-Disco" -> "Italo-Disco" (the Discogs style without its parent genre), de-duplicated."""
    out = []
    for label in labels:
        name = label.split("---")[-1]
        if name not in out:
            out.append(name)
    return out


def genres_from_styles(labels):
    """Discogs labels -> short-list genres (enrich.GENRES): the style first, then its parent genre."""
    out = []
    for label in labels:
        parent, _, style = label.partition("---")
        for g in en.canon_genres([style]) or en.canon_genres([parent]):
            if g not in out:
                out.append(g)
    return out[:2]


def derive(it):
    """New values {field: value} for a track with stored probabilities; {} when nothing changes."""
    probs = {f: it.get(f) for f in RAW_FIELDS}
    labels = pick_styles(decode_styles(it.get("styles_raw")))
    # Styles from the Discogs release (discogsfill.py, HOM-118) win over the guess from the sound.
    style = it.get("discogs_style") or "; ".join(style_names(labels))
    new = {"mood": "; ".join(mood_words(probs)), "style": style}
    if not list(it.get("genres") or []) and labels:
        genres = genres_from_styles(labels)
        if genres:
            new.update(genres=genres, genre_guess=True, genre_source="essentia")
    return {k: v for k, v in new.items() if (it.get(k) or "") != v}


PLAYLISTS = [  # (file name, name, rules, sort, limit); count() checks the 10-track minimum in beets
    ("Tempo - Rozgrzewka.nsp", "Tempo: rozgrzewka 115–124 BPM", {"all": [{"inTheRange": {"bpm": [115, 124]}}]},
     "random", 500),
    ("Tempo - Klubowe.nsp", "Tempo: klubowe 125–135 BPM", {"all": [{"inTheRange": {"bpm": [125, 135]}}]},
     "random", 500),
    ("Tempo - Szybkie.nsp", "Tempo: szybkie 140+ BPM", {"all": [{"gt": {"bpm": 139}}]}, "random", 500),
    # Navidrome keeps the lyrics as JSON ([{"lang": .., "line": [..]}]), so every track with lyrics contains "line".
    ("Z tekstem.nsp", "Z tekstem (do śpiewania)", {"all": [{"contains": {"lyrics": "line"}}]}, "random", 500),
    ("Ostatnio dodane.nsp", "Ostatnio dodane", {"all": [{"inTheLast": {"dateadded": 30}}]}, "dateadded", 100),
    ("Dawno niesłuchane.nsp", "Dawno niesłuchane",
     {"any": [{"notInTheLast": {"lastplayed": 90}}, {"is": {"playcount": 0}}]}, "random", 100),
]
MOOD_PLAYLIST = "Nastrój - {word}.nsp"


def count(name, items, now=None):
    """Tracks in beets that a playlist would hold (approximation of the Navidrome rule)."""
    now = now or time.time()
    bpm = lambda i: i.get("bpm") or 0  # noqa: E731
    tests = {
        "Tempo - Rozgrzewka.nsp": lambda i: 115 <= bpm(i) <= 124,
        "Tempo - Klubowe.nsp": lambda i: 125 <= bpm(i) <= 135,
        "Tempo - Szybkie.nsp": lambda i: bpm(i) >= 140,
        "Z tekstem.nsp": lambda i: bool(i.get("lyrics")),
        "Ostatnio dodane.nsp": lambda i: (i.get("added") or 0) >= now - 30 * 86400,
        "Dawno niesłuchane.nsp": lambda i: True,  # play counts live in Navidrome only
    }
    return sum(1 for i in items if tests[name](i))


def nsp_files(items, minimum=10):
    """{file name: smart playlist} for every playlist with at least `minimum` tracks."""
    out = {}
    for fname, name, rules, sort, limit in PLAYLISTS:
        if count(fname, items) >= minimum:
            out[fname] = dict(name=name, comment="Inteligentna playlista (HOM-117).", **rules, sort=sort,
                              order="desc" if sort == "dateadded" else "asc", limit=limit)
    moods = collections.Counter(w for i in items for w in (i.get("mood") or "").split("; ") if w)
    for word, n in sorted(moods.items()):
        if n >= minimum:
            out[MOOD_PLAYLIST.format(word=word)] = {
                "name": f"Nastrój: {word.lower()}",
                "comment": "Inteligentna playlista (HOM-117): nastrój z analizy dźwięku (Essentia).",
                "all": [{"contains": {"mood": word}}], "sort": "random", "limit": 500,
            }
    return out


LOW_BITRATE = 128000 * 0.97  # VBR around 128 kbps is fine
TRANSCODE_BITRATE, TRANSCODE_CUTOFF = 190000, 17000  # >= 192 kbps that stops below 17 kHz


def quality(items):
    """{problem: [items]}: low bitrate, MP3 made from a lower bitrate, no artist. Lossless formats are skipped."""
    out = {"niski bitrate (< 128 kbps)": [], "podbite z niższego bitrate'u": [], "bez wykonawcy": []}
    for i in items:
        lossy = (i.get("format") or "") not in ("FLAC", "ALAC", "WAVE", "AIFF")
        if lossy and 0 < (i.get("bitrate") or 0) < LOW_BITRATE:
            out["niski bitrate (< 128 kbps)"].append(i)
        elif lossy and (i.get("bitrate") or 0) >= TRANSCODE_BITRATE and 0 < (i.get("cutoff") or 0) < TRANSCODE_CUTOFF:
            out["podbite z niższego bitrate'u"].append(i)
        if not (i.get("artist") or "").strip():
            out["bez wykonawcy"].append(i)
    return out


# ---------------------------------------------------------------- steps

def ask(path, length, endpoint="analyze"):
    url = f"{SERVICE}/{endpoint}?" + urllib.parse.urlencode({"path": path, "length": f"{length:.0f}"})
    try:
        with urllib.request.urlopen(url, timeout=900) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code in (400, 422):  # unreadable or too short: marked, not retried every hour
            return {"error": json.load(e).get("error", str(e))}
        raise


def step_essentia(lib, apply):
    todo = [i for i in lib.items() if not i.get("essentia_checked")]
    done = 0
    for n, it in enumerate(todo, 1):
        if not apply:
            break
        try:
            res = ask(displayable_path(it.path), it.length or 0)
        except (OSError, urllib.error.URLError) as e:  # service down: try again next hour
            print(f"ERR essentia unreachable: {e}", file=sys.stderr)
            break
        if "error" in res:
            print(f"ERR essentia {it.id} {it.artist} - {it.title}: {res['error']}", file=sys.stderr)
        else:
            for field, p in res["mood"].items():
                it[f"mood_{field}"] = p
            it["danceability"], it["voice"] = res["danceability"], res["voice"]
            it["cutoff"] = res.get("cutoff", 0)
            it["styles_raw"] = encode_styles(res["styles"])
            done += 1
        it["essentia_checked"] = int(time.time())
        it.store()
        if n % 50 == 0:
            print(f"# essentia {n}/{len(todo)}", file=sys.stderr)
    changed = 0
    for it in lib.items():
        if it.get("styles_raw") is None:
            continue
        new = derive(it)
        if not new:
            continue
        changed += 1
        print(f"{it.id} {it.artist} - {it.title}: {new}")
        if apply:
            for k, v in new.items():
                it[k] = v
            it.try_write()
            it.store()
    print(f"essentia: todo={len(todo)} analysed={done} changed={changed} apply={apply}", file=sys.stderr)


def step_playlists(lib, apply, lib_dir="/music"):
    pdir = os.path.join(lib_dir, "Playlists")
    for fname, rule in nsp_files(list(lib.items())).items():
        print(f"{fname}: {json.dumps({k: rule[k] for k in ('all', 'any') if k in rule}, ensure_ascii=False)}")
        if apply:
            os.makedirs(pdir, exist_ok=True)
            with open(os.path.join(pdir, fname), "w", encoding="utf-8") as f:
                json.dump(rule, f, ensure_ascii=False, indent=2)


def step_cutoff(lib, apply):
    """Measure the encoder low-pass again for every lossy track (after a change to find_cutoff())."""
    todo = [i for i in lib.items() if (i.get("format") or "") not in ("FLAC", "ALAC", "WAVE", "AIFF")]
    checked = 0
    for n, it in enumerate(todo, 1):
        try:
            res = ask(displayable_path(it.path), it.length or 0, "cutoff")
        except (OSError, urllib.error.URLError) as e:  # service down: stop, run the step again later
            print(f"ERR essentia unreachable: {e}", file=sys.stderr)
            break
        checked += 1
        if "error" not in res and apply and it.get("cutoff") != res["cutoff"]:
            it["cutoff"] = res["cutoff"]
            it.store()
        if n % 200 == 0:
            print(f"# cutoff {n}/{len(todo)}", file=sys.stderr)
    print(f"cutoff: checked={checked}/{len(todo)} apply={apply}", file=sys.stderr)


def step_report(lib, apply):
    """Quality report (Markdown, read-only): what to replace with a better copy or identify by hand."""
    for problem, items in quality(list(lib.items())).items():
        print(f"\n### {problem}: {len(items)}\n")
        for i in sorted(items, key=lambda i: (i.get("bitrate") or 0, displayable_path(i.path))):
            kbps = f"{(i.get('bitrate') or 0) // 1000} kbps"
            cut = f", do {i.get('cutoff') / 1000:.1f} kHz" if i.get("cutoff") else ""
            print(f"- {i.get('artist') or '?'} – {i.get('title') or '?'} ({kbps}{cut}): "
                  f"`{os.path.relpath(displayable_path(i.path), '/music')}`")


STEPS = ["essentia", "playlists"]
EXTRA_STEPS = ["cutoff", "report"]  # only on request


class Analysis(BeetsPlugin):
    def __init__(self):
        super().__init__()
        from beets.dbcore import types
        from mediafile import (ASFStorageStyle, MediaField, MP3DescStorageStyle, MP3StorageStyle, MP4StorageStyle,
                               StorageStyle)
        # Written to the files, read by Navidrome: MOOD/TMOO is a standard tag, STYLE is mapped to genre.
        try:
            self.add_media_field("mood", MediaField(
                MP3StorageStyle("TMOO"), MP4StorageStyle("----:com.apple.iTunes:MOOD"), StorageStyle("MOOD"),
                ASFStorageStyle("WM/Mood")))
        except ValueError:  # mediafile 0.18 has the same field built in; beets still has to sync it (HOM-1850)
            from beets.library import Item
            Item._media_fields.add("mood")
        self.add_media_field("style", MediaField(
            MP3DescStorageStyle("STYLE"), MP4StorageStyle("----:com.apple.iTunes:STYLE"), StorageStyle("STYLE"),
            ASFStorageStyle("WM/Style")))
        self.item_types = {f: types.FLOAT for f in RAW_FIELDS} | {"essentia_checked": types.INTEGER,
                                                                   "cutoff": types.INTEGER}

    def commands(self):
        cmd = ui.Subcommand("analysis", help="mood + Discogs style from audio (Essentia), smart playlists (HOM-117)")
        cmd.parser.usage += " [" + "] [".join(STEPS + EXTRA_STEPS) + "]"
        cmd.parser.add_option("--apply", action="store_true", help="analyse, store and write tags")

        def run(lib, opts, args):
            steps = args or STEPS
            unknown = set(steps) - set(STEPS + EXTRA_STEPS)
            if unknown:
                raise ui.UserError(f"unknown step: {', '.join(sorted(unknown))}")
            for s in STEPS + EXTRA_STEPS:
                if s in steps:
                    globals()[f"step_{s}"](lib, opts.apply)

        cmd.func = run
        return [cmd]

