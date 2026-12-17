#!/usr/bin/env python3
"""Unit tests for the monthly cash-flow view (HOM-156). No network: Firefly III data is made up.

Run: python3 .ai/modules/firefly/kod/finanse/test_przeplywy.py
"""
import datetime
import importlib.util
import io
import os
import stat
import tempfile
import sys
import unittest
from contextlib import redirect_stderr
from decimal import Decimal as D

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("przeplywy", os.path.join(HERE, "przeplywy.py"))
pf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pf)

ASSETS = {
    "1": {"role": "defaultAsset", "currency": "PLN"},   # Konto A
    "2": {"role": "defaultAsset", "currency": "PLN"},   # Konto B
    "3": {"role": "savingAsset", "currency": "PLN"},    # Skarbonka
    "4": {"role": "defaultAsset", "currency": "EUR"},   # Konto EUR
    "5": {"role": "defaultAsset", "currency": "PLN"},   # Konto C
}
NAMES = {"1": "Konto A", "2": "Konto B", "3": "Skarbonka", "4": "Konto EUR", "5": "Konto C"}


def asset(acc_id):
    return ("Asset account", acc_id, NAMES[acc_id])


def split(kind, src, dst, amount, category=None, currency="PLN", foreign=None):
    """src/dst: (type, id, name)."""
    return {"type": kind, "amount": amount, "currency_code": currency, "category_name": category,
            "source_type": src[0], "source_id": src[1], "source_name": src[2],
            "destination_type": dst[0], "destination_id": dst[1], "destination_name": dst[2],
            "foreign_currency_code": foreign[0] if foreign else None, "foreign_amount": foreign[1] if foreign else None}


def deposit(payer, acc_id, amount, category=None):
    return split("deposit", ("Revenue account", "90", payer), asset(acc_id), amount, category)


def spend(acc_id, payee, amount, category=None):
    return split("withdrawal", asset(acc_id), ("Expense account", "91", payee), amount, category)


def transfer(src_id, dst_id, amount, **kw):
    return split("transfer", asset(src_id), asset(dst_id), amount, **kw)


def sides(links):
    left = sum(v for (s, _d), v in links.items() if s[0] in pf.SOURCES)
    right = sum(v for (_s, d), v in links.items() if d[0] in pf.SINKS)
    return left, right


class DatesTest(unittest.TestCase):
    def test_month_range(self):
        self.assertEqual(pf.month_range("2026-10"), ("2026-10-01", "2026-10-31"))
        self.assertEqual(pf.month_range("2024-02"), ("2024-02-01", "2024-02-29"))
        self.assertEqual(pf.month_range("2026-12"), ("2026-12-01", "2026-12-31"))

    def test_previous_month(self):
        self.assertEqual(pf.previous_month(datetime.date(2026, 11, 12)), "2026-10")
        self.assertEqual(pf.previous_month(datetime.date(2027, 1, 1)), "2026-12")


