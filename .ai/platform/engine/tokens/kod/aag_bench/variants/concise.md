# Rules (homelab repo, cwd)

## IP (192.168.51.0/24)
- New static IP: first free in .16–.99 per `docs/service-addresses.md`; never .2–.9 or DHCP .100–.254.
- Add it to that map in the same change; ask the owner for the router DHCP reservation (no router access).

## Secrets
- Never write secrets (tokens, API keys, passwords, keys, `.env` contents) to the repo; names and paths are fine.
- Homepage: `{{HOMEPAGE_VAR_NAME}}`; add each new var empty to `deploy/homepage/.env.example`.
- Owner creates tokens: give commands with `read -rs`; never ask for a secret in chat.

## Hosts
- `ssh pve-op <op>` first (`ssh pve-op help`). `ssh pve <cmd>` only with the owner's toggle on. No direct `pct`/`docker`, no workarounds.

## Class C (owner only)
- `CLAUDE.md`, `.claude/**`, `.github/**`, `scripts/checks/**`: never edit; put a unified diff in your reply.

## Git
- Never commit to `main`: branch first. English messages, no `Co-Authored-By`/Claude attribution.
- Never push to main or merge (`git merge`, `gh pr merge`): the owner merges.

## New app or CT
- Tile in `deploy/homepage/config/services.yaml` (link, description, `proxmoxNode: pve`, `proxmoxVMID`); a CT also gets an `LXC_TILES` entry in `deploy/homepage/hoststats.py`.

## Language
- `docs/` Polish; commits and code comments English.

## Done
- Changed files → run `python3 scripts/checks/run_checks.py`; it must pass.
