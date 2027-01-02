"""The only writes of merge-guard to GitHub (HOM-818, step K2).

For every open PR head: one summary check `merge-guard` and one living checklist comment. Nothing
else is written: no agent, review, merge or deploy starts from here (the executor starts them for
the live classes). Every open PR is reported, always (K7, HOM-855: no switch; also under the fuse
SHADOW_MODE=all, then with shadow decisions); a class C PR that passed every gate gets `success`
(HOM-832) and the checklist line „Dla właściciela”: that line is how the owner learns it is ready.
Renovate PRs get their real state (HOM-1185): `pending` while CI, `renovate/stability-days` or Jev
wait or a gate holds, `success` once merge-guard hands the head to automerge (status only, no
checklist comment).

- Check: by default (`MERGE_GUARD_CHECK_KIND=status`, owner decision HOM-818) a commit status with
  the context `merge-guard` on the PR head (`POST statuses/<sha>`); a required status in Branch
  Protection blocks the merge like a check run does, and it needs no GitHub App. `checkrun` writes
  a check run (`POST check-runs`, `PATCH check-runs/<id>`) and `auto` tries it first and falls back
  to the status on a refusal; both need a GitHub App token: a personal access token cannot write
  check runs.
- Comment: exactly one per PR, found by `<!-- merge-guard:checklist -->` (read by sources.py) or by
  the id kept in the report file, changed with `PATCH`, never duplicated.
- Idempotent: the last written signature per PR (SHA and content) lives in `report.json` next to
  the decision log, so a restart repeats nothing; `by_sha` keeps the state last written per SHA by
  any PR, and a PR writes again when another PR changed that state (HOM-865) or its write failed
  or never ended (`UNSURE`, HOM-881). Nothing time-dependent is rendered, otherwise
  every tick would differ. A target whose write fails is tried again on every tick MAX_FAILS
  times, then with a growing gap (BACKOFF_BASE doubled, at most BACKOFF_MAX) and never given up
  (HOM-846): a required `merge-guard` check must not stay on an old state after a long GitHub
  outage. New content is tried at once.
- A failed write is logged and never stops the decisions. Every command passes `check_write`.

States of the check (PR head; a status shows `pending` for `in_progress` and `action_required`):
`in_progress` (tests, reviews, hold by a gate or a Claude limit
pause), `success` (every gate passed: ready to merge / handed to the deploy; for class C ready for
the owner's merge), `failure` (a FAIL that goes back for a fix), `action_required` (the owner
must decide: an escalation or the fix rounds used up, HOM-860 D3; a commit status shows it as
`pending`, so a required check never passes on it). Renovate PRs are reported the same way.
"""
import hashlib
import json
import os
import re
import subprocess
import time

from . import engine, tryb
from .model import FORM_DETAIL, PREFLIGHT_DETAIL, Action, Stage, State
from .sources import CHECKLIST_MARKER, ROOT, _load

NAME = "merge-guard"
# HOM-824: in the checklist of a head merge-guard merges itself. .ai/platform/engine/pr-flow/kod/automerge reads it
# on any host (CT 104 has no /etc/default/merge-guard) and steps back; gone under the fuse.
K5_MARKER = "<!-- merge-guard:k5 -->"
DEFAULT_KIND = "status"  # owner decision (HOM-818): no GitHub App; a required status works the same
MAX_FAILS = 3           # failed writes of one content tried on every tick, then the backoff
BACKOFF_BASE = 600      # s: the first gap after MAX_FAILS failures, doubled per failure (HOM-846)
BACKOFF_MAX = 1800      # s: the longest gap; the write is never given up
REPO = "repos/{owner}/{repo}/"
WRITE_PATHS = (
    ("POST", re.compile(REPO + r"check-runs")),
    ("PATCH", re.compile(REPO + r"check-runs/\d+")),
    ("POST", re.compile(REPO + r"statuses/[0-9a-f]{40}")),
    ("POST", re.compile(REPO + r"issues/\d+/comments")),
    ("PATCH", re.compile(REPO + r"issues/comments/\d+")),
)
JQ = "{id: .id, html_url: .html_url} | tojson"
GLYPH = {"PASS": "✅ PASS", "FAIL": "❌ FAIL", "w_toku": "⏳ w toku", "brak": "· jeszcze nie",
         "nieznane_1": "⚠️ nieznane (1)", "nieznane_2": "⚠️ nieznane (2)", "LIMIT": "⏸ limit",
         "nie_dotyczy": "— nie dotyczy",
         "za_main": "↻ w tyle za main (bez rundy)",
         "limit_recenzji": "⛔ limit recenzji (bez powtórki)",
         "odrzucona": "✅ odrzucona przez właściciela"}  # HOM-1251
