---
type: Decision
title: No GitHub Pages
description: The MkDocs site is not published on GitHub Pages; doc links point to GitHub.
domain: platform
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: CLAUDE.md, resource: "https://github.com/pawellinkshell/homelab/blob/main/CLAUDE.md"}
  - {id: HOM-5, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-5"}
---
# Decision: No GitHub Pages
Copy that applies (HOM-1025): [platform/decisions/no-github-pages](../../platform/decisions/no-github-pages.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-06 by the owner.

## Context
The docs could be published with GitHub Pages (`ENABLE_PAGES_DEPLOY`).

## Decision
No GitHub Pages. Links to docs (Homepage bookmarks, Linear) point to the files on GitHub.

## Consequences
- Do not suggest enabling `ENABLE_PAGES_DEPLOY`.
- The docs CI job only builds MkDocs.
