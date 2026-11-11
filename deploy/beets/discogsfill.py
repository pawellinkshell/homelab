"""beets plugin `discogsfill` (HOM-118): year, style, label and cover from Discogs.

beet discogsfill [--apply] [query]   (query: beets query, e.g. "artist:Boys"; default: whole library)

Discogs knows club remixes and Polish singles that MusicBrainz, Deezer and iTunes miss. For every track with
artist and title and without `discogs_checked`: a release search (artist + title without the remix part), then
the tracklist of up to MAX_DETAILS candidate releases, oldest first. A release counts only when one of its
tracks has the same title (without the remix part) and the same artist (the track's own artist on
compilations, else the release artist). Bootlegs ("Unofficial Release") are skipped. From the first such release:

  style    its Discogs styles (STYLE tag, max 3). They win over the Essentia guess (analysis.py derive() reads
           `discogs_style`). Genres (short list, enrich.GENRES) only when the track has none or only a guess.
  label    when the track has none (LABEL/TPUB tag).
  year     singles only, when the full title (remix included) agrees and the year is missing or later.
  cover    singles only, when the file has no cover or only the artist photo (extras `covers`). A failed
           download is tried again in the next runs (COVER_TRIES in all).

Each track is checked once (`discogs_checked`), so hourly runs only look at new music. Token: the file
discogs.yaml next to the beets config (`discogs: {user_token: ...}`), never in the repo. Discogs allows 60
authenticated requests a minute. Default is a dry run; --apply writes tags.
"""
import http.client
import os
import re
import sys
import time
import urllib.parse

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

API = "https://api.discogs.com/"
GAP = 1.05  # seconds between requests: 60 a minute
MAX_DETAILS = 3  # release tracklists fetched per track
STYLE_MAX = 3
COVER_TRIES = 3  # runs that try to download a cover before the track counts as checked without it
# What a lookup can raise: connection and HTTP errors (URLError is an OSError), a broken answer (JSON,
# missing fields), Discogs' own error. Anything else is a bug and should stop the run.
NETWORK = (OSError, http.client.HTTPException, ValueError, KeyError, RuntimeError)
NUMBER = re.compile(r"\s*\(\d+\)$")  # "Andre (2)": Discogs tells artists with the same name apart


# ---------------------------------------------------------------- pure helpers (tested)

def clean_name(name):
    """Discogs artist name -> plain name: no "(2)" suffix, no "*" (name variation mark)."""
    return NUMBER.sub("", (name or "").replace("*", "")).strip()


def credit(artists):
    """Discogs artist list -> display name with join phrases ("A & B", "A feat. B")."""
    out = ""
    for i, a in enumerate(artists or []):
        out += clean_name(a.get("anv") or a.get("name"))
        if i < len(artists) - 1:
            join = (a.get("join") or ",").strip()
            out += ", " if join == "," else f" {join} "
    return out


def result_artist(result):
    """Search result title "Artist - Release" -> artist."""
    return clean_name((result.get("title") or "").split(" - ", 1)[0])


def tracks(release):
    """Flat tracklist (index tracks with sub-tracks included)."""
    out = []
    for t in release.get("tracklist") or []:
        out.extend(t.get("sub_tracks") or [])
        if t.get("type_", "track") == "track":
            out.append(t)
    return out


def match_track(artist, title, release):
    """(track, exact) for the track of the release with the same artist and title, or None.
    exact: the full title (remix part included) agrees too."""
    rel_artist = credit(release.get("artists"))
    same = [t for t in tracks(release) if en.same_artist(artist, credit(t.get("artists")) or rel_artist)
            and ln.base_title(t.get("title")) == ln.base_title(title)]
    exact = [t for t in same if en.full_key(t.get("title")) == en.full_key(title)]
    if exact:
        return exact[0], True
    return (same[0], False) if same else None


def candidates(artist, results):
    """Search results that can hold the track (same artist or a compilation), oldest first."""
    ok = [r for r in results if en.same_artist(artist, result_artist(r)) or ln.key(result_artist(r)) == "various"]
    return sorted(ok, key=lambda r: int(r.get("year") or 9999))


def cover_url(release, result):
    """Primary image of the release, else the search thumbnail ("spacer.gif" = no image)."""
    images = release.get("images") or []
    for img in sorted(images, key=lambda i: i.get("type") != "primary"):
        if img.get("uri"):
            return img["uri"]
    url = result.get("cover_image") or ""
    return "" if not url or url.endswith("spacer.gif") else url


def found(release, result, exact):
    """What a verified release gives: {release, styles, genres, label, year, cover}."""
    labels = [clean_name(lab.get("name")) for lab in release.get("labels") or []]
    return {
        "release": release.get("id") or result.get("id"),
        "styles": list(dict.fromkeys(release.get("styles") or result.get("style") or []))[:STYLE_MAX],
        "genres": release.get("genres") or result.get("genre") or [],
        # "Not On Label", also "Not On Label (Coma (11) Self-released)": no real label.
        "label": next((lab for lab in labels if ln.key(lab) and not ln.key(lab).startswith("notonlabel")), ""),
        "year": (release.get("year") or int(result.get("year") or 0)) if exact else 0,
        "cover": cover_url(release, result),
    }


