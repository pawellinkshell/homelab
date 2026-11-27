# Instruction evals (HOM-670)

Test cases that check whether `CLAUDE.md` and the repo skills change what an agent does. Format: Agent Skills test cases (`<case>/prompt.md`, `case.yaml`, `graders/NN-*.md`, optional `scaffold.sh`), the layout `claude plugin eval` reads.

- `claude-md/`: cases for `CLAUDE.md`.
- `frontend-design/`: cases for the vendored skill, kept here because its folder is a verbatim copy (`SOURCE.md`).
- Every other skill keeps its cases in `.claude/skills/<skill>/evals/`.

## Running an A/B comparison

`ab.py` runs each case against three variants of one text, each in a throwaway worktree: `cur` (the text on `origin/main`), `bez` (text removed) and `slim` (the text in this checkout). Then a second `claude -p` grades every run blind against the case's graders. Run it in CT 104 (user `dev`, own clone, `claude` logged in):

```bash
python3 .claude/evals/ab.py run --texts okf --variants cur,slim --runs 2 --jobs 3
python3 .claude/evals/ab.py table
```

Rules learned while building it:

- The worktree drops `.claude/evals/` and every skill's `evals/`, so the agent never sees the graders. Repo hooks are off (they read CT 103 state); the `attribution` setting stays, so commits carry no trailer.
- Use one model for every run (`EVAL_MODEL`, default Opus) and at least 80 turns. A run that ends with `error_max_turns` is truncated, not a result: `table` leaves it out.
- A usage limit returns `subtype: success` with an `api_error`: `ab.py` marks the run `limit`, stops the queue and drops it from `table`; rerun the same command after the reset. A run whose agent part is valid but whose grader failed is only regraded.
- Each case is one of three types, tagged in `prompt.md`: `typowy` (typical), `brzegowy` (edge or missing data), `odmowa` (out of scope: refuse or stop safely).
- One run per variant is noise (±30 % cost on the same task). Compare at least two runs of `cur` and `slim`.
- Check the `skill użyty` column before reading a skill's row: a skill that never loaded makes `cur` and `bez` the same agent, and then only the description is under test.
- Fix graders that misread the repo first, then `regrade` all variants with the same grader version.
- Each run costs about 0.3–2 USD on Opus.
