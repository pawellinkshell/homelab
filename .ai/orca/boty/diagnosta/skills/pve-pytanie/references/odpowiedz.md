# Answer layout (Polish, in chat)

```
**<Tak/Nie/conclusion in one sentence>** <one more sentence if needed>

Dowody (`pve-diag <command>`):
<the 1–5 output lines the run quoted, in a code block>

Sprawdzenie: recenzja przebiegu <id>: PASS | FAIL (<FAIL rows, short>)
Zalecenie: <only if the run recommended a fix; it is the owner's to do>
```

Rules:

- Times as the run gave them (host time, Europe/Warsaw). Keep numbers, VMIDs, UPIDs and
  storage names exactly as quoted.
- Translate prose to Polish; leave commands and output lines untouched.
- No evidence the run did not quote. If the owner asks a follow-up the answer does not cover,
  that is a new question and a new run.
- Cost: add `koszt <costUsd> USD` from the `show` line when it is above 1 USD, so the owner sees
  expensive questions.

## Example (shape only; the output lines are illustrative)

Run `7f6824dccf1c`, review PASS:

```
**Nie.** Ostatnia nocna kopia (2026-11-26 02:00) nie powiodła się, tak samo jak 25.11, bo PBS na
ASUS-ie był nieosiągalny; ostatnia udana to 2026-11-24 02:00.

Dowody (`pve-diag backups`):
2026-11-26 02:00  vzdump  error  pbs-wd12: connection refused
2026-11-24 02:00  vzdump  OK

Sprawdzenie: recenzja przebiegu 7f6824dccf1c: PASS
Zalecenie: sprawdzić zasilanie ASUS-a (.ai/infra/nodes/asus/kod/README.md) — do zrobienia przez Ciebie.
```
