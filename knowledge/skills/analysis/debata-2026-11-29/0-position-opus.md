# Opus position (round 0): our skills vs the research

Repo state per synthesis v2.1: 9 rules met, 13 partly, 4 missing (R18 with/without proof, R23 usage measurement/pruning, R25 invocation mode, R26 per-model tests).

Already good: small catalog (8 project skills, 6 built-ins disabled); skills from real practice; fragile steps in scripts; short files (max 86 lines); bounded loops with "zablokowane"; skills changed only via class-C PRs; third-party skills pinned. Best: kryterium-test-najpierw 9/10; weakest: model-routing 5/10.

Would strengthen us: with/without paired runs; trigger tests incl. negatives (evals exist for 4/8, only 1 negative case); run evals on every skill change, k=3; "Nie dla …" boundaries in descriptions; must-hold rules as hooks/checks (verification-before-completion as hook); linter check_skills.py; explicit invocation mode (PR/commit workflows user-invoked); tests on Sonnet, Opus, Codex; usage measurement then pruning.

Would not help much: deep reference layering and TOCs (files are short); skill marketplaces, SkillSpector, dependency manifest (only 2 third-party skills); generating skills with skill-creator or screen recordings; portability to "70+ platforms"; LLM judge for simple skills; arbitrary weekly/monthly review cadence; unverified numbers from creator videos.

Benefits: less context per session; safe model upgrades; less duplication; one claudeMd rule set for laptop, CT 103, CT 104; machine-enforced hard rules.
Costs/limits: eval token and time cost (3 trials x cases x 3 models per change); new code to maintain, all class C (owner merges); no usage telemetry; with 8 skills and few cases, with/without comparisons are noisy; risk of template bloat; sources are second-hand and echo Anthropic.

Proposed order: 1 linter + "Nie dla" boundaries; 2 evals for the 4 untested skills (5 positive + 5 negative); 3 with/without for verification-before-completion and model-routing (deletion candidates); 4 invocation mode per skill; 5 usage measurement, then pruning.
