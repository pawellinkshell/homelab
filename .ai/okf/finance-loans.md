---
type: Module
description: Loans page behind the Firefly login: kredyty.py state file, contract terms on the host, contract linking in Paperless.
domain: papers-and-money
code_refs: [.ai/modules/firefly/kod/kredyty.py, .ai/modules/firefly/kod/test_kredyty.py, .ai/modules/firefly/kod/loans_page.py, .ai/modules/firefly/kod/nakladka/nginx.conf]
docs: [.ai/modules/firefly/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-24T01:23:37Z}
stale_after: "2027-02-23"
---
# Finance: loans page (kredyty)

Part of [finance](finance.md) (stack, tokens, deploy, Don't rules).
Procedures (module firefly): [loan-contract](../modules/firefly/skills/loan-contract/SKILL.md).

## Facts
- `kredyty.py` (imported by `dokumenty.py`, runs after every loop, GET only) writes `stan/kredyty.json`: per active liability with debt > 0 the debt, instalment, instalments left, last month, `harmonogram` (bill `paid_dates`, plan or remaining instalments, overdue = due + 3 days), `wyciag` (newest Paperless doc with the contract number), interest text. Opening = transaction with `type == "opening balance"` (HOM-565: Firefly ignores `?type=`, filter client-side).
- Contract link (HOM-557): `kredyty.link_contracts`, before `sync` in every loop: digits ≥6 from the name's bracket (`umowa #`) → Paperless `title_content` → titles `umow|harmonogram|aneks` with the field `Firefly` empty and `user_can_change`; writes only that field. Dry run: `python kredyty.py --umowy`.
- Page (HOM-1993): `loans_page.py` joins `kredyty.json` with the hand-written contract terms into `stan/loans/page/data.json`; the overlay serves `/homelab/loans/` only to the owner's account: auth_request `/homelab/loans-auth` -> `paragony` `/loans-auth` -> `loans_page.owner_check` asks Firefly `/api/v1/about/user` with the session cookie (`laravel_token` + `XSRF-TOKEN` sent back as `X-XSRF-TOKEN`, never an Authorization header) and compares the email with `LOANS_OWNER` = `FIREFLY_OWNER_EMAIL` of the host `.env` (no default: empty = closed). No session -> `/login`, another account (`agent-e2e`) -> 403 (owner 24.12). `stan/loans` is 700, `loans/page` 755. Terms: host file `/opt/firefly/stan/loans/terms.json` (1000, 600, keyed by Firefly account id) and `loans/page/notes.txt`; only on the host and in the backup. No contract number, amount or term in the repo, Linear, a PR or chat.
- Agent reads of `stan/loans` and `stan/kredyty.json` are denied by the gates (`gate.py`, `pve_gate.py`, managed settings). That stops accidental reads; it is no hard isolation (whoever has Docker in CT 101 can read them).
- Outside the page only the published rows of [finance](finance.md) show loans: no names, no amounts.

## Check
- `python3 .ai/modules/firefly/kod/test_kredyty.py`, `test_loans_page.py`; dry run `docker exec -w /app firefly-dokumenty-1 python kredyty.py`.