class CollectTest(unittest.TestCase):
    def test_income_and_spending_by_category(self):
        links, other, _ = pf.collect([deposit("Firma", "1", "5000.00"), deposit("Ktoś", "1", "100.00", "Darowizny"),
                                   spend("1", "Sklep", "-40.50", "Jedzenie: zakupy"), spend("1", "Sklep 2", "9.50", "Jedzenie: zakupy"),
                                   spend("1", "Nieznany", "20.00")], ASSETS)
        account = (pf.ACCOUNT, "Konto A")
        self.assertEqual(links[((pf.INCOME, "Firma"), account)], D("5000.00"))
        self.assertEqual(links[((pf.INCOME, "Darowizny"), account)], D("100.00"))
        self.assertEqual(links[(account, (pf.EXPENSE, "Jedzenie: zakupy"))], D("50.00"))
        self.assertEqual(links[(account, (pf.EXPENSE, pf.NO_CATEGORY))], D("20.00"))
        self.assertEqual(other, {})

    def test_instalments_are_not_plain_spending(self):
        loan = ("Loan", "70", "Bank – raty")
        links, _, _ = pf.collect([split("withdrawal", asset("1"), loan, "120.00", "Kredyty i raty"),
                               split("withdrawal", asset("1"), ("Mortgage", "71", "Hipoteka"), "500.00"),
                               spend("1", "Bank – odsetki", "300.00", pf.DEBT_CATEGORY),
                               split("deposit", loan, asset("1"), "1000.00")], ASSETS)
        account = (pf.ACCOUNT, "Konto A")
        self.assertEqual(links[(account, (pf.DEBT, "Bank – raty"))], D("120.00"))
        self.assertEqual(links[(account, (pf.DEBT, "Hipoteka"))], D("500.00"))
        self.assertEqual(links[(account, (pf.DEBT, "Odsetki i opłaty kredytowe"))], D("300.00"))
        self.assertEqual(links[((pf.INCOME, "Wypłata kredytu: Bank – raty"), account)], D("1000.00"))
        self.assertFalse([k for k in links if k[1][0] == pf.EXPENSE])

    def test_opening_balance_and_reconciliation_are_skipped(self):
        links, other, _ = pf.collect([
            split("opening balance", ("Initial balance account", "80", "x"), asset("1"), "999.00"),
            split("reconciliation", ("Reconciliation account", "81", "x"), asset("1"), "5.00")], ASSETS)
        self.assertEqual((dict(links), dict(other)), ({}, {}))

    def test_other_currencies(self):
        links, other, skipped = pf.collect([
            split("withdrawal", asset("4"), ("Expense account", "91", "Hotel"), "60.00", currency="EUR"),
            split("deposit", ("Revenue account", "90", "Zwrot"), asset("4"), "10.00", currency="EUR"),
            transfer("1", "4", "430.00", foreign=("EUR", "100.00")),          # PLN -> EUR account
            transfer("4", "1", "50.00", currency="EUR", foreign=("PLN", "215.00")),  # EUR -> PLN account
            transfer("4", "4", "5.00", currency="EUR"),
            spend("1", "Sklep", "43.00", "Rozrywka i wyjazdy") | {"foreign_currency_code": "EUR", "foreign_amount": "10.00"},
        ], ASSETS)
        account = (pf.ACCOUNT, "Konto A")
        self.assertEqual(other, {("EUR", pf.EXPENSE): D("60.00"), ("EUR", pf.INCOME): D("10.00")})
        self.assertEqual(links[(account, (pf.FX, pf.FX_LABEL))], D("430.00"))
        self.assertEqual(links[((pf.FROM_FX, pf.FX_LABEL), account)], D("215.00"))
        self.assertEqual(links[(account, (pf.EXPENSE, "Rozrywka i wyjazdy"))], D("43.00"))
        self.assertEqual(len(links), 3)
        self.assertEqual(skipped, 0)   # EUR -> EUR stays inside the foreign accounts: not a lost transfer

    def test_transfers_without_pln_amount_are_counted(self):
        links, other, skipped = pf.collect([transfer("4", "1", "50.00", currency="EUR"),
                                            transfer("4", "3", "20.00", currency="EUR"),
                                            transfer("1", "2", "10.00")], ASSETS)
        self.assertEqual((len(links), dict(other), skipped), (1, {}, 2))
        info = pf.build([deposit("Firma", "1", "10.00"), transfer("4", "1", "50.00", currency="EUR")], ASSETS)[1]
        self.assertEqual(info["skipped"], 1)


