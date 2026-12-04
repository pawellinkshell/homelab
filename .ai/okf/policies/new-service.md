---
type: Policy
title: Every new guest or service is complete
description: A new CT/VM, app or service ships with a Homepage tile, a backup and automatic updates in the same PR.
domain: platform
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-04T23:25:00Z}
sources:
  - {id: CLAUDE.md, resource: "https://github.com/pawellinkshell/homelab/blob/main/CLAUDE.md"}
  - {id: service-addresses, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/service-addresses.md"}
---
# Policy: Every new guest or service is complete
Copy that applies (HOM-1014): [platform/policies/new-service](../../platform/policies/new-service.md); a rule change goes there and the same PR mirrors it here.

## Rules
- Same PR: (1) Homepage tile (link, description, `proxmoxNode`/`proxmoxVMID`; a CT also in `LXC_TILES`), card [homepage](../homepage.md); (2) backup: nightly `vzdump` or its own job, bind mounts copied separately, checked after the first night ([backup](../backup.md)); (3) updates for every layer: OS, images (Renovate + WUD), the rest via a timer or the update report ([updates](../updates.md)).
- A deployment missing any of the three is unfinished.
- Exposed via Tailscale: listen on 127.0.0.1, `tailscale serve` (tailnet only, never funnel), a password gate for services without login, `/var/lib/tailscale` in backup, and tell the owner that the iPhone has Tailscale off on home Wi-Fi ([tailscale](../tailscale.md)).

## Why
The owner said „zawsze”: nothing may run without overview, backup and updates (CT 104 npm CLIs had no updates, 11-07).

## Check
- `python3 scripts/checks/run_checks.py` (check_homepage) passes; the first night's backup log names the guest.
