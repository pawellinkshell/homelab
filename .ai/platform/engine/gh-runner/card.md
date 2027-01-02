---
type: Module
description: CT 105 `gh-runner` (192.168.51.17): the one self-hosted GitHub Actions runner for PR checks, locked down by nftables; engine part gh-runner.
domain: agent-factory
code_refs: [.ai/platform/engine/gh-runner/kod/**, .ai/platform/engine/gh-runner/agent/events.yaml, .ai/platform/engine/gh-runner/agent/invariants.yaml, .ai/platform/engine/gh-runner/agent/agent.yaml]
docs: [.ai/platform/engine/gh-runner/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:49:00Z}
stale_after: "2027-03-04"
---
# CT 105 `gh-runner` (GitHub Actions runner, engine part gh-runner)
Part of [engine](../card.md). Infra compute card (tier 0): [infra/compute/gh-runner](../../../infra/compute/gh-runner/card.md). The CI job itself: card [agent-workflow](../../../okf/agent-workflow.md). Rules: `agent/invariants.yaml`; events: `agent/events.yaml`; agent: `agent/agent.yaml`.

## Facts
- The agent also has write scope for the `kod/` of the `higiena` and `ledger` engine parts and, in `merge-guard/kod/`, only for `merge_guard/**` and `test_merge_guard*.py` (its README and systemd units are in no merge class, so they stay with the owner); these parts have no agent of their own (owner consent 2027-01-01, HOM-2202). [HOM-2235]
- One workflow `pr-checks.yml`, one job „Sprawdzenia PR”, `runs-on: [self-hosted, homelab]`, after the free Actions minutes ran out (HOM-211/212); no GitHub minutes used.
- One runner: PR jobs queue; when it is down they wait up to 24 h, then GitHub cancels them.
- Jobs run as `runner` without sudo; `nftables.conf` allows only internet and DNS (.13, .1); home network, Tailscale and IPv6 blocked, SSH off, because jobs run PR code.
- CI informs, does not block: run `run_checks.py` locally first; merge-guard reads the run result of the head (part [pr-flow](../pr-flow/card.md)).
- pve-op: restart `actions.runner.pawellinkshell-homelab.gh-runner.service`, snapshot, apt-upgrade. Setup by `setup.sh` (owner), no pve-op deploy (`deploy-exception.yaml`); smoke stack `gh-runner` checks the runner unit; rollback: README „Wycofanie”.

## Do
1. CI stuck in queue: `ssh pve-op status 105 actions.runner.pawellinkshell-homelab.gh-runner.service`, then restart it.

## Don't
- Never open the firewall to the home network or Tailscale (jobs run PR code).
- Never change `.github/workflows/` yourself: diff for the owner. [`CLAUDE.md` „Changes to the repo”]

## Check
- `gh run list -L 3`; runner unit status via pve-op.

## Glossary
- runner: the self-hosted Actions agent.
- job: one workflow job from a PR.
