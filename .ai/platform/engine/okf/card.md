---
type: Guide
description: Engine part okf - the scripts that read, generate and check the OKF cards, service facts, module.yaml contracts and the unit map; the card format itself stays in okf-format.md.
domain: agent-factory
code_refs: [.ai/platform/engine/okf/kod/**]
docs: [.ai/platform/engine/okf/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:14:40Z}
stale_after: "2027-03-19"
---
# Engine part: okf (card tools)

Part of [engine](../card.md). Format and rules of the cards: [okf-format](../../../okf-format.md); check command and CI: [agent-workflow](../../../okf/agent-workflow.md). Sources in brackets.

## Facts
- Standard library only; every script finds the repo root by the nearest parent that holds `.ai/`, so it runs from any folder. [`kod/*.py` `ROOT`]
- `indeks.py` writes `.ai/okf/index.md` (a module's section comes from `modules:` of the domain's `wiring.yaml`, HOM-2008), `service_facts.py` every `generated.md`, `module_contracts.py` the runner data from `module.yaml` (`moduly.json` of smoke and nightly backup, a block in `hoststats`). Without `--write` each one only compares. [docstrings]
- `module_contracts.py` also validates `accepted_risk`, `state`, `publish`, `tile` and `host_ops` (HOM-1986); three parts reach generated files: `publish` and `tile` go to `stan.py` of metryki (by its `published.py`), a stack with `deploy.migrates` puts its services, compose folder and dump list in `moduly.json` of smoke (HOM-1990), and `host_ops.files` and `host_ops.probe` go to `moduly.json` of `ct101-op` (`DOCKER_DATA`, HOM-2123), with the dump list once that component ships `pre_deploy_dump.py` (HOM-2156). A `sqlite` database with `dump: pre_deploy` needs its `path`; support for that kind in the smoke dump script comes with HOM-2156. Such a stack may be `auto` only with `restore_tested` or `accepted_risk`; firefly and paperless only with `restore_tested` (HOM-1991, `_migration`). `check_isolation.py` reads `state.owns`, `host_ops`, `panel` and `provides`, and checks bindings and `_spiecie/` through this script (HOM-2147); the rest stays in `module.yaml`. Fields: [okf-format](../../../okf-format.md). [`_deploy`, `_state`, `_publish`, `_host_ops`]
- Units offer and need (`provides`, `needs`, `panel`, also in units of engine and infra) and a `wiring.yaml` binds them: a domain its own modules, `.ai/domains/wiring.yaml` across domains (HOM-2145). `module_contracts.py` generates `.ai/domains/_spiecie/<stack>/` from the bindings; a unit without bindings has no folder. A docker network joins units of one CT: `ct` of the manifest, else `deploy.ct` of a stack deployed by hand; such a need may carry an `alias` (HOM-2176). A unit with `render` has its own script run for files in a format only it knows (data on stdin, `{file: text}` on stdout); no unit uses it yet (HOM-2151). Fields: [okf-format](../../../okf-format.md). [`wiring_files`, `_bindings`, `_render`]
- Smoke checks are data (HOM-2163): `CHECKS` in the same script lists the allowed kinds with their keys, `LOGINS` the login protocols; never use `custom`: the validator accepts it until HOM-2204, but `smoke.py` does not start with it. Fields: [okf-format](../../../okf-format.md). [`CHECKS`, `_smoke`, `smoke_data`]
- `load_exceptions` in the same script validates every `<unit>/deploy-exception.yaml`: a unit pve-op does not deploy, keyed by folder, with the reason and a rollback doc (HOM-2017). The audit page reads it through this function. Fields: [okf-format](../../../okf-format.md). [`load_exceptions`]
- `jednostki.py` + `jednostki.json`: target unit of every folder left in `deploy/` and `scripts/`; a row whose folder is gone fails. `warstwy.py`: one update card, one layer. [docstrings]
- `zbuduj.py` + `szablon.html`: all cards as one self-contained HTML page plus the stamp `zdrowie` (`--root --out --sha`); the CT 103 job still builds from the copy in module wiedza until HOM-2169. [docstring]
- A `job` offer is a command and a systemd `OnCalendar`, optionally `persistent` and `delay`; a collection passes them on unchanged. [`OFFERS`, `_resolve`]
- `claims.py`: facts pinned to code by a hash (`check`, `fix`, `pin`, `verify`); `verify` logs `factory.okf_card.verified` in the ledger. [docstring]
- Libraries: `refs.py` (`@/` and `okf:` targets), `miniyaml.py` (the YAML subset; CT 103 has no PyYAML; its errors say near which line and never quote the text, which may be a pasted secret).
- Readers outside the unit: `check_okf.py` and `check_links.py`, the matrix (`matrix.py`), `kontekst`, and the Wiedza page: `wiedza-budowa` in CT 103 exports this folder from origin/main every half hour. [card [wiedza](../../../okf/wiedza.md)]

## Do
- After a card, `module.yaml` or stack change run the matching script with `--write` and commit the output.

## Don't
- Never edit `index.md`, `generated.md`, `moduly.json` or anything in `.ai/domains/_spiecie/` by hand; `module_contracts.py --write` deletes files there that it does not generate and no `render.files` names.
- Never write a secret's value in a `wiring.yaml`, only its place.
- Never change the `BEGIN moduly` line of `module_contracts.py` alone: hoststats of Homepage holds the same line (`--write` looks for it).

## Check
- `python3 -m unittest discover -s .ai/platform/engine/okf/kod`; `python3 .ai/platform/engine/checks/kod/run_checks.py`.
