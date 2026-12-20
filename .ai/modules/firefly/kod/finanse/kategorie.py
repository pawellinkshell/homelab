#!/usr/bin/env python3
"""Categories, tags and rules for Firefly III (HOM-146).

The table below is the single source of truth. The script turns it into Firefly III rules
(rule group "Kategorie i tagi"), so new transactions are categorised at import time, and fires
the rules over the existing history. Everything stays local: no transaction data leaves home.

  python3 .ai/modules/firefly/kod/finanse/kategorie.py            # report only: coverage of the last 12 months
  python3 .ai/modules/firefly/kod/finanse/kategorie.py --apply    # sync categories, tags and rules, fire them

Token: env FIREFLY_TOKEN. Pattern syntax (case-insensitive):
  "text"    destination account name contains text
  "^text"   destination account name starts with text
  "=text"   destination account name is exactly text
  "d:text"  description contains text
Letters outside ASCII (ą, ł, ż...) are matched case-sensitively, as Firefly III does: add both spellings.
A payee should match one category only. The first matching rule wins, both at import and when --apply
fires the rules over the history; the report lists payees that match more than one category.
Tag rows are independent of categories.

Patterns that name people or an employer stay out of the repo, in a local JSON file (env FINANSE_LOCAL,
default ~/.config/homelab/finanse.json), turned into the rule group "Reguły z pliku lokalnego":
  {"partnerka": ["Name Surname", "nr:PL00...", "d:text"],
   "przychody": {"Wynagrodzenie": ["EMPLOYER NAME"]}}
- "partnerka": transfers from or to the partner get the category "Rozliczenia z partnerką". A pattern is
  matched against the account name of the other side ("nr:" = its account number, "d:" = description).
  There is no amount in these rules: how much she owes is counted by the settling app (Spliit).
- "przychody": deposits whose payer name contains the pattern get the given category, so one payer
  booked under several account names is one income line.
Without the file the local rule group is left untouched.
"""
import argparse
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = os.environ.get("FIREFLY_URL", "http://192.168.51.12:8100") + "/api/v1"
GROUP = "Kategorie i tagi"

CATEGORIES = [
    ("Kredyty i raty", ["– raty", "– kredyt", "odsetki kredytu", "SPŁATY KREDYTU", "Opłata składki ubezpieczeniowej",
                        "odsetki karty", "karta kredytowa"]),
    ("Mieszkanie i media", ["Wspólnota Mieszkaniowa", "ENEA", "TAURON", "ZEC Service", "Korbank", "USKOM", "orange.pl",
                            "=Plus", "CleanWhale", "d:Czynsz", "d:Fundusz Remontowy"]),
    ("Podatki i urzędy", ["Urząd Skarbow", "URZĄD SKARBOW", "Urzędu Skarbowego", "Burmistrz", "Gmina Wrocław", "Prezydent Wrocławia",
                          "Urzad Miejski", "Urzad Gminy", "Poczta Polska"]),
    ("Ubezpieczenia", ["OMINIMO", "rankomat", "d:POLISA"]),
    ("Jedzenie: zakupy", ["Biedronka", "Żabka", "ZABKA", "Lidl", "Kaufland", "Carrefour", "^Dino", "REWE", "=Coop", "=Albert",
                          "Blumi", "Piekarnia", "Huel", "dietly", "Nasz sklep", "Wedlindrobex", "ASTON S.C.", "Pan Precel",
                          "Kiosk"]),
    ("Jedzenie: restauracje i dostawy", [
        "Glovo", "McDonald", "MCDONALDS", "Kfc", "Burger", "Kebab", "Restauracja", "Smażalnia", "Smazalnia", "^Bar ",
        "Karczma", "Cafe", "Coffee", "Caff", "STARBUCKS", "Bistro", "upmenu", "^Pep ", "Grill", "Mleczarnia", "SETKA",
        "Checz", "Balada", "Canto de", "Dekujeme", "Kotwica", "El Gordito", "Souvlaki", "Smalzi", "Tandyr", "Chingu",
        "Polish Lody", "Meet&Eat", "Chatka Puchatka", "Willa Marianna", "Le Mans", "Dach!", "Lesdomus", "Gofreak",
        "Kawia"]),
    ("Transport", ["Bolt", "BOLTEUP", "^Uber", "UBR ", "Freenow", "traficar", "Koleo", "ORLEN", "Moya", "=BP", "=MOL",
                   "moBILET", "Urbancard", "SkyCash", "ryanair", "Omio", "Wiener Linien", "=MVG", "AT Bus", "My Cicero",
                   "mPay", "parkin", "Con.Fid."]),
    ("Dom i wyposażenie", ["^IKEA", "Castorama", "MARKET OBI", "Leroy Merlin", "MEDIA MARKT", "KlinikaAGD", "Etroniks", "ELMAR"]),
    ("Zdrowie i uroda", ["Apteka", "Dr.Max", "DOZ", "Ginemedica", "Psycholog", "Rossman", "Jolie", "Lifestyle Solutions"]),
    ("Subskrypcje i usługi cyfrowe", ["=Apple", "Google One", "Google Play", "Spotify", "=Claude", "Openrouter", "Focusatwill",
                                      "Amazon Prime", "Prime Video", "startselect"]),
    ("Edukacja i rozwój", ["brave.courses", "d:Toastmasters", "Empik"]),
    ("Rozrywka i wyjazdy", ["Booking.com", "Hotel", "Babylon", "Stadion", "Schronisko", "Karłów", "damtry", "Decathlon"]),
    ("Zakupy internetowe", ["Allegro", "=Amazon", "Amazon Marketplace", "Amazon Retail", "ALIPAY", "tpay.com", "PayU", "Autopay", "PayPro", "Cashbill",
                            "Płatność BLIK w internecie", "InPost", "Nuvei"]),
    ("Gotówka", ["Bankomat", "Wypłata w bankomacie"]),
    ("Opłaty bankowe", ["^Opłata za", "=Prowizja", "Revolut (opłaty)", "Biuro Informacji Kredytowej", "VeloBank S.A."]),
]
# Categories without rules, assigned by hand.
# Settlements with the partner: set by the local rule (or by hand), shown apart from income and spending.
PARTNER_CATEGORY = "Rozliczenia z partnerką"
MANUAL_CATEGORIES = ["Przelewy do bliskich", "Darowizny", "Finanse", PARTNER_CATEGORY]
LOCAL_GROUP = "Reguły z pliku lokalnego"
LOCAL_FILE = os.environ.get("FINANSE_LOCAL", os.path.expanduser("~/.config/homelab/finanse.json"))

