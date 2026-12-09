"""beets plugin `recordings` (HOM-189): music the owner records from Spotify with Resona.

Resona (Windows, records the Spotify app's own audio output) writes one FLAC per track with the
exact Spotify tags (album, track/disc number, date, ISRC, label as ORGANIZATION, BPM, key, genre,
640 px cover, ENCODER=Resona x.y) and sometimes a synced-lyrics `.lrc` next to it.
These tags are better than any guess, so recordings take their own path through the inbox loop:

  stage    (before import) the same track recorded twice ("X.flac" + "X (2).flac", same ISRC, often with
           different track numbers) keeps one file, the longest; the others go to /odlozone/duplikaty-nagran.
           Then every recording anywhere in /inbox -> /inbox/nagrania/<album artist>/<album>/:
           the .lrc goes into the LYRICS tag (then to /odlozone/lrc), ORGANIZATION is copied to LABEL,
           the embedded cover is saved as cover.jpg (fetchart takes it for the album), a disc number
           above the disc total raises the total. Other music outside albumy/ and single/ moves to single/.
  (import) inbox-loop.sh imports each album folder as is (-A, data_source=Spotify).
  merge    (after import) a later track of an album makes a second album with the same name: its tracks
           join the first one (beets' duplicate_action merge never runs for -A imports). The same track
           recorded twice: the better file stays, the other goes to /odlozone.
  tidy     (after import) Spotify titles "Title - X Remix" -> "Title (X Remix)" like the rest of the
           library, "- Remastered 2011" is dropped; the original stays in the field spotify_title.
           A worse copy of the same track (MP3 single, or the same album) goes to /odlozone and
           .m3u8 playlists in /music/Playlists point to the recording instead.

Album tracks are skipped by the single-only steps (ringtones, years, compilations, Discogs year),
and data_source keeps AcoustID from renaming them. Default is a dry run; --apply changes files.
"""
import os
import re
import shutil
import sys

try:  # under beets the plugin directory is the beetsplug package
    from beetsplug import enrich as en
    from beetsplug import libnorm as ln
except ImportError:  # tests
    import enrich as en
    import libnorm as ln

from beets import ui
from beets.plugins import BeetsPlugin
from beets.util import MoveOperation, displayable_path

INBOX = "/inbox"
STAGE = "/inbox/nagrania"
SOURCE = "Spotify"
RECORDER = re.compile(r"^resona\b", re.I)
AUDIO = (".flac", ".mp3", ".m4a", ".ogg", ".opus", ".wav", ".wma")
KEEP_DIRS = ("albumy", "single", "nagrania")
# Suffix after " - " in a Spotify title that is a version, not part of the name.
VERSION = re.compile(
    r"\b(remix|mix|edit|version|rework|bootleg|dub|vip|live|acoustic|akustycznie|instrumental|mono|stereo|"
    r"demo|unplugged|extended|radio|from|z filmu|bonus|cover|re-?recorded|remake|session)\b", re.I)
REMASTER = re.compile(r"^(\d{4} )?remaster(ed)?( \d{4})?( version)?$|^\d{4} remaster(ed)?", re.I)


def tidy_title(title):
    """Spotify "Title - X Remix - 2011 Remaster" -> "Title (X Remix)"; other " - " parts stay."""
    parts = (title or "").split(" - ")
    out = parts[0]
    for p in parts[1:]:
        s = p.strip()
        if REMASTER.match(s):
            continue
        if VERSION.search(s) and not s.startswith("("):
            out += f" ({s})"
        else:
            out += f" - {p}"
    return out


def safe(name):
    """A folder name from a tag: no path separators, no names Windows or the shell trip over."""
    s = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", (name or "").strip()).strip(" .")
    return s[:120] or "_"


def is_recording(mf):
    return bool(RECORDER.match(str(getattr(mf, "encoder", "") or "")))


