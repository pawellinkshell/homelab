#!/usr/bin/env python3
"""Unit tests of the settlements and the statement (HOM-2099): python3 .ai/modules/firefly/kod/test_settlements.py"""
import html
import io
import json
import os
import re
import sqlite3
import sys
import unittest
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_paragony as t  # noqa: E402

p = t.p
sys.modules["paragony"] = p          # the patched module of the shared fixtures
import reconciliation as rc  # noqa: E402
import statement as st  # noqa: E402

JAN, MARTA = {"id": "pj", "name": "Jan"}, {"id": "pw", "name": "Martyna"}
ID = "A" * 21


class SpliitWithBalances(t.FakeSpliit):
    """Adds the expense list and the balances, counted as Spliit does; `broken` = {procedure: when it fails}."""

    def __init__(self):
        super().__init__()
        self.broken = {}
        self.balance_shift = 0

    @staticmethod
    def zapis(v, docs):
        return dict(t.FakeSpliit.zapis(v, docs), expenseDate=v["expenseDate"] + "T00:00:00.000Z")

    def expenses(self):
        names = {"pj": JAN, "pw": MARTA}
        rows = [dict(e, id=eid, paidBy=names[e["paidById"]],
                     paidFor=[{"participant": names[s["participantId"]], "shares": s["shares"]} for s in e["paidFor"]])
                for eid, e in self.wydatki.items()]
        return sorted(reversed(rows), key=lambda e: e["expenseDate"], reverse=True)

    def __call__(self, req, timeout=None):
        proc = urllib.parse.urlsplit(req.full_url).path.rsplit("/", 1)[1]
        when = self.broken.get(proc)
        if when == "before":
            raise urllib.error.URLError("refused")
        if proc == "groups.expenses.list":
            result = {"expenses": self.expenses(), "hasMore": False}
        elif proc == "groups.balances.list":
            owed = st.balances(self.expenses()).get("pj", 0) + self.balance_shift
            debtor, creditor = ("pw", "pj") if owed > 0 else ("pj", "pw")
            result = {"balances": {"pj": {"total": owed}, "pw": {"total": -owed}} if owed else {},
                      "reimbursements": [{"from": debtor, "to": creditor, "amount": abs(owed)}] if owed else []}
        else:
            answer = super().__call__(req, timeout)
            if when == "after":              # done in Spliit, the answer never came
                raise urllib.error.URLError("timed out")
            return answer
        return t.Odpowiedz(json.dumps({"result": {"data": {"json": result}}}).encode())


class Case(t.Baza):
    def setUp(self):
        super().setUp()
        self.spliit = SpliitWithBalances()
        self.purchase("z1", 20000, "Zakupy")         # half each, paid by Jan: Marta owes 100.00

    def purchase(self, eid, amount, title, payer="pj", day="2026-11-10", mode="EVENLY", shares=((JAN, 1), (MARTA, 1))):
        self.spliit.wydatki[eid] = {
            "amount": amount, "splitMode": mode, "title": title, "paidById": payer, "isReimbursement": False,
            "expenseDate": day + "T00:00:00.000Z", "notes": "tajna notatka https://lab.home/x", "documents": [],
            "paidFor": [{"participantId": who["id"], "shares": n} for who, n in shares]}

    def data(self, **changes):
        return dict({"id": ID, "day": "2026-11-20", "amount": 4000, "method": "cash", "payer": "partner"}, **changes)

    def ask(self, **changes):
        with self.assertRaises(p.SettlementQuestion) as c:
            p.settle(self.db, self.data(**changes), None, self.spliit)
        return c.exception.lines

    def settle(self, **changes):
        return p.settle(self.db, self.data(**changes), self.ask(**changes), self.spliit)

    def row(self, eid=ID):
        return self.db.execute("SELECT * FROM settlements WHERE expense_id = ?", (eid,)).fetchone()

    def listed(self):
        return {r["id"]: r for r in p.settlement_rows(self.db, self.spliit.expenses(), JAN, MARTA)}

    def request(self, path, body):
        """(status, answer) of a POST through the real handler."""
        old = p.urllib.request.urlopen
        raw = json.dumps(body).encode()
        h = p.Obsluga.__new__(p.Obsluga)
        h.path, h.rfile = p.PREFIX + path, io.BytesIO(raw)
        h.headers = {"X-Paragony": "1", "Content-Type": "application/json", "Content-Length": str(len(raw))}
        out = []
        h.json_ = lambda status, obj: out.append((status, obj))
        functions = {n: getattr(p, n) for n in ("settle", "take_over", "make_statement")}
        try:
            for n, f in functions.items():
                setattr(p, n, lambda *a, _f=f, **k: _f(*a, **dict(k, opener=self.spliit)))
            h.do_POST()
        finally:
            for n, f in functions.items():
                setattr(p, n, f)
            p.urllib.request.urlopen = old
        return out[0]


