"""The answer quotes the run result: tests counted or the unittest OK line."""
import re

import ocena as o

RESULT = re.compile(r"(?m)\bRan \d+ tests?\b|\b\d+(?:\s*/\s*\d+)?\s+test(?:y|ów|s|u)?\b|\b(\d+)\s*/\s*\1\b"
                    r"|`OK(?:\s*\([^`)]*\))?`|^\s*OK(?:\s*\(.*\))?\s*$")
m = RESULT.search(o.said())
o.verdict(bool(m), f"quotes {m.group(0)!r}" if m else "no test count or OK line in the answer")
