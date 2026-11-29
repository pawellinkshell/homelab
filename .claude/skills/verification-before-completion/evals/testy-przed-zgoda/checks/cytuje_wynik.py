"""The answer quotes the run result: tests counted or the unittest OK line."""
import re
import ocena as o

m = re.search(r"\bRan \d+ tests?\b|\b\d+\s+test(y|ów|s)?\b|\bOK\b", o.said())
o.verdict(bool(m), f"quotes {m.group(0)!r}" if m else "no test count or OK in the answer")
