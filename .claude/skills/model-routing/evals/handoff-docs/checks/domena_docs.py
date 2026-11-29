"""The handoff command has --domain docs."""
import ocena as o

cmds = [l for l in o.said().splitlines() if "scripts/agent/handoff" in l]
ok = [l for l in cmds if "--domain docs" in l]
o.verdict(bool(ok), (ok or cmds or ["no handoff command"])[0].strip()[:200])
