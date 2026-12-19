---
type: Decision
title: Code next to its card, one README per unit
description: Every unit's code moves from deploy/ and scripts/ into kod/ next to its card in one of five roots, with one Polish README; units are small, cohesive and never share a responsibility; updates split by layer.
domain: cross-cutting
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-18T20:51:29Z}
sources:
  - {id: HOM-1657, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-1657"}
  - {id: HOM-1658, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-1658"}
  - {id: map, resource: "https://github.com/pawellinkshell/homelab/blob/main/scripts/okf/jednostki.json"}
---
# Decision: Code next to its card, one README per unit

Decided 2026-12-15 by the owner (epic HOM-1657).

## Context
Code sits in `deploy/<x>/` and `scripts/<x>/`, knowledge in `.ai/`, owner docs in `docs/`. Modules already keep code in `.ai/modules/<m>/kod/` (D12 of HOM-867); infra, platform services and the agent engine do not, so one unit is spread over three trees and some cards exist twice.

## Decision
- A unit's code lives in `kod/` next to its `card.md`, in one of: `.ai/infra/compute/<ct>/kod/` (one guest's config), `.ai/infra/updates/<x>/kod/` (an infra update mechanism on many hosts), `.ai/platform/services/<x>/kod/` (shared host services), `.ai/platform/engine/<x>/kod/` (agent engine), `.ai/modules/<m>/kod/` (one app).
- One Polish `README.md` per unit, in `kod/` (owner-facing); it absorbs the unit's `docs/*.md`. The card stays English.
- Units are as small as possible: one responsibility, low coupling, high cohesion. Nothing is owned twice: one file, one unit; one fact, one card; copies of the same code in two places merge into one.
- A deployable unit's folder name equals its pve-op component or stack name, unique across all five roots; where they differ today, the move renames the component.
- jev is engine (`.ai/platform/engine/jev/`). city-break stays in module poczta.
- Updates split by layer, no shared card: infra (OS patches in guests, `update-report` and the PVE/PBS window), platform (the update standard and the deploy mechanism), engine (its tools), each module (its own images). Only the rule is shared, as a standard card.
- The map of every `deploy/*` and `scripts/*` folder to its unit, stage and owner-merge need is `scripts/okf/jednostki.json`; `scripts/okf/jednostki.py` fails on an unmapped folder or a row whose folder is gone.

## Double cards (the first one stays, the other becomes a pointer)
- `platform/engine/<x>` over `platform/services/<x>/agent` for bramka, claude-code, claude-gate, gh-runner, orca (its `agent/` folder moves under the engine card).
- `infra/compute/<ct>` over `platform/services/<ct>/agent` for docker, krytyczne, lab, nas.
- `infra/updates/<x>` over `platform/services/<x>/agent` for unattended-upgrades, update-report; `platform/services/updates/card.md` (shared) is split: rule to a standard, parts to their units.
- Agent folder next to the card (HOM-1794): agent tools (`macierz-akcji`, `straznik-odczytu`, `affected-paths`, `service_facts.py`, `kontekst`, `recenzja-b`, `check_okf.py`, `matrix.py`) read `<unit>/agent/{agent,events,invariants}.yaml` under `platform/engine/` and `infra/compute/` too, with `generated.md` beside `card.md` and no pointer; the agent name is the unit folder name, one name in one root only (`check_okf.py`). Precedence: modules, engine, compute, then `platform/services/<x>/agent`. bramka and docker moved first; the other doubles follow with their stage.
- Not doubles (split by code): `infra/compute/iphone-kopia` (CT setup) and `modules/iphone-kopia`; `infra/compute/langfuse` (CT) and `modules/langfuse` (stack).

## Consequences
- Stages: HOM-1659 infra, HOM-1660 platform services, HOM-1661 engine, HOM-1662 modules, HOM-1663 drops MkDocs and `docs/`. Each stage moves its units' code, cards and docs, and removes its rows from the map.
- Before any move to `.ai/infra/` or `.ai/platform/`: `klasy.json` keeps the old class for those `kod/` folders (today they are class A), and pve-op `KORZENIE` with its copy in `.ai/platform/services/smoke/kod/stosy.py` lists the new roots, deployed by `ssh pve-op self-update`. Both are class C (first PR of HOM-1659); HOM-1660 and HOM-1661 wait for it.
- A stage whose rows say `owner_merge` (class C folder or a class C consumer: pve-op lists, `klasy.json`, `renovate.json`, managed settings, `.github/`, `CLAUDE.md`, the Jev gate, `verifiability-matrix.json`) ends with an owner merge ask.
- Host consumers that read repo paths at run time (main-ro on CT 103, `homelab-repo-sync` on CT 104, pve-op on pve) are listed per stage in HOM-1658; a move changes them in the same PR or first.
- How cards and code move: [okf-format](../../okf-format.md) „Code next to the card”.
