---
type: Module
description: straznik-lacza on pve: pings the router every minute; a failing USB bond primary leaves bond0 for good (manual return), other ports recover step by step; never reboots.
code_refs: [.ai/platform/services/straznik-lacza/kod/**, .ai/platform/services/straznik-lacza/agent/events.yaml, .ai/platform/services/straznik-lacza/agent/invariants.yaml, .ai/platform/services/straznik-lacza/agent/agent.yaml]
docs: [.ai/platform/services/straznik-lacza/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T01:03:14Z}
stale_after: "2027-02-18"
---
# Link guard (service card)

Host stack on `pve` (HOM-475). Addressing facts stay in card [network-ip](../../../../okf/network-ip.md). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- `straznik-lacza.timer` every minute (`OnUnitActiveSec=1min`): 3 pings to router `192.168.51.1` via `vmbr0`; same-host addresses are never the target.
- After 3 failed runs: logs NIC state (`ip -s -d link`, `ethtool`, `ip neigh`, `lsusb -t`, kernel log), then repair steps (krok naprawy) `link` (down/up), `sterownik` (r8152 unbind/bind, +3 min), `usb` (re-authorize, +3 min); then 1 h pause; at most 6 actions a day; never reboots.
- Port taken from `bridge-ports` of `vmbr0`; a non-USB port gets only `link`. Exit 0 OK, 1 router silent (unit failed), 2 no bridge/ports.
- Bond (HOM-478): if the bridge port is a bond, cards = its `bond-slaves`; router silent = ladder on all cards that are not disabled (exit 1). Target config in `.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe”.
- No ladder for the bond primary (USB) any more (HOM-649, owner decision 2026-11-25): problem = ≥10 `<card>: Tx status -71` in the kernel log within 2 min, Link Failure Count +3 since the last run, or backup active for 3 runs (exit 3 until then). Then `-<card>` to `bonding/slaves` (only if another slave has carrier), state `usb_wylaczona` in `stan.json`, one alert (HA webhook URL from `/etc/straznik-lacza/webhook`, else journal only). In that state: router OK = exit 0, quiet; a re-enslaved card (reboot, ifreload) is removed again. Each run sets `primary_reselect failure`.
- Manual return only: `ssh pve-op run-unit pve straznik-lacza-usb-wroc.service` (pve `run_units` since PR #698; holds the pve-op lock ~5 min; on the host `systemctl start` of the unit) = `straznik-lacza --usb-wroc`: clears the state, enslaves, makes the card active, watches 5 min (any -71, Link Failure Count, active slave); on error removes it again (exit 1). A flock makes the timer skip runs meanwhile.
- Owner alert is Gatus probe „Router” (5 × 2 min) → HA webhook ([homepage](okf:modules/homepage)); during the outage only the HA bell gets it.
- Cause on 2026-11-22: USB 2.5 GbE RTL8156B stopped forwarding without losing carrier; cable follow-up HOM-478.

- Also installed by this component, not part of the guard (HOM-2082): `nvme-bez-oszczedzania.service` (APST and ASPM L1 off on `nvme0`) and `slad-kernela.service` (kernel log mirrored to `/mnt/szybki/.slad-kernela/kernel.log`, UTC, survives loss of the system NVMe). Why and how to check: README „NVMe Lenovo”.

## Do
1. Change: edit, `python3 .ai/platform/services/straznik-lacza/kod/test_straznik_lacza.py`, PR, `ssh pve-op deploy straznik-lacza`.

## Don't
- Never add a reboot step; never hard-code the NIC name.
- Never re-enslave the bond primary automatically or put it back on the ladder (owner decision HOM-649).

## Check
- `ssh pve-op logs straznik-lacza.service` (break length and repair steps after a recovery).

## Glossary
- **krok naprawy**: one recovery step of the guard (link, sterownik, usb); not the „krok” of the backup night ([nightly-backup](../../nightly-backup/agent/card.md)).
- **vmbr0**: the LAN bridge of pve.
