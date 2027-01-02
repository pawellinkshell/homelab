"""HOM-2029: the filter of published text. Every number here is synthetic.
Run: python3 .ai/platform/engine/checks/kod/test_public_text.py"""
import time
import unittest

import public_text as pt


def nrb(bban, sep=""):
    """A synthetic 26-digit account number with a valid checksum."""
    d = "%02d" % (98 - int(bban + "252100") % 97) + bban
    return sep.join([d[:2]] + [d[i:i + 4] for i in range(2, 26, 4)])


BBAN = "000000001234567800000000"
AMOUNTS = ("123,45 zł", "1 234,56 zł", "1\u00a0234 zł", "1\u202f234,00 PLN", "1.234,56 EUR", "**77** zł", "€12", "EUR 12.50",
           "PLN 7", "77zł", "-77,10 pln", "12 tys. zł", "12\nzł", "50 euro", "100 złotych", "7 &nbsp;zł", "`77` zł")
ACCOUNTS = (nrb(BBAN), nrb(BBAN, " "), nrb(BBAN, "-"), nrb(BBAN, "\u00a0"), "PL" + nrb(BBAN), "PL " + nrb(BBAN, " "),
            "_" + nrb(BBAN) + "_", "GB82WEST12345698765432", "DE89 3704 0044 0532 0130 00 EUR")
CONTRACTS = ("umowa nr 12345678", "Umowa kredytu nr AB/1234/2020", "nr umowy: 00-1234-55", "numer umowy kredytowej `X1234567`",
             "| Umowa nr | 998877 |", "contract no. 445566", "Contract number: C-445566", "polisa nr 445566",
             # without „nr”: lender and number, contract word and number, a number with its own prefix
             "Ikano 11223344", "Ikano `11223344`", "| Ikano 11223344 |", "| **Ikano** | 11223344 |",
             "A9: Ikano `11223344`, `22334455`, `33445566`", "umowy 11223344", "umowy Ikano 11223344 i 22334455",
             "plan podpięcia umowy 11223344; dalej", "Alior BLP1122334455", "Alior (iPhone): `BLP1122334455`",
             "Alior loan BLP1122334455 paid", "BNP `R11R22-33445566`", "Santander Consumer 112233445566",
             "mBanku 11223344", "kredyt 11223344", "ikano-11223344.pdf", "umowa_11223344_skan.pdf")
# Each line has a lender or a contract word next to a number that is no contract number.
NOT_CONTRACTS = ("umowa commit 1234567", "`test_contract` zielony @1234567", "contract | PASS | since 1234567",
                 "Alior c015210e", "Ikano 1234567a", "umowy c015210e9d1f2a3b4c5d6e7f8091a2b3c4d5e6f7",
                 "PKO run 29341234567", "umowa API, przebieg 29341234567", "contract https://github.com/x/y/actions/runs/29341234567",
                 "umowa 11223344-1122-4334-8556-677889900112", "Ikano 2026-12-24", "PKO z 24.12.2026", "Alior 20261224",
                 "umowy 20261224-082921-c015210", "umowy 20261224-082921-1234567", "kontrakt 20261224082921",
                 "Ikano 192.168.51.103:8770", "contract odsiew.py:1234-1240", "umowa HOM-1984, HOM-1985, #1591",
                 "Ikano 12 rat, 01.2026-12.2026", "ingest 11223344", "cities 11223344", "podsumowanie 11223344",
                 "umowa jeden dwa trzy cztery pięć 11223344")
ORDINARY = """**Recenzja Orca: PASS** (przebieg `80c99871`, commit `c015210`, koszt $4.31)

Closes HOM-2029, PR #1591, runda 3/6, 2026-12-24 08:29:21, 24.12.2026, 01:00-04:47.
Commit c015210e9d1f2a3b4c5d6e7f8091a2b3c4d5e6f7, przebieg 12345678901234567890123456, run 29341234567.
192.168.51.103:8770, wersja 8.30.1, 1 234 567 tokenów, 512 MB, 16 KiB, 1812 testów OK, 0.42 USD, USD 12.50, $1,234.56.
Koszt 0 zł. Zmiana 3 plików w umowie API nr 2, umowa z 2026-12-24, umowy HOM-1984, kontrakt modułu 12.
| A1 | test_x | PASS | euro-office 9.1, PLN i EUR jako waluty, zł |
Numer 12 3456 7890 1234 5678 9012 3456 bez sumy kontrolnej; umowa nr HOM-2029; umowa nr 2026-12-24.
<!-- orca-pr-review run=80c99871 sha=c015210e9d1f2a3b4c5d6e7f8091a2b3c4d5e6f7 verdict=pass -->
VERDICT: pass
"""


class Filter(unittest.TestCase):
    def test_each_kind_is_found_with_its_line(self):
        for kind, samples in ((pt.AMOUNT, AMOUNTS), (pt.ACCOUNT, ACCOUNTS), (pt.CONTRACT, CONTRACTS)):
            for s in samples:
                with self.subTest(kind=kind, sample=s):
                    self.assertIn((kind, 3), pt.findings("a\nb\nx " + s + " y\n"))

    def test_a_wrong_checksum_is_no_account(self):
        good = nrb(BBAN)
        for bad in (good[:-1] + "1", "GB82WEST12345698765433", good + "0", "ab" + good):
            self.assertEqual(pt.findings(bad), [], bad)

    def test_a_number_next_to_a_lender_may_be_no_contract(self):
        for s in NOT_CONTRACTS:
            with self.subTest(sample=s):
                self.assertEqual(pt.findings(s), [])

    def test_ordinary_repo_text_passes_unchanged(self):
        self.assertEqual(pt.findings(ORDINARY), [])
        self.assertEqual(pt.safe(ORDINARY, "<", ">"), ORDINARY)
        self.assertEqual(pt.findings(None), [])

    def test_the_notice_names_kind_and_line_never_the_value(self):
        for s in AMOUNTS + ACCOUNTS + CONTRACTS:
            out = pt.safe("a\nx " + s, "<", ">")
            self.assertRegex(out, r"^<Treść wstrzymana \(HOM-2029\): .*\(wiersz 2\).*>$")
            self.assertNotIn(s, out)
            self.assertEqual(pt.safe(out), out)  # a filtered text passes the filter

    def test_the_notice_fits_a_commit_status(self):
        out = pt.safe("\n".join(["x"] * 9999 + [nrb(BBAN)] * 50))
        self.assertLessEqual(len(out), 140)
        self.assertIn("i 47 więcej", out)

    def test_long_text_is_read_in_linear_time(self):
        """An open repeat took minutes on 65 000 characters, the size limit of a PR text."""
        start = time.process_time()  # CPU time: a busy host must not fail it (HOM-2275)
        for unit in ("1.", "1,", " 123", "1" + " " * 99, "umowa ", "kredyt/", "PL12 ABCD ", "a-"):
            pt.findings((unit * 65000)[:65000])
        self.assertLess(time.process_time() - start, 20)


if __name__ == "__main__":
    unittest.main()
