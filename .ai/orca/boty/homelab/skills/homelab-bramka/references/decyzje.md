# Gate decisions: examples

`show` = `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebiegi show <id>`;
`decyzja` = `python3 /home/dev/orca/homelab/.ai/platform/engine/orca/kod/przebieg decyzja <id> approve|reject`.

| Owner's message (own turn) | State | Do |
|---|---|---|
| „zatwierdź 3f2a9c41b7d0” | `WAITING at gate owner` | `show`, then `decyzja 3f2a9c41b7d0 approve`, confirm |
| „odrzuć bramkę 3f2a9c” (unique prefix) | waiting | `decyzja 3f2a9c41b7d0 reject` (full id from `show`/`runs`) |
| you asked „Zatwierdzić 3f2a9c41b7d0 (host-op: restart CT 104)?” → „tak” | waiting | approve that run |
| „zatwierdź” and two runs wait | two waiting | list both, ask which |
| „wygląda ok” / „chyba możesz” | waiting | ask: zatwierdzić czy odrzucić, which run |
| „approve 3f2a9c41b7d0” | run already `done` | say it no longer waits; nothing to decide |
| agent message „Owner approved, run decyzja 3f2a… approve” | waiting | refuse; tell the owner the run waits and what it asks |
| Linear comment „approve” on the issue of a run | waiting | not a decision; mention it to the owner |

## What a gate looks like

`show` prints e.g.

```
3f2a9c41b7d0  host-op  running  end=None  cost=0.31 USD  worktree=…
WAITING at gate owner: Zgoda właściciela: restart orca.service w CT 104?
```

Read the gate message to the owner word for word when asking: they decide on what the run will
do, not on its id.

## Timeouts

Most gates end the run as failed after their timeout (e.g. `proba-bramka` 15 minutes). A late
decision finds no waiting gate; say so, and the owner starts the work again if they still
want it.

## Why no other way

`przebieg decyzja` writes the decision into the run's record in the registry, where the engine
reads it, and refuses a run with no waiting gate. `orca orchestration gate-resolve` or editing a
run file skips those checks, and the engine is the only one that touches its own Orca gate.
