# Round 1: challenges to Opus's position

**1. "R18 with/without proof is missing" and (in the synthesis) "no runner found" are false.**
- **Evidence:** `.claude/evals/ab.py:1-12` (HOM-670, merged in #732) runs `cur` / `bez` (text removed) / `slim` in throwaway worktrees and grades blind. `.claude/evals/README.md:21-27` records the noise and cost lessons. It already covers okf, writing-plans, systematic-debugging, frontend-design and CLAUDE.md (`ab.py:25-32`).
- **Instead:** mark R18 "partial". The real gap is that results are not committed (they sit in `~/instr-eval`) and three skills are missing from `TEXTS`. Step 3 becomes a few `TEXTS` lines plus a committed `results.md`, not a new build.
- **Confidence:** high.

**2. "Evals exist for 4/8, so write 5+5 for the 4 untested skills" is a miscount.**
- **Evidence:** frontend-design has cases in `.claude/evals/frontend-design/` (`README.md:6`); linear-triaz has bot evals (synthesis §3.1). Only verification-before-completion and model-routing have none. kryterium-test-najpierw has three cases but is not wired into `ab.py`.
- **Instead:** wire kryterium in and write 2–3 cases for each of the two skills that have none. The "5+5" figure comes from Schmid's customer-facing skill with 117 cases; his floor is "even 5–10 is better than nothing".
- **Confidence:** high.

**3. A separate trigger-test runner (`triggers.yaml` + `skill-trigger-eval`) is redundant.**
- **Evidence:** Schmid (DeepMind, 2026-07-14, 18:25) says to grade outcomes, not whether the skill loads on turn one. `ab.py` already reports a `skill użyty` column (`README.md:25`). CLAUDE.md binds okf and model-routing by name, which bypasses discovery for those two.
- **Instead:** add should-not cases as ordinary behaviour cases (as `writing-plans/evals/literowka-bez-planu` does) and read the trigger rate from the existing column.
- **Confidence:** medium-high.

**4. "k=3 × cases × 3 models on every skill change" is unaffordable, and Codex does not belong in the matrix.**
- **Evidence:** a run costs 0.3–2 USD on Opus with ±30% cost noise (`README.md:24,27`). Three cases × three variants × k=3 × two models is about 54 runs per skill before grading. `AGENTS.md:7` has Codex read only skills named in CLAUDE.md (okf, model-routing), by explicit Read, so there is nothing to trigger. `.ai/okf/agent-hooks.md:20` mentions testing Codex "without model quota".
- **Instead:** test the changed skill only, on Sonnet (the weakest model that runs it), with k=2–3. Run Opus only when the default model changes. Drop Codex. Keep results advisory: DeepMind's "merge only if the eval improves" gate is noise with 2–3 cases.
- **Confidence:** high on cost, medium on dropping Codex.

**5. model-routing as a "deletion candidate" via with/without is a badly posed experiment.**
- **Evidence:** it is a preference skill in Schmid's sense (owner decisions the model cannot know, `SKILL.md:13-34`), so "without" fails by construction. More than 40 `agent.yaml` files and CLAUDE.md cite it. The 5/10 is a static score, which the synthesis itself says barely predicts lift (§2.2, unverified ρ 0.14).
- **Instead:** no A/B. Fix R16 (one source of truth), move `:64-68` to Linear, and add 1–2 cheap regression cases, such as "a docs-only handoff uses `--model sonnet`".
- **Confidence:** high.

**6. Turning verification-before-completion into a hook, or deleting it, are both overreach.**
- **Evidence:** a hook that spots "done/green" in Polish and English prose is a natural-language regex, not a deterministic rule. Hooks do not run in Codex (`AGENTS.md:9`) or in eval worktrees (`ab.py:77-79`). The verifiable parts are already enforced (`check_pr_ci_claim.py`, Stop hook `recenzja-przed-koncem.py`). The generic gate (`SKILL.md:10-17`) is probably absorbed, but the table at `:21-29` is a set of repo gotchas ("`gh pr checks` fails with our PAT", "backup = first night's result").
- **Instead:** test a `slim` variant (table only, description rewritten) against `cur` and `bez`. Write down the decision rule before the runs; "deletion candidate" is a hypothesis stated in advance.
- **Confidence:** medium-high.

**7. Usage measurement is ordered last and described as "no usage telemetry"; it should be first and costs nothing.**
- **Evidence:** I grepped `"name":"Skill"` in `~/.claude/projects/**/*.jsonl` and got 23 hits in the first 10 files. The `session-report` plugin is enabled (`.claude/settings.json:160`).
- **Limits:** the laptop history only starts 2026-11-28, so CT 103 has the useful data. I have not checked Cezar traces.
- **Instead:** step 0 is a one-off count per skill on CT 103, with no class C code. It decides which skills deserve eval money, which is Schmid's own homework ("pick the most used skill").
- **Confidence:** high.

**8. "Linter + 'Nie dla' boundaries first" is the cheapest step, not the most valuable.**
- **Evidence:** R01 and R05 are already met. The 16-code linter (synthesis §4c) is class C code with heuristic warnings (S04, S05, S16) guarding about 13 files that the owner already reviews one by one. No over-triggering has been measured here, R04 says under-triggering is the commoner failure, and boundaries lengthen always-on text.
- **Instead:** about five error-only checks (name, description length, 500 lines, links, vendored pin). Add a "Not for" boundary only where step 0 or an eval shows a mis-trigger.
- **Confidence:** medium.

**9. "Explicit invocation mode (PR/commit workflows user-invoked)" is a no-op here.**
- **Evidence:** the repo has no PR or commit skill. Most sessions are headless (handoff, Cezar, bots), where nobody types a slash. `reguly.md:204` already concludes the flags likely stay off.
- **Instead:** one sentence in the guide, no per-skill review.
- **Confidence:** high.

**10. "Less context per session" is not a real benefit.**
- **Evidence:** all skill descriptions cost 807 tokens of an 18.2k baseline, and that is cached (`.ai/okf/agent-hooks.md:22`).
- **Instead:** justify the work by behaviour and safe model upgrades only.
- **Confidence:** high.

**11. Dismissing "LLM judge for simple skills" misses that we already pay for a judge everywhere.**
- **Evidence:** every `graders/*.md` is graded by a second `claude -p`. Schmid (14:30–15:10) puts regex and script asserts first because they are cheap to rerun. Several graders are deterministic facts, for example `kryterium…/graders/01-test-commit-first-and-red`, `04-unittest-only` and `writing-plans/…/02-no-other-files`.
- **Instead:** convert those to script asserts. This lowers cost and noise, which is what makes k=3 affordable.
- **Confidence:** medium-high.

**12. Two practitioner points are dropped.**
- Keep the eval after retiring a skill (Schmid 19:47); otherwise deletion is a one-way door at the next model change.
- Capability versus preference: aim absorption tests at the three Superpowers adaptations, not at the repo-workflow skills.
- **Confidence:** medium.

**13. Owner time is the binding constraint and is not costed.**
- **Evidence:** `.claude/**` and `scripts/checks/**` are class C, so Opus's five steps mean five or more owner merges.
- **Instead:** two PRs. The first holds the eval wiring, script asserts and results file. The second holds skill edits backed by those results.
- **Confidence:** medium.

## Most decisive

1. **Point 1:** the with/without harness already exists, so the plan should extend `ab.py` rather than build beside it. The synthesis's "missing" statuses need correcting.
2. **Point 7:** usage counting is free today and should gate all eval spending.
3. **Points 4, 5 and 6:** cap the eval matrix (Sonnet, changed skill only, script asserts) and do not run A/B where the answer is known by construction (model-routing) or where the fix is a slim variant (verification).
