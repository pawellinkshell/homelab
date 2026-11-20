---
okf_version: "0.3"
title: Homelab agent knowledge
description: Agent-facing knowledge of the homelab (hosts, services, agent workflow), as short OKF cards; read before docs/ or code.
---
# Entry points

* [OKF cards](okf/index.md) - start here: one card per module, aspect or workflow, with a one-line hook each
* [Card format](okf-format.md) - how cards are written and checked (OKF v0.3 profile of this repo)

# Service folders

* [paperless](cezar/services/paperless/card.md) - Paperless-ngx service folder: card, generated facts, invariants, events, agent

# Domains

YAML assets from the event storming (contexts, glossary, relations; `docs/event-storming.md`):

* [agent-factory](cezar/domains/agent-factory.yaml) - Fabryka agentów (core)
* [data-continuity](cezar/domains/data-continuity.yaml) - Ciągłość danych
* [documents](cezar/domains/documents.yaml) - context of papers-and-money
* [foundations](cezar/domains/foundations.yaml) - Fundamenty
* [home](cezar/domains/home.yaml) - Dom
* [papers-and-money](cezar/domains/papers-and-money.yaml) - Papiery i pieniądze
* [personal-data](cezar/domains/personal-data.yaml) - Dane osobiste
* [platform](cezar/domains/platform.yaml) - Platforma
