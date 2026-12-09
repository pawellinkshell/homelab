"""beets plugin `spotify` (HOM-184): the owner's Spotify library -> Navidrome playlists + what is missing.

Input: the Spotify privacy export ("Account data" ZIP) uploaded to /inbox/spotify/ (the ZIP itself or
its unpacked JSON files, newest ZIP wins). Used files:
  YourLibrary.json  tracks[]{artist, album, track, uri}, albums[]{artist, album, uri}
  Playlist*.json    playlists[]{name, items[]{track{trackName, artistName, albumName, trackUri}}}
No audio is downloaded: missing tracks are a shopping list (Bandcamp, Qobuz, 7digital search links).

Matching a Spotify track to the beets library, best first:
  uri      item field spotify_track_id (beets spotify plugin) or isrc equal to the export's (when present)
  exact    artist + title after normalisation: case, accents, punctuation, "feat." part, Spotify
           " - X Remix" written as "(X Remix)", " - Remastered 2011" dropped
  loose    title without any (...) / [...] part, only when the Spotify title has no version part
           (so "Song - Club Mix" never matches plain "Song", but plain "Song" matches "Song (Radio Edit)")
The artist matches when the Spotify (first) artist is one of the item's artists (artist or albumartist,
split on & , feat. x vs.). Several candidates: Spotify recording, then FLAC, then higher bitrate.

Output (rewritten on each run, files only touched when the content changes, so Navidrome sees no churn):
  /music/Playlists/Spotify - <name>.m3u8   one per Spotify playlist, "Spotify - Polubione" for liked
                                            tracks; only tracks in the library, paths relative to the playlist
  /music/Spotify - brakujące.md            report + missing tracks grouped by album, with shop links
  /config/spotify.json                     counts (for a Homepage tile later)
Playlists of an earlier export that are gone from the new one are left alone (listed in the plan).
Default is a dry run; --apply writes.
"""
import collections
import glob
import io
import json
import os
import re
import urllib.parse
import zipfile

try:  # under beets the plugin directory is the beetsplug package
    from beetsplug import libnorm as ln
    from beetsplug import recordings as rc
except ImportError:  # tests
    import libnorm as ln
    import recordings as rc

from beets import ui
from beets.plugins import BeetsPlugin
from beets.util import displayable_path

EXPORT_DIR = "/inbox/spotify"
PLAYLIST_DIR = "/music/Playlists"
REPORT = "/music/Spotify - brakujące.md"
STATS = "/config/spotify.json"
PREFIX = "Spotify - "
LIKED = "Polubione"
BRACKETS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
FEAT_BR = re.compile(r"\s*[\(\[](?:feat|ft|featuring|with)\.?\s[^\)\]]*[\)\]]", re.I)  # "(feat. X)", Spotify "(with X)"
SHOPS = (
    ("Bandcamp", "https://bandcamp.com/search?q="),
    ("Qobuz", "https://www.qobuz.com/pl-pl/search?q="),
    ("7digital", "https://us.7digital.com/search?q="),
)


# ---------------------------------------------------------------- reading the export

def _track(artist, title, album, uri="", isrc=""):
    return {"artist": (artist or "").strip(), "title": (title or "").strip(), "album": (album or "").strip(),
            "uri": (uri or "").strip(), "isrc": (isrc or "").strip().upper()}


def parse_library(data):
    """YourLibrary.json -> (liked tracks, saved albums)."""
    tracks = [_track(t.get("artist"), t.get("track"), t.get("album"), t.get("uri"), t.get("isrc"))
              for t in data.get("tracks") or [] if t.get("track")]
    albums = [{"artist": (a.get("artist") or "").strip(), "album": (a.get("album") or "").strip(),
               "uri": a.get("uri") or ""} for a in data.get("albums") or [] if a.get("album")]
    return tracks, albums


def parse_playlists(data):
    """Playlist*.json -> [(name, [track])]. Podcast episodes and local files are skipped."""
    out = []
    for pl in data.get("playlists") or []:
        items = []
        for it in pl.get("items") or []:
            t = it.get("track") if isinstance(it, dict) else None
            if t and t.get("trackName"):
                items.append(_track(t.get("artistName"), t.get("trackName"), t.get("albumName"),
                                    t.get("trackUri"), t.get("isrc")))
        out.append(((pl.get("name") or "Bez nazwy").strip(), items))
    return out


def _playlist_order(name):
    m = re.search(r"(\d+)", os.path.basename(name))
    return int(m.group(1)) if m else 0