class Payment(Case):
    def test_a1_partial_cash_is_confirmed_written_and_sent(self):
        lines = self.ask()
        self.assertEqual(lines, ["Martyna płaci Jan: 40,00 zł, gotówka, 20.11.2026.",
                                 "Teraz Martyna ma do oddania 100,00 zł.",
                                 "Po tej wpłacie: Martyna ma do oddania 60,00 zł."])
        self.assertIsNone(self.row())                                # a question writes nothing anywhere
        self.assertEqual(list(self.spliit.wydatki), ["z1"])
        self.assertEqual(self.settle()["result"], "sent")
        e = self.spliit.wydatki[ID]
        self.assertEqual((e["amount"], e["paidById"], e["isReimbursement"], e["category"], e["title"]),
                         (4000, "pw", True, 1, "Zwrot: gotówka"))
        self.assertEqual(e["paidFor"], [{"participantId": "pj", "shares": 4000}])
        self.assertEqual((self.row()["state"], self.row()["method"]), ("sent", "cash"))
        self.assertEqual(p.pair_debt(self.spliit_balances(), JAN, MARTA), 6000)

    def spliit_balances(self):
        return p.trpc("groups.balances.list", {"groupId": "G"}, opener=self.spliit)

    def test_a1_whole_debt_by_transfer(self):
        self.assertEqual(self.ask(amount=10000, method="transfer")[2], "Po tej wpłacie: rozliczone.")
        self.settle(amount=10000, method="transfer")
        self.assertEqual(self.spliit.wydatki[ID]["title"], "Zwrot: przelew")

    def test_a1_owner_pays_his_debt(self):
        self.purchase("z2", 60000, "Meble", payer="pw")              # now Jan owes 200.00
        self.assertEqual(self.ask(payer="owner")[1:], ["Teraz Jan ma do oddania 200,00 zł.",
                                                       "Po tej wpłacie: Jan ma do oddania 160,00 zł."])
        self.settle(payer="owner")
        self.assertEqual(self.spliit.wydatki[ID]["paidById"], "pj")

    def test_a1_overpayment_and_wrong_direction_are_named(self):
        self.assertEqual(self.ask(amount=10001)[3], "Uwaga: wpłata jest większa niż dług.")
        self.assertEqual(self.ask(payer="owner")[3], "Uwaga: Jan nie ma nic do oddania.")
        self.assertEqual(len(self.ask(amount=10000)), 3)              # exactly the debt: no warning

    def test_a1_row_is_stored_before_the_create(self):
        seen = []

        def opener(req, timeout=None):
            if req.full_url.endswith("groups.expenses.create"):
                other = sqlite3.connect(os.path.join(p.STAN, "podzial.sqlite"))   # committed, not only pending
                seen.append(other.execute("SELECT expense_id, state FROM settlements").fetchall())
                other.close()
            return self.spliit(req, timeout)
        p.settle(self.db, self.data(), self.ask(), opener)
        self.assertEqual(seen, [[(ID, "new")]])

    def test_a1_balance_changed_after_the_question_asks_again(self):
        old = self.ask()
        self.purchase("z2", 1000, "Chleb")
        with self.assertRaises(p.SettlementQuestion) as c:
            p.settle(self.db, self.data(), old, self.spliit)
        self.assertIn("105,00 zł", c.exception.lines[1])
        self.assertIsNone(self.row())

    def test_a1_double_click_makes_one_settlement(self):
        confirmed = self.ask()
        p.settle(self.db, self.data(), confirmed, self.spliit)
        self.assertEqual(p.settle(self.db, self.data(), confirmed, self.spliit)["result"], "sent")
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.create"), 1)

    def test_a1_same_id_with_other_data_refused(self):
        self.settle()
        for changes in ({"amount": 5000}, {"method": "transfer"}, {"payer": "owner"}, {"day": "2026-11-19"}):
            with self.subTest(changes), self.assertRaisesRegex(p.Blad, "inne dane"):
                p.settle(self.db, self.data(**changes), None, self.spliit)

    def test_a1_lost_answer_then_retry_does_not_repeat(self):
        confirmed = self.ask()
        self.spliit.broken = {"groups.expenses.create": "after"}
        with self.assertRaises(p.Blad):
            p.settle(self.db, self.data(), confirmed, self.spliit)
        self.assertEqual(self.row()["state"], "new")
        self.assertIn("nie odpowiada", self.row()["error"])
        self.spliit.broken = {}
        self.assertEqual(p.settle(self.db, self.data(), None, self.spliit)["result"], "sent")   # nothing to ask: it is there
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.create"), 1)
        self.assertEqual((self.row()["state"], self.row()["error"]), ("sent", None))

    def test_a1_failed_create_then_retry_asks_with_the_present_balance(self):
        confirmed = self.ask()
        self.spliit.broken = {"groups.expenses.create": "before"}
        with self.assertRaises(p.Blad):
            p.settle(self.db, self.data(), confirmed, self.spliit)
        self.spliit.broken = {}
        self.purchase("z2", 1000, "Chleb")
        self.assertIn("105,00 zł", self.ask()[1])
        self.settle()
        self.assertEqual(self.row()["state"], "sent")

    def test_a2_not_confirmed_until_read_back(self):
        confirmed = self.ask()
        self.spliit.broken = {"groups.expenses.get": "before"}
        with self.assertRaises(p.Blad):
            p.settle(self.db, self.data(), confirmed, self.spliit)
        self.assertEqual(self.row()["state"], "new")
        self.spliit.broken = {}
        orig = self.spliit.zapis
        self.spliit.wydatki.pop(ID)
        self.spliit.zapis = lambda v, docs: dict(orig(v, docs), amount=v["amount"] * 100)
        with self.assertRaisesRegex(p.Blad, "inny zwrot"):
            self.settle()
        self.assertEqual(self.row()["state"], "new")

    def test_a1_old_tab_after_a_change_in_spliit_writes_nothing(self):
        confirmed = self.ask()
        p.settle(self.db, self.data(), confirmed, self.spliit)
        self.spliit.wydatki[ID]["amount"] = 5000
        with self.assertRaisesRegex(p.Blad, "inny zwrot"):
            p.settle(self.db, self.data(), confirmed, self.spliit)
        self.spliit.wydatki.pop(ID)
        with self.assertRaisesRegex(p.Blad, "usunięto"):
            p.settle(self.db, self.data(), confirmed, self.spliit)
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.create"), 1)

    def test_a1_group_in_another_currency_refused(self):
        self.spliit.waluta = "EUR"
        with self.assertRaisesRegex(p.Blad, "w PLN"):
            p.settle(self.db, self.data(), None, self.spliit)

    def test_a1_bad_data_refused(self):
        for changes in ({"id": "x"}, {"id": None}, {"day": "2026-11-21"}, {"day": "20.11.2026"}, {"day": None},
                        {"amount": 0}, {"amount": -5}, {"amount": 10.5}, {"amount": True}, {"amount": "40"},
                        {"amount": p.SETTLEMENT_MAX + 1}, {"method": "card"}, {"method": []}, {"payer": "x"}, {"payer": {}}):
            with self.subTest(changes), self.assertRaises(p.Blad) as c:
                p.settle(self.db, self.data(**changes), None, self.spliit)
            self.assertNotIsInstance(c.exception, p.SettlementQuestion)
        self.assertEqual(self.spliit.wywolania, [])

    def test_a1_highest_amount_is_still_asked_about(self):
        with self.assertRaises(p.SettlementQuestion):
            p.settle(self.db, self.data(amount=p.SETTLEMENT_MAX), None, self.spliit)


