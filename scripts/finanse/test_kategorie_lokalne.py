#!/usr/bin/env python3
"""Unit tests for the rules built from the local pattern file in kategorie.py (HOM-157).

No network, no Firefly III. All names are made up.
"""
import importlib.util
import json
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("kategorie", os.path.join(HERE, "kategorie.py"))
kat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kat)

PARTNER = ["Anna Przykład", "nr:PL11 2222 3333", "d:Od Ani"]
LOCAL = {"partnerka": PARTNER, "przychody": {"Wynagrodzenie": ["FIRMA TESTOWA"]}}


def tx(kind, **fields):
    return dict({"type": kind, "description": "", "source_name": "", "destination_name": "",
                 "source_iban": None, "destination_iban": None}, **fields)


class FakeFirefly:
    """Records write calls; serves one rule group with one old rule."""

    def __init__(self):
        self.calls = []

    def pages(self, path, **_query):
        if path == "/categories":
            return iter([{"attributes": {"name": "Wynagrodzenie"}}])
        if path == "/rule-groups":
            return iter([{"id": "7", "attributes": {"title": kat.LOCAL_GROUP}}])
        if path == "/rule-groups/7/rules":
            return iter([{"id": "70"}])
        raise AssertionError(path)

    def call(self, method, path, body=None, **_query):
        self.calls.append((method, path, body))
        return {"data": {"id": str(100 + len(self.calls))}}


class PartnerRuleTest(unittest.TestCase):
    def test_triggers_cover_both_directions_and_never_an_amount(self):
        triggers = kat.partner_triggers(PARTNER)
        self.assertEqual(triggers, [
            ("source_account_contains", "Anna Przykład"), ("destination_account_contains", "Anna Przykład"),
            ("source_account_nr_contains", "PL1122223333"), ("destination_account_nr_contains", "PL1122223333"),
            ("description_contains", "Od Ani")])
        self.assertFalse([kind for kind, _ in triggers if "amount" in kind])

    def test_rule_payloads(self):
        rules = kat.local_rule_payloads("7", LOCAL)
        self.assertEqual([r["title"] for r in rules], ["Partnerka: rozliczenia", "Przychód: Wynagrodzenie"])
        self.assertEqual([r["order"] for r in rules], [1, 2])
        partner, income = rules
        self.assertFalse(partner["strict"])                     # any trigger is enough
        self.assertEqual(partner["rule_group_id"], "7")
        self.assertEqual([(a["type"], a["value"]) for a in partner["actions"]], [("set_category", kat.PARTNER_CATEGORY)])
        self.assertEqual([(t["type"], t["value"]) for t in income["triggers"]], [("source_account_contains", "FIRMA TESTOWA")])
        self.assertEqual(income["actions"][0]["value"], "Wynagrodzenie")
        dump = json.dumps(rules)
        self.assertNotIn("amount", dump)
        self.assertNotIn("1000", dump)

    def test_only_the_parts_present_become_rules(self):
        self.assertEqual(kat.local_rule_payloads("7", {}), [])
        self.assertEqual(len(kat.local_rule_payloads("7", {"partnerka": ["Anna"]})), 1)
        self.assertEqual(len(kat.local_rule_payloads("7", {"przychody": {"A": ["x"], "B": ["y"]}})), 2)

    def test_local_twin(self):
        hit = [tx("deposit", source_name="ANNA Przykład UL. TESTOWA 1"),          # ASCII letters fold
               tx("withdrawal", destination_name="anna Przykład"),
               tx("deposit", source_name="Ktoś", source_iban="PL11222233334444"),
               tx("withdrawal", destination_name="Ktoś", destination_iban="PL 11 2222 3333 4444"),
               tx("deposit", source_name="Ktoś", description="Przelew od ani na czynsz")]
        miss = [tx("deposit", source_name="Anna Inna"), tx("withdrawal", destination_name="Sklep", description="Zakupy"),
                tx("deposit", source_name="ANNA PRZYKLAD"),                        # no Polish letter: not the same text
                tx("deposit", source_name="ANNA PRZYKŁAD"),                        # "Ł" is not "ł": add both spellings
                tx("transfer", source_name="Anna Przykład", destination_name="Anna Przykład")]
        for split in hit:
            self.assertTrue(kat.is_partner(PARTNER, split), split)
        for split in miss:
            self.assertFalse(kat.is_partner(PARTNER, split), split)
        self.assertFalse(kat.is_partner([], hit[0]))


class LocalFileTest(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "finanse.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
            return kat.load_local(path)

    def test_missing_file_means_no_local_rules(self):
        self.assertEqual(kat.load_local("/nonexistent/finanse.json"), {})

    def test_valid_file(self):
        self.assertEqual(self.load(json.dumps(LOCAL)), LOCAL)
        self.assertEqual(self.load('{"partnerka": ["Anna"]}'), {"partnerka": ["Anna"], "przychody": {}})

    def test_malformed_file_stops_the_script(self):
        for bad in ("{", "[]", '{"partnerka": "Anna"}', '{"partnerka": [""]}', '{"partnerka": ["d:"]}',
                    '{"partnerka": ["nr: "]}', '{"partnerka": [1000]}', '{"przychody": {"Wynagrodzenie": []}}',
                    '{"przychody": ["x"]}'):
            with self.assertRaises(SystemExit, msg=bad):
                self.load(bad)


class SyncLocalTest(unittest.TestCase):
    def test_without_patterns_nothing_is_touched(self):
        ff = FakeFirefly()
        self.assertEqual(kat.sync_local(ff, {}), [])
        self.assertEqual(kat.sync_local(ff, {"partnerka": [], "przychody": {}}), [])
        self.assertEqual(ff.calls, [])

    def test_group_rules_are_replaced(self):
        ff = FakeFirefly()
        ids = kat.sync_local(ff, LOCAL)
        self.assertEqual(len(ids), 2)
        methods = [(m, p) for m, p, _ in ff.calls]
        self.assertEqual(methods, [("POST", "/categories"), ("DELETE", "/rules/70"), ("POST", "/rules"), ("POST", "/rules")])
        self.assertEqual(ff.calls[0][2], {"name": kat.PARTNER_CATEGORY})   # "Wynagrodzenie" already exists
        self.assertEqual(ff.calls[2][2]["rule_group_id"], "7")


class TableTest(unittest.TestCase):
    def test_shared_tag_and_partner_category_are_known(self):
        self.assertIn(kat.SHARED_TAG, kat.MANUAL_TAGS)
        self.assertNotIn(kat.PARTNER_CATEGORY, [c for c, _ in kat.CATEGORIES])

    def test_category_rules_keep_their_shape(self):
        rules = kat.rule_payloads("3")
        self.assertEqual(len(rules), len(kat.TAGS) + len(kat.CATEGORIES))
        self.assertEqual([r["order"] for r in rules], list(range(1, len(rules) + 1)))
        first_category = rules[len(kat.TAGS)]
        self.assertTrue(first_category["stop_processing"])
        self.assertEqual(first_category["actions"][0]["type"], "set_category")


if __name__ == "__main__":
    unittest.main()
