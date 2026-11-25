---
type: Workflow
description: The path every change takes (issue → PR → CI → review → merge → handoff) and its limits; details in linked cards.
domain: agent-factory
code_refs: [scripts/agent/linear, scripts/higiena/**, .github/workflows/**, scripts/checks/run_checks.py, scripts/checks/check_commits.py, scripts/checks/check_okf.py, .gitattributes, scripts/agent/test_linear.py]
docs: [docs/pr-review.md, docs/agent-handoff.md, docs/event-storming.md]
generated: {by: claude-code/homelab, at: 2026-11-25T08:30:00Z}
stale_after: "2027-02-11"
---
# Agent workflow: issue → PR → CI → review → merge → handoff

Related: [pr-review](pr-review.md) (review runs, labels, automerge classes), [handoff](handoff.md) (next session), [verifiability](verifiability.md) (which checks, can the issue run), [event-ledger](event-ledger.md), [owner-loop](owner-loop.md) (nadzorca, owner answers; links to [owner-inbox](owner-inbox.md), [pr-watch](pr-watch.md), [pr-timer](pr-timer.md)), [agent-memory](agent-memory.md) (decisions, policies, okf), [cezar](cezar.md), [token-economy](token-economy.md) (model, session length, handoff cost).

## Facts
- Linear team HOM; every change has an issue with „Kryteria akceptacji”. PR description: Polish, `Closes HOM-xx`.
- Spec-kit patterns (HOM-611, template in `deploy/cezar/README.md`; no spec-kit install, no `.specify/`, `tasks.md`, BMAD roles): (1) open questions gate: implement only when the issue's „Pytania otwarte” is empty, „brak” or missing; each `[NIEJASNE: …]` is an owner ask (`scripts/agent/kryteria-dowody --issue-file F --pytania`, exit 1 = open). (2) PR „Weryfikacja” has one line `A<n>: …` per criterion with a `command`/result, SHA or `N/A: <reason>`; missing = review FAIL (row E). (3) A PR that changes a card has „Delta karty” (Dodane / Zmienione / Usunięte). (4) New Cezar service: `events.yaml` first (card [cezar](cezar.md)). Details: [pr-review](pr-review.md).
- Linear: `scripts/agent/linear` first (HOM-210, HOM-344; MCP only for what the CLI cannot do, also the fallback in a claude.ai outage): `get` (with relations, links), `list --state/--label/--project/--updated=-P1D`, `comments [--last N]`, `comment -f [--key K]`, `create [--key K]` (one comment/issue per key, HOM-523/HOM-548), `update --state/--add-label/--remove-label/--parent/--priority/--due/--blocked-by/--blocks/--related/--duplicate-of/--unlink/--link URL|title`, `label-create`, `gql`. Key `claude-ct103` (Read+Write, team HOM) in `~/.config/homelab/linear-token`: a personal API key of the owner, so writes show the owner as author (T3, HOM-589; app `actor=app` planned in HOM-623); exit 2 usage/unknown name, 3 API, 4 no key. `comment --key K` (HOM-523, Clean Agent M4), `comment --raport` (final report: exit 6 and no write unless `scripts/raport/raport check` passes, HOM-550): one comment per key (marker `agent-key: K` in the body); read first, writes only if missing; exit 5 = comments (or, for `create`, issues) unreadable, nothing written; rerun with the same key after a timeout or restart.
- Work in a worktree: `git -C /home/claude/homelab worktree add .claude/worktrees/<name> -b <branch> origin/main`.
- CI informs, does not block. Local first: `python3 scripts/checks/run_checks.py` (`--all` for everything). It includes `check_okf.py`: a changed file in a card's `code_refs` needs that card updated, or `OKF-unchanged: <id>` in a commit message; card claims (footnote ids `c-…` with a hashed line range (HOM-455, `scripts/okf/claims.py check|fix|pin|verify`, format `.ai/okf-format.md`) fail when not ok and the change touches the card or the evidence file, else warn. It also runs `check_secrets.py` (see [secrets](secrets.md)). And `scripts/okf/service_facts.py` (HOM-380): a service folder's `generated.md` must equal what `deploy/<service>/` gives (`--write <service>` regenerates; fails only when the change touches its inputs, else warns) and its `invariants.yaml` must hold. Every agent folder's `agent.yaml` has `kind: service|host|gate` (HOM-512, decision `agent-per-responsibility`, HOM-511): one schema, the kind tells them apart. An agent folder's `card.md` + `generated.md` stay within 14 KiB (`AGENT_MAX_BYTES`, HOM-517): over it, split the agent or move a narrow part to its own OKF card (as `homepage-*`, `paperless-terminy`). Hook tests (every `.claude/hooks/test_*.py`) run when `.claude/hooks/` changes and with `--all`; never `python3 .claude/...` in CT 104 (the gate blocks it).
- Commit language (HOM-342): `check_commits.py` (always in `run_checks.py`) fails when a non-merge commit of `origin/main..HEAD` has a Polish subject or body (diacritics, common Polish words; `„…”` labels, `code` and trailers allowed) or no `HOM-xx` in subject/body. 18 of 80 Cezar FAILs were only this (R8/R1). Fix before the push: `git commit --amend`/reword only while unpushed; after a push no force push, so squash into a new branch + replacement PR (see feedback-no-force-push).
- GitHub CI (HOM-211): one workflow `pr-checks.yml`, one job „Sprawdzenia PR” (PR description, gitleaks, IP map, Homepage, `mkdocs build --strict` only when `docs/**`, `mkdocs.yml`, `requirements.txt` or the workflow changes). No run on push to `main` (`pages.yml` removed, no Pages). `edited` checks only the description, in its own concurrency group. Private repo, 2000 Actions min/month, each job billed as ≥1 min: never split checks into extra jobs or add push/schedule triggers without the owner.
- CI runner (HOM-212): the job runs on the self-hosted runner `gh-runner` in CT 105 (`runs-on: [self-hosted, homelab]`, `deploy/gh-runner/`), so it uses no GitHub minutes. One runner: PR jobs queue one after another. The runner has no sudo and nftables blocks the LAN, tailnet and IPv6, so steps need no root and no home-network host; Python tools go into a venv in `$RUNNER_TEMP` (no `setup-python` on Debian 13). A job stuck in „Queued” means the runner is down: `ssh pve-op status 105`.
- Merge (HOM-132): only `scripts/agent/automerge <PR>` or the owner; classes A/B/C as in CLAUDE.md, details and CI rule in [pr-review](pr-review.md). Merge conflicts of `generated:` lines: `okf` merge driver (`.gitattributes`, newer line wins; `git config merge.okf.driver "/usr/local/bin/pr-powiadomienia okf-merge %O %A %B"`).
- Matrices (which checks per change type, can an issue run): [verifiability](verifiability.md). Ledger events: [event-ledger](event-ledger.md). Next session: [handoff](handoff.md).

## Do
0. At each stage (plan, implement, tests, pr, ci, review, merge, deploy, done): `python3 .claude/hooks/limit-guard.py progress <stage> --issue HOM-xx` (limit guard, card [limit-guard](limit-guard.md)).
1. Push, wait for CI: `gh run list --branch <b>`, `gh run watch <id>`, failures `gh run view <id> --log-failed`.
2. CI green → one `pr-review`. FAIL → fix every finding in one push, local checks, CI green, review again.
3. **At most 5 review runs per PR** (owner, 2026-11-13). After the fifth FAIL: comment the open findings on the Linear issue and ask the owner (fix / accept / split). No sixth run without the owner.
4. PASS → `automerge` (class B also needs `pr-review <PR> --issue-file F --drugi` PASS, HOM-586); class B merged → `ssh pve-op app-deploy <stack>` and verify, then `scripts/agent/pr-etykiety <PR> --wdrozone` (also after any `pve-op deploy` of a merged PR); refused → report the PR as ready, with the review result, and add label `czeka-na-właściciela` to the issue (also for every other owner ask; whoever unblocks removes it). Every owner ask is a `**Dla właściciela**` comment (CLAUDE.md shape, `owner-inbox check -` first), then SendMessage „Właściciel · do zrobienia” „nowa prośba HOM-xx” when that session is live.
5. Unit done → checkpoint (Linear comment, memory, push) → `handoff` → archive your own session: background `claude stop <own id>`, interactive MCP `archive_session` (own id). Only-waiting-on-owner counts as done.

## Don't
- Never re-run a review on the same SHA, or to replace a FAIL without code changes (the script refuses, exit 6).
- Never pass `--owner-approved` without the owner's yes in chat or Linear.
- Never edit `.github/workflows/` (no token permission): give the owner a diff.
- Never merge any other way than `automerge` or the owner.
- No handoff while your own CI is red, or to retry a failing step.

## Check
- `cezar-api runs | head` (cost per run), `gh pr view <n> --json state,statusCheckRollup`.
