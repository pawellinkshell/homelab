---
type: Module
description: straznik-lacza on pve: pings the router every minute, recovers the USB NIC of vmbr0 step by step, never reboots.
service: straznik-lacza
domain: platform
code_refs: [deploy/straznik-lacza/**, .ai/cezar/services/straznik-lacza/events.yaml, .ai/cezar/services/straznik-lacza/invariants.yaml, .ai/cezar/services/straznik-lacza/agent.yaml]
docs: [deploy/straznik-lacza/README.md]
generated: {by: claude-code/homelab, at: 2026-11-25T00:00:00Z}
stale_after: "2027-02-18"
---
# Link guard (service card)

Host stack on `pve` (HOM-475). Addressing facts stay in card [network-ip](../../../okf/network-ip.md). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- `straznik-lacza.timer` every minute (`OnUnitActiveSec=1min`): 3 pings to router `192.168.51.1` via `vmbr0`; same-host addresses are never the target.
- After 3 failed runs: logs NIC state (`ip -s -d link`, `ethtool`, `ip neigh`, `lsusb -t`, kernel log), then repair steps (krok naprawy) `link` (down/up), `sterownik` (r8152 unbind/bind, +3 min), `usb` (re-authorize, +3 min); then 1 h pause; at most 6 actions a day; never reboots.
- Port taken from `bridge-ports` of `vmbr0`; a non-USB port gets only `link`. Exit 0 OK, 1 router silent (unit failed), 2 no bridge/ports.
- Bond (HOM-478): if the bridge port is a bond, cards = its `bond-slaves`; router OK but `active_slave` ≠ `bond-primary` = exit 3, ladder on the primary (USB) only, re-enslaved with down/master/up; router silent = ladder on all cards (exit 1). Target config in `docs/lenovo-pve.md` „Łącze zapasowe”.
- Owner alert is Gatus probe „Router” (5 × 2 min) → HA webhook ([homepage](../homepage/card.md)); during the outage only the HA bell gets it.
- Cause on 2026-11-22: USB 2.5 GbE RTL8156B stopped forwarding without losing carrier; cable follow-up HOM-478.

## Do
1. Change: edit, `python3 deploy/straznik-lacza/test_straznik_lacza.py`, PR, `ssh pve-op deploy straznik-lacza`.

## Don't
- Never add a reboot step; never hard-code the NIC name.

## Check
- `ssh pve-op logs straznik-lacza.service` (break length and repair steps after a recovery).

## Glossary
- **krok naprawy**: one recovery step of the guard (link, sterownik, usb); not the „krok” of the backup night ([nightly-backup](../nightly-backup/card.md)).
- **vmbr0**: the LAN bridge of pve.
