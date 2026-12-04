#!/usr/bin/env bash
# Places the case files. In an empty folder (claude plugin eval) it makes a git repo; inside a
# checkout (ab.py worktree) it only switches to branch hom-992 and commits, never touching the
# clone's git config.
set -eu
cp -R "$(dirname "$0")/files/." .
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  git switch -q -c hom-992
else
  git init -q -b hom-992 .
  git config user.name eval
  git config user.email eval@example.invalid
fi
git -c user.name=eval -c user.email=eval@example.invalid add -A
git -c user.name=eval -c user.email=eval@example.invalid commit -q -m "chore: start (HOM-992)"
