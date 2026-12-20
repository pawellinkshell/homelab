#!/usr/bin/env python3
"""Every secret file named in the repo has a row in the secrets registry (HOM-235).

The registry is .ai/platform/services/vaultwarden/kod/README.md (HOM-226): where each secret lives, what it is for,
whether it belongs in the vault. Values are never in the repo, only paths.

A path counts as a secret when it matches SECRET_RE (stack .env and <name>.env files, sekrety/
directories, admin-password files, ~/.config/homelab/<name>, a few /etc files).
The registry must contain the same path text; `~/` and `/home/claude/` are the same.
Test files (test_*.py) and the registry itself are not scanned.

Secret values (HOM-524): VALUE_RULES and secret_values() find token-shaped values in text. The
PreToolUse hook .claude/hooks/sekrety-wychodzace.py uses them to stop outgoing text (PR bodies,
Linear comments) that carries a value; a variable name or a path passes.

Usage: python3 .ai/platform/engine/checks/kod/check_secrets.py   (from the repo root; exit 1 = missing rows)
"""
import re
import subprocess
import sys

REGISTRY = ".ai/platform/services/vaultwarden/kod/README.md"

SECRET_RE = re.compile(
    r"(?:/opt/[a-z0-9-]+/(?:[a-z0-9-]+/)?(?:[a-z0-9-]*\.env|admin-password|eb-private\.pem)(?![\w-]|\.\w)"
    r"|/opt/[a-z0-9-]+/(?:[a-z0-9-]+/)?sekrety/[A-Za-z0-9_./-]*[A-Za-z0-9_]"
    r"|(?:~|/home/claude)/\.config/homelab/[A-Za-z0-9_.-]+"
    r"|/etc/claude-gate/(?:passwd|jev-key)"
    r"|/etc/pve-op/deploy_key(?!\.pub)"
    r"|/etc/caddy/orca-auth\.env"
    r"|/etc/proxmox-backup/[a-z0-9-]+\.env)"
)

# Not secrets, or placeholders in prose and examples.
IGNORED = {
    "~/.config/homelab/automerge-disabled",  # kill switch file, empty
    "~/.config/homelab/handoff-disabled",  # kill switch file, empty
    "~/.config/homelab/pve-pubkey-pin",  # public key pin
    "~/.config/homelab/x",  # example in prose
    "/opt/x/.env",  # example in prose
}
# Paths in text that are not files: scratch copies and traversal examples in tests or docs.
IGNORED_SUFFIXES = (".tmp", ".example")
# Recorded session states (HOM-1633): they name files deleted since, so they are not a source of truth.
HISTORICAL = {".ai/platform/engine/jev/kod/data/sesje_stan.jsonl"}


# Secret values (HOM-524): (rule name, regex). Group 1, when present, is the value itself.
VALUE_RULES = [
    ("github-token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{36,})")),
    ("github-pat", re.compile(r"\b(github_pat_[A-Za-z0-9_]{50,})")),
    ("linear-key", re.compile(r"\b(lin_(?:api|oauth)_[A-Za-z0-9]{32,})")),
    ("anthropic-key", re.compile(r"\b(sk-ant-[A-Za-z0-9_-]{20,})")),
    ("openai-key", re.compile(r"\b(sk-(?:proj-)?[A-Za-z0-9_-]{32,})")),
    ("aws-key-id", re.compile(r"\b((?:AKIA|ASIA)[0-9A-Z]{16})\b")),
    ("slack-token", re.compile(r"\b(xox[abposr]-[A-Za-z0-9-]{10,})")),
    ("telegram-bot", re.compile(r"\b(\d{8,10}:AA[A-Za-z0-9_-]{33})\b")),
    ("google-api-key", re.compile(r"\b(AIza[0-9A-Za-z_-]{35})")),
    ("private-key", re.compile(r"(-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----)")),
    ("jwt", re.compile(r"\b(eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})")),
    ("pve-token", re.compile(r"PVEAPIToken=[^\s=!]+![^\s=]+=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")),
    ("url-password", re.compile(r"\b[a-z][a-z0-9+.-]*://[^/\s:@]+:([^/\s@]{6,})@")),
    # NAME=value / NAME: value where NAME ends in TOKEN, SECRET, PASSWORD, KEY...
    ("assignment", re.compile(
        r"(?i)\b[A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|API_?KEY|PRIVATE_KEY|ACCESS_KEY)\b[\"']?\s*[:=]\s*[\"']?"
        r"([^\s\"'`,;)]{16,})")),
]

# A value that is a reference, not a secret: shell or template variables, placeholders, paths.
PLACEHOLDER_RE = re.compile(r"^(?:\$|\{\{|<|\*|%|@|/|~|\.|x{3,}|X{3,}|\.\.\.|changeme|example|placeholder|redacted)",
                            re.I)


def _generic_ok(value):
    """Assignment and URL rules: skip references and values without both letters and digits."""
    if PLACEHOLDER_RE.match(value) or "/" in value:
        return False
    return bool(re.search(r"[A-Za-z]", value)) and bool(re.search(r"\d", value))


def secret_values(text):
    """[(rule, value)] of secret values found in text; names, paths and placeholders do not count."""
    found, seen = [], set()
    for name, rx in VALUE_RULES:
        for m in rx.finditer(text):
            value = m.group(1) if rx.groups else m.group(0)
            if value in seen or name in ("assignment", "url-password") and not _generic_ok(value):
                continue
            seen.add(value)
            found.append((name, value))
    return found


def redact(value):
    return value[:4] + "…" if len(value) > 8 else "…"


def normalize(path):
    return re.sub(r"^/home/claude/", "~/", path)


def tracked_files():
    out = subprocess.run(["git", "ls-files"], check=True, capture_output=True, text=True).stdout
    return [p for p in out.splitlines()
            if p != REGISTRY and p not in HISTORICAL and not p.rsplit("/", 1)[-1].startswith("test_")]


def secret_paths(text):
    found = set()
    for m in SECRET_RE.finditer(text):
        path = normalize(m.group(0)).rstrip(".")
        if ".." in path or path.endswith(IGNORED_SUFFIXES) or path in IGNORED:
            continue
        found.add(path)
    return found


def missing(registry_text, used):
    """A path is covered when the registry has it, or has a file under it (a directory)."""
    reg = registry_text.replace("/home/claude/", "~/")
    return sorted(p for p in used if p not in reg and p + "/" not in reg)


def main():
    try:
        with open(REGISTRY, encoding="utf-8") as fh:
            registry_text = fh.read()
    except FileNotFoundError:
        print(f"Brak rejestru {REGISTRY}")
        return 1
    used = {}
    for path in tracked_files():
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue
        for secret in secret_paths(text):
            used.setdefault(secret, path)
    gaps = missing(registry_text, used)
    if gaps:
        print(f"Sekrety bez wiersza w {REGISTRY} (dopisz wiersz: gdzie leży, do czego, czy do sejfu):")
        for p in gaps:
            print(f"  {p}  (np. w {used[p]})")
        return 1
    print(f"Rejestr sekretów OK: {len(used)} ścieżek z repo ma wiersz w {REGISTRY}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