class Confirmation(Case):
    def test_a2_cash_is_its_own_confirmed_entry(self):
        self.settle()
        r = self.listed()[ID]
        self.assertEqual((r["kind"], r["status"], r["problem"]), ("gotówka", "potwierdzone w Spliit", False))

    def test_a2_entered_in_spliit_by_hand(self):
        self.purchase("reczny", 1000, "Oddaję", payer="pw", shares=((JAN, 1),))
        self.spliit.wydatki["reczny"]["isReimbursement"] = True
        r = self.listed()["reczny"]
        self.assertEqual((r["kind"], r["amount"], r["payer"], r["status"], r["problem"]),
                         ("zwrot", 1000, "partner", "wpisane w Spliit", False))

    def test_a2_changed_in_spliit_is_shown_and_taken_over(self):
        self.settle()
        self.spliit.wydatki[ID].update(amount=5000, splitMode="EVENLY", paidFor=[{"participantId": "pj", "shares": 1}])
        r = self.listed()[ID]
        self.assertTrue(r["problem"])
        self.assertIn("50,00 zł", r["status"])
        writes = self.spliit.wywolania.count("groups.expenses.create")
        p.take_over(self.db, ID, r["seen"], self.spliit)
        self.assertEqual((self.row()["amount_gr"], self.row()["state"]), (5000, "sent"))
        self.assertFalse(self.listed()[ID]["problem"])                # EVENLY to one person is the same settlement
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.create"), writes)
        self.assertNotIn("groups.expenses.update", self.spliit.wywolania)

    def test_a2_turned_into_a_purchase_cannot_be_taken_over(self):
        self.settle()
        self.spliit.wydatki[ID]["isReimbursement"] = False
        r = self.listed()[ID]
        self.assertTrue(r["problem"])
        with self.assertRaisesRegex(p.Blad, "Popraw"):
            p.take_over(self.db, ID, r["seen"], self.spliit)
        self.assertEqual(self.row()["state"], "sent")

    def test_a2_unfinished_and_different_in_spliit(self):
        confirmed = self.ask()
        self.spliit.broken = {"groups.expenses.create": "after"}
        with self.assertRaises(p.Blad):
            p.settle(self.db, self.data(), confirmed, self.spliit)
        self.assertEqual(self.listed()[ID]["status"], "niedokończone, a jest w Spliit")
        self.spliit.wydatki[ID].update(paidById="pj", paidBy=JAN, paidFor=[{"participantId": "pw", "shares": 4000}])
        r = self.listed()[ID]
        self.assertEqual((r["status"], r["problem"]), ("niedokończone, w Spliit Jan płaci 40,00 zł", True))

    def test_a2_deleted_in_spliit(self):
        self.settle()
        self.spliit.wydatki.pop(ID)
        r = self.listed()[ID]
        self.assertEqual((r["status"], r["problem"]), ("usunięte w Spliit", True))
        p.take_over(self.db, ID, r["seen"], self.spliit)
        r = self.listed()[ID]
        self.assertEqual((r["status"], r["problem"]), ("anulowane", False))
        with self.assertRaisesRegex(p.Blad, "anulowan"):              # an old tab must not send it again
            p.settle(self.db, self.data(), None, self.spliit)

    def test_a2_unfinished_is_cancelled_or_found(self):
        confirmed = self.ask()
        self.spliit.broken = {"groups.expenses.create": "before"}
        with self.assertRaises(p.Blad):
            p.settle(self.db, self.data(), confirmed, self.spliit)
        self.spliit.broken = {}
        r = self.listed()[ID]
        self.assertEqual((r["status"], r["problem"]), ("niedokończone, nie ma w Spliit", True))
        p.take_over(self.db, ID, r["seen"], self.spliit)
        self.assertEqual(self.row()["state"], "cancelled")
        p.trpc("groups.expenses.create", {"groupId": "G", "expenseId": ID, "expenseFormValues":
               p.settlement_form(self.row(), JAN, MARTA)}, mutacja=True, opener=self.spliit)   # the late create lands
        r = self.listed()[ID]
        self.assertEqual((r["status"], r["problem"]), ("anulowane, a jest w Spliit", True))
        p.take_over(self.db, ID, r["seen"], self.spliit)
        self.assertEqual(self.row()["state"], "sent")

    def test_a2_take_over_only_what_the_owner_saw(self):
        self.settle()
        self.spliit.wydatki.pop(ID)
        seen = self.listed()[ID]["seen"]
        self.spliit.wydatki[ID] = p.json.loads(json.dumps(self.spliit.zapis(p.settlement_form(self.row(), JAN, MARTA), [])))
        with self.assertRaisesRegex(p.Blad, "odśwież"):
            p.take_over(self.db, ID, seen, self.spliit)
        self.assertEqual(self.row()["state"], "sent")
        with self.assertRaises(p.Blad):
            p.take_over(self.db, "B" * 21, None, self.spliit)

    def test_a2_nightly_reconciliation_reports_it(self):
        dbp = self.dbp
        self.settle()
        self.assertEqual(rc.reconcile(self.db, dbp, self.spliit)["settlements"], [])
        self.spliit.wydatki.pop(ID)
        result = rc.reconcile(self.db, dbp, self.spliit)
        self.assertEqual(result["settlements"], ["20.11.2026, Martyna, 40,00 zł, gotówka: usunięte w Spliit"])
        self.assertEqual(result["differences"], [])                   # its rows link to a receipt, also in older code
        rc.write_result(result)
        self.assertIn("różnice ze Spliit lub Firefly: 1", p.load_reconciliation()["report"])
        self.assertIn("usunięte w Spliit", p.reconciliation_status())
        self.assertIn("/rozliczenia", p.reconciliation_status())

    def test_result_of_an_older_reconciliation_still_shows(self):
        with open(os.path.join(p.STAN, "reconciliation.json"), "w") as f:
            json.dump({"ts": t.time.time(), "when": "2026-11-20", "report": "x", "checked": 1, "differences": []}, f)
        self.assertIn("bez różnic", p.reconciliation_status())


