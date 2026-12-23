#!/usr/bin/env python3
"""Unit tests for uzupelnij.py (HOM-166): python3 .ai/modules/paperless/kod/terminy/test_uzupelnij.py
Claude is a fake; all document texts are made up."""
import contextlib
import datetime
import json
import os
import subprocess
import tempfile
import unittest

from test_terminy import DZIS, TAGI, FakeApi, doc, t  # noqa: F401  (also registers module terminy)

import uzupelnij as u

TYPY = {"Faktura": 7, "Umowa": 8}


def odp(**kw):
    d = {"termin": "2026-12-10", "akcja": "opłacić", "kwota": "420.00", "tytul": "Harmonogram spłat kredytu",
         "korespondent": "Alior Bank", "typ": "Umowa", "tagi": ["finanse"], "pewnosc": 0.9, "pytanie": None}
    d.update(kw)
    return json.dumps(d, ensure_ascii=False)


class Claude:
    """Fake chat call: returns the given answers in order, 0.01 USD each."""

    def __init__(self, *odpowiedzi):
        self.odpowiedzi = list(odpowiedzi)
        self.wywolania = []

    def __call__(self, system, tresc):
        self.wywolania.append(tresc)
        o = self.odpowiedzi.pop(0)
        if isinstance(o, Exception):
            raise o
        return o, 0.01


class Api(FakeApi):
    def __call__(self, metoda, sciezka, body=None):
        if sciezka.startswith("/api/document_types/"):
            return {"next": None, "results": [{"id": i, "name": n} for n, i in TYPY.items()]}
        return super().__call__(metoda, sciezka, body)


def sl(korespondenci=None):
    return {"typy": TYPY, "tagi": {"finanse": 60, "auto": 61}, "korespondenci": korespondenci or {},
            "tagi_sys": {"do-claude": 50, "uzupełnione-claude": 51, "do-decyzji": 52}}


class Odpowiedz(unittest.TestCase):
    def test_poprawna(self):
        p = u.odpowiedz("Oto wynik:\n" + odp(), sl({"Alior Bank": 3}))
        self.assertEqual((p["termin"], p["akcja"], p["kwota"], p["korespondent"], p["typ"], p["tagi"]),
                         (datetime.date(2026, 12, 10), "opłacić", "420.00", "Alior Bank", "Umowa", ["finanse"]))

    def test_wartosci_spoza_list_odpadaja(self):
        p = u.odpowiedz(odp(akcja="zapłacić", typ="Paragon", tagi=["finanse", "nowy", 5], kwota="420,00",
                            termin="10.12.2026"), sl())
        self.assertEqual((p["akcja"], p["typ"], p["tagi"], p["kwota"], p["termin"]), (None, None, ["finanse"], None, None))

    def test_korespondent_jak_istniejacy_i_bez_smieci(self):
        self.assertEqual(u.odpowiedz(odp(korespondent="alior bank"), sl({"Alior Bank": 3}))["korespondent"], "Alior Bank")
        self.assertIsNone(u.odpowiedz(odp(korespondent="<script>x</script>"), sl())["korespondent"])
        self.assertIsNone(u.odpowiedz(odp(korespondent="A" * 61), sl())["korespondent"])

    def test_tytul_jedna_linia_i_limit(self):
        self.assertEqual(u.odpowiedz(odp(tytul="Polisa\nOC\x07 auta"), sl())["tytul"], "Polisa OC auta")
        self.assertIsNone(u.odpowiedz(odp(tytul="x" * 101), sl())["tytul"])

    def test_kwota_tylko_z_terminem(self):
        self.assertIsNone(u.odpowiedz(odp(termin=None), sl())["kwota"])

    def test_bez_json_albo_pewnosci_to_blad(self):
        for zla in ("nie wiem", odp(pewnosc=None), odp(pewnosc=1.5), odp(pewnosc=True), "[1, 2]"):
            with self.assertRaises(ValueError, msg=zla):
                u.odpowiedz(zla, sl())


