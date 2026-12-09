"""Append-only raw archive for health data (HOM-278).

Layout under the archive root (/mnt/crucial/zdrowie/surowe in CT 101):
    <source>/<YYYY>/<MM>/<YYYY-MM-DD>-<name>.<ext>            first version of a day's file
    <source>/<YYYY>/<MM>/<YYYY-MM-DD>-<name>.v<STAMP>.<ext>   a later, different version
    <source>/eksport/<STAMP>-<original file name>              one-time history exports

Rules: a file is never overwritten or deleted. Writing the same bytes again is a no-op; writing
different bytes for the same day and name adds a new version next to the old one. Files are
written to a temp name and hard-linked into place (link fails if the name exists), then made
read-only. Readers take the newest version of each (day, name) pair (`latest`).
"""
import datetime
import hashlib
import os
import re
import shutil
import tempfile

VERSION_RE = re.compile(r"^(?P<base>\d{4}-\d{2}-\d{2}-[^.]+)(?:\.v(?P<stamp>\d{8}T\d{6}Z))?\.(?P<ext>[a-z0-9]+)$")


def stamp(now=None):
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return now.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _link_new(data, path):
    """Write data to a new file at path. Return False if path already exists."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o444)
        try:
            os.link(tmp, path)
        except FileExistsError:
            return False
        return True
    finally:
        os.unlink(tmp)


def day_dir(root, source, day):
    return os.path.join(root, source, f"{day:%Y}", f"{day:%m}")


def versions(root, source, day, name, ext):
    """All existing versions of (day, name), oldest first."""
    d = day_dir(root, source, day)
    base = f"{day.isoformat()}-{name}"
    try:
        names = os.listdir(d)
    except FileNotFoundError:
        return []
    out = []
    for n in names:
        m = VERSION_RE.match(n)
        if m and m["base"] == base and m["ext"] == ext:
            out.append((m["stamp"] or "", os.path.join(d, n)))
    return [p for _, p in sorted(out)]


def save(root, source, day, name, data, ext="json", now=None):
    """Store data for (source, day, name). Return 'nowy', 'wersja' or 'bez-zmian'."""
    if not re.fullmatch(r"[a-z0-9_]+", name):
        raise ValueError(f"bad name: {name!r}")
    existing = versions(root, source, day, name, ext)
    sha = _sha(data)
    if any(_file_sha(p) == sha for p in existing):
        return "bez-zmian"
    d = day_dir(root, source, day)
    if not existing and _link_new(data, os.path.join(d, f"{day.isoformat()}-{name}.{ext}")):
        return "nowy"
    if _link_new(data, os.path.join(d, f"{day.isoformat()}-{name}.v{stamp(now)}.{ext}")):
        return "wersja"
    return "bez-zmian"   # same second, same name: the other writer won; never overwrite


def save_blob(root, source, rel, data):
    """Store a file under a fixed relative path (e.g. a FIT archive). Never overwrites."""
    path = os.path.join(root, source, rel)
    if os.path.exists(path):
        return "bez-zmian"
    return "nowy" if _link_new(data, path) else "bez-zmian"


def import_export(root, source, src_path, now=None):
    """Copy a one-time history export (e.g. Garmin „Export your data” zip) unchanged."""
    name = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(src_path))
    dest = os.path.join(root, source, "eksport", f"{stamp(now)}-{name}")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    sha = _file_sha(src_path)
    for n in os.listdir(os.path.dirname(dest)):
        p = os.path.join(os.path.dirname(dest), n)
        if os.path.isfile(p) and _file_sha(p) == sha:
            return p, "bez-zmian"
    tmp = dest + ".tmp"
    shutil.copyfile(src_path, tmp)
    os.chmod(tmp, 0o444)
    try:
        os.link(tmp, dest)
    finally:
        os.unlink(tmp)
    return dest, "nowy"


def latest(root, source):
    """Yield (day, name, ext, path) for the newest version of every archived day file."""
    base = os.path.join(root, source)
    best = {}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d != "eksport")
        for n in filenames:
            m = VERSION_RE.match(n)
            if not m:
                continue
            key = (m["base"], m["ext"])
            st = m["stamp"] or ""
            if key not in best or st > best[key][0]:
                best[key] = (st, os.path.join(dirpath, n))
    for (b, ext), (_, path) in sorted(best.items()):
        day = datetime.date.fromisoformat(b[:10])
        yield day, b[11:], ext, path
