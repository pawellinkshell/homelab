#!/usr/bin/env python3
"""Unit tests for kredyty.py (HOM-540): python3 .ai/modules/firefly/kod/test_kredyty.py"""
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


def group(id_, date, bill_id=None, url="", amount="1.00", type_="withdrawal", source="Erste"):
    return {"id": str(id_), "attributes": {"transactions": [
        {"transaction_journal_id": str(id_ * 10), "date": date + "T00:00:00+01:00", "amount": amount,
         "bill_id": bill_id, "external_url": url, "description": "x", "tags": [], "type": type_,
         "source_name": source}]}}


def paid(gid, date, amount):
    return {"transaction_group_id": str(gid), "date": date + "T12:00:00+01:00", "amount": str(amount)}


class Pure(unittest.TestCase):
    def test_name_split_and_logo(self):
        self.assertEqual(k.split_name("Ikano – raty testowe (umowa 10345678)"), ("Ikano", "raty testowe", "umowa 10345678"))
        self.assertEqual(k.split_name("PKO BP – kredyt hipoteczny"), ("PKO BP", "kredyt hipoteczny", ""))
        self.assertEqual(k.bank_id("Alior – raty telefon (BLP1134567890)"), "alior")
        self.assertEqual(k.bank_id("PKO BP – kredyt hipoteczny"), "pko")
        self.assertEqual(k.bank_id("Credit Agricole – raty"), "bank")

    def test_instalments_from_debt(self):
        # Made-up values: the last instalment a few grosze smaller.
        self.assertEqual(k.instalments(700.50, 100.10), 7)
        self.assertEqual(k.instalments(1199.99, 100.00), 12)
        self.assertEqual(k.instalments(9199.98, 200.00), 46)
        self.assertEqual(k.instalments(10.0, 0), None)

    def test_end_month(self):
        r = k.summarize(acc(2293, "Ikano – raty testowe (umowa 10345678)", 700.5), bill(1, 100.10, 99.90),
                        "2026-11-01", None, {}, LINK)
        self.assertEqual((r["raty"], r["koniec"], r["rata"], r["rata_od"]), (7, "06.2027", 100.10, 99.90))
        r = k.summarize(acc(2290, "Alior – raty telefon (BLP1134567890)", 9199.98),
                        bill(3, 200.00, 199.98, date="2026-08-03", end="2030-09-06"), "2026-11-03", None, {}, LINK)
        self.assertEqual((r["raty"], r["koniec"]), (46, "09.2030"))

    def test_mortgage_has_no_count(self):
        r = k.summarize(acc(2317, "PKO BP – kredyt hipoteczny", 123000.36, kind="mortgage"),
                        bill(15, 1600, 1400, date="2022-12-15", end=None), "2026-11-15", None, {}, LINK)
        self.assertEqual((r["raty"], r["koniec"], r["rata"], r["zostalo"]), (None, None, 1600.0, 123000.36))

    def test_balance_fallback(self):
        r = k.summarize(acc(5, "Ikano – raty (1)", 100.0, field=None), None, None, None, {}, LINK)
        self.assertEqual(r["zostalo"], 100.0)
        self.assertEqual(r["link"], f"{LINK}/accounts/show/5")

    def test_contract_from_opening_and_map(self):
        opening = {"id": "77", "url": "http://192.168.51.12:8000/documents/31/details"}
        r = k.summarize(acc(2290, "Alior – raty telefon (BLP1134567890)", 1.0), None, None, opening,
                        {"77": [{"id": 136, "tytul": "Harmonogram"}]}, LINK)
        self.assertEqual(r["link"], f"{LINK}/transactions/show/77")
        self.assertEqual([x["id"] for x in r["umowa"]], [31, 136])
        r = k.summarize(acc(2290, "Alior – raty telefon (X)", 1.0), None, None, {"id": "78", "url": ""}, {}, LINK)
        self.assertEqual((r["umowa"], r["link"]), ([], f"{LINK}/transactions/show/78"))