def read_export(src=EXPORT_DIR):
    """{"tracks", "albums", "playlists"} from the newest ZIP in src, else from JSON files under src."""
    files = {}
    zips = sorted(glob.glob(os.path.join(src, "**", "*.zip"), recursive=True), key=os.path.getmtime)
    if zips:
        with zipfile.ZipFile(zips[-1]) as z:
            for n in z.namelist():
                if n.lower().endswith(".json"):
                    files[n] = z.read(n)
    else:
        for p in glob.glob(os.path.join(src, "**", "*.json"), recursive=True):
            with open(p, "rb") as f:
                files[p] = f.read()
    tracks, albums, playlists = [], [], []
    for n in sorted(files, key=lambda n: (_playlist_order(n), n)):
        base = os.path.basename(n)
        if base == "YourLibrary.json":
            tracks, albums = parse_library(json.load(io.BytesIO(files[n])))
        elif re.match(r"Playlist\d*\.json$", base):
            playlists += parse_playlists(json.load(io.BytesIO(files[n])))
    return {"tracks": tracks, "albums": albums, "playlists": playlists}


# ---------------------------------------------------------------- matching

def artist_keys(*names):
    out = set()
    for n in names:
        if not n:
            continue
        out.add(ln.key(n))
        out.update(ln.key(p) for p in ln.SEP.split(n) if p and p.strip())
    out.discard("")
    return out


def title_keys(title):
    """(exact key, loose key, has version part)."""
    t = ln.FEAT.sub("", FEAT_BR.sub("", rc.tidy_title(title or "")))
    loose = ln.key(BRACKETS.sub("", t))
    return ln.key(t), loose, ln.key(t) != loose


def _rank(it):
    return (it.get("data_source") == rc.SOURCE, (it.get("format") or "").upper() == "FLAC", it.get("bitrate") or 0)


class Index:
    def __init__(self, items):
        self.by_uri, self.exact, self.loose = {}, collections.defaultdict(list), collections.defaultdict(list)
        self.albums = set()
        for it in items:
            sid = it.get("spotify_track_id") or ""
            if sid:
                self.by_uri[f"spotify:track:{sid}"] = it
            if it.get("isrc"):
                self.by_uri[f"isrc:{str(it.get('isrc')).upper()}"] = it
            exact, loose, _ = title_keys(it.get("title"))
            # A library title "Song (feat. X)" or "Song (Radio Edit)" also answers to plain "Song".
            for a in artist_keys(it.get("artist"), it.get("albumartist")):
                self.exact[(a, exact)].append(it)
                self.loose[(a, loose)].append(it)
                if it.get("album"):
                    self.albums.add((a, ln.key(it.get("album"))))

    def match(self, t):
        """(item, how) or (None, "")."""
        for k in (t["uri"], f"isrc:{t['isrc']}" if t["isrc"] else ""):
            if k and k in self.by_uri:
                return self.by_uri[k], "uri"
        exact, loose, versioned = title_keys(t["title"])
        main = ln.key(ln.SEP.split(t["artist"])[0]) if t["artist"] else ""
        for a in [main] + sorted(artist_keys(t["artist"]) - {main}):
            if (a, exact) in self.exact:
                return max(self.exact[(a, exact)], key=_rank), "exact"
        if not versioned:
            for a in [main] + sorted(artist_keys(t["artist"]) - {main}):
                if (a, loose) in self.loose:
                    return max(self.loose[(a, loose)], key=_rank), "loose"
        return None, ""

    def has_album(self, a):
        return any((k, ln.key(a["album"])) in self.albums for k in artist_keys(a["artist"]))


# ---------------------------------------------------------------- output

def playlist_name(name, taken):
    base = PREFIX + rc.safe(name)
    out, n = base, 2
    while out.lower() in taken:
        out, n = f"{base} ({n})", n + 1
    taken.add(out.lower())
    return out + ".m3u8"


def m3u(paths, pdir):
    return "#EXTM3U\n" + "".join(os.path.relpath(p, pdir) + "\n" for p in dict.fromkeys(paths))


def shop_links(query):
    q = urllib.parse.quote_plus(query)
    return " · ".join(f"[{name}]({url}{q})" for name, url in SHOPS)


