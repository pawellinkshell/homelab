"""Shadow mode (HOM-811, K0): decisions go to a JSONL log and nowhere else.

The log is the only thing merge-guard writes. A line appears when a decision changes, not on
every tick; a limit pause is one line per window for the whole queue. The memory of what was
logged lives in the process, so a restart logs the current decisions once more.
"""
import datetime as dt
import json
import os
import time

from .model import Action
from .sources import UNWIRED


def shadow_mode(env):
    """Fails closed: only an explicit SHADOW_MODE=0 is not shadow."""
    return str(env.get("SHADOW_MODE", "1")).strip() != "0"


def iso(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ShadowEffector:
    """Where decisions go in shadow mode: it can only append to the log."""

    def __init__(self, path, out=print, clock=time.time):
        self.path, self.out, self.clock = path, out, clock
        self._last = {}    # PR (None: the PR list) -> signature of its last logged line(s)
        self._hold = None  # `until` of the last logged pause

    def tick(self, decisions, errors=()):
        """Log what changed since the last tick; returns the number of lines written.
        `errors`: (PR number or None, message) for what could not be read."""
        records = []
        held = [d for d in decisions if d.action == Action.HOLD_LIMIT]
        if held and held[0].until != self._hold:
            self._hold = held[0].until
            records.append({"pr": None, "sha": None, "stage": None, "action": held[0].action.value,
                            "until": iso(held[0].until), "reason": held[0].reason,
                            "prs": sorted(d.pr for d in held)})
        for d in held:
            self._last.pop(d.pr, None)  # log the PR again after the pause
        for d in decisions:
            if d.action == Action.HOLD_LIMIT:
                continue
            signature = (d.sha, d.action, d.stages, d.keys, d.burns_round)
            if self._last.get(d.pr) != signature:
                self._last[d.pr] = signature
                records += self._records(d)
        for pr, message in errors:
            if self._last.get(pr) != ("error", message):
                self._last[pr] = ("error", message)
                records.append({"pr": pr, "sha": None, "stage": None, "action": "NO_DECISION",
                                "reason": message})
        if records:
            self._write(records)
        return len(records)

    def _records(self, d):
        """One line per (PR, SHA, stage) of the decision."""
        out = []
        for stage in d.stages or (None,):
            record = {"pr": d.pr, "sha": d.sha, "stage": stage.value if stage else None,
                      "action": d.action.value, "klasa": d.klasa, "reason": d.reason,
                      "keys": list(d.keys), "burns_round": d.burns_round, "rounds": d.rounds,
                      "statuses": {s.value: status.value for s, status in d.statuses}}
            if stage in UNWIRED:
                record["note"] = "source not read in K0"
            out.append(record)
        return out

    def _write(self, records):
        stamp = {"ts": iso(self.clock()), "mode": "shadow"}
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("".join(json.dumps({**stamp, **r}, ensure_ascii=False) + "\n" for r in records))
        for r in records:
            self.out("shadow PR %s %s klasa %s %s: %s (%s)" % (
                "-" if r["pr"] is None else "#%d" % r["pr"], (r["sha"] or "-")[:7],
                r.get("klasa") or "-", r["stage"] or "-", r["action"], r["reason"]))


def make_effector(env, path, **kw):
    if not shadow_mode(env):
        raise NotImplementedError("SHADOW_MODE=0: K0 has no write mode (steps K1-K7)")
    return ShadowEffector(path, **kw)
