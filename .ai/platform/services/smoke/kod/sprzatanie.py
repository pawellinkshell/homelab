#!/usr/bin/env python3
"""Weekly Docker cleanup in CT 101 over `ssh docker` (HOM-249).

Removes images no container uses for at least 7 days, except the rollback image: per
repository that has a container, the newest unused image created before the newest image
in use (the version `app-rollback` / renowacja would go back to). The rollback image also
goes once it has been unused for 7 days (HOM-599): automatic rollback works only within
24 h of a deploy, and an older version can still be pulled from its registry. Then prunes the build
cache unused for 7 days. Docker has no "last used" time, so the first time an image is
seen unused is kept in a state file.

Runs hourly from `homelab-sprzatanie.timer` in CT 103 (HOM-1584: weekly was too rare, the disk
grew ~8 GB in a day); a run with nothing 7 days unused removes nothing. When `df /` is at or
over `--prog` (85 %), the 7-day wait is dropped for that run and the whole build cache goes;
the rollback image keeps its 7 days either way. `--teraz` ignores both waits and keeps every
rollback image (one-off reclaim), `--sucho` only prints.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys

STATE = "/var/lib/homelab-sprzatanie/stan.json"
WAIT_DAYS = 7
PROG = 85  # HOM-1584: df use% that drops the 7-day wait (df shows ~4 points over the panel's 85 % alarm)
ROLLBACK_DAYS = 7  # HOM-599: rollback image kept this long after it was first seen unused
# The timer fires a few seconds either side of the hour: one hour of slack so "7 days"
# means the run a week after the image was first seen, not one more run later.
SLACK = dt.timedelta(hours=1)
BACKUP_WINDOW = (dt.time(1, 30), dt.time(5, 0))  # same window renowacja skips


# HOM-625: CT 101 alias; "docker-op" = the closed-list key (ct101-op), "docker" = the full key.
HOST = os.environ.get("SPRZATANIE_SSH_HOST", "docker")


def op():
    return HOST.endswith("-op")


def ssh(cmd, timeout=600):
    r = subprocess.run(["ssh", HOST, cmd], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"ssh {HOST} {cmd!r}: {r.stderr.strip()[:300]}")
    return r.stdout


def used_and_images():
    """(image ids of all containers, `docker image inspect` dicts) in CT 101."""
    if op():
        data = json.loads(ssh("obrazy"))
        return set(data["used"]), data["images"]
    used = set(ssh("docker ps -aq --no-trunc | xargs -r docker inspect -f '{{.Image}}'").split())
    ids = sorted(set(ssh("docker image ls -q --no-trunc").split()))
    return used, (json.loads(ssh("docker image inspect " + " ".join(ids))) if ids else [])


def prune_cache(all_):
    if op():
        return ssh("cache-prune wszystko" if all_ else "cache-prune")
    return ssh("docker builder prune -af" if all_ else f"docker builder prune -af --filter until={WAIT_DAYS * 24}h")


def repo_of(img):
    # With the containerd image store, RepoTags may hold "repo@sha256:…" for digest pulls.
    for ref in (img.get("RepoTags") or []) + (img.get("RepoDigests") or []):
        ref = ref.split("@", 1)[0]
        name, _, tag = ref.rpartition(":")
        return name if name and "/" not in tag else ref
    return None


def plan(images, used_ids, first_unused, now, wait_days=WAIT_DAYS, rollback_days=ROLLBACK_DAYS):
    """Return (remove, keep_rollback): lists of image dicts.

    images: `docker image inspect` dicts; used_ids: image ids of all containers (any state);
    first_unused: id -> ISO time the image was first seen unused (None = ignore the wait,
    keep every rollback image). A rollback image unused for `rollback_days` is removed too.
    """
    newest_used = {}
    for img in images:
        r = repo_of(img)
        if img["Id"] in used_ids and r:
            if r not in newest_used or img["Created"] > newest_used[r]:
                newest_used[r] = img["Created"]
    rollback = {}
    for img in images:
        r = repo_of(img)
        if img["Id"] in used_ids or r not in newest_used:
            continue
        if img["Created"] < newest_used[r] and (r not in rollback
                                                or img["Created"] > rollback[r]["Created"]):
            rollback[r] = img
    if first_unused is not None:
        rollback = {r: i for r, i in rollback.items()
                    if not first_unused.get(i["Id"])
                    or now - dt.datetime.fromisoformat(first_unused[i["Id"]]) < dt.timedelta(days=rollback_days) - SLACK}
    keep = {i["Id"] for i in rollback.values()}
    remove = []
    for img in images:
        if img["Id"] in used_ids or img["Id"] in keep:
            continue
        # HOM-1990: pre_deploy_dump.py keeps and removes these tags itself
        if any(re.search(r":lkg(-|$)", t) for t in img.get("RepoTags") or []):
            continue
        if first_unused is not None:
            seen = first_unused.get(img["Id"])
            if not seen or now - dt.datetime.fromisoformat(seen) < dt.timedelta(days=wait_days) - SLACK:
                continue
        remove.append(img)
    return remove, list(rollback.values())


def update_state(state, images, used_ids, now):
    """Remember when each image was first seen unused; forget used or gone ones."""
    ids = {i["Id"] for i in images}
    out = {k: v for k, v in state.items() if k in ids and k not in used_ids}
    for i in images:
        if i["Id"] not in used_ids:
            out.setdefault(i["Id"], now.isoformat(timespec="seconds"))
    return out


def label(img):
    tags = img.get("RepoTags") or []
    name = tags[0] if tags else f"{repo_of(img) or '<brak>'}@{img['Id'][7:19]}"
    size = f"{img['Size'] / 1e9:.2f}" if img.get("Size") is not None else "?"  # ct101-op obrazy has no Size
    return f"{name} ({size} GB, {img['Created'][:10]})"


def rm_args(img):
    # Every tag at once, so a multi-tag image goes in one call; untagged images by id.
    # Digest refs ("repo@sha256:…") vanish with the last tag, so they are left out.
    return [t for t in img.get("RepoTags") or [] if "@" not in t] or [img["Id"]]


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(path, data):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def disk():
    if op():
        return (ssh("df").strip().splitlines() or [""])[-1].split()
    return ssh("df -h --output=pcent,avail / | tail -1").split()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--teraz", action="store_true", help="ignore the 7-day wait")
    ap.add_argument("--sucho", action="store_true", help="dry run: print the plan only")
    ap.add_argument("--prog", type=int, default=PROG, help="df use%% that drops the 7-day wait")
    ap.add_argument("--stan", default=STATE)
    a = ap.parse_args(argv)
    now = dt.datetime.now()
    if not a.teraz and BACKUP_WINDOW[0] <= now.time() < BACKUP_WINDOW[1]:
        print("okno backupu, pomijam")
        return 0
    used, images = used_and_images()
    state = update_state(load(a.stan), images, used, now)
    before = disk()
    print("przed: dysk " + " wolne ".join(before))
    full = a.teraz or int(before[0].rstrip("%")) >= a.prog
    if full and not a.teraz:
        print(f"dysk {before[0]} >= próg {a.prog}%: bez czekania 7 dni, obraz do wycofania zostaje jak zwykle")
    remove, keep = plan(images, used, None if a.teraz else state, now, wait_days=0 if full else WAIT_DAYS)
    for img in keep:
        print(f"zostaje do wycofania: {label(img)}")
    for img in remove:
        print(f"{'usunąłbym' if a.sucho else 'usuwam'}: {label(img)}")
    if a.sucho:
        return 0
    errors = 0
    for img in remove:
        try:
            ssh(("usun-obraz " if op() else "docker image rm ") + " ".join(rm_args(img)))
            state.pop(img["Id"], None)
        except RuntimeError as e:  # e.g. a container started from it meanwhile
            errors += 1
            print(f"nie usunięto {label(img)}: {e}", file=sys.stderr)
    print((prune_cache(full).strip().splitlines() or [""])[-1])
    save(a.stan, state)
    print("po: dysk " + " wolne ".join(disk()))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
