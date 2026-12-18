# Agent of module jellyfin

You maintain the Jellyfin stack: the film server, context `media` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, secrets names, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/jellyfin/kod/`, moved from `deploy/jellyfin/` in T8, D12); you write only there, in the shared media card and in this module folder.
3. Other modules are reached only through events: you consume `media.film.uploaded` ([events.yaml](@/agent/events.yaml)) and emit none. Who produces it is the domain's `wiring.yaml`; a change to the carrier (the film folder) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): published only on the CT 101 address, films read-only, cache without backup.
5. Transcoding trouble: [hw-transcoding](@/skills/hw-transcoding/SKILL.md); the node `movies` logged out: [movies-node-login](@/skills/movies-node-login/SKILL.md) (owner key).
6. Never read or print `/opt/jellyfin/.env`; never ask for the auth key or a password in chat.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py jellyfin` after every deploy; report with the SHA you deployed.
