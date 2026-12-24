#!/usr/bin/env python3
"""Unit tests for loans_page.py (HOM-1993): python3 .ai/modules/firefly/kod/test_loans_page.py
All names, numbers and amounts here are made up."""
import io
import json
import os
import re
import stat
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import loans_page as lp  # noqa: E402

TX = "http://192.168.51.12:8100/transactions/show/"
DOC = {"id": 5, "tytul": "Umowa", "link": "http://192.168.51.12:8000/documents/5/details"}
TERMS = {"nazwa": "Bank Testowy", "zrodlo": [5],
         "pozycje": [["Oprocentowanie", "stałe"], ["Wcześniejsza spłata", "bez opłat", "javascript:alert(1)"],
                     ["Umowa", "Paperless", DOC["link"]]]}


def loan(**kw):
    row = {"id": "1", "bank": "test", "bank_nazwa": "Bank Testowy", "nazwa": "raty testowe", "numer": "umowa 12345678",
           "zostalo": 700.0, "rata": 100.0, "rata_od": 99.9, "raty": 7, "koniec": "06.2027", "umowa": [],
           "link": TX + "1"}
    row.update(kw)
    return row


def one(row, terms=None):
    return lp.page({"ts": 1, "kredyty": [row]}, {row["id"]: terms} if terms else {})["loans"][0]


def plain(text):
    return text.replace("\u00a0", " ")


class Page(unittest.TestCase):
    def test_no_data(self):
        out = lp.page({}, {})
        self.assertEqual((out["loans"], out["ts"], out["warnings"]), ([], 0, []))

    def test_instalment_loan(self):
        card = one(loan())
        self.assertEqual(plain(card["debt"]), "700,00 zł")
        self.assertEqual(card["left"], "7 rat · ostatnia 06.2027")
        self.assertEqual(plain(card["rate"]), "100,00 zł")
        self.assertEqual(card["documents"], [])

    def test_mortgage_range_and_document(self):
        card = one(loan(zostalo=123456.5, rata=1200.0, rata_od=1100.0, raty=None, koniec=None, umowa=[DOC]))
        self.assertEqual(plain(card["debt"]), "123 456,50 zł")
        self.assertEqual(plain(card["rate"]), "1 100,00 zł–1 200,00 zł")
        self.assertEqual(card["left"], "bez daty końca w Firefly")
        self.assertEqual(card["documents"], [{"title": "Umowa", "link": DOC["link"]}])

    def test_totals(self):
        out = lp.page({"kredyty": [loan(), loan(id="2", zostalo=50.25, rata=10.5)]}, {"1": TERMS, "2": TERMS})
        self.assertEqual((plain(out["total"]), plain(out["monthly"])), ("750,25 zł", "110,50 zł"))
        self.assertEqual(out["warnings"], [])

    def test_schedule_and_statement(self):
        card = one(loan(kwota=1000.0, kwota_od="2025-09-15", z_konta="Konto testowe",
                        wyciag={"id": 6, "data": "2026-10-02", "tytul": "Zestawienie", "saldo": 800.0,
                                "saldo_na": "2026-09-30", "link": "http://192.168.51.12:8000/documents/6/details"},
                        harmonogram=[{"nr": 1, "termin": "2026-10-01", "kwota": 100, "status": "oplacona", "tx": [TX + "8"]},
                                     {"nr": 2, "termin": "2026-11-01", "kwota": 100, "status": "zalegla", "tx": []},
                                     {"nr": 3, "termin": "2026-12-01", "kwota": 100, "status": "nastepna",
                                      "kapital": 80.0, "odsetki": 20.0},
                                     {"nr": 4, "termin": "javascript:x", "kwota": 100, "status": "planowana",
                                      "tx": ["javascript:alert(1)"]}]))
        plan = card["plan"]
        self.assertEqual([x["status"] for x in plan], ["paid", "late", "next", "planned"])
        self.assertEqual((plan[0]["links"], plan[0]["date"]), ([TX + "8"], "01.10.2026"))
        self.assertEqual((plan[3]["links"], plan[3]["date"]), ([], "—"))
        self.assertIn("kapitał", plan[2]["split"])
        self.assertEqual(card["late"], 1)
        self.assertIn("1 zaległa", card["due"])
        self.assertIn("(30%) · 1 z 4 rat", card["paid"])
        self.assertEqual((card["statement"]["date"], plain(card["statement"]["balance"])),
                         ("02.10.2026", "bank: 800,00 zł do spłaty na 30.09.2026"))
        self.assertIn("Płacone z", [x["label"] for x in card["facts"]])

    def test_terms_are_shown_whole_and_only_web_links_pass(self):
        facts = one(loan(notatka="notatka"), TERMS)["facts"]
        self.assertEqual([(x["label"], x["value"], x["link"]) for x in facts],
                         [("Oprocentowanie", "stałe", ""), ("Wcześniejsza spłata", "bez opłat", ""),
                          ("Umowa", "Paperless", DOC["link"])])

    def test_long_numbers_masked(self):
        card = one(loan(notatka="rachunek 11 2222 3333 4444 5555 6666 7777, rata 250,00",
                        wyciag={"tytul": "Wyciąg 11222233334444555566667777", "link": "http://x/1"}))
        self.assertEqual(card["statement"]["title"], "Wyciąg …7777")
        self.assertEqual(card["facts"][-1]["value"], "rachunek …7777, rata 250,00")

    def test_warnings(self):
        self.assertIn("Ostatni odczyt nieudany", lp.page({"blad": "URLError", "kredyty": []}, {})["warnings"][0])
        self.assertIn("Brak pliku z warunkami", lp.page({"kredyty": [loan()]}, None)["warnings"][0])
        self.assertIn("raty testowe", lp.page({"kredyty": [loan()]}, {})["warnings"][0])