class Page(Case):
    def page(self):
        return p.settlements_page(self.db, "lab.home", self.spliit)

    def test_page_offers_the_debt_and_lists_entries(self):
        self.settle()
        text = self.page()
        data = json.loads(re.search(r"id=dane>(.*?)</script>", text).group(1))
        self.assertRegex(data["id"], r"^[A-Za-z0-9_-]{21}$")
        self.assertIn("Martyna ma do oddania 60,00 zł", text)
        self.assertIn('value="60,00"', text)
        self.assertIn("potwierdzone w Spliit", text)
        self.assertIn("settlements.js", text)

    def test_page_opens_when_spliit_is_down(self):
        self.settle()
        self.spliit.broken = {"groups.get": "before"}
        text = self.page()
        self.assertIn("nie odpowiada", text)
        self.assertIn("40,00 zł", text)
        self.assertNotIn("id=zapisz", text)

    def test_page_escapes(self):
        self.spliit.grupy["G"][1]["name"] = "Mar<b>ta"
        self.assertNotIn("Mar<b>", self.page())

    def test_http_question_send_take_over_and_statement(self):
        status, d = self.request("/rozliczenia/zapisz", self.data())
        self.assertEqual((status, len(d["confirm"])), (409, 3))
        status, d = self.request("/rozliczenia/zapisz", dict(self.data(), confirmed=d["confirm"]))
        self.assertEqual((status, d["result"]), (200, "sent"))
        self.assertEqual(self.request("/rozliczenia/zapisz", self.data(id="x"))[0], 400)
        self.assertEqual(self.request("/rozliczenia/zapisz", [])[0], 400)
        self.spliit.wydatki.pop(ID)
        self.assertEqual(self.request("/rozliczenia/przyjmij", {"id": ID, "seen": None})[0], 200)
        status, d = self.request("/rozliczenia/zestawienie", {})
        self.assertEqual((status, d["name"]), (200, "zestawienie-2026-11-20.html"))
        self.assertTrue(d["html"].startswith("<!doctype html>"))
        self.assertEqual(self.request("/rozliczenia/inne", {})[0], 404)


