---
name: rule-tree
description: Adds or changes a sender rule in the mail triage rule tree drzewo-regul.txt (labels szum, paragon, praca or a group, subject and body exceptions) or the owner lists in stan/reguly.json, tests the safety exceptions and relabels the last day; run when the weekly rule review or the summary section of new senders proposes a domain, or a mail keeps getting the wrong label.
---

# Procedure: rule tree

Unit of work: `.ai/modules/poczta/kod/drzewo-regul.txt` (read by `odsiew.py` before Jev; syntax in its header). Module card: [card.md](@/card.md); detail facts: [mail-odsiew](../../../../okf/mail-odsiew.md); host: [CT 101](okf:infra/compute/docker). Container commands run in CT 101 as `docker exec poczta-odsiew python /app/odsiew.py …`.

## When
- The weekly rule review comment (HOM-203) or the 🆕 section of the weekly summary names a domain for the tree. [`.ai/modules/poczta/kod/README.md` „Przegląd reguł”, „Zestawienie tygodniowe”]
- A sender keeps getting a wrong label, or the tile row „Odsiew” says „❌ błąd oceny” and `blad` in `/opt/poczta/stan/odsiew.json` names a line of the tree (a broken file = empty tree, everything goes to Jev). [`.ai/modules/poczta/kod/README.md` „Warstwy”]

## Steps
1. Pick the layer: a quick owner change without a PR is a list in `/opt/poczta/stan/reguly.json` (`{"wazne": [...], "szum": [...]}`, full address with `@` or a domain with subdomains; read every pass, wins over the tree). A lasting rule goes into the tree by PR. [`odsiew.py` docstring layer 1]
2. In the tree add the sender under its section (`[szum]`, `[paragon]`, `[praca]` end without Jev; `[rachunki]`, `[urzedy]`, `[ludzie]`, `[podroze]`, `[wazne]` still go to Jev; `[jev]` takes an address out of a wider domain). Exceptions indented under it: `temat <regex> -> <label|jev>` or `tresc <regex> -> <label|jev>` (first 1000 body chars). The most specific sender wins (address, then longest domain, then file order). [`drzewo-regul.txt` header]
3. Keep the safety exceptions: a sender exception never sends to szum, paragon or praca what a section exception sends to Jev (bills, arrears, failed payments, policies, contract changes, logins, codes). Senders that mix ads and important notices (Orange, Revolut, Google accounts, Citi Handlowy) stay out of the tree on purpose. [`drzewo-regul.txt` header; `.ai/modules/poczta/kod/README.md` „Warstwy”]
4. Test, then PR and deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (the tree restarts `odsiew`). After the deploy relabel the last day: `odsiew.py ponow 24` (at most 336 mails; new labels on the next pass). [`.ai/modules/poczta/kod/README.md` „Jak dodać regułę”]
5. Never put sender addresses of people or message text into Linear or the PR; name domains and counts only ([invariants.yaml](@/agent/invariants.yaml)).

## Check
- `python3 .ai/modules/poczta/kod/test_odsiew.py` (class `Tree` parses the shipped file and enforces the safety exceptions).
- After `ponow` and the next pass: the tile row „Odsiew” says „OK”; `odsiew.py raport` prints the expected label counts.