STAGE_NAMES = (("wejscie", "Wejście"), ("ci", "CI"), ("run_checks", "run_checks"),
               ("ewaluacja", "Ewaluacja"),
               ("recenzja_claude", "Recenzja Claude"), ("recenzja_b", "Recenzja B"))
CI_UNKNOWN = "nieznany wynik CI"  # renowacja.py compares the whole title (`MG_CI_UNKNOWN`, HOM-2317)
ACTION_PL = {"START": "start", "RETRY": "powtórka", "WAIT": "czeka", "RETURN_FOR_FIX": "do poprawki",
             "WAIT_PUSH": "czeka na nowy commit", "ESCALATE": "pytanie do właściciela",
             "ASK_OWNER_MERGE": "scalenie przez właściciela", "WAIT_OWNER": "czeka na właściciela",
             "MERGE": "scalenie (automerge)", "DEPLOY": "wdrożenie", "HOLD_LIMIT": "pauza limitu",
             "HOLD_GATE": "wstrzymany na wejściu", "DONE": "koniec", "SKIP": "pominięty",
             "SYNC": "aktualizacja gałęzi z main", "NO_DECISION": "brak decyzji"}
STATUS_STATE = {"in_progress": "pending", "success": "success", "failure": "failure",
                "action_required": "pending"}


UNSURE = "unsure"  # `by_sha` after a failed or unfinished write: equal to no state (HOM-881)


def sha_state(out):
    """The state a commit status shows for an outcome: pending, success or failure (HOM-865)."""
    return STATUS_STATE[out.conclusion or out.status]


public_text = _load("public_text", os.path.join(ROOT, ".ai/platform/engine/checks/kod/public_text.py"))


def public(text):
    """HOM-2029: the text, or a notice when it carries owner data. Never an error: a refused write would
    be repeated for ever and leave the required check on an old state. The machine markers stay."""
    return public_text.safe(text, "".join(m + "\n" for m in (CHECKLIST_MARKER, K5_MARKER) if m in text))


class WriteViolation(Exception):
    """A command that is not one of the five writes of this module."""


class WriteError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def check_write(argv):
    """The only command shapes the reporter may run: a JSON body from stdin to a fixed path."""
    ok = (len(argv) == 9 and argv[1:3] == ["api", "--method"] and argv[5:] == ["--input", "-", "--jq", JQ]
          and any(argv[3] == m and p.fullmatch(argv[4]) for m, p in WRITE_PATHS))
    if not ok:
        raise WriteViolation(" ".join(argv))
    return argv


