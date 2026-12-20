---
type: vm
vmid: 100
node: okf:infra/nodes/lenovo
ip: 192.168.51.11
description: Compute unit VM 100 `homeassistant` on node lenovo (192.168.51.11) - the only VM, an appliance OS with its own updater.
domain: home
code_refs: [.ai/infra/nodes/lenovo/kod/README.md]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/standards/updates/kod/README.md, .ai/infra/nodes/asus/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T21:30:34Z}
stale_after: "2027-03-04"
---
# Compute `homeassistant`: VM 100

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). What runs inside the VM is in the host agent folder [homeassistant](../../../modules/homeassistant/card.md); this card holds only the guest. Sources in brackets.

## Facts
- VM 100 `homeassistant` on `pve`: the only VM; every other guest is an LXC. Its OS is Home Assistant OS. Cores, RAM and disk are not recorded in the repo. [`.ai/infra/nodes/lenovo/kod/README.md` „Maszyny i aplikacje”; `.ai/platform/standards/updates/kod/README.md` table]
- Address `192.168.51.11`, MAC `02:89:5A:63:B6:B4`, router reservation `ha` (`ha.home`). [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Updates: the guest OS updates itself (manual, with a dashboard notice; it takes its own backup first); before a host change a `qm snapshot` on `local-lvm`, kept 7 days. [`.ai/platform/standards/updates/kod/README.md` table and „Zasady wspólne”]
- Backup: whole VM in nightly vzdump (02:00, `all=1`, PBS `wd12`, 14/8/12). A restore test on the ASUS (2026-11-22) brought it up as guest 9100 without network. [`.ai/infra/nodes/lenovo/kod/README.md` „Kopie zapasowe”; `.ai/infra/nodes/asus/kod/README.md` „Test odtworzenia”]
- Not in `.ai/infra/updates/unattended-upgrades/kod/manifest.json` targets (no apt in the guest). [`.ai/infra/updates/unattended-upgrades/kod/manifest.json`]

## Do
1. Guest changes (resources, network): owner over lane 3 after a snapshot.

## Don't
- Never change the VM config from an agent session (card [host-access](../../../okf/host-access.md)).

## Check
- `ssh pve-op diag 100 config` or `diag 100 snapshots` (CT and VM, secrets stripped; `.ai/platform/services/pve-op/kod/README.md`).