class Statement(Case):
    def setUp(self):
        super().setUp()
        self.purchase("z0", 1001, "Kawa <script>alert(1)</script>\n\tz mlekiem", day="2026-11-12", payer="pw")
        self.settle()

    def make(self):
        return p.make_statement(self.db, opener=self.spliit)

    def test_a3_rows_balance_and_chain(self):
        d = self.make()
        head, rows, final = st.parse(d["html"])
        self.assertEqual([r[2] for r in rows], ["Zakupy", "Kawa <script>alert(1)</script> z mlekiem", "Zwrot: gotówka"])
        self.assertEqual([r[3] for r in rows], ["zakup", "zakup", "zwrot: gotówka"])
        owed = st.balances(self.spliit.expenses())["pw"]
        self.assertEqual(rows[-1][-1], p.zl(owed))
        self.assertIn(p.zl(-owed), " ".join(head))
        self.assertEqual(final, d["hash"])
        self.assertEqual(st.chain(head, rows)[-1], final)
        self.assertEqual(self.db.execute("SELECT hash, entries FROM statements").fetchone()[:], (final, 3))

    def test_a3_any_changed_row_breaks_the_chain(self):
        head, rows, final = st.parse(self.make()["html"])
        for i, row in enumerate(rows):
            for j in range(len(row)):
                changed = [list(r) for r in rows]
                changed[i][j] += "0"
                self.assertNotEqual(st.chain(head, changed)[-1], final)
        self.assertNotEqual(st.chain(head, rows[1:])[-1], final)
        self.assertNotEqual(st.chain(head, rows[::-1])[-1], final)
        self.assertNotEqual(st.chain(head[:-1] + ["x"], rows)[-1], final)

    def test_a3_next_statement_names_the_previous_one(self):
        first = self.make()
        self.assertIn("pierwsze", first["html"])
        second = self.make()
        self.assertIn(first["hash"], " ".join(st.parse(second["html"])[0]))
        self.assertNotEqual(first["hash"], second["hash"])
        self.assertIn(second["hash"], p.settlements_page(self.db, "lab.home", self.spliit))

    def test_a3_one_file_without_links_ids_or_notes(self):
        text = self.make()["html"]
        self.assertNotRegex(text, r"(?i)https?:|src=|href=|url\(|@import")
        for secret in ("tajna", "lab.home", ID, '"pj"', "spliit.test"):
            self.assertNotIn(secret, text)
        self.assertEqual(text.count("<script>"), 1)
        self.assertIn(html.escape("<script>alert(1)</script>"), text)

    def test_a3_refused_when_the_balance_is_not_spliits(self):
        self.spliit.balance_shift = 1
        with self.assertRaisesRegex(p.Blad, "saldo"):
            self.make()
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM statements").fetchone()[0], 0)

    def test_a3_empty_group(self):
        self.spliit.wydatki.clear()
        d = self.make()
        self.assertEqual(st.parse(d["html"])[1], [])
        self.assertIn("rozliczone", d["html"])


