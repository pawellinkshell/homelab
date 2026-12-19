---
type: Module
description: Router ASUS RT-AX89X 192.168.51.1: gateway, DHCP, reservations, fallback DNS; agents read only, the owner changes it.
code_refs: [.ai/platform/services/router/agent/events.yaml, .ai/platform/services/router/agent/invariants.yaml, .ai/platform/services/router/agent/agent.yaml]
docs: [.ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-02-22"
---
# Router ASUS RT-AX89X (read only) (host agent card)

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Gateway, DHCP server and fallback DNS of 192.168.51.0/24; DHCP gives DNS AdGuard `.13` first, router `.1` second, search domain `home`.
- `*.home` names come only from router reservations; servers sit in `.2`–`.99` with a reservation, the DHCP pool is `.100`–`.254`.
- Lenovo is wired to the 10G port; a 1G port halves throughput.
- No agent has router access: the agent prepares the reservation request (MAC, IP, name) for the owner.

## Do
1. Before a static IP: map in `.ai/infra/nodes/network/kod/README.md`, ARP from a host, then an owner ask for the reservation (card [network-ip](../../../../okf/network-ip.md)).

## Don't
- Never log in to the router, change DHCP, DNS, port forwarding or firmware.
- Never add `*.home` aliases in AdGuard instead of a reservation (HOM-30).

## Check
- `getent hosts <name>.home`; `ping -c1 192.168.51.1`.

## Glossary
- rezerwacja: a DHCP reservation MAC → IP + name on the router.
- pula DHCP: `.100`–`.254`, never documented.