class Write(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.log = tmp.name, []
        os.makedirs(os.path.join(tmp.name, "loans", "page"))
        patch = mock.patch.object(lp, "STATE_DIR", tmp.name)
        patch.start()
        self.addCleanup(patch.stop)
        self.out = os.path.join(tmp.name, "loans", "page", "data.json")

    def put(self, name, text):
        with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self):
        with open(self.out, encoding="utf-8") as f:
            return json.load(f)

    def test_joins_both_files(self):
        self.put("kredyty.json", json.dumps({"ts": 5, "kredyty": [loan()]}))
        self.put("loans/terms.json", json.dumps({"1": TERMS}))
        lp.write(self.log.append)
        self.assertEqual((self.read()["ts"], len(self.read()["loans"][0]["facts"]), self.log), (5, 3, []))
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(os.stat(self.out).st_mode), 0o644)

    def test_broken_terms_file_is_reported_on_the_page(self):
        self.put("kredyty.json", json.dumps({"ts": 5, "kredyty": [loan()]}))
        self.put("loans/terms.json", "{")
        lp.write(self.log.append)
        self.assertIn("Brak pliku z warunkami", self.read()["warnings"][0])

    def test_bad_data_keeps_the_old_page_and_does_not_leak_into_the_log(self):
        self.put("loans/page/data.json", '{"ts": 1}')
        self.put("kredyty.json", json.dumps({"kredyty": [loan(zostalo="SEKRET")]}))
        lp.write(self.log.append)
        self.assertEqual(self.read(), {"ts": 1})
        self.assertEqual(self.log, ["loans page: ValueError"])


def config(*path):
    """A config file without its comments."""
    with open(os.path.join(HERE, *path), encoding="utf-8") as f:
        return re.sub(r"(?m)(^|\s)#.*$", "", f.read())


