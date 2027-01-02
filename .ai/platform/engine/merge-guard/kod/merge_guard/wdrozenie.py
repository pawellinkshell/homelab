"""merge-guard K5 (HOM-824): what happens after merge-guard merged a PR. Pure, no I/O.

The deploy of class B is not run here. homelab-renowacja (.ai/platform/services/smoke/kod/renowacja.py, CT 103,
:20/:50) deploys every merge to main since HOM-582: `wdroz.py <dir>` per stack or component,
smoke, and on ❌ at once `app-rollback` / `deploy-rollback`, then a Linear issue „Dla
właściciela” and the stack held. A second deployer would collide with it on pve-op, and a second
rollback would undo the previous good deploy (app-rollback restores only the last one) or be
refused. So merge-guard records the deploy it hands over (`mg:<pr>:<merge_sha>:deploy`), reads
renowacja's result comments under the PR, and records the smoke (`...:smoke`) and the rollback
(`...:rollback`) renowacja reported. The comments come from renowacja's own code (one per dir).

Entry (executor.json `wdrozenia`, one per merged PR): pr, klasa, sha (head), merge_sha,
merged_at, dirs (None = not read yet), results {dir: verdict}, status, closed, keys, comment_id,
note_sig, and after a failed write of the note: note_fails, note_fail_sig, note_next (the next try).
"""
import hashlib
import re

from .sources import CHECKLIST_MARKER

TIMEOUT = 8 * 3600   # s: renowacja runs :20/:50, skips 01:30-05:00 and defers past its pass budget
KEEP = 20            # closed entries kept for the panel

# The first line of each result comment of renowacja (one per dir and pass).
LINE = re.compile(r"^\S+ `renowacja`: `([^`]+)` (.*)", re.S)
ISSUE = re.compile(r"Zadanie: (https?://[^\s,]+?)(?=,|\.\s|\.$|\s|$)")

PASS, FAIL, NOT_RUN, MANUAL, UNKNOWN, NOT_NEEDED, WAITING = (
    "PASS", "FAIL", "niewdrozone", "reczne", "nieznane", "nie_dotyczy", "czeka")
STATUS_PL = {PASS: "✅ wdrożone, smoke bez ❌", FAIL: "❌ smoke nie przeszedł",
             NOT_RUN: "⚠️ niewdrożone (wstrzymane albo błąd wdrożenia)",
             MANUAL: "ℹ️ wdrożenie ręczne", UNKNOWN: "⚠️ brak wyniku renowacji",
             NOT_NEEDED: "— nie dotyczy", WAITING: "⏳ czeka na przebieg renowacji"}
ROLLBACK_PL = {"ok": "✅ wycofany automatycznie", "failed": "❌ wycofanie się nie udało",
               "brak": "— nic do wycofania"}


def known_dirs(renowacja):
    """Dirs renowacja deploys or comments on after a merge (its own sets, never a copy)."""
    return set(renowacja.SCALENIA) | set(renowacja.KOMPONENTY) | set(renowacja.RECZNE)


def deploy_dirs(files, known, stos_z_sciezki):
    """Stacks of the PR files that renowacja handles, sorted; `stos_z_sciezki`: the resolver's."""
    return sorted({stos_z_sciezki(f.get("filename") or "") for f in files} & set(known))


def verdict(body):
    """(dir, {deploy, smoke, rollback, issue, drift}) of one renowacja comment, else None."""
    m = LINE.match((body or "").strip())
    if not m:
        return None
    name, text = m.group(1), m.group(2)
    issue = ISSUE.search(text)
    out = {"deploy": None, "smoke": None, "rollback": None,
           "issue": issue.group(1) if issue else None, "drift": None}
    if text.startswith("niewdrożony"):
        out["deploy"] = "fail"
    elif text.startswith("wdrożony"):
        out.update(deploy="ok", smoke=PASS, drift=body.lstrip().startswith("✅"))
    elif text.startswith("po wdrożeniu nie przeszedł"):
        first = text.split("\n", 1)[0]
        rollback = ("failed" if "wycofanie się nie udało" in first
                    else "ok" if ", wycofany" in first else "brak")
        out.update(deploy="ok", smoke=FAIL, rollback=rollback)
    elif text.startswith("wstrzymany"):
        out["deploy"] = "held"
    elif text.startswith("bez automatycznego wdrożenia"):
        out["deploy"] = "manual"
    else:
        return None
    return name, out


def new_entry(pr, klasa, sha, merge_sha, merged_at, dirs, comment_id=0):
    entry = {"pr": pr, "klasa": klasa, "sha": sha, "merge_sha": merge_sha, "merged_at": merged_at,
             "dirs": dirs, "results": {}, "status": WAITING, "closed": False, "keys": {},
             "comment_id": comment_id or 0, "note_sig": None, "note_fails": 0}
    if klasa != "B" or dirs == []:
        entry.update(status=NOT_NEEDED, closed=True)
    return entry


def key(entry, step):
    return "mg:%d:%s:%s" % (entry["pr"], entry["merge_sha"], step)


def status_of(entry):
    """The status once every dir has a verdict, else WAITING."""
    res = [entry["results"].get(d) for d in entry["dirs"] or ()]
    if not res or any(r is None for r in res):
        return WAITING
    if any(r["smoke"] == FAIL for r in res):
        return FAIL
    if any(r["deploy"] in ("fail", "held") for r in res):
        return NOT_RUN
    if any(r["deploy"] == "manual" for r in res):
        return MANUAL
    return PASS


def rollback_of(entry):
    """`ok` (every failed dir rolled back), `failed` (any rollback failed), `brak` or None."""
    failed = [r for r in entry["results"].values() if r and r["smoke"] == FAIL]
    if not failed:
        return None
    if any(r["rollback"] == "failed" for r in failed):
        return "failed"
    return "ok" if all(r["rollback"] == "ok" for r in failed) else "brak"


