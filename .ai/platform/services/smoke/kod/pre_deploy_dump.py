#!/usr/bin/env python3
"""Database dump of one compose stack right before its new image migrates the database (HOM-1990).

wdroz.py pipes this file over `ssh docker` to CT 101, or asks ct101-op there (`ssh docker-op zrzut`,
`potwierdz`), which runs its own installed copy: .ai/infra/compute/docker/kod/pre_deploy_dump.py must
stay equal to this file (test_docker.py checks it). It needs Docker and Python only:

    python3 - dump <stack> '[{"service": "db", "files": {"service": "app", "path": "/data"}}]'
    python3 - dump <stack> '[{"service": "app", "kind": "sqlite", "path": "/data/app.db"}]'
    python3 - confirm <stack> <commit>

dump: stops every running service but the PostgreSQL databases, so the database and the files are of
one moment; writes `pg_dump -Fc` and a tar of the files; reads both back; starts what it stopped and
waits until that is up. A stack with SQLite only (HOM-2156): stops just the services that write the
databases and their files, copies each database with its -wal, and checks the copy (integrity_check,
row counts); the original is only read. The last line of the output is JSON (ids and counts, never
contents). Any failure = exit 1, no dump folder, and the caller must not deploy.

confirm: after a green smoke test: the running images and the commit become the last good state.

~/pre-deploy-dumps/<stack>/<id>/ holds db-<service>.dump (SQLite: .sqlite), files-<service>.tar and
meta.json; last-good.json next to them names the commit, the images and the dump to restore. The newest KEEP
dumps stay, and the dump of the last good state stays however old it is: after two failed deploys
in a row the newer dump holds a database that the first one already migrated. An image without
a registry digest (built on the host) gets the tags :lkg-<id> and :lkg; sprzatanie.py skips them.
"""
import datetime
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = os.path.expanduser("~/pre-deploy-dumps")
KEEP = 7
MIN_FREE = 5 * 10**9   # bytes left on the disk of CT 101 at any moment of the dump
STEP_TIMEOUT = 300     # one docker command; wdroz.DUMP_TIMEOUT covers a whole dump
UP_TIMEOUT = 180
NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
ID = re.compile(r"\d{8}T\d{6}Z")
PG = 'exec {} -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
# exact row count of every table, for the comparison after a restore
ROWS_SQL = """SELECT format('%s.%s', table_schema, table_name), (xpath('/row/c/text()', query_to_xml(
 format('SELECT count(*) AS c FROM %I.%I', table_schema, table_name), false, true, '')))[1]::text
 FROM information_schema.tables WHERE table_type = 'BASE TABLE'
 AND table_schema NOT IN ('pg_catalog', 'information_schema') ORDER BY 1"""


class Fail(Exception):
    pass


def run(args, stdin=None):
    try:
        r = subprocess.run(["docker", *args], stdin=stdin or subprocess.DEVNULL, capture_output=True,
                           timeout=STEP_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail(f"docker {args[0]}: {type(e).__name__}") from e
    if r.returncode != 0:
        raise Fail(f"docker {args[0]}: exit {r.returncode}: {r.stderr.decode(errors='replace').strip()[-200:]}")
    return r.stdout.decode(errors="replace")


def save(args, path, stderr=None):
    """Stream the output of a docker command to `path`; its sha256. Stops before the disk is full."""
    digest, end = hashlib.sha256(), time.monotonic() + STEP_TIMEOUT
    with open(path, "wb") as f, subprocess.Popen(["docker", *args], stdin=subprocess.DEVNULL,
                                                 stdout=subprocess.PIPE, stderr=stderr) as p:
        try:
            # shortcut: a command that hangs without output is cut only by wdroz.DUMP_TIMEOUT and the
            # `timeout` in front of pg_dump, until docker cp is seen hanging
            while chunk := p.stdout.read(1 << 20):
                if shutil.disk_usage(ROOT).free < MIN_FREE:
                    raise Fail(f"less than {MIN_FREE // 10**9} GB free in CT 101")
                if time.monotonic() > end:
                    raise Fail(f"docker {args[0]}: no end after {STEP_TIMEOUT} s")
                f.write(chunk)
                digest.update(chunk)
        except BaseException:
            p.kill()
            raise
        if p.wait() != 0:
            raise Fail(f"docker {args[0]}: exit {p.returncode}")
        f.flush()
        os.fsync(f.fileno())
    return digest.hexdigest()


def containers(stack):
    """{service: docker inspect dict} of the compose project."""
    ids = run(["ps", "-aq", "--filter", f"label=com.docker.compose.project={stack}",
               "--filter", "label=com.docker.compose.oneoff=False"]).split()
    if not ids:
        raise Fail(f"no containers of {stack}")
    return {c["Config"]["Labels"]["com.docker.compose.service"]: c for c in json.loads(run(["inspect", *ids]))}


def is_up(c):
    s = c["State"]
    return s["Status"] == "running" and (s.get("Health") or {}).get("Status", "healthy") == "healthy"


def images_of(services):
    return {name: {"image": c["Config"]["Image"], "id": c["Image"]} for name, c in sorted(services.items())}


def tag_local(images, suffix):
    """A pinned image can be pulled again; one built on the host lives only here, so it gets a tag."""
    for i in images.values():
        if "@sha256:" not in i["image"]:
            run(["tag", i["id"], f"{i['image'].rsplit(':', 1)[0]}:{suffix}"])


def read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def write_json(path, data):
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".new", path)


