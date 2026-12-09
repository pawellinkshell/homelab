"""beets plugin `identify` (HOM-127): who plays the tracks that have no artist.

beet identify [--apply] [--again] [query]   (default: every track without artist, or with "Various Artists", and without `identify_checked`)
beet identify --report [query]              (read-only: Markdown table of the checked tracks and their notes)

MusicBrainz, AcoustID, Deezer and iTunes by tags found nothing for these tracks. Two more sources:

  text    the whole title ("ZERO Bania u Cygana") is searched in Deezer and iTunes. A hit counts when the
          title is made of its artist and its title ("full"), or is its title alone ("title"). A "full" hit
          from one catalogue is also looked up in MusicBrainz.
  sound   Shazam on 12 s fragments at 25, 50 and 75% of the track (essentia service, GET /identify, see
          essentia/shazam.py). One fragment alone can be wrong, so it never decides by itself.

Tags change only when two sources agree:
  - Shazam gives the same track for 2 fragments or more and the title fits it (or has no words, e.g. "19"),
  - Shazam (1 fragment or more) and a catalogue agree,
  - two catalogues agree and the title is made of artist + title.
Then: artist, title, `identify_source`, the file moves, and `meta_checked` is cleared so the next steps
(genre, year, lyrics, cover, Discogs) see the track with its artist. Everything else is left alone and gets a
note for the owner in `identify_note`: the proposals, or why nothing was found.

DJ mixes (MIX_MIN seconds or longer): a fragment every MIX_STEP seconds. Tracks heard in 2 fragments or more
make the track list, stored in the comment tag ("Tracklista (Shazam): ..."; the `zero` plugin keeps comments
that start this way). Artist: the title without its number ("Firmowy Hot Mix vol 186" -> "Firmowy Hot Mix").

Each track is checked once (`identify_checked`). A fragment that Shazam did not answer (rate limit, network)
means "not checked": no mark, the next hourly run asks again. Shazam's quota is far below the 50-60 fragments
of one mix, so a mix keeps the fragments already answered in `identify_partial` (JSON) and each run asks only
for the missing ones. After a rate limit the run stops; the rest waits for the next hour.
Default is a dry run; --apply writes tags.
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:  # under beets the plugin directory is the beetsplug package
    from beetsplug import enrich as en
    from beetsplug import extras as ex
    from beetsplug import libnorm as ln
except ImportError:  # tests
    import enrich as en
    import extras as ex
    import libnorm as ln

from beets import ui
from beets.plugins import BeetsPlugin
from beets.util import MoveOperation, displayable_path

SERVICE = os.environ.get("ESSENTIA_URL", "http://essentia:8000")
MIX_MIN, MIX_STEP = 900, 60  # seconds: a DJ mix, and the distance of its fragments
FRAGMENT = 12  # seconds, as in essentia/shazam.py
SOUND_MIN = 2  # fragments that must agree
UNREADABLE = "unreadable: "  # as in essentia/shazam.py: ffmpeg cannot decode the file, no later run will do better
UNASKED = ("RateLimited", "not asked")  # fragments Shazam has not answered yet: a mix waits for them
COMMENT_HEAD = "Tracklista (Shazam):"  # config.yaml: zero.comments keeps comments with this prefix
NUMBER = re.compile(r"\b\d+\b")
MIX_NUMBER = re.compile(r"[\s,_-]*(?:\b(?:vol|cz|part|nr|no)\b\.?|#)?[\s_-]*\d+\s*$", re.I)
# Suffixes of the services, not of the song: "(Mixed)", "(2018 Remaster)", "(Remastered 2011)".
SHAZAM_MARK = re.compile(r"\s*[\(\[](?:Mixed|(?:\d{4} )?Remaster(?:ed)?(?: \d{4})?)[\)\]]$", re.I)


# ---------------------------------------------------------------- pure helpers (tested)

def search_text(title):
    """Title -> text for a catalogue search: no brackets, web addresses, punctuation or bare numbers."""
    text = NUMBER.sub(" ", re.sub(r"[^\w\s']+", " ", ex.search_title(title or "")).replace("_", " "))
    return " ".join(text.split())


def no_artist(artist):
    """Empty artist, or the "Various Artists" placeholder that some rips carry on a single track (Hot Mix)."""
    return (artist or "").strip().casefold() in ("", "various artists", "various")


def wordless(title):
    """No word of 3 letters: "19", "01", "6b41..."; such a title cannot contradict a recognition."""
    return not re.search(r"[^\W\d_]{3,}", re.sub(r"\b[0-9a-f]{12,}\b", "", title or "", flags=re.I))


def fit(file_title, artist, title):
    """How the file's title agrees with a candidate: "full" (it is artist + title, at most 2 other
    characters), "title" (it is the title alone), "part" (the title is a part of it), "" (not at all)."""
    k = ln.key(search_text(file_title))
    t = ln.base_title(title)
    if len(t) < 3 or t not in k:
        return ""
    rest = k.replace(t, "", 1)
    for a in dict.fromkeys([ln.key(artist)] + [ln.key(p) for p in ln.SEP.split(artist or "")]):
        if len(a) >= 3 and a in rest and len(rest.replace(a, "", 1)) <= 2:
            return "full"
    if len(rest) <= 2:
        return "title"
    return "part" if len(t) >= 5 else ""


def offsets(length):
    """Seconds from the start where the fragments are taken."""
    if length >= MIX_MIN:
        return [float(s) for s in range(MIX_STEP // 2, int(length) - FRAGMENT, MIX_STEP)]
    if length < 4 * FRAGMENT:
        return [max(0.0, round(length / 2 - FRAGMENT / 2, 1))]
    return [round(length * f, 1) for f in (0.25, 0.5, 0.75)]


def clean_title(title):
    return SHAZAM_MARK.sub("", title or "").strip()


def groups(file_title, catalogs, segments):
    """Candidates from all sources, the same track merged into one:
    [{"artist", "title", "fit", "catalogs": [names], "shazam": fragments, "at": first fragment}].
    catalogs: {"Deezer": [(artist, title), ...]}; only hits that fit the title as "full" or "title" count."""
    out = []

    def add(artist, title, source, at=None):
        for g in out:
            if ln.base_title(g["title"]) == ln.base_title(title) and en.same_artist(g["artist"], artist):
                break
        else:
            g = {"artist": artist, "title": clean_title(title), "fit": fit(file_title, artist, title),
                 "catalogs": [], "shazam": 0, "at": at}
            if source != "shazam" and g["fit"] not in ("full", "title"):
                return
            out.append(g)
        if source == "shazam":
            g["shazam"] += 1
            g["at"] = at if g["at"] is None else g["at"]
        elif source not in g["catalogs"]:
            g["catalogs"].append(source)

    for source, hits in catalogs.items():  # first: their spelling is cleaner than Shazam's
        for artist, title in hits:
            if artist and title:
                add(artist, title, source)
    for s in segments:
        if s.get("title"):
            add(s["artist"], s["title"], "shazam", s["at"])
    return out


def sure(file_title, g):
    if g["shazam"] >= SOUND_MIN and (g["fit"] or wordless(file_title)):
        return True
    if g["shazam"] >= 1 and g["catalogs"]:
        return True
    return len(g["catalogs"]) >= 2 and g["fit"] == "full"


def evidence(g, total):
    parts = [f"Shazam {g['shazam']}/{total}"] if g["shazam"] else []
    if g["catalogs"]:
        how = "" if g["fit"] == "full" else " (sam tytuł)"
        parts.append(", ".join(g["catalogs"]) + how)
    return "; ".join(parts)


def decide(file_title, catalogs, segments):
    """-> {"status": "found" | "proposal" | "unknown", "artist", "title", "source", "note"}; note: Polish,
    for the owner. Only fragments without an error are passed in."""
    total = len(segments)
    gs = groups(file_title, catalogs, segments)
    good = [g for g in gs if sure(file_title, g)]
    if len(good) == 1:
        g = good[0]
        source = "+".join((["shazam"] if g["shazam"] else []) + [c.lower() for c in g["catalogs"]])
        return {"status": "found", "artist": g["artist"], "title": g["title"], "source": source,
                "note": f"rozpoznany: {g['artist']} – {g['title']} ({evidence(g, total)})"}
    if gs:
        gs.sort(key=lambda g: (-g["shazam"], -len(g["catalogs"])))
        why = "kilka pewnych wyników" if len(good) > 1 else "jedno źródło to za mało"
        shown = "; ".join(f"{g['artist']} – {g['title']} ({evidence(g, total)})" for g in gs[:4])
        return {"status": "proposal", "note": f"propozycje ({why}): {shown}"}
    names = ", ".join(catalogs) or "katalogi"
    return {"status": "unknown",
            "note": f"nierozpoznany: Shazam nie zna żadnego z {total} fragmentów, {names}: brak takiego tytułu"}


def tracklist(segments, minimum=SOUND_MIN):
    """Mix fragments -> [(seconds, artist, title)] of tracks heard in `minimum` fragments or more, in order."""
    seen = {}
    for s in segments:
        if not s.get("title"):
            continue
        k = s.get("key") or (ln.key(s["artist"]), ln.base_title(s["title"]))
        seen.setdefault(k, [s["at"], s["artist"], clean_title(s["title"]), 0])[3] += 1
    return sorted((at, artist, title) for at, artist, title, n in seen.values() if n >= minimum)


def clock(seconds):
    m, s = divmod(int(seconds), 60)
    return f"{m // 60}:{m % 60:02d}:{s:02d}" if m >= 60 else f"{m}:{s:02d}"


def mix_comment(tracks):
    return "\n".join([COMMENT_HEAD] + [f"{clock(at)} {artist} – {title}" for at, artist, title in tracks])


def mix_artist(title):
    """"Firmowy Hot Mix vol 186" -> "Firmowy Hot Mix"; a title that is only a number stays."""
    return MIX_NUMBER.sub("", title or "").strip() or (title or "").strip()


def decide_mix(file_title, segments):
    tracks = tracklist(segments)
    total = len(segments)
    if not tracks:
        return {"status": "unknown",
                "note": f"miks nierozpoznany: Shazam nie zna dwa razy żadnego utworu ({total} fragmentów)"}
    return {"status": "found", "artist": mix_artist(file_title), "title": file_title, "source": "shazam-mix",
            "comments": mix_comment(tracks),
            "note": f"miks DJ-ski: {len(tracks)} utworów z {total} fragmentów, lista w komentarzu pliku"}


def rate_limited(segments):
    return any("RateLimited" in (s.get("error") or "") for s in segments)


def load_partial(raw):
    """`identify_partial` -> {offset: answered segment}; anything unreadable counts as nothing heard yet."""
    try:
        return {float(s["at"]): s for s in json.loads(raw or "[]") if not s.get("error")}
    except (ValueError, TypeError, KeyError):
        return {}


def merge(at, heard, fresh):
    """Fragments in offset order: answered before (`heard`) or asked now (`fresh`); an unasked one is an error."""
    got = dict(heard)
    got.update((float(s["at"]), s) for s in fresh)
    return [got.get(a) or {"at": a, "error": "not asked"} for a in at]


def too_many_errors(segments, mix):
    """Not answered by Shazam: a single track tolerates none. A mix tolerates a quarter of its fragments failing
    (timeout, network), but not one still waiting for the rate limit: under the limit those are always the tail."""
    errors = [s["error"] for s in segments if s.get("error")]
    if mix and any(e.startswith(UNASKED) for e in errors):
        return True
    return len(errors) > (len(segments) // 4 if mix else 0)


# ---------------------------------------------------------------- network

def listen(path, at):
    """Fragments of one file from the essentia service; raises OSError when the service is down."""
    url = f"{SERVICE}/identify?" + urllib.parse.urlencode({"path": path, "at": ",".join(f"{a:g}" for a in at)})
    try:
        with urllib.request.urlopen(url, timeout=3600) as r:
            return json.load(r)["segments"]
    except urllib.error.HTTPError as e:
        if e.code in (400, 422):  # unreadable file
            return [{"at": a, "error": UNREADABLE + json.load(e).get("error", str(e))} for a in at]
        raise


def lucene(text):
    """Text inside a quoted MusicBrainz (Lucene) phrase: a quote or backslash would end it (HTTP 400)."""
    return re.sub(r'(["\\])', r"\\\1", text or "")


def search(title):
    """{"Deezer": [(artist, title)], "iTunes": [...], "MusicBrainz": [...]} for a title."""
    text = search_text(title)
    if wordless(text):
        return {}
    out = {}
    hits = en.dz("search", q=text, limit=25).get("data") or []
    out["Deezer"] = [((h.get("artist") or {}).get("name"), h.get("title")) for h in hits]
    data = en.get_json(ex.ITUNES + urllib.parse.urlencode(
        {"term": text, "entity": "song", "limit": 25, "country": "PL"}), gap=3.2)  # about 20 requests a minute
    out["iTunes"] = [(h.get("artistName"), h.get("trackName")) for h in data.get("results") or []]
    # MusicBrainz has no search over "artist title" as one text: it confirms what the others found.
    full = [(a, t) for hits in out.values() for a, t in hits if a and t and fit(title, a, t) == "full"]
    out["MusicBrainz"] = []
    for artist, name in list(dict.fromkeys(full))[:2]:
        q = f'artist:"{lucene(ln.SEP.split(artist)[0])}" AND recording:"{lucene(ex.search_title(name))}"'
        for rec in en.mb("recording", query=q, limit=10).get("recordings") or []:
            out["MusicBrainz"].append((en.credit(rec.get("artist-credit") or []), rec.get("title")))
    return out


def step_identify(lib, apply, query=(), again=False):
    todo = [i for i in lib.items(list(query)) if no_artist(i.artist) and i.title
            and (again or not i.get("identify_checked"))]
    found = proposals = checked = 0
    for it in todo:
        mix = (it.length or 0) >= MIX_MIN
        at = offsets(it.length or 0)
        heard = load_partial(it.get("identify_partial")) if mix else {}
        try:
            missing = [a for a in at if a not in heard]
            fresh = listen(displayable_path(it.path), missing) if missing else []
        except (OSError, ValueError, KeyError) as e:  # service down: try again next hour
            print(f"ERR identify: essentia unreachable: {e}", file=sys.stderr)
            break
        segments = merge(at, heard, fresh) if mix else fresh  # the service answers 60 offsets at most
        unreadable = fresh and all((s.get("error") or "").startswith(UNREADABLE) for s in fresh)
        if too_many_errors(segments, mix) and not unreadable:
            err = next(s["error"] for s in fresh if s.get("error")) if any(s.get("error") for s in fresh) \
                else "not asked"
            done = sum(1 for s in segments if not s.get("error"))
            print(f"ERR identify {it.id} {it.title}: not checked ({done}/{len(at)} fragments), Shazam: {err}",
                  file=sys.stderr)
            if apply and mix and done > len(heard):
                it["identify_partial"] = json.dumps([s for s in segments if not s.get("error")])
                it.store()
            if rate_limited(fresh):  # the quota is spent: every further request would fail too
                break
            continue
        heard = [s for s in segments if not s.get("error")]
        try:
            if unreadable:
                res = {"status": "unknown", "note": "nierozpoznany: nie da się odczytać pliku ("
                       + fresh[0]["error"][len(UNREADABLE):] + ")"}
            else:
                res = decide_mix(it.title, heard) if mix else decide(it.title, search(it.title), heard)
        except (OSError, ValueError, RuntimeError) as e:  # a catalogue is down: try again next hour
            print(f"ERR identify {it.id} {it.title}: {e}", file=sys.stderr)
            continue
        checked += 1
        found += res["status"] == "found"
        proposals += res["status"] == "proposal"
        print(f"{it.id}\t{it.title}\t{res['note']}")
        if not apply:
            continue
        it["identify_note"] = res["note"]
        it["identify_checked"] = int(time.time())
        if "identify_partial" in it:
            del it["identify_partial"]
        if res["status"] == "found":
            it["artist"], it["title"], it["identify_source"] = res["artist"], res["title"], res["source"]
            it["artists"] = [res["artist"]]  # libnorm `artists` splits duets in the same hourly run
            if res.get("comments"):
                it["comments"] = res["comments"]
            if "meta_checked" in it:  # genre, language and year again, now with the artist; the field is
                del it["meta_checked"]  # untyped, so a stored 0 would come back as the truthy "0"
            it.try_write()
            it.move(MoveOperation.MOVE)
        it.store()
    print(f"identify: todo={len(todo)} checked={checked} found={found} proposals={proposals} apply={apply}", file=sys.stderr)


def step_report(lib, query=()):
    """Markdown table for the owner: every checked track and what came out."""
    print("| Plik | Wykonawca – tytuł | Wynik |\n| -- | -- | -- |")
    for it in lib.items(list(query)):
        if it.get("identify_checked"):
            name = os.path.basename(displayable_path(it.path))
            print(f"| `{name}` | {(it.artist or '').strip() or '?'} – {it.title} | {it.get('identify_note') or ''} |")


class Identify(BeetsPlugin):
    def __init__(self):
        super().__init__()
        from beets.dbcore import types
        self.item_types = {"identify_checked": types.INTEGER}

    def commands(self):
        cmd = ui.Subcommand("identify", help="artist of tracks without one: catalogue search + Shazam (HOM-127)")
        cmd.parser.add_option("--apply", action="store_true", help="write tags and move files")
        cmd.parser.add_option("--again", action="store_true", help="also tracks that were checked before")
        cmd.parser.add_option("--report", action="store_true", help="only print the table of checked tracks")

        def run(lib, opts, args):
            if opts.report:
                step_report(lib, args)
            else:
                step_identify(lib, opts.apply, args, opts.again)

        cmd.func = run
        return [cmd]
