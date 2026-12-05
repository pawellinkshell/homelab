---
type: Policy
title: Host operations without surprises
description: pve-op without ssh options, deploy only when prerequisites exist, memory limits on test containers.
domain: platform
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-04T23:25:00Z}
sources:
  - {id: HOM-129, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-129"}
  - {id: HOM-355, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-355"}
  - {id: pve-op, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/pve-op.md"}
---
# Policy: Host operations without surprises
Copy that applies (HOM-1014): [platform/policies/host-safety](../../platform/policies/host-safety.md); a rule change goes there and the same PR mirrors it here.

## Rules
- Call `ssh pve-op <op>` plainly; `ssh -o … pve-op` matches a managed deny rule. Other hosts (`ssh docker`) may keep options.
- Before `ssh pve-op deploy <c>` from main: `git log <deployed sha>..origin/main -- deploy/<c> scripts/<c>`; if the change needs a host, address or stack that does not exist yet, do not deploy (no rollback op for components); wait for the owner step.
- Every ad-hoc `docker run` test in CT 101 gets `--memory` (e.g. `1500m`) and `--rm`; models must fit next to production (~1.7 GB free of 10 GB). One candidate at a time.
- Never rephrase a command lane 2 stopped; no workarounds (`docker run -v /:/host`, `curl -k`). Lanes: [host-access](../host-access.md).

## Why
Smoke went 6 ✅ / 36 ❌ after a deploy before CT 108 existed (11-16); an unbounded whisper container froze CT 101 (11-18).

## Check
- `ssh pve-op can-i <op>` before a new op; `docker stats --no-stream` during tests.