class Przebieg(unittest.TestCase):
    def setUp(self):
        self.api = Api([doc(1, "Harmonogram spłat …", tags=[50, 61], plik="2024-07-26_Alior.pdf",
                            title="2024-07-26_Alior"),
                        doc(2, "list", tags=[]),
                        doc(3, "Umowa …", tags=[50], typ=7, kor=4, title="Moja nazwa", plik="skan.pdf",
                            fields=[{"field": 1, "value": "2027-01-01"}])],
                       TAGI, {"PKO BP": 4})

    def test_zapis_pustych_pol_notatka_i_tagi(self):
        claude = Claude(odp(), odp(korespondent="PKO BP", typ="Faktura", tytul="Inny tytuł"))
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        wyniki = u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual([w["id"] for w in wyniki], [1, 3])   # doc 2 has no do-claude tag
        self.assertEqual(self.api.posts, [{"name": "Alior Bank", "matching_algorithm": 6, "owner": None}])
        p1, p3 = dict(self.api.patches)[1], dict(self.api.patches)[3]
        self.assertEqual((p1["title"], p1["document_type"], p1["correspondent"], p1["tags"]),
                         ("Harmonogram spłat kredytu", 8, self.api.korespondenci["Alior Bank"], [51, 60, 61]))
        self.assertIn({"field": 1, "value": "2026-12-10"}, p1["custom_fields"])
        # doc 3: deadline, type, correspondent and title came from the owner: only tags change
        self.assertEqual(p3, {"tags": [51, 60]})
        self.assertEqual(wyniki[1]["zmiany"], [])
        self.assertIn("Uzupełnione przez Claude", self.api.notes[0][1])
        self.assertIn("termin, tytuł, typ, korespondent", self.api.notes[0][1])
        self.assertEqual((round(stan["koszt"], 2), stan["dokumenty"]), (0.02, 2))

    def test_niska_pewnosc_albo_pytanie_nic_nie_zapisuje(self):
        claude = Claude(odp(pewnosc=0.5), odp(pytanie="Czy polisa jest już opłacona?"))
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual(self.api.posts, [])
        self.assertEqual(dict(self.api.patches), {1: {"tags": [52, 61]}, 3: {"tags": [52]}})
        self.assertIn("Propozycja Claude do decyzji", self.api.notes[0][1])
        self.assertIn("Pytanie: Czy polisa jest już opłacona?", self.api.notes[1][1])
        self.assertEqual(stan["pytania"]["3"]["pytanie"], "Czy polisa jest już opłacona?")
        self.assertIn("pewność 0.50", stan["pytania"]["1"]["pytanie"])

    def test_probka_niczego_nie_zmienia(self):
        wyniki = u.przebieg(False, DZIS, self.api, Claude(odp(), odp(pewnosc=0.2)))
        self.assertEqual((self.api.patches, self.api.notes, self.api.posts), ([], [], []))
        tekst = u.raport_probki(wyniki)
        self.assertIn("✅ #1 [0.90]", tekst)
        self.assertIn("❓ #3 [0.20]", tekst)
        self.assertIn("0.0200 USD (0.0100 USD na dokument)", tekst)

    def test_call_without_cost_is_counted_not_zero(self):   # HOM-2010
        for costs, state, text in (
                ((None, None), {"koszt": None, "calls_without_cost": 2}, "nieznany (wywołania bez kosztu: 2)"),
                ((0.01, None), {"koszt": 0.01, "calls_without_cost": 1},
                 "0.0100 USD (wywołania bez kosztu: 1)"),
                ((0.0, 0.0), {"koszt": 0.0, "calls_without_cost": 0}, "0.0000 USD (0.0000 USD na dokument)")):
            stan, left = {}, list(costs)
            wyniki = u.przebieg(False, DZIS, self.api, lambda s, t: (odp(), left.pop(0)), stan=dict(
                stan, koszt=0.0, dokumenty=0, pytania={}))
            self.assertEqual([w["koszt"] for w in wyniki], list(costs))
            self.assertIn(text, u.raport_probki(wyniki))
            left = list(costs)
            for _ in costs:
                u.counted(lambda: ("x", left.pop(0)), stan)()
            self.assertEqual(u.state_cost(stan), state)

    def test_failed_call_is_an_unknown_cost(self):   # HOM-2010
        stan = {"koszt": 0.5, "dokumenty": 0, "pytania": {}}   # a state file from before the counter
        with contextlib.suppress(u.ClaudeError):
            u.przebieg(False, DZIS, self.api, Claude(u.ClaudeError("usage limit")), stan=stan)
        self.assertEqual(u.state_cost(stan), {"koszt": 0.5, "calls_without_cost": 1})

    def test_limit_dzienny(self):
        stan = {"koszt": 0.0, "dokumenty": 0, "wywolania": u.LIMIT, "pytania": {}}
        self.assertEqual(u.przebieg(True, DZIS, self.api, Claude(), stan=stan), [])
        stan = {"koszt": 0.0, "dokumenty": 0, "wywolania": u.LIMIT - 1, "pytania": {}}
        claude = Claude(u.ClaudeError("limit subskrypcji"), odp())
        u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual(stan["wywolania"], u.LIMIT)   # a failed call counts too

    def test_data_dokumentu_tylko_zamiast_dnia_importu(self):
        # HOM-414: doc 1 is dated by import day, doc 3 has the owner's date
        self.api.docs[1]["created"] = "2026-11-11"
        self.api.docs[3]["created"] = "2025-05-05"
        u.przebieg(True, DZIS, self.api, Claude(odp(data="2024-07-26"), odp(data="2024-07-26")),
                   stan={"koszt": 0.0, "dokumenty": 0, "pytania": {}})
        p = dict(self.api.patches)
        self.assertEqual(p[1]["created"], "2024-07-26")
        self.assertNotIn("created", p[3])
        self.assertIn("data, termin", self.api.notes[0][1])
        self.assertIn("data dokumentu 26.07.2024", self.api.notes[0][1])

    def test_data_z_nazwy_pliku_mozna_poprawic_nie_przyszla(self):
        self.api.docs[1]["created"] = "2024-07-20"
        self.api.docs[3]["created"] = "2026-11-11"
        with tempfile.TemporaryDirectory() as tmp:
            stary, t.STAN = t.STAN, tmp
            try:
                t.zapisz_json(os.path.join(tmp, "daty.json"), {"z_nazwy": {"1": "2024-07-20"}})
                u.przebieg(True, DZIS, self.api, Claude(odp(data="2024-07-26"), odp(data="2026-12-01")),
                           stan={"koszt": 0.0, "dokumenty": 0, "pytania": {}})
            finally:
                t.STAN = stary
        p = dict(self.api.patches)
        self.assertEqual(p[1]["created"], "2024-07-26")
        self.assertNotIn("created", p[3])   # a date after today is not a document date
        self.assertIsNone(u.odpowiedz(odp(data="1985-01-01"), sl())["data"])
        self.assertIsNone(u.odpowiedz(odp(data="26.07.2024"), sl())["data"])

    def test_zalegle_maja_osobna_pule(self):
        # doc 1 added a month before DZIS: backlog; doc 3 new
        self.api.docs[1]["added"] = "2026-10-12T10:00:00+01:00"
        stan = {"koszt": 0.0, "dokumenty": 0, "wywolania": 0, "zalegle": 0, "pytania": {}}
        stary = u.LIMIT_ZALEGLE
        self.addCleanup(setattr, u, "LIMIT_ZALEGLE", stary)
        u.LIMIT_ZALEGLE = 0
        claude = Claude(odp())
        wyniki = u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual([w["id"] for w in wyniki], [3])   # backlog pool off: only the new one
        self.assertEqual((stan["wywolania"], stan["zalegle"], stan["kolejka"], stan["kolejka_zalegle"]),
                         (1, 0, 2, 1))
        u.LIMIT_ZALEGLE = 5
        stan["wywolania"] = u.LIMIT   # new pool used up: backlog still runs
        self.api.docs[3]["tags"] = [50]
        wyniki = u.przebieg(True, DZIS, self.api, Claude(odp()), stan=stan)
        self.assertEqual([w["id"] for w in wyniki], [1])
        self.assertEqual((stan["wywolania"], stan["zalegle"]), (u.LIMIT, 1))
        stan["zalegle"] = 5
        self.assertEqual(u.przebieg(True, DZIS, self.api, Claude(), stan=stan), [])

    def test_odmowa_zapisu_bez_notatki_i_najwyzej_trzy_proby(self):
        self.api.odmowa = {1}
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        for _ in range(u.MAX_PROB):
            wyniki = u.przebieg(True, DZIS, self.api, Claude(odp(), odp()), stan=stan)
            self.assertIn("HTTP 403", wyniki[0]["blad"])
        self.assertEqual([n[0] for n in self.api.notes], [3])   # doc 3 done in pass 1; doc 1: no note
        self.assertEqual(stan["proby"], {"1": 3})
        claude = Claude(odp())
        wyniki = u.przebieg(True, DZIS, self.api, claude, stan=stan)
        self.assertEqual((wyniki, claude.wywolania), ([], []))   # doc 1 skipped, no call spent on it

    def test_odmowa_korespondenta_nie_zatrzymuje_reszty(self):
        api = self.api
        zwykle = Api.__call__

        def bez_korespondenta(metoda, sciezka, body=None):
            if metoda == "POST" and sciezka == "/api/correspondents/":
                raise t.urllib.error.HTTPError(sciezka, 400, "Bad Request", None, None)
            return zwykle(api, metoda, sciezka, body)
        wyniki = u.przebieg(True, DZIS, bez_korespondenta, Claude(odp(), odp()))
        self.assertIn("HTTP 400", wyniki[0]["blad"])
        self.assertNotIn("correspondent", dict(api.patches)[1])
        self.assertEqual(dict(api.patches)[1]["title"], "Harmonogram spłat kredytu")
        self.assertNotIn("korespondent", api.notes[0][1].split("Propozycja")[0])

    def test_zla_odpowiedz_i_brak_klucza(self):
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        wyniki = u.przebieg(True, DZIS, self.api, Claude("bez json", u.ClaudeError("brak klucza")), stan=stan)
        self.assertIn("odpowiedź", wyniki[0]["blad"])
        self.assertIn("brak klucza", wyniki[1]["blad"])
        self.assertEqual(self.api.patches, [])   # the document keeps do-claude: tried again
        self.assertEqual(stan["proby"], {"1": 1})   # only the bad answer counts

    def test_blad_dostawcy_nie_liczy_prob_i_konczy_przebieg(self):
        stan = {"koszt": 0.0, "dokumenty": 0, "pytania": {}}
        for blad in (u.ClaudeError("Claude Code: usage limit reached"),
                     subprocess.TimeoutExpired(["claude"], 180), FileNotFoundError("claude"),
                     ValueError("not json")):
            claude = Claude(blad, odp())
            wyniki = u.przebieg(True, DZIS, self.api, claude, stan=stan)
            self.assertEqual(len(wyniki), 1, blad)   # stopped after the first document
            self.assertIn("Claude przy #1", wyniki[0]["blad"])
        self.assertEqual((stan["proby"], self.api.patches), ({}, []))

    def test_dokument_jest_danymi(self):
        claude = Claude(odp(), odp())
        u.przebieg(False, DZIS, self.api, claude)
        self.assertIn("<document>\nHarmonogram spłat …\n</document>", claude.wywolania[0])
        self.assertIn("KORESPONDENCI: PKO BP", claude.wywolania[0])

    def test_brak_tagow_kroku_to_blad(self):
        with self.assertRaises(RuntimeError):
            u.przebieg(False, DZIS, Api([], {}), Claude())


