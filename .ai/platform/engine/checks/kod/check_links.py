#!/usr/bin/env python3
"""Sprawdza, czy linki względne w Markdownie prowadzą do istniejących plików i kotwic.

Reguły:
- sprawdzane są pliki .md śledzone przez git (README.md, karty w .ai/, CLAUDE.md itd.),
- link `[tekst](ścieżka)` lub `[tekst](ścieżka#kotwica)` musi wskazywać istniejący plik albo katalog,
  ścieżka jest liczona względem pliku, w którym stoi link,
- `#kotwica` (w tym samym pliku albo w innym pliku .md) musi istnieć w pliku docelowym (HOM-753):
  identyfikator z nagłówka `#…` albo atrybut `id` w HTML (`name` tylko dla `<a>`),
- kotwice liczone są jak na GitHubie (powtórzone nagłówki: `-1`, `-2`, bez `{ #id }`),
- nagłówki podkreślane (`===`, `---`) nie są rozpoznawane: w repo ich nie ma,
- `@/ścieżka` i `okf:<korzeń>/<ścieżka>` rozwiązuje .ai/platform/engine/okf/kod/refs.py (HOM-892, .ai/okf-format.md),
- pomijane są adresy ze schematem (https:, mailto: itp.)
  oraz linki w blokach kodu i w `kodzie w linii`,
- wyjątek (HOM-1806): pełny adres GitHub do pliku .md tego repo na `main` z `#kotwicą` jest sprawdzany
  w każdym śledzonym pliku tekstowym (także .yaml i w kodzie), bez sieci, na pliku lokalnym;
  `tree/main/<katalog>` to jego README.md,
- żaden śledzony plik tekstowy nie wskazuje strony z usuniętego folderu `docs/` (HOM-1874): ani ścieżką
  do pliku .md, ani adresem GitHub; wyjątki z powodem: DOCS_EXEMPT.

Uruchamianie: python3 .ai/platform/engine/checks/kod/check_links.py (z katalogu głównego repo).
"""
import html
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote

_REPO = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2])
sys.path.insert(0, str(_REPO / ".ai/platform/engine/okf/kod"))
import refs  # noqa: E402

LINK_RE = re.compile(r"\[[^\]]*\]\(\s*(<[^>]*>|[^)\s]*)[^)]*\)")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
INLINE_CODE_RE = re.compile(r"`+[^`]*`+")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")

CODE_SPAN_RE = re.compile(r"(`+)(.+?)(?<!`)\1(?!`)")
HTML_ID_RE = re.compile(r"""<(?:[A-Za-z][\w-]*\s(?:[^<>]*?\s)?id|a\s(?:[^<>]*?\s)?name)\s*=\s*["']([^"']+)["']""")
TAG_RE = re.compile(r"</?[A-Za-z!][^<>]*>")

GITHUB = "https://github.com/pawellinkshell/homelab"
GITHUB_URL_RE = re.compile(re.escape(GITHUB) + r"/(?:blob|tree)/main/([^\s()\"'<>|`\\#?]*)(?:\?[^\s()\"'<>|`\\#]*)?"
                           r"#([^\s()\"'<>|`\\]*[^\s()\"'<>|`\\.,;:])")
DOCS_REF_RE = re.compile(r"(?<![\w./-])(?:\.{0,2}/)*docs/[\w./-]*\.md\b|" + re.escape(GITHUB)
                         + r"/(?:blob|tree)/main/docs\b[^\s()\"'<>|`\\]*")
DOCS_EXEMPT = re.compile(
    r"(^|/)test_[^/]*\.py$|(^|/)dane-testowe/|/aag_bench/|^\.claude/evals/"  # dane testów i ewaluacji
    r"|\.jsonl$|(^|/)audyt[^/]*(/|$)|^\.ai/platform/services/audit/kod/(?!README)"  # zapis historyczny: zdarzenia i strona audytu
    r"|^knowledge/")  # kopie cudzych stron z własnym docs/


def lines_outside_code(text):
    """Zwraca (numer linii, linia) dla linii poza blokami kodu."""
    fence = ""
    for no, line in enumerate(text.splitlines(), 1):
        m = FENCE_RE.match(line)
        if fence:
            # Blok zamyka ten sam znak, co najmniej tyle razy, bez niczego po nim.
            if m and m.group(1).startswith(fence) and not m.group(2).strip():
                fence = ""
        elif m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
        else:
            yield no, line


def links_in(text):
    """Zwraca (numer linii, cel linku) dla linków poza blokami kodu."""
    for no, line in lines_outside_code(text):
        for m in LINK_RE.finditer(INLINE_CODE_RE.sub("", line)):
            yield no, m.group(1).strip("<>")


def heading_text(source):
    """Tekst nagłówka bez znaczników Markdown i HTML; zawartość `kodu` zostaje."""
    code = []

    def keep(content):
        code.append(content)
        return f"\x00{len(code) - 1}\x00"

    text = CODE_SPAN_RE.sub(lambda m: keep(m.group(2).strip()), source)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!<>|~])", lambda m: keep(m.group(1)), text)
    text = re.sub(r"!\[[^\]]*\]\([^()]*(?:\([^()]*\))?[^()]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^()]*(?:\([^()]*\))?[^()]*\)", r"\1", text)
    text = re.sub(r"<((?:https?|mailto):[^<>\s]*)>", r"\1", text)
    text = TAG_RE.sub("", text)
    text = re.sub(r"(?<!\w)(_{1,3})(?=\S)(.+?)(?<=\S)\1(?!\w)", r"\2", text)
    text = html.unescape(text)
    return re.sub("\x00(\\d+)\x00", lambda m: code[int(m.group(1))], text)


