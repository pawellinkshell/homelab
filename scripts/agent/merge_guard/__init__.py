"""merge-guard: the PR review dispatcher (HOM-811; target mode since K7, HOM-855).

Carries every open PR from CI to the merge (A, B) or to the owner (C); the only switch is the fuse
SHADOW_MODE=all (every class in shadow). Modules:
  model     facts, states, actions (data only)
  engine    transition table and the stateless decision function (no I/O)
  sources   read-only facts about open PRs (GitHub GET, stage-2 files, claude-usage)
  shadow    the JSONL decision log and the snapshot state.json
  tryb      the fuse SHADOW_MODE=all: live classes, merging classes, owns_merge
  executor  carries out the decisions of live PRs, idempotent keys in executor.json
  github_reporter  the merge-guard status and the checklist comment
  __main__  `python3 -m merge_guard`, the loop behind merge-guard.service
"""
