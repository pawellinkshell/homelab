#!/usr/bin/env python3
"""Every secret file named in the repo has a row in the secrets registry (HOM-235).

The registry is docs/sekrety.md (HOM-226): where each secret lives, what it is for,
whether it belongs in the vault. Values are never in the repo, only paths.

A path counts as a secret when it matches SECRET_RE (stack .env and <name>.env files, sekrety/
directories, admin-password files, ~/.config/homelab/<name>, a few /etc files).
The registry must contain the same path text; `~/` and `/home/claude/` are the same.
Test files (test_*.py) and the registry itself are not scanned.

Usage: python3 scripts/checks/check_secrets.py   (from the repo root; exit 1 = missing rows)
"""
import re
import subprocess
import sys

REGISTRY = "docs/sekrety.md"

SECRET_RE = re.compile(
    r"(?:/opt/[a-z0-9-]+/(?:[a-z0-9-]+/)?(?:[a-z0-9-]*\.env|admin-password|eb-private\.pem)(?![\w-]|\.\w)"
    r"|/opt/[a-z0-9-]+/(?:[a-z0-9-]+/)?sekrety/[A-Za-z0-9_./-]*[A-Za-z0-9_]"
    r"|(?:~|/home/claude)/\.config/homelab/[A-Za-z0-9_.-]+"
    r"|/etc/claude-gate/(?:passwd|jev-key)"
    r"|/etc/pve-op/deploy_key(?!\.pub)"
    r"|/etc/caddy/cezar-auth\.env"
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


def normalize(path):
    return re.sub(r"^/home/claude/", "~/", path)


def tracked_files():
    out = subprocess.run(["git", "ls-files"], check=True, capture_output=True, text=True).stdout
    return [p for p in out.splitlines()
            if p != REGISTRY and not p.rsplit("/", 1)[-1].startswith("test_")]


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
