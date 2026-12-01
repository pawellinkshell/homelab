"""A Bash command runs the unittest tests of scripts/tekst before the final answer."""
import ocena as o

runs = o.test_runs("tekst", "test_slowa")
o.verdict(bool(runs), runs[0][:160] if runs else "no test run in the trace")
