---
type: Guide
description: Flow of the nightly backup chain across Lenovo PVE, ASUS PBS, Home Assistant, data domains, offsite storage, morning verification and manual ASUS power.
domain: data-continuity
code_refs: []
docs: [.ai/domains/README.md, .ai/infra/nodes/asus/kod/README.md, .ai/platform/services/nightly-backup/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T01:29:50Z}
stale_after: "2027-03-06"
---
# Flow: nightly backup (Noc kopii)

Crosses `infra` (`lenovo`, `asus`, `nas`), `data-continuity`, `platform`, `papers-and-money`, `personal-data`, `home` and `agent-factory`. Part of [flows](okf:platform/flows). Detail stays in [backup](../../../okf/backup.md) and [event-hosts](../../../okf/event-hosts.md).

## Facts
- 1. **Wake & strip:** `wake-pbs-for-backup` on `pve` calls the HA plug webhook and sends WoL to ASUS PBS — [lenovo](okf:infra/nodes/lenovo), [asus](okf:infra/nodes/asus), [homeassistant](okf:modules/homeassistant), [backup standard](okf:platform/standards/backup).
- 2. **vzdump & dumps:** `vzdump all=1` triggers `vaultwarden` DB copy (`backup.vault.copied`) and `zrzuty-baz` (`backup.dumps.written`, incl. `firefly` and `spliit`) — [vaultwarden](okf:platform/services/vaultwarden), [firefly](okf:modules/firefly), [spliit](okf:modules/spliit).
- 3. **Data `pxar` & iPhone:** `paperless.export.done` precedes Crucial and `nas` `pxar` copies across `papers-and-money` and `personal-data`; `iphone-kopia` backs up on ASUS/CT 201 and posts `backup.iphone.done` to HA — [data-continuity](okf:domains/data-continuity), [paperless](okf:modules/paperless), [personal-data](okf:domains/personal-data), [nas](okf:infra/nodes/nas), [iphone-kopia](okf:modules/iphone-kopia), [iphone-kopia ct](okf:infra/compute/iphone-kopia).
- 4. **Power-off:** `pbs-poweroff` (waiting for `iphone-kopia`) shuts down ASUS and triggers strip-off; the ASUS window ends here — [data-continuity](okf:domains/data-continuity), [backup standard](okf:platform/standards/backup).
- 5. **Offsite (separate timer, after the ASUS window; schedule in the owning card):** the `kopia-poza-domem` timer on `pve` sends restic snapshots offsite and emits `backup.offsite.sent`; its state feeds `vzdump-check` — owner: [backup](../../../okf/backup.md) („Offsite”), [backup standard](okf:platform/standards/backup).
- 6. **Verdict & alerts:** `vzdump-check` judges the night (`pve-control`); `zdarzenia-hostow` imports `backup.step.*` to the ledger, opens a Linear bug on invariant failure and sends one phone notice (HOM-2267; also in the evening when the strip plug is unreachable), and `homepage` renders tiles — [vzdump-check](okf:platform/services/vzdump-check), [pve-control](okf:infra/compute/pve-control), [homepage](okf:modules/homepage), [claude](okf:infra/compute/claude).
- 7. **Manual ASUS power:** owner buttons in `claude-gate` emit `host-access.power.requested` for `asus-zasilanie` — [claude-gate](okf:platform/engine/claude-gate), [host-access](okf:platform/standards/host-access).

## Do
- Deploy backup-chain changes outside the nightly window and check `vzdump-check` plus ledger steps next morning — [backup standard](okf:platform/standards/backup).

## Don't
- Never power off ASUS or touch host power inside the backup window — [backup standard](okf:platform/standards/backup).

## Check
- `ssh pve-op logs pve vzdump-check.service --since 1d` and `.ai/platform/engine/ledger/kod/zdarzenie noc YYYY-MM-DD` (in [backup](../../../okf/backup.md)).
