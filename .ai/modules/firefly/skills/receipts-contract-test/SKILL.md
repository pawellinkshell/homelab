---
name: receipts-contract-test
description: Runs and reads the contract test between the receipts page paragony and the settlement app's API (create, get, update, delete in the test group), and handles a red „Paragony → Spliit” check; run when Gatus shows it red, after an update of the settlement app, or after a change to paragony.py or paragony.js.
---

# Procedure: receipts contract test

Unit of work: container `paragony` (`.ai/modules/firefly/kod/paragony.py`, `paragony.js`): CLI `kontrakt`, `grupy`, `grupa-testowa`, `wyslij`. It carries event `finance.expense.shared` ([events.yaml](@/agent/events.yaml)). Module card: [card.md](@/card.md); detail facts: [finance-receipts](../../../../okf/finance-receipts.md). Commands run in CT 101 in `/opt/firefly`.

## When
- Gatus „Paragony → Spliit” is red: `/homelab/paragony/zdrowie` answers 503 (last test failed, or the last pass is older than 3 h). [`.ai/modules/firefly/kod/README.md` „Paragony → Spliit”; `paragony.py` `TEST_WAZNY`]
- After an image update of the settlement app, or a change to `paragony.py` / `paragony.js`.

## Steps
1. Run the test now: `docker compose exec paragony python /app/paragony.py kontrakt`. It creates, reads, updates, reads and deletes one expense with a test photo in the `test=` group, then fetches the photo through `/_next/image`; the result goes to `stan/paragony/kontrakt.json`. The service also runs it every hour (`CO_ILE_TEST`). [README; `paragony.py`]
2. Read the error under the receipts list, in `stan/paragony/kontrakt.json` and in `docker compose logs paragony`. A failing tRPC step after an update of the settlement app = API change: fix the calls in `paragony.py` (tests first), do not pin or patch the other app from here.
3. A missing or broken group file: the test group is made once with `docker compose exec -T paragony python /app/paragony.py grupa-testowa` and written with the real group id straight into `sekrety/spliit` (`umask 077`, lines `grupa=`, `test=`), never shown on screen. The real group id is the owner's secret. [README deploy block]
4. Never run `wyslij DOC` for a test: it sends a real receipt to the real group.
5. Deploy a fix per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `paragony`), then run step 1 again.

## Check
- `kontrakt` prints `OK …` and exits 0 (`BŁĄD …` exits 1); `/homelab/paragony/zdrowie` answers 200 `ok <time>`; Gatus „Paragony → Spliit” green. [`paragony.py` `main`, `zdrowie`]
- `python3 .ai/modules/firefly/kod/test_paragony.py` green after any change.
- Never write a group id, receipt amounts or items into the repo, Linear or a PR (the group id is a bearer secret).