TAGS = [
    ("mieszkanie Wrocław", ["Wspólnota Mieszkaniowa Port Popowic", "ZEC Service", "Gmina Wrocław", "Prezydent Wrocławia",
                            "d:23223519", "d:Białowieska"]),
    ("nieruchomość Kożuchów", ["USKOM", "Burmistrz Kożuchowa", "1.Maja 43a", "d:Kożuch"]),
]
# Tags without rules, assigned by hand.
SHARED_TAG = "wspólne z partnerką"
MANUAL_TAGS = [SHARED_TAG]


def parse(pattern):
    """Return (firefly_trigger_type, value)."""
    if pattern.startswith("d:"):
        return "description_contains", pattern[2:]
    if pattern.startswith("^"):
        return "destination_account_starts", pattern[1:]
    if pattern.startswith("="):
        return "destination_account_is", pattern[1:]
    return "destination_account_contains", pattern


def fold(text):
    """Lower-case ASCII letters only: Firefly III compares other letters case-sensitively."""
    return "".join(c.lower() if c.isascii() else c for c in text)


def matches(pattern, dst, desc):
    kind, value = parse(pattern)
    value, dst, desc = fold(value), fold(dst or ""), fold(desc or "")
    if kind == "description_contains":
        return value in desc
    if kind == "destination_account_starts":
        return dst.startswith(value)
    if kind == "destination_account_is":
        return dst == value
    return value in dst


def candidates(dst, desc):
    """All categories whose patterns match; more than one is a conflict to fix in the table."""
    return [c for c, pats in CATEGORIES if any(matches(p, dst, desc) for p in pats)]


def categorize(dst, desc):
    """Local twin of the Firefly rules: (category or None, [tags])."""
    cats = candidates(dst, desc)
    return (cats[0] if cats else None), [t for t, pats in TAGS if any(matches(p, dst, desc) for p in pats)]


def make_rule(title, group_id, triggers, action, stop):
    """One Firefly rule: any of `triggers` [(type, value)] -> one action (type, value)."""
    return {"title": title, "rule_group_id": str(group_id), "trigger": "store-journal", "active": True,
            "strict": False, "stop_processing": stop,
            "triggers": [{"type": k, "value": v, "order": i + 1, "active": True, "prohibited": False, "stop_processing": False}
                         for i, (k, v) in enumerate(triggers)],
            "actions": [{"type": action[0], "value": action[1], "order": 1, "active": True, "stop_processing": False}]}


def numbered(rules):
    for order, r in enumerate(rules, 1):
        r["order"] = order
    return rules


def rule_payloads(group_id):
    """Firefly rules: tag rules first, then category rules that stop further processing (first match wins)."""
    out = [make_rule("Tag: " + t, group_id, map(parse, pats), ("add_tag", t), False) for t, pats in TAGS]
    out += [make_rule("Kategoria: " + c, group_id, map(parse, pats), ("set_category", c), True) for c, pats in CATEGORIES]
    return numbered(out)