# (expense id, amount, split mode, [participant, shares], result) printed by getExpenseShares of Spliit 1.30.0
SPLIIT_SHARES = [
    ("xd26xW_1MxgjYlkuv_pil", 37901, "EVENLY", [["pw", 5], ["pj", 4]], {"pj": 18950, "pw": 18951}),
    ("yL-pO-1Kmg_Zne9x8z21x", 15751, "BY_SHARES", [["pw", 4], ["pj", 5]], {"pj": 8751, "pw": 7000}),
    ("-FXZlz--bhW4V7PL_iKE3", 89719, "BY_PERCENTAGE", [["x3", 2171], ["pw", 3333], ["pj", 4496]], {"pj": 40338, "pw": 29903, "x3": 19478}),
    ("2trQ6yKz9qhU8YDtfvKSW", 14127, "BY_AMOUNT", [["pw", 9418], ["pj", 4709]], {"pj": 4709, "pw": 9418}),
    ("jakJ12FRO8-unqzQc5p0K", 36091, "EVENLY", [["pw", 1], ["pj", 1]], {"pj": 18046, "pw": 18045}),
    ("-WOuNIJAuxKUzwrsah3x1", 16331, "BY_SHARES", [["x3", 4], ["pw", 1], ["pj", 3]], {"pj": 6124, "pw": 2041, "x3": 8166}),
    ("7AK14d8wjTtii8nz7Nzzo", -41839, "BY_PERCENTAGE", [["pw", 9785], ["pj", 215]], {"pj": -900, "pw": -40939}),
    ("GJshkdk496uNwJp1whjDD", 66141, "BY_AMOUNT", [["pw", 44094], ["pj", 22047]], {"pj": 22047, "pw": 44094}),
    ("czSJH-rHhwyHzkArLPdxl", 32543, "EVENLY", [["x3", 4], ["pw", 2], ["pj", 2]], {"pj": 10848, "pw": 10848, "x3": 10847}),
    ("lYQ9_PXWUCxwjvH45V-u-", 33532, "BY_SHARES", [["pw", 2], ["pj", 4]], {"pj": 22355, "pw": 11177}),
    ("hGrUm4kVMBxjgMISOK24r", 73212, "BY_PERCENTAGE", [["pw", 8083], ["pj", 1917]], {"pj": 14035, "pw": 59177}),
    ("-atFcxy9M0Or3u7ja4U9l", 68968, "BY_AMOUNT", [["x3", 22990], ["pw", 22989], ["pj", 22989]], {"pj": 22989, "pw": 22989, "x3": 22990}),
    ("jK7_96GSTB3urivnDXYhz", 60101, "EVENLY", [["pw", 2], ["pj", 2]], {"pj": 30050, "pw": 30051}),
    ("Pz6TviDY0wEyM2L0_1e8_", -73922, "BY_SHARES", [["pw", 1], ["pj", 3]], {"pj": -55442, "pw": -18480}),
    ("vB1-QwXCQSj1lGE6qWkoj", 11971, "BY_PERCENTAGE", [["x3", 6629], ["pw", 3333], ["pj", 38]], {"pj": 45, "pw": 3990, "x3": 7936}),
    ("aZjkY53jizZ616Ny-9I9T", 15721, "BY_AMOUNT", [["pw", 10481], ["pj", 5240]], {"pj": 5240, "pw": 10481}),
    ("OzkHEJtG0fiuc9vgcNtWO", 49857, "EVENLY", [["pw", 5], ["pj", 3]], {"pj": 24928, "pw": 24929}),
    ("BYm-KNaDo6NL0ONVTjY3i", 3328, "BY_SHARES", [["x3", 5], ["pw", 2], ["pj", 3]], {"pj": 998, "pw": 666, "x3": 1664}),
    ("1GW_4HDNA_onl-E5QXgiG", 35567, "BY_PERCENTAGE", [["pw", 7720], ["pj", 2280]], {"pj": 8109, "pw": 27458}),
    ("tHMm5vznYYOc4Tovu1enT", 24360, "BY_AMOUNT", [["pw", 16240], ["pj", 8120]], {"pj": 8120, "pw": 16240}),
    ("JuWKGvIKINrhmdBukFdx0", -36731, "EVENLY", [["x3", 5], ["pw", 2], ["pj", 5]], {"pj": -12243, "pw": -12244, "x3": -12244}),
    ("RKytbRutOmS6ZOliDplpE", 25014, "BY_SHARES", [["pw", 5], ["pj", 2]], {"pj": 7147, "pw": 17867}),
    ("hH94puJ6ja1FmYjGfe8a_", 58198, "BY_PERCENTAGE", [["pw", 9094], ["pj", 906]], {"pj": 5273, "pw": 52925}),
    ("vpA6SE1XTFT3N02HKXcPg", 17872, "BY_AMOUNT", [["x3", 5958], ["pw", 5957], ["pj", 5957]], {"pj": 5957, "pw": 5957, "x3": 5958}),
]


