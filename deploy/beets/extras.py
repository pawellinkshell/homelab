"""beets plugin `extras` (HOM-116): everything else a track can carry.

Steps (beet extras [--apply] [step ...], default: all in this order):
  tidy     no network. BPM outside 40-250 is cleared; genres outside the short list (GENRES in enrich.py, e.g. "Other",
           "www.MegaMuza.net") are mapped to it or removed; web addresses are cut out of artist,
           title and album; singles outside compilations get the album artist = artist.
  itunes   iTunes Search API (no key, ~20 requests/min) for tracks still without genres or year:
           artist and title (without the remix part) must agree. The year is taken only when the
           full title (remix included) agrees, as in enrich `years`. Then the artist's other
           tracks, then the compilation the single is in (Składanka House -> House).
  lyrics   LRCLIB search by artist and the title without the remix part. Synced lyrics only when
           the length agrees (10 s); a remix gets the plain lyrics of the original. Instrumental
           tracks get lyrics_instrumental = True.
  covers   singles without an embedded cover (libnorm `covers` found nothing on Deezer): the
           iTunes cover of the track, else the Deezer photo of the artist (not for
           names under 4 letters or common words: "As", "Time" are many artists). Albums without a cover:
           the iTunes album cover.
  bpm      tempo from the beat times of `aubiotrack` (Alpine package aubio), folded into 60-190 BPM.
  key      musical key from keyfinder-cli (Alpine package); files it cannot decode go through an
           ffmpeg WAV copy first.

ReplayGain is beets' own `replaygain` plugin (ffmpeg backend), run by inbox-loop.sh. Each step here marks what it checked (flexible attributes),
so hourly runs only look at new music. Default is a dry run; --apply writes tags (and moves files
whose title changed).
"""
import collections
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

try:  # under beets the plugin directory is the beetsplug package
    from beetsplug import enrich as en
    from beetsplug import libnorm as ln
except ImportError:  # tests
    import enrich as en
    import libnorm as ln

from beets import ui
from beets.plugins import BeetsPlugin
from beets.util import MoveOperation, displayable_path

ITUNES = "https://itunes.apple.com/search?"
LRCLIB = "https://lrclib.net/api/search?"
KNOWN = {name for name, _ in en.GENRES}
# Web addresses left by mp3 sites: "Title www.music4you.hu", "Title .pl", "(UpByDOMINICO)".
URL = re.compile(r"\s*[\(\[]?\b(?:www\.|https?://)[^\s\)\]]+[\)\]]?|\s+\.(?:pl|com|net|hu|ws|eu|ru)\s*$"
                 r"|\s*\(UpBy[^\)]*\)", re.I)
# Compilation -> genre, the last resort for a single nothing else knows (enrich.compilation()).
COMP_GENRE = {
    "Składanka Disco Polo": "Disco Polo", "Składanka House": "House", "Składanka Elektroniczna": "Electronic",
    "Składanka Klubowa": "Dance", "Składanka Taneczna": "Dance", "Składanka Hip-Hop": "Hip-Hop",
    "Składanka Polski Hip-Hop": "Hip-Hop", "Składanka Rock": "Rock", "Składanka Polski Rock": "Rock",
    "Składanka Latino": "Latin", "Składanka Filmowa": "Soundtrack", "Składanka R&B": "R&B",
    "Składanka Pop": "Pop",
}
GENERIC = {"time", "love", "band", "music", "unknown", "various artists"}
KEY = re.compile(r"^[A-G][b#]?m?$")
SYNC_TOLERANCE = 10  # seconds: synced lyrics of another length would run out of step


# ---------------------------------------------------------------- pure helpers (tested)

def strip_urls(s):
    return re.sub(r"\s{2,}", " ", URL.sub("", s or "")).strip(" -_")


def tidy_genres(genres):
    """Genres as stored -> the short list, or None when they already are."""
    genres = list(genres or [])
    if all(g in KNOWN for g in genres):
        return None
    return en.canon_genres(genres)[:3]


def search_title(title):
    """Title for a search: no remix/feat part, no web address."""
    return ln.FEAT.sub("", ln.REMIX.sub("", strip_urls(title))).strip(" -")


