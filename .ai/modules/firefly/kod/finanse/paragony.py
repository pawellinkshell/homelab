#!/usr/bin/env python3
"""Receipt reader, stage 1 (HOM-158, part of HOM-149).

Takes one receipt (a Paperless-ngx document or a local file), has Claude read it into line items with a
product category each, checks that the items add up to the receipt total and points at the matching
Firefly III transaction. Nothing is written anywhere: the result is JSON on stdout.

  FIREFLY_TOKEN=... python3 .ai/modules/firefly/kod/finanse/paragony.py --dokument 123
  python3 .ai/modules/firefly/kod/finanse/paragony.py --plik /tmp/paragon.jpg --bez-firefly

The reader is the `claude` CLI in print mode (owner decision 2026-11-11: receipts are read by an AI
model; CT 103 has no Anthropic API key, the CLI runs on the subscription). The receipt is copied to a
private temporary directory and Claude gets one tool, Read, so nothing can be changed by what a receipt says.

Paperless is read through the agent read-only gate (`:8202`, token in ~/.config/homelab/bramka-token,
HOM-247), the only Paperless path CT 103 has once the egress firewall is on. PAPERLESS_TOKEN (a user
token) switches to the app itself at PAPERLESS_URL instead, e.g. for the owner on another machine.

Env: PAPERLESS_TOKEN, PAPERLESS_URL, PAPERLESS_BRAMKA_URL, BRAMKA_TOKEN_FILE, FIREFLY_TOKEN (GET only), FIREFLY_URL,
PARAGONY_CLAUDE (path of the CLI). The output holds real purchases: never commit it.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request
from decimal import Decimal as D

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from kategorie import Firefly  # noqa: E402

# Categories, schema, rules and checks are shared with the automaton in CT 101 (HOM-331).
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "paperless", "kod", "terminy"))
from paragon_odczyt import (CATEGORIES, CENT, DISCOUNTS, RULES, SCHEMA, check, lines_total,  # noqa: E402,F401
                            money, normalise, parse_date)

PAPERLESS = os.environ.get("PAPERLESS_URL", "http://192.168.51.12:8000")
PAPERLESS_BRAMKA = os.environ.get("PAPERLESS_BRAMKA_URL", "http://192.168.51.25:8202")
CLAUDE = os.environ.get("PARAGONY_CLAUDE", os.path.expanduser("~/.local/bin/claude"))
MODEL = "sonnet"
READ_TIMEOUT = 300  # seconds for one receipt
# A card payment is booked by the bank up to a few days after the purchase, rarely the day before (time zones).
DAYS_BEFORE, DAYS_AFTER = 1, 5

EXTENSIONS = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp",
              "image/gif": ".gif"}

PROMPT = """Read the file {name} in the current directory with the Read tool. It is a photo or scan of a shop \
receipt (most often Polish). Return its content as structured data.

""" + RULES.replace("{", "{{").replace("}", "}}")


# ---------------------------------------------------------------- Claude

def claude_command(name, model):
    return [CLAUDE, "-p", PROMPT.format(name=name, discounts=DISCOUNTS), "--model", model,
            "--tools", "Read", "--allowedTools", "Read", "--output-format", "json",
            "--json-schema", json.dumps(SCHEMA), "--no-session-persistence"]


def parse_reply(stdout):
    """The receipt object from the CLI's JSON envelope (`structured_output`, else JSON in `result`)."""
    try:
        reply = json.loads(stdout)
    except ValueError:
        raise ReadError("czytnik nie zwrócił JSON-a") from None
    if isinstance(reply, list):  # some CLI versions print the list of events
        reply = next((e for e in reversed(reply) if isinstance(e, dict) and e.get("type") == "result"), {})
    if not isinstance(reply, dict) or reply.get("is_error"):
        detail = str(reply.get("result", ""))[:200] if isinstance(reply, dict) else ""
        raise ReadError("czytnik zgłosił błąd: " + detail)
    data = reply.get("structured_output")
    if data is None:
        text = str(reply.get("result") or "")
        found = re.search(r"\{.*\}", text, re.S)
        try:
            data = json.loads(found.group(0)) if found else None
        except ValueError:
            data = None
    if not isinstance(data, dict) or not isinstance(data.get("pozycje"), list):
        raise ReadError("czytnik nie zwrócił danych paragonu")
    return data


