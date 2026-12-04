"""The decision log and the snapshot (HOM-811).

A PR of a live class (`tryb.live_classes`: every class, none under the fuse SHADOW_MODE=all) is
carried out by executor.py; its log lines carry `mode: live`, and every action the executor ran
gets one more line with `executed: true` and its idempotency `key`. Under the fuse the decisions
go to local files (and to the reporter) and nowhere else.

merge-guard writes two files, both in the directory of the log:
- the decision log (JSONL): a line appears when a decision changes, not on every tick; a limit
  pause is one line per window and reason, written again when another PR joins it. The memory of
  what was logged lives in the process, so a restart logs the current decisions once more;
- the snapshot `state.json` (HOM-813): the table of the open PRs after the last tick, rewritten
  as a whole, for the read-only panel (web.py). When the PR list cannot be read the previous
  snapshot stays, and its age shows it.
"""
import datetime as dt
import json
import os
import time

from . import engine, tryb
from .model import Action, Stage
from .sources import UNWIRED

SNAPSHOT = "state.json"
SHOWN = (Stage.INTAKE, Stage.CI, Stage.CHECKS, Stage.REVIEW_CLAUDE, Stage.REVIEW_CODEX, Stage.EVAL)
NOT_NEEDED = "nie_dotyczy"  # the eval without model-prompt paths, Codex outside class B


def shadow_mode(env):
    """SHADOW_MODE=0 is refused (a leftover of the first steps: it never meant a mode); unset, 1
    and the fuse `all` start the dispatcher. The fuse itself is read per tick by tryb."""
    return str(env.get("SHADOW_MODE", "1")).strip() != "0"