class LoginOnly(unittest.TestCase):
    def test_every_loans_location_asks_for_the_session(self):
        conf = config("nakladka", "nginx.conf")
        blocks = re.findall(r"location ([^{]*/homelab/loans/?\s)\{(.*?)\n    \}", conf, re.S)
        self.assertEqual([head.strip() for head, _ in blocks], ["= /homelab/loans", "^~ /homelab/loans/"])
        self.assertEqual(blocks[0][1].strip(), "return 302 /homelab/loans/;")
        self.assertIn("auth_request /homelab/loans-auth;", blocks[1][1])
        self.assertNotIn("/homelab/sesja", blocks[1][1])
        self.assertIn("error_page 401 500 = @logowanie;", blocks[1][1])   # 403 stays a 403
        self.assertEqual(conf.count("/srv/loans"), 1)
        check = re.search(r"location = /homelab/loans-auth \{(.*?)\n    \}", conf, re.S).group(1)
        self.assertIn("internal;", check)
        self.assertIn('proxy_set_header Authorization "";', check)
        self.assertIn("proxy_pass $paragony/loans-auth;", check)

    def test_the_allowed_account_has_no_default(self):
        service = re.search(r"\n  paragony:\n(.*?)(?=\n  \w|\n\w|\Z)", config("docker-compose.yml"), re.S).group(1)
        self.assertIn("LOANS_OWNER: ${FIREFLY_OWNER_EMAIL:-}\n", service)
        self.assertIn("./loans_page.py:/app/loans_page.py:ro", service)

    def test_only_the_page_folder_is_mounted_in_the_overlay(self):
        service = re.search(r"\n  nakladka:\n(.*?)(?=\n  \w|\n\w|\Z)", config("docker-compose.yml"), re.S).group(1)
        self.assertNotIn("terms.json", service)
        self.assertEqual(re.findall(r"\./stan\S*", service), ["./stan/nakladka:/dane:ro", "./stan/loans/page"])


OWNER = "owner@example.test"
SESSION = "firefly_iii_session=s; laravel_token=t; XSRF-TOKEN=abc%3D"


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def firefly(email=None, code=200, body=None):
    """Stub opener: records each request, answers like /api/v1/about/user."""
    seen = []

    def opener(req, timeout):
        seen.append(req)
        if code != 200:
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(b"{}"))
        return FakeResponse(body if body is not None else json.dumps({"data": {"attributes": {"email": email}}}).encode())
    opener.seen = seen
    return opener


class OwnerOnly(unittest.TestCase):
    def test_the_owner_gets_the_page(self):
        stub = firefly(" Owner@Example.test ")
        self.assertEqual(lp.owner_check(SESSION, OWNER, stub), 204)
        req = stub.seen[0]
        self.assertTrue(req.full_url.endswith("/api/v1/about/user"))
        self.assertEqual(req.get_header("X-xsrf-token"), "abc=")
        self.assertEqual(req.get_header("Cookie"), SESSION)
        self.assertIsNone(req.get_header("Authorization"))

    def test_agent_e2e_is_denied(self):
        self.assertEqual(lp.owner_check(SESSION, OWNER, firefly("agent-e2e@lab.home")), 403)

    def test_anonymous_is_denied_without_asking_firefly(self):
        for cookie in (None, "", "firefly_iii_session=s", "laravel_token=t", "XSRF-TOKEN=abc"):
            stub = firefly(OWNER)
            self.assertEqual(lp.owner_check(cookie, OWNER, stub), 401, cookie)
            self.assertEqual(stub.seen, [])

    def test_a_session_firefly_refuses_is_anonymous(self):
        for code in (401, 302, 419):
            self.assertEqual(lp.owner_check(SESSION, OWNER, firefly(code=code)), 401, code)

    def test_no_allowed_account_closes_the_page(self):
        for allowed in (None, "", "   "):
            stub = firefly("")
            self.assertEqual(lp.owner_check(SESSION, allowed, stub), 403, allowed)
            self.assertEqual(stub.seen, [])

    def test_any_odd_answer_denies(self):
        for stub in (firefly(code=500), firefly(body=b"<html>"), firefly(body=b'{"data": {}}'), firefly(None), firefly("")):
            self.assertEqual(lp.owner_check(SESSION, OWNER, stub), 403)

        def down(req, timeout):
            raise OSError("connection refused")
        self.assertEqual(lp.owner_check(SESSION, OWNER, down), 403)


if __name__ == "__main__":
    unittest.main()
