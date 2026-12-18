# Agent of module navidrome

You maintain the Navidrome stack: the music server, context `media` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, secrets names, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. The stack code lives in `kod/` of this module (HOM-1116, T8); besides it you write only in the paths of [agent.yaml](@/agent/agent.yaml).
3. Other modules are reached only through events: you consume `media.track.imported` ([events.yaml](@/agent/events.yaml)) and emit none. Who produces it is the domain's `wiring.yaml`; a change to the carrier (the music folder) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): published only on the CT 101 address, hourly scan, music read-only.
5. New or changed tags not showing: [library-rescan](@/skills/library-rescan/SKILL.md); Last.fm not configured: [lastfm-key](@/skills/lastfm-key/SKILL.md); node `music` logged out: [music-node-login](@/skills/music-node-login/SKILL.md) (owner keys).
6. Never read or print `/opt/navidrome/.env` or `/opt/navidrome/admin-password`; never ask for a key or a password in chat.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py navidrome` after every deploy; report with the SHA you deployed.
