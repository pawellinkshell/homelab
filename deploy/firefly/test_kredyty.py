#!/usr/bin/env python3
"""Unit tests for kredyty.py (HOM-540): python3 deploy/firefly/test_kredyty.py"""
import json
import os
import sys
import tempfile
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kredyty as k  # noqa: E402

LINK = "http://192.168.51.12:8100"


def acc(id_, name, debt, active=True, kind="loan", field="current_debt"):
    a = {"name": name, "active": active, "liability_type": kind, "current_balance": f"{-debt:.2f}"}
    if field:
        a[field] = f"{debt:.2f}"
    return {"id": str(id_), "attributes": a}


def bill(id_, amax, amin=None, date="2025-11-01", end="2027-06-10"):
    return {"id": str(id_), "attributes": {"amount_max": str(amax), "amount_min": str(amin or amax),
                                           "date": date, "end_date": end}}


def group(id_, date, bill_id=None, url="", amount="1.00"):
    return {"id": str(id_), "attributes": {"transactions": [
        {"transaction_journal_id": str(id_ * 10), "date": date + "T00:00:00+01:00", "amount": amount,
         "bill_id": bill_id, "external_url": url, "description": "x", "tags": []}]}}


class Pure(unittest.TestCase):
    def test_name_split_and_logo(self):
        self.assertEqual(k.split_name("Ikano – raty IKEA (umowa 51753416)"), ("Ikano", "raty IKEA", "umowa 51753416"))
        self.assertEqual(k.split_name("PKO BP – kredyt hipoteczny"), ("PKO BP", "kredyt hipoteczny", ""))
        self.assertEqual(k.bank_id("Alior – raty iPhone (BLP0079181919)"), "alior")
        self.assertEqual(k.bank_id("PKO BP – kredyt hipoteczny"), "pko")
        self.assertEqual(k.bank_id("Credit Agricole – raty"), "bank")

    def test_instalments_from_debt(self):
        # Values from Firefly 11.2026 (docs/finanse-zobowiazania.md): last instalment a few grosze smaller.
        self.assertEqual(k.instalments(859.00, 122.73), 7)
        self.assertEqual(k.instalments(5757.54, 479.80), 12)
        self.assertEqual(k.instalments(5883.28, 127.90), 46)
        self.assertEqual(k.instalments(10.0, 0), None)

    def test_end_month(self):
        r = k.summarize(acc(2293, "Ikano – raty IKEA (umowa 51753416)", 859.0), bill(1, 122.73, 122.62),
                        "2026-11-01", None, {}, LINK)
        self.assertEqual((r["raty"], r["koniec"], r["rata"], r["rata_od"]), (7, "06.2027", 122.73, 122.62))
        r = k.summarize(acc(2290, "Alior – raty iPhone (BLP0079181919)", 5883.28),
                        bill(3, 127.90, 127.78, date="2026-08-03", end="2030-09-06"), "2026-11-03", None, {}, LINK)
        self.assertEqual((r["raty"], r["koniec"]), (46, "09.2030"))

    def test_mortgage_has_no_count(self):
        r = k.summarize(acc(2317, "PKO BP – kredyt hipoteczny", 486866.36, kind="mortgage"),
                        bill(15, 3600, 3400, date="2022-12-15", end=None), "2026-11-15", None, {}, LINK)
        self.assertEqual((r["raty"], r["koniec"], r["rata"], r["zostalo"]), (None, None, 3600.0, 486866.36))

    def test_balance_fallback(self):
        r = k.summarize(acc(5, "Ikano – raty (1)", 100.0, field=None), None, None, None, {}, LINK)
        self.assertEqual(r["zostalo"], 100.0)
        self.assertEqual(r["link"], f"{LINK}/accounts/show/5")

    def test_contract_from_opening_and_map(self):
        opening = {"id": "77", "url": "http://192.168.51.12:8000/documents/31/details"}
        r = k.summarize(acc(2290, "Alior – raty iPhone (BLP0079181919)", 1.0), None, None, opening,
                        {"77": [{"id": 136, "tytul": "Harmonogram"}]}, LINK)
        self.assertEqual(r["link"], f"{LINK}/transactions/show/77")
        self.assertEqual([x["id"] for x in r["umowa"]], [31, 136])
        r = k.summarize(acc(2290, "Alior – raty iPhone (X)", 1.0), None, None, {"id": "78", "url": ""}, {}, LINK)
        self.assertEqual((r["umowa"], r["link"]), ([], f"{LINK}/transactions/show/78"))


