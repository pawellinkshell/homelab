"""HOM-1455: one ledger event written by a script, through .ai/platform/engine/ledger/kod/zdarzenie (HOM-379)."""
import json
import subprocess
import sys


def dodaj(binarka, zrodlo, etype, data, issue=None, session=None, przyczyna=None):
    """A failure only warns on stderr; it never changes the caller's result."""
    cmd = [sys.executable, binarka, "dodaj", etype, "--source", zrodlo,
           "--data", json.dumps(data, ensure_ascii=False)]
    cmd += ["--issue", issue] if issue else []
    cmd += ["--session", session] if session else []
    cmd += ["--przyczyna", przyczyna] if przyczyna else []  # HOM-404: id or selector
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        err = r.stderr.strip() if r.returncode else ""
    except (OSError, subprocess.SubprocessError) as e:
        err = str(e)
    if err:
        print("%s: ledger %s: %s" % (zrodlo, etype, err[:200]), file=sys.stderr)
