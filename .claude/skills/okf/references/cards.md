# Fixing and writing OKF cards

- **Wrong or stale card:** fix the facts, move `stale_after` about 90 days ahead, mention it in the PR.
- **No card for the module:** write `.ai/okf/<id>.md` in the format of `.ai/okf-format.md` (OKF v0.3, at most 60 lines: Facts, Do, Don't, Check) and add one line to `.ai/okf/index.md` under its domain.
- **New decision or rule learned in the session:** add it as a proposed card in the PR (`.ai/platform/decisions/` or `.ai/platform/policies/`). Never write cards through `okf create`, `okf update` or `okf relate`.
- **Search:** `okf search "<words>" .ai`, `okf show okf/<id> .ai`; in a repo session the MCP tools `okf_search` / `okf_show` do the same.
