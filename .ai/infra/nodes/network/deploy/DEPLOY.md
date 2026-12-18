# Deploy on node `network`

Deploy knowledge for the network layer. Code stays in `deploy/` until T8 (HOM-867, D1); this file only routes. Card: [network](../card.md).

- Link guard: code in `.ai/platform/services/straznik-lacza/kod/` (manifest `"targets": ["pve"]`), a pve-op `[deploy]` component (class B). Change it with its test `python3 .ai/platform/services/straznik-lacza/kod/test_straznik_lacza.py`, merge, then `ssh pve-op deploy straznik-lacza`. [`.ai/platform/services/pve-op/kod/policy.toml`; service card [straznik-lacza](../../../../platform/services/straznik-lacza/agent/card.md)]
- Manual return of the USB NIC to `bond0`: `ssh pve-op run-unit pve straznik-lacza-usb-wroc.service` (holds the pve-op lock about 5 min). [`.ai/platform/services/straznik-lacza/kod/README.md`]
- Router (DHCP reservations, DNS, firmware), Tailscale admin and `/etc/network/interfaces` on `pve`: owner only, no pipeline. [`CLAUDE.md` „Host access”; `.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe”]
- AdGuard (CT 102): no deploy component; pve-op only restarts it, snapshots and upgrades packages. [service card [adguard](../../../../platform/services/adguard/agent/card.md)]
