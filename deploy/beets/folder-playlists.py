#!/usr/bin/env python3
"""One-off (HOM-104): turn the owner's old music folders into playlists.

Before beets, the collection was sorted by hand into folders ("urodzinki", "seszjon", "Disco Polo").
beets moved every file to Artist/Single/Title, so the folders are gone. This script pairs each file in
the pre-beets copy with its file in the library by hashing the MP3 audio after the ID3v2 tag (beets
rewrites tags, not audio) and writes one .m3u8 per folder, paths relative to the playlist.
The beets `playlist` plugin keeps the paths current when beets moves files later.

Usage: folder-playlists.py ORIGINALS LIBRARY PLAYLIST_DIR [--apply] [--min N] [--skip REGEX]
Without --apply it only prints the planned playlists. Stdlib only, runs on the CT 101 host.
"""
import argparse
import collections
import hashlib
import os
import re
import sys

CHUNK = 128 * 1024
PREFIX = "Folder - "


def audio_key(path):
    """sha1 of the first 128 KiB of MP3 audio, after any ID3v2 tags. None for other formats."""
    if not path.lower().endswith(".mp3"):
        return None
    with open(path, "rb") as f:
        off = 0
        while True:
            f.seek(off)
            head = f.read(10)
            if len(head) < 10 or head[:3] != b"ID3":
                break
            size = (head[6] << 21) | (head[7] << 14) | (head[8] << 7) | head[9]
            off += 10 + size + (10 if head[5] & 0x10 else 0)
        f.seek(off)
        data = f.read(CHUNK)
        # Skip zero padding some taggers leave between the tag and the first frame.
        data = data.lstrip(b"\0")
        return hashlib.sha1(data[:CHUNK // 2]).hexdigest() if len(data) > 4096 else None


def walk(root):
    for d, _, files in os.walk(root):
        for f in files:
            yield os.path.join(d, f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("originals")
    ap.add_argument("library")
    ap.add_argument("playlist_dir")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--min", type=int, default=5, help="smallest folder that becomes a playlist")
    ap.add_argument("--skip", default=r"(?i)dzwonk|nieznany album|playlists|^media go|^inkanto|^the witcher"
                                      r"|silent\.hill|figo fagot|brodka|rogucki|neighbors",
                    help="regex for folders that are not playlists: ringtones, junk, folders already"
                         " imported as albums, Media Go (Sony's automatic Artist/Album folders)")
    args = ap.parse_args()

    lib = {}
    for p in walk(args.library):
        if os.path.dirname(p) == os.path.abspath(args.playlist_dir):
            continue
        k = audio_key(p)
        if k:
            lib.setdefault(k, p)
    folders = collections.defaultdict(list)
    missing = collections.Counter()
    for p in sorted(walk(args.originals)):
        k = audio_key(p)
        rel_dir = os.path.relpath(os.path.dirname(p), args.originals)
        if k is None:
            continue
        if k in lib:
            folders[rel_dir].append(lib[k])
        else:
            missing[rel_dir] += 1
    skip = re.compile(args.skip)
    names = collections.Counter(os.path.basename(d) for d in folders)
    for d, paths in sorted(folders.items()):
        base = os.path.basename(d) if d != "." else "Bez folderu"
        name = base if names[base] == 1 else d.replace(os.sep, " - ")
        reason = "skip" if skip.search(d) else ("small" if len(paths) < args.min else "")
        print(f"{reason or 'LIST':5} {len(paths):4} {PREFIX}{name}   <- {d}"
              + (f"  (not found: {missing[d]})" if missing[d] else ""))
        if reason or not args.apply:
            continue
        out = os.path.join(args.playlist_dir, f"{PREFIX}{name}.m3u8".replace("/", "-"))
        with open(out, "w", encoding="utf-8") as f:
            f.write("#EXTM3U\n")
            for p in dict.fromkeys(paths):
                f.write(os.path.relpath(p, args.playlist_dir) + "\n")
    print(f"folders={len(folders)} library_mp3={len(lib)} not_found={sum(missing.values())}", file=sys.stderr)


if __name__ == "__main__":
    main()
