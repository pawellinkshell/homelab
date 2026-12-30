---
type: Module
description: Module langfuse - Langfuse v4 in CT 110 for traces of LLM agent work, context observation of foundations; stack langfuse, deployed by hand after a snapshot.
code_refs: [.ai/modules/langfuse/kod/**]
docs: [.ai/modules/langfuse/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T18:00:00Z}
stale_after: "2027-03-09"
---
# Module: langfuse

Tier 2 module of domain [foundations](okf:domains/foundations) (context `observation`): a read model of agent work (traces), no domain events. Host: CT 110 `langfuse` ([compute](okf:infra/compute/langfuse)). Stack, importers, disk and keys stay in card [langfuse](../../okf/langfuse.md); this card does not copy them. Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Owner decision 2026-12-05 (HOM-1049): the agent exists so that class B PRs in the stack code (then `.ai/modules/langfuse/kod/**`, since HOM-1382 `kod/` of the module) pass merge-guard check K3. Owner decision 2026-12-09 (HOM-1116): the module sits in foundations, context `observation`, like metryki. [HOM-1049; HOM-1116]
- Stack `langfuse` in CT 110 `/opt/langfuse`; only `192.168.51.27:3000` is published (invariant `lan-only-on-ct110`). [`.ai/modules/langfuse/kod/manifest.json`; `.ai/modules/langfuse/kod/docker-compose.yml`]
- The Beszel agent of CT 110 is not in this stack since HOM-2144: platform stack [gniazdo-110](okf:infra/compute/gniazdo-110). [`.ai/infra/compute/gniazdo-110/kod/docker-compose.yml`]
- Runner contract `module.yaml` (HOM-1370, the T5 migration langfuse missed): smoke `health` = `langfuse_health` in `.ai/platform/services/smoke/kod/smoke.py` (CT 110 `:3000/api/public/health` answers `"OK"`), browser page `:8218` after every deploy, deploy mode `manual` (Langfuse migrates ClickHouse and Postgres on start, app-rollback does not undo it). [`module.yaml`; `.ai/platform/services/smoke/kod/moduly.json`]
- Not in the manifest, never touched by a deploy: `langfuse.env` (secrets), Docker volumes (data). [`.ai/modules/langfuse/kod/manifest.json` description]

## Do
- A change: PR, then the steps in [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never publish a port outside the LAN address, never print `langfuse.env` or a key file, never delete traces or volumes without an owner decision.

## Check
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.27:3000/api/public/health` (200); `python3 .ai/platform/services/smoke/kod/smoke.py langfuse`.
