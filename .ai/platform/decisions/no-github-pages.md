---
type: Decision
title: No GitHub Pages
description: No docs site (MkDocs removed in HOM-1874) and no GitHub Pages; doc links point to GitHub.
domain: platform
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-20T23:57:45Z}
sources:
  - {id: CLAUDE.md, resource: "https://github.com/pawellinkshell/homelab/blob/main/CLAUDE.md"}
  - {id: HOM-5, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-5"}
---
# Decision: No GitHub Pages

Decided 2026-11-06 by the owner.

## Context
The docs could be published with GitHub Pages (`ENABLE_PAGES_DEPLOY`).

## Decision
No GitHub Pages. Links to docs (Homepage bookmarks, Linear) point to the files on GitHub.

## Consequences
- Do not suggest enabling `ENABLE_PAGES_DEPLOY`.
- No site generator: `docs/`, `mkdocs.yml` and the CI build are gone (HOM-1824, HOM-1874).
