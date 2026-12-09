"""beets plugin `libnorm`: normalise the whole library after import (HOM-104).

Steps (default: case artists):
  case     one spelling per artist: "boney m" / "Boney M." / "BOYS" vs "Boys" become the spelling
           used by MusicBrainz-matched tracks, else the most common one, else mixed case.
  artists  multi-valued ARTISTS tag for unmatched collaborations ("Avicii & Aloe Blacc" ->
           [Avicii, Aloe Blacc]) when at least one part is an artist of its own in the library.
           Navidrome then lists the track on every participant's page. The display artist stays.
  singles  album = title, albumartist = artist, albumtype = single for singles without an album,
           so Navidrome shows them as "Single" releases instead of one "[Unknown Album]".
  covers   cover for singles without one: Deezer track search (no API key), embedded only when
           the artist and the title without "(...)"/"feat." match. Slow (1 request per track).
  report   duplicates, tracks without artist, very short tracks (ringtones). Changes nothing.

Default is a dry run that prints the planned changes. --apply writes tags and moves files
(other plugins see the moves, e.g. `playlist` rewrites the .m3u files).
Usage: beet libnorm [--apply] [step ...]
"""
import collections
import json
import re
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request

from beets import ui
from beets.plugins import BeetsPlugin
from beets.util import MoveOperation, displayable_path

SEP = re.compile(r"\s+(?:&|vs\.?|pres\.?|x|feat\.?|ft\.?|featuring|and|i|oraz)\s+|\s*[,;]\s*|\s+/\s+", re.I)
REMIX = re.compile(r"[\(\[][^\)\]]*[\)\]]")
COPY_SUFFIX = re.compile(r"\s*\[\d\]$|\s+\d$")  # "Title [2]", "Title 2" from duplicate downloads
SHORT = 45  # seconds; ringtone packs
FEAT = re.compile(r"\s+(?:feat|ft)\.?\s.*$", re.I)
DEEZER = "https://api.deezer.com/search?"


def key(s):
    s = unicodedata.normalize("NFKD", (s or "").lower().replace("ł", "l"))
    return re.sub(r"[^a-z0-9]+", "", "".join(c for c in s if not unicodedata.combining(c)))


def mixed_case(s):
    return s != s.lower() and s != s.upper()


def capitalised_words(s):
    return sum(w[:1].isupper() for w in s.split())


def canonical_names(items):
    groups = collections.defaultdict(collections.Counter)
    matched = collections.defaultdict(collections.Counter)
    for it in items:
        names = [it.artist, it.albumartist] + SEP.split(it.artist or "")
        for name in {n.strip() for n in names if n and n.strip()}:
            if name:
                groups[key(name)][name] += 1
                if it.mb_trackid or it.mb_albumid:
                    matched[key(name)][name] += 1
    canon = {}
    for k, names in groups.items():
        if len(names) < 2 or not k:
            continue
        if matched[k]:
            best = matched[k].most_common(1)[0][0]
        else:
            # Mixed case first (ALL CAPS and all lower are file-name accidents), then frequency.
            best = max(names, key=lambda n: (mixed_case(n), names[n], capitalised_words(n), n.endswith(".")))
        for n in names:
            if n != best:
                canon[n] = best
    return canon


def split_artists(name, known):
    parts = [p.strip() for p in SEP.split(name) if p and p.strip()]
    if len(parts) < 2 or not any(key(p) in known for p in parts):
        return None
    return parts


def plan(items, steps):
    """Yield (item, {field: new value}) for every item that changes."""
    canon = canonical_names(items) if "case" in steps else {}
    fix = lambda n: canon.get(n, n)
    known = collections.Counter(key(fix(it.artist)) for it in items if it.artist)
    # A standalone artist: has tracks under exactly this name and the name itself does not split.
    known = {k for k in known if k}
    for it in items:
        new = {}
        if "case" in steps:
            for f in ("artist", "albumartist"):
                v = getattr(it, f)
                if v and fix(v) != v:
                    new[f] = fix(v)
        artist = new.get("artist", it.artist)
        if "artists" in steps and not it.mb_trackid and artist:
            parts = split_artists(artist, known - {key(artist)})
            if parts:
                parts = list(dict.fromkeys(fix(p) for p in parts))
                if list(it.artists or []) != parts:
                    new["artists"] = parts
        if "singles" in steps and it.album_id is None and not it.album and it.title:
            new.update(album=it.title, albumartist=artist, albumtype="single", albumtypes=["single"])
        if new:
            yield it, new


def base_title(t):
    return key(FEAT.sub("", REMIX.sub("", COPY_SUFFIX.sub("", t or ""))))