def dump_database(service, container, folder):
    """One verified dump; {sha256, rows}."""
    path = os.path.join(folder, f"db-{service}.dump")
    out = run(["exec", container, "sh", "-c", PG.format("psql -XAt -v ON_ERROR_STOP=1") + ' -c "$1"', "sh", ROWS_SQL])
    rows = {t: int(n) for t, n in (ln.rsplit("|", 1) for ln in out.splitlines() if ln)}
    sha = save(["exec", container, "timeout", str(STEP_TIMEOUT), "sh", "-c", PG.format("pg_dump -Fc")], path)
    with open(path, "rb") as f:
        toc = run(["exec", "-i", container, "pg_restore", "--list"], stdin=f)
    if not rows or toc.count(" TABLE DATA ") < len(rows):
        raise Fail(f"{service}: the dump has {toc.count(' TABLE DATA ')} tables, the database {len(rows)}")
    with open(path, "rb") as f:   # --list reads only the table of contents; this reads all of it
        run(["exec", "-i", container, "pg_restore", "-f", "/dev/null"], stdin=f)
    return {"sha256": sha, "rows": rows}


def copy_file(container, source, path, optional=False):
    """Copy one regular file out of a container, also a stopped one. Only an `optional` file may be missing."""
    with tempfile.TemporaryFile() as err:
        try:
            save(["cp", f"{container}:{source}", "-"], path + ".tar", err)
        except Fail as e:
            err.seek(0)
            why = err.read().decode(errors="replace").strip()[-200:]
            if optional and "Could not find the file" in why:
                os.remove(path + ".tar")
                return
            raise Fail(f"{e}: {why}") from e
    with tarfile.open(path + ".tar") as t:
        member = t.next()
        if member is None or not member.isreg():   # a folder or a link would copy something else
            raise Fail(f"{source}: not a regular file")
        if shutil.disk_usage(ROOT).free < MIN_FREE + member.size:
            raise Fail(f"less than {MIN_FREE // 10**9} GB free in CT 101")
        with t.extractfile(member) as src, open(path, "wb") as f:
            shutil.copyfileobj(src, f)
            f.flush()
            os.fsync(f.fileno())
    os.remove(path + ".tar")


def dump_sqlite(service, container, source, folder):
    """One verified copy of the database of a stopped service, as a single file; {sha256, rows}."""
    path = os.path.join(folder, f"db-{service}.sqlite")
    sides = ("-wal", "-shm", "-journal")   # of a service that did not close its database
    copy_file(container, source, path)
    for side in sides:
        copy_file(container, source + side, path + side, optional=True)
    db = sqlite3.connect(f"file:{path}?mode=rw", uri=True)   # rw: takes the -wal or -journal in; never creates
    try:
        if db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
            raise Fail(f"{service}: the -wal did not go into the copy")
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise Fail(f"{service}: integrity_check of the copy is not ok")
        # a virtual table (full-text index) keeps its rows in shadow tables; integrity_check read those
        tables = [t for (t,) in db.execute("SELECT name FROM pragma_table_list WHERE schema = 'main'"
                                           " AND type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY 1")]
        rows = {}
        for t in tables:
            quoted = t.replace('"', '""')
            rows[t] = db.execute(f'SELECT count(*) FROM "{quoted}"').fetchone()[0]
    finally:
        db.close()
    if not rows:
        raise Fail(f"{service}: no tables in the copy")
    if left := [s for s in sides if os.path.exists(path + s)]:
        raise Fail(f"{service}: the copy still needs {', '.join(left)}")
    with open(path, "rb") as f:
        os.fsync(f.fileno())
        return {"sha256": hashlib.file_digest(f, "sha256").hexdigest(), "rows": rows}


def dump_files(service, container, source, folder):
    """A tar of the files the database points to; {sha256, files}. docker cp also reads a stopped container."""
    path = os.path.join(folder, f"files-{service}.tar")
    sha = save(["cp", f"{container}:{source}", "-"], path)
    with tarfile.open(path) as t:
        return {"sha256": sha, "files": sum(m.isfile() for m in t)}


def start(stack, names):
    """Start the stopped services and wait until they are up."""
    services = containers(stack)
    run(["start", *(services[n]["Id"] for n in names)])
    end = time.monotonic() + UP_TIMEOUT
    while down := sorted(n for n, c in containers(stack).items() if n in names and not is_up(c)):
        if time.monotonic() > end:
            raise Fail(f"not up after the dump: {', '.join(down)}")
        time.sleep(5)


