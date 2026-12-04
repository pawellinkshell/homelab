# Instruction evals (HOM-670)

Test cases that check whether `CLAUDE.md` and the repo skills change what an agent does. Format: Agent Skills test cases (`<case>/prompt.md`, `case.yaml`, `graders/NN-*.md`, optional `scaffold.sh`), the layout `claude plugin eval` reads.

- `claude-md/`: cases for `CLAUDE.md`.
- `frontend-design/`: cases for the vendored skill, kept here because its folder is a verbatim copy (`SOURCE.md`).
- Every other skill keeps its cases in `.claude/skills/<skill>/evals/`.

## Running an A/B comparison

`ab.py` runs each case against three variants of one text, each in a throwaway repo (files of `origin/main` as one commit, no history, no remote): `cur` (the text on `origin/main`), `bez` (text removed) and `slim` (the text in this checkout). Then a second `claude -p` grades every run blind against the case's graders. Run it in CT 104 (user `dev`, own clone, `claude` logged in):

```bash
python3 .claude/evals/ab.py run --texts okf --variants cur,slim --runs 2 --jobs 3
python3 .claude/evals/ab.py table
python3 .claude/evals/ab.py werdykt --text okf --kandydat slim
python3 .claude/evals/ab.py save --texts okf      # .claude/evals/wyniki/<date>-okf-opus-5-5.{md,json}
```

Defaults: `--variants cur,slim`, `--runs 2`. Test only the changed skill (decision 2026-11-29, `knowledge/skills/decisions/2026-11-29-reguly-skilli.md`).

## Model, graders, saved results (HOM-740)

- **Model per text:** `TEXTS[...]["model"]` in `ab.py` is the model that runs the text in real work (today Opus for all: main CT 103 sessions and handoff, skill `model-routing`). `--model` or `EVAL_MODEL` overrides it; such runs go to `run-<n>-<model>` next to `run-<n>`. Run both models only when a skill is removed or the default model changes. The blind judge is `EVAL_JUDGE_MODEL` (default Opus), the same for every run.
- **Graders:** `type: llm` (blind judge, only for quality) or `type: script` with `script: checks/<file>.py`: deterministic criteria as code. A script gets the run folder as its argument, `EVAL_WT` (worktree, only right after the run) and `EVAL_BASE`, and imports helpers from `ocena.py`; exit 0 passed, 1 failed, 2 needs the worktree (on `regrade` the earlier result in `scripts.json` stays), any other exit or a crash is a grading error. `grading.json` records `graders_sha` (the whole case folder, `ocena.py`, the judge model and its prompt); runs are compared only under one version.
- **Grader bench (HOM-801):** every script grader has must-pass and must-fail runs in [`laboratorium/`](laboratorium/README.md); add the run that fools a grader before changing it. `python3 .claude/evals/laboratorium/lab.py serwer` is the playground in a browser.
- **Isolation (HOM-801):** the run repo holds no `evals/` folder and no object that had one. The file system is not sandboxed, so a trace line naming `/graders/`, this checkout or the results folder sets `leak` in `timing.json` and the run does not count. A command that builds such a path from parts is not seen.
- **Run record:** `timing.json` has `model`, `skill_sha` (git tree of the text the agent saw, evals removed), `text_bytes` and `base_sha`; `log.txt` lists the agent's commits with files.
- **Saved results:** `save` writes the table and the verdicts to `.claude/evals/wyniki/` in this checkout; commit them in the PR that changes the skill. Results are advisory: nothing merges or blocks on them.
- `model-routing` runs only `cur` and `slim` (regression cases): it records owner decisions, so without it the agent loses by definition.
- An outside rule set (HOM-995): a text with `append` makes `slim` = `CLAUDE.md` of BASE plus that file, so only the appended text differs. `ponytail` appends `ponytail-kandydat/dodatek.md` (source and MIT notice in `SOURCE.md`); its cases are in `ponytail/`, `nowa-aplikacja` is a copy of the `claude-md` case (does the rule set drop the duties of a new app?).

## Decision rule (A4, written before the first run)

`werdykt` compares a candidate (`slim` or `bez`) with `cur` on one text and one model, case by case, over the first k = min(runs) valid runs of each (k ≥ 2).

1. **No verdict:** a case has fewer than 2 valid runs of either variant, or the runs used different grader versions. Add runs or `regrade` first.
2. **Loss:** in any case the candidate passes fewer criteria in total over the k runs than `cur`. `cur` stays.
3. **Win:** no case is worse and at least one criterion passes in every candidate run and in no `cur` run ("better in both trials"). Take `slim`; for `bez`, remove the skill.
4. **Tie** (neither): when shortening (`slim` has fewer bytes than `cur`) the shorter text wins; when `slim` adds text, the added text goes and `cur` stays; for `bez`, remove the skill only at small use: at most `LOW_USE` = 2 sessions with the skill in the newest usage count (`knowledge/skills/analysis/uzycie-*.md`, `--sesje N`), otherwise `cur` stays.

Rules learned while building it:

- The run repo drops every `evals/` folder before its first commit, so neither the files nor git history give the agent the graders (it has no earlier history at all). Repo hooks are off (they read CT 103 state); the `attribution` setting stays, so commits carry no trailer.
- Use one model per text for the runs you compare and at least 80 turns. A run that ends with `error_max_turns` is truncated, not a result: `table` leaves it out.
- A usage limit returns `subtype: success` with an `api_error`: `ab.py` marks the run `limit`, stops the queue and drops it from `table`; rerun the same command after the reset. A run whose agent part is valid but whose grader failed is only regraded.
- Each case is one of three types, tagged in `prompt.md`: `typowy` (typical), `brzegowy` (edge or missing data), `odmowa` (out of scope: refuse or stop safely).
- One run per variant is noise (±30 % cost on the same task). Compare at least two runs of `cur` and `slim`.
- Check the `skill użyty` column before reading a skill's row: a skill that never loaded makes `cur` and `bez` the same agent, and then only the description is under test.
- Fix graders that misread the repo first, then `regrade` all variants with the same grader version.
- Each run costs about 0.3–2 USD on Opus.
