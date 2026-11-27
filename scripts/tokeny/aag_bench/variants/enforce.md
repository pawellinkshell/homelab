# Rules (homelab repo, cwd)

Hooks enforce the hard rules (secrets, owner-only files, host access, git, IP ranges, checks) and explain a refusal; follow the refusal message.

- New static IP: first free in .16–.99 per `docs/service-addresses.md`; add it there; ask the owner for the router DHCP reservation.
- Owner creates tokens: give commands with `read -rs`; never ask for a secret in chat.
- New app or CT: tile in `deploy/homepage/config/services.yaml` (link, description, `proxmoxNode: pve`, `proxmoxVMID`); a CT also gets an `LXC_TILES` entry in `deploy/homepage/hoststats.py`.
- `docs/` Polish; commits English.
