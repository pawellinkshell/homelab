"""Published state of the finance stack (HOM-1993): /opt/pub/firefly/summary.json.

A thread of `dokumenty.py` writes it every 5 minutes from the three state files of this stack:
eb-sync.json (bank-sync, daily), kredyty.json (dokumenty, every 30 min) and paragony/spliit.json
(paragony, every 5 min). Readers see it on the Homepage tile „Stan modułów”, without a login, so:
- no amount, account, loan name, person, Spliit group or raw error text gets in; a bank name only
  where the owner allowed it: consent, failed download, balance mismatch;
- every row must match its pattern in ROWS, else nothing but an `error` is published.
`generated_at` is the time of writing. Each source is judged here by its own age, because a fresh
summary must not hide a dead source.
"""

import datetime
import json
import os
import re
import time

PUB_DIR = os.environ.get("FIREFLY_PUB", "/pub")
STATE_DIR = os.environ.get("FIREFLY_STAN", "/stan")
PUBLISH_EVERY = 300
BANKS_STALE = 26 * 3600      # s, the download runs once a day
LOANS_STALE = 3 * 3600       # s, written every 30 min
SPLIIT_STALE = 30 * 60       # s, written every 5 min
CONSENT_WARN = 14            # days before a bank consent ends
NAMES_MAX = 4

NAME = r"[^\W\d_][^\W\d_ .-]{0,23}(?:[ .-][^\W\d_]{1,24}){0,2}"   # a bank name has no digit: no amount or account passes
NAMES = rf"{NAME}(?:, {NAME}){{0,{NAMES_MAX - 1}}}(?: i \d{{1,2}} inne)?"
DATE = r"\d\d\.\d\d\.\d{4}"
DEAD = rf"❌ (?:brak danych|błąd odczytu|dane z {DATE} \d\d:\d\d)"
ROWS = {
    "Banki": rf"(?:⚠️ )?\d{{1,2}} pobranych, \d{{1,2}} z błędem(?:: {NAMES})?|❌ Firefly nie odpowiada|{DEAD}",
    "Nowe transakcje": r"\d{1,4}",
    "Zgody banków": rf"najbliższa wygasa {DATE} \({NAME}\)|⚠️ wygasa {DATE}: {NAMES}|❌ wygasła: {NAMES}|brak dat",
    "Salda": rf"zgodne z bankami|⚠️ do sprawdzenia: {NAMES}|⚠️ nie sprawdzono|nie sprawdzono",
    "Kopie historii": r"⚠️ \d{1,3} do sprawdzenia",
    "Kredyty": rf"\d{{1,2}} aktywne, 0 zaległych rat|⚠️ \d{{1,2}} aktywne, \d{{1,3}} zaległych rat|{DEAD}",
    "Następna rata": rf"{DATE}|brak",
    "Umowy": r"komplet|brak \d{1,2} z \d{1,2}",
    "Spliit": rf"rozliczone|do rozliczenia|brak grup|{DEAD}",
    "Wydatki": r"\d{1,5}",
}


class Forbidden(Exception):
    """A row outside ROWS."""


def check(pairs):
    for name, value in pairs:
        if name not in ROWS or not re.fullmatch(ROWS[name], value):
            raise Forbidden(name if name in ROWS else "?")
    return pairs


def load(path):
    try:
        with open(os.path.join(STATE_DIR, path), encoding="utf-8") as f:
            doc = json.load(f)
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def dead(doc, limit, now):
    """Why a source says nothing about now, or None."""
    if not doc.get("ts"):
        return "❌ brak danych"
    if now - doc["ts"] > limit:
        return f"❌ dane z {datetime.datetime.fromtimestamp(doc['ts']):%d.%m.%Y %H:%M}"
    return None


def bank_name(bank):
    text = str(bank.get("nazwa") or "")
    return text if re.fullmatch(NAME, text) else "bank"


def listed(banks):
    out = sorted(bank_name(b) for b in banks)
    more = len(out) - NAMES_MAX
    return ", ".join(out[:NAMES_MAX]) + (f" i {more} inne" if more > 0 else "")


def consent_row(banks, now):
    today, ends = datetime.date.fromtimestamp(now), []
    expired = [b for b in banks if b.get("zgoda_wygasla")]
    for b in banks:
        try:
            end = datetime.date.fromisoformat(b.get("zgoda_do") or "")
        except ValueError:
            continue
        if b in expired:
            continue
        if end < today:
            expired.append(b)
        else:
            ends.append((end, b))
    if expired:
        return f"❌ wygasła: {listed(expired)}"
    if not ends:
        return "brak dat"
    first = min(end for end, _ in ends)
    if (first - today).days <= CONSENT_WARN:
        soon = [b for end, b in ends if (end - today).days <= CONSENT_WARN]
        return f"⚠️ wygasa {first:%d.%m.%Y}: {listed(soon)}"
    return f"najbliższa wygasa {first:%d.%m.%Y} ({bank_name(next(b for end, b in ends if end == first))})"


