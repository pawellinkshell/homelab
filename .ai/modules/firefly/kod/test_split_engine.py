#!/usr/bin/env python3
"""Tests of split_engine.py (HOM-1282): python3 .ai/modules/firefly/kod/test_split_engine.py"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import split_engine as se  # noqa: E402
import paragony as p  # noqa: E402

PEOPLE = ("me", "partner")
OWNERS = {"w": PEOPLE, "j": ("me",), "k": ("partner",)}


def old_formula(total, w, j, k):
    """paragony.podzial() before HOM-1282, verbatim."""
    partner = (2 * k + w) * total // (2 * (w + j + k))
    partner = max(0, min(total, partner))
    return total - partner, partner


def receipts():
    """Fixed edge cases plus 2000 seeded random receipts: (total, w, j, k)."""
    yield from [(2000, 1000, 400, 600), (1400, 1001, 0, 500), (1000, 0, 1000, 0), (1000, 0, 0, 1000),
                (401, 501, 0, 0), (1, 1, 1, 1), (99999, 3, 0, 0), (7, 1, 1, 0)]
    rnd = random.Random(1282)
    for _ in range(2000):
        w, j, k = (rnd.choice([0, rnd.randint(1, 50000)]) for _ in range(3))
        if w + j + k == 0:
            w = 1
        total = max(1, w + j + k + rnd.randint(-(w + j + k) // 5, 300))
        yield total, w, j, k


class Golden(unittest.TestCase):
    def test_split_items_equals_old_formula(self):
        for total, w, j, k in receipts():
            items = [(a, OWNERS[c]) for c, a in (("w", w), ("j", j), ("k", k)) if a]
            got = se.split_items(total, items, PEOPLE, "me")
            self.assertEqual((got["me"], got["partner"]), old_formula(total, w, j, k), (total, w, j, k))

    def test_podzial_equals_old_formula(self):
        for total, w, j, k in list(receipts())[:300]:
            pozycje = [{"nr": i, "kwota_gr": a, "kategoria": "inne"} for i, a in enumerate((w, j, k), 1)]
            d = p.podzial({"suma_gr": total}, pozycje, {1: "w", 2: "j", 3: "k"})
            self.assertEqual((d["ja"], d["partnerka"]), old_formula(total, w, j, k), (total, w, j, k))


class ByAmountAndN(unittest.TestCase):
    def test_amount_split_payer_covers_rest(self):
        self.assertEqual(se.split_by_amount(1000, {"partner": 300}, "me"), {"partner": 300, "me": 700})
        self.assertEqual(se.split_by_amount(1000, {"a": 1000}, "me"), {"a": 1000, "me": 0})

    def test_amount_split_refuses_bad_input(self):
        for amounts in ({"a": 1001}, {"a": -1}, {"me": 5}):
            with self.assertRaises(se.SplitError):
                se.split_by_amount(1000, amounts, "me")

    def test_three_people_shares_sum_to_total(self):
        people = ("me", "a", "b")
        items = [(1000, people), (500, ("a", "b")), (333, ("me",))]
        got = se.split_items(1700, items, people, "me")
        self.assertEqual(sum(got.values()), 1700)
        # a = b = 1000/3 + 250 = 583.33 of 1833, scaled to 1700 → 541; the payer keeps the rest
        self.assertEqual((got["a"], got["b"], got["me"]), (541, 541, 618))

    def test_random_n_people_always_sum(self):
        rnd = random.Random(5)
        for _ in range(500):
            people = [f"p{i}" for i in range(rnd.randint(1, 6))]
            items = [(rnd.randint(0, 9999), rnd.sample(people, rnd.randint(1, len(people))))
                     for _ in range(rnd.randint(1, 8))]
            if not sum(a for a, _ in items):
                continue
            total = rnd.randint(1, 20000)
            got = se.split_items(total, items, people, people[0])
            self.assertEqual(sum(got.values()), total)
            self.assertTrue(all(v >= 0 for v in got.values()))

    def test_unknown_sharer_refused(self):
        with self.assertRaises(se.SplitError):
            se.split_items(100, [(100, ("x",))], PEOPLE, "me")


class KeyGuard(unittest.TestCase):
    def expense(self, **kw):
        e = {"amount": 1000, "paidBy": "A", "splitMode": "BY_AMOUNT",
             "paidFor": [{"participant": "A", "shares": 600}, {"participant": "B", "shares": 400}]}
        e.update(kw)
        return e

    def test_consistent_expense_passes(self):
        self.assertTrue(se.check_expense(self.expense(), ["A", "B"]))

    def test_inconsistent_expenses_refused(self):
        bad = [
            self.expense(amount=999),                                             # sum != amount
            self.expense(paidBy="C"),                                             # payer not in group
            self.expense(splitMode="EVENLY"),
            self.expense(paidFor=[{"participant": "A", "shares": 600}, {"participant": "C", "shares": 400}]),
            self.expense(paidFor=[{"participant": "A", "shares": 500}, {"participant": "A", "shares": 500}]),
            self.expense(paidFor=[{"participant": "A", "shares": 1100}, {"participant": "B", "shares": -100}]),
            self.expense(paidFor=[]),
            self.expense(amount=0, paidFor=[{"participant": "A", "shares": 0}]),
        ]
        for e in bad:
            with self.assertRaises(se.SplitError, msg=e):
                se.check_expense(e, ["A", "B"])


if __name__ == "__main__":
    unittest.main()
