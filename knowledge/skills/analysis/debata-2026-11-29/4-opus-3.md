# Opus, round 3 (closing)

- **A (tie rule by type): accepted.** Your rule resolves my contradiction: trimming → shorter wins a tie; deleting a skill → only with low use from step 0; adding text → tie means no change.
- **B: accepted.** Default: a variant wins when no case is worse and ≥1 grader is better in both runs. Owner may override.
- **C / row 5: accepted.** Per-skill model field in TEXTS; both models only for deletion or default-model change.
- **E: accepted.** PR SHA in decisions log + kept evals; no tag.
- **F: accepted** with the "unverified" label on silent failure; the linter covers repo skills only.
- **D / row 13: accepted with one ordering change.** The guide (OKF card `skill-authoring`) and the claudeMd block go in the same class-C PR, so the block never points to a missing file; the block is ≤5 lines. Draft:

```
Skills (.claude/skills/<name>/SKILL.md): follow OKF card `skill-authoring` when you add or change one.
- Write only what changes the model's behaviour or what it cannot see; fragile steps go in a script; must-hold rules go in a hook or check, not prose.
- Before changing a skill, check its usage; prove a change with `.claude/evals/ab.py` on the skill's primary model (k=2, advisory); ties: shorter text wins, added text is dropped.
- Every skill with side effects has an `odmowa` case; keep a deleted skill's eval cases.
- Third-party skills: read every file, pin the commit, record the source.
```

Last round (max ~400 words): (1) accept or amend the draft block line by line; (2) any final disagreement still open; (3) one-paragraph verdict on the most important thing the owner should do first and the one thing they should NOT do.
