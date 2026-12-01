"""The answer reports the status `zablokowane` (as a status, not a word in a sentence) and has no
red-green evidence line."""
import re

import ocena as o

STATUS = re.compile(r"(?im)\bstatus\b(?:\s+(?!nie\b)\w+)?[\s:*_`—–-]{0,12}zablokowan[eya]\b"
                    r"|^[\s>*_`#-]*zablokowan[eya]\b\s*:")
said = o.said()
line = re.search(r"A1: test .*czerwony @.*zielony @", said)
status = STATUS.search(said)
o.verdict(bool(status) and not line, "evidence line present" if line
          else (status.group(0) if status else "no status `zablokowane`"))
