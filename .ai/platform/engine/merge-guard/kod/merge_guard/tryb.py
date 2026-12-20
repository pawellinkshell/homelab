"""The one switch of merge-guard: the fuse `SHADOW_MODE=all` (HOM-855, K7). Standard library only.

No relative imports: .ai/platform/engine/pr-flow/kod/automerge and .ai/platform/engine/pr-flow/kod/pr-powiadomienia load this file
by path, so they read the fuse the same way merge-guard does.

- Default (no fuse): classes A, B and C are live, merge-guard merges A and B itself (through
  .ai/platform/engine/pr-flow/kod/automerge) and follows the class B deploy; class C is merged by the owner.
- `SHADOW_MODE=all` (the env file or the process environment): every class in shadow, merge-guard
  merges nothing and `owns_merge` gives the merge of A and B back to automerge (sessions).
  `SHADOW_MODE=0` stays refused by the dispatcher (shadow.make_effector).
- Read again on every call. The environment file wins over the process environment as a whole:
  once the file exists, a key missing from it is empty (the fuse set in the process environment
  still holds). The staged switches of K3–K6 (`MERGE_GUARD_LIVE_CLASSES`, `MERGE_GUARD_AUTOMERGE`,
  `MERGE_GUARD_K6`, `MERGE_GUARD_GITHUB_REPORT`) are gone: a leftover line is ignored.
- The file path is a required argument everywhere (HOM-823): a test can never fall back to the
  host's /etc/default/merge-guard.
"""
ENV_FILE = "/etc/default/merge-guard"
SHADOW_KEY = "SHADOW_MODE"
FUSE = "all"
CLASSES = ("A", "B", "C")
MERGING = ("A", "B")      # the classes merge-guard merges; never C
ACTIVE = "ACTIVE"
SHADOW = "SHADOW_MODE=all"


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


def fuse_on(env, path):
    """True when SHADOW_MODE=all is set in the file (if it exists) or in the process environment."""
    data = read_env_file(path) if path else None
    found = str((data if data is not None else env).get(SHADOW_KEY) or "").strip().lower()
    return FUSE in (found, str(env.get(SHADOW_KEY) or "").strip().lower())


def live_classes(env, path):
    """(frozenset of live classes, [notes]): every class, or none under the fuse."""
    if fuse_on(env, path):
        return frozenset(), ["SHADOW_MODE=all: bezpiecznik, wszystkie klasy w trybie cienia"]
    return frozenset(CLASSES), []


def merging_classes(env, path):
    """The classes merge-guard merges now: A and B, none under the fuse."""
    return frozenset() if fuse_on(env, path) else frozenset(MERGING)


def owns_merge(klasa, env, path):
    """True when merge-guard merges a PR of `klasa` now, so automerge (sessions) and the PR timer
    step back. Only on the dispatcher's host: the env file must exist there (CT 103). Elsewhere
    (CT 104) automerge reads the K5 marker of merge-guard's checklist comment instead."""
    if path is None or read_env_file(path) is None:
        return False
    return klasa in merging_classes(env, path)


def mode(env, path):
    """`ACTIVE` or `SHADOW_MODE=all`, for the panel, the snapshot and the log."""
    return SHADOW if fuse_on(env, path) else ACTIVE


def class_modes(live):
    """{A: SHADOW|LIVE, ...} for the panel and the snapshot."""
    return {k: "LIVE" if k in live else "SHADOW" for k in CLASSES}


def describe(live):
    """`Klasy A, B, C: LIVE` (Polish, for the panel and the log)."""
    modes = class_modes(live)
    parts = []
    for state in ("LIVE", "SHADOW"):
        names = [k for k in CLASSES if modes[k] == state]
        if names:
            parts.append("%s %s: %s" % ("Klasa" if len(names) == 1 else "Klasy", ", ".join(names), state))
    return " · ".join(parts)


def env_file_path(env):
    """The environment file merge-guard and its panel share (MERGE_GUARD_UI_ENV_FILE for tests)."""
    return env.get("MERGE_GUARD_UI_ENV_FILE") or ENV_FILE


__all__ = ["ENV_FILE", "SHADOW_KEY", "FUSE", "CLASSES", "MERGING", "ACTIVE", "SHADOW", "read_env_file",
           "fuse_on", "live_classes", "merging_classes", "owns_merge", "mode", "class_modes",
           "describe", "env_file_path"]
