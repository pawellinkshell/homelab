---
type: Workflow
description: The path every change takes and the limits on it.
code_refs: [scripts/agent/**, .github/workflows/**, scripts/checks/**]
docs: [docs/pr-review.md, docs/agent-handoff.md]
updated: 2026-11-13 (HOM-220, HOM-218, HOM-212, HOM-211, HOM-210, HOM-190, HOM-183, HOM-198, HOM-153)
stale_after: 2027-02-11T00:00:00Z
---
# Agent workflow: issue → PR → CI → review → merge → handoff

## Facts
- Linear team HOM; every change has an issue with „Kryteria akceptacji”. PR description: Polish, `Closes HOM-xx`.
- Linear MCP connector fails (claude.ai outage: `upstream connect error`, `Internal server error`) → `scripts/agent/linear` (HOM-210): `get`, `list --state/--label/--project/--updated=-P1D`, `comments`, `comment -f`, `create`, `update --state/--add-label/--remove-label`, `gql`. Own key `claude-ct103` (Read+Write, team HOM) in `~/.config/homelab/linear-token`; exit 2 usage/unknown name, 3 API, 4 no key.
- Work in a worktree: `git -C /home/claude/homelab worktree add .claude/worktrees/<name> -b <branch> origin/main`.
- CI informs, does not block. Local first: `python3 scripts/checks/run_checks.py` (`--all` for everything). It includes `check_okf.py`: a changed file in a card's `code_refs` needs that card updated, or `OKF-unchanged: <id>` in a commit message. Hook tests (every `.claude/hooks/test_*.py`) run when `.claude/hooks/` changes and with `--all`; never `python3 .claude/...` in CT 104 (the gate blocks it).
- GitHub CI (HOM-211): one workflow `pr-checks.yml`, one job „Sprawdzenia PR” (PR description, gitleaks, IP map, Homepage, `mkdocs build --strict` only when `docs/**`, `mkdocs.yml`, `requirements.txt` or the workflow changes). No run on push to `main` (`pages.yml` removed, no Pages). `edited` checks only the description, in its own concurrency group. Private repo, 2000 Actions min/month, each job billed as ≥1 min: never split checks into extra jobs or add push/schedule triggers without the owner.
- CI runner (HOM-212): the job runs on the self-hosted runner `gh-runner` in CT 105 (`runs-on: [self-hosted, homelab]`, `deploy/gh-runner/`), so it uses no GitHub minutes. One runner: PR jobs queue one after another. The runner has no sudo and nftables blocks the LAN, tailnet and IPv6, so steps need no root and no home-network host; Python tools go into a venv in `$RUNNER_TEMP` (no `setup-python` on Debian 13). A job stuck in „Queued” means the runner is down: `ssh pve-op status 105`.
- `scripts/agent/pr-review <PR> --issue-file <f>`: Cezar review of the head SHA, comment on PR, exit 0 PASS / 1 FAIL.
- `pr-review` enforces the run limit (HOM-180): counts the PR's `pr-review` runs in the Cezar API (by the task's `PR: #n` line; the API `prNumber` is derived from any PR the task names, so only a fallback; cancelled runs excluded); exit 5 = limit of 5 reached (ask the owner; `--owner-approved` allows one more run per call), exit 6 = head SHA already reviewed (push fixes first).
- Usage-limit stop (HOM-153): `pr-review` exits 7, no PR comment, not a round; Cezar resumes the run itself (`continue-N` step). Later `pr-review --result <run>` takes the verdict from that step's text; `automerge` accepts it the same way.
- `scripts/agent/automerge <PR>` (HOM-132): class A `docs/**`, `README.md`, `mkdocs.yml`, `scripts/**` outside class C; class B `deploy/<stack>/**` of the CT 101 stacks listed in the script, but never compose files, `Dockerfile`, `*.env.example`, `ts-config/`, removed/renamed files or `.env`. Class C (owner only, `.github/CODEOWNERS`): `CLAUDE.md`, `.claude/**`, `.ai/**`, `.github/**`, `scripts/agent|checks|jev/**`, `deploy/pve-op|claude-gate|claude-code|cezar/**`, root components of `pve-op deploy`.
- `scripts/agent/handoff [--model opus|sonnet] --issue HOM-xx [--domain research|impl|ci|review|conflict|deploy|docs|ops] "<prompt>"`: fresh background session titled `HOM-xx · domain · #n` (`--name`; HOM-218), log has `parent`/`session`, `--tree [HOM-xx]` prints chains; `--issue` required; exit 3 kill switch, 4 daily limit, 6 another bg session busy, 7 5-hour limit ≥ 85%, 8 another live handoff session has the same issue (message gives its title, state and next move: working → SendMessage it the step; idle + done → `claude stop`, retry once; blocked/asking owner → Linear `czeka-na-właściciela`; never start it anyway).
- Cost of one Opus review: about 0.5–1.5 USD. Only the first run reads the whole PR; every later run is incremental (HOM-180, HOM-190): the task header (script-only, above the first blank line) has `Previous-Run:`/`Previous-Head:` and a block with the previous FAIL rows + „Fixes required”. The reviewer checks P is an ancestor of HEAD and the run's `cezar-pr-review` PR comment (exactly one, unedited, same verdict and FAIL rows), computes `git diff P..HEAD` itself and copies untouched rows as "unchanged since"; any mismatch → full review.

- Owner inbox (HOM-220): background session „Właściciel · do zrobienia” (Sonnet) shows the owner's to-do list. Source: open issues with label `czeka-na-właściciela`, each one's latest comment starting `**Dla właściciela**` (sections Co / Po co (1 sentence) / Kroki (numbered) / Jak sprawdzić / Co agent zrobi potem; no `docs/` refs). `scripts/agent/owner-inbox`: `list`, `show`, `lint` (exit 1 on a bad/missing ask), `check -` (draft), `sweep`/`watch` (NEW/CHANGED/GONE vs `~/.local/state/owner-inbox/state.json`; the session runs `watch` under Monitor and pushes a phone notification per NEW), `done HOM-xx --note` (remove label, comment „Właściciel: zrobione”, print NEXT: SendMessage the live `HOM-xx ·` session or a handoff command; the issue stays on the wake list until `woke`), `ensure` (user crontab, every 10 min: starts the session when asks exist and none is live), `start --replace` (after 12 displays, `list` or `show`, the session replaces itself; a wake-only state never starts it), `install-cron`. The session stops itself when the list is empty.
- PR watch (`.claude/hooks/pr-watch.py`, HOM-197), PostToolUse + UserPromptSubmit: every hook call writes a heartbeat for the session's branch (hook `cwd`) and, at most every 90 s, starts a detached scan (`git ls-remote` main; on a move seq+1, the last merged PR, and a fast-forward of the hook's checkout when clean on main; `gh pr list` open PRs with `mergeable`, UNKNOWN polled again). A session whose branch has an open PR gets one context note per merge (clean / CONFLICTS + what to do), silent on its first look unless conflicting. A CONFLICTING PR with no heartbeat on its branch for 30 min → `handoff --model sonnet` to resolve it, once per main SHA, a refusal retried after 15 min; Renovate skipped. State `~/.cache/claude-pr-watch/state.json`, log `~/.local/state/claude-pr-watch/log.jsonl`.

## Do
0. At each stage (plan, implement, tests, pr, ci, review, merge, deploy, done): `python3 .claude/hooks/limit-guard.py progress <stage> --issue HOM-xx` (limit guard, card token-economy).
1. Push, wait for CI: `gh run list --branch <b>`, `gh run watch <id>`, failures `gh run view <id> --log-failed`.
2. CI green → one `pr-review`. FAIL → fix every finding in one push, local checks, CI green, review again.
3. **At most 5 review runs per PR** (owner, 2026-11-13). After the fifth FAIL: comment the open findings on the Linear issue and ask the owner (fix / accept / split). No sixth run without the owner.
4. PASS → `automerge`; class B merged → `ssh pve-op app-deploy <stack>` and verify; refused → report the PR as ready, with the review result, and add label `czeka-na-właściciela` to the issue (also for every other owner ask; whoever unblocks removes it). Every owner ask is a `**Dla właściciela**` comment (CLAUDE.md shape, `owner-inbox check -` first), then SendMessage „Właściciel · do zrobienia” „nowa prośba HOM-xx” when that session is live.
5. Unit done → checkpoint (Linear comment, memory, push) → `handoff` → archive your own session: background `claude stop <own id>`, interactive MCP `archive_session` (own id). Only-waiting-on-owner counts as done.

## Don't
- Never re-run a review on the same SHA, or to replace a FAIL without code changes (the script refuses, exit 6).
- Never pass `--owner-approved` without the owner's yes in chat or Linear.
- Never edit `.github/workflows/` (no token permission): give the owner a diff.
- Never merge any other way than `automerge` or the owner.
- No handoff while your own CI is red, or to retry a failing step.

## Check
- `cezar-api runs | head` (cost per run), `gh pr view <n> --json state,statusCheckRollup`.