class PartnerTest(unittest.TestCase):
    """Settlements with the partner are their own groups; shared spending is summed by tag."""
    SPLITS = [deposit("Firma", "1", "5000.00"),
              deposit("Jakaś Osoba", "1", "700.00", pf.PARTNER_CATEGORY), deposit("Jakaś Osoba", "2", "55.50", pf.PARTNER_CATEGORY),
              spend("1", "Jakaś Osoba", "120.00", pf.PARTNER_CATEGORY),
              spend("1", "Wspólnota", "900.00", "Mieszkanie i media") | {"tags": [pf.SHARED_TAG, "inny"]},
              spend("2", "Sklep", "100.00", "Jedzenie: zakupy") | {"tags": [pf.SHARED_TAG]},
              spend("2", "Sklep", "60.00", "Jedzenie: zakupy") | {"tags": [pf.SHARED_TAG]},
              spend("2", "Targ", "15.00") | {"tags": [pf.SHARED_TAG]},
              spend("1", "Sklep", "40.00", "Jedzenie: zakupy"),
              deposit("Sklep", "1", "30.00") | {"tags": [pf.SHARED_TAG]}]

    def test_settlements_are_not_income_or_spending(self):
        links, _ = pf.build(self.SPLITS, ASSETS)
        totals = pf.group_totals(links)
        self.assertEqual(dict(totals[pf.FROM_PARTNER]), {pf.PARTNER_LABEL: D("755.50")})
        self.assertEqual(dict(totals[pf.TO_PARTNER]), {pf.PARTNER_LABEL: D("120.00")})
        self.assertEqual(sum(totals[pf.INCOME].values()), D("5030.00"))
        self.assertEqual(sum(totals[pf.EXPENSE].values()), D("1115.00"))
        self.assertNotIn(pf.PARTNER_CATEGORY, totals[pf.INCOME])
        self.assertNotIn(pf.PARTNER_CATEGORY, totals[pf.EXPENSE])
        left, right = sides(links)
        self.assertEqual(left, right)

    def test_shared_spending_by_category(self):
        self.assertEqual(pf.shared_spending(self.SPLITS), {"Mieszkanie i media": D("900.00"), "Jedzenie: zakupy": D("160.00"),
                                                           pf.NO_CATEGORY: D("15.00")})
        self.assertEqual(pf.shared_spending([spend("1", "Sklep", "40.00", "Dom")]), {})

    def test_report_and_page_show_them_apart_without_her_name(self):
        links, info = pf.build(self.SPLITS, ASSETS)
        text, page = pf.report("2026-10", links, info), pf.page("2026-10", links, info)
        self.assertIn("| Od partnerki | 755,50 zł | Do partnerki | 120,00 zł |", text)
        self.assertIn("Od partnerki wpłynęło 755,50 zł, do partnerki wyszło 120,00 zł, netto 635,50 zł.", text)
        self.assertIn("## Wspólne wydatki według kategorii", text)
        self.assertIn("| Mieszkanie i media | 900,00 zł | 84% |", text)
        self.assertIn("| **Razem** | **1 075,00 zł** | |", text)
        self.assertIn("+ rozliczenia z partnerką netto 635,50 zł", text)
        self.assertIn("Wspólne wydatki według kategorii", page)
        self.assertIn("var(--partner)", page)
        for out in (text, page):
            self.assertNotIn("Jakaś Osoba", out)

    def test_no_partner_sections_without_data(self):
        links, info = pf.build([deposit("Firma", "1", "10.00")], ASSETS)
        text, page = pf.report("2026-10", links, info), pf.page("2026-10", links, info)
        for out in (text, page):
            self.assertNotIn("Wspólne wydatki", out)
            self.assertNotIn("Rozliczenia z partnerką i", out)
            self.assertNotIn("Pominięte przelewy", out)
        self.assertNotIn("rozliczenia z partnerką</li>", page)


