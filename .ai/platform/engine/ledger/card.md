---
type: Guide
description: Engine part ledger - the scripts of the factory event ledger (write, read, host import, emit helper), who calls them and how to check them; event facts stay in the event cards.
domain: agent-factory
code_refs: [.ai/platform/engine/ledger/kod/**]
docs: [.ai/platform/engine/ledger/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T01:29:50Z}
stale_after: "2027-03-19"
---
# Engine part: ledger (factory events)

Part of [engine](../card.md). Facts about events: [event-ledger](../../../okf/event-ledger.md) (types, ids, keys, projections), [event-names](../../../okf/event-names.md), [event-hosts](../../../okf/event-hosts.md) (import from hosts). Sources in brackets.

## Facts
- `zdarzenie` writes and reads the JSONL file `~/.local/state/homelab/zdarzenia.jsonl` of CT 103 (`ZDARZENIA_PLIK`). [card event-ledger]
- `zdarzenia-hostow` imports deploys, backup nights and Orca runs and sends the phone notices for a bad night and an unreachable backup plug (HOM-2267); timer `ct103-zdarzenia-hostow`, through `ct103-zadanie`. It loads `zdarzenie` from its own folder. [card event-hosts]
- `emisja.py` `dodaj(...)`: one event from a Python script; a failure only warns on stderr. Imported by `automerge`, `handoff` and `pr-review`. [docstring]
- Nothing is installed: every caller runs the files from a checkout of `main`. The installed callers (`ct103-zadanie`, `nadzorca`, `pr-powiadomienia`, smoke `wdroz.py`) look in this folder. [their `kod`, `_kod`]

## Do
- A new event type: add it to `TYPES` (and `NEW_NAMES`) of `zdarzenie`, then to the card that owns the fact.

## Don't
- Never edit or reorder lines of the ledger file; it is append-only.
- Never let a ledger failure change the result of the calling script.

## Check
- `python3 -m unittest discover -s .ai/platform/engine/ledger/kod`.
- CT 103: `.ai/platform/engine/ledger/kod/zdarzenie lista -n 5`; `journalctl -u ct103-zadanie@zdarzenia-hostow -n 30`.
