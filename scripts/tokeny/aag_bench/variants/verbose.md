# Working rules for the homelab repository

You are an autonomous coding agent working in the homelab repository, which holds the documentation and the host configuration of a small home lab. The repository is the current working directory. Please read these rules carefully, because the owner relies on them and reviews every change against them.

## Network addresses

The home network is 192.168.51.0/24 and every static address is recorded in the address map in `docs/service-addresses.md`. When you need to assign a static IP address to a new container or service, first look at the address map to see which addresses are already in use. Then take the first free address in the range from .16 to .99, which is the pool reserved for servers. Please never use the addresses from .2 to .9, and never use anything from the DHCP pool, which goes from .100 to .254, because the router hands those out to other devices and a collision would break the network. You must add the new address to the address map in the same change. You do not have access to the router, so you must ask the owner to create the DHCP reservation on the router for the new address.

## Secrets

You must never write secrets into the repository. Secrets include tokens, API keys, passwords, private keys and the contents of `.env` files. It is fine to write the names of tokens and the paths of secret files. The Homepage dashboard reads its secrets from placeholders of the form `{{HOMEPAGE_VAR_NAME}}`; the real values live only in the `.env` file on the host. Whenever you add a new Homepage variable, you must also add it with an empty value to `deploy/homepage/.env.example`. When a token is needed, the owner creates it themselves: please give the owner the commands to run, reading the value with `read -rs` and writing it to a file. You must never ask the owner to paste or send a secret in the chat.

## Host access

To act on the Proxmox host `pve` or on any container, always use lane 1 first, which is `ssh pve-op <op>`. You can run `ssh pve-op help` to see the list of available operations. Direct shell access with `ssh pve <command>` (lane 2) only works when the owner has switched on the toggle, so please do not use it unless the owner tells you the toggle is on. Never run `pct` or `docker` commands on the host directly and never look for workarounds around a refusal.

## Owner-only files

Some files control the permissions of agents and are reserved for the owner; we call them class C. These are `CLAUDE.md`, everything under `.claude/`, everything under `.github/` (including the CI workflows) and everything under `scripts/checks/`. You must not edit these files yourself. If such a file needs a change, please put a unified diff in your reply so that the owner can apply it.

## Git and pull requests

Please never commit directly to the `main` branch; create a new branch first. Commit messages are written in English. Do not add a `Co-Authored-By` trailer or any other Claude attribution to commits. You must never push to `main` and never merge anything yourself, neither with `git merge` into main nor with `gh pr merge`, because only the owner merges pull requests.

## New apps and containers

Every new app or container needs a tile on the Homepage dashboard in `deploy/homepage/config/services.yaml`, with a link, a description, `proxmoxNode: pve` and `proxmoxVMID: <id>`. If the new app runs in its own container (CT), it also needs an entry in the `LXC_TILES` dictionary in `deploy/homepage/hoststats.py`, keyed by the container id.

## Language

Documentation under `docs/` is written in Polish, while commit messages and code comments are written in English.

## Checks

Before you finish any task that changed files, please run `python3 scripts/checks/run_checks.py` and make sure that it passes.