def observe(entry, comments, now, since):
    """Read renowacja's comments newer than the merge (`since`, epoch) into the entry; close it
    when every dir has a verdict or after TIMEOUT. Returns [(step, outcome, detail)] of what
    became known now: `smoke` once, `rollback` once (only after a smoke FAIL)."""
    if entry["closed"] or entry["dirs"] is None:
        return []
    for c in sorted(comments, key=lambda c: (c.get("at") or 0, c.get("id") or 0)):
        if (c.get("at") or 0) < since:
            continue
        found = verdict(c.get("body"))
        if found and found[0] in entry["dirs"]:
            entry["results"][found[0]] = found[1]  # a later pass of the same dir wins
    status = status_of(entry)
    if status == WAITING and now - entry["merged_at"] >= TIMEOUT:
        status = UNKNOWN
    if status == WAITING:
        return []
    entry.update(status=status, closed=True)
    issues = sorted({r["issue"] for r in entry["results"].values() if r and r.get("issue")})
    detail = ", ".join("%s: %s" % (d, dir_text(entry["results"].get(d))) for d in entry["dirs"])
    events = [("smoke", status, detail + ("; zadanie: " + ", ".join(issues) if issues else ""))]
    rollback = rollback_of(entry)
    if rollback:
        events.append(("rollback", rollback, "homelab-renowacja: %s" % ROLLBACK_PL[rollback]
                       + ("; zadanie: " + ", ".join(issues) if issues else "")))
    return events


def dir_text(r):
    if r is None:
        return "brak wyniku"
    if r["smoke"] == FAIL:
        return "smoke ❌, " + ROLLBACK_PL[r["rollback"] or "brak"]
    if r["smoke"] == PASS:
        return "wdrożony, smoke ✅" + ("" if r.get("drift") else " (dryf do sprawdzenia)")
    return {"fail": "niewdrożony po próbach", "held": "wstrzymany (otwarte zadanie)",
            "manual": "wdrożenie ręczne"}.get(r["deploy"], "?")


def owner_text(entry):
    """What the owner is asked for after the merge, or None."""
    issues = sorted({r["issue"] for r in entry["results"].values() if r and r.get("issue")})
    link = (" Zadanie renowacji: " + ", ".join(issues) + ".") if issues else ""
    status = entry["status"]
    if status == FAIL:
        rb = rollback_of(entry)
        return ("smoke po wdrożeniu nie przeszedł; %s.%s" % (ROLLBACK_PL[rb or "brak"], link))
    if status == NOT_RUN:
        return "renowacja nie wdrożyła zmiany (wstrzymany stos albo błąd wdrożenia).%s" % link
    if status == MANUAL:
        if issues:  # HOM-1197: renowacja opened an owner task (database migration)
            return "czeka na decyzję właściciela:%s" % link
        return "katalog bez automatycznego wdrożenia: agent wdraża ręcznie (`wdroz.py`)."
    if status == UNKNOWN:
        return ("brak wyniku renowacji po %d h: sprawdź `journalctl -u homelab-renowacja` "
                "w CT 103." % (TIMEOUT // 3600))
    return None


def note_body(entry):
    """The checklist comment after the merge: the same text for the same entry."""
    rows = [("Scalenie (automerge)", "✅ scalony przez merge-guard (`%s`)" % entry["merge_sha"][:7])]
    if entry["klasa"] == "B":
        if entry["dirs"] is None:
            rows.append(("Wdrożenie (homelab-renowacja)", "⏳ czytam zmienione katalogi"))
        elif not entry["dirs"]:
            rows.append(("Wdrożenie (homelab-renowacja)",
                         "— nie dotyczy (skrypty i workflowy działają z `main`)"))
        else:
            rows.append(("Wdrożenie (homelab-renowacja)", STATUS_PL[entry["status"]]))
            for d in entry["dirs"]:
                rows.append(("· `%s`" % d, dir_text(entry["results"].get(d))
                             if d in entry["results"] else STATUS_PL[WAITING]))
            rb = rollback_of(entry)
            rows.append(("Rollback", ROLLBACK_PL[rb] if rb else "— nie dotyczy"))
    owner = owner_text(entry)
    return "\n".join(
        [CHECKLIST_MARKER,
         "**merge-guard** · klasa **%s** · head `%s` · scalony `%s` · tryb **LIVE**"
         % (entry["klasa"], entry["sha"][:7], entry["merge_sha"][:7]), "",
         "| Etap | Stan |", "|---|---|"]
        + ["| %s | %s |" % r for r in rows] + [""]
        + (["**Dla właściciela:** %s" % owner] if owner else [])
        + ["", "<sub>merge-guard scala klasy A i B; wdrożenie "
           "klasy B, smoke i rollback wykonuje `homelab-renowacja`, merge-guard zapisuje ich "
           "wynik.</sub>", ""])


def signature(body):
    return hashlib.sha1(body.encode("utf-8")).hexdigest()


def prune(entries):
    """Open entries and the KEEP newest closed ones."""
    closed = sorted((e for e in entries.values() if e.get("closed")),
                    key=lambda e: e.get("merged_at") or 0, reverse=True)[:KEEP]
    keep = {str(e["pr"]) for e in closed} | {k for k, e in entries.items() if not e.get("closed")}
    return {k: e for k, e in entries.items() if k in keep}


__all__ = ["TIMEOUT", "KEEP", "known_dirs", "deploy_dirs", "verdict", "new_entry", "key",
           "status_of", "rollback_of", "dir_text", "observe", "owner_text", "note_body", "signature", "prune"]