def itunes_pick(artist, title, hits):
    """(genre, year, artwork URL) from iTunes song results that agree with the tags."""
    genre, years, art = "", [], ""
    for h in hits:
        if not en.same_artist(artist, h.get("artistName")) or ln.base_title(h.get("trackName")) != ln.base_title(title):
            continue
        genre = genre or h.get("primaryGenreName") or ""
        art = art or (h.get("artworkUrl100") or "").replace("100x100bb", "1000x1000bb")
        if en.full_key(re.sub(r"\[[^\]]*\]", "", h.get("trackName") or "")) == en.full_key(title) or \
                en.full_key(h.get("trackName")) == en.full_key(title):
            years.append(en.year_of(h.get("releaseDate")))
    return genre, min((y for y in years if y), default=0), art


def lrclib_pick(artist, title, length, hits):
    """(lyrics, synced, instrumental) from LRCLIB results that agree with the tags, or None."""
    ok = [h for h in hits if en.same_artist(artist, h.get("artistName"))
          and ln.base_title(h.get("trackName")) == ln.base_title(title)]
    if not ok:
        return None
    close = [h for h in ok if abs((h.get("duration") or 0) - (length or 0)) <= SYNC_TOLERANCE]
    for h in close:
        if h.get("syncedLyrics"):
            return h["syncedLyrics"], True, False
    for h in close + ok:
        if h.get("plainLyrics"):
            return h["plainLyrics"], False, False
    if any(h.get("instrumental") for h in ok):
        return "", False, True
    return None


def fold_bpm(bpm):
    """aubio often hears half or double time: keep 60-190 BPM, rounded."""
    if not bpm or bpm <= 0:
        return 0
    while bpm < 60:
        bpm *= 2
    while bpm > 190:
        bpm /= 2
    return int(round(bpm))


def guess_genre(it, by_artist):
    """Genres for a track no source knows: the artist's other tracks, then its compilation."""
    common = [g for g, _ in by_artist.get(ln.key(it.artist), collections.Counter()).most_common(2)]
    if common:
        return common
    g = COMP_GENRE.get(it.get("skladanka") or "")
    return [g] if g else []


# ---------------------------------------------------------------- network

_itunes = {}


def itunes_song(artist, title):
    k = (ln.key(artist), ln.base_title(title))
    if k not in _itunes:
        term = f"{ln.SEP.split(artist)[0]} {search_title(title)}"
        # iTunes allows about 20 requests a minute.
        data = en.get_json(ITUNES + urllib.parse.urlencode({"term": term, "entity": "song", "limit": 25,
                                                            "country": "PL"}), gap=3.2)
        _itunes[k] = itunes_pick(artist, title, data.get("results") or [])
    return _itunes[k]


def deezer_artist_photo(name):
    k = ln.key(name)
    if len(k) < 4 or k in GENERIC:  # "As", "KB", "Time": too many artists with that name
        return ""
    for a in en.dz("search/artist", q=name, limit=5).get("data", []):
        url = a.get("picture_xl") or ""
        # Deezer's placeholder for artists without a photo has an empty hash: ".../artist//1000x1000..."
        if ln.key(a.get("name")) == k and url and "/artist//" not in url:
            return url
    return ""


def has_art(it):
    from mediafile import MediaFile
    try:
        return bool(MediaFile(displayable_path(it.path)).images)
    except Exception:
        return True  # unreadable: leave it alone


def embed(log, it, url):
    from beets import art
    with tempfile.NamedTemporaryFile(suffix=".jpg") as f:
        req = urllib.request.Request(url, headers={"User-Agent": en.UA})
        f.write(urllib.request.urlopen(req, timeout=30).read())
        f.flush()
        art.embed_item(log, it, f.name.encode(), maxwidth=1000)


# ---------------------------------------------------------------- steps

def step_tidy(lib, apply, log=None):
    changed = 0
    for it in lib.items():
        new = {}
        g = tidy_genres(it.genres)
        if g is not None:
            new["genres"] = g
        for f in ("artist", "title", "album", "albumartist"):
            v = strip_urls(it.get(f))
            if v != (it.get(f) or "") and v:
                new[f] = v
        if it.bpm and not 40 <= it.bpm <= 250:  # broken tag from the file ("12800"): step bpm counts it again
            new["bpm"] = 0
        if it.album_id is None and not it.get("skladanka") and not it.albumartist and it.artist:
            new["albumartist"] = new.get("artist", it.artist)
        if not new:
            continue
        changed += 1
        print(f"{it.id}\t{it.artist} - {it.title}\t{new}")
        if apply:
            for k, v in new.items():
                it[k] = v
            it.try_write()
            it.move(MoveOperation.MOVE)  # a new title is a new file name
            it.store()
    print(f"tidy: changed={changed} apply={apply}", file=sys.stderr)