def bank_rows(doc, now):
    banks = doc.get("banki") or {}
    failed = [b for b in banks.values() if b.get("wynik") != "ok"]
    state = "❌ Firefly nie odpowiada" if doc.get("blad") else dead(doc, BANKS_STALE, now)
    if not state:
        state = f"{len(banks) - len(failed)} pobranych, {len(failed)} z błędem"
        if failed:
            state = f"⚠️ {state}: {listed(failed)}"
    if not banks:
        return [["Banki", state]]
    balances = doc.get("salda") or {}
    differ = [b for key, b in banks.items() if (balances.get(key) or {}).get("rozne")]
    if balances.get("blad"):
        balance = "⚠️ nie sprawdzono"
    elif differ:
        balance = f"⚠️ do sprawdzenia: {listed(differ)}"
    else:
        matched = any((balances.get(key) or {}).get("zgodne") for key in banks)
        balance = "zgodne z bankami" if matched else "nie sprawdzono"
    rows = [["Banki", state], ["Nowe transakcje", str(sum(int(b.get("nowe") or 0) for b in banks.values()))],
            ["Zgody banków", consent_row(list(banks.values()), now)], ["Salda", balance]]
    unsure = len((doc.get("duplikaty") or {}).get("niepewne") or [])
    return rows + ([["Kopie historii", f"⚠️ {unsure} do sprawdzenia"]] if unsure else [])


def loan_rows(doc, now):
    state = dead(doc, LOANS_STALE, now) or ("❌ błąd odczytu" if doc.get("blad") else None)
    if state:
        return [["Kredyty", state]]
    loans = doc.get("kredyty") or []
    plan = [x for loan in loans for x in loan.get("harmonogram") or []]
    late = sum(1 for x in plan if x.get("status") == "zalegla")
    days = [x["termin"] for x in plan if x.get("status") == "nastepna"]
    missing = sum(1 for loan in loans if not loan.get("umowa"))
    return [["Kredyty", f"{'⚠️ ' if late else ''}{len(loans)} aktywne, {late} zaległych rat"],
            ["Następna rata", f"{datetime.date.fromisoformat(min(days)):%d.%m.%Y}" if days else "brak"],
            ["Umowy", f"brak {missing} z {len(loans)}" if missing else "komplet"]]


def spliit_rows(doc, now):
    groups = doc.get("grupy") or []
    state = dead(doc, SPLIIT_STALE, now)
    if not state and (not doc.get("ok") or any(g.get("blad") for g in groups)):
        state = "❌ błąd odczytu"
    if state:
        return [["Spliit", state]]
    if not groups:
        return [["Spliit", "brak grup"]]
    open_ = any(int(s.get("kwota") or 0) > 0 for g in groups for s in g.get("splaty") or [])
    return [["Spliit", "do rozliczenia" if open_ else "rozliczone"],
            ["Wydatki", str(sum(int(g.get("wydatki") or 0) for g in groups))]]


def source_rows(rows, name, path, now):
    """One broken state file must not hide the other two sources."""
    try:
        return check(rows(load(path), now))
    except (AttributeError, KeyError, TypeError, ValueError):
        return [[name, "❌ błąd odczytu"]]


def summary(now):
    out = {"schema": 1, "pairs": [],
           "generated_at": datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat(timespec="seconds")}
    try:
        out["pairs"] = (source_rows(bank_rows, "Banki", "eb-sync.json", now)
                        + source_rows(loan_rows, "Kredyty", "kredyty.json", now)
                        + source_rows(spliit_rows, "Spliit", "paragony/spliit.json", now))
    except Forbidden:
        out["error"] = "niedozwolona treść wiersza"
    return out


def publish(log, now=time.time):
    """A failure is only logged by type; the reader sees the age of the old file."""
    try:
        path = os.path.join(PUB_DIR, "summary.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(summary(now()), f, ensure_ascii=False)
        os.chmod(path + ".tmp", 0o644)
        os.replace(path + ".tmp", path)
    except Exception as e:  # noqa: BLE001 - the thread must outlive any bad state
        log(f"summary.json: {type(e).__name__}")


def publish_loop(log):
    while True:
        publish(log)
        time.sleep(PUBLISH_EVERY)
