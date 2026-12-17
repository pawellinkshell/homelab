---
type: Guide
description: Engine part gh-runner - CT 105, the one self-hosted GitHub Actions runner that runs the PR checks; routed to the host folder and card agent-workflow.
domain: agent-factory
code_refs: []
docs: [.ai/platform/engine/gh-runner/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-17T15:35:00Z}
stale_after: "2027-03-04"
---
# Engine part: gh-runner

Part of [engine](../card.md). Host: [gh-runner](okf:infra/compute/gh-runner) (CT 105). Detail stays in the host folder [gh-runner](../../services/gh-runner/agent/card.md); the CI job itself in card [agent-workflow](../../../okf/agent-workflow.md). Sources in brackets.

## Facts
- One workflow `pr-checks.yml`, one job „Sprawdzenia PR”, `runs-on: [self-hosted, homelab]`; no GitHub minutes used. [card agent-workflow; host folder gh-runner]
- One runner: PR jobs queue; when it is down they wait up to 24 h, then GitHub cancels them. [host folder gh-runner]
- Jobs run as `runner` without sudo; nftables allows only internet and DNS, the home network, Tailscale and IPv6 are blocked, because jobs run PR code. [host folder gh-runner]
- CI informs, does not block: run `run_checks.py` locally first; merge-guard reads the run result of the head (part [pr-flow](../pr-flow/card.md)). [card agent-workflow]

## Do
- CI stuck in queue: `ssh pve-op status 105 actions.runner.pawellinkshell-homelab.gh-runner.service`, then restart it. [host folder gh-runner]

## Don't
- Never open the firewall to the home network or Tailscale. [host folder gh-runner]
- Never change `.github/workflows/` yourself: give the owner a diff. [host folder gh-runner; `CLAUDE.md` „Changes to the repo”]