def load_local(path=None):
    """Read the local pattern file. Missing file -> {}. A malformed file stops the script."""
    path = path or LOCAL_FILE
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as err:
        sys.exit(f"{path}: {err}")
    shape = '{"partnerka": [text, ...], "przychody": {category: [text, ...]}}'
    if not isinstance(data, dict):
        sys.exit(f"{path}: expected {shape}")
    partner, income = data.get("partnerka", []), data.get("przychody", {})

    def texts(items):  # a pattern needs text after its prefix: an empty one would match everything
        return isinstance(items, list) and all(
            isinstance(p, str) and p.removeprefix("d:").removeprefix("nr:").strip() for p in items)

    if not (texts(partner) and isinstance(income, dict) and all(v and texts(v) for v in income.values())):
        sys.exit(f"{path}: expected {shape}")
    return {"partnerka": partner, "przychody": income}


def partner_triggers(patterns):
    """Triggers for the partner rule: the other side of the transfer, by name, account number or description.

    Never by amount: the sum she pays changes, and her share is counted elsewhere.
    """
    out = []
    for pattern in patterns:
        if pattern.startswith("d:"):
            out.append(("description_contains", pattern[2:]))
        elif pattern.startswith("nr:"):
            number = pattern[3:].replace(" ", "")
            out += [("source_account_nr_contains", number), ("destination_account_nr_contains", number)]
        else:
            out += [("source_account_contains", pattern), ("destination_account_contains", pattern)]
    return out


PARTNER_FIELD = {"description_contains": "description", "source_account_contains": "source_name",
                 "destination_account_contains": "destination_name", "source_account_nr_contains": "source_iban",
                 "destination_account_nr_contains": "destination_iban"}


def is_partner(patterns, split):
    """Local twin of the partner rule for one transaction split (deposits and withdrawals only)."""
    if split.get("type") not in ("deposit", "withdrawal"):
        return False
    for kind, value in partner_triggers(patterns):
        text = split.get(PARTNER_FIELD[kind]) or ""
        if kind.endswith("_nr_contains"):
            text = text.replace(" ", "")
        if fold(value) in fold(text):
            return True
    return False


def local_rule_payloads(group_id, local):
    """Rules built from the local file: partner settlements, income categories by payer."""
    out = []
    if local.get("partnerka"):
        out.append(make_rule("Partnerka: rozliczenia", group_id, partner_triggers(local["partnerka"]),
                             ("set_category", PARTNER_CATEGORY), False))
    for category, pats in local.get("przychody", {}).items():
        out.append(make_rule("Przychód: " + category, group_id, [("source_account_contains", p) for p in pats],
                             ("set_category", category), False))
    return numbered(out)


def coverage(rows):
    """rows: (amount, category). Share of value that has a category, in percent."""
    total = sum(a for a, _ in rows)
    return 100.0 * sum(a for a, c in rows if c) / total if total else 100.0


class Firefly:
    def __init__(self, token):
        self.token = token

    def call(self, method, path, body=None, allow_timeout=False, **query):
        url = API + path + ("?" + urllib.parse.urlencode(query) if query else "")
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": "Bearer " + self.token, "Accept": "application/json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                text = resp.read()
                return json.loads(text) if text else None
        except urllib.error.HTTPError as err:
            if err.code == 504 and allow_timeout:
                return False
            sys.exit(f"{method} {path}: HTTP {err.code} {err.read().decode()[:300]}")
        except OSError as err:  # URLError, refused connection, timeout
            sys.exit(f"{method} {path}: Firefly III nie odpowiada ({API}): {err}")

    def pages(self, path, **query):
        page = 1
        while True:
            data = self.call("GET", path, page=page, limit=200, **query)
            yield from data["data"]
            if page >= data["meta"]["pagination"]["total_pages"]:
                return
            page += 1


def withdrawals(ff, start, end):
    for group in ff.pages("/transactions", type="withdrawal", start=start, end=end):
        for split in group["attributes"]["transactions"]:
            if split["currency_code"] == "PLN":
                yield split


def replace_rules(ff, title, payloads):
    """Replace all rules of the rule group `title` (created when missing). Returns the new rule ids."""
    group = next((g["id"] for g in ff.pages("/rule-groups") if g["attributes"]["title"] == title), None)
    if group is None:
        group = ff.call("POST", "/rule-groups", {"title": title, "active": True})["data"]["id"]
    for old in list(ff.pages(f"/rule-groups/{group}/rules")):
        ff.call("DELETE", f"/rules/{old['id']}")
    return [ff.call("POST", "/rules", payload)["data"]["id"] for payload in payloads(group)]