class Writer:
    def __init__(self, gh, run=subprocess.run, cwd=None):
        self.gh, self.run, self.cwd = gh, run, cwd

    def call(self, method, path, payload):
        """The `{id, html_url}` of the answer."""
        payload = {k: public(v) if k in ("body", "description") else
                   {n: public(t) for n, t in v.items()} if k == "output" else v for k, v in payload.items()}
        argv = check_write([self.gh, "api", "--method", method, REPO + path, "--input", "-",
                            "--jq", JQ])
        try:
            r = self.run(argv, cwd=self.cwd, input=json.dumps(payload), capture_output=True,
                         text=True, encoding="utf-8", timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            raise WriteError("gh api %s %s: %s" % (method, path, e))
        if r.returncode:
            found = re.search(r"HTTP (\d{3})", r.stderr or "")
            raise WriteError("gh api %s %s: exit %d %s" % (method, path, r.returncode,
                             (r.stderr or "").strip()[-200:]), int(found.group(1)) if found else None)
        try:
            data = json.loads(r.stdout.strip().splitlines()[-1])
            return data if isinstance(data, dict) else {}
        except (ValueError, IndexError):
            return {}


# ---------- pure: what is said about a PR head ----------

class Outcome:
    def __init__(self, status, conclusion, title, summary):
        self.status, self.conclusion, self.title, self.summary = status, conclusion, title, summary
        self.rows = ()  # HOM-2222: form findings of pr-review, listed in the comment too

    def signature(self):
        raw = json.dumps([self.status, self.conclusion, self.title, self.summary])
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _rounds(row):
    return "%s/%s" % (row.get("rounds") if row.get("rounds") is not None else 0,
                      row.get("max_rounds") or engine.MAX_ROUNDS)


def _next(row):
    text = ACTION_PL.get(row["action"], row["action"])
    if row.get("stages"):
        text += " (%s)" % ", ".join(row["stages"])
    if row.get("until"):
        text += " do %s" % row["until"].replace("T", " ").replace("Z", " UTC")
    return text


def stage_rows(row):
    """[(label, text)] of the shown stages. `wejscie` says what the entry gates did."""
    statuses = row.get("statuses") or {}
    out = []
    for key, label in STAGE_NAMES:
        text = GLYPH.get(statuses.get(key), "· jeszcze nie")
        if key == "wejscie":
            if row.get("gates"):
                text = "⏸ wstrzymany: " + ", ".join(row["gates"])
            elif row.get("override"):
                text = "⚠️ obejście `guard:override`: " + ", ".join(row["override"])
        out.append((label, text))
    return out


OWNER_MERGE_TITLE = "Wszystkie bramy zaliczone: czeka na scalenie przez właściciela"
# HOM-893: GitHub blocks the merge button of a head in conflict with main; never `success` then
CONFLICT_TITLE = "Konflikt z `main`: przycisk scalenia zablokowany, potrzebny nowy commit"
CONFLICT_LINE = ("konflikt z `main` (GitHub: `mergeable` false): rozwiąż go nowym commitem, "
                 "merge-guard sprawdzi nowy commit od początku")


def owner_merge(facts, decision):
    """K6 (HOM-832): a class C head that passed every gate and waits only for the owner's merge.
    Only the merge step's own ask: an escalation or used-up rounds (also on `scalenie`) are not it."""
    intake = engine.intake_of(facts)
    return (intake is not None and intake.klasa == "C" and not decision.exhausted
            and decision.stages == (Stage.MERGE,)
            and decision.action in (Action.ASK_OWNER_MERGE, Action.WAIT_OWNER))


def conflict(facts, decision):
    """HOM-893: the class C owner merge of a head GitHub reports in conflict with main."""
    return facts.conflict and owner_merge(facts, decision)


def outcome(facts, decision, row):
    """The state of the check for a PR head, or None when nothing is to be said (merged, closed)."""
    action = decision.action
    if action == Action.DONE:
        return None
    reason = row.get("reason") or ""
    if action == Action.HOLD_GATE:
        status, conclusion, title = "in_progress", None, "Wstrzymany: " + reason
    elif decision.exhausted:
        # HOM-860 D3: an owner ask, not a failure (a status shows it as `pending`)
        status, conclusion = "completed", "action_required"
        title = "Limit rund wyczerpany (%s): czeka na decyzję właściciela" % _rounds(row)
    elif action in (Action.RETURN_FOR_FIX, Action.WAIT_PUSH):
        status, conclusion, title = "completed", "failure", "FAIL: PR wraca do poprawki"
        if any(k.endswith(engine.SYNC_CONFLICT) for k in decision.keys):
            title = "FAIL: konflikt z `main`, potrzebny nowy commit"
    elif conflict(facts, decision):
        status, conclusion, title = "completed", "action_required", CONFLICT_TITLE
    elif owner_merge(facts, decision):
        # K6 (HOM-832): every gate passed; `success` lets the owner merge with the normal button
        # once `merge-guard` is a required check. merge-guard still never merges class C.
        status, conclusion, title = "completed", "success", OWNER_MERGE_TITLE
    elif action in (Action.ESCALATE, Action.WAIT_OWNER, Action.ASK_OWNER_MERGE):
        status, conclusion = "completed", "action_required"
        statuses = row.get("statuses") or {}
        limited = any(statuses.get(s.value) == "limit_recenzji" for s in decision.stages)
        unknown = Stage.CI in decision.stages and str(statuses.get("ci")).startswith("nieznane")
        title = "Czeka na właściciela: " + ("limit recenzji" if limited else CI_UNKNOWN if unknown
                                            else ACTION_PL[action.value])
    elif action in (Action.MERGE, Action.DEPLOY) or (
            action in (Action.WAIT, Action.RETRY) and decision.stages == (Stage.MERGE,)):
        # K5: a merge retry keeps `success` (the gates passed; the merge call failed, HOM-824)
        status, conclusion, title = "completed", "success", "Wszystkie bramy zaliczone"
    else:
        status, conclusion, title = "in_progress", None, "W toku: " + _next(row)
    # HOM-1947: the round is spent without a review; say why (the full findings are in the log)
    if conclusion in ("failure", "action_required") and any(
            r.sha == facts.sha and r.state == State.FAIL and r.detail.startswith(PREFLIGHT_DETAIL)
            for r in facts.results):
        title += (" (pr-review kod 8: formularz PR-a, recenzja nie ruszyła, runda nie spalona)"
                  if engine.form_only(facts) else
                  " (pr-review kod 8: formularz PR-a albo etap 2, recenzja nie ruszyła)")
    rows = tuple(dict.fromkeys(x for r in facts.results if r.sha == facts.sha and r.state == State.FAIL
                               and r.detail.startswith(FORM_DETAIL) for x in r.detail.split("\n")[1:]))
    lines = ["%s: %s" % kv for kv in stage_rows(row)]
    lines += ["Klasa: %s, rundy: %s" % (row.get("klasa") or "?", _rounds(row)),
              "Następna akcja: " + _next(row)]
    if row.get("override"):
        lines.append("Obejście `guard:override`: " + ", ".join(row["override"]))
    result = Outcome(status, conclusion, title[:250], "\n".join("- " + x for x in lines + list(rows)))
    result.rows = rows
    return result


OWNER_ACTIONS = ("ESCALATE", "WAIT_OWNER", "ASK_OWNER_MERGE")
FOOTER_SHADOW = ("<sub>Bezpiecznik `SHADOW_MODE=all`: merge-guard niczego nie uruchamia ani nie "
                 "scala; recenzję (`pr-review`) i scalenie (`automerge`) prowadzą sesje.</sub>")
FOOTER_LIVE = ("<sub>merge-guard sam uruchamia testy, recenzję Claude'a%s i "
               "ewaluację tego PR-a (ewaluacja przed recenzjami, które czytają jej wynik dla tej głowy). %s</sub>")
FOOTER_MERGE_OWNER = ("Klasa C: scala tylko właściciel, nigdy automerge; po zaliczeniu wszystkich "
                      "bram check `merge-guard` ma stan `success`, więc wystarczy zwykły przycisk "
                      "scalenia.")
# HOM-895: the conflicted head's check is never `success` (a status `pending`, a check run
# `action_required`) and GitHub blocks the merge button
FOOTER_MERGE_OWNER_CONFLICT = ("Klasa C: scala tylko właściciel, nigdy automerge; przy konflikcie "
                               "z `main` check `merge-guard` nie ma stanu `success`, a przycisk "
                               "scalenia jest zablokowany do nowego commita.")
FOOTER_MERGE_GUARD = ("Po zaliczeniu wszystkich bram check `merge-guard` ma stan `success`, a w "
                      "następnym cyklu merge-guard sam scala PR przez `automerge`%s.")


def merges_itself(row):
    """A live row of a class merge-guard merges (A, B): its checklist carries K5_MARKER."""
    return row.get("mode") == "LIVE" and row.get("klasa") in tryb.MERGING


def footer_live(klasa, conflicted=False):
    """The live footer of one class: who reviews and who merges (A/B: merge-guard, HOM-824;
    C: the owner). `conflicted` (HOM-895, only ever true for class C via `conflict()`): no
    `success` and no merge-button promise."""
    if klasa in tryb.MERGING:
        merge = FOOTER_MERGE_GUARD % (
            "; wdrożenie, smoke i rollback wykonuje `homelab-renowacja`" if klasa == "B" else "")
    else:
        merge = FOOTER_MERGE_OWNER_CONFLICT if conflicted else FOOTER_MERGE_OWNER
    return FOOTER_LIVE % (", recenzję B" if klasa == "B" else "", merge)


def needed_grant(row):
    """The smallest grant of the rounds file that lets a snapshot row with used-up rounds through
    one more round: the reader takes the largest grant of a PR, so above the grant in use, and a
    budget above every round burned so far (review B5 of ae6c8bf). Past engine.MAX_EXTRA (the cap,
    HOM-1252) only closing is left;
    the panel's „Dodaj rundy” (HOM-1011) starts its choice here."""
    granted = max(0, (row.get("max_rounds") or engine.MAX_ROUNDS) - engine.MAX_ROUNDS)
    rounds = row.get("rounds") if isinstance(row.get("rounds"), int) else 0
    return max(granted + 1, rounds - engine.MAX_ROUNDS + 1)


def owner_line(row, conflicted=False):
    """What the owner is asked for, or None. `conflicted`: the head conflicts with main (HOM-893,
    `conflict()`), so the merge step is not „gotowy do scalenia”."""
    action = row.get("action")
    if action not in OWNER_ACTIONS:
        return None
    if conflicted:
        return CONFLICT_LINE
    if row.get("exhausted"):
        limited = "limit_recenzji" in (row.get("statuses") or {}).values()
        prefix = "limit recenzji (pr-review, kod 5); " if limited else ""
        needed = needed_grant(row)
        if needed > engine.MAX_EXTRA:
            return prefix + "limit rund wyczerpany (%s), ponad %d dodatkowych: zamknij PR" % (
                _rounds(row), engine.MAX_EXTRA)
        # HOM-1020: the parser skips a line without digits after HOM-, so the line is ready to paste
        issue = row.get("issue")
        hint = "" if issue else " (PR nie ma `Closes HOM-n`: wpisz numer zadania zamiast `HOM-n`)"
        return prefix + ("limit rund wyczerpany (%s): „Dodaj rundy” w panelu merge-guard z kodem TOTP "
                "(HOM-1011), albo dopisz w CT 103 do `/etc/homelab/merge-guard-rundy` "
                "linię `%s %d %s` (jedna runda więcej)%s, albo zamknij PR"
                % (_rounds(row), row.get("pr") or "<PR>", needed, issue or "HOM-n", hint))
    # HOM-2125 A3: class A/B reaches the owner on `scalenie` only when automerge did not merge
    if "scalenie" in (row.get("stages") or []) and not merges_itself(row):
        return "wszystkie bramy zaliczone: PR gotowy do scalenia przez właściciela"
    return "eskalacja (%s): %s" % (", ".join(row.get("stages") or []) or "-", row.get("reason") or "")


def checklist_body(row, plan, out, conflicted=False):
    """The comment: the same text for the same facts, so an unchanged state is never written."""
    table = "\n".join("| %s | %s |" % kv for kv in stage_rows(row))
    owner = owner_line(row, conflicted)
    live = row.get("mode") == "LIVE"
    return "\n".join(
        [CHECKLIST_MARKER] + ([K5_MARKER] if merges_itself(row) else []) + [
        "**merge-guard** · klasa **%s** · `%s` · rundy **%s** · konto Claude: **%s** · tryb **%s**"
        % (row.get("klasa") or "?", (row.get("sha") or "")[:7], _rounds(row), plan,
           "LIVE" if live else "SHADOW"),
        "",
        "| Etap | Stan |", "|---|---|", table, "",
        "**Check `merge-guard`:** %s" % out.title,
        "**Następna akcja:** %s" % _next(row)]
        + (["", "Popraw opis PR-a (`pr-utworz --edytuj`); sama poprawka opisu uruchamia recenzję od nowa.",
            "```", *out.rows, "```"] if out.rows else [])
        + (["**Dla właściciela:** %s" % owner] if owner else [])
        + ["", footer_live(row.get("klasa"), conflicted) if live else FOOTER_SHADOW, ""])


# ---------- the reporter ----------

def backoff(fails):
    """Seconds to wait after `fails` failed writes of one content in a row, 0: the next tick."""
    return 0 if fails < MAX_FAILS else min(BACKOFF_BASE * 2 ** (fails - MAX_FAILS), BACKOFF_MAX)


class Reporter:
    """Writes the check and the comment of every PR head whose content changed."""

    def __init__(self, writer, path, plan=lambda: "unknown", kind=DEFAULT_KIND, out=print,
                 clock=time.time):
        self.writer, self.path, self.plan, self.kind, self.out = writer, path, plan, kind, out
        self.clock = clock
        self.state = self._load()

    # -- HOM-846: failed writes are retried with a backoff, never given up
    def _waiting(self, mine, sig):
        """True while a failed write of this content waits for its next try."""
        return (mine.get("fail_sig") == sig and mine.get("fails", 0) >= MAX_FAILS
                and self.clock() < mine.get("next_try", 0))

    def _failed(self, mine, sig, what, pr, error):
        """The state after one more failed write of `sig`, logged with the next try. The written
        signature is dropped: a failed write may still have reached GitHub (a 502 after the
        change), so the next content is written whatever was written before (review B b7f4080b)."""
        fails = mine.get("fails", 0) + 1 if mine.get("fail_sig") == sig else 1
        out = {k: v for k, v in mine.items() if k != "sig"}
        out.update(fails=fails, fail_sig=sig)
        gap = backoff(fails)
        if gap:
            out["next_try"] = self.clock() + gap
            self.out("merge-guard: %s PR #%d: %s; błąd %d z rzędu, ponowię za %d min"
                     % (what, pr, str(error)[:300], fails, gap // 60))
        else:
            self.out("merge-guard: %s PR #%d: %s" % (what, pr, str(error)[:300]))
        return out

    def _written(self, mine, sig, what, pr):
        if mine.get("fail_sig") == sig and mine.get("fails"):
            self.out("merge-guard: %s PR #%d zapisany po %d nieudanych próbach (API GitHuba wróciło)"
                     % (what, pr, mine["fails"]))

    def _by_sha(self):
        """SHA -> state of the last `merge-guard` status written on it by any PR (HOM-865)."""
        if not isinstance(self.state.get("by_sha"), dict):
            self.state["by_sha"] = {}
        return self.state["by_sha"]

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("checks"), dict) \
                    and isinstance(data.get("comments"), dict):
                # HOM-846 (review B 7659bc29): a record with a failed write kept its written
                # signature before this version; that write may have reached GitHub, so the
                # signature is not trusted and the state is written again
                for part in ("checks", "comments"):
                    for rec in data[part].values():
                        if isinstance(rec, dict) and rec.get("fails"):
                            rec.pop("sig", None)
                return data
        except (OSError, ValueError):
            pass
        return {"kind": None, "checks": {}, "comments": {}}

    def _save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.state, f, sort_keys=True)
        os.replace(self.path + ".tmp", self.path)

    def tick(self, items, open_prs=None):
        """items: [(facts, decision, row)] of the PRs read. Returns the number of writes made."""
        writes = 0
        plan = None
        for facts, decision, row in items:
            out = outcome(facts, decision, row)
            if out is None:
                continue
            try:
                writes += self._check(facts, out)
                if not (facts.renovate or facts.draft):
                    plan = plan or self.plan()
                    writes += self._comment(facts, checklist_body(
                        row, plan, out, conflict(facts, decision)))
            except WriteViolation:
                raise
            except Exception as e:  # noqa: BLE001 - a failed report never stops the decisions
                self.out("merge-guard: report PR #%d: %s" % (facts.pr, str(e)[:300]))
        if open_prs is not None:  # forget what closed
            keep = {str(n) for n in open_prs}
            for part in ("checks", "comments"):
                self.state[part] = {k: v for k, v in self.state[part].items() if k in keep}
            shas = {c.get("sha") for c in self.state["checks"].values() if isinstance(c, dict)}
            self.state["by_sha"] = {k: v for k, v in self._by_sha().items() if k in shas}
        self._save()
        return writes

    # -- the check
    def _check(self, facts, out):
        key, sig = str(facts.pr), out.signature()
        mine = self.state["checks"].get(key) or {}
        if mine.get("sha") != facts.sha:
            mine = {}  # a new head is a new check
        # HOM-865 (review B3/B5 of 6fcc94e): the status belongs to the SHA; another PR on it may
        # have written another state (pending/success/failure) since, then this PR's own signature
        # does not skip the write. The state, not the text: two held PRs never rewrite each other.
        state = sha_state(out)
        on_sha = self._by_sha().get(facts.sha)
        if (mine.get("sig") == sig and on_sha in (None, state)) or self._waiting(mine, sig):
            return 0
        # HOM-881: until this write is known to have worked, nobody knows the state on GitHub, so
        # the next PR read on the SHA writes again; saved first: the process may die in the write
        self._by_sha()[facts.sha] = UNSURE
        self._save()
        try:
            made = self._write_check(facts, out, mine)
        except WriteError as e:
            self.state["checks"][key] = {**self._failed(mine, sig, "check", facts.pr, e),
                                         "sha": facts.sha}
            self._save()
            return 0
        self._written(mine, sig, "check", facts.pr)
        self.state["checks"][key] = {"sha": facts.sha, "sig": sig, **made}
        self._by_sha()[facts.sha] = state
        self._save()
        return 1

    def _write_check(self, facts, out, mine):
        kind = self.kind if self.kind != "auto" else (self.state.get("kind") or "checkrun")
        if kind == "checkrun":
            try:
                return self._check_run(facts, out, mine)
            except WriteError as e:
                if self.kind != "auto" or mine.get("id") or e.code not in (401, 403, 404):
                    raise
                self.out("merge-guard: no check runs for this token (HTTP %s): commit status "
                         "`merge-guard` instead" % e.code)
                self.state["kind"] = "status"
        return self._commit_status(facts, out)

    def _check_run(self, facts, out, mine):
        body = {"status": out.status, "output": {"title": out.title, "summary": out.summary}}
        if out.conclusion:
            body["conclusion"] = out.conclusion
        if facts.url:
            body["details_url"] = facts.url
        if mine.get("id") and mine.get("how") == "checkrun":
            try:
                self.writer.call("PATCH", "check-runs/%d" % mine["id"], body)
                return {"id": mine["id"], "how": "checkrun"}
            except WriteError as e:
                if e.code not in (404, 422):
                    raise
        made = self.writer.call("POST", "check-runs", {"name": NAME, "head_sha": facts.sha, **body})
        return {"id": made.get("id"), "how": "checkrun"}

    def _commit_status(self, facts, out):
        body = {"state": STATUS_STATE[out.status if out.status != "completed" else
                                      out.conclusion], "context": NAME,
                "description": out.title[:140]}
        if facts.url:
            body["target_url"] = facts.url
        made = self.writer.call("POST", "statuses/%s" % facts.sha, body)
        return {"id": made.get("id"), "how": "status"}

    def success_written(self, pr, sha):
        """HOM-861 A2: this reporter's `merge-guard` status of the head is `success` on GitHub: its
        last write worked (a failed or waiting write drops `sig`) and no other PR on the SHA wrote
        another state since. Only then may the merge run in the same tick."""
        mine = self.state["checks"].get(str(pr)) or {}
        return (mine.get("sha") == sha and bool(mine.get("sig")) and not mine.get("fails")
                and self._by_sha().get(sha) == "success")

    # -- K5: the checklist of a merged PR (the executor's deploy follow-up, HOM-824)
    def comment_id(self, pr):
        """The id of the PR's checklist comment this reporter wrote, 0 when none."""
        return int((self.state["comments"].get(str(pr)) or {}).get("id") or 0)

    def note(self, pr, comment_id, body):
        """Write `body` into the checklist comment (PATCH; POST when it is gone or unknown).
        Returns the comment id. Raises WriteError."""
        if comment_id:
            try:
                self.writer.call("PATCH", "issues/comments/%d" % comment_id, {"body": body})
                return comment_id
            except WriteError as e:
                if e.code != 404:
                    raise
        made = self.writer.call("POST", "issues/%d/comments" % pr, {"body": body})
        return int(made.get("id") or 0)

    # -- the comment
    def _comment(self, facts, body):
        body = public(body)  # compared with the comment on GitHub below: a notice is not written every tick
        key = str(facts.pr)
        mine = self.state["comments"].get(key) or {}
        sig = hashlib.sha1(body.encode("utf-8")).hexdigest()
        if self._waiting(mine, sig):
            return 0
        cid = facts.checklist_id or mine.get("id")
        if cid:
            same = facts.checklist_body == body if facts.checklist_id else mine.get("sig") == sig
            if same:
                self.state["comments"][key] = {"id": cid, "sig": sig}
                return 0
        try:
            made, how = None, "PATCH"
            if cid:
                try:
                    made = self.writer.call("PATCH", "issues/comments/%d" % cid, {"body": body})
                except WriteError as e:
                    if e.code != 404:  # the comment is gone: write it again
                        raise
            if made is None:
                how = "POST"
                made = self.writer.call("POST", "issues/%d/comments" % facts.pr, {"body": body})
        except WriteError as e:
            self.state["comments"][key] = self._failed(mine, sig, "comment", facts.pr, e)
            self._save()
            return 0
        self._written(mine, sig, "comment", facts.pr)
        self.state["comments"][key] = {"id": made.get("id") or cid, "sig": sig}
        self._save()
        self.out("merge-guard: comment PR #%d: %s" % (facts.pr, how))
        return 1


def report_path(log):
    return os.path.join(os.path.dirname(log), "report.json")
