---
name: receipt-read-manual
description: Reads one receipt by hand (a Paperless document or a local file) into items and product categories with .ai/modules/firefly/kod/finanse/paragony.py and points at the matching Firefly withdrawal, writing nothing; run when the owner asks to read a receipt the automatic receipt step missed or to test reading rules.
---

# Procedure: manual receipt reading

Unit of work: `.ai/modules/firefly/kod/finanse/paragony.py` (stage 1; reading rules and categories are shared with the automatic receipt step `terminy/paragon_odczyt.py` of the Paperless stack). Not deployed; run by hand in CT 103 from the repo. Module card: [card.md](@/card.md).

## When
- The owner asks to read one receipt, or a change to the shared reading rules needs a check on a real document.

## Steps
1. The reader is the `claude` CLI on the subscription (owner decision 2026-11-11: the photo leaves home to Anthropic); it gets a copy in an empty directory and only the Read tool. [`paragony.py` docstring; `.ai/modules/firefly/kod/README.md` „Ręczny odczyt (etap 1)”]
2. Optional Firefly match: `read -rs FIREFLY_TOKEN && export FIREFLY_TOKEN` (GET only). Without it, or with `--bez-firefly`, no transaction is searched.
3. `python3 .ai/modules/firefly/kod/finanse/paragony.py --dokument <id> > ~/paragon-<id>.json` (Paperless read through the agent gate `:8202`, token `~/.config/homelab/bramka-token`; `PAPERLESS_TOKEN` switches to the app at `PAPERLESS_URL`), or `--plik <file> --bez-firefly`. `--model` changes the model (default `sonnet`). [docstring; `.ai/modules/firefly/kod/README.md`]
4. Read `do_sprawdzenia` and `powody`: items not adding up to the total, missing date, total, shop or items, not a receipt, or no single matching withdrawal (`kandydaci` lists them; window: day before to 5 days after).

## Check
- Output JSON has `suma_pozycji` equal to the receipt total and one `transakcja`, or the owner got the `powody`.
- `python3 .ai/modules/firefly/kod/finanse/test_paragony.py` green after a change.
- The output holds real purchases: keep it outside the repo, never in Linear or a PR.
