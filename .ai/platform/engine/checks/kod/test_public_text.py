"""HOM-2029: the filter of published text. Every number here is synthetic.
Run: python3 .ai/platform/engine/checks/kod/test_public_text.py"""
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
             "| Umowa nr | 998877 |", "contract no. 445566", "Contract number: C-445566", "polisa nr 445566")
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


if __name__ == "__main__":
    unittest.main()
