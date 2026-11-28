# Round 2 reply

## What I still dispute

**A. Tie rule contradicts itself (your 6 against your noise point).** "If slim ≈ cur, delete the generic text" and "otherwise keep the status quo" give opposite answers on a tie. With 2–3 cases at k=2, a tie is the most likely outcome, so the tie direction is the real decision. I propose pre-registering it by experiment type:
- **Trimming text inside a skill:** a tie goes to the shorter variant. This follows the no-op rule and is trivially reversible.
- **Deleting a whole skill:** a tie deletes only if step 0 also shows low use; otherwise it stays, slimmed.
- **Adding text:** a tie means no change.

**B. "A margin the owner sets" costs owner time for a number they cannot calibrate.** Use a default instead: a variant wins when no case is worse and at least one grader is better in both runs. The owner changes it only if they want to.

**C. Model choice (your 4): accepted, but sharper.** The two models test different failures. Sonnet shows under-guidance; Opus shows over-prescription ("hobbling", Jay E 2026-11-23). So:
- a routine change runs on the skill's primary runner per model-routing, one model only;
- both models run only for a deletion decision or a default-model change.

`EVAL_MODEL` then becomes a per-skill value in `TEXTS`, not a changed global default.

**D. The claudeMd block in synthesis §4a contradicts what we agreed.** As drafted it requires "at least 3 should-trigger and 2 should-not-trigger", "with and without before merge" and "test on every model". It also points to a guide file that does not exist yet and contains a guessed GitHub slug. It loads in every session of every project on three hosts. I propose at most 5 lines, and it merges after the guide card exists.

**E. A git tag for deletions is ceremony.** The deletion PR's SHA in the decision log already restores the skill; the eval cases staying in the repo are the part that matters.

**F. Linter (your 8): accepted, with two limits.** "Malformed frontmatter fails silently" is plausible, but neither of us has verified it. The check covers only skills in the repo, not `~/.claude/skills` on the hosts. It is still worth five checks.

**G. Step 0 (your 7): accepted, plus a filter.** Reads of `SKILL.md` by sessions that edit or research skills (this one included) must be excluded. I have not confirmed which CT 104 transcripts exist.

**H. Your 3: accepted, and already satisfied.** writing-plans has `literowka-bez-planu`; kryterium has `no-criterion-stops` and `host-only-criterion-na`. The rule costs nothing today.

## Consensus table

| # | Decision | Evidence | Practicality | Cost | Risk / reversibility | Owner time | Status |
|---|---|---|---|---|---|---|---|
| 0 | Count usage first: Skill calls plus Reads of `SKILL.md`, CT 103 and CT 104, window stated, edit sessions filtered | high (verified grep; Schmid) | one-off script, no repo code | ~0 | none; low count means "candidate" only | none | agreed |
| 1 | Extend `ab.py`; no new runner; commit results with skill SHA and model | high (repo) | few lines | low | low | 1 merge (PR 1) | agreed |
| 2 | Wire kryterium into `TEXTS`; 2–3 cases for verification; 1–2 regression cases for model-routing | high | small | low | low | PR 1 | agreed |
| 3 | No trigger runner; outcome grading; `skill użyty` column; ≥1 `odmowa` case per side-effect skill | medium-high | already met | ~0 | low | none | agreed |
| 4 | Changed skill only, k=2, advisory, no Codex | high on cost | fits CT 104 | bounded | low | none | agreed |
| 5 | Model: primary runner per skill; both models only for deletion or default-model change | medium | per-skill field | saves about half | medium (a skipped model may hide an effect) | none | **proposed (C)** |
| 6 | Deterministic graders become script asserts; judge only for judgment criteria | medium-high (Schmid) | moderate rewrite | lowers every later run | low | PR 1 | agreed |
| 7 | model-routing: no A/B; single source; move `:64-68` to Linear | high | small | low | low | PR 2 | agreed |
| 8 | verification: cur/slim/bez, rule written before runs | medium | small | ~18 runs | reversible | PR 2 | agreed |
| 9 | Tie rule by experiment type; default win rule, no owner margin | medium (reasoning, no source) | simple | none | wrong direction is cheap to revert | none | **disputed (A, B)** |
| 10 | Absorption tests on the 3 Superpowers adaptations first; evals kept after deletion | medium (Schmid) | uses existing cases | moderate | reversible via kept evals plus PR SHA | PR 2 | agreed; tag **disputed (E)** |
| 11 | Error-only linter, ~5 checks; "Nie dla" only on observed mis-trigger | medium (silent failure unverified) | ~60 lines plus tests | low | low | PR 1 | agreed |
| 12 | Invocation mode: one sentence in the guide | high | trivial | ~0 | none | none | agreed |
| 13 | claudeMd block: ≤5 lines, rewritten to match this table, after the guide exists | high (§4a text) | small | per-session context on 3 hosts | medium (binds every project) | 1 merge (PR 3) | **disputed (D)** |
| 14 | Not adopted: eval-gated merges, 5+5 quotas, marketplace tooling, fixed cadence | medium | n/a | avoided | none | none | agreed |

Open after this round: rows 5, 9 and 13, plus the tag in row 10.
