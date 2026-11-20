#!/usr/bin/env python3
"""Converter for Paperless-ngx (HOM-109): do-konwersji/ -> PDF -> consume/.

Watches the input folder (FileBrowser source "do-konwersji") and, for every file that has
not changed for STABLE_SECONDS:

- .zip: unpacks it in place (inner folders kept, so they become Paperless tags) and keeps
  the archive in oryginaly/; the unpacked files are handled in the next passes,
- types Paperless reads reliably (PDF, images, text, e-mail, old Office, ODF, RTF):
  moved to consume/ unchanged,
- everything else (OOXML that libmagic misdetects, Pages/Numbers/Keynote, EPUB, HTML,
  SVG, Visio, ...): converted to PDF by Gotenberg (LibreOffice; HTML via Chromium);
  the PDF goes to consume/, the original to oryginaly/,
- failures: the file goes to do-konwersji/_bledy/ with a <name>.blad.txt reason file.

Relative subfolders are kept everywhere (consume/<dir>/ -> tags, oryginaly/<dir>/).
Standard library only; runs in the python:3.13-alpine image as uid 1000.
"""
import http.client
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile

IN_DIR = os.environ.get("KONWERTER_IN", "/do-konwersji")
OUT_DIR = os.environ.get("KONWERTER_OUT", "/consume")
ORIG_DIR = os.environ.get("KONWERTER_ORIG", "/oryginaly")
GOTENBERG = os.environ.get("KONWERTER_GOTENBERG", "http://gotenberg:3000").rstrip("/")
STABLE_SECONDS = int(os.environ.get("KONWERTER_STABLE_SECONDS", "60"))
POLL_SECONDS = int(os.environ.get("KONWERTER_POLL_SECONDS", "20"))
HTTP_TIMEOUT = int(os.environ.get("KONWERTER_HTTP_TIMEOUT", "330"))
RETRIES = int(os.environ.get("KONWERTER_RETRIES", "2"))
RETRY_SECONDS = int(os.environ.get("KONWERTER_RETRY_SECONDS", "10"))
# Zip bomb guard: limits for one archive.
ZIP_MAX_BYTES = int(os.environ.get("KONWERTER_ZIP_MAX_BYTES", str(20 * 1024**3)))
ZIP_MAX_FILES = int(os.environ.get("KONWERTER_ZIP_MAX_FILES", "20000"))

# A file that hits a transient error (OSError) this many passes in a row goes to _bledy.
MAX_TRANSIENT = int(os.environ.get("KONWERTER_MAX_TRANSIENT", "10"))

ERR_DIR_NAME = "_bledy"
# consume/ subfolders that are bind-mount sources of other containers (HOM-108): removing one
# leaves that container on a deleted directory, so poczta-odsiew silently stopped dropping
# receipts and mail PDFs. They stay even when empty; their own empty subfolders may go.
KEEP_OUT = frozenset(n for n in os.environ.get("KONWERTER_ZOSTAW", "poczta").split(",") if n)
ERR_SUFFIX = ".blad.txt"

# Paperless 3.4 parsers (get_supported_file_extensions(), checked 2026-11-09), minus OOXML:
# libmagic sometimes returns application/octet-stream for .docx/.xlsx/.pptx (HOM-106 test),
# so those are converted to PDF instead. .md is read as text/plain.
PASSTHROUGH = {
    ".pdf",
    ".bmp", ".gif", ".heic", ".jfif", ".jpe", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp",
    ".txt", ".text", ".csv", ".md",
    ".eml", ".mht", ".mhtml",
    ".doc", ".dot", ".xls", ".xlt", ".ppt", ".pps", ".pot",
    ".odt", ".ods", ".odp", ".odg",
    ".rtf",
}
CHROMIUM = {".html", ".htm"}
# System junk: deleted, never imported.
JUNK_NAMES = {".ds_store", "thumbs.db", "desktop.ini"}


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


def is_junk(name):
    low = name.lower()
    return low in JUNK_NAMES or name.startswith("._")


def unique_path(path):
    """path, or path with ' (2)', ' (3)', ... before the extension if it exists."""
    if not os.path.lexists(path):
        return path
    stem, ext = os.path.splitext(path)
    n = 2
    while os.path.lexists(f"{stem} ({n}){ext}"):
        n += 1
    return f"{stem} ({n}){ext}"


