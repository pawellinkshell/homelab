---
type: Module
description: Jev: command gate hook in Cezar runs (hard rules, .claude/ reads, git disk reads) and Jev measurements (NO-GO decisions).
domain: agent-factory
code_refs: [scripts/jev/**]
docs: [docs/jev.md]
generated: {by: claude-code/homelab, at: 2026-11-25T03:20:00Z}
stale_after: "2027-02-22"
---
# Jev command gate and measurements

Part of [cezar](cezar.md) (runs in CT 104). Gate tests: [agent-eval](agent-eval.md).

## Facts
- Jev command gate (`scripts/jev/`): `PreToolUse` hook in `/etc/claude-code/managed-settings.json`; triage runs in shadow mode. Hard rules also stop the vault (HOM-134): `bw`/`rbw`, `sejf-agent`, `Bitwarden CLI` data, `BW_SESSION`/`BW_CLIENT*`, `127.0.0.1:8222`, `vw-data`, and (HOM-228) `sekret` with a `-`/`/dev`/`/proc` target or loaded as inline code. Lane 2 (`pve_gate.py`, HOM-476): vault in CT 109, rules cover any guest: `/opt/vaultwarden` only via its compose file, no `docker exec|cp` on the vault containers (card host-access). Action matrix hook (HOM-395): `cezar-repo-sync` installs `.claude/hooks/macierz-akcji.py` to `/usr/local/lib/jev-gate/` before the managed settings that name it; acts only when a run has a role (`HOMELAB_ROLA` or run worktree `.claude/rola`); Cezar does not set one yet. Card [agent-workflow](agent-workflow.md). Action-matrix hook (HOM-395): managed settings run `python3 -I /usr/local/lib/jev-gate/macierz-akcji.py` before every Bash call; `cezar-repo-sync` installs that file from main. If the file is missing, every Bash call in every run fails with Errno 2 (pr-review `3bd883b9` 2026-11-23 failed this way); fix: `ssh pve-op deploy cezar`, then `ssh pve-op run-unit 104 cezar-repo-sync.service`.
- Lane 2 pve gate (`scripts/jev/pve_gate.py`, HOM-495): `_tree_copy_rule` stops a recursive copy of a bare root `/` or `/opt` on any host or guest (`tar`/`bsdtar`, `cp -r|-R|-a`, `rsync`, `zip`, `7z`, `rclone`, `restic`, `borg`, `kopia`, `find … -exec`), also on words after a runner (`flock`, `strace`, `xargs`); relative words are checked against every directory the text entered (`cd`/`pushd` with options, `env -C|--chdir`, `sudo -D`, `tar -C`; nothing is dropped, so `popd`/`cd -` cannot hide /opt), and any copier after `find /opt|/` (`| cpio`, `| xargs tar`) stops; `/opt/<stack>`, `ls`/`du /opt` stay open. `--measure` must stay unchanged on approved rows.
- Gate and `.claude/` (HOM-198): `~/.claude` is always denied; a run worktree's own `.claude/` is read-only: Read/Grep/Glob on its absolute path (realpath must stay in the worktree, no `.credentials`), or `git diff|show|log|ls-files|ls-tree|cat-file` with a relative pathspec (`HEAD:.claude/x`, `-- .claude/`), only when the hook's cwd is a run worktree and the command is just such git segments piped into filters (no cd, no `GIT_*`, no outside path: implicit `git diff --no-index` follows symlinks; `blame`/`grep` excluded). Edit/Write, `python3 .claude/...` and `cat .claude/...` stay blocked; hook tests run via `run_checks.py` (`HOOK_TESTS` = every `.claude/hooks/test_*.py`).
- Gate allowlist and disk reads (HOM-199): `git diff|blame|grep` go to Jev, not the allowlist, with `--no-index`, `--contents`, `--untracked`, `-C`, or a path outside the repo (`/`, `~`, `$`, `..`): `git diff <link> /dev/null` silently becomes `--no-index` and follows a symlink a PR can commit.
- Jev measurements (docs/jev.md, HOM-72 method): `scripts/jev/renovate_notes.py run|report` (HOM-302) scores 81 labelled release notes (`scripts/jev/data/renovate_notes.jsonl`, answers cached in `scripts/jev/results/`); question and chunking are imported from `scripts/smoke/notatki.py`, so the measurement and the renowacja step stay identical.
- Jev per-message model choice (jev-router, HOM-301): NO-GO 2026-11-15; replay `scripts/jev/router_replay.py` (offline, no install), results in `docs/jev.md`. Do not install jev-router; its default config sends the `fast` tier to ollama.com.
- Jev for background-session state (HOM-303): NO-GO, measurement only (`scripts/jev/sesje_stan_pomiar.py`, 153 tails, 87%); the supervisor saving (~13% of a tick) comes from one script call, not from Jev. Do not send session log tails to Jev.
