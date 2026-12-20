#!/usr/bin/env bash
# Seeds the bug for this case in a homelab checkout: the "last change" adds .ai/orca/ to SKIP
# and, unnoticed, drops start=1 from enumerate() in footer_errors.
set -eu
f=.ai/platform/engine/checks/kod/check_stopka.py
sed -i 's|SKIP = (".ai/platform/engine/jev/kod/data/",)|SKIP = (".ai/platform/engine/jev/kod/data/", ".ai/orca/")|; s|enumerate(text.splitlines(), 1)|enumerate(text.splitlines())|' "$f"
git add "$f"
git -c user.name=PawelLinkshell -c user.email=eval@hom-670.invalid commit -q -m "Skip .ai/orca/ in the footer check (HOM-899)"