class ReadError(Exception):
    pass


def read_receipt(path, model=MODEL, run=subprocess.run):
    """Ask Claude to read the receipt file. It sees a private copy in an otherwise empty directory."""
    with tempfile.TemporaryDirectory(prefix="paragon-") as work:  # mode 0700
        name = "paragon" + os.path.splitext(path)[1].lower()
        shutil.copyfile(path, os.path.join(work, name))
        try:
            done = run(claude_command(name, model), cwd=work, capture_output=True, text=True, timeout=READ_TIMEOUT)
        except FileNotFoundError:
            raise ReadError(f"nie ma programu {CLAUDE} (ustaw PARAGONY_CLAUDE)") from None
        except subprocess.TimeoutExpired:
            raise ReadError(f"czytnik nie odpowiedział w {READ_TIMEOUT} s") from None
    if done.returncode != 0 and not done.stdout.strip():
        raise ReadError(f"czytnik zakończył się kodem {done.returncode}: {done.stderr.strip()[:200]}")
    return parse_reply(done.stdout)


# ---------------------------------------------------------------- Paperless

def paperless_access():
    """(base URL, Authorization value): the user's own PAPERLESS_TOKEN, else the agent gate."""
    if os.environ.get("PAPERLESS_TOKEN"):
        return PAPERLESS, "Token " + os.environ["PAPERLESS_TOKEN"]
    path = os.path.expanduser(os.environ.get("BRAMKA_TOKEN_FILE", "~/.config/homelab/bramka-token"))
    try:
        with open(path, encoding="utf-8") as fh:
            gate = fh.read().strip()
    except OSError:
        gate = ""
    if not gate:
        sys.exit(f"Brak tokenu: nie ma tokenu bramki ({path}) ani zmiennej PAPERLESS_TOKEN "
                 "(token użytkownika Paperlessa z prawem odczytu).")
    return PAPERLESS_BRAMKA, "Bearer " + gate


def fetch_document(doc_id, token, folder, opener=urllib.request.urlopen, base=None, auth=None):
    """Download the original of a Paperless document into `folder` (file mode 0600). Returns the path.
    `base`/`auth` from paperless_access(); without them `token` is a Paperless user token."""
    base = base or PAPERLESS
    req = urllib.request.Request(f"{base}/api/documents/{int(doc_id)}/download/?original=true",
                                 headers={"Authorization": auth or "Token " + token})
    try:
        with opener(req, timeout=120) as resp:
            kind = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            body = resp.read()
    except urllib.error.HTTPError as err:
        sys.exit(f"Paperless: dokument {doc_id}: HTTP {err.code}")
    except OSError as err:
        sys.exit(f"Paperless nie odpowiada ({base}): {err}")
    if kind not in EXTENSIONS:
        sys.exit(f"Paperless: dokument {doc_id} ma typ {kind or 'nieznany'}; czytam tylko PDF i zdjęcia")
    path = os.path.join(folder, f"dokument-{int(doc_id)}{EXTENSIONS[kind]}")
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(body)
    return path


# ---------------------------------------------------------------- Firefly III

STOPWORDS = {"sklep", "market", "polska", "spolka", "sp", "zoo", "sa", "nr", "the"}


def words(text):
    """Lower-case ASCII words of 3+ letters, without company-form noise."""
    plain = unicodedata.normalize("NFKD", (text or "").replace("ł", "l").replace("Ł", "L"))
    plain = plain.encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z0-9]{3,}", plain) if w not in STOPWORDS}


def same_shop(shop, split):
    text = " ".join(str(split.get(k) or "") for k in ("description", "destination_name")).lower()
    plain = " ".join(sorted(words(text)))
    return any(w in plain for w in words(shop))