def organization(mf):
    """ORGANIZATION (Vorbis comment) or TPUB; MediaFile maps neither to label for FLAC."""
    tags = getattr(getattr(mf, "mgfile", None), "tags", None)
    if tags is None:
        return ""
    for k in ("organization", "ORGANIZATION"):
        try:
            v = tags.get(k)
        except Exception:
            v = None
        if v:
            return str(v[0] if isinstance(v, list) else v)
    return ""


def unique(path):
    base, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(path):
        path = f"{base} ({n}){ext}"
        n += 1
    return path


def walk_audio(inbox, skip):
    for dp, dirs, files in os.walk(inbox):
        dirs[:] = [d for d in dirs if os.path.join(dp, d) not in skip and not d.startswith(".")]
        for f in sorted(files):
            if f.lower().endswith(AUDIO):
                yield os.path.join(dp, f)


def tag_count(mf):
    try:
        return len([k for k in mf.mgfile.tags.keys()])
    except Exception:
        return 0


def pick_copies(recordings, tolerance=5.0):
    """The same track recorded more than once -> keep one. Returns (kept, [(dropped path, kept path)]).

    Copies share the ISRC; Resona may give them different track numbers, so tags are not compared.
    Without an ISRC: same artist and title and a length within `tolerance` seconds.
    The longest copy wins (a cut start or end is the usual fault), then the one with more tags,
    then the shorter path ("X.flac" before "X (2).flac").
    """
    groups = {}
    for path, mf in recordings:
        isrc = (getattr(mf, "isrc", "") or "").strip().upper()
        k = ("isrc", isrc) if isrc else ("tags", ln.key(mf.artist or ""), ln.key(mf.title or ""))
        groups.setdefault(k, []).append((path, mf))
    kept, dropped = [], []
    for k, recs in groups.items():
        rank = sorted(recs, key=lambda r: (-round(r[1].length or 0, 1), -tag_count(r[1]), len(r[0]), r[0]))
        winners = []
        for path, mf in rank:
            best = next((w for w in winners
                         if k[0] == "isrc" or abs((w[1].length or 0) - (mf.length or 0)) <= tolerance), None)
            if best is None:
                winners.append((path, mf))
            else:
                dropped.append((path, best[0]))
        kept.extend(winners)
    kept.sort(key=lambda r: r[0])
    return kept, dropped


def step_stage(apply, inbox=INBOX, stage=STAGE, aside=en.ASIDE, open_file=None):
    """Move recordings to stage/<album artist>/<album>/, everything loose to single/."""
    if open_file is None:
        from mediafile import MediaFile as open_file
    keep = {os.path.join(inbox, d) for d in KEEP_DIRS}
    moved = loose = 0
    emptied = set()
    recordings = []
    for path in list(walk_audio(inbox, {stage})):
        try:
            mf = open_file(path)
        except Exception as e:
            print(f"ERR {path}: {e}", file=sys.stderr)
            continue
        if is_recording(mf):
            recordings.append((path, mf))
            continue
        if os.path.dirname(path) == inbox or not any(path.startswith(k + os.sep) for k in keep):
            dest = unique(os.path.join(inbox, "single", os.path.relpath(path, inbox)))
            print(f"single\t{path}\t-> {dest}")
            loose += 1
            if apply:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.move(path, dest)
                emptied.add(os.path.dirname(path))
    kept, dropped = pick_copies(recordings)
    for path, best in dropped:
        print(f"dup\t{path}\t= {best}")
        if apply:
            for f in (path, os.path.splitext(path)[0] + ".lrc"):
                if os.path.isfile(f):
                    out = unique(os.path.join(aside, "duplikaty-nagran", os.path.relpath(f, inbox)))
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                    shutil.move(f, out)
            emptied.add(os.path.dirname(path))
    for path, mf in kept:
        album_artist = mf.albumartist or mf.artist
        album = mf.album or mf.title
        dest_dir = os.path.join(stage, safe(album_artist), safe(album))
        dest = unique(os.path.join(dest_dir, os.path.basename(path)))
        lrc = os.path.splitext(path)[0] + ".lrc"
        changes = []
        if os.path.isfile(lrc) and not mf.lyrics:
            changes.append("lyrics")
        label = organization(mf)
        if label and not mf.label:
            changes.append("label")
        if (mf.disc or 0) > 1 and (mf.disctotal or 0) < mf.disc:
            changes.append("disctotal")
        print(f"stage\t{path}\t-> {dest}\t{','.join(changes)}")
        moved += 1
        if not apply:
            continue
        if "lyrics" in changes:
            with open(lrc, encoding="utf-8", errors="replace") as f:
                mf.lyrics = f.read().strip()
        if "label" in changes:
            mf.label = label
        if "disctotal" in changes:
            mf.disctotal = mf.disc
        if changes:
            mf.save()
        os.makedirs(dest_dir, exist_ok=True)
        cover = os.path.join(dest_dir, "cover.jpg")
        if mf.art and not os.path.exists(cover):
            with open(cover, "wb") as f:
                f.write(mf.art)
        shutil.move(path, dest)
        if os.path.isfile(lrc):
            out = unique(os.path.join(aside, "lrc", os.path.relpath(lrc, inbox)))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            shutil.move(lrc, out)
        emptied.add(os.path.dirname(path))
    prune_sources(emptied, inbox, keep | {stage})
    print(f"stage: recordings={moved} copies={len(dropped)} loose={loose} apply={apply}", file=sys.stderr)