class NetTest(unittest.TestCase):
    def test_own_transfers_are_netted_and_never_income_or_expense(self):
        links, _ = pf.build([deposit("Firma", "1", "1000.00"), transfer("1", "2", "600.00"), transfer("2", "1", "100.00"),
                             spend("2", "Sklep", "450.00", "Dom")], ASSETS)
        a, b = (pf.ACCOUNT, "Konto A"), (pf.ACCOUNT, "Konto B")
        self.assertEqual(links[(a, b)], D("500.00"))
        self.assertNotIn((b, a), links)
        totals = pf.group_totals(links)
        self.assertEqual(sum(totals[pf.INCOME].values()), D("1000.00"))
        self.assertEqual(sum(totals[pf.EXPENSE].values()), D("450.00"))
        self.assertEqual(links[(a, (pf.BALANCE, pf.GROUP_TITLE[pf.BALANCE]))], D("500.00"))
        self.assertEqual(links[(b, (pf.BALANCE, pf.GROUP_TITLE[pf.BALANCE]))], D("50.00"))

    def test_savings_net_per_account(self):
        put = pf.build([transfer("1", "3", "300.00"), transfer("3", "1", "100.00")], ASSETS)[0]
        self.assertEqual(put[((pf.ACCOUNT, "Konto A"), (pf.SAVINGS, "Skarbonka"))], D("200.00"))
        self.assertFalse([k for k in put if k[0][0] == pf.FROM_SAVINGS])
        taken = pf.build([transfer("1", "3", "100.00"), transfer("3", "1", "300.00")], ASSETS)[0]
        self.assertEqual(taken[((pf.FROM_SAVINGS, "Skarbonka"), (pf.ACCOUNT, "Konto A"))], D("200.00"))
        self.assertFalse([k for k in taken if k[1][0] == pf.SAVINGS])
        even = pf.build([transfer("1", "3", "100.00"), transfer("3", "1", "100.00")], ASSETS)[0]
        self.assertEqual(even, {})

    def test_income_straight_to_savings_is_kept(self):
        links, _ = pf.build([deposit("Bank – odsetki", "3", "7.00")], ASSETS)
        self.assertEqual(links, {((pf.INCOME, "Bank – odsetki"), (pf.SAVINGS, "Skarbonka")): D("7.00")})

    def test_circular_transfers_cancel(self):
        links, _ = pf.build([transfer("1", "2", "500.00"), transfer("2", "5", "300.00"), transfer("5", "1", "200.00")], ASSETS)
        a, b, c = [(pf.ACCOUNT, n) for n in ("Konto A", "Konto B", "Konto C")]
        self.assertEqual(links[(a, b)], D("300.00"))
        self.assertEqual(links[(b, c)], D("100.00"))
        self.assertNotIn((c, a), links)
        self.assertIsNone(pf.find_cycle([k for k in links if k[0][0] == pf.ACCOUNT and k[1][0] == pf.ACCOUNT]))
        # Each account keeps its real balance change: A -300, B +200, C +100.
        self.assertEqual(links[((pf.FROM_BALANCE, pf.GROUP_TITLE[pf.FROM_BALANCE]), a)], D("300.00"))
        self.assertEqual(links[(b, (pf.BALANCE, pf.GROUP_TITLE[pf.BALANCE]))], D("200.00"))
        self.assertEqual(links[(c, (pf.BALANCE, pf.GROUP_TITLE[pf.BALANCE]))], D("100.00"))

    def test_both_sides_add_up(self):
        splits = [deposit("Firma", "1", "8000.00"), deposit("Zwrot", "2", "55.55"), transfer("1", "2", "3000.00"),
                  transfer("2", "5", "1000.00"), transfer("5", "1", "10.00"), transfer("1", "3", "500.00"),
                  spend("2", "Sklep", "2500.10", "Dom"), spend("5", "Bar", "1200.00", "Jedzenie"),
                  split("withdrawal", asset("1"), ("Loan", "70", "Raty"), "479.80"),
                  transfer("1", "4", "430.00", foreign=("EUR", "100.00"))]
        links, _ = pf.build(splits, ASSETS)
        left, right = sides(links)
        self.assertEqual(left, right)
        totals = pf.group_totals(links)
        tot = {g: sum(totals[g].values(), D(0)) for g in pf.SOURCES + pf.SINKS}
        self.assertEqual(tot[pf.BALANCE] - tot[pf.FROM_BALANCE],
                         tot[pf.INCOME] - tot[pf.EXPENSE] - tot[pf.DEBT] - (tot[pf.SAVINGS] - tot[pf.FROM_SAVINGS])
                         - (tot[pf.FX] - tot[pf.FROM_FX]))

    def test_small_income_sources_fold(self):
        splits = [deposit(f"Płatnik {i}", "1", str(100 * i)) for i in range(1, 10)]
        links, _ = pf.build(splits, ASSETS)
        income = pf.group_totals(links)[pf.INCOME]
        self.assertEqual(len(income), pf.TOP_INCOME + 1)
        self.assertEqual(income["Pozostałe przychody"], D("600"))  # 100 + 200 + 300
        self.assertEqual(sum(income.values()), D("4500"))


