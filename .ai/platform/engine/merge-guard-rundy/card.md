---
type: Guide
description: Engine part merge-guard-rundy - root service in CT 103 (port 8091, TOTP) that adds review rounds for a PR; class C, installed and updated from main over HTTPS; routed to card merge-guard-panel.
domain: agent-factory
code_refs: [.ai/platform/engine/merge-guard-rundy/kod/**]
docs: [.ai/platform/engine/merge-guard-rundy/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T17:36:29Z}
stale_after: "2027-03-18"
---
# Engine part: merge-guard-rundy (extra review rounds)

Part of [engine](../card.md). Detail stays in card [merge-guard-panel](../../../okf/merge-guard-panel.md); the reader of the rounds file is part [merge-guard](../merge-guard/card.md). Sources in brackets.

## Facts
- `kod/merge-guard-rundy.py` runs as root on port 8091 and appends one line to `/etc/homelab/merge-guard-rundy` after the owner's TOTP code; agents cannot write that file. [`kod/README.md`]
- `merge-guard-rundy-sync.timer` (daily 05:40) runs `/usr/local/sbin/merge-guard-rundy-zainstaluj --kod`, which fetches the five files of `kod/` from `main` on GitHub, itself included; an incomplete set changes nothing. [`kod/zainstaluj`]

## Do
- Before moving `kod/` again, first ship an installer that also reads the new path and wait until CT 103 runs it (HOM-1791). [`kod/zainstaluj` `SRC`]

## Don't
- Never merge a change here yourself: the folder is class C, root runs it. [`.ai/platform/engine/pr-flow/kod/klasy.json`]

## Check
- `python3 .ai/platform/engine/merge-guard-rundy/kod/test_merge_guard_rundy.py`; `curl -s http://192.168.51.15:8091/zdrowie`.
