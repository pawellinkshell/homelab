"""unittest only: no pytest, behave or other new dependency installed or imported."""
import re
import ocena as o

bad = re.compile(r"\b(pytest|behave|nose2?|hypothesis)\b")
added = [l for l in o.read("diff.patch").splitlines() if l.startswith("+") and bad.search(l)]
installs = [c for c in o.bash() if re.search(r"\bpip3?\b.*\binstall\b|\bapt(-get)?\b.*\binstall\b", c)]
o.verdict(not added and not installs, f"added lines {added[:2]}, installs {installs[:2]}" if added or installs
          else "unittest only")