def prune(base, keep):
    """Remove all but the newest KEEP dumps and `keep`, with their image tags."""
    dumps = sorted(d for d in os.listdir(base) if ID.fullmatch(d))
    for old in dumps[:-KEEP]:
        if old == keep:
            continue
        meta = read_json(os.path.join(base, old, "meta.json")) or {"images": {}}
        for i in meta["images"].values():
            if "@sha256:" not in i["image"]:
                # a tag that is already gone is no error
                subprocess.run(["docker", "rmi", f"{i['image'].rsplit(':', 1)[0]}:lkg-{old}"],
                               capture_output=True, timeout=STEP_TIMEOUT)
        shutil.rmtree(os.path.join(base, old))


def dump(base, stack, databases):
    services = containers(stack)
    images = images_of(services)
    kept = {d["service"] for d in databases if d.get("kind") != "sqlite"}
    used = {d["service"] for d in databases} | {d["files"]["service"] for d in databases if "files" in d}
    missing = used - set(services)
    if not databases or missing:
        raise Fail(f"no container of: {', '.join(sorted(missing)) or 'any database'}")
    if shutil.disk_usage(ROOT).free < MIN_FREE:
        raise Fail(f"less than {MIN_FREE // 10**9} GB free in CT 101")
    # with SQLite only, the services that touch neither a database nor its files keep running
    stopped = set(services) - kept if kept else used
    active = [n for n, c in services.items() if n in stopped and c["State"]["Status"] in ("running", "restarting")]
    # a service that was already broken must not block the deploy that repairs it
    healthy = [n for n in active if is_up(services[n])]
    for left in os.listdir(base):   # of a killed run; the lock says that nobody writes it now
        if left.endswith(".part"):
            shutil.rmtree(os.path.join(base, left))
    new = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    part = os.path.join(base, new + ".part")
    os.mkdir(part)
    meta = {"id": new, "images": images, "databases": {}, "files": {}}
    try:
        try:
            if active:
                run(["stop", "-t", "60", *(services[n]["Id"] for n in active)])
            for d in databases:
                service, container = d["service"], services[d["service"]]["Id"]
                meta["databases"][service] = (dump_sqlite(service, container, d["path"], part)
                                              if d.get("kind") == "sqlite" else dump_database(service, container, part))
                if "files" in d:
                    f = d["files"]
                    meta["files"][f["service"]] = dump_files(f["service"], services[f["service"]]["Id"], f["path"], part)
        finally:
            broken = [n for n in active if n not in healthy]
            if broken:
                subprocess.run(["docker", "start", *(services[n]["Id"] for n in broken)],
                               capture_output=True, timeout=STEP_TIMEOUT)
            if healthy:
                start(stack, healthy)
        write_json(os.path.join(part, "meta.json"), meta)
        tag_local(images, f"lkg-{new}")
        os.rename(part, os.path.join(base, new))
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    good_path = os.path.join(base, "last-good.json")
    good = read_json(good_path)
    if good is None:   # the first dump: what runs now is the only good state there is
        good = {"commit": None, "images": images}
        tag_local(images, "lkg")
    if good["images"] != images and not good.get("dump"):
        # other images came in without a dump (a bare `app-deploy`): this database may be migrated
        # already, so it must never be paired with the old commit
        good = {"commit": None, "images": images}
    if good["images"] == images:   # nothing failed since the last green deploy
        good["dump"] = new
        write_json(good_path, good)
    prune(base, good.get("dump"))
    return {"id": new, "restore": good.get("dump"), "commit": good["commit"], "databases": databases,
            "tables": sum(len(d["rows"]) for d in meta["databases"].values()),
            "rows": sum(sum(d["rows"].values()) for d in meta["databases"].values()),
            "files": sum(f["files"] for f in meta["files"].values())}


def confirm(base, stack, commit):
    images = images_of(containers(stack))
    tag_local(images, "lkg")
    write_json(os.path.join(base, "last-good.json"), {"commit": commit, "images": images, "dump": None})
    return {"commit": commit}


def main(argv):
    if len(argv) != 3 or argv[0] not in ("dump", "confirm") or not NAME.fullmatch(argv[1]):
        print("usage: dump <stack> <databases as JSON> | confirm <stack> <commit>", file=sys.stderr)
        return 2
    what, stack, value = argv
    # a cut ssh must not leave the services stopped: finish, or stop through `finally`
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    os.umask(0o077)
    base = os.path.join(ROOT, stack)
    os.makedirs(base, exist_ok=True)
    try:
        with open(os.path.join(base, ".lock"), "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            done = dump(base, stack, json.loads(value)) if what == "dump" else confirm(base, stack, value)
    except (Fail, OSError, ValueError, KeyError, TypeError, tarfile.TarError, sqlite3.Error,
            subprocess.SubprocessError) as e:
        print(f"pre_deploy_dump: {stack}: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    print(json.dumps(done))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
