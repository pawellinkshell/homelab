#!/usr/bin/env python3
"""Resolve the OKF local extensions of the modular monolith (HOM-892; spec: .ai/okf-format.md,
"Local extensions"). Standard library only; used by .ai/platform/engine/checks/kod/check_okf.py and
.ai/platform/engine/checks/kod/check_links.py.

- `@/<path>` resolves from the nearest ancestor directory of the file (its own directory
  included) that contains a `card.md`; no such ancestor is an error.
- `okf:<root>/<path>` (root infra, platform, domains or modules) resolves to whichever of
  `.ai/<root>/<path>.md` and `.ai/<root>/<path>/card.md` exists; neither or both is an error.
  A bare `okf:infra` or `okf:platform` is the root card `.ai/<root>/card.md` (HOM-904).

Every function takes repo-relative posix paths and returns (path, None) or (None, error).
"""
import os
import posixpath

KROOT = ".ai"
ROOTS = ("infra", "platform", "domains", "modules")
TIER0 = ("infra", "platform")  # only these roots have a root card .ai/<root>/card.md (HOM-904)
ANCHOR = "@/"
OKF = "okf:"


def is_ref(target):
    return target.startswith(ANCHOR) or target.startswith(OKF)


def _isfile(root, path):
    return os.path.isfile(os.path.join(root, path))


def resolve_anchor(md_path, ref, root="."):
    rest = ref.split("#", 1)[0][len(ANCHOR):]
    d = posixpath.dirname(posixpath.normpath(md_path))
    while True:
        if _isfile(root, posixpath.join(d, "card.md")):
            path = posixpath.normpath(posixpath.join(d, rest))
            if not rest or not (d == "" or path.startswith(d + "/")):
                return None, f"{ref} leaves its unit {d or '.'}/"
            return path, None
        if d in ("", "/"):
            return None, f"{ref}: no ancestor directory of {md_path} has a card.md (anchor @/)"
        d = posixpath.dirname(d)


def resolve_okf_id(ref, root="."):
    body = ref.split("#", 1)[0][len(OKF):]
    head, _, rest = body.partition("/")
    if body in TIER0:  # okf:infra, okf:platform: the root card (HOM-904)
        path = f"{KROOT}/{body}/card.md"
        return (path, None) if _isfile(root, path) else (None, f"{ref} resolves to no card ({path})")
    parts = rest.split("/")
    if head not in ROOTS or not rest or any(p in ("", ".", "..") for p in parts):
        return None, f"{ref}: an okf id is okf:<{'|'.join(ROOTS)}>/<path>"
    found = [p for p in (f"{KROOT}/{head}/{rest}.md", f"{KROOT}/{head}/{rest}/card.md") if _isfile(root, p)]
    if len(found) == 1:
        return found[0], None
    if found:
        return None, f"{ref} is ambiguous: both {found[0]} and {found[1]} exist"
    return None, f"{ref} resolves to no card ({KROOT}/{head}/{rest}.md or {KROOT}/{head}/{rest}/card.md)"


def resolve_ref(md_path, ref, root="."):
    if ref.startswith(ANCHOR):
        return resolve_anchor(md_path, ref, root)
    return resolve_okf_id(ref, root)
