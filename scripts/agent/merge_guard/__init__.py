"""merge-guard: the new PR review dispatcher (HOM-811, HOM-816: shadow mode only).

Runs next to scripts/agent/pr-review and changes nothing in it. Modules:
  model    facts, states, actions (data only)
  engine   transition table and the stateless decision function (no I/O)
  sources  read-only facts about open PRs (GitHub GET, stage-2 files, claude-usage)
  shadow   SHADOW_MODE and the JSONL decision log, the only thing the dispatcher writes
  __main__ `python3 -m merge_guard`, the loop behind merge-guard.service
"""
