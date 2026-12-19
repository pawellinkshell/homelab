---
type: Module
description: Physical node network - router ASUS RT-AX89X, LAN 192.168.51.0/24, DNS (AdGuard + router fallback), cabling, link guard and remote access.
domain: platform
code_refs: [docs/architecture.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/services/straznik-lacza/kod/README.md]
docs: [.ai/infra/nodes/network/kod/README.md, docs/architecture.md, .ai/platform/services/straznik-lacza/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-04"
---
# Node `network`: router, LAN, DNS, link guard

Tier 0 node of `.ai/infra/` (epic HOM-867; the root card `.ai/infra/card.md` comes with T2b, HOM-902, after HOM-904). Address map, free addresses and ports: card [network-ip](../../../okf/network-ip.md) (the one source; not copied here). Host agent folders: [router](../../../platform/services/router/agent/card.md), [adguard](../../../platform/services/adguard/agent/card.md), [straznik-lacza](../../../platform/services/straznik-lacza/agent/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Router ASUS RT-AX89X at `192.168.51.1`: gateway, DHCP server and fallback DNS; one 10G RJ45 port, one SFP+ port and 8 × 1 GbE. Panel `http://192.168.51.1`. Owner-only: no agent has router access. [`.ai/infra/nodes/network/kod/README.md` „Infrastruktura i transfer”; `.ai/infra/nodes/network/kod/README.md` „Wymagania”; `CLAUDE.md` „Host access”]
- LAN `192.168.51.0/24`: `.1` router, `.2`–`.99` homelab servers (each with a router DHCP reservation, new ones from `.16`–`.99`, never `.2`–`.9`), `.100`–`.254` DHCP pool (not documented), `.255` broadcast (WoL). [`.ai/infra/nodes/network/kod/README.md` „Adresacja sieci”; `CLAUDE.md` „IP addresses”]
- ISP 700/700 Mb/s; Wi-Fi 6 with separate 2.4 GHz and 5 GHz networks; shielded Cat6 in the walls ending in a cabinet next to the router. [`docs/architecture.md` „Sieć domowa i dostęp zdalny”]
- Wired hosts: Lenovo via a USB 2.5 GbE adapter in the router's 10G port (in a 1G port it would drop to 1 Gb/s), ASUS via onboard 1 GbE. [`docs/architecture.md`; `.ai/infra/nodes/lenovo/kod/README.md` „Sprzęt i sieć”]
- Multi-gig switch: research only (TP-Link TL-SG3210X-M2 recommended, SFP+ uplink); not bought, and current servers would gain no speed. [`.ai/infra/nodes/network/kod/README.md` „Rekomendacja”, „Które hosty skorzystają”]
- DNS: DHCP hands out AdGuard `192.168.51.13` (CT 102, primary, filtering, upstream Quad9 DoH) and the router `192.168.51.1` (fallback), search domain `home`. Both must answer `*.home` the same: names come only from router reservations, never AdGuard-only aliases (HOM-30: a CT took `.13` and broke DNS). [`.ai/infra/nodes/network/kod/README.md` „DNS i aliasy `*.home`”]
- When Lenovo is down, devices fall back to the router: internet and `*.home` keep working, filtering and Lenovo services do not. AdGuard limits a client to 20 queries/s by default. [`.ai/infra/nodes/network/kod/README.md` „DNS i aliasy `*.home`”]
- Remote access: Tailscale subnet router on `pve` for `192.168.51.0/24`, tailnet `tail5ef6d5.ts.net`, split DNS for `home` to `.13` then `.1`. Tailnet-only Serve is the pattern; Funnel only with an owner decision. [`.ai/infra/nodes/network/kod/README.md` „Dostęp zdalny (Tailscale)”]
- Link guard `straznik-lacza` on `pve` (timer every minute) pings the router through `vmbr0` and repairs the Lenovo USB NIC step by step, never rebooting; a failing USB primary leaves `bond0` once, with one alert, and returns only by hand. [`.ai/platform/services/straznik-lacza/kod/README.md`, `manifest.json` description; `.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe”]

## Do
1. New static address: follow card [network-ip](../../../okf/network-ip.md) „Do” and ask the owner for the router reservation.

## Don't
- Never log in to the router or change DHCP, DNS, port forwarding or firmware; never add AdGuard-only `*.home` aliases.

## Check
- `getent hosts <name>.home` and the same name against `@192.168.51.1`; `ssh pve-op logs pve straznik-lacza.service`.
