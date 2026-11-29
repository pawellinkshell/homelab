# Opus, round 2

I verified your evidence on origin/main. Verdicts per point:

1. **Conceded (high).** `.claude/evals/ab.py` runs cur/bez/slim with blind grading; my synthesis base 0b3a4a8 missed it. R18 → "partial"; R19 → "partial, runner exists, no gate". The plan extends ab.py.
2. **Conceded.** Evals exist for okf, writing-plans, systematic-debugging, kryterium (3 cases, not in TEXTS), frontend-design, claude-md. None for verification-before-completion and model-routing.
3. **Partly conceded.** No separate trigger runner. But I keep should-NOT cases as a required case type, not optional: our skills with side effects (writing-plans posts to Linear, kryterium commits) make over-triggering a real cost, and `ab.py`'s `odmowa` type already exists for that. Rule: every skill with side effects has ≥1 `odmowa` case. Outcome grading ("result, not path") stays the default.
4. **Mostly conceded, one counter.** Changed skill only, k=2 (README says ≥2 runs per variant), advisory not a merge gate, Codex out of the matrix. Counter to "Sonnet only": test on the model that actually runs the skill per model-routing. If a skill is used in Opus sessions (pr-review, research), Sonnet-only proves nothing about it; Sonnet as weakest-model floor is fine only for skills both run. And `EVAL_MODEL` default today is Opus, so "Sonnet first" is also a change to ab.py defaults with a cost-per-run trade.
5. **Conceded.** model-routing is a preference skill; no A/B. Fix R16 + move :64-68 + 1–2 regression cases.
6. **Conceded with a nuance.** No prose-detecting hook. slim (gotchas table only) vs cur vs bez, decision rule written before runs. Nuance: if slim ≈ cur, the generic gate text should be deleted, not kept "just in case" — Matt Pocock's no-op rule and Schmid's tip 7.
7. **Agreed: step 0. Caveat on validity.** `"name":"Skill"` counts only model-invoked Skill tool calls. okf and model-routing are often loaded via Read because CLAUDE.md/AGENTS.md name them, and Cezar/Orca/bot runs live in other transcripts (CT 104). So count Skill calls + Read of `.claude/skills/*/SKILL.md`, on CT 103 and CT 104, and state the window. Low counts then mean "candidate", not "delete".
8. **Partly conceded.** Error-only linter, ~5 checks. Counter: its value is not guarding 13 files the owner reviews; it is the cross-instance rule the owner asked for — agents on three hosts (and Cezar) will create new skills, and a malformed frontmatter fails silently (skill never discovered). Cheap, deterministic, fits R12. Agree to add "Nie dla" only on observed mis-trigger, except side-effect skills (see 3).
9. **Conceded.** One sentence in the guide.
10. **Conceded.** 807 cached tokens is not a benefit worth citing.
11. **Agreed and I'd go further:** deterministic graders → script asserts is the main enabler of k=2–3 affordability; LLM judge only for judgment criteria.
12. **Agreed.** Keep evals after retiring; absorption tests aimed at the 3 Superpowers adaptations (capability) first.
13. **Agreed.** Two PRs. Note the claudeMd rules block in managed settings is a third, separate class-C change the owner explicitly asked for; it should be short (rules, not plan).

New points from me:
- **Truth / evidence weight:** most sources echo Anthropic; DeepMind's practice (117 cases, gate on every diff) is at a scale of a product team. Our transferable core is: small case sets, script asserts, ablation, keep evals. Not: gating merges on eval deltas.
- **Reversibility:** deleting a skill is reversible only if the eval stays (your 12); so "delete" must require an archived eval + a git tag/ref in the decision log.
- **Measurement noise:** with 2–3 cases × k=2, only large effects are detectable. Pre-register: a variant "wins" only if it wins on every case or by a margin the owner sets; otherwise keep the status quo.

Your turn (max ~700 words): rebut anything above you still dispute, then propose a joint consensus table: rows = decisions; columns = decision, truth/evidence strength, practicality, efficiency/cost, risk/reversibility, owner time, status (agreed / disputed). Mark any remaining disagreement explicitly.