class Krok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, t, "STAN", t.STAN)
        self.addCleanup(setattr, u, "WLACZONE", u.WLACZONE)
        t.STAN = self.tmp.name
        self.now = datetime.datetime(2026, 11, 12, 12, 0).timestamp()

    def test_wylaczony_tylko_liczy_otwarte_pytania(self):
        u.WLACZONE = False
        api = Api([doc(1, "x", tags=[52])], TAGI)
        t.zapisz_json(os.path.join(self.tmp.name, u.STAN_PLIK), {
            "dzien": "2026-11-12", "koszt": 0.3, "dokumenty": 2,
            "pytania": {"1": {"tytul": "Polisa", "pytanie": "Opłacona?"}, "9": {"tytul": "x", "pytanie": "y"}}})
        s = u.krok(self.now, api, Claude())
        self.assertEqual((s["wlaczone"], s["koszt"], s["do_decyzji"]), (False, 0.3, 1))
        self.assertEqual(s["raport"], ["❓ Dokumenty do decyzji (1), tag do-decyzji w Paperless",
                                       "• #1 Polisa — Opłacona?"])

    def test_nowy_dzien_zeruje_koszt(self):
        u.WLACZONE = True
        t.zapisz_json(os.path.join(self.tmp.name, u.STAN_PLIK), {"dzien": "2026-11-11", "koszt": 5.0})
        api = Api([doc(1, "Harmonogram", tags=[50])], TAGI)
        s = u.krok(self.now, api, Claude(odp()))
        self.assertEqual((s["koszt"], s["dokumenty"], s["blad"]), (0.01, 1, None))

    def test_terminy_dokleja_pytania_do_raportu(self):
        u.WLACZONE = False
        api = Api([doc(1, "x", tags=[52], typ=7, kor=3)], TAGI)
        t.zapisz_json(os.path.join(self.tmp.name, u.STAN_PLIK), {
            "dzien": "2026-11-12", "pytania": {"1": {"tytul": "Polisa", "pytanie": "Opłacona?"}}})
        s = t.krok(self.now, api)
        self.assertEqual(s["raport"][-2:], ["❓ Dokumenty do decyzji (1), tag do-decyzji w Paperless",
                                            "• #1 Polisa — Opłacona?"])
        self.assertEqual(s["claude"]["do_decyzji"], 1)


