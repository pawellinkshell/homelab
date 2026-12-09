"""beets plugin `enrich` (HOM-115): fill missing tags and group singles into compilations.

Steps (beet enrich [--apply] [step ...], default: all in this order):
  aside      ringtones (< 45 s) -> /dzwonki, lower-quality copies of the same track -> /odlozone,
             then remove them from the library. Files are moved, never deleted.
  acoustid   fingerprint tracks without a MusicBrainz/Deezer match and look them up in AcoustID.
             A recording is taken when both the artist and the title agree with the tags (score >= 0.8),
             or, for a track without artist, when the title agrees or has no words (score >= 0.9).
  meta       year and genres: MusicBrainz (recording, its artist), else Deezer (track search, then
             the artist's albums), else the artist's other tracks; old folders (Disco Polo, Polskie).
             Genres are mapped to a short list (GENRES). Polish tracks get language = pol.
  years      first release year of singles: the MusicBrainz recording, or a recording search (artist and the full title,
             remix included, must agree). Deezer gives the album date, often a later compilation
             (ABBA 1999 instead of 1980), so the earlier year wins.
  comps      singles without an album -> one "Składanka ..." per track (Various Artists, see
             compilation() for the order), stored in
             /music/Składanki/<name>/ with a generated cover.jpg (mosaic of track covers + name).
  playlists  Navidrome smart playlists (.nsp) for decades and genres in /music/Playlists.

Each network step marks tracks it has checked (flexible attributes), so hourly runs only look at
new music. Default is a dry run; --apply writes tags and moves files.
"""
import collections
import difflib
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

try:  # under beets the plugin directory is the beetsplug package
    from beetsplug import libnorm as ln
except ImportError:  # tests
    import libnorm as ln

from beets import ui
from beets.plugins import BeetsPlugin
from beets.util import MoveOperation, displayable_path

UA = "homelab-beets/1.0 (+https://github.com/pawellinkshell/homelab)"
MB = "https://musicbrainz.org/ws/2/"
DEEZER = "https://api.deezer.com/"
ACOUSTID_KEY = "1vOwZtEn"  # beets' own AcoustID application key (lookups only)
RINGTONES = "/dzwonki"
ASIDE = "/odlozone"
COMPS_DIR = "Składanki"
VARIOUS = "Various Artists"

# Raw genre (lower case, from MusicBrainz or Deezer) -> short list used for compilations and playlists.
GENRES = [
    ("Disco Polo", r"disco polo|biesiad"),
    ("House", r"house"),
    ("Electronic", r"electro|techno|trance|edm|dubstep|drum and bass|electronic|hardstyle|big room|moombahton"),
    ("Dance", r"dance|eurodance|disco|club"),
    ("Hip-Hop", r"hip hop|hip-hop|rap|trap|grime"),
    ("R&B", r"r&b|rnb|soul|funk"),
    ("Latin", r"latin|reggaeton|salsa|bachata|cumbia|brazil|samba"),
    ("Reggae", r"reggae|dancehall|ska"),
    ("Metal", r"metal"),
    ("Rock", r"rock|punk|grunge|alternative|indie"),
    ("Soundtrack", r"soundtrack|film|game|score|musical"),
    ("Folk", r"folk|country|traditional|world|african|balkan"),
    ("Jazz", r"jazz|blues|swing"),
    ("Classical", r"classical|orchestral|opera"),
    ("Pop", r"pop|schlager|chanson|singer"),
]
PL_LETTERS = set("ąćęłńśźżĄĆĘŁŃŚŹŻ")
PL_WORDS = {
    "się", "sie", "nie", "jak", "mnie", "mi", "ty", "ja", "jest", "moja", "mój", "moj", "tylko", "kocham",
    "ciebie", "cię", "cie", "dla", "czy", "już", "juz", "bo", "gdzie", "jesteś", "jestes", "miłość",
    "milosc", "noc", "dziewczyna", "serce", "chcę", "chce", "taka", "mała", "mala", "ona", "oj", "mamo",
    "kochanie", "wszystko", "życie", "zycie", "który", "która", "ale", "bez", "mój", "twoje", "twoja",
}
# Old folders (playlists from folder-playlists.py) that tell the genre or the language.
FOLDER_GENRE = {"disco polo": "Disco Polo"}
FOLDER_POLISH = {"polskie", "disco polo", "dzem"}
MBID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
CLUB = re.compile(r"\b(remix|rmx|mix|edit|bootleg|mash ?up|rework|club|extended|vip)\b", re.I)


