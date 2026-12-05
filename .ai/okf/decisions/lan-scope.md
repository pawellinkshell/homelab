---
type: Decision
title: Non-homelab LAN devices are out of scope
description: Devices on the LAN that are not part of the homelab are not asked about or documented.
domain: foundations
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: service-addresses, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/service-addresses.md"}
  - {id: HOM-5, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-5"}
---
# Decision: Non-homelab LAN devices are out of scope
Copy that applies (HOM-1025): [platform/decisions/lan-scope](../../platform/decisions/lan-scope.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-06 by the owner.

## Context
Address audits found unknown devices in the DHCP pool `.100`–`.254`.

## Decision
Devices outside the homelab are out of scope: do not ask about them and do not document them. Devices in the DHCP pool are not documented.

## Consequences
- Still check that an IP is free before a static assignment ([network-ip](../network-ip.md)).