def slugify(text):
    """Identyfikator nagłówka jak na GitHubie."""
    slug = re.sub(r"</?[^>]*>", "", unicodedata.normalize("NFC", text)).strip().lower()
    return re.sub(r"[^\w\- ]", "", slug).replace(" ", "-")


def anchors_in(text):
    """Kotwice pliku według GitHuba."""
    lines = text.splitlines()
    front_matter = 0
    if lines[:1] == ["---"] and "---" in lines[1:]:
        front_matter = lines.index("---", 1) + 1
    heading_re = re.compile(r"^ {0,3}(#{1,6})(?=\s|$)(.*)$")
    anchors, slugs = set(), []
    for no, line in lines_outside_code(text):
        if no <= front_matter:
            continue
        anchors.update(HTML_ID_RE.findall(INLINE_CODE_RE.sub("", line)))
        heading = heading_re.match(line)
        if not heading:
            continue
        # Końcowe `###` zamykają nagłówek; GitHub wymaga przed nimi spacji (`## C#` zostaje).
        title = re.sub(r"(^|\s)#+$", "", heading.group(2).strip()).strip()
        slugs.append(slugify(heading_text(title)))

    seen = {}
    for slug in slugs:
        unique = slug
        while unique in seen:
            seen[slug] += 1
            unique = f"{slug}-{seen[slug]}"
        seen[unique] = 0
        anchors.add(unique)
    return anchors


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
        return None


def check_file(path):
    errors = []
    text = read_text(path)
    if text is None:
        return errors
    cache = {}
    for no, target in links_in(text):
        if not target or (SCHEME_RE.match(target) and not refs.is_ref(target)):
            continue
        before, _, fragment = target.partition("#")
        rel = unquote(before.split("?", 1)[0])
        if rel:
            if refs.is_ref(rel):  # @/ and okf: (HOM-892, .ai/platform/engine/okf/kod/refs.py)
                full, err = refs.resolve_ref(path, rel, ".")
                if err:
                    errors.append(f"{path}:{no}: {target} — {err}")
                    continue
                full = os.path.normpath(full)
            else:
                base = "." if rel.startswith("/") else os.path.dirname(path) or "."
                full = os.path.normpath(os.path.join(base, rel.lstrip("/")))
            if not os.path.exists(full):
                errors.append(f"{path}:{no}: {target}")
                continue
        else:
            full = os.path.normpath(path)
        anchor = unquote(fragment)
        if not anchor or not full.endswith(".md"):
            continue
        if full not in cache:
            content = read_text(full)
            cache[full] = None if content is None else anchors_in(content)
        if cache[full] is not None and anchor not in cache[full]:
            errors.append(f"{path}:{no}: {target} — brak kotwicy #{anchor} w {full}")
    return errors


def check_github_urls(path, cache):
    """Błędy kotwic w pełnych adresach GitHub do plików .md repo (HOM-1806); `cache`: plik → kotwice."""
    errors = []
    for no, line in enumerate((read_text(path) or "").splitlines(), 1):
        for m in GITHUB_URL_RE.finditer(line):
            full = os.path.normpath(unquote(m.group(1)))
            if os.path.isdir(full):
                full = os.path.join(full, "README.md")
            if not full.endswith(".md"):
                continue
            if full not in cache:
                content = read_text(full)
                cache[full] = None if content is None else anchors_in(content)
            anchor = unquote(m.group(2))
            if cache[full] is None:
                errors.append(f"{path}:{no}: {m.group(0)} — brak pliku {full}")
            elif anchor not in cache[full]:
                errors.append(f"{path}:{no}: {m.group(0)} — brak kotwicy #{anchor} w {full} (na GitHubie)")
    return errors


def check_docs_refs(path):
    """Odwołania do stron z usuniętego folderu docs/ (HOM-1874)."""
    if DOCS_EXEMPT.search(path):
        return []
    return [f"{path}:{no}: {m.group(0)} — folder docs/ usunięty, wskaż README w .ai/"
            for no, line in enumerate((read_text(path) or "").splitlines(), 1)
            for m in DOCS_REF_RE.finditer(line)]


def main():
    tracked = subprocess.run(["git", "ls-files", "-z"], capture_output=True, encoding="utf-8",
                             check=True).stdout.split("\0")[:-1]
    files = [path for path in tracked if path.endswith(".md")]
    errors, cache = [], {}
    for path in files:
        errors.extend(check_file(path))
    for path in tracked:
        errors.extend(check_github_urls(path, cache))
        errors.extend(check_docs_refs(path))
    if errors:
        print("Linki — błędy (plik: link):")
        for e in errors:
            print(f"  ✗ {e}")
        sys.exit(1)
    print(f"Linki względne OK: sprawdzono {len(files)} plików Markdown, wszystkie linki prowadzą do istniejących plików i kotwic, także kotwice w adresach GitHub.")


if __name__ == "__main__":
    main()
