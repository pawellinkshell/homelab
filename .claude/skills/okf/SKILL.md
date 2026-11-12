---
name: okf
description: Read the short OKF knowledge card for a homelab module before reading docs or code, and update it in the same PR. Use at the start of any task that touches a module, host, service or agent workflow.
---

# OKF cards (HOM-179)

1. Open `.ai/okf/INDEX.md`; pick the cards whose "read when" matches the task.
2. Read only those cards. Treat them as current facts; go to `docs/` or code only for detail the card lacks, by range (`grep -n`, `sed -n a,bp`), never whole directories.
3. If the task changes behaviour inside a card's `scope`, update the card in the same PR (bump `updated`). No card for the module: write one from what you learned (format in `.ai/okf/README.md`, max 60 lines) and add it to the index.
4. If a card is wrong, fix it in the same PR and say so in the PR description.
