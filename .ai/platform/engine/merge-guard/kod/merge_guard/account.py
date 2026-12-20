"""The active Claude account of this host: which plan (Pro, Max) is logged in (HOM-818).

Shared by the panel (web.py) and the dispatcher's checklist comment, so both name the same
account. Reads local files only; no network, no token leaves these functions.
"""
import json
import os

CONFIG_KEY = "CLAUDE_CONFIG_DIR"
ENV_FILE = "/etc/default/merge-guard"
PLANS = {"pro": "Pro", "max": "Max"}


def json_file(path):
    """The JSON object of a file, or None when there is no usable one."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    return data if isinstance(data, dict) else None


def section(data, key):
    value = (data or {}).get(key)
    return value if isinstance(value, dict) else {}


def env_file_value(path, key):
    """`key` of a systemd EnvironmentFile (KEY=VALUE lines), or None."""
    found = None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                name, sep, value = line.strip().partition("=")
                if sep and name.strip() == key:
                    found = value.strip().strip("\"'") or None
    except OSError:
        return None
    return found


def plan_of(credentials, state_file):
    """Pro, Max or unknown: the subscription type of the login, else (a login file without it)
    the organisation type in the session metadata (.claude.json). Only these two fields leave
    this function."""
    data = json_file(credentials)
    if data is None:
        return "unknown"
    kind = section(data, "claudeAiOauth").get("subscriptionType")
    if not kind:
        kind = section(json_file(state_file), "oauthAccount").get("organizationType")
        if isinstance(kind, str):
            kind = kind[len("claude_"):] if kind.startswith("claude_") else kind
    return PLANS.get(kind.lower(), "unknown") if isinstance(kind, str) else "unknown"


def active_plan(env, env_file=ENV_FILE):
    """The plan of the account `CLAUDE_CONFIG_DIR` names (the environment file first, as the
    panel reads it), else of the default `~/.claude` login."""
    home = env.get("HOME") or os.path.expanduser("~")
    directory = env_file_value(env_file, CONFIG_KEY) or env.get(CONFIG_KEY)
    if directory:
        return plan_of(os.path.join(directory, ".credentials.json"),
                       os.path.join(directory, ".claude.json"))
    return plan_of(os.path.join(home, ".claude", ".credentials.json"),
                   os.path.join(home, ".claude.json"))
