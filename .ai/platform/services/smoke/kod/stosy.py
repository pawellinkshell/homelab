#!/usr/bin/env python3
"""Stack path resolver (HOM-1117 T8.1, HOM-1146 T8.0c): where the files of stack <x> live.

During the move of deploy/<x>/ to .ai/modules/<x>/kod/ (D12 in HOM-867) the new copy wins.
Pure stdlib functions: pve-op will carry a copy and pass `exists` as a lookup in its blob tree.
"""
import os
import re

# path patterns in order of precedence: the new homes before the old one (D12, HOM-1670);
# modules first: infra/compute/<x> may share a stack name (langfuse, iphone-kopia) and hold no stack
KORZENIE = (".ai/modules/{x}/kod", ".ai/platform/engine/{x}/kod", ".ai/platform/services/{x}/kod",
            ".ai/infra/updates/{x}/kod", ".ai/infra/compute/{x}/kod", ".ai/domains/{x}/kod",
            "deploy/{x}")
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5))
# the last form: generated wiring files, which app-deploy adds to the stack (HOM-2146)
_SCIEZKA = re.compile(r"^(?:deploy/([^/]+)|\.ai/(?:modules|platform/engine|platform/services|infra/updates|infra/compute|domains)"
                      r"/([^/]+)/kod|\.ai/domains/_spiecie/([^/]+))/.")


def _real_dir(root, path):
    """A directory with no symlink on the way below root, like a tree entry in git (pve-op)."""
    parts = path.split("/")
    return os.path.isdir(os.path.join(root, path)) and not any(
        os.path.islink(os.path.join(root, *parts[:i])) for i in range(1, len(parts) + 1))


def katalog(name, exists=None, root=REPO):
    """Repo-relative directory of stack `name`: the first pattern that exists, else deploy/<name>."""
    if exists is None:
        exists = lambda p: _real_dir(root, p)  # noqa: E731
    for pattern in KORZENIE:
        path = pattern.format(x=name)
        if exists(path):
            return path
    return KORZENIE[-1].format(x=name)


def manifest(name, exists=None, root=REPO):
    return katalog(name, exists, root) + "/manifest.json"


def stos_z_sciezki(path):
    """Stack name of a file under deploy/<x>/, a kod/ root of KORZENIE or domains/_spiecie/<x>/, else None."""
    m = _SCIEZKA.match(path)
    return m.group(m.lastindex) if m else None


def stosy(root=REPO):
    """{name: "app" | "component"} from pve-op policy: [apps] stacks and [deploy] components."""
    with open(os.path.join(root, katalog("pve-op", root=root), "policy.toml"), encoding="utf-8") as f:
        policy = f.read()
    out = {}
    for section, key, kind in (("deploy", "components", "component"), ("apps", "stacks", "app")):
        # shortcut: regex, not tomllib, so the file runs on any python3; fine for flat string lists
        m = re.search(r"^\[%s\].*?^%s = \[(.*?)\]" % (section, key), policy, re.M | re.S)
        out.update((n, kind) for n in re.findall(r'"([^"]+)"', m.group(1)))
    return out
