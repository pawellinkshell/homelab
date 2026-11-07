#!/usr/bin/env python3
"""Sprawdza, czy linki względne w Markdownie prowadzą do istniejących plików.

Reguły:
- sprawdzane są pliki .md śledzone przez git (docs/, deploy/**/README.md, CLAUDE.md, README.md itd.),
- link `[tekst](ścieżka)` lub `[tekst](ścieżka#kotwica)` musi wskazywać istniejący plik albo katalog,
  ścieżka jest liczona względem pliku, w którym stoi link,
- pomijane są adresy ze schematem (https:, mailto: itp.), same kotwice `#...`
  oraz linki w blokach kodu i w `kodzie w linii`,
- link względny z pliku w docs/ nie może wychodzić poza docs/: MkDocs (`build --strict`)
  widzi tylko pliki z docs/, więc do reszty repo linkujemy przez adres na GitHubie (HOM-81).

Uruchamianie: python3 scripts/checks/check_links.py (z katalogu głównego repo).
"""
import os
import re
import subprocess
import sys
from urllib.parse import unquote

LINK_RE = re.compile(r"\[[^\]]*\]\(\s*(<[^>]*>|[^)\s]*)[^)]*\)")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
INLINE_CODE_RE = re.compile(r"`+[^`]*`+")
FENCE_RE = re.compile(r"^\s*(```|~~~)")


DOCS_DIR = "docs"
GITHUB = "https://github.com/pawellinkshell/homelab"


def _in_docs(path):
    return os.path.normpath(path).split(os.sep)[0] == DOCS_DIR


def links_in(text):
    """Zwraca (numer linii, cel linku) dla linków poza blokami kodu."""
    in_fence = False
    for no, line in enumerate(text.splitlines(), 1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for m in LINK_RE.finditer(INLINE_CODE_RE.sub("", line)):
            yield no, m.group(1).strip("<>")


def check_file(path):
    errors = []
    try:
        text = open(path, encoding="utf-8").read()
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        return errors
    for no, target in links_in(text):
        if not target or target.startswith("#") or SCHEME_RE.match(target):
            continue
        rel = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not rel:
            continue
        base = "." if rel.startswith("/") else os.path.dirname(path) or "."
        full = os.path.normpath(os.path.join(base, rel.lstrip("/")))
        if not os.path.exists(full):
            errors.append(f"{path}:{no}: {target}")
        elif _in_docs(path) and not _in_docs(full):
            errors.append(f"{path}:{no}: {target} — wychodzi poza docs/, użyj {GITHUB}/blob/main/{full}")
    return errors


def main():
    files = subprocess.run(["git", "ls-files", "*.md"], capture_output=True, text=True, check=True).stdout.splitlines()
    errors = []
    for path in files:
        errors.extend(check_file(path))
    if errors:
        print("Linki względne — błędy (plik: link):")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)
    print(f"Linki względne OK: sprawdzono {len(files)} plików Markdown, wszystkie linki prowadzą do istniejących plików.")


if __name__ == "__main__":
    main()