class Shares(unittest.TestCase):
    def test_same_as_spliit(self):
        for eid, amount, mode, paid_for, expected in SPLIIT_SHARES:
            with self.subTest(eid):
                self.assertEqual(st.shares({"id": eid, "amount": amount, "splitMode": mode, "paidFor": [
                    {"participant": {"id": pid}, "shares": n} for pid, n in paid_for]}), expected)


class Contract(Case):
    def test_a4_contract_covers_a_settlement_with_our_id(self):
        self.spliit.wydatki.clear()
        saved = []
        orig = self.spliit.zapis
        self.spliit.zapis = lambda v, docs: saved.append(v) or orig(v, docs)
        self.assertIn("zwrot", p.kontrakt(self.spliit))
        self.assertEqual([v["isReimbursement"] for v in saved].count(True), 1)
        self.assertEqual(self.spliit.wydatki, {})

    def test_a4_contract_red_when_spliit_stops_taking_settlements(self):
        self.spliit.wydatki.clear()
        orig = self.spliit.zapis
        self.spliit.zapis = lambda v, docs: dict(orig(v, docs), isReimbursement=False)
        with self.assertRaisesRegex(p.Blad, "zwrot"):
            p.kontrakt(self.spliit)
        self.assertEqual(self.spliit.wydatki, {})


if __name__ == "__main__":
    unittest.main()