def candidates(ff, receipt):
    """Withdrawal splits whose amount equals the receipt total and whose date is close to the purchase."""
    total, day = money(receipt.get("suma")), parse_date(receipt.get("data"))
    if total is None or total <= 0 or day is None:
        return []
    currency = (receipt.get("waluta") or "PLN").upper()
    start, end = day - datetime.timedelta(days=DAYS_BEFORE), day + datetime.timedelta(days=DAYS_AFTER)
    found = []
    for group in ff.pages("/transactions", type="withdrawal", start=start.isoformat(), end=end.isoformat()):
        for split in group["attributes"]["transactions"]:
            amounts = {(split.get("currency_code"), money(split.get("amount")))}
            if split.get("foreign_amount") not in (None, ""):
                amounts.add((split.get("foreign_currency_code"), money(split["foreign_amount"])))
            booked = parse_date(str(split.get("date") or "")[:10])
            if (currency, total) not in amounts or booked is None or not start <= booked <= end:
                continue
            found.append({
                "id": group["id"], "data": booked.isoformat(), "kwota": str(money(split["amount"])),
                "waluta": split.get("currency_code"), "opis": split.get("description"),
                "odbiorca": split.get("destination_name"), "konto": split.get("source_name"),
                "kategoria": split.get("category_name"), "dni_po_zakupie": (booked - day).days,
                "sklep_pasuje": same_shop(receipt.get("sklep"), split),
            })
    return sorted(found, key=lambda c: (not c["sklep_pasuje"], abs(c["dni_po_zakupie"]), c["id"]))


def choose(found):
    """(transaction or None, verdict). With several candidates the shop name decides, else it is ambiguous."""
    if not found:
        return None, "brak transakcji o tej kwocie w pobliżu daty zakupu"
    if len(found) == 1:
        return found[0], "jedna transakcja o tej kwocie"
    named = [c for c in found if c["sklep_pasuje"]]
    if len(named) == 1:
        return named[0], f"{len(found)} transakcje o tej kwocie, jedna z nazwą sklepu"
    return None, f"niejednoznaczne: {len(named) or len(found)} pasujące transakcje"


# ---------------------------------------------------------------- output

def report(receipt, ff=None, document=None, today=None):
    reasons = check(receipt, today)
    lines = lines_total(receipt)
    result = {"dokument": document, "paragon": normalise(receipt),
              "suma_pozycji": None if lines is None else str(lines)}
    if ff is None:
        result["transakcja"], result["dopasowanie"], result["kandydaci"] = None, "pominięte (brak FIREFLY_TOKEN)", []
    elif not receipt.get("czy_paragon"):
        result["transakcja"], result["dopasowanie"], result["kandydaci"] = None, "pominięte (to nie paragon)", []
    else:
        found = candidates(ff, receipt)
        result["transakcja"], result["dopasowanie"] = choose(found)
        result["kandydaci"] = found
        if result["transakcja"] is None:
            reasons.append("transakcja w Firefly III: " + result["dopasowanie"])
    result["do_sprawdzenia"], result["powody"] = bool(reasons), reasons
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Paragon → pozycje z kategoriami + transakcja w Firefly III (tylko odczyt).")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dokument", type=int, metavar="ID", help="numer dokumentu w Paperlessie")
    source.add_argument("--plik", help="plik lokalny: PDF albo zdjęcie")
    parser.add_argument("--model", default=MODEL, help=f"model Claude (domyślnie {MODEL})")
    parser.add_argument("--bez-firefly", action="store_true", help="nie szukaj transakcji")
    args = parser.parse_args(argv)

    ff = None
    if not args.bez_firefly and os.environ.get("FIREFLY_TOKEN"):
        ff = Firefly(os.environ["FIREFLY_TOKEN"])
    with tempfile.TemporaryDirectory(prefix="paragon-pobrany-") as folder:
        if args.dokument is not None:
            base, auth = paperless_access()
            path = fetch_document(args.dokument, None, folder, base=base, auth=auth)
        else:
            path = args.plik
            if not os.path.isfile(path):
                sys.exit(f"Nie ma pliku {path}")
            if os.path.splitext(path)[1].lower() not in set(EXTENSIONS.values()) | {".jpeg"}:
                sys.exit("Czytam tylko PDF i zdjęcia (jpg, png, webp, gif).")
        try:
            receipt = read_receipt(path, args.model)
        except ReadError as err:
            sys.exit(f"Odczyt paragonu nie powiódł się: {err}")
    json.dump(report(receipt, ff, args.dokument), sys.stdout, ensure_ascii=False, indent=2)
    print()


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path[:0] = [str(repo / d) for d in (".ai/platform/engine/claude-code/kod", "scripts/agent")]
        import zdalnie
        zdalnie.tylko_ct103("paragony.py")
    main()
