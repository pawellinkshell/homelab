#!/usr/bin/env python3
"""Pre-clean music tags before beets matching (HOM-104).

Runs inside the beets container (python3 + mutagen). Default is a dry run that
prints planned changes; --apply writes them. Fixes:
  * URL-encoded values (%20, %5b...) in tags.
  * Polish mojibake (cp1250 read as latin-1: "bêdê" -> "będę").
  * Site junk in artist/title/album: (www.x.pl), [4clubbers.pl], [by_turok], "Official".
  * Missing or placeholder artist/title: parsed from the file name "NN - Artist - Title".
  * Placeholder albums ("Nieznany album", "Unknown", site names) removed.
Usage: preclean.py [--apply] DIR...
"""
import os
import re
import sys
import urllib.parse

import mutagen

EXTS = (".mp3", ".flac", ".m4a", ".ogg", ".wma")
PLACEHOLDER = re.compile(
    r"^\s*(unknown|no artist|nieznany( wykonawca| album.*)?|various|track[\s_-]*\d+|ścieżka \d+|\d+)\s*$",
    re.I,
)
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
]
MOJIBAKE_HINT = set("¹ê³œ¿Ÿæñ¯Œ¥Ê£\x9c\x8c\x9f\xb3")
PL = set("ąęłśżźćńóĄĘŁŚŻŹĆŃÓ")
LEADING_NUM = re.compile(r"^\s*(?:cd\s*\d+\s*)?\d{1,3}(?:\s*[\.\-_)]+\s*|\s+)")


def fix_mojibake(s):
    if not any(c in MOJIBAKE_HINT for c in s):
        return s
    try:
        t = s.encode("latin-1").decode("cp1250")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s
    return t if any(c in PL for c in t) else s


def clean(s):
    if not s:
        return s
    if re.search(r"%[0-9a-fA-F]{2}", s):
        s = urllib.parse.unquote(s)
    s = fix_mojibake(s)
    s = re.sub(r"_+(?=(?:www\.|4clubbers))", " ", s, flags=re.I)
    for rx in JUNK:
        s = rx.sub("", s)
    s = s.replace("_", " ") if s.count("_") >= 2 and " " not in s.strip() else s
    s = re.sub(r"\s{2,}", " ", s).strip(" -–_.,")
    s = re.sub(r"[\(\[]\s*[\)\]]", "", s).strip(" +")
    return s if re.search(r"[^\W\d_]", s) and not s.startswith("/") else ""


def from_filename(path):
    name = os.path.splitext(os.path.basename(path))[0]
    name = clean(name)
    name = LEADING_NUM.sub("", name)
    parts = re.split(r"\s+[-–]+\s+|\s*--\s*|\s+-\s*|\s*-\s+", name, maxsplit=1)
    if len(parts) == 2 and all(p.strip() for p in parts):
        return parts[0].strip(), parts[1].strip()
    return None, name.strip() or None


def plan(path):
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
    artist = new.get("artist", get("artist"))
    title = new.get("title", get("title"))
    album = new.get("album", get("album"))
    fa, ft = from_filename(path)
    if PLACEHOLDER.match(artist or "x") or not artist:
        if fa:
            new["artist"] = fa
            if not title or PLACEHOLDER.match(title) or " - " in title or title == fa:
                new["title"] = ft
    elif fa and " - " in artist and artist.lower().startswith(fa.lower()):
        new["artist"] = fa
        new["title"] = ft
    elif title and " - " in title and title.split(" - ", 1)[0].strip().lower() == artist.strip().lower():
        new["title"] = title.split(" - ", 1)[1].strip()
    if not title or PLACEHOLDER.match(title):
        if ft and "title" not in new:
            new["title"] = ft
    if album and (PLACEHOLDER.match(album) or not clean(album)):
        new["album"] = ""
    aa = new.get("albumartist", get("albumartist"))
    if aa and PLACEHOLDER.match(aa):
        new["albumartist"] = ""
    new = {k: v for k, v in new.items() if v != get(k)}
    return m, new


def main(argv):
    apply = "--apply" in argv
    dirs = [a for a in argv if not a.startswith("--")]
    changed = errors = total = 0
    for d in dirs:
        for dp, _, fs in os.walk(d):
            for f in sorted(fs):
                if not f.lower().endswith(EXTS):
                    continue
                total += 1
                p = os.path.join(dp, f)
                try:
                    m, new = plan(p)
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