def prune_sources(dirs, inbox, keep):
    """Remove folders the stage step emptied, up to the inbox; never the inbox or `keep` folders."""
    for d in sorted(dirs, key=len, reverse=True):
        while d != inbox and d not in keep and d.startswith(inbox + os.sep):
            try:
                os.rmdir(d)  # fails if anything is left in it
            except OSError:
                break
            d = os.path.dirname(d)


def clean_stage(stage=STAGE):
    """Album folders left after import hold only the cover.jpg stage wrote: remove them."""
    if not os.path.isdir(stage):
        return
    for dp, _, _ in os.walk(stage, topdown=False):
        if os.listdir(dp) == ["cover.jpg"]:
            os.remove(os.path.join(dp, "cover.jpg"))
        if dp != stage and not os.listdir(dp):
            os.rmdir(dp)


def copy_key(it):
    return ln.key(ln.SEP.split(it.artist or "")[0]), ln.key(ln.COPY_SUFFIX.sub("", it.title or ""))


def replaceable(old, new, tolerance=5.0):
    """old is a copy of the recording new that may go: same track, single or the same album."""
    if old.id == new.id or old.get("data_source") == SOURCE or copy_key(old) != copy_key(new):
        return False
    if abs((old.length or 0) - (new.length or 0)) > tolerance:
        return False
    same_album = bool(old.album) and ln.key(old.album) == ln.key(new.album)
    if old.album_id is not None and not same_album:
        return False  # a track of another release: an album would lose a track
    best, _ = en.keep_best([old, new])
    return best is new


def repoint_playlists(old_path, new_path, pdir="/music/Playlists"):
    """Lines of .m3u/.m3u8 playlists that name old_path name new_path instead (same style)."""
    changed = 0
    if not os.path.isdir(pdir):
        return 0
    for name in sorted(os.listdir(pdir)):
        if not name.lower().endswith((".m3u", ".m3u8")):
            continue
        p = os.path.join(pdir, name)
        with open(p, encoding="utf-8", errors="replace") as f:
            lines = f.read().split("\n")
        out, hit = [], False
        for line in lines:
            s = line.strip()
            if s and not s.startswith("#"):
                full = s if os.path.isabs(s) else os.path.normpath(os.path.join(pdir, s))
                if full == old_path:
                    line = new_path if os.path.isabs(s) else os.path.relpath(new_path, pdir)
                    hit = True
            out.append(line)
        if hit:
            changed += 1
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                f.write("\n".join(out))
            os.replace(tmp, p)
    return changed