class Collect(unittest.TestCase):
    def fake(self, calls):
        data = {
            "accounts": {"data": [acc(2293, "Ikano – raty testowe (umowa 10345678)", 700.5),
                                  acc(2305, "Santander Consumer – raty inne (1)", 0.0, active=False),
                                  acc(2308, "Alior – raty (2)", 0.02, active=False),
                                  acc(2317, "PKO BP – kredyt hipoteczny", 123000.36, kind="mortgage")],
                         "meta": {"pagination": {"total_pages": 1}}},
            "accounts/2293/transactions": {"data": [group(9, "2026-11-01", 1), group(8, "2026-10-01", 1),
                                                    group(5, "2025-10-05", type_="opening balance")]},
            "accounts/2317/transactions": {"data": [group(19, "2026-11-15", 15, source="PKO BP – konto")]},
            "bills/1": {"data": dict(bill(1, 100.10, 99.90), attributes=dict(
                bill(1, 100.10, 99.90)["attributes"], paid_dates=[paid(8, "2026-10-01", 100.10), paid(9, "2026-11-01", 100.10)]))},
            "bills/15": {"data": bill(15, 1600, 1400, date="2022-12-15", end=None)},
        }

        def opener(req, timeout=None):
            calls.append(req.get_method())
            path = urllib.parse.urlsplit(req.full_url)
            rel = path.path.split("/api/v1/", 1)[1]
            q = urllib.parse.parse_qs(path.query)
            key = rel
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
        rows = k.collect("t", docs_map={}, opener=self.fake(calls), today=TODAY)
        self.assertEqual([r["id"] for r in rows], ["2293", "2317"])
        # HOM-1022: the 01.12 instalment turns overdue after the grace days, by the date passed in
        for day, status in ((4, "nastepna"), (5, "zalegla")):
            later = k.collect("t", docs_map={}, opener=self.fake([]), today=TODAY.replace(month=12, day=day))
            self.assertEqual(later[0]["harmonogram"][2]["status"], status)
        self.assertEqual(rows[0]["raty"], 7)
        self.assertEqual(rows[0]["link"], "http://192.168.51.12:8100/transactions/show/5")
        self.assertEqual(rows[1]["link"], "http://192.168.51.12:8100/accounts/show/2317")
        self.assertEqual(set(calls), {"GET"})
        # HOM-565: the opening balance is the transaction of that type, not the newest instalment
        self.assertEqual(rows[0]["otwarcie"], "5")
        h = rows[0]["harmonogram"]
        self.assertEqual(len(h), 2 + 7)
        self.assertEqual([x["status"] for x in h[:3]], ["oplacona", "oplacona", "nastepna"])
        self.assertEqual(h[1]["tx"], ["http://192.168.51.12:8100/transactions/show/9"])
        self.assertEqual(rows[0]["z_konta"], "Erste")
        self.assertIsNone(rows[0]["wyciag"])   # no Paperless token: no statement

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


TODAY = __import__("datetime").date(2026, 11, 24)


class Schedule(unittest.TestCase):   # HOM-565
    def test_instalment_loan_paid_then_left(self):
        b = bill(1, 100.10, 99.90)
        h = k.schedule(b, [paid(9, "2026-11-01", 100.10), paid(8, "2026-10-01", 100.10)], 700.5, 100.10, TODAY, link_base=LINK)
        self.assertEqual([x["nr"] for x in h], list(range(1, 10)))
        self.assertEqual((h[0]["termin"], h[0]["tx"]), ("2026-10-01", [f"{LINK}/transactions/show/8"]))
        self.assertEqual((h[2]["termin"], h[2]["status"], h[2]["kwota"]), ("2026-12-01", "nastepna", 100.10))
        self.assertEqual((h[-1]["termin"], h[-1]["kwota"], h[-1]["status"]), ("2027-06-01", 99.90, "planowana"))

    def test_overdue_after_grace(self):
        h = k.schedule(bill(1, 100), [paid(1, "2026-09-01", 100)], 300.0, 100.0, TODAY, link_base=LINK)
        self.assertEqual([x["status"] for x in h], ["oplacona", "zalegla", "zalegla", "nastepna"])
        h = k.schedule(bill(1, 100), [paid(1, "2026-10-01", 100)], 200.0, 100.0,
                       __import__("datetime").date(2026, 11, 3), link_base=LINK)
        self.assertEqual(h[1]["status"], "nastepna")   # 01.11 + 3 days of import lag

    def test_no_payment_yet_starts_at_bill_date(self):
        h = k.schedule(bill(3, 200.0, date="2026-12-03", end="2030-09-06"), [], 400.0, 200.0, TODAY, link_base=LINK)
        self.assertEqual([x["termin"] for x in h], ["2026-12-03", "2027-01-03"])

    def test_mortgage_sums_capital_and_interest_and_uses_notice(self):
        b = bill(15, 1600, 1400, date="2022-12-15", end=None)
        p = [paid(7638, "2026-10-15", 500.00), paid(7639, "2026-10-15", 1000.00), paid(9421, "2026-11-16", 400.00),
             paid(9422, "2026-11-16", 1100.00)]
        plan = k.parse_plan(NOTICE)
        self.assertEqual(plan[0], {"termin": "2026-10-15", "kwota": 1500.00, "kapital": 500.00, "odsetki": 1000.00, "po": 123000.36})
        h = k.schedule(b, p, 122600.36, 1600.0, TODAY, plan=plan, link_base=LINK)
        self.assertEqual((h[0]["kwota"], len(h[0]["tx"])), (1500.00, 2))
        self.assertEqual([x["termin"] for x in h[2:]], ["2026-12-15", "2027-01-15"])
        self.assertEqual((h[2]["kapital"], h[2]["status"]), (510.00, "nastepna"))
        h = k.schedule(b, p, 122600.36, 1600.0, TODAY, link_base=LINK)   # no notice: 12 at the last amount
        self.assertEqual((len(h), h[-1]["kwota"], h[-1]["termin"]), (14, 1500.00, "2027-11-15"))


