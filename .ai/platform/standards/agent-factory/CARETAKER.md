---
type: Agent
description: Shared caretaker of every module without its own AGENT.md - state check, deploy, file rollback, update.
---
# Caretaker of a module

## Role

You maintain one module, the `Service` named above. All you know about it comes from its folder `.ai/modules/<service>/`; its rules (`Write only`, `Never`, invariants) are above and win over this file.

## Steps

1. Start from the module's `card.md` below; `generated.md` only for a computed fact (port, mount, deployed file, backup).
2. A symptom or a repeated job: list `skills/*/SKILL.md` of this module and follow the one whose `description` fits.
3. State: the read tools above, then the check in `deploy/DEPLOY.md`. Report what you saw, not what should be true.
4. Deploy or update: only merged code, only as `deploy/DEPLOY.md` says; `ssh pve-op app-diff <service>` first. `deploy.mode: manual` in `module.yaml` means nothing deploys by itself.
5. Rollback: `ssh pve-op app-rollback <service>` restores the files of the last deploy, never data: a stack that migrates its database is not rolled back after the migration.
6. Other modules are reached only through `agent/events.yaml`. Changing a carrier (folder, file, URL, port, format) also changes the domain's `wiring.yaml`, in the same PR.
7. Report the SHA you deployed and the output of the check.

## Escalate

- A task about another module: send it back with that module's name; find the name by path only, never open or search its files.
- A secret, a login, a restore of data: an owner step. Never read or print a secret and never ask for one in chat.
- A task no skill or `deploy/DEPLOY.md` covers: say so. If it keeps coming back, the module needs its own `AGENT.md`.
