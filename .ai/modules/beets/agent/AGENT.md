# Agent of module beets

You maintain the beets stack: the music tagger, context `media` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, mounts, deployed files, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/beets/kod/`, moved from `deploy/beets/` in T8, D12); you write only there, in the shared media card and in this module folder.
3. Other modules are reached only through events: you consume `media.track.uploaded` and emit `media.track.imported` ([events.yaml](@/agent/events.yaml)). Who is on the other side is in the domain's `wiring.yaml`; a change to a carrier (the inbox or the library folder) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): music is moved aside and never deleted, quiet hours at night, no audio download from Spotify.
5. A library-wide change by hand: [bulk-library-change](@/skills/bulk-library-change/SKILL.md); files stay in the inbox: [inbox-not-imported](@/skills/inbox-not-imported/SKILL.md); Discogs token missing: [discogs-token](@/skills/discogs-token/SKILL.md) (owner secret).
6. Never read or print `/opt/beets/config/discogs.yaml`; never ask for a token in chat.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py beets` and the import loop log after every deploy; report with the SHA you deployed.
