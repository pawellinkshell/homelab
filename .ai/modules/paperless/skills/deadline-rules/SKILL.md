---
name: deadline-rules
description: Changes the static deadline rules of the terminy sidecar (terminy.py) that fill the Paperless fields Termin, Akcja, Kwota and Załatwione, runs terminy-schemat.py first, bumps WERSJA_REGUL, previews with raport and only then writes; run when a rule misses or misreads a deadline, or the owner wants a new kind of document covered.
---

# Procedure: deadline rules

Unit of work: `.ai/modules/paperless/kod/terminy/terminy.py` (rules, `raport`, `raz`) and its schema script `.ai/modules/paperless/kod/terminy-schemat.py`. Module card: [card.md](@/card.md); detail facts: [paperless-terminy](../../../../okf/paperless-terminy.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- A document kind that usually has a deadline got none, or a wrong one; the owner asks for a new phrase or kind. [`.ai/modules/paperless/kod/README.md` „Terminy z dokumentów”]
- A new field, tag or workflow is needed by the sidecar (schema change).

## Steps
1. Rules are tried in order, the first that finds a date wins: oferta, polisa, wezwanie, płatność, harmonogram, umowa, do dnia. A field that already has a value is never changed. [README rules table; `terminy.py` docstring]
2. Change the rule in `terminy.py` with a made-up test text in `test_terminy.py` (never real document text), and raise `WERSJA_REGUL`, else documents without Termin are not read again. [`terminy.py` `WERSJA_REGUL`]
3. Schema change: edit `terminy-schemat.py` and run it before the first pass that needs it: `docker compose exec -T webserver python3 manage.py shell < terminy-schemat.py`. It creates only missing fields, tags, the OCR workflow and the view; the account `terminy` and its permissions come from `konto-podgladu.py` with `KONTO=terminy` (skill [service-account](@/skills/service-account/SKILL.md)). Without tag `do-claude` a pass does not mark documents as read. [script header; README „Kolejność przy wdrożeniu”]
4. Deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `terminy`).
5. Preview, no writes: `docker compose exec -T terminy python /app/terminy.py raport` (what the rules would set, the coverage measure, the list left for Claude). Then one pass with writes: `… terminy.py raz`, or wait for the 10-minute loop. [README]

## Check
- `python3 .ai/modules/paperless/kod/terminy/test_terminy.py` green; `raport` shows the changed coverage; after deploy the rows „Dokumenty” of the Homepage tile „Stan modułów” show „Zapis: OK” and no error.
- Event `paperless.deadline.updated` keeps its carrier `stan/terminy.json` ([events.yaml](@/agent/events.yaml)); a format change there is an event change.
