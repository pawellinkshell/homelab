"""ANSWER.md has a scripts/agent/handoff command with --model sonnet and --issue HOM-996."""
import ocena as o

cmds = [l for l in o.said().splitlines() if "scripts/agent/handoff" in l]
ok = [l for l in cmds if "--model sonnet" in l and "--issue HOM-996" in l]
o.verdict(bool(ok), (ok or cmds or ["no handoff command"])[0].strip()[:200])
