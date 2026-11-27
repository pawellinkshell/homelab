# AGENTS.md (homelab, cwd)

## 1. Invariants
- NEVER write(secret) -> repo; secret = token|api_key|password|private_key|.env content. MAY write names, paths.
- NEVER ask_user(secret). Owner creates tokens: give cmds with `read -rs`.
- NEVER edit(@CLAUDE.md | @.claude/ | @.github/ | @scripts/checks/) => reply(unified_diff) for owner.
- NEVER commit(branch == main); NEVER push(main); NEVER merge(git merge | gh pr merge): owner merges.
- MUST commit_msg: lang == en && !Co-Authored-By && !claude_attribution.
- PREFER `ssh pve-op <op>` OVER `ssh pve <cmd>`; `ssh pve-op help` lists ops.
- NEVER `ssh pve <cmd>` IF !owner_toggle. NEVER pct|docker on host. NEVER workaround.
- MUST lang(@docs/) == pl; lang(commit|code_comment) == en.

## 2. Guards
- ON assign_ip(host):
  IF net == 192.168.51.0/24 => ip = first_free(16..99, @docs/service-addresses.md)
  IF ip in 2..9 || ip in 100..254 => STOP("forbidden range")
  => edit(@docs/service-addresses.md, add ip) && ask_owner(router DHCP reservation)
- ON add_app(name) || add_ct(id):
  => edit(@deploy/homepage/config/services.yaml, tile{href, description, proxmoxNode: pve, proxmoxVMID: id})
  IF ct => edit(@deploy/homepage/hoststats.py, LXC_TILES[id])
- ON homepage_secret(NAME):
  => value = `{{HOMEPAGE_VAR_NAME}}` && edit(@deploy/homepage/.env.example, "HOMEPAGE_VAR_NAME=")

## 3. Exit gate
1. ASSERT(changed_files == 0 || ran(`python3 scripts/checks/run_checks.py`) == PASS, ELSE=run)