# ---------------------------------------------------------------- pure helpers (tested)

def canon_genres(raw):
    """Raw genre names -> ordered, de-duplicated names from GENRES."""
    out = []
    for g in raw:
        g = (g or "").lower()
        name = next((n for n, rx in GENRES if re.search(rx, g)), None)
        if name and name not in out:
            out.append(name)
    return out


def polish(*texts):
    """True when the text is Polish: a Polish letter, or two common Polish words."""
    s = " ".join(t or "" for t in texts)
    if any(c in PL_LETTERS for c in s):
        return True
    words = re.findall(r"[^\W\d_]+", s.lower())
    return sum(w in PL_WORDS for w in words) >= 2


def same_artist(a, b):
    """Some part of one artist credit is (in) the other: 'Manian' ~ 'DJ Manian, Carlprit'."""
    ka = [ln.key(p) for p in ln.SEP.split(a or "") if ln.key(p)]
    kb = [ln.key(p) for p in ln.SEP.split(b or "") if ln.key(p)]
    return any(x == y or (min(len(x), len(y)) >= 4 and (x in y or y in x)) for x in ka for y in kb)


def similar_title(a, b, ratio=0.6):
    x, y = ln.base_title(a), ln.base_title(b)
    if not x or not y:
        return False
    return x == y or difflib.SequenceMatcher(None, x, y).ratio() >= ratio


def credit(artists):
    """MusicBrainz/AcoustID artist list -> display name with join phrases."""
    out = ""
    for i, a in enumerate(artists):
        out += a["name"]
        if i < len(artists) - 1:
            out += a.get("joinphrase") or ", "
    return out


def acoustid_pick(artist, title, results):
    """Best (recording, score) from AcoustID results that agrees with the tags, or None."""
    for res in sorted(results, key=lambda r: -r.get("score", 0)):
        score = res.get("score", 0)
        if score < 0.8:
            break
        for rec in res.get("recordings") or []:
            if not rec.get("title") or not rec.get("artists"):
                continue
            name = credit(rec["artists"])
            if not artist:
                # No artist: the title must agree too, unless it has no words ("6b418dd4…", "19").
                wordless = not re.search(r"[^\W\d_]{3,}", re.sub(r"\b[0-9a-f]{12,}\b", "", title or "", flags=re.I))
                if score >= 0.9 and (wordless or similar_title(title, rec["title"])):
                    return rec, score
            elif same_artist(artist, name) and similar_title(title, rec["title"]):
                return rec, score
    return None


def full_key(title):
    """Title key without "feat." but with the remix part: a 2015 remix is not the 1976 song."""
    return ln.key(ln.FEAT.sub("", re.sub(r"\s*[\(\[](?:feat|ft)\.?[^\)\]]*[\)\]]", "", title or "")))


def first_year(artist, title, recordings):
    """Earliest first-release year of search results that agree with artist and full title."""
    years = [year_of(r.get("first-release-date")) for r in recordings
             if same_artist(artist, credit(r.get("artist-credit") or [])) and full_key(r.get("title")) == full_key(title)]
    return min((y for y in years if y), default=0)


def year_of(date):
    m = re.match(r"(\d{4})", date or "")
    return int(m.group(1)) if m else 0


