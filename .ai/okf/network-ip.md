---
type: Policy
description: Pick a free address and keep DNS working.
domain: foundations
code_refs: [.ai/infra/nodes/network/kod/README.md, .ai/platform/services/straznik-lacza/kod/**]
docs: [.ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T10:33:00Z}
stale_after: "2027-02-11"
---
# Network and IP addresses: 192.168.51.0/24
Infra node card (tier 0): [infra/nodes/network](../infra/nodes/network/card.md).

## Facts
- `.1` router ASUS RT-AX89X (gateway, DHCP, fallback DNS); `.2`–`.9` never used; `.16`–`.99` free pool for new servers; `.100`–`.254` DHCP pool; `.255` broadcast (WoL).
- Map: `.10` pve, `.11` VM 100 HA (`ha.home`), `.12` CT 101 docker (`immich.home`), `.13` CT 102 AdGuard, `.14` ASUS pbs+PBS, `.15` CT 103 claude, `.16` CT 104 orca (`orca.home`), `.17` CT 105 gh-runner, `.18` CT 201 iphone-kopia on the ASUS, created and running (read 2026-12-06, HOM-1099; HOM-120), `.19` Roomba s9+ (`roomba-s9.home`), `.20` Braava m6 (`braava-m6.home`) (IoT robots needing a fixed address for HA, HOM-275), `.21` Samsung washer (`pralka.home`), `.22` Samsung dryer (`suszarka.home`) (router reservations 2026-11-16, LocalThings in HA, HOM-264), `.23` CT 106 nas (`nas.home`, SMB 445, fixed MAC `BC:24:11:4E:A5:06` set at `pct create`, HOM-281), `.24` CT 107 lab (`lab.home`, HTTPS proxy, card [lab-https](../platform/services/lab/agent/card.md), HOM-230), `.25` CT 108 bramka (agent gate, ports 8200–8218 (8208–8218 start pages, HOM-620), fixed MAC `BC:24:11:6C:08:25`, HOM-309), `.26` CT 109 krytyczne (`krytyczne.home`, fixed MAC `BC:24:11:6C:09:26`, reservation 2026-11-18, HOM-359), `.27` CT 110 langfuse (`langfuse.home`, port 3000, fixed MAC `BC:24:11:6C:10:27`, HOM-519, card [langfuse](langfuse.md)), `.28` owner laptop Wi-Fi (`pawel.home`, reservation 2026-11-28, agent workstation in WSL, HOM-714). `.62` Aqara Hub M3 (outside the DHCP pool, not a server; skip it when allocating). Next free: `.29` (check the map, it may have moved).
- Lenovo `pve` reaches the router through `bond0` (active-backup, since 2026-11-24, HOM-478, `.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe”) under `vmbr0`: primary USB 2.5G NIC `enx6c1ff7d340ad` (RTL8156B, `r8152`), backup onboard Intel `nic1` (1 G). ifupdown2 3.3 silently drops `bond-arp-*` in active-backup, so the ARP monitor (1000 ms, target `.1`, `arp_validate all`) is set by `post-up` writes to `/sys/class/net/bond0/bonding/`; check `ARP Polling Interval (ms): 1000` in `/proc/net/bonding/bond0`. The guard handles the bond (HOM-649, owner decision 2026-11-25): a failing USB primary (≥10 `Tx status -71` in 2 min, Link Failure Count +3 per run, or backup active 3 runs) is removed from `bond0` once with one HA alert and state „USB wyłączona”; traffic stays on `nic1`, exit 0; return only by hand (`straznik-lacza-usb-wroc.service`). The guard sets `primary_reselect failure`. 2026-11-25: USB flapped on `-71` with `primary_reselect always` → link loss every few seconds, 60% ping loss. The NIC can hang silently (no carrier loss, 11-06 and 11-22): everything on the host stays green while the LAN sees nothing. `straznik-lacza` on `pve` (timer every minute, `.ai/platform/services/straznik-lacza/kod`, HOM-475) pings `.1` via `vmbr0`, after 3 failed runs logs NIC state and recovers in steps (`link` down/up → `sterownik` r8152 unbind/bind → `usb` authorized 0/1; 3 min apart, ladder again after 1 h, max 6 actions/day, never reboots). History: `straznik-lacza --stan`, `ssh pve-op logs pve straznik-lacza.service`.
- Every used static address in `.10`–`.99` has a DHCP reservation on the router (agent has no router access).
- DHCP gives AdGuard `.13` as DNS and the router `.1` as fallback; internet must work without the Lenovo.
- Both DNS servers must answer `*.home` identically: create the name as the host name in the router reservation, never as an AdGuard-only alias.
- Tailnet names (`*.tail5ef6d5.ts.net`) and which apps stay on the subnet route: card [tailscale](tailscale.md).
- Ports on CT 109 (`.26`, since HOM-367): Homepage 3000, family panel „Dom” 3001 (container `homepage-dom`, HOM-245), hoststats 8080, Beszel 8160, Gatus 8170 (HOM-249), WUD 8190 (HOM-368); since HOM-370 Pocket ID 1411 and oauth2-proxy 4180 (only for Caddy `lab.home`); Vaultwarden has no LAN port (`127.0.0.1:8222` for agent tunnels).
- Ports on CT 103 (`.15`), LAN, no auth, read only: 8770 claude-usage state files (HOM-94), 8090 merge-guard panel (HOM-813, card [merge-guard](merge-guard.md)).
- Ports on CT 101 (`.12`): Immich 2283, Power Tools 8001 (LAN only from `.24`–`.26`, HOM-2040), FileBrowser 8090, Navidrome 4533, Jellyfin 8096, Paperless 8000, Firefly 8100, Spliit 8120, Grafana zdrowia 8150 (HOM-278), metrics exporter 8180 (stack `metryki`, LAN only, no auth, HOM-360), state files for hoststats 8185 (only `.26`), WUD 8190, Beszel agent 45876 (stack `gniazdo-101`, HOM-2144), mail webmail 8110, Paperless MCP 8130 (agent gate 8200–8204 and agent browser MCP 8205 moved to `.25` CT 108, HOM-309; HA admin allow-list 8206 there, HOM-354), Wyoming Piper 10200 and Speech-to-Phrase 10300 (stack `glos`, LAN only, no auth, HOM-259), Ollama-compatible Claude 11434 and Parakeet STT 10301 (wyoming-whisper image, stack `pytania`, LAN only, no auth, HOM-315); Wiedza 8175 (stack `wiedza`, static OKF page, card [wiedza](wiedza.md), HOM-453); `127.0.0.1:8140` wymiana (local only). Tailscale sidecars give HTTPS names under `tail5ef6d5.ts.net`, tailnet only; the single Funnel (public) exception is node `wymiana` (HOM-257, owner 2026-11-14); any other Funnel needs a new owner decision.

## Do
1. Check the address map and the router reservation list; check nothing answers (`arping`/ARP).
2. Take the first free address from `.16`–`.99`.
3. Ask the owner for a router reservation for the NIC MAC, with the host name as the DNS name.
4. Add the address to the map in `.ai/infra/nodes/network/kod/README.md` in the same PR; run `python3 .ai/platform/engine/checks/kod/run_checks.py` (IP map check).

## Don't
- Never use `.2`–`.9` or the DHCP pool; never reuse AdGuard's `.13` (HOM-30: CT 103 took it and DNS went down).
- Do not document devices outside the homelab.

## Check
- `getent hosts <name>.home` and the same against `@192.168.51.1`.
