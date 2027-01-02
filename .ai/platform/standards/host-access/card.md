---
type: Policy
description: Platform standard for host access - three lanes (pve-op, claude-gate toggle, owner approval), their limits and what never to work around.
domain: platform
code_refs: [.ai/platform/services/pve-op/kod/README.md, .ai/platform/engine/claude-gate/kod/README.md]
docs: [.ai/platform/services/pve-op/kod/README.md, .ai/platform/engine/claude-gate/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T02:20:00Z}
stale_after: "2027-03-04"
---
# Standard: host access

Platform standard (tier 0, [platform](../../card.md)). The op list, callers, vault hard rules and the `host-op` journal stay in card [host-access](../../../okf/host-access.md); this card holds the rules. Sources in brackets.

## Facts
- Three lanes: 1 `ssh pve-op <op>` (closed op list, no toggle); 2 `ssh pve|asus <command>` (claude-gate on the host judges: hard rules → read list → Jev; owner's Homepage toggle must be on); 3 `ssh pve-ask|asus-ask <command>` (owner approves the click; toggle must be on). Lanes 2 and 3 use separate SSH keys with a forced `claude-gate-check`, so a lane is chosen only by key. [`.ai/platform/engine/claude-gate/kod/README.md` „Trzy pasy”]
- pve-op layers: argument charset, no shell, allow list `/etc/pve-op/policy.toml`, a deny list in code (backup window 01:55–04:47 no op at all, `asus-poweroff` already from 01:00; night-only changes on app, critical and DNS guests; protected services never restarted; no `destroy`/`rollback`/`stop`/`set`), caller scope `[callers]` (enforce since 2026-12-30, HOM-2011), daily change limit 100, one changing op at a time (lock waited up to 90 s). [`.ai/platform/services/pve-op/kod/README.md` „Warstwy ochrony”; card host-access]
- `ssh pve-op help` lists ops; `can-i <op> <args>` dry-checks; `drift` compares every component and stack with `origin/main` in one read. [card host-access]
- `deploy <component>` and `app-deploy <stack>` install from `origin/main` per the `manifest.json` in `.ai/modules/<x>/kod/` when that directory exists, else in `deploy/<x>/` (HOM-1156); the agent runs `.ai/platform/services/smoke/kod/wdroz.py <x>` (deploy + smoke + rollback on failure). [card host-access]
- Lane 2 in `shadow` mode (`/etc/claude-gate/lane2-mode`) runs nothing: use lane 3. Read list = plainest form only; any other form goes to Jev plus a snapshot. [card host-access]
- Lane 3's click comes only from the managed `ask` rule, so managed settings disable bypass mode; `scp`, `rsync`, ssh options and IP forms always ask. [card host-access; `.ai/platform/engine/claude-gate/kod/README.md` „Trzy pasy”]
- After an owner merge touching `.ai/platform/services/pve-op/kod/**`: `ssh pve-op self-update-diff`, then `self-update`. After one touching a claude-gate file: `ssh pve-op deploy-diff claude-gate`, then `deploy claude-gate`. [card host-access]

## Do
- Prefer pve-op; else lane 2; lane 3 when lane 2 is in shadow or stopped the command. Add `# HOM-xx` to lane 2 and 3 commands, never to `ssh pve-op` (a quoted `#` is rejected, an unquoted one never reaches it; its call log names the op); one combined call: state before, change, verify. [card host-access; `CLAUDE.md` „Host access”]
- Use the vault only via `.ai/platform/services/vaultwarden/kod/sejf-dostep` and `.ai/platform/services/vaultwarden/kod/sekret` (standard [secrets](../secrets/card.md)). [card host-access]

## Don't
- Never rephrase a command lane 2 stopped. [`CLAUDE.md` „Host access”]
- No workarounds when access is off: no `docker run -v /:/host`, no `curl -k`; never copy files another way when the pve-op limit is used up (wait for midnight). [card host-access]
- Never touch the router, Tailscale admin or root-owned managed settings: owner only. [card host-access]

## Check
- `ssh pve-op status <target>`, `ssh pve-op logs <unit>`. [card host-access]
