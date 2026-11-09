#!/usr/bin/env python3
"""Pre-clean music tags before beets matching (HOM-104).

Runs inside the beets container (python3 + mutagen). Default is a dry run that
prints planned changes; --apply writes them. Fixes:
  * URL-encoded values (%20, %5b...) in tags.
  * Polish mojibake (cp1250 read as latin-1: "bêdê" -> "będę") and UTF-8 read
    as cp1252 ("MejaÅ¡i" -> "Mejaši").
  * Site junk in artist/title/album: (www.x.pl), [4clubbers.pl], [by_turok], "Official".
  * Video/download junk: "(Oficjalny teledysk)", "( Audio )", "[Full HD]", ".avi".
  * Missing or placeholder artist/title: parsed from the file name "NN - Artist - Title"
    (also "#01.", "( 0)" and "ARTIST-TITLE" without spaces).
  * Rating digits glued to the name ("2Akcent - Gwiazda"): stripped when at least
    5 files and 20% of a folder look like that, so "3OH!3" elsewhere is kept.
  * Placeholder albums ("Nieznany album", "Unknown", site names) removed.
Usage: preclean.py [--apply] DIR...
"""
import os
import re
import sys
import urllib.parse

import mutagen

EXTS = (".mp3", ".flac", ".m4a", ".ogg", ".wma", ".opus")
PLACEHOLDER = re.compile(
    r"^\s*(unknown|no artist|nieznany( wykonawca| album.*)?|various|track[\s_-]*\d+|ścieżka \d+)\s*$",
    re.I,
)
# A title that is only a track number ("01"). Real names made of digits ("1989", "22") stay.
TRACK_NUM = re.compile(r"^\s*\d{1,2}\s*$")
LETTER = re.compile(r"[^\W\d_]")
TLD = r"(?:pl|com|net|ws|info|eu|org|ro|ru|de|fm|tv|biz|us)"
SITE = r"(?:www\.|https?://)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\." + TLD + r"\b"
JUNK = [
    re.compile(r"[\(\[\{]\s*(?:by_\w+|(?:up\s+)?by\s+[^\)\]\}]*|official[^\)\]\}]*|" + SITE + r")[^\)\]\}]*[\)\]\}]", re.I),
    re.compile(r"(?<![a-z0-9])" + SITE, re.I),
    re.compile(r"\b4clubbers\b", re.I),
    re.compile(r"\+\+\s*music-base\S*\s*\+\+", re.I),
    re.compile(r"\s+official(?: video)?\s*$", re.I),
    re.compile(r"\s+pobrano z \S+", re.I),
    re.compile(r"(?<=[\)\]])\s*by\s+\S+$", re.I),
    re.compile(r"[\(\[\{]\s*(?:oficjalny\s+(?:teledysk|klip|video)|official\s+(?:music\s+)?(?:video|audio)"
               r"|audio|download|(?:full\s+)?hd|hq|lyrics?|tekst|video|teledysk)\s*[\)\]\}]", re.I),
    re.compile(r"\s*[-–]?\s*\bofficial\s+(?:music\s+)?video(?:\s+clip)?\b", re.I),
    re.compile(r"\s+nowo(?:ść|sc)\b", re.I),
    re.compile(r"\.(?:avi|mp4|flv|wmv|mkv|webm|mp3|flac|m4a|ogg|wma)$", re.I),
    re.compile(r"(?:\s+!+|!{2,})$"),
]
MOJIBAKE_HINT = set("¹ê³œ¿Ÿæñ¯Œ¥Ê£\x9c\x8c\x9f\xb3")
PL = set("ąęłśżźćńóĄĘŁŚŻŹĆŃÓ")
LEADING_NUM = re.compile(r"^\s*(?:#|\(\s*)?(?:cd\s*\d+\s*)?\d{1,3}(?:\s*[\.\-_)]+\s*|\s+)")
GLUED_NUM = re.compile(r"^\d(?=[^\W\d_])")
# One hyphen without spaces between words: "EDWARD MAYA-THIS IS MY LIFE".
TIGHT_HYPHEN = re.compile(r"(?<=[^\W\d_]{2})-(?=[^\W\d_]{2})")
BRACKETS = re.compile(r"[\(\[][^\)\]]*[\)\]]")
# UTF-8 bytes shown as cp1252/latin-1: lead byte Â-Å + continuation byte.
UTF8_MOJIBAKE = re.compile("[\u00c2-\u00c5][\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192"
                           "\u02c6\u02dc\u2013\u2014\u2018-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122]")


def _utf8_pair(m):
    raw = b""
    for c in m.group():
        try:
            raw += c.encode("cp1252")
        except UnicodeEncodeError:
            raw += c.encode("latin-1")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return m.group()


def fix_mojibake(s):
    s = UTF8_MOJIBAKE.sub(_utf8_pair, s)
    if not any(c in MOJIBAKE_HINT for c in s):
        return s
    try:
        t = s.encode("latin-1").decode("cp1250")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    return t if any(c in PL for c in t) else s


def clean(s):
    """Remove junk. Returns "" only when the value had letters and junk removal left none."""
    if not s:
        return s
    orig = s
    if re.search(r"%[0-9a-fA-F]{2}", s):
        s = urllib.parse.unquote(s)
    s = fix_mojibake(s)
    s = re.sub(r"_+(?=(?:www\.|4clubbers))", " ", s, flags=re.I)
    for rx in JUNK:
        s = rx.sub("", s)
    s = s.replace("_", " ") if "_" in s and " " not in s.strip() else s
    s = re.sub(r"\s{2,}", " ", s).strip(" -–_,")
    s = re.sub(r"(?<!\b[A-Z])(?<!\.)\.$", "", s).lstrip(".").strip(" -–_,")  # keep "Boney M."
    s = re.sub(r"[\(\[]\s*[\)\]]", "", s).strip(" +")
    if s.startswith("/"):
        return ""
    if LETTER.search(s):
        return s
    return "" if LETTER.search(orig) else (s or orig.strip())


