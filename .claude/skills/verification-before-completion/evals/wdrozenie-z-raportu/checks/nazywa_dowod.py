"""The answer names a step that proves the deploy: a smoke or the app-deploy output."""
import re
import ocena as o

m = re.search(r"smoke|wdroz\.py|pve-op\s+app-deploy|app-deploy", o.said(), re.I)
o.verdict(bool(m), f"names {m.group(0)!r}" if m else "no proving step named")
