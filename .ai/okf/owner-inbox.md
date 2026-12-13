---
type: Workflow
description: Owner inbox: „Właściciel · do zrobienia” session, scripts/agent/owner-inbox commands, ct103-owner-inbox timer, CT 103 schedules.
domain: agent-factory
code_refs: [scripts/agent/owner-inbox, scripts/agent/test_owner_inbox.py, deploy/claude-usage/ct103-owner-inbox.timer, deploy/claude-usage/ct103-zadanie@.service, deploy/claude-usage/ct103-zadanie-alarm, deploy/claude-usage/ct103-zadanie-alarm@.service, deploy/claude-usage/test_ct103_zadanie_alarm.py]
docs: [docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-12-13T21:00:00Z}
stale_after: "2027-02-21"
---
# Owner inbox

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session).

## Facts
- Owner inbox (HOM-220): background session „Właściciel · do zrobienia” (Sonnet) shows the owner's to-do list. Source: open issues with label `czeka-na-właściciela`, each one's latest comment starting `**Dla właściciela**` (sections Co / Po co (1 sentence) / Kroki (numbered) / Jak sprawdzić / Co agent zrobi potem; no `docs/` refs). `scripts/agent/owner-inbox`: `list`, `show`, `lint` (exit 1 on a bad/missing ask), `check -` (draft; a merge ask must link the PR of this repo (`https://github.com/pawellinkshell/homelab/pull/N`, another repo is refused) and every PR number it names („#N”, „PR N i M”), and every linked open model-prompt PR needs a passed eval of its head, HOM-788, card [agent-eval](agent-eval.md); `lint`/`list` stay network-free, except the Renovate case below); a merge ask names the review PASS and green head CI (HOM-564); a Renovate PR (author `renovate[bot]` or branch `renovate/`) gets no review, so green CI and a stated Jev result suffice when every linked PR is one (HOM-1361, asks GitHub; unreachable = strict rule), `sweep`/`watch` (NEW/CHANGED/GONE vs `~/.local/state/owner-inbox/state.json`; the session runs `watch` under Monitor and pushes a phone notification per NEW), `done HOM-xx --note` (remove label, comment „Właściciel: zrobione”, print NEXT: SendMessage the live `HOM-xx ·` session or a handoff command; the issue stays on the wake list until `woke`), `ensure` (timer `ct103-owner-inbox` every 10 min, HOM-418: starts the session when asks exist and none is live), `start --replace` (after 12 displays, `list` or `show`, the session replaces itself; a wake-only state never starts it). CT 103 schedules (HOM-418): `deploy/claude-usage/ct103-*.timer` → `ct103-zadanie@<job>` runs the job from worktree `main-ro` at origin/main; no user crontab, `pve-op drift` shows repo vs host. A failed run (exit != 0 or timeout; `SuccessExitStatus` of a drop-in is not a failure) starts `OnFailure=ct103-zadanie-alarm@<job>` (HOM-1532): one iPhone notice per failed run through the pr-powiadomienia HA webhook (job, result, code, last 10 journal lines of that invocation), no throttling; a send that fails leaves the alarm unit `failed`. The session stops itself when the list is empty.
