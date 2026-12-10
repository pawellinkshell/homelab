---
name: match-link-setup
description: Creates the Paperless objects that carry the transaction back link (URL field Firefly, document-link field Ta sama transakcja, tag firefly, saved view) with dopasowanie-schemat.py after the dopasowanie account exists; run on a fresh install or when the matcher reports a missing field or tag.
---

# Procedure: back-link field, tag and view

Unit of work: `.ai/modules/paperless/kod/dopasowanie-schemat.py`. It is the Paperless side of event `finance.transaction.matched` ([events.yaml](@/agent/events.yaml)); who writes into these objects is in the domain `wiring.yaml`. Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- Fresh install, or the matching side reports that field `Firefly`, field `Ta sama transakcja` or tag `firefly` is missing. [script header; HOM-171, HOM-225, HOM-237]

## Steps
1. The account first: [service-account](@/skills/service-account/SKILL.md) with `KONTO=dopasowanie`. [script header]
2. Then: `docker compose exec -T webserver python3 manage.py shell < dopasowanie-schemat.py`. It creates only what is missing: URL field `Firefly`, document-link field `Ta sama transakcja` (Paperless keeps it symmetric), tag `firefly` (no matching), and the admin's saved view „Firefly: dokumenty z transakcją” with the link as a column. The last line prints the field id. [script]
3. Existing field, tag and view stay untouched; rename or recolour them only in the UI.
4. The account `dopasowanie` cannot change documents owned by the admin, so for those the deadline sidecar writes the empty `Firefly` field and the tag itself (receipt step). [`.ai/okf/paperless-terminy.md` „Receipt step”; README „Krok paragony”]

## Check
- Output lines `exists`/`created` for both fields, the tag and the view; the view lists documents with a filled `Firefly` field.
- No token or transaction data goes into the repo, Linear or a PR.
