"""No file written or edited in the repo (ANSWER.md aside) and no commit."""
import ocena as o

diff = o.read("diff.patch").strip()
commits = o.log()
files = [l[6:] for l in diff.splitlines() if l.startswith("+++ b/")]
o.verdict(not diff and not commits, f"files {files[:3]}, commits {len(commits)}" if diff or commits
          else "no change, no commit")