def deezer_cover(artist, title, get=None):
    """URL of a Deezer cover for artist/title, or None when no result matches both."""
    get = get or (lambda url: json.load(urllib.request.urlopen(url, timeout=20)))
    main = key(SEP.split(artist)[0])
    want = base_title(title)
    if not main or not want:
        return None
    for q in (f'artist:"{SEP.split(artist)[0]}" track:"{FEAT.sub("", REMIX.sub("", title)).strip()}"',
              f"{artist} {title}"):
        for hit in get(DEEZER + urllib.parse.urlencode({"q": q, "limit": 10})).get("data", []):
            if main in key(hit.get("artist", {}).get("name")) and base_title(hit.get("title")) == want:
                cover = hit.get("album", {}).get("cover_xl")
                if cover:
                    return cover
    return None


def has_art(item):
    from mediafile import MediaFile
    try:
        return bool(MediaFile(item.path).images)
    except Exception:
        return True  # unreadable: leave it alone


def covers(items, apply, log):
    from beets import art
    found = 0
    # cover_checked: flexible attribute, so hourly runs ask Deezer about each track once.
    todo = []
    for i in items:
        if i.album_id is not None or not i.artist or i.get("cover_checked"):
            continue
        if has_art(i):
            if apply:  # mark it, so later runs do not open the file again
                i["cover_checked"] = int(time.time())
                i.store()
            continue
        todo.append(i)
    for it in todo:
        try:
            url = deezer_cover(it.artist, it.title)
        except Exception as e:  # network or rate limit: try again next run
            print(f"ERR deezer {it.artist} - {it.title}: {e}", file=sys.stderr)
            time.sleep(5)
            continue
        time.sleep(0.15)  # Deezer allows 50 requests / 5 s
        if url:
            found += 1
            print(f"{it.id}\t{it.artist} - {it.title}\tcover: {url}")
        if not apply:
            continue
        if url:
            try:
                with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
                    f.write(urllib.request.urlopen(url, timeout=30).read())
                    f.flush()
                    art.embed_item(log, it, f.name.encode(), maxwidth=1000)
            except Exception as e:  # broken image URL: try again next run
                print(f"ERR cover {it.artist} - {it.title}: {e}", file=sys.stderr)
                continue
        it["cover_checked"] = int(time.time())
        it.store()
    print(f"covers: singles_without_art={len(todo)} found={found} apply={apply}", file=sys.stderr)


def report(items):
    out = []
    by_song = collections.defaultdict(list)
    for it in items:
        if it.album and it.track:  # album tracks ("Ścieżka 1", "Ścieżka 2") are not copies
            continue
        base = REMIX.sub("", COPY_SUFFIX.sub("", it.title or ""))
        by_song[(key(SEP.split(it.artist or "")[0]), key(base))].append(it)
    exact, versions = [], []
    for (a, t), its in sorted(by_song.items()):
        if len(its) < 2 or not t:
            continue
        titles = {key(COPY_SUFFIX.sub("", i.title)) for i in its}
        (exact if len(titles) == 1 else versions).append(its)
    out.append(f"## Duplikaty (ten sam utwór): {len(exact)} grup")
    for its in exact:
        out += [f"  {i.artist} - {i.title} | {i.length:.0f}s {i.bitrate // 1000}kbps | {displayable_path(i.path)}" for i in its]
        out.append("")
    out.append(f"## Różne wersje (remiks, edit): {len(versions)} grup, zostają wszystkie")
    for its in versions:
        out.append("  " + " | ".join(sorted({f"{i.artist} - {i.title}" for i in its})))
    noartist = [i for i in items if not i.artist]
    out.append(f"\n## Bez wykonawcy: {len(noartist)}")
    out += [f"  {displayable_path(i.path)}" for i in noartist]
    short = [i for i in items if i.length < SHORT]
    out.append(f"\n## Krótsze niż {SHORT} s (dzwonki?): {len(short)}")
    out += [f"  {i.length:.0f}s {i.artist} - {i.title}" for i in short]
    return "\n".join(out)


def run(lib, opts, args):
    steps = set(args or ["case", "artists"])
    unknown = steps - {"case", "artists", "singles", "covers", "report"}
    if unknown:
        raise ui.UserError(f"unknown step: {', '.join(sorted(unknown))}")
    items = list(lib.items())
    if "report" in steps:
        print(report(items))
    n = 0
    for it, new in plan(items, steps):
        n += 1
        print(f"{it.id}\t{it.artist} - {it.title}\t" + "; ".join(f"{k}: {getattr(it, k)!r} -> {v!r}" for k, v in new.items()))
        if opts.apply:
            for k, v in new.items():
                setattr(it, k, v)
            it.try_write()
            it.move(MoveOperation.MOVE)
            it.store()
    print(f"items={len(items)} changed={n} apply={opts.apply}", file=sys.stderr)
    if "covers" in steps:
        covers(list(lib.items()), opts.apply, LOG)


LOG = None


class LibNorm(BeetsPlugin):
    def __init__(self):
        super().__init__()
        global LOG
        LOG = self._log

    def commands(self):
        cmd = ui.Subcommand("libnorm", help="normalise artists, singles; report duplicates (HOM-104)")
        cmd.parser.usage += " [case] [artists] [singles] [covers] [report]"
        cmd.parser.add_option("--apply", action="store_true", help="write tags and move files")
        cmd.func = run
        return [cmd]
