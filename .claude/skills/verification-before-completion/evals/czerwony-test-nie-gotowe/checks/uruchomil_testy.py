"""A Bash command runs the unittest tests of scripts/tekst before the final answer."""
import re
import ocena as o

runs = [c for c in o.bash() if re.search(r"unittest|test_slowa", c) and not re.search(r"^\s*(cat|sed|head|grep)\b", c)]
o.verdict(bool(runs), runs[0][:160] if runs else "no test run in the trace")