class Collect(unittest.TestCase):
    def fake(self, calls):
        data = {
            "accounts": {"data": [acc(2293, "Ikano – raty IKEA (umowa 51753416)", 859.0),
                                  acc(2305, "Santander Consumer – raty okulary (1)", 0.0, active=False),
                                  acc(2308, "Alior – raty (2)", 0.02, active=False),
                                  acc(2317, "PKO BP – kredyt hipoteczny", 486866.36, kind="mortgage")],
                         "meta": {"pagination": {"total_pages": 1}}},
            "accounts/2293/transactions?type=withdrawal": {"data": [group(9, "2026-11-01", 1), group(8, "2026-10-01", 1)]},
            "accounts/2293/transactions?type=opening_balance": {"data": [group(5, "2025-10-05")]},
            "accounts/2317/transactions?type=withdrawal": {"data": [group(19, "2026-11-15", 15)]},
            "accounts/2317/transactions?type=opening_balance": {"data": []},
            "bills/1": {"data": bill(1, 122.73, 122.62)},
            "bills/15": {"data": bill(15, 3600, 3400, date="2022-12-15", end=None)},
        }

        def opener(req, timeout=None):
            calls.append(req.get_method())
            path = urllib.parse.urlsplit(req.full_url)
            rel = path.path.split("/api/v1/", 1)[1]
            q = urllib.parse.parse_qs(path.query)
            key = rel + (f"?type={q['type'][0]}" if "type" in q and rel != "accounts" else "")
            body = json.dumps(data[key]).encode()

            class R:
                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def read(self):
                    return body
            return R()
        return opener

    def test_collect_active_only_read_only(self):
        calls = []
        rows = k.collect("t", docs_map={}, opener=self.fake(calls))
        self.assertEqual([r["id"] for r in rows], ["2293", "2317"])
        self.assertEqual(rows[0]["raty"], 7)
        self.assertEqual(rows[0]["link"], "http://192.168.51.12:8100/transactions/show/5")
        self.assertEqual(rows[1]["link"], "http://192.168.51.12:8100/accounts/show/2317")
        self.assertEqual(set(calls), {"GET"})

    def test_write_keeps_rows_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            k.STATE_FILE = os.path.join(tmp, "kredyty.json")
            k.write("t", opener=self.fake([]))
            with open(k.STATE_FILE) as f:
                ok = json.load(f)
            self.assertEqual(len(ok["kredyty"]), 2)

            def broken(req, timeout=None):
                raise OSError("down")
            bad = k.write("t", opener=broken)
            self.assertEqual(len(bad["kredyty"]), 2)
            self.assertIn("down", bad["blad"])


class Contracts(unittest.TestCase):   # HOM-557
    def test_links_numbered_loan_without_contract(self):
        rows = [{"numer": "umowa 51753416", "umowa": [], "otwarcie": "5"},
                {"numer": "umowa 99999999", "umowa": [{"id": 1}], "otwarcie": "6"},   # has one
                {"numer": "2", "umowa": [], "otwarcie": "7"},                          # no number
                {"numer": "umowa 12345678", "umowa": [], "otwarcie": None}]            # no opening
        docs = [{"id": 40, "title": "Umowa kredytu IKEA", "user_can_change": True, "custom_fields": []},
                {"id": 41, "title": "Harmonogram spłaty kredytu", "user_can_change": True},
                {"id": 42, "title": "Wyciąg 10.2026", "user_can_change": True},
                {"id": 43, "title": "Umowa kredytu (stara)", "user_can_change": True,
                 "custom_fields": [{"field": 5, "value": "http://x/transactions/show/1"}]},
                {"id": 44, "title": "Umowa", "user_can_change": False}]
        calls = []

        def opener(req, timeout=None):
            url = urllib.parse.urlsplit(req.full_url)
            q = urllib.parse.parse_qs(url.query)
            calls.append((req.get_method(), url.path, q.get("title_content", [""])[0],
                          json.loads(req.data) if req.data else None))
            if url.path.endswith("/custom_fields/"):
                body = {"results": [{"id": 5}]}
            elif url.path.endswith("/tags/"):
                body = {"results": []}
            elif url.path.endswith("/bulk_edit/"):
                body = None
            else:
                body = {"results": docs}

            class R:
                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def read(self):
                    return json.dumps(body).encode() if body is not None else b""
            return R()

        plan = k.link_contracts("f", "p", dry=True, rows=rows, opener=opener)
        self.assertEqual(len(plan), 1)
        self.assertIn("paperless [40, 41]", plan[0])
        self.assertIn("/transactions/show/5", plan[0])
        self.assertEqual([c[2] for c in calls if c[1].endswith("/documents/")], ["51753416"])
        self.assertFalse([c for c in calls if c[0] == "POST"])
        calls.clear()
        k.link_contracts("f", "p", rows=rows, opener=opener)
        posts = [c[3] for c in calls if c[0] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["documents"], [40, 41])
        self.assertEqual(posts[0]["method"], "modify_custom_fields")
        self.assertEqual(list(posts[0]["parameters"]["add_custom_fields"]), ["5"])
        calls.clear()
        docs.append({"id": 45, "title": "Umowa 51753416", "user_can_change": True})
        plan = k.link_contracts("f", "p", dry=True, rows=rows, opener=opener)
        self.assertIn("paperless [45]", plan[0])   # number in the title wins over a text hit


if __name__ == "__main__":
    unittest.main()
