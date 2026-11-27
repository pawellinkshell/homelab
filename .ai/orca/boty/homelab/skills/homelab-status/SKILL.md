---
name: homelab-status
description: Read-only status of the homelab work - HOM Linear issues (state, labels, who works on it), open pull requests of pawellinkshell/homelab with their CI and reviews, and Orca runs (running, waiting at a gate, failed). Use it whenever the owner asks what is going on, e.g. „co się dzieje z HOM-678?”, „które PR-y czekają?”, „czy CI na #725 jest zielone?”, „co teraz chodzi w Orca?”, „co czeka na mnie?”, even if they do not say status. Never changes anything.
---

# Status of issues, PRs and runs (read only)

The owner wants a quick, correct picture without opening Linear, GitHub and Orca. Answer from
fresh command output, never from memory: state changes every few minutes.

Pick the commands for the question from [references/polecenia.md](references/polecenia.md);
usually one to three calls are enough. All of them only read.

## Answer

In Polish, shortest form that answers the question:

- one issue or PR: one line of state, then only what matters (CI, last review verdict, a
  waiting gate, what blocks it, the link);
- a list: one line per item, `#N tytuł — stan` or `HOM-x tytuł — stan`, newest first, at most
  10, then „i N więcej”;
- „co czeka na mnie”: issues with label `czeka-na-właściciela`, PRs with `VERDICT: pass` and
  green CI that only the owner can merge (class C), and runs `WAITING at gate` (for the latter,
  name the run id and what the gate asks; deciding is skill `homelab-bramka`).

Say where a fact comes from when it matters („wg gh run list”). If a command fails or the Jev
gate denies it, say which and give what you have; do not guess the missing part.

## Out of scope

Changing issues or PRs, merging, re-running CI: tell the owner what would be needed. Starting a
run is skill `homelab-przebiegi`; a gate decision is skill `homelab-bramka`.
