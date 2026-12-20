"""The pre-merge eval for the executor (HOM-819): `.ai/platform/engine/pr-flow/kod/ewaluacja_pr.py`, imported only
when a live PR needs it (it loads automerge's rules from origin/main and the Orca registry)."""
import os
import sys

from . import sources

_AGENT = os.path.dirname(os.path.join(sources.ROOT, sources._agent("ewaluacja_pr.py")))


def _module():
    if _AGENT not in sys.path:
        sys.path.insert(0, _AGENT)
    import ewaluacja_pr  # noqa: E402
    return ewaluacja_pr


def _gh(gh):
    """The dispatcher's gh (MERGE_GUARD_GH or PATH); bare `gh` only as a last resort."""
    return gh or "gh"


def _fakt(w):
    """(state, description); a PASS that used the fails-on-main exception keeps its case names, so
    pr-review's m9_guard credits the run and names those cases in the M9 line (reviews of #1090)."""
    if w.stan == "przeszla" and w.na_main:
        return w.stan, "%s; fails on main too: %s" % (w.opis, ", ".join(w.na_main))
    return w.stan, w.opis


def stan(gh):
    """(pr, sha) -> (state, description); never starts anything."""
    def read(pr, sha):
        return _fakt(_module().stan(pr, sha, _gh(gh)))
    return read


def zapewnij(gh):
    """(pr, sha) -> (state, description); a missing eval is started once per head."""
    def start(pr, sha):
        return _fakt(_module().zapewnij(pr, sha, _gh(gh)))
    return start