class SavingsAndForeignTest(unittest.TestCase):
    def test_savings_to_foreign_account_is_kept(self):
        links, info = pf.build([transfer("3", "4", "430.00", foreign=("EUR", "100.00")),
                                transfer("4", "3", "10.00", currency="EUR", foreign=("PLN", "43.00"))], ASSETS)
        self.assertEqual(links, {((pf.FROM_SAVINGS, "Skarbonka"), (pf.FX, pf.FX_LABEL)): D("430.00"),
                                 ((pf.FROM_FX, pf.FX_LABEL), (pf.SAVINGS, "Skarbonka")): D("43.00")})
        self.assertEqual(info["skipped"], 0)
        left, right = sides(links)
        self.assertEqual(left, right)
        text = pf.report("2026-10", links, info)
        self.assertIn("| Wyjęte z oszczędności | 430,00 zł |", text)
        self.assertIn("<svg ", pf.page("2026-10", links, info))

    def test_savings_to_savings_is_still_internal(self):
        assets = dict(ASSETS, **{"6": {"role": "savingAsset", "currency": "PLN"}})
        move = split("transfer", asset("3"), ("Asset account", "6", "Lokata"), "100.00")
        self.assertEqual(pf.collect([move], assets), ({}, {}, 0))


class OutputTest(unittest.TestCase):
    SPLITS = [deposit("Firma <b>&</b>", "1", "8000.00"), transfer("1", "2", "3000.00"), transfer("2", "5", "1000.00"),
              transfer("1", "3", "500.00"), spend("2", "Sklep", "1500.00", "Dom"), spend("5", "Bar", "1200.00", "Jedzenie"),
              spend("1", "Sklep", "100.00", "Dom"), split("withdrawal", asset("1"), ("Loan", "70", "Raty"), "479.80"),
              split("withdrawal", asset("4"), ("Expense account", "91", "Hotel"), "60.00", currency="EUR")]

    def test_chart_traces_money_through_a_chain_of_accounts(self):
        links, _ = pf.build(self.SPLITS, ASSETS)
        chart = pf.chart_links(links)
        into = {name: sum(v for (s, d), v in chart.items() if d == (pf.ACCOUNT_OUT, name)) for name in NAMES.values()}
        paid = {name: sum(v for (s, d), v in chart.items() if s == (pf.ACCOUNT_OUT, name)) for name in NAMES.values()}
        self.assertEqual(into, paid)                       # the "paid from" column is balanced
        self.assertEqual(paid["Konto C"], D("1200.00"))
        # All money spent from B and C arrived on A, except the 200 that C took from its own balance.
        self.assertEqual(chart[((pf.ACCOUNT, "Konto A"), (pf.ACCOUNT_OUT, "Konto B"))], D("2000.00"))
        self.assertEqual(chart[((pf.ACCOUNT, "Konto A"), (pf.ACCOUNT_OUT, "Konto C"))], D("1000.00"))
        self.assertEqual(chart[((pf.ACCOUNT, "Konto C"), (pf.ACCOUNT_OUT, "Konto C"))], D("200.00"))
        left, right = sides(chart)
        self.assertEqual(left, right)
        self.assertFalse([k for k in chart if k[0][0] == pf.ACCOUNT and k[1][0] == pf.ACCOUNT])

    def test_report(self):
        links, info = pf.build(self.SPLITS, ASSETS)
        self.assertEqual(info, {"other": {("EUR", pf.EXPENSE): D("60.00")}, "skipped": 0, "shared": {}})
        text = pf.report("2026-10", links, info)
        skipped = pf.report("2026-10", links, dict(info, skipped=2))
        self.assertIn("Pominięte przelewy bez kwoty w PLN: 2 ", skipped)
        self.assertIn("Pominięte przelewy bez kwoty w PLN: 2 ", pf.page("2026-10", links, dict(info, skipped=2)))
        self.assertIn("# Przepływy pieniędzy: 2026-10", text)
        self.assertIn("| Przychody | 8 000,00 zł | Wydatki | 2 800,00 zł |", text)
        self.assertIn("| Raty | 479,80 zł | 100% |", text)
        self.assertIn("| Dom | 1 600,00 zł | 57% |", text)
        self.assertIn("| Skarbonka | 500,00 zł | 100% |", text)
        self.assertIn("| Konto B | 0,00 zł | 1 500,00 zł | 2 000,00 zł | 500,00 zł |", text)
        self.assertIn("| Konto C | 0,00 zł | 1 200,00 zł | 1 000,00 zł | -200,00 zł |", text)
        self.assertIn("- wydatki 60,00 EUR", text)
        rows = [line for line in text.splitlines() if line.startswith("| **Razem** | **") and line.count("Razem") == 2]
        self.assertEqual(rows, ["| **Razem** | **8 200,00 zł** | **Razem** | **8 200,00 zł** |"])

    def test_page_is_self_contained_and_escaped(self):
        links, info = pf.build(self.SPLITS, ASSETS)
        page = pf.page("2026-10", links, info)
        self.assertIn("<svg ", page)
        self.assertIn("Firma &lt;b&gt;&amp;&lt;/b&gt;", page)
        self.assertNotIn("<b>&</b>", page)
        for banned in ("<script", "http://", "https://", "@import", "url("):
            self.assertNotIn(banned, page)
        self.assertEqual(page.count("<rect "), 2 + 2 + 3 + 5)  # 2 sources; arrived on A, C; paid from A, B, C; 5 sinks

    def test_long_label_is_shortened_in_chart_only(self):
        name = "Bardzo Długa Nazwa Płatnika Spółka z o.o. ul. Testowa 1"
        links, _ = pf.build([deposit(name, "1", "10.00")], ASSETS)
        page = pf.page("2026-10", links, {})
        self.assertIn(name[:pf.LABEL_CHARS - 1] + "…", page)
        self.assertIn(f"<td>{name}</td>", page)


