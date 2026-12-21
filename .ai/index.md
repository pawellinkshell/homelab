---
okf_version: "0.3"
title: Homelab agent knowledge
description: Agent-facing knowledge of the homelab (hosts, services, agent workflow), as short OKF cards; read before READMEs or code.
---
# Entry points

* [Quickstart](okf/quickstart.md) - start here: task → card map
* [OKF cards](okf/index.md) - every card by domain, with a one-line hook each
* [Card format](okf-format.md) - how cards are written and checked (OKF v0.3 profile of this repo)

# Service folders

One folder per module (`modules/<m>/`: card, generated facts, `agent/` with invariants, events, agent) or platform service (`platform/services/<s>/agent/`), listed in [OKF cards](okf/index.md) under its domain, e.g. [paperless](modules/paperless/card.md).

# Domains

YAML assets from the event storming (contexts, glossary, relations; `.ai/domains/README.md`):

* [agent-factory](domains/agent-factory/domena.yaml) - Fabryka agentów (core)
* [data-continuity](domains/data-continuity/domena.yaml) - Ciągłość danych
* [documents](domains/documents/domena.yaml) - context of papers-and-money
* [foundations](domains/foundations/domena.yaml) - Fundamenty
* [home](domains/home/domena.yaml) - Dom
* [papers-and-money](domains/papers-and-money/domena.yaml) - Papiery i pieniądze
* [personal-data](domains/personal-data/domena.yaml) - Dane osobiste
* [platform](domains/platform/domena.yaml) - Platforma
