---
type: Module
description: nvme-lenovo on pve: no power saving on the system NVMe, and the kernel log mirrored to the Crucial USB disk so it survives the loss of that disk.
code_refs: [.ai/platform/services/nvme-lenovo/kod/**, .ai/platform/services/nvme-lenovo/agent/events.yaml, .ai/platform/services/nvme-lenovo/agent/invariants.yaml, .ai/platform/services/nvme-lenovo/agent/agent.yaml]
docs: [.ai/platform/services/nvme-lenovo/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T02:19:32Z}
stale_after: "2027-02-27"
---
# Lenovo system NVMe (service card)

Host component on `pve` (HOM-2082, kernel panic 2026-12-28 after the NVMe disappeared). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- `nvme-bez-oszczedzania.service` (oneshot): APST off (`pm_qos_latency_tolerance_us=0`) and ASPM L1 off (`link/l1_aspm=0`) on `nvme0`; stopping it restores `100000` and `1`.
- `slad-kernela.service`: process locked in RAM, copies `/dev/kmsg` to `/mnt/crucial/.slad-kernela/kernel.log` (USB disk, directory `0700` of host root; UTC, `# alive` after 60 s of silence, one rotated file at 20 MB).
- Cause of the loss is not proven; on 2026-12-23 the disk's PCIe port already logged a fatal AER error that recovered.

## Do
1. Change: edit, `python3 .ai/platform/services/nvme-lenovo/kod/test_slad_kernela.py`, PR, `ssh pve-op deploy nvme-lenovo`.

## Don't
- Never move the kernel log onto the system NVMe.

## Check
- `ssh pve-op status pve slad-kernela.service`.
- Kernel and NVMe errors: `ssh pve-op kernel-errors --since <UTC>Z` (journal and the USB copy; exit 1 = a source was not read fully, HOM-2247). Only the APST/ASPM values need the host commands in the README.
