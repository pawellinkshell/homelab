---
type: Module
description: CT 105 `gh-runner` (192.168.51.17): self-hosted GitHub Actions runner for PR checks, locked down by nftables.
code_refs: [.ai/platform/engine/gh-runner/kod/**, .ai/platform/services/gh-runner/agent/events.yaml, .ai/platform/services/gh-runner/agent/invariants.yaml, .ai/platform/services/gh-runner/agent/agent.yaml]
docs: [.ai/platform/engine/gh-runner/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-17T15:35:00Z}
stale_after: "2027-02-22"
---
# CT 105 `gh-runner` (GitHub Actions runner) (host agent card)
Infra compute card (tier 0): [infra/compute/gh-runner](../../../../infra/compute/gh-runner/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Runs PR checks (`runs-on: [self-hosted, homelab]`) after the free Actions minutes ran out (HOM-211/212).
- Jobs run as `runner` without sudo; `nftables.conf` allows only internet and DNS (.13, .1); home network, Tailscale and IPv6 blocked, SSH off.
- One runner: jobs queue; when it is down jobs wait up to 24 h, then GitHub cancels them.
- pve-op: restart `actions.runner.pawellinkshell-homelab.gh-runner.service`, snapshot, apt-upgrade. Setup by `setup.sh` (owner).

## Do
1. CI stuck in queue: `ssh pve-op status 105 actions.runner.pawellinkshell-homelab.gh-runner.service`, then restart it.

## Don't
- Never open the firewall to the home network or Tailscale (jobs run PR code).
- Never change `.github/workflows/` yourself: diff for the owner.

## Check
- `gh run list -L 3`; runner unit status via pve-op.

## Glossary
- runner: the self-hosted Actions agent.
- job: one workflow job from a PR.
