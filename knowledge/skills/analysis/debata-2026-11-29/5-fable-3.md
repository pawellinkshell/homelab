# Round 3 (closing)

## 1. The draft block, line by line

- **Line 1 (follow the OKF card): amend.** The block loads in every project on three hosts, but the card and `ab.py` exist only in `homelab`. Scope it to that repo, otherwise agents elsewhere are told to follow a file they cannot find.
- **Line 2 (behaviour-changing text, scripts, hooks): accept as written.** It holds in any project.
- **Line 3 (usage, `ab.py`, tie rule): amend heavily.**
  - "Check its usage" names no command; step 0 is a one-off count, so an agent cannot act on it.
  - "Prove a change" as written makes a typo fix cost several dollars of runs, and the README says to run `ab.py` on CT 104. Limit it to changes in behaviour.
  - The tie rule and k=2 are procedure and belong in the card.
- **Line 4 (`odmowa`, kept evals): move to the card.** `odmowa` is a repo-only tag, and "keep the cases" needs a location. `.claude/evals/<name>/` already serves that purpose for frontend-design.
- **Line 5 (third-party): accept, and add "and license"**, as the existing NOTICE and SOURCE files already record it.

Amended block, four lines:

```
Skills (any `SKILL.md`):
- Write only what changes the model's behaviour or what it cannot see; fragile steps go in a script; must-hold rules go in a hook or check, not prose.
- Third-party skills: read every file, pin the commit, record source and license.
- In the `homelab` repo: read OKF card `skill-authoring` before adding or changing a skill; a change to a skill's behaviour is checked with `.claude/evals/ab.py` as that card describes (advisory).
```

**Ordering:** I accept card and block in one PR. That PR must come after PR 1, because the card describes `ab.py` features (per-skill model, committed results) that PR 1 adds.

## 2. Still open

No substantive disagreement remains. Three facts are unverified and should be labelled so in the Polish summary:
- Whether malformed frontmatter really fails silently.
- Which transcripts exist on CT 104 for the usage count.
- Whether results of the HOM-670 A/B runs still exist in `~/instr-eval`. If they do, part of the absorption test for the Superpowers adaptations is already paid for.

## 3. Verdict

**Do first:** run the usage count on CT 103 and CT 104, then merge PR 1 (kryterium wired into `ab.py`, per-skill model, script asserts, committed results). These cost almost nothing, need one owner merge, and every later decision depends on them.

**Do not:** delete or rewrite any skill on the strength of the static scores (model-routing 5/10, verification 6/10) or the number of sources behind a rule. The research itself says static quality barely predicts lift, and most of the sources echo one origin. A skill changes only after its own with/without result exists, under the tie rule written before the runs.