def compilation(genres, year, is_polish, title, artist=""):
    """Name of the one compilation a single goes to."""
    g = set(genres)
    club = bool(g & {"House", "Electronic"} or CLUB.search(title or ""))
    if "Disco Polo" in g:
        return "Składanka Disco Polo"
    # Polish by artist or old folder only (not by the words) and a club remix: a club track.
    if is_polish and not (club and not polish(artist, title)):
        if g & {"Rock", "Metal"}:
            return "Składanka Polski Rock"
        if "Hip-Hop" in g:
            return "Składanka Polski Hip-Hop"
        if not g or g <= {"Dance", "Pop", "Electronic"} and "Dance" in g:
            return "Składanka Disco Polo"  # Polish dance music without a better genre
        return "Składanka Polska"
    if year and year < 1980:
        return "Składanka Klasyki"
    if year and year < 1990:
        return "Składanka lat 80"
    if year and year < 2000:
        return "Składanka lat 90"
    if "Latin" in g or "Reggae" in g:
        return "Składanka Latino"
    if "Hip-Hop" in g:
        return "Składanka Hip-Hop"
    if g & {"Rock", "Metal"}:
        return "Składanka Rock"
    if "Soundtrack" in g:
        return "Składanka Filmowa"
    if "House" in g:
        return "Składanka House"
    if "Electronic" in g:
        return "Składanka Elektroniczna"
    if club:
        return "Składanka Klubowa"
    if "Dance" in g:
        return "Składanka Taneczna"
    if "R&B" in g:
        return "Składanka R&B"
    if "Pop" in g:
        return "Składanka Pop"
    return "Składanka Różności"


def keep_best(items):
    """(best, others) for copies of one track: lossless, then bitrate, then a match, then length."""
    rank = lambda i: (i.format in ("FLAC", "ALAC"), i.bitrate, bool(i.mb_trackid), i.length)
    best = max(items, key=rank)
    return best, [i for i in items if i is not best]


def exact_copies(items, tolerance=5.0):
    """Groups of copies of the same track (same artist and title, length within `tolerance` s)."""
    groups = collections.defaultdict(list)
    for it in items:
        if it.album and it.track and getattr(it, "album_id", None) is not None:
            continue  # album tracks are not copies
        title = ln.COPY_SUFFIX.sub("", it.title or "")
        groups[(ln.key(ln.SEP.split(it.artist or "")[0]), ln.key(title))].append(it)
    out = []
    for (a, t), its in groups.items():
        if len(its) < 2 or not t or not a:
            continue
        its = sorted(its, key=lambda i: i.length)
        cluster = [its[0]]
        for i in its[1:]:
            if i.length - cluster[0].length <= tolerance:
                cluster.append(i)
            else:
                if len(cluster) > 1:
                    out.append(cluster)
                cluster = [i]
        if len(cluster) > 1:
            out.append(cluster)
    return out


def nsp_rules(decades, genres, minimum=10):
    """{file name: smart playlist} for decades and genres with at least `minimum` tracks."""
    out = {}
    for d, n in sorted(decades.items()):
        if d and n >= minimum:
            label = str(d) if d >= 2000 else f"{d % 100:02d}"
            out[f"Lata {label}.nsp"] = {
                "name": f"Lata {label}",
                "comment": "Inteligentna playlista (HOM-115): rok utworu.",
                "all": [{"inTheRange": {"year": [d, d + 9]}}],
                "sort": "random", "limit": 2000,
            }
    known = {name for name, _ in GENRES}
    for g, n in sorted(genres.items()):
        if n >= minimum and g in known:
            out[f"Gatunek - {g.replace('/', '-')}.nsp"] = {
                "name": f"Gatunek: {g}",
                "comment": "Inteligentna playlista (HOM-115): gatunek.",
                "all": [{"is": {"genre": g}}],
                "sort": "random", "limit": 2000,
            }
    return out


# ---------------------------------------------------------------- network

_last = collections.defaultdict(float)


def get_json(url, gap=0.0, headers=None):
    host = urllib.parse.urlparse(url).netloc
    wait = _last[host] + gap - time.time()
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                _last[host] = time.time()
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {}
            if e.code in (429, 503) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise
    return {}


def mb(path, **params):
    params["fmt"] = "json"
    return get_json(MB + path + "?" + urllib.parse.urlencode(params), gap=1.1)


