"""Which merge classes merge-guard runs live (HOM-819 K3, HOM-821 K4) and merges (HOM-824 K5).
Standard library only.

No relative imports: deploy/claude-usage/pr-powiadomienia loads this file by path, so the old PR
timer and merge-guard read the same switch the same way.

- `MERGE_GUARD_LIVE_CLASSES` (comma list, e.g. `A,B,C`): the classes merge-guard carries out itself
  (checks, reviews, eval; K4 does not merge: A and B are merged by automerge after merge-guard's
  `success`, C by the owner). Empty or unset: every class in shadow mode, as before K3. Only the
  classes in `ALLOWED` count, anything else is ignored and named in `notes`.
- `MERGE_GUARD_AUTOMERGE=1` (K5, HOM-824; default 0): merge-guard merges the live classes A and B
  itself (through scripts/agent/automerge) and follows the class B deploy of homelab-renowacja.
  Its own switch: turning it off gives the merge back to automerge (sessions) and keeps K4.
  Class C is never merged here, whatever the switch says (`owns_merge`).
- `MERGE_GUARD_K6=1` (K6, HOM-832; default 0): the old review path steps back for good: the PR
  timer (deploy/claude-usage/pr-powiadomienia) starts no `pr-review` (a draft is still made ready).
  It holds only while A, B and C are all live and there is no fuse; 0, a missing line or a class
  leaving the live list gives the old starts back at the next timer run.
- `SHADOW_MODE=all` is the fuse: every class in shadow mode, whatever the list says. `SHADOW_MODE=0`
  stays refused by the dispatcher (there is no "everything live").
- Read again on every call. The environment file wins over the process environment as a whole:
  once the file exists, a key missing from it is empty, so removing a class from the file ends the live
  mode of that class at the next tick without a restart (the process still holds the value it started with).
"""
ENV_FILE = "/etc/default/merge-guard"
LIVE_KEY = "MERGE_GUARD_LIVE_CLASSES"
SHADOW_KEY = "SHADOW_MODE"
AUTOMERGE_KEY = "MERGE_GUARD_AUTOMERGE"  # K5 (HOM-824)
K6_KEY = "MERGE_GUARD_K6"                # K6 (HOM-832)
MERGING = ("A", "B")                     # the classes K5 may merge; never C
FUSE = "all"
CLASSES = ("A", "B", "C")
ALLOWED = CLASSES  # K4 (HOM-821): every class may be live


def read_env_file(path):
    """{KEY: value} of a systemd EnvironmentFile, or None when it cannot be read."""
    out = {}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                name, sep, value = line.partition("=")
                if sep:
                    out[name.strip()] = value.strip().strip("\"'")
    except OSError:
        return None
    return out


def settings(env, path=ENV_FILE):
    """{LIVE_KEY, SHADOW_KEY, AUTOMERGE_KEY, K6_KEY} as merge-guard sees them now: the file if it
    exists, else `env`."""
    data = read_env_file(path) if path else None
    source = data if data is not None else env
    keys = (LIVE_KEY, SHADOW_KEY, AUTOMERGE_KEY, K6_KEY)
    return {key: str(source.get(key) or "").strip() for key in keys}


def live_classes(env, path=ENV_FILE):
    """(frozenset of live classes, [notes]). Fails closed: anything unclear is shadow."""
    found = settings(env, path)
    # the fuse holds wherever it is set: the file or the process environment
    if FUSE in (found[SHADOW_KEY].lower(), str(env.get(SHADOW_KEY) or "").strip().lower()):
        return frozenset(), ["SHADOW_MODE=all: bezpiecznik, wszystkie klasy w trybie cienia"]
    wanted = [x.strip().upper() for x in found[LIVE_KEY].replace(";", ",").split(",") if x.strip()]
    live, notes = set(), []
    for klasa in wanted:
        if klasa in ALLOWED:
            live.add(klasa)
        else:
            notes.append("nieznana klasa %r pominięta" % klasa[:10])
    return frozenset(live), notes


def automerge_on(env, path=ENV_FILE):
    """K5: only an explicit MERGE_GUARD_AUTOMERGE=1 (file first, as the live list) and no fuse."""
    found = settings(env, path)
    if FUSE in (found[SHADOW_KEY].lower(), str(env.get(SHADOW_KEY) or "").strip().lower()):
        return False
    return found[AUTOMERGE_KEY] == "1"


def k6_on(env, path=ENV_FILE):
    """K6: only an explicit MERGE_GUARD_K6=1 (file first, as the live list) and no fuse. The old
    review starts step back only while merge-guard runs every class live: anything less (a class in
    shadow, the fuse, an unreadable file) keeps them, so no PR is left without a review."""
    found = settings(env, path)
    if FUSE in (found[SHADOW_KEY].lower(), str(env.get(SHADOW_KEY) or "").strip().lower()):
        return False
    return found[K6_KEY] == "1" and live_classes(env, path)[0] == frozenset(CLASSES)


def merging_classes(env, path=ENV_FILE):
    """K5: the classes merge-guard merges now: live, A or B, and the switch on. Fails closed."""
    if not automerge_on(env, path):
        return frozenset()
    live, _ = live_classes(env, path)
    return frozenset(k for k in live if k in MERGING)


def owns_merge(klasa, env, path=ENV_FILE):
    """True when merge-guard merges a PR of `klasa` now (automerge and the PR timer then step back)."""
    return klasa in merging_classes(env, path)


def class_modes(live):
    """{A: SHADOW|LIVE, ...} for the panel and the snapshot."""
    return {k: "LIVE" if k in live else "SHADOW" for k in CLASSES}


def describe(live):
    """`Klasa C: LIVE · Klasy A, B: SHADOW` (Polish, for the panel and the log)."""
    modes = class_modes(live)
    parts = []
    for mode in ("LIVE", "SHADOW"):
        names = [k for k in CLASSES if modes[k] == mode]
        if names:
            parts.append("%s %s: %s" % ("Klasa" if len(names) == 1 else "Klasy", ", ".join(names), mode))
    return " · ".join(parts)


def env_file_path(env):
    """The environment file merge-guard and its panel share (MERGE_GUARD_UI_ENV_FILE for tests)."""
    return env.get("MERGE_GUARD_UI_ENV_FILE") or ENV_FILE


__all__ = ["ENV_FILE", "LIVE_KEY", "SHADOW_KEY", "AUTOMERGE_KEY", "FUSE", "ALLOWED", "MERGING",
           "live_classes", "class_modes", "describe", "settings", "env_file_path", "automerge_on",
           "merging_classes", "owns_merge", "K6_KEY", "k6_on"]