def unofficial(release):
    """Bootlegs ("Unofficial Release") carry made-up labels and years."""
    return any("Unofficial Release" in (f.get("descriptions") or []) for f in release.get("formats") or [])


def pick(artist, title, results, details, max_details=MAX_DETAILS):
    """First verified release among the search results; details(id) fetches a release. None when none agrees."""
    results = [r for r in results if "Unofficial Release" not in (r.get("format") or [])]
    for result in candidates(artist, results)[:max_details]:
        release = details(result["id"])
        if unofficial(release):
            continue
        m = match_track(artist, title, release)
        if m:
            return found(release, result, m[1])
    return None


def changes(it, f):
    """New field values for a track from found(); "cover" (URL) only when the step should embed it."""
    single = it.get("album_id") is None
    new = {"discogs_release": f["release"]}
    style = "; ".join(f["styles"])
    if style:
        new["discogs_style"] = style
        new["style"] = style
    if not list(it.get("genres") or []) or it.get("genre_guess"):
        g = en.canon_genres(f["styles"]) or en.canon_genres(f["genres"])
        if g:
            new.update(genres=g[:3], genre_guess=False, genre_source="discogs")
    if f["label"] and not it.get("label"):
        new["label"] = f["label"]
    if single and f["year"] and (not it.get("year") or f["year"] < it["year"]):
        new["year"] = f["year"]
    if single and f["cover"] and it.get("cover_source") in (None, "", "artist"):
        new["cover"] = f["cover"]
    return {k: v for k, v in new.items() if k == "cover" or it.get(k) != v}


# ---------------------------------------------------------------- network

def token(beetsdir=None):
    import yaml
    path = os.path.join(beetsdir or os.environ.get("BEETSDIR", "/config"), "discogs.yaml")
    try:
        with open(path, encoding="utf-8") as fh:
            return ((yaml.safe_load(fh) or {}).get("discogs") or {}).get("user_token") or ""
    except OSError:
        return ""


def api(tok, path, **params):
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    return en.get_json(url, gap=GAP, headers={"Authorization": f"Discogs token={tok}"})


def lookup(tok, artist, title):
    q = {"type": "release", "artist": ln.SEP.split(artist)[0], "track": ex.search_title(title), "per_page": 25}
    results = api(tok, "database/search", **q).get("results") or []
    return pick(artist, title, results, lambda rid: api(tok, f"releases/{rid}"))


def step_discogs(lib, apply, log, query=()):
    tok = token()
    if not tok:
        raise ui.UserError("no Discogs token: discogs.yaml next to the beets config")
    todo = [i for i in lib.items(list(query)) if i.artist and i.title and not i.get("discogs_checked")]
    hits = changed = 0
    for n, it in enumerate(todo, 1):
        try:
            f = lookup(tok, it.artist, it.title)
        except NETWORK as e:  # try again next run
            print(f"ERR discogs {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
            continue
        new = changes(it, f) if f else {}
        if f:
            hits += 1
        cover = new.pop("cover", "")
        if cover and ex.has_art(it) and it.get("cover_source") != "artist":
            cover = ""  # a cover from the file itself: keep it
        shown = {k: v for k, v in new.items() if k not in ("discogs_release", "discogs_style")}
        if shown or cover:
            changed += 1
            print(f"{it.id}\t{it.artist} - {it.title}\t{shown}{' cover' if cover else ''}")
        if apply:
            for k, v in new.items():
                it[k] = v
            retry = False
            if cover:
                try:
                    ex.embed(log, it, cover)
                    it["cover_source"] = "discogs"
                except Exception as e:  # noqa: BLE001 - download or a broken image: the tags still count
                    print(f"ERR discogs cover {it.id} {it.artist} - {it.title}: {e}", file=sys.stderr)
                    # Without the mark the next runs ask again; after COVER_TRIES the image counts as broken.
                    it["discogs_cover_fails"] = int(it.get("discogs_cover_fails") or 0) + 1
                    retry = it["discogs_cover_fails"] < COVER_TRIES
            if shown:
                it.try_write()
            if not retry:
                it["discogs_checked"] = int(time.time())
            it.store()
        if n % 100 == 0:
            print(f"# discogs {n}/{len(todo)}", file=sys.stderr)
    print(f"discogs: checked={len(todo)} found={hits} changed={changed} apply={apply}", file=sys.stderr)


class DiscogsFill(BeetsPlugin):
    def __init__(self):
        super().__init__()
        from beets.dbcore import types
        self.item_types = {"discogs_checked": types.INTEGER, "discogs_release": types.INTEGER,
                           "discogs_cover_fails": types.INTEGER}

    def commands(self):
        cmd = ui.Subcommand("discogsfill", help="year, style, label, cover from Discogs (HOM-118)")
        cmd.parser.add_option("--apply", action="store_true", help="write tags and covers")
        cmd.func = lambda lib, opts, args: step_discogs(lib, opts.apply, self._log, args)
        return [cmd]

