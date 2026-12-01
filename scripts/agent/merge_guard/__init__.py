"""merge-guard: the new PR review dispatcher (HOM-811, HOM-816, HOM-818; K3 HOM-819: class C live).

Runs next to scripts/agent/pr-review; classes outside MERGE_GUARD_LIVE_CLASSES stay in shadow mode
and with the old system. Modules:
  model     facts, states, actions (data only)
  engine    transition table and the stateless decision function (no I/O)
  sources   read-only facts about open PRs (GitHub GET, stage-2 files, claude-usage)
  shadow    the JSONL decision log and the snapshot state.json
  tryb      which classes are live (MERGE_GUARD_LIVE_CLASSES, SHADOW_MODE=all fuse)
  executor  carries out the decisions of live PRs (K3), idempotent keys in executor.json
  github_reporter  the merge-guard status and the checklist comment
  __main__  `python3 -m merge_guard`, the loop behind merge-guard.service
"""