def move(src, dst):
    """Move src to dst (dst made unique, parents created); works across mounts."""
    dst = unique_path(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.move(src, dst)
    return dst


def write_file(dst, data):
    """Write data to a unique dst via a temporary name in the same folder."""
    dst = unique_path(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = os.path.join(os.path.dirname(dst), f".konwerter-{uuid.uuid4().hex}.tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.rename(tmp, dst)
    return dst


# --- Gotenberg ------------------------------------------------------------------------

def multipart(field, filename, data):
    boundary = uuid.uuid4().hex
    safe = filename.replace('"', "_").replace("\r", "_").replace("\n", "_")
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; "
            f"filename=\"{safe}\"\r\nContent-Type: application/octet-stream\r\n\r\n")
    body = head.encode("utf-8") + data + f"\r\n--{boundary}--\r\n".encode()
    return body, f"multipart/form-data; boundary={boundary}"


def to_pdf(path):
    """Return PDF bytes for the file, or raise RuntimeError with a short reason."""
    name = os.path.basename(path)
    ext = os.path.splitext(name)[1].lower()
    with open(path, "rb") as f:
        data = f.read()
    if ext in CHROMIUM:
        url, upload = f"{GOTENBERG}/forms/chromium/convert/html", "index.html"
    else:
        url, upload = f"{GOTENBERG}/forms/libreoffice/convert", "plik" + (ext or ".bin")
    body, ctype = multipart("files", upload, data)
    for attempt in range(1, RETRIES + 2):
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={"Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as r:
                pdf = r.read()
            break
        except urllib.error.HTTPError as e:
            detail = e.read(300).decode("utf-8", "replace").strip()
            # 5xx may be a passing resource problem: retry before giving up.
            if e.code < 500 or attempt > RETRIES:
                raise RuntimeError(f"Gotenberg {e.code}: {detail}") from None
            log(f"Gotenberg {e.code} dla {name}, ponawiam ({attempt}/{RETRIES})")
            time.sleep(RETRY_SECONDS)
        except (urllib.error.URLError, TimeoutError, http.client.HTTPException) as e:
            # Gotenberg down or restarting: keep the file, the next pass retries.
            raise OSError(f"Gotenberg niedostępny: {e}") from None
    if not pdf.startswith(b"%PDF"):
        raise RuntimeError("Gotenberg nie zwrócił PDF-a")
    return pdf


# --- ZIP ------------------------------------------------------------------------------

def zip_name(info):
    """Decoded member name: UTF-8 flag, else UTF-8 (macOS) or CP852 (Polish Windows)."""
    if info.flag_bits & 0x800:
        return info.filename
    raw = info.filename.encode("cp437", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp852", "replace")


def safe_parts(name):
    """Path parts of a member name, or None if it escapes the target or is junk."""
    parts = [p for p in name.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None
    if parts[0] == "__MACOSX" or is_junk(parts[-1]):
        return None
    if parts[0] == ERR_DIR_NAME:
        parts[0] = ERR_DIR_NAME + "-zip"
    return parts


def unpack_zip(path, dest_dir, keep_original):
    """Unpack into dest_dir; return the number of files. Raise RuntimeError on errors.

    keep_original() moves the archive away after unpacking to a staging folder and before
    the files appear in dest_dir: if it fails, nothing is merged and the next pass starts
    again, so an archive is never unpacked twice."""
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise RuntimeError(f"uszkodzone archiwum ZIP: {e}") from None
    with zf:
        members = [i for i in zf.infolist() if not i.is_dir()]
        if any(i.flag_bits & 0x1 for i in members):
            raise RuntimeError("archiwum ZIP z hasłem (rozpakuj je u siebie)")
        if len(members) > ZIP_MAX_FILES:
            raise RuntimeError(f"za dużo plików w archiwum ({len(members)})")
        if sum(i.file_size for i in members) > ZIP_MAX_BYTES:
            raise RuntimeError("archiwum po rozpakowaniu jest za duże")
        bad = zf.testzip()
        if bad:
            raise RuntimeError(f"uszkodzony plik w archiwum: {bad}")
        # Unpack into a hidden staging folder first, then move: a half-unpacked archive
        # never reaches the scanner.
        stage = os.path.join(dest_dir, f".konwerter-zip-{uuid.uuid4().hex}")
        os.makedirs(stage)
        count = 0
        try:
            for info in members:
                parts = safe_parts(zip_name(info))
                if parts is None:
                    continue
                target = unique_path(os.path.join(stage, *parts))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with zf.open(info) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                count += 1
            zf.close()
            keep_original()
            for entry in sorted(os.listdir(stage)):
                merge_into(os.path.join(stage, entry), os.path.join(dest_dir, entry))
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    return count


def merge_into(src, dst):
    """Move src (file or folder) to dst; folders are merged, file names made unique."""
    if os.path.isdir(src) and os.path.isdir(dst):
        for entry in sorted(os.listdir(src)):
            merge_into(os.path.join(src, entry), os.path.join(dst, entry))
        os.rmdir(src)
    else:
        os.rename(src, unique_path(dst))


# --- Scanning -------------------------------------------------------------------------

def fail(path, rel, reason):
    dst = move(path, os.path.join(IN_DIR, ERR_DIR_NAME, rel))
    with open(dst + ERR_SUFFIX, "w", encoding="utf-8") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M')}: {reason}\n")
    log(f"BŁĄD {rel}: {reason}")


# path -> passes in a row that ended with a transient error.
TRANSIENT = {}


def safe_fail(path, rel, reason):
    TRANSIENT.pop(path, None)
    try:
        fail(path, rel, reason)
    except OSError as e:
        log(f"BŁĄD {rel}: {reason}; nie da się przenieść do {ERR_DIR_NAME}: {e}")


def handle(path, rel):
    """Process one stable file. rel = path relative to IN_DIR."""
    name = os.path.basename(path)
    rel_dir = os.path.dirname(rel)
    ext = os.path.splitext(name)[1].lower()
    if is_junk(name):
        os.remove(path)
        return
    if ext == ".zip":
        n = unpack_zip(path, os.path.dirname(path),
                       lambda: move(path, os.path.join(ORIG_DIR, rel)))
        log(f"ZIP {rel}: rozpakowano {n} plików")
    elif ext in PASSTHROUGH:
        move(path, os.path.join(OUT_DIR, rel))
        log(f"bez zmian {rel} -> consume")
    else:
        pdf = to_pdf(path)
        stem = os.path.splitext(name)[0] or name
        out = write_file(os.path.join(OUT_DIR, rel_dir, stem + ".pdf"), pdf)
        move(path, os.path.join(ORIG_DIR, rel))
        log(f"PDF {rel} -> {os.path.relpath(out, OUT_DIR)}")


def scan(seen, now=None):
    """One pass. seen maps path -> (size, mtime) from the previous pass."""
    now = time.time() if now is None else now
    current = {}
    for root, dirs, files in os.walk(IN_DIR):
        if root == IN_DIR:
            dirs[:] = [d for d in dirs if d != ERR_DIR_NAME]
        dirs[:] = [d for d in dirs if not d.startswith(".konwerter-")]
        for name in sorted(files):
            if name.startswith(".konwerter-"):
                continue
            path = os.path.join(root, name)
            try:
                st = os.lstat(path)
            except FileNotFoundError:
                continue
            if not os.path.isfile(path) or os.path.islink(path):
                continue
            sig = (st.st_size, st.st_mtime)
            current[path] = sig
            # Stable = unchanged since the last pass and not modified for STABLE_SECONDS.
            if seen.get(path) != sig or now - st.st_mtime < STABLE_SECONDS:
                continue
            rel = os.path.relpath(path, IN_DIR)
            try:
                handle(path, rel)
                TRANSIENT.pop(path, None)
            except RuntimeError as e:
                safe_fail(path, rel, str(e))
            except OSError as e:
                TRANSIENT[path] = TRANSIENT.get(path, 0) + 1
                if TRANSIENT[path] >= MAX_TRANSIENT:
                    safe_fail(path, rel, f"{e} ({MAX_TRANSIENT} prób)")
                else:
                    log(f"BŁĄD {rel}: {e} (ponowię w następnym przebiegu)")
            except Exception as e:  # anything unexpected for this file: park it, go on
                safe_fail(path, rel, f"{type(e).__name__}: {e}")
            current.pop(path, None)
    remove_empty_dirs(now)
    return current


def remove_empty_dirs(now):
    """Remove empty subfolders untouched for 10 minutes, in the input (except _bledy) and
    in consume/ (Paperless leaves the tag folders behind; KEEP_OUT stays)."""
    for top in (IN_DIR, OUT_DIR):
        # mtimes before any removal: removing a child updates its parent's mtime.
        mtimes = {}
        for root, dirs, files in os.walk(top):
            if root == top and top == IN_DIR:
                dirs[:] = [d for d in dirs if d != ERR_DIR_NAME]
            for d in dirs:
                try:
                    mtimes[os.path.join(root, d)] = os.stat(os.path.join(root, d)).st_mtime
                except OSError:
                    pass
        keep = {os.path.join(OUT_DIR, n) for n in KEEP_OUT} if top == OUT_DIR else set()
        for path in sorted(mtimes, key=len, reverse=True):
            if path in keep:
                continue
            try:
                if now - mtimes[path] > 600 and not os.listdir(path):
                    os.rmdir(path)
            except OSError:
                pass


def main():
    for d in (IN_DIR, OUT_DIR, ORIG_DIR):
        if not os.path.isdir(d):
            log(f"brak katalogu {d}")
            return 1
    log(f"start: {IN_DIR} -> {OUT_DIR}, oryginały {ORIG_DIR}, Gotenberg {GOTENBERG}")
    seen = {}
    while True:
        try:
            seen = scan(seen)
        except Exception as e:  # keep the service alive; the next pass retries
            log(f"BŁĄD przebiegu: {e!r}")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    sys.exit(main())
