---
type: Module
description: CT 102 AdGuard Home (192.168.51.13): primary DNS of the home network; router 192.168.51.1 is the fallback.
service: adguard
domain: platform
code_refs: [.ai/cezar/services/adguard/events.yaml, .ai/cezar/services/adguard/invariants.yaml, .ai/cezar/services/adguard/agent.yaml]
docs: [docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-11-24T14:00:00Z}
stale_after: "2027-02-22"
---
# CT 102 `adguard` (DNS) (host agent card)
Infra compute card (tier 0): [infra/compute/adguard](../../../infra/compute/adguard/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- AdGuard Home in CT 102, panel `http://192.168.51.13` (`adguard.home`) with login; address from a router reservation.
- DHCP hands out AdGuard first and the router second; when pve is down, homes keep internet via the router.
- HOM-30: a CT that took `.13` broke DNS for the house; never reuse the address.
- pve-op: restart `AdGuardHome.service`, snapshot, apt-upgrade in CT 102. Backup: CT in nightly vzdump.

## Do
1. Diagnose with `dig @192.168.51.13 <name>` and `ssh pve-op logs 102 AdGuardHome.service`.

## Don't
- Never add `*.home` rewrites in AdGuard (names come from router reservations).
- Never change upstreams or filters without an owner decision.

## Check
- `dig +short @192.168.51.13 pve.home`; `ssh pve-op status 102 AdGuardHome.service`.

## Glossary
- AdGuard: AdGuard Home DNS filter.
- fallback DNS: the router `.1`.