def drop_copy(old, new, apply, aside, pdir):
    """old goes to aside; playlists name new first (beets' playlist plugin drops removed items' lines)."""
    print(f"# kopia {old.id} {old.artist} - {old.title} ({old.format}) -> {aside}, zostaje {new.id}")
    if apply:
        repoint_playlists(displayable_path(old.path), displayable_path(new.path), pdir)
    en.move_out(old, aside, apply)


def step_merge(lib, apply, aside=en.ASIDE, pdir="/music/Playlists"):
    """Spotify albums with the same album artist and name become one (the oldest); one file per track."""
    from beets.library import Album

    groups = {}
    for a in lib.albums(f"data_source:{SOURCE}"):
        groups.setdefault((ln.key(a.albumartist), ln.key(a.album)), []).append(a)
    merged = copies = 0
    for albums in groups.values():
        albums.sort(key=lambda a: a.id)
        keep, changed, slots = albums[0], False, {}
        for a in albums:
            if a is not keep:
                print(f"album {a.id} -> {keep.id}\t{keep.albumartist} - {keep.album}")
                merged += 1
                changed = True
            for it in sorted(a.items(), key=lambda i: i.id):
                old = slots.get((it.disc, it.track))
                if old is not None:  # the same track recorded twice
                    best, _ = en.keep_best([old, it])
                    worse = it if best is old else old
                    copies += 1
                    changed = True
                    drop_copy(worse, best, apply, aside, pdir)
                    if worse is it:
                        continue
                slots[(it.disc, it.track)] = it
                if apply and a is not keep:
                    it.album_id = keep.id
                    for k in Album.item_keys:
                        if k in keep:
                            it[k] = keep[k]
                    it.store()
            if apply and a is not keep:
                a.remove(delete=True, with_items=False)
        if apply and changed:
            keep.move(MoveOperation.MOVE)  # paths without the %aunique{} suffix, everything in one folder
            for it in keep.items():
                it.try_write()
    print(f"merge: albums={merged} copies={copies} apply={apply}", file=sys.stderr)


def step_tidy(lib, apply, aside=en.ASIDE, pdir="/music/Playlists"):
    todo = [i for i in lib.items(f"data_source:{SOURCE}") if not i.get("recording_checked")]
    titles = copies = 0
    everything = list(lib.items()) if todo else []
    gone = set()
    for it in todo:
        new_title = tidy_title(it.title)
        if new_title != it.title:
            titles += 1
            print(f"{it.id}\t{it.artist} - {it.title}\t-> {new_title}")
            if apply:
                it["spotify_title"] = it.title
                it.title = new_title
                it.try_write()
                it.move(MoveOperation.MOVE)
        for old in everything:
            if old.id in gone or not replaceable(old, it):
                continue
            copies += 1
            gone.add(old.id)
            drop_copy(old, it, apply, aside, pdir)
        if apply:
            it["recording_checked"] = 1
            it.store()
    print(f"tidy: recordings={len(todo)} titles={titles} copies={copies} apply={apply}", file=sys.stderr)


class RecordingsPlugin(BeetsPlugin):
    def commands(self):
        cmd = ui.Subcommand("recordings", help="Spotify recordings (Resona) in the inbox and library (HOM-189)")
        cmd.parser.add_option("--apply", action="store_true", help="change files (default: dry run)")

        def run(lib, opts, args):
            steps = args or ["stage", "clean", "merge", "tidy"]
            for s in steps:
                if s == "stage":
                    step_stage(opts.apply)
                elif s == "clean":
                    if opts.apply:
                        clean_stage()
                elif s == "merge":
                    step_merge(lib, opts.apply)
                elif s == "tidy":
                    step_tidy(lib, opts.apply)
                else:
                    raise ui.UserError(f"unknown step {s}: stage, clean, merge, tidy")

        cmd.func = run
        return [cmd]