class Wywolanie(unittest.TestCase):
    """wolaj(): Claude Code on the subscription, no tools, document only on stdin."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.token = os.path.join(self.tmp.name, "claude")
        with open(self.token, "w") as f:
            f.write("sk-ant-oat01-test\n")
        self.stary = u.TOKEN_PLIK
        u.TOKEN_PLIK = self.token
        self.addCleanup(setattr, u, "TOKEN_PLIK", self.stary)

    def run_(self, stdout, code=0):
        calls = []

        def run(argv, **kw):
            calls.append((argv, kw))
            return subprocess.CompletedProcess(argv, code, stdout, "err")
        return run, calls

    def test_missing_cost_is_none_never_zero(self):   # HOM-2010
        for cost, want in (({"total_cost_usd": None}, None), ({}, None), ({"total_cost_usd": True}, None),
                           ({"total_cost_usd": "abc"}, None), ({"total_cost_usd": 0}, 0.0)):
            run, _ = self.run_(json.dumps(dict({"is_error": False, "result": "{}"}, **cost)))
            got = u.wolaj("SYS", "x", run=run)[1]
            self.assertEqual((got, type(got)), (want, type(want)))

    def test_koszt_dopisany_do_dziennika(self):
        # HOM-348: one JSONL line per call in the state dir; cache reads not counted
        stary = u.t.STAN
        u.t.STAN = self.tmp.name
        self.addCleanup(setattr, u.t, "STAN", stary)
        run, _ = self.run_(json.dumps({"is_error": False, "result": "{}", "total_cost_usd": 0.02, "usage": {"input_tokens": 10, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 9999, "output_tokens": 5}, "modelUsage": {"claude-sonnet-5-5": {}}}))
        u.wolaj("SYS", "x", run=run)
        with open(os.path.join(self.tmp.name, "claude-koszty.jsonl")) as f:
            e = json.loads(f.read())
        self.assertEqual((e["service"], e["model"], e["tokens"], e["total_cost_usd"]),
                         ("paperless-terminy", "claude-sonnet-5-5", 115, 0.02))
        self.assertIn("ts", e)

    def test_kopia_claude_koszty(self):
        # HOM-630: byte-identical copy of the one cost logger, installed and mounted
        tu = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(tu, "claude_koszty.py"), "rb") as a, \
                open(os.path.join(tu, "..", "..", "..", "pytania", "kod", "claude_koszty.py"), "rb") as b:
            self.assertEqual(a.read(), b.read(), "run: cp .ai/modules/pytania/kod/claude_koszty.py "
                             ".ai/modules/paperless/kod/terminy/claude_koszty.py")
        with open(os.path.join(tu, "..", "manifest.json"), encoding="utf-8") as f:
            pliki = {p["src"]: p for p in json.load(f)["files"]}
        self.assertEqual(pliki["terminy/claude_koszty.py"].get("restart"), ["terminy"])
        with open(os.path.join(tu, "..", "docker-compose.yml"), encoding="utf-8") as f:
            self.assertIn("- ./terminy/claude_koszty.py:/app/claude_koszty.py:ro", f.read())

    def test_bez_narzedzi_tekst_tylko_na_stdin(self):
        run, calls = self.run_(json.dumps({"is_error": False, "result": "{}", "total_cost_usd": 0.004}))
        self.assertEqual(u.wolaj("SYS", "<document>TAJNE</document>", run=run), ("{}", 0.004))
        argv, kw = calls[0]
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "")
        for flaga in ("-p", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flaga, argv)
        self.assertNotIn("TAJNE", " ".join(argv))
        self.assertEqual(kw["input"], "<document>TAJNE</document>")
        self.assertEqual(kw["env"]["CLAUDE_CODE_OAUTH_TOKEN"], "sk-ant-oat01-test")
        self.assertEqual(set(kw["env"]), {"PATH", "HOME", "CLAUDE_CODE_OAUTH_TOKEN", "DISABLE_AUTOUPDATER",
                                          "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"})
        self.assertFalse(any("ANTHROPIC_API_KEY" in k for k in kw["env"]))

    def test_bledy_to_claudeerror(self):
        for stdout, code in ((json.dumps({"is_error": True, "result": "Claude AI usage limit reached"}), 1),
                             ("Invalid API key", 1), (json.dumps({"is_error": False}), 0), ("[]", 0)):
            run, _ = self.run_(stdout, code)
            with self.assertRaises(u.ClaudeError, msg=stdout):
                u.wolaj("SYS", "x", run=run)

    def test_brak_tokenu(self):
        os.remove(self.token)
        run, calls = self.run_("{}")
        with self.assertRaises(u.ClaudeError):
            u.wolaj("SYS", "x", run=run)
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
