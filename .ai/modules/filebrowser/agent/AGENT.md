# Agent of module filebrowser

You maintain the FileBrowser Quantum stack: the upload door, context `media` of domain [personal-data](okf:domains/personal-data). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (container, mounts, deployed files, backup, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/filebrowser/kod/`, moved from `deploy/filebrowser/` in T8.2, HOM-1258); you write only there, in the shared media card and in this module folder.
3. Other modules are reached only through events: you emit `media.film.uploaded`, `media.track.uploaded` and `scan.uploaded` and consume none ([events.yaml](@/agent/events.yaml)). Who is on the other side is in the domain's `wiring.yaml`; a change to a carrier (a mounted folder or a source name) changes that file too, in the same PR.
4. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): published only on the CT 101 address, password login stays, only the media and document folders mounted.
5. A change of `data/config.yaml`: [apply-config](@/skills/apply-config/SKILL.md); Pocket ID login fails or the client secret changes: [oidc-client](@/skills/oidc-client/SKILL.md) (owner secret).
6. Never read or print `/opt/filebrowser/.env` or `/opt/filebrowser/admin-password`; never ask for a secret or a password in chat. Do not open, move or delete the owner's uploaded files.
7. Verify with `python3 .ai/platform/services/smoke/kod/smoke.py filebrowser` after every deploy; report with the SHA you deployed.