class CommandLineTest(unittest.TestCase):
    def run_main(self, argv, env):
        old = os.environ.pop("FIREFLY_TOKEN", None)
        os.environ.update(env)
        err = io.StringIO()
        try:
            with redirect_stderr(err), self.assertRaises(SystemExit) as caught:
                pf.main(argv)
        finally:
            os.environ.pop("FIREFLY_TOKEN", None)
            if old is not None:
                os.environ["FIREFLY_TOKEN"] = old
        return str(caught.exception.code)

    def test_bad_month_and_missing_token_give_a_short_message(self):
        for bad in ("2026-13", "październik", "2026"):
            self.assertIn("Zły miesiąc", self.run_main([bad], {"FIREFLY_TOKEN": "t" * 8}))
        self.assertIn("Brak tokenu", self.run_main(["2026-10"], {}))

    def test_html_file_is_private_from_the_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            new, old = os.path.join(tmp, "new.html"), os.path.join(tmp, "old.html")
            with open(old, "w") as fh:
                fh.write("stare, dłuższe niż nowa treść")
            os.chmod(old, 0o644)
            for path in (new, old):
                pf.write_private(path, "<p>ą</p>")
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
                with open(path, encoding="utf-8") as fh:
                    self.assertEqual(fh.read(), "<p>ą</p>")


if __name__ == "__main__":
    unittest.main()
