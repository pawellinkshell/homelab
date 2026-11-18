"""Disk usage of /opt/<stack> and data dirs under /mnt/crucial (HOM-360).

Runs in a container without network (network_mode: none), with the host dirs mounted read-only
under /host. Writes {"czas", "trwanie_s", "bledy", "rozmiary": {host path: bytes}} to OUT, which
eksporter.py serves as metrics. Bytes = allocated blocks (like `du`), hard links counted once,
never crosses into another filesystem. Never reads file contents.

Totals: every directory of /opt down to depth 1 and of /mnt/crucial down to DEPTH (bind-mount
sources of containers are at most 3 levels below /mnt/crucial). Every INTERVAL seconds, skipping
the backup window 01:00-05:30 local time (vzdump and pxar copies read the same disks).
"""

import json
import os
import stat
import time

HOST = os.environ.get("HOST_ROOT", "/host")
ROOTS = {"/opt": 1, "/mnt/crucial": int(os.environ.get("DEPTH", "4"))}
OUT = os.environ.get("OUT", "/rozmiary/rozmiary.json")
INTERVAL = int(os.environ.get("INTERVAL", str(6 * 3600)))
QUIET = ((1, 0), (5, 30))


def measure(root_host, root_real, depth):
    """Walk root_host; return ({real path: bytes} for dirs at depth <= depth, error count)."""
    totals = {}
    seen = set()
    errors = 0
    try:
        dev = os.lstat(root_host).st_dev
    except OSError:
        return totals, 1

    def walk(path, rel_parts):
        nonlocal errors
        total = 0
        try:
            entries = list(os.scandir(path))
        except OSError:
            errors += 1
            return 0
        for e in entries:
            try:
                st = e.stat(follow_symlinks=False)
            except OSError:
                errors += 1
                continue
            if st.st_dev != dev:
                continue
            if stat.S_ISDIR(st.st_mode):
                total += walk(e.path, rel_parts + [e.name])
                continue
            if st.st_nlink > 1:
                key = (st.st_dev, st.st_ino)
                if key in seen:
                    continue
                seen.add(key)
            total += st.st_blocks * 512
        try:
            total += os.lstat(path).st_blocks * 512
        except OSError:
            pass
        if len(rel_parts) <= depth:
            totals["/".join([root_real] + rel_parts)] = total
        return total

    walk(root_host, [])
    return totals, errors


def run_once():
    start = time.time()
    sizes, errors = {}, 0
    for real, depth in ROOTS.items():
        t, e = measure(HOST + real, real, depth)
        sizes.update(t)
        errors += e
    doc = {"czas": int(time.time()), "trwanie_s": round(time.time() - start, 1), "bledy": errors,
           "rozmiary": sizes}
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, sort_keys=True)
    os.chmod(tmp, 0o644)
    os.replace(tmp, OUT)
    print(f"rozmiary: {len(sizes)} katalogów, {doc['trwanie_s']} s, błędy {errors}", flush=True)


def in_quiet(t=None):
    lt = time.localtime(t)
    hm = (lt.tm_hour, lt.tm_min)
    return QUIET[0] <= hm < QUIET[1]


def main():
    os.nice(19)
    while True:
        if not in_quiet():
            try:
                run_once()
            except OSError as e:  # output not writable: retry on the next slot, do not restart-loop the walk
                print(f"rozmiary: zapis nieudany: {e}", flush=True)
            time.sleep(INTERVAL)
        else:
            time.sleep(600)


if __name__ == "__main__":
    main()