def plan(export, items, pdir=PLAYLIST_DIR):
    """Everything to write, as data: {"playlists": {file: text}, "report": md, "stats": dict}."""
    idx = Index(items)
    lists = [(LIKED, export["tracks"])] + export["playlists"]
    taken, playlists, seen = set(), {}, {}
    stats = {"playlists": 0, "tracks": 0, "present": 0, "missing": 0, "loose": 0,
             "albums": len(export["albums"]), "albums_present": 0}
    pl_rows = []
    for name, tracks in lists:
        if name == LIKED and not tracks:
            continue
        paths, have = [], 0
        for t in tracks:
            key = t["uri"] or (ln.key(t["artist"]), ln.key(t["title"]))
            if key not in seen:
                seen[key] = (t,) + idx.match(t)
            it = seen[key][1]
            if it is not None:
                have += 1
                paths.append(displayable_path(it.path))
        fname = playlist_name(name, taken)
        playlists[fname] = m3u(paths, pdir)
        stats["playlists"] += 1
        pl_rows.append(f"| {name} | {len(tracks)} | {have} | {len(tracks) - have} |")
    missing = collections.defaultdict(list)
    for t, it, how in seen.values():
        stats["tracks"] += 1
        if it is None:
            stats["missing"] += 1
            missing[(t["artist"], t["album"])].append(t["title"])
        else:
            stats["present"] += 1
            stats["loose"] += how == "loose"
    albums_missing = []
    for a in export["albums"]:
        if idx.has_album(a):
            stats["albums_present"] += 1
        else:
            albums_missing.append(a)
    for a in albums_missing:  # a saved album already listed through its tracks is listed once
        missing.setdefault((a["artist"], a["album"]), [])
    return {"playlists": playlists, "report": report(stats, pl_rows, missing, albums_missing), "stats": stats}


def report(stats, pl_rows, missing, albums_missing):
    out = ["# Spotify: co jest w bibliotece, czego brak", "",
           "Plik z wtyczki beets `spotify` (HOM-184), odświeżany po każdym imporcie. "
           "Brakujące utwory pogrupowane po albumach: album zwykle wychodzi taniej niż utwory osobno.", "",
           f"- Utwory (polubione + playlisty, bez powtórzeń): {stats['tracks']}, w bibliotece {stats['present']}"
           f" (w tym przybliżonych: {stats['loose']}), brak {stats['missing']}",
           f"- Zapisane albumy: {stats['albums']}, w bibliotece {stats['albums_present']},"
           f" brak {stats['albums'] - stats['albums_present']}",
           f"- Playlisty w Navidrome: {stats['playlists']} (`{PREFIX}…`)", "",
           "## Playlisty", "", "| Playlista | Utwory | Są | Brak |", "|---|---:|---:|---:|", *pl_rows, ""]
    whole = {(a["artist"], a["album"]) for a in albums_missing}
    out += [f"## Brakuje: {sum(len(v) for v in missing.values())} utworów, {len(missing)} albumów", ""]
    for (artist, album), titles in sorted(missing.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        head = f"{artist} – {album}" if album else f"{artist} (bez albumu)"
        tag = " (zapisany album)" if (artist, album) in whole else ""
        out.append(f"### {head}{tag}")
        out.append(shop_links(f"{artist} {album or (titles[0] if titles else '')}"))
        out += [f"- {t}" for t in sorted(set(titles))]
        out.append("")
    return "\n".join(out)


def write_if_changed(path, text, apply):
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    except FileNotFoundError:
        pass
    if apply:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    return True


def run(items, apply, src=EXPORT_DIR, pdir=PLAYLIST_DIR, report_path=REPORT, stats_path=STATS, log=print):
    if not os.path.isdir(src):
        log(f"# brak eksportu Spotify w {src}")
        return None
    export = read_export(src)
    if not (export["tracks"] or export["albums"] or export["playlists"]):
        log(f"# w {src} nie ma YourLibrary.json ani Playlist*.json")
        return None
    p = plan(export, items, pdir)
    for fname, text in sorted(p["playlists"].items()):
        changed = write_if_changed(os.path.join(pdir, fname), text, apply)
        log(f"{'zapis' if changed else 'bez zmian'}: {fname} ({text.count(chr(10)) - 1} utworów)")
    for old in sorted(glob.glob(os.path.join(glob.escape(pdir), glob.escape(PREFIX) + "*.m3u8"))):
        if os.path.basename(old) not in p["playlists"]:
            log(f"# nie ma jej w eksporcie, zostaje: {os.path.basename(old)}")
    write_if_changed(report_path, p["report"], apply)
    write_if_changed(stats_path, json.dumps(p["stats"], sort_keys=True) + "\n", apply)
    s = p["stats"]
    log(f"# utwory {s['tracks']}: są {s['present']} (przybliżone {s['loose']}), brak {s['missing']}; "
        f"albumy {s['albums']}: są {s['albums_present']}; playlisty {s['playlists']}")
    return p


class SpotifyPlugin(BeetsPlugin):
    def commands(self):
        cmd = ui.Subcommand("spotify", help="Spotify export -> playlists in /music/Playlists + missing list (HOM-184)")
        cmd.parser.add_option("--apply", action="store_true", help="write files (default: plan only)")
        cmd.parser.add_option("--src", default=EXPORT_DIR, help="folder with the export ZIP or JSON files")

        def func(lib, opts, args):
            run(list(lib.items()), opts.apply, src=opts.src, log=ui.print_)

        cmd.func = func
        return [cmd]
