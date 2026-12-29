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

Changed files (HOM-691): main() also fails on a secret value in a line added since the merge base
with $HOMELAB_BASE (committed, uncommitted, untracked), and on NAME=value in a changed `*.example`
file when NAME ends like a secret and the value is not a placeholder. It prints file, line, rule
and a redacted value. The rules (file_findings and all it uses) come from the merge base, so a
change cannot loosen the rules that judge it. A binary file or one over 1 MiB is refused, as K2 of
recenzja-b does. Not seen here: a value added and removed again within the PR (gitleaks reads commits).

Usage: python3 .ai/platform/engine/checks/kod/check_secrets.py
       (from the repo root; exit 1 = missing rows or a secret value)
"""
import os
import re
import subprocess
import sys
import types

SELF = ".ai/platform/engine/checks/kod/check_secrets.py"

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


GENERIC_RULES = ("assignment", "url-password")
# Test fakes and minified upstream code trip the generic rules; token-shaped values still count there.
GENERIC_SKIP_RE = re.compile(r"(?:^|/)(?:test_[^/]*\.py|mermaid-[^/]*\.js)$")
# The name must end like a secret, so *_TOKEN_ID passes. A commented-out line counts too.
EXAMPLE_RE = re.compile(r"^\s*(?:#\s*)?(?:export\s+)?([A-Z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|KEY))\s*=\s*(\S.*)$",
                        re.I)
BLOB_LIMIT = 1024 * 1024


def example_values(lines):
    """[(line number, value)] of secret-named variables with a real value in a `*.example` file."""
    out = []
    for no, line in enumerate(lines, 1):
        m = EXAMPLE_RE.match(line)
        value = re.sub(r"(?:^|\s+)#.*$", "", m.group(2)).strip().strip("\"'") if m else ""
        if value and not PLACEHOLDER_RE.match(value):
            out.append((no, value))
    return out


def file_findings(path, added, lines):
    """["path:line rule redacted"] for one changed file: `added` = [(line number, text)] of the
    added lines, `lines` = every line of the file."""
    hits = {}
    # line by line: joined, `X_PASSWORD=` would take the name on the next line as its value
    for no, text in added:
        for rule, value in secret_values(text):
            if not (rule in GENERIC_RULES and GENERIC_SKIP_RE.search(path)):
                hits.setdefault((no, value), rule)
    if path.endswith(".example"):
        for no, value in example_values(lines):
            hits.setdefault((no, value), "example-value")
    return ["%s:%d %s %s" % (path, no, rule, redact(value)) for (no, value), rule in sorted(hits.items())]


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


def git(*args):
    return subprocess.run(["git", "--literal-pathspecs", *args], check=True, capture_output=True).stdout


def base_rules(merge_base):
    """This module as of the merge base; the current one when the base has no file_findings yet."""
    r = subprocess.run(["git", "show", "%s:%s" % (merge_base, SELF)], capture_output=True)
    if r.returncode == 0:
        mod = types.ModuleType("check_secrets_base")
        exec(compile(r.stdout, SELF, "exec"), mod.__dict__)
        if hasattr(mod, "file_findings"):
            return mod
    return sys.modules[__name__]


def added_lines(diff):
    """[(line number, text)] of a `git diff -U0` of one file."""
    out, no = [], None
    for line in diff.split("\n"):  # not splitlines(): a form feed inside a line is not a new line
        m = re.match(r"@@ -\S+ \+(\d+)", line)
        if m:
            no = int(m.group(1))
        elif no is not None and line.startswith("+"):
            out.append((no, line[1:]))
            no += 1
    return out


def changed_values(base):
    """Findings in what changed since the merge base with `base`."""
    merge_base = git("merge-base", base, "HEAD").decode().strip()
    rules, out = base_rules(merge_base), []
    # -M: a moved file brings no added lines
    fields = iter(os.fsdecode(git("diff", "--name-status", "-z", "-M", merge_base)).split("\0")[:-1])
    files = []  # (path, pathspecs of its diff; None = untracked)
    for status in fields:
        paths = [next(fields)] + ([next(fields)] if status[0] in "RC" else [])
        if status != "D":
            files.append((paths[-1], paths))
    files += [(p, None) for p in
              os.fsdecode(git("ls-files", "-z", "--others", "--exclude-standard")).split("\0")[:-1]]
    for path, specs in files:
        if os.path.islink(path):
            data = os.fsencode(os.readlink(path))
        elif os.path.isfile(path):
            with open(path, "rb") as fh:
                data = fh.read(BLOB_LIMIT + 1)
        else:  # a submodule, or a nested repository
            continue
        if len(data) > BLOB_LIMIT or b"\0" in data:
            out.append("%s: binary or over 1 MiB, cannot be checked" % path)
            continue
        lines = data.decode("utf-8", "replace").split("\n")
        added = list(enumerate(lines, 1)) if specs is None else added_lines(
            git("diff", "--no-color", "--no-ext-diff", "--no-textconv", "--text", "-U0", "-M", merge_base,
                "--", *specs).decode("utf-8", "replace"))
        out += rules.file_findings(path, added, lines)
    return out


def main():
    return max(check_registry(), check_values())


def check_values():
    base = os.environ.get("HOMELAB_BASE") or "origin/main"  # run_checks.py sets it
    try:
        found = changed_values(base)
    except subprocess.CalledProcessError as e:
        print("Sekrety w zmianach: %s: %s" % (" ".join(e.cmd[:4]), os.fsdecode(e.stderr).strip()))
        return 1
    if found:
        print("Wartości sekretów w zmienionych plikach (prawdziwy sekret: usuń i wymień; atrapa w teście: sklej z części;\n"
              "fałszywe trafienie: przepisz linię; wyjątek w %s działa dopiero po scaleniu do main):" % SELF)
        for line in found:
            print("  " + line)
        return 1
    print("Wartości sekretów OK: brak w zmianach względem %s." % base)
    return 0


def check_registry():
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