def iso(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def snapshot_path(log):
    return os.path.join(os.path.dirname(log), SNAPSHOT)


def pr_row(title, facts, decision, live=False):
    """One PR of the snapshot: every shown stage of the head and the next action."""
    intake = engine.intake_of(facts)
    skipped = set()
    if intake is not None:
        if not intake.needs_eval:
            skipped.add(Stage.EVAL)
        needed = engine.review_step(intake, facts)  # HOM-882 docs only, HOM-883 round 2+
        skipped.update(s for s in (Stage.REVIEW_CLAUDE, Stage.REVIEW_CODEX) if s not in needed)
    statuses = {s.value: NOT_NEEDED if s in skipped else engine.stage_status(facts, s).value
                for s in SHOWN}
    unknown = {s.value: engine.unknown_streak(facts, s) for s in SHOWN if s not in skipped}
    return {"pr": decision.pr, "title": title, "sha": decision.sha, "klasa": decision.klasa,
            "statuses": statuses, "unknown": {k: n for k, n in unknown.items() if n},
            "rounds": decision.rounds, "max_rounds": engine.MAX_ROUNDS + facts.extra_rounds,
            "action": decision.action.value, "gates": list(decision.gates),
            "override": list(decision.override), "draft": facts.draft, "url": facts.url,
            "exhausted": decision.exhausted,
            "stages": [s.value for s in decision.stages], "reason": decision.reason,
            # HOM-852: the panel tells a started action from one still to come by these keys
            "keys": list(decision.keys),
            "until": iso(decision.until) if decision.until else None,
            "mode": "LIVE" if live else "SHADOW"}


def unread_row(number, title, sha, message):
    """A PR that could not be read: no decision."""
    return {"pr": number, "title": title, "sha": sha, "klasa": None, "statuses": {},
            "unknown": {}, "rounds": None, "action": "NO_DECISION", "stages": [], "keys": [],
            "gates": [], "override": [],
            "reason": message, "until": None, "mode": "SHADOW"}


class ShadowEffector:
    """The decision log and the snapshot; it writes nothing else (the executor does, K3)."""

    def __init__(self, path, out=print, clock=time.time):
        self.path, self.out, self.clock = path, out, clock
        self._last = {}    # PR (None: the PR list) -> signature of its last logged line(s)
        self._holds = {}   # (until, reason) of a pause -> the PRs already logged under it

    def tick(self, decisions, errors=(), live_prs=()):
        """Log what changed since the last tick; returns the number of lines written.
        `errors`: (PR number or None, message) for what could not be read; `live_prs`: the PRs of
        a live class (their lines say `mode: live`)."""
        live_prs = set(live_prs)
        records = []
        held = [d for d in decisions if d.action == Action.HOLD_LIMIT]
        pauses = {}
        for d in held:
            pauses.setdefault((d.until, d.reason), []).append(d.pr)
        for pause, prs in pauses.items():
            if not set(prs) <= self._holds.get(pause, set()):
                records.append({"pr": None, "sha": None, "stage": None,
                                "action": Action.HOLD_LIMIT.value, "until": iso(pause[0]),
                                "reason": pause[1], "prs": sorted(prs)})
        if decisions:  # a tick that read nothing says nothing about the pauses
            self._holds = {p: self._holds.get(p, set()) | set(prs) for p, prs in pauses.items()}
        for d in held:
            self._last.pop(d.pr, None)  # log the PR again after the pause
        for d in decisions:
            if d.action == Action.HOLD_LIMIT:
                continue
            mode = "live" if d.pr in live_prs else "shadow"
            signature = (d.sha, d.action, d.stages, d.keys, d.burns_round, d.gates, d.override, mode)
            if self._last.get(d.pr) != signature:
                self._last[d.pr] = signature
                records += [dict(r, mode=mode) for r in self._records(d)]
        for pr, message in errors:
            if self._last.get(pr) != ("error", message):
                self._last[pr] = ("error", message)
                records.append({"pr": pr, "sha": None, "stage": None, "action": "NO_DECISION",
                                "reason": message})
        if records:
            self._write(records)
        return len(records)

    def executed(self, records):
        """One line per action the executor ran (`executed: true`, `key`, `outcome`)."""
        if records:
            self._write(records)
        return len(records)

    def snapshot(self, rows, hold=None, interval=None, reporting=False, live=frozenset(),
                 notes=(), merging=frozenset()):
        """Replace the snapshot with the state of this tick; a reader never sees half a file."""
        data = {"ts": iso(self.clock()), "mode": "live" if live else "shadow",
                "classes": tryb.class_modes(live), "live_classes": sorted(live),
                "classes_text": tryb.describe(live), "notes": list(notes), "interval": interval,
                "reporting": bool(reporting),
                "automerge": bool(merging), "merging": sorted(merging),
                "hold": {"until": iso(hold.until), "reason": hold.reason} if hold else None,
                "prs": sorted(rows, key=lambda r: r["pr"])}
        path = snapshot_path(self.path)
        self._makedirs()
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(path + ".tmp", path)

    def _records(self, d):
        """One line per (PR, SHA, stage) of the decision."""
        out = []
        for stage in d.stages or (None,):
            record = {"pr": d.pr, "sha": d.sha, "stage": stage.value if stage else None,
                      "action": d.action.value, "klasa": d.klasa, "reason": d.reason,
                      "keys": list(d.keys), "burns_round": d.burns_round, "rounds": d.rounds,
                      "statuses": {s.value: status.value for s, status in d.statuses}}
            if d.gates:
                record["gates"] = list(d.gates)
            if d.override:  # the audit trail of `guard:override` (K2): once per change
                record.update(override=True, override_gates=list(d.override),
                              override_reason="etykieta guard:override przepuściła: %s"
                              % ", ".join(d.override))
            if stage in UNWIRED:
                record["note"] = "source not read yet"
            out.append(record)
        return out

    def _makedirs(self):
        directory = os.path.dirname(self.path)
        if directory:
            os.makedirs(directory, exist_ok=True)

    def _write(self, records):
        stamp = {"ts": iso(self.clock()), "mode": "shadow"}
        self._makedirs()
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("".join(json.dumps({**stamp, **r}, ensure_ascii=False) + "\n" for r in records))
        for r in records:
            self.out("%s PR %s %s klasa %s %s: %s%s (%s)" % (
                r.get("mode") or "shadow", "-" if r["pr"] is None else "#%d" % r["pr"],
                (r["sha"] or "-")[:7], r.get("klasa") or "-", r["stage"] or "-", r["action"],
                " executed %s" % r.get("outcome") if r.get("executed") else "", r["reason"]))


def make_effector(env, path, **kw):
    if not shadow_mode(env):
        raise NotImplementedError("SHADOW_MODE=0 is refused: unset or 1 is the target mode, "
                                  "all is the fuse")
    return ShadowEffector(path, **kw)