def step_itunes(lib, apply, log=None):
    items = list(lib.items())
    by_artist = collections.defaultdict(collections.Counter)
    for it in items:
        for g in it.genres or []:
            by_artist[ln.key(it.artist)][g] += 1
    todo = [i for i in items if i.artist and i.title and not i.get("itunes_checked")
            and (not i.genres or (not i.year and i.album_id is None))]
    changed = 0
    for it in todo:
        try:
            genre, year, _ = itunes_song(it.artist, it.title)
        except Exception as e:  # network: try again next run
            print(f"ERR itunes {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            continue
        new = {}
        if not it.genres:
            g = en.canon_genres([genre]) if genre else []
            if not g:
                g = guess_genre(it, by_artist)
                if g:
                    new["genre_guess"] = True
            if g:
                new["genres"] = g[:3]
        if year and not it.year and it.album_id is None:
            new["year"] = year
        if new:
            changed += 1
            print(f"{it.id}\t{it.artist} - {it.title}\t{new}")
        if apply:
            for k, v in new.items():
                it[k] = v
            if new:
                it.try_write()
            it["itunes_checked"] = int(time.time())
            it.store()
    print(f"itunes: checked={len(todo)} changed={changed} apply={apply}", file=sys.stderr)


def step_lyrics(lib, apply, log=None):
    todo = [i for i in lib.items() if not i.lyrics and i.artist and i.title
            and not i.get("lyrics_checked") and not i.get("lyrics_instrumental")]
    found = instrumental = 0
    for it in todo:
        q = {"artist_name": ln.SEP.split(it.artist)[0], "track_name": search_title(it.title)}
        try:
            hits = en.get_json(LRCLIB + urllib.parse.urlencode(q), gap=0.3)
        except Exception as e:  # network: try again next run
            print(f"ERR lrclib {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            continue
        pick = lrclib_pick(it.artist, it.title, it.length, hits if isinstance(hits, list) else [])
        if pick:
            text, synced, instr = pick
            if instr:
                instrumental += 1
            else:
                found += 1
            print(f"{it.id}\t{it.artist} - {it.title}\t{'instrumental' if instr else 'synced' if synced else 'plain'}")
        if apply:
            if pick:
                text, synced, instr = pick
                if instr:
                    it["lyrics_instrumental"] = True
                else:
                    it.lyrics = text
                    it["lyrics_backend"] = "lrclib"
                    it["lyrics_synced"] = synced
                it.try_write()
            it["lyrics_checked"] = int(time.time())
            it.store()
    print(f"lyrics: checked={len(todo)} found={found} instrumental={instrumental} apply={apply}", file=sys.stderr)


def step_covers(lib, apply, log=None):
    import logging
    log = log or logging.getLogger("beets")
    todo = [i for i in lib.items() if i.album_id is None and i.artist and i.title and not i.get("cover2_checked")]
    found = collections.Counter()
    for it in todo:
        if has_art(it):
            if apply:
                it["cover2_checked"] = int(time.time())
                it.store()
            continue
        try:
            url, src = itunes_song(it.artist, it.title)[2], "itunes"
            if not url:
                url, src = deezer_artist_photo(ln.SEP.split(it.artist)[0]), "artist"
        except Exception as e:  # network: try again next run
            print(f"ERR covers {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            continue
        if url:
            found[src] += 1
            print(f"{it.id}\t{it.artist} - {it.title}\t{src}: {url}")
        if not apply:
            continue
        if url:
            try:
                embed(log, it, url)
                it["cover_source"] = src
            except Exception as e:  # broken image: try again next run
                print(f"ERR cover {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
                continue
        it["cover2_checked"] = int(time.time())
        it.store()
    albums = 0
    for album in lib.albums():
        if album.artpath or album.get("cover2_checked"):
            continue
        term = f"{album.albumartist} {album.album}"
        try:
            data = en.get_json(ITUNES + urllib.parse.urlencode({"term": term, "entity": "album", "limit": 10}), gap=3.2)
        except Exception as e:
            print(f"ERR itunes album {album.albumartist} - {album.album}: {e}", file=sys.stderr)
            continue
        url = next(((h.get("artworkUrl100") or "").replace("100x100bb", "1000x1000bb")
                    for h in data.get("results") or []
                    if en.same_artist(album.albumartist, h.get("artistName"))
                    and ln.base_title(h.get("collectionName")) == ln.base_title(album.album)), "")
        if url:
            albums += 1
            print(f"album {album.id}\t{album.albumartist} - {album.album}\titunes: {url}")
        if not apply:
            continue
        if url:
            try:
                path = os.path.join(displayable_path(album.item_dir()), "cover.jpg")
                if os.path.exists(path):  # a cover beets does not know about: keep it
                    raise RuntimeError(f"{path} exists")
                req = urllib.request.Request(url, headers={"User-Agent": en.UA})
                with open(path, "wb") as f:
                    f.write(urllib.request.urlopen(req, timeout=30).read())
                album.set_art(path.encode())
                album.store()
                for it in album.items():
                    embed(log, it, url)
            except Exception as e:
                print(f"ERR album cover {album.albumartist} - {album.album}: {e}", file=sys.stderr)
                continue
        album["cover2_checked"] = int(time.time())
        album.store()
    print(f"covers: singles={sum(found.values())} {dict(found)} albums={albums} apply={apply}", file=sys.stderr)


def beats_bpm(times):
    """BPM from beat times: the mean of the intervals within 10 % of the median interval."""
    d = sorted(b - a for a, b in zip(times, times[1:]) if b > a)
    if len(d) < 8:
        return 0.0
    med = d[len(d) // 2]
    near = [x for x in d if abs(x - med) <= med * 0.1]
    return 60 / (sum(near) / len(near))


def aubio_bpm(path):
    out = subprocess.run(["aubiotrack", "-i", path], capture_output=True, text=True, timeout=300).stdout
    return beats_bpm([float(x) for x in re.findall(r"^\s*(\d+(?:\.\d+)?)\s*$", out, re.M)])


def find_key(path):
    """Key ("Am", "F#") from keyfinder-cli; via an ffmpeg WAV copy when it cannot decode the file."""
    run = lambda f: subprocess.run(["keyfinder-cli", f], capture_output=True, text=True, timeout=300).stdout.strip()
    key = run(path)
    if KEY.match(key):
        return key
    with tempfile.NamedTemporaryFile(suffix=".wav") as f:
        subprocess.run(["ffmpeg", "-v", "quiet", "-y", "-i", path, "-vn", "-ac", "2", "-ar", "44100", f.name],
                       check=True, timeout=300)
        key = run(f.name)
    return key if KEY.match(key) else ""


def step_bpm(lib, apply, log=None):
    todo = [i for i in lib.items("bpm:0") if not i.get("bpm_checked")]
    found = 0
    for it in todo:
        try:
            bpm = fold_bpm(aubio_bpm(displayable_path(it.path)))
        except Exception as e:  # unreadable file: marked below, not retried every hour
            print(f"ERR bpm {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            bpm = 0
        if bpm:
            found += 1
        if apply:
            if bpm:
                it.bpm = bpm
                it.try_write()
            it["bpm_checked"] = int(time.time())
            it.store()
    print(f"bpm: checked={len(todo)} found={found} apply={apply}", file=sys.stderr)


def step_key(lib, apply, log=None):
    # Not "initial_key::^$": an empty key is NULL in the database and no regex matches it.
    todo = [i for i in lib.items() if not i.initial_key and not i.get("key_checked")]
    found = 0
    for it in todo:
        try:
            key = find_key(displayable_path(it.path))
        except Exception as e:  # unreadable file: marked below, not retried every hour
            print(f"ERR key {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            key = ""
        if key:
            found += 1
        if apply:
            if key:
                it.initial_key = key
                it.try_write()
            it["key_checked"] = int(time.time())
            it.store()
    print(f"key: checked={len(todo)} found={found} apply={apply}", file=sys.stderr)


STEPS = ["tidy", "itunes", "lyrics", "covers", "bpm", "key"]


class Extras(BeetsPlugin):
    def commands(self):
        cmd = ui.Subcommand("extras", help="genres/URL tidy, iTunes genres+years, LRCLIB lyrics, covers, BPM, key (HOM-116)")
        cmd.parser.usage += " [" + "] [".join(STEPS) + "]"
        cmd.parser.add_option("--apply", action="store_true", help="write tags (and move renamed files)")

        def run(lib, opts, args):
            steps = args or STEPS
            unknown = set(steps) - set(STEPS)
            if unknown:
                raise ui.UserError(f"unknown step: {', '.join(sorted(unknown))}")
            for s in STEPS:
                if s in steps:
                    globals()[f"step_{s}"](lib, opts.apply, self._log)

        cmd.func = run
        return [cmd]