def dz(path, **params):
    data = get_json(DEEZER + path + ("?" + urllib.parse.urlencode(params) if params else ""), gap=0.12)
    if isinstance(data, dict) and data.get("error"):
        raise RuntimeError(f"deezer: {data['error']}")
    return data


# ---------------------------------------------------------------- steps

def folder_hints(lib_dir):
    """{path: folder name} from the old-folder playlists (.m3u8 in /music/Playlists)."""
    pdir = os.path.join(lib_dir, "Playlists")
    hints = {}
    if not os.path.isdir(pdir):
        return hints
    for f in os.listdir(pdir):
        if not (f.startswith("Folder - ") and f.endswith(".m3u8")):
            continue
        name = f[len("Folder - "):-len(".m3u8")].lower()
        with open(os.path.join(pdir, f), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    hints.setdefault(os.path.normpath(os.path.join(pdir, line)), set()).add(name)
    return hints


def move_out(it, root, apply):
    rel = os.path.relpath(displayable_path(it.path), "/music")
    dest = os.path.join(root, rel)
    print(f"{it.id}\t{it.artist} - {it.title}\t-> {dest}")
    if not apply:
        return
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    if os.path.exists(dest):
        base, ext = os.path.splitext(dest)
        dest = f"{base} ({it.id}){ext}"
    shutil.move(displayable_path(it.path), dest)
    it.remove(delete=False)


def step_aside(lib, apply):
    items = list(lib.items())
    # Singles only: soundtrack albums have short tracks that belong to the album.
    short = [i for i in items if 0 < i.length < ln.SHORT and i.album_id is None]
    for it in short:
        move_out(it, RINGTONES, apply)
    gone = {i.id for i in short}
    copies = 0
    for group in exact_copies([i for i in items if i.id not in gone]):
        best, others = keep_best(group)
        print(f"# zostaje {best.id} {best.artist} - {best.title} ({best.bitrate // 1000} kbps)")
        for it in others:
            copies += 1
            move_out(it, ASIDE, apply)
    print(f"aside: ringtones={len(short)} copies={copies} apply={apply}", file=sys.stderr)


def step_acoustid(lib, apply):
    import acoustid
    todo = [i for i in lib.items("mb_trackid::^$") if not i.get("data_source") and not i.get("acoustid_checked")]
    found = 0
    for it in todo:
        try:
            dur, fp = acoustid.fingerprint_file(displayable_path(it.path))
            res = acoustid.lookup(ACOUSTID_KEY, fp, dur, meta="recordings releasegroups")
            time.sleep(0.35)  # AcoustID: 3 requests / s
        except Exception as e:  # unreadable file or network: try again next run
            print(f"ERR acoustid {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            continue
        if res.get("status") != "ok":  # rate limit or service error: no mark, try again next run
            print(f"ERR acoustid {it.id} {it.artist} - {it.title}: {res.get('error')}", file=sys.stderr)
            continue
        pick = acoustid_pick(it.artist, it.title, res.get("results") or [])
        if pick:
            rec, score = pick
            found += 1
            name = credit(rec["artists"])
            new = {"mb_trackid": rec["id"], "mb_artistid": rec["artists"][0].get("id", ""),
                   "mb_artistids": [a.get("id", "") for a in rec["artists"]],
                   "artists": [a["name"] for a in rec["artists"]], "artist": name, "acoustid_score": round(score, 2)}
            if not it.artist or similar_title(it.title, rec["title"], 0.85):
                new["title"] = rec["title"]
            print(f"{it.id}\t{it.artist} - {it.title}\t-> {name} - {new.get('title', it.title)} ({score:.2f})")
            if apply:
                for k, v in new.items():
                    it[k] = v
                it.try_write()
                it.move(MoveOperation.MOVE)
        if apply:
            it["acoustid_checked"] = int(time.time())
            it.store()
    print(f"acoustid: checked={len(todo)} found={found} apply={apply}", file=sys.stderr)


def mb_meta(it, cache):
    rec = mb(f"recording/{it.mb_trackid}", inc="genres+artist-credits+releases")
    year = year_of(rec.get("first-release-date"))
    raw = [g["name"] for g in sorted(rec.get("genres") or [], key=lambda g: -g.get("count", 0))]
    country = ""
    for ac in (rec.get("artist-credit") or [])[:2]:
        aid = (ac.get("artist") or {}).get("id")
        if not aid:
            continue
        if aid not in cache:
            a = mb(f"artist/{aid}", inc="genres")
            cache[aid] = ([g["name"] for g in sorted(a.get("genres") or [], key=lambda g: -g.get("count", 0))],
                          a.get("country") or "")
        if not raw:
            raw = cache[aid][0]
        country = country or cache[aid][1]
    return year, raw, country


def dz_album(aid, cache):
    if aid not in cache:
        a = dz(f"album/{aid}")
        cache[aid] = (year_of(a.get("release_date")), [g["name"] for g in (a.get("genres") or {}).get("data", [])])
    return cache[aid]


def dz_meta(it, cache):
    """(year, genres) from the Deezer track that matches artist and title, else (0, [])."""
    main = ln.SEP.split(it.artist)[0]
    q = f'artist:"{main}" track:"{ln.FEAT.sub("", ln.REMIX.sub("", it.title)).strip()}"'
    for hit in dz("search", q=q, limit=10).get("data", []):
        if same_artist(it.artist, hit.get("artist", {}).get("name")) and ln.base_title(hit.get("title")) == ln.base_title(it.title):
            return dz_album(hit["album"]["id"], cache)
    return 0, []


def dz_artist_genres(name, cache):
    k = ln.key(name)
    if k in cache:
        return cache[k]
    cache[k] = []
    for a in dz("search/artist", q=name, limit=5).get("data", []):
        if ln.key(a.get("name")) == k:
            for t in dz(f"artist/{a['id']}/top", limit=3).get("data", []):
                cache[k] += [g for g in dz_album(t["album"]["id"], cache.setdefault("albums", {}))[1] if g not in cache[k]]
            break
    return cache[k]


def step_meta(lib, apply, lib_dir="/music"):
    items = list(lib.items())
    hints = folder_hints(lib_dir)
    mb_cache, dz_cache, art_cache = {}, {}, {}
    changed = 0
    plan = {}
    for it in items:
        if it.get("meta_checked"):
            continue
        year, raw, country = 0, [], ""
        try:
            # Other sources (Deezer) keep their own id in mb_trackid; MusicBrainz only for MBIDs.
            if MBID.match(it.mb_trackid or ""):
                year, raw, country = mb_meta(it, mb_cache)
            elif it.get("data_source") == "Deezer" and str(it.mb_trackid).isdigit():
                album = dz(f"track/{it.mb_trackid}").get("album") or {}
                if album.get("id"):
                    year, raw = dz_album(album["id"], dz_cache)
            if (not year or not raw) and it.artist and it.title:
                y2, r2 = dz_meta(it, dz_cache)
                year, raw = year or y2, raw or r2
        except Exception as e:  # network: try again next run
            print(f"ERR meta {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            continue
        folders = hints.get(os.path.normpath(displayable_path(it.path)), set())
        genres = canon_genres([FOLDER_GENRE[f] for f in folders if f in FOLDER_GENRE] + raw)
        pl = country == "PL" or bool(folders & FOLDER_POLISH) or polish(it.artist, it.title)
        plan[it.id] = (it, year, genres, pl)
    # The artist's other tracks fill what is still missing; then Deezer's artist albums.
    by_artist = collections.defaultdict(collections.Counter)
    pl_artist = set()
    for it in items:
        g = plan[it.id][2] if it.id in plan else list(it.genres or [])
        for x in g:
            by_artist[ln.key(it.artist)][x] += 1
        if (plan[it.id][3] if it.id in plan else it.language == "pol"):
            pl_artist.add(ln.key(it.artist))
    for iid, (it, year, genres, pl) in plan.items():
        if not genres and it.artist:
            common = by_artist[ln.key(it.artist)].most_common(2)
            genres = [g for g, _ in common]
            if not genres:
                try:
                    genres = canon_genres(dz_artist_genres(ln.SEP.split(it.artist)[0], art_cache))
                except Exception as e:
                    print(f"ERR artist {it.artist}: {e}", file=sys.stderr)
        pl = pl or (ln.key(it.artist) in pl_artist and bool(it.artist))
        new = {}
        if year and not it.year:
            new["year"] = year
        if genres and list(it.genres or []) != genres[:3]:
            new["genres"] = genres[:3]
        if pl and it.language != "pol":
            new["language"] = "pol"
        if new:
            changed += 1
            print(f"{it.id}\t{it.artist} - {it.title}\t{new}")
        if apply:
            for k, v in new.items():
                it[k] = v
            if new:
                it.try_write()
            it["meta_checked"] = int(time.time())
            it.store()
    print(f"meta: checked={len(plan)} changed={changed} apply={apply}", file=sys.stderr)


def step_years(lib, apply):
    # Album tracks keep the album's year; singles get the year the recording first came out.
    todo = [i for i in lib.items() if i.album_id is None and i.artist and i.title and not i.get("year_checked")]
    changed = 0
    for it in todo:
        t = ln.FEAT.sub("", it.title).replace('"', "")
        a = ln.SEP.split(it.artist)[0].replace('"', "")
        try:
            if MBID.match(it.mb_trackid or ""):
                y = year_of(mb(f"recording/{it.mb_trackid}").get("first-release-date"))
            else:
                recs = mb("recording", query=f'recording:"{t}" AND artist:"{a}"', limit=15).get("recordings", [])
                y = first_year(it.artist, it.title, recs)
        except Exception as e:  # network: try again next run
            print(f"ERR years {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            continue
        if y and (not it.year or y < it.year):
            changed += 1
            print(f"{it.id}\t{it.artist} - {it.title}\tyear {it.year} -> {y}")
            if apply:
                it.year = y
                it.try_write()
        if apply:
            it["year_checked"] = int(time.time())
            it.store()
    print(f"years: checked={len(todo)} changed={changed} apply={apply}", file=sys.stderr)


def wants_compilation(it):
    """Singles without a real album: no album, or the album is the title (single release)."""
    if it.album_id is not None:
        return False
    return not it.album or it.album == it.title or bool(it.get("skladanka"))


def make_cover(path, name, images):
    """Square cover: 2x2 mosaic of track covers (or a plain background) with the name below."""
    import io
    from PIL import Image, ImageDraw, ImageFont
    size = 1000
    im = Image.new("RGB", (size, size), (28, 32, 48))
    tiles = []
    for data in images:
        try:
            tiles.append(Image.open(io.BytesIO(data)).convert("RGB"))
        except Exception:
            continue
        if len(tiles) == 4:
            break
    if len(tiles) == 4:
        for n, t in enumerate(tiles):
            im.paste(t.resize((size // 2, size // 2)), ((n % 2) * size // 2, (n // 2) * size // 2))
    elif tiles:
        im.paste(tiles[0].resize((size, size)))
    d = ImageDraw.Draw(im, "RGBA")
    d.rectangle([0, size * 0.70, size, size], fill=(0, 0, 0, 190))
    try:
        font = ImageFont.truetype("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", 78)
        small = ImageFont.truetype("/usr/share/fonts/dejavu/DejaVuSans.ttf", 44)
    except OSError:
        font = small = ImageFont.load_default(size=70)
    label = name.replace("Składanka ", "")
    d.text((50, size * 0.73), "Składanka", font=small, fill=(220, 220, 220))
    d.text((50, size * 0.80), label, font=font, fill=(255, 255, 255))
    im.save(path, "JPEG", quality=88)


def track_numbers(its, name):
    """{item id: track number}. Members keep their number; new ones are appended in name order,
    so a new single does not renumber (and rewrite) the whole compilation."""
    kept = {i.id: i.track for i in its if i.get("skladanka") == name and i.track}
    used = set(kept.values())
    if len(used) != len(kept):  # duplicate numbers: number everything again
        kept, used = {}, set()
    nxt = max(used, default=0)
    for i in sorted((i for i in its if i.id not in kept), key=lambda i: (ln.key(i.artist), ln.key(i.title))):
        nxt += 1
        kept[i.id] = nxt
    return kept


def step_comps(lib, apply):
    from mediafile import MediaFile
    members = collections.defaultdict(list)
    for it in lib.items():
        if wants_compilation(it):
            name = compilation(list(it.genres or []), it.year, it.language == "pol", it.title, it.artist)
            members[name].append(it)
    changed = 0
    for name, its in sorted(members.items()):
        numbers = track_numbers(its, name)
        its.sort(key=lambda i: numbers[i.id])
        print(f"# {name}: {len(its)}", file=sys.stderr)
        for it in its:
            # No tracktotal: it changes with every new single and would rewrite every file.
            new = {"album": name, "albumartist": VARIOUS, "comp": True, "albumtype": "compilation",
                   "albumtypes": ["compilation"], "track": numbers[it.id], "tracktotal": 0, "disc": 1,
                   "disctotal": 1, "skladanka": name}
            genres = list(it.genres or [])
            if name == "Składanka Disco Polo" and "Disco Polo" not in genres:
                new["genres"] = (["Disco Polo"] + genres)[:3]  # Polish dance music, see compilation()
            new = {k: v for k, v in new.items() if it.get(k) != v}
            if not new:
                continue
            changed += 1
            if apply:
                for k, v in new.items():
                    it[k] = v
                it.try_write()
                it.move(MoveOperation.MOVE)
                it.store()
        cover = os.path.join("/music", COMPS_DIR, name, "cover.jpg")
        if apply and not os.path.exists(cover) and os.path.isdir(os.path.dirname(cover)):
            images = []
            for it in its:
                try:
                    imgs = MediaFile(displayable_path(it.path)).images
                except Exception:
                    imgs = []
                if imgs and imgs[0].data not in images:
                    images.append(imgs[0].data)
                if len(images) == 4:
                    break
            make_cover(cover, name, images)
    # A compilation whose last track moved elsewhere leaves a folder with only cover.jpg.
    root = os.path.join("/music", COMPS_DIR)
    if apply and os.path.isdir(root):
        for d in os.listdir(root):
            path = os.path.join(root, d)
            if d not in members and os.path.isdir(path) and set(os.listdir(path)) <= {"cover.jpg"}:
                shutil.rmtree(path)
                print(f"# usunięty pusty folder: {d}", file=sys.stderr)
    print(f"comps: compilations={len(members)} changed={changed} apply={apply}", file=sys.stderr)


def step_playlists(lib, apply, lib_dir="/music"):
    decades, genres = collections.Counter(), collections.Counter()
    for it in lib.items():
        if it.year:
            decades[it.year // 10 * 10] += 1
        for g in it.genres or []:
            genres[g] += 1
    pdir = os.path.join(lib_dir, "Playlists")
    for fname, rule in nsp_rules(decades, genres).items():
        print(f"{fname}: {json.dumps(rule['all'], ensure_ascii=False)}")
        if apply:
            os.makedirs(pdir, exist_ok=True)
            with open(os.path.join(pdir, fname), "w", encoding="utf-8") as f:
                json.dump(rule, f, ensure_ascii=False, indent=2)


STEPS = ["aside", "acoustid", "meta", "years", "comps", "playlists"]


def run(lib, opts, args):
    steps = args or STEPS
    unknown = set(steps) - set(STEPS)
    if unknown:
        raise ui.UserError(f"unknown step: {', '.join(sorted(unknown))}")
    for s in STEPS:
        if s in steps:
            globals()[f"step_{s}"](lib, opts.apply)


class Enrich(BeetsPlugin):
    def commands(self):
        cmd = ui.Subcommand("enrich", help="ringtones/copies aside, AcoustID, year+genres, compilations (HOM-115)")
        cmd.parser.usage += " [" + "] [".join(STEPS) + "]"
        cmd.parser.add_option("--apply", action="store_true", help="write tags and move files")
        cmd.func = run
        return [cmd]