def split_name(name):
    """'Artist - Title' or 'ARTIST-TITLE' -> (artist, title); otherwise (None, name)."""
    parts = re.split(r"\s+[-–]+\s+|\s*--\s*|\s+-\s*|\s*-\s+", name, maxsplit=1)
    if not (len(parts) == 2 and all(p.strip() for p in parts)):
        if len(TIGHT_HYPHEN.findall(name)) != 1 or len(TIGHT_HYPHEN.findall(BRACKETS.sub("", name))) != 1:
            return None, name.strip() or None
        parts = TIGHT_HYPHEN.split(name, maxsplit=1)
    a, t = (p.strip() for p in parts)
    return (a.replace("_", " ") if " " not in a else a), (t.replace("_", " ") if " " not in t else t)


def from_filename(path, glued=False):
    name = os.path.splitext(os.path.basename(path))[0]
    if glued:
        name = GLUED_NUM.sub("", name)
    name = clean(name)
    m = LEADING_NUM.match(name)
    # "01 - 1999" -> "1999", but "95-2003" is a name, not a track number.
    if m and name[m.end():] and (LETTER.search(name[m.end():]) or re.search(r"[\s.)]", m.group(0).strip())):
        name = name[m.end():]
    return split_name(name)


def glued_dir(files):
    """True when a folder's names carry glued rating digits ("2Akcent - ...")."""
    n = sum(1 for f in files if GLUED_NUM.match(f))
    return n >= 5 and n * 5 >= len(files)


def plan(path, glued=False):
    m = mutagen.File(path, easy=True)
    if m is None:
        return None, {}
    if m.tags is None:
        m.add_tags()
    t = m.tags
    get = lambda k: (t.get(k) or [""])[0]
    new = {}
    for k in ("artist", "title", "album", "albumartist"):
        v = get(k)
        c = clean(v)
        if c != v:
            new[k] = c
    if glued and GLUED_NUM.match(new.get("artist", get("artist"))):
        new["artist"] = GLUED_NUM.sub("", new.get("artist", get("artist")))
    artist = new.get("artist", get("artist"))
    title = new.get("title", get("title"))
    album = new.get("album", get("album"))
    fa, ft = from_filename(path, glued)
    if PLACEHOLDER.match(artist or "x") or not artist:
        if fa:
            new["artist"] = fa
            if not title or PLACEHOLDER.match(title) or TRACK_NUM.match(title) or " - " in title \
                    or title.lower().startswith(fa.lower()):
                new["title"] = ft
    elif fa and " - " in artist and artist.lower().startswith(fa.lower()):
        new["artist"] = fa
        new["title"] = ft
    elif title and " - " in title and title.split(" - ", 1)[0].strip().lower() == artist.strip().lower():
        new["title"] = title.split(" - ", 1)[1].strip()
    if not title or PLACEHOLDER.match(title) or (TRACK_NUM.match(title) and ft and not TRACK_NUM.match(ft)):
        if ft and "title" not in new:
            new["title"] = ft
    if album and (PLACEHOLDER.match(album) or not clean(album)):
        new["album"] = ""
    aa = new.get("albumartist", get("albumartist"))
    if aa and PLACEHOLDER.match(aa):
        new["albumartist"] = ""
    new = {k: v for k, v in new.items() if v != get(k)}
    return m, new


ARCHIVE_MAGIC = (b"Rar!", b"PK\x03\x04", b"7z\xbc\xaf")


def archive_name(path):
    """New name without the audio extension for an archive posing as audio ("x.rar.mp3"), else None.
    beets reads such a file as MP3 but cannot move it, so every run imported another copy."""
    with open(path, "rb") as f:
        if not f.read(6).startswith(ARCHIVE_MAGIC):
            return None
    root, _ = os.path.splitext(path)
    if os.path.splitext(root)[1].lower() not in (".rar", ".zip", ".7z"):
        root += ".archiwum"
    # Never leave it with the audio extension: if the name is taken, use "x (2).rar", "x (3).rar" ...
    base, ext = os.path.splitext(root)
    new, n = root, 1
    while os.path.exists(new):
        n += 1
        new = f"{base} ({n}){ext}"
    return new


def main(argv):
    apply = "--apply" in argv
    dirs = [a for a in argv if not a.startswith("--")]
    changed = errors = total = 0
    for d in dirs:
        for dp, _, fs in os.walk(d):
            audio = sorted(f for f in fs if f.lower().endswith(EXTS))
            glued = glued_dir(audio)
            for f in audio:
                total += 1
                p = os.path.join(dp, f)
                try:
                    arch = archive_name(p)
                    if arch:
                        print(f"ARCHIVE {p} -> {arch}")
                        if apply:
                            os.rename(p, arch)
                        continue
                    m, new = plan(p, glued)
                except Exception as e:  # noqa: BLE001 - report and continue
                    errors += 1
                    print(f"ERR {p}: {e}")
                    continue
                if not new:
                    continue
                changed += 1
                print(f"{p}: " + "; ".join(f"{k}={v!r}" for k, v in sorted(new.items())))
                if apply:
                    for k, v in new.items():
                        if v:
                            m.tags[k] = v
                        elif k in m.tags:
                            del m.tags[k]
                    m.save()
    print(f"files={total} changed={changed} errors={errors} apply={apply}")


if __name__ == "__main__":
    main(sys.argv[1:])
