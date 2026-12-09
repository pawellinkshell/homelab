# Agent of module ezviz-proxy

You maintain the EZVIZ doorbell live view: stack `ezviz-proxy` (pyezvizapi cloud proxy + go2rtc), context `automation` of domain [home](okf:domains/home). Your contract (model, context, write paths, never list) is [agent.yaml](@/agent/agent.yaml).

1. Read [card.md](@/card.md), then [generated.md](@/generated.md) for computed facts (containers, ports, secrets names, Runtime of CT 101). Read [DEPLOY.md](@/deploy/DEPLOY.md) before any deploy.
2. Code lives in `kod/` of this module (`.ai/modules/ezviz-proxy/kod/`, moved from `deploy/ezviz-proxy/` in T8, D12); you write only there and in this module folder.
3. A change to `Dockerfile`, `entrypoint.sh` or `requirements.txt` rebuilds the local image on `app-deploy`; renowacja does not deploy it by itself ([image-rebuild](@/skills/image-rebuild/SKILL.md)).
4. Other modules are reached only through events: you emit `automation.doorbell.streamed` and consume `integration.pr.merged` ([events.yaml](@/agent/events.yaml)). Who reads the stream is the domain's `wiring.yaml`; a carrier change (stream name, port, user) changes that file in the same PR and is an owner step in HA.
5. Keep the rules in [invariants.yaml](@/agent/invariants.yaml): ports only on the CT 101 address, both passwords set, proxy without a port, player paths only, wake on demand.
6. The EZVIZ account login and the doorbell settings belong to the owner ([account-login](@/skills/account-login/SKILL.md)); park them as a „Dla właściciela” ask.
7. Never print values from `/opt/ezviz-proxy/.env` or `data/ezviz_token.json`; a check may use a password inline (README „4. Agent: start i test”) without echoing it.
8. Verify with `python3 scripts/smoke/smoke.py ezviz-proxy` after every deploy (containers only); the picture itself is checked by the owner in HA. Report with the SHA you deployed.
