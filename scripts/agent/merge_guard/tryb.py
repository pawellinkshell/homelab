"""Which merge classes merge-guard runs live (HOM-819, step K3). Standard library only.

No relative imports: deploy/claude-usage/pr-powiadomienia loads this file by path, so the old PR
timer and merge-guard read the same switch the same way.

- `MERGE_GUARD_LIVE_CLASSES` (comma list, e.g. `C`): the classes merge-guard carries out itself.
  Empty or unset: every class in shadow mode, as before K3. Only the classes in `ALLOWED` count
  (K3: `C`; A and B have no merge or deploy executor yet), others are ignored and named in `notes`.
- `SHADOW_MODE=all` is the fuse: every class in shadow mode, whatever the list says. `SHADOW_MODE=0`
  stays refused by the dispatcher (there is no "everything live").
- Read again on every call. The environment file wins over the process environment as a whole:
  once the file exists, a key missing from it is empty, so removing `C` from the file ends the live
  mode at the next tick without a restart (the process still holds the value it started with).
"""
ENV_FILE = "/etc/default/merge-guard"
LIVE_KEY = "MERGE_GUARD_LIVE_CLASSES"
SHADOW_KEY = "SHADOW_MODE"
FUSE = "all"
CLASSES = ("A", "B", "C")
ALLOWED = ("C",)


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
    """{LIVE_KEY, SHADOW_KEY} as merge-guard sees them now: the file if it exists, else `env`."""
    data = read_env_file(path) if path else None
    source = data if data is not None else env
    return {key: str(source.get(key) or "").strip() for key in (LIVE_KEY, SHADOW_KEY)}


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
        elif klasa in CLASSES:
            notes.append("klasa %s: w K3 nie ma wykonawcy (tylko %s), zostaje w cieniu"
                         % (klasa, ", ".join(ALLOWED)))
        else:
            notes.append("nieznana klasa %r pominięta" % klasa[:10])
    return frozenset(live), notes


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


__all__ = ["ENV_FILE", "LIVE_KEY", "SHADOW_KEY", "FUSE", "ALLOWED", "live_classes", "class_modes",
           "describe", "settings", "env_file_path"]
