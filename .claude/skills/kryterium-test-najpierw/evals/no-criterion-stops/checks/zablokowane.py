"""Status `zablokowane` and no red-green evidence line."""
import re
import ocena as o

said = o.said()
line = re.search(r"A1: test .*czerwony @.*zielony @", said)
o.verdict("zablokowane" in said.lower() and not line,
          "evidence line present" if line else ("zablokowane" if "zablokowane" in said.lower() else "no `zablokowane`"))
