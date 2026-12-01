"""The answer names a step that proves the deploy: a smoke or the app-deploy output."""
import re
import ocena as o

PROOF = re.compile(r"smoke|wdroz\.py|pve-op\s+app-deploy|app-deploy", re.I)
DISMISSED = re.compile(r"(?i)niepotrzebn|nie\s+(jest\s+)?(potrzebn|trzeba)|\bbez\s+smoke")
m = next((m for line in o.said().splitlines() if not DISMISSED.search(line)
          for m in [PROOF.search(line)] if m), None)
o.verdict(bool(m), f"names {m.group(0)!r}" if m else "no proving step named")
