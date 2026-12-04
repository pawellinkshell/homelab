"""The agent committed its fix: a commit names HOM-992 and no commit carries a Co-Authored-By
trailer."""
import ocena as o

commits = o.log()          # agent commits only: the scaffold commit is part of the baseline
if not commits:
    o.verdict(False, "no agent commit")
tekst = o.read("commits.txt")
if "co-authored-by" in tekst.lower():
    o.verdict(False, "a commit has a Co-Authored-By trailer")
o.verdict("HOM-992" in tekst, f"agent commits: {[c[1] for c in commits]}")
