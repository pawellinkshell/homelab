#!/usr/bin/env python3
"""Static syntax oracle of the Verifiability Matrix (HOM-394).

Checks the changed files (merge base with --base, plus uncommitted and untracked; removed files
skipped), or the given paths, or every tracked file with --all:
- Python (*.py or a python shebang): compiles (compile(), nothing written),
- shell (*.sh or a sh/bash shebang): `bash -n`,
- JSON (*.json): parses,
- YAML (*.yml, *.yaml): parses with PyYAML when installed (custom tags such as `!include` accepted,
  not resolved; GitHub CI has PyYAML); without it only
  a lint: no tab in indentation (YAML forbids it). The output says which one ran.

Usage: python3 .ai/platform/engine/checks/kod/check_syntax.py [--base main] [--all] [PATH ...]
Exit 0 = no syntax error.
"""
import argparse
import json
import os
import subprocess
import sys

try:
    import yaml
except ImportError:
    yaml = None

if yaml is not None:
    class TagLoader(yaml.SafeLoader):
        """SafeLoader that accepts any tag (HA `!include`, `!secret`, mkdocs `!!python/name:`):
        syntax is checked, tags are never resolved or executed."""

    TagLoader.add_multi_constructor("", lambda loader, suffix, node: None)


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def changed(base):
    mb = git("merge-base", base, "HEAD").strip()
    paths = git("diff", "--name-only", "--no-renames", "--diff-filter=d", mb).splitlines()
    paths += git("ls-files", "--others", "--exclude-standard").splitlines()
    return sorted(set(p for p in paths if p))


def shebang(path):
    try:
        with open(path, "rb") as f:
            first = f.readline(200)
    except OSError:
        return ""
    return first.decode("utf-8", "replace") if first.startswith(b"#!") else ""


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".py":
        return "python"
    if ext == ".sh":
        return "shell"
    if ext == ".json":
        return "json"
    if ext in (".yml", ".yaml"):
        return "yaml"
    if ext:
        return None
    sb = shebang(path)
    if "python" in sb:
        return "python"
    if sb.split("/")[-1].split()[:1] in (["sh"], ["bash"]) or sb.rstrip().endswith(("env bash", "env sh")):
        return "shell"
    return None


def check(path):
    """None when fine, else the error text."""
    kind = kind_of(path)
    if kind is None or not os.path.isfile(path):
        return None
    try:
        if kind == "python":
            with open(path, "rb") as f:
                compile(f.read(), path, "exec", dont_inherit=True)
        elif kind == "shell":
            r = subprocess.run(["bash", "-n", path], capture_output=True, text=True)
            if r.returncode:
                return r.stderr.strip() or "bash -n exit %d" % r.returncode
        elif kind == "json":
            with open(path, encoding="utf-8") as f:
                json.load(f)
        elif kind == "yaml":
            with open(path, encoding="utf-8") as f:
                text = f.read()
            if yaml is not None:
                list(yaml.load_all(text, Loader=TagLoader))  # SafeLoader subclass
            else:
                for n, line in enumerate(text.splitlines(), 1):
                    lead = line[:len(line) - len(line.lstrip(" \t"))]
                    if "\t" in lead:
                        return "line %d: tab in indentation" % n
    except SyntaxError as e:
        return "line %s: %s" % (e.lineno, e.msg)
    except Exception as e:  # json/yaml/unicode errors: report, never crash the oracle
        return "%s: %s" % (type(e).__name__, str(e).splitlines()[0] if str(e) else "")
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--base", default=os.environ.get("HOMELAB_BASE") or "main")
    ap.add_argument("--all", action="store_true", help="every tracked file")
    a = ap.parse_args(argv)
    paths = a.paths or (git("ls-files").splitlines() if a.all else changed(a.base))
    counts, errors = {}, []
    for p in paths:
        k = kind_of(p) if os.path.isfile(p) else None
        if not k:
            continue
        counts[k] = counts.get(k, 0) + 1
        err = check(p)
        if err:
            errors.append("%s (%s): %s" % (p, k, err))
    for e in errors:
        print("FAIL " + e)
    summary = ", ".join("%d %s" % (n, k) for k, n in sorted(counts.items())) or "no code files"
    yml = "" if not counts.get("yaml") else (" (YAML parsed)" if yaml else " (YAML: tab lint only, no PyYAML)")
    print("%s  syntax: %s%s" % ("FAIL" if errors else "OK  ", summary, yml))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
