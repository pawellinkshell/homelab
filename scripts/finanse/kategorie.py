#!/usr/bin/env python3
"""Categories, tags and rules for Firefly III (HOM-146).

The table below is the single source of truth. The script turns it into Firefly III rules
(rule group "Kategorie i tagi"), so new transactions are categorised at import time, and fires
the rules over the existing history. Everything stays local: no transaction data leaves home.

  python3 scripts/finanse/kategorie.py            # report only: coverage of the last 12 months
  python3 scripts/finanse/kategorie.py --apply    # sync categories, tags and rules, fire them

Token: env FIREFLY_TOKEN. Pattern syntax (case-insensitive):
  "text"    destination account name contains text
  "^text"   destination account name starts with text
  "=text"   destination account name is exactly text
  "d:text"  description contains text
Letters outside ASCII (ą, ł, ż...) are matched case-sensitively, as Firefly III does: add both spellings.
A payee should match one category only. The first matching rule wins, both at import and when --apply
fires the rules over the history; the report lists payees that match more than one category.
Tag rows are independent of categories.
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
MANUAL_CATEGORIES = ["Przelewy do bliskich", "Darowizny", "Finanse"]

TAGS = [
    ("mieszkanie Wrocław", ["Wspólnota Mieszkaniowa Port Popowic", "ZEC Service", "Gmina Wrocław", "Prezydent Wrocławia",
                            "d:23223519", "d:Białowieska"]),
    ("nieruchomość Kożuchów", ["USKOM", "Burmistrz Kożuchowa", "1.Maja 43a", "d:Kożuch"]),
]
# Tags without rules, assigned by hand.
MANUAL_TAGS = ["wspólne z partnerką"]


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


def rule_payloads(group_id):
    """Firefly rules: tag rules first, then category rules that stop further processing (first match wins)."""
    def rule(title, pats, action, stop):
        triggers = [{"type": k, "value": v, "order": i + 1, "active": True, "prohibited": False, "stop_processing": False}
                    for i, (k, v) in enumerate(map(parse, pats))]
        return {"title": title, "rule_group_id": str(group_id), "trigger": "store-journal", "active": True,
                "strict": False, "stop_processing": stop, "triggers": triggers,
                "actions": [{"type": action[0], "value": action[1], "order": 1, "active": True, "stop_processing": False}]}
    out = [rule("Tag: " + t, pats, ("add_tag", t), False) for t, pats in TAGS]
    out += [rule("Kategoria: " + c, pats, ("set_category", c), True) for c, pats in CATEGORIES]
    for order, r in enumerate(out, 1):
        r["order"] = order
    return out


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


def sync(ff):
    have = {c["attributes"]["name"] for c in ff.pages("/categories")}
    for name in [c for c, _ in CATEGORIES] + MANUAL_CATEGORIES:
        if name not in have:
            ff.call("POST", "/categories", {"name": name})
    have = {t["attributes"]["tag"] for t in ff.pages("/tags")}
    for tag in [t for t, _ in TAGS] + MANUAL_TAGS:
        if tag not in have:
            ff.call("POST", "/tags", {"tag": tag})
    group = next((g["id"] for g in ff.pages("/rule-groups") if g["attributes"]["title"] == GROUP), None)
    if group is None:
        group = ff.call("POST", "/rule-groups", {"title": GROUP, "active": True})["data"]["id"]
    for old in list(ff.pages(f"/rule-groups/{group}/rules")):
        ff.call("DELETE", f"/rules/{old['id']}")
    return [ff.call("POST", "/rules", payload)["data"]["id"] for payload in rule_payloads(group)]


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
    args = ap.parse_args()
    ff = Firefly(os.environ["FIREFLY_TOKEN"])
    today = datetime.date.today()
    start, end = (today - datetime.timedelta(days=365)).isoformat(), today.isoformat()
    if args.apply:
        fire(ff, sync(ff), datetime.date(2017, 1, 1), today)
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
    main()