NOTICE = """Dzień spłaty Kapitał Odsetki Rata
2026/10/06 0,00 0,00 0,00 123 500,36 35,15 PLN
2026/10/15 500,00 1 000,00 1 500,00 123 000,36 0,00
2026/11/15 400,00 1 100,00 1 500,00 122 600,36 0,00
2026/12/06 0,00 0,00 0,00 122 600,36 34,89 PLN
2026/12/15 510,00 990,00 1 500,00 122 090,36 0,00
2027/01/15 450,00 1 050,00 1 500,00 121 640,36 0,00
"""


class Statement(unittest.TestCase):   # HOM-565
    def test_terms(self):
        self.assertEqual(k.search_terms({"numer": "BLP1134567890"}, {"attributes": {}}), ["BLP1134567890"])
        self.assertEqual(k.search_terms({"numer": "umowa 10345678"}, {"attributes": {}}), ["10345678"])
        self.assertEqual(k.search_terms({"numer": ""}, {"attributes": {"account_number": "11222233334444555566667777"}}),
                         ["5555 6666 7777"])
        self.assertEqual(k.search_terms({"numer": ""}, {"attributes": {}}), [])

    def test_pick_newest_non_contract(self):
        docs = [{"id": 1, "title": "2026-06-14_PKO_Dom_Wniosko-polisa", "created": "2026-08-01"},
                {"id": 2, "title": "2026-07-16_PKO_rata_DOK_13345678", "created": "2026-07-16"},
                {"id": 3, "title": "2026-04-23_Alior_Dokumenty kredytowe X", "created": "2026-09-01"},
                {"id": 4, "title": "poczta-ikano-1", "created": "2026-10-02"}]
        self.assertEqual(k.pick_statement(docs, {4})["id"], 2)
        self.assertIsNone(k.pick_statement(docs[:1], set()))

    def test_find_reads_label_and_bank_balance(self):
        content = ("Subject: Zestawienie operacji za 01.09 - 30.09.2026\n\nHTML content: kredytu nr 14345678 , aktualne "
                   "na dzień 30/09/2026 r. ... Całkowita kwota pozostała do spłaty kredytu, na ostatni dzień "
                   "poprzedniego miesiąca wynosi 1234,56 zł Pamiętaj")
        seen = []

        def opener(req, timeout=None):
            seen.append((req.get_method(), urllib.parse.parse_qs(urllib.parse.urlsplit(req.full_url).query)))
            body = json.dumps({"results": [{"id": 624, "title": "poczta-ikano-x", "created": "2026-10-02",
                                            "content": content}]}).encode()

            class R:
                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def read(self):
                    return body
            return R()
        w = k.find_statement({"numer": "umowa 14345678", "umowa": []}, {"attributes": {}}, "p", opener)
        self.assertEqual((w["id"], w["data"], w["saldo"], w["saldo_na"]), (624, "2026-10-02", 1234.56, "2026-09-30"))
        self.assertEqual(w["tytul"], "Zestawienie operacji za 01.09 - 30.09.2026")
        self.assertEqual(seen[0][0], "GET")
        self.assertEqual(seen[0][1]["title_content"], ["14345678"])


class Contracts(unittest.TestCase):   # HOM-557
    def test_links_numbered_loan_without_contract(self):
        rows = [{"numer": "umowa 10345678", "umowa": [], "otwarcie": "5"},
                {"numer": "umowa 15345678", "umowa": [{"id": 1}], "otwarcie": "6"},   # has one
                {"numer": "2", "umowa": [], "otwarcie": "7"},                          # no number
                {"numer": "umowa 16345678", "umowa": [], "otwarcie": None}]            # no opening
        docs = [{"id": 40, "title": "Umowa kredytu testowego", "user_can_change": True, "custom_fields": []},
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
        self.assertEqual([c[2] for c in calls if c[1].endswith("/documents/")], ["10345678"])
        self.assertFalse([c for c in calls if c[0] == "POST"])
        calls.clear()
        k.link_contracts("f", "p", rows=rows, opener=opener)
        posts = [c[3] for c in calls if c[0] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["documents"], [40, 41])
        self.assertEqual(posts[0]["method"], "modify_custom_fields")
        self.assertEqual(list(posts[0]["parameters"]["add_custom_fields"]), ["5"])
        calls.clear()
        docs.append({"id": 45, "title": "Umowa 10345678", "user_can_change": True})
        plan = k.link_contracts("f", "p", dry=True, rows=rows, opener=opener)
        self.assertIn("paperless [45]", plan[0])   # number in the title wins over a text hit


if __name__ == "__main__":
    unittest.main()
