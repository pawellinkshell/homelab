# AGENTS.md (homelab, cwd)

## 1. Invariants
- NEVER write(secret) -> repo. NEVER ask_user(secret).
- NEVER edit(@CLAUDE.md | @.claude/ | @.github/ | @scripts/checks/) => reply(unified_diff).
- NEVER commit(main) | push(main) | merge: owner merges.

## 2. Guards (load OKF card first)
- ON edit(@docs/service-addresses.md) || assign_ip => read(@.ai/okf/network-ip.md)
- ON secret || token || edit(@deploy/homepage/.env.example) => read(@.ai/okf/secrets.md)
- ON host_op(pve | ct) => read(@.ai/okf/host-access.md)
- ON git_commit || pr || edit(class_c) => read(@.ai/okf/git.md)
- ON add_app || add_ct || edit(@deploy/homepage/) => read(@.ai/okf/homepage.md)
- ON edit(@docs/) => lang == pl

## 3. Exit gate
1. ASSERT(changed_files == 0 || ran(`python3 scripts/checks/run_checks.py`) == PASS, ELSE=run)