def ensure_categories(ff, names):
    have = {c["attributes"]["name"] for c in ff.pages("/categories")}
    for name in names:
        if name not in have:
            ff.call("POST", "/categories", {"name": name})


def sync_local(ff, local):
    """Sync the rules from the local file; returns their ids ([] and no change without the file)."""
    if not (local.get("partnerka") or local.get("przychody")):
        return []
    ensure_categories(ff, [PARTNER_CATEGORY] + list(local.get("przychody", {})))
    return replace_rules(ff, LOCAL_GROUP, lambda group: local_rule_payloads(group, local))


def sync(ff, local=None):
    """Sync categories, tags and rules. Returns rule ids for fire(): local rules first, so they win."""
    ensure_categories(ff, [c for c, _ in CATEGORIES] + MANUAL_CATEGORIES)
    have = {t["attributes"]["tag"] for t in ff.pages("/tags")}
    for tag in [t for t, _ in TAGS] + MANUAL_TAGS:
        if tag not in have:
            ff.call("POST", "/tags", {"tag": tag})
    return sync_local(ff, local or {}) + replace_rules(ff, GROUP, rule_payloads)


def halves(start, end):
    """Split an inclusive date range into two inclusive halves."""
    mid = start + (end - start) // 2
    return (start, mid), (mid + datetime.timedelta(days=1), end)


def fire(ff, rules, start, end):
    """Fire the rules on the history one by one, in reverse order.

    Firing ignores stop_processing (the last matching rule wins), so the reverse order makes the first
    rule in the table win, as at import. Firing the whole group at once is slow and times out (HTTP 504);
    a single rule usually takes 10-70 s. A range that still times out is split in half.
    """
    for rule in reversed(rules):
        todo = [(start, end)]
        while todo:
            a, b = todo.pop()
            ok = ff.call("POST", f"/rules/{rule}/trigger", allow_timeout=True, start=a.isoformat(), end=b.isoformat())
            if ok is False:
                if a == b:
                    sys.exit(f"rule {rule} timed out on a single day: {a}")
                todo.extend(halves(a, b))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="sync categories, tags and rules, then fire them on the history")
    ap.add_argument("--top", type=int, default=15, help="how many uncategorised payees to list")
    ap.add_argument("--local-only", action="store_true",
                    help="with --apply: sync and fire only the rules from the local pattern file")
    args = ap.parse_args()
    if not os.environ.get("FIREFLY_TOKEN"):
        sys.exit("Brak tokenu: ustaw zmienną FIREFLY_TOKEN (osobisty token dostępu z Firefly III).")
    ff = Firefly(os.environ["FIREFLY_TOKEN"])
    today = datetime.date.today()
    start, end = (today - datetime.timedelta(days=365)).isoformat(), today.isoformat()
    local = load_local()
    if not local:
        print(f"No local pattern file ({LOCAL_FILE}): rule group '{LOCAL_GROUP}' is left untouched.")
    if args.local_only:
        if not args.apply or not local:
            sys.exit("--local-only needs --apply and the local pattern file.")
        ids = sync_local(ff, local)
        fire(ff, ids, datetime.date(2017, 1, 1), today)
        print(f"Local rules synced and fired: {len(ids)}")
        return
    if args.apply:
        fire(ff, sync(ff, local), datetime.date(2017, 1, 1), today)
        rows = [(float(s["amount"]), s.get("category_name"), s["destination_name"]) for s in withdrawals(ff, start, end)]
        label = "in Firefly III"
    else:
        rows = [(float(s["amount"]), s.get("category_name") or categorize(s["destination_name"], s["description"])[0],
                 s["destination_name"]) for s in withdrawals(ff, start, end)]
        label = "after --apply (estimate)"
    print(f"Withdrawals {start}..{end}: {len(rows)}, categorised by value {label}: "
          f"{coverage([(a, c) for a, c, _ in rows]):.1f}%")
    clash = {s["destination_name"]: c for s in withdrawals(ff, start, end)
             if len(c := candidates(s["destination_name"], s["description"])) > 1}
    for dst, cats in sorted(clash.items()):
        print(f"  CONFLICT {dst}: {', '.join(cats)}")
    rest = {}
    for amount, cat, dst in rows:
        if not cat:
            rest[dst] = rest.get(dst, 0) + amount
    for dst, amount in sorted(rest.items(), key=lambda x: -x[1])[:args.top]:
        print(f"  {amount:10.2f}  {dst}")


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path[:0] = [str(repo / d) for d in (".ai/platform/engine/claude-code/kod", "scripts/agent")]
        import zdalnie
        zdalnie.tylko_ct103("kategorie.py")
    main()
