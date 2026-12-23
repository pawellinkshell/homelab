#!/usr/bin/env python3
"""Unit tests for ocr_ai.py (HOM-167): python3 .ai/modules/paperless/kod/terminy/test_ocr_ai.py
Claude, Paperless and pdftoppm are fakes; no live calls."""
import base64
import datetime
import json
import os
import subprocess
import tempfile
import unittest

from test_terminy import FakeApi, doc, t  # noqa: F401  (also registers module terminy)

import ocr_ai as o
import uzupelnij as u

DZIS = datetime.date(2026, 11, 12)
TAGI = {"ocr-ai": 70, "ocr-ai-gotowe": 71, "notatki": 72, "do-claude": 50, "uzupełnione-claude": 51,
        "do-decyzji": 52}
JPG = b"\xff\xd8\xff\xe0" + b"j" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"p" * 100
PDF = b"%PDF-1.7\n" + b"x" * 100


class Claude:
    """Fake image call: returns the given answers in order, 0.02 USD each."""

    def __init__(self, *odpowiedzi):
        self.odpowiedzi = list(odpowiedzi)
        self.wywolania = []

    def __call__(self, system, tresc):
        self.wywolania.append(json.loads(tresc))
        x = self.odpowiedzi.pop(0)
        if isinstance(x, Exception):
            raise x
        return x, 0.02


class Api(FakeApi):
    def __call__(self, metoda, sciezka, body=None):
        if metoda == "GET" and "fields=id,content" in sciezka:
            return {"id": int(sciezka.split("/")[3]), "content": self.docs[int(sciezka.split("/")[3])]["content"]}
        return super().__call__(metoda, sciezka, body)


def pobierz_z(pliki):
    def pobierz(i):
        x = pliki[i]
        if isinstance(x, Exception):
            raise x
        return x
    return pobierz


def strony_ok(dane):
    return [("image/jpeg", JPG)], False


class Strony(unittest.TestCase):
    def test_rodzaj(self):
        self.assertEqual([o.rodzaj(x) for x in (PDF, JPG, PNG, b"GIF89a..", b"RIFF1234WEBPVP8 ", b"PK\x03\x04")],
                         ["application/pdf", "image/jpeg", "image/png", "image/gif", "image/webp", None])

    def test_obraz_idzie_bez_zmian(self):
        self.assertEqual(o.strony(PNG, run=None), ([("image/png", PNG)], False))

    def test_za_duzy_obraz_i_zly_format(self):
        with self.assertRaises(o.StronyError):
            o.strony(b"\xff\xd8\xff" + b"x" * o.MAX_OBRAZ)
        with self.assertRaises(o.StronyError):
            o.strony(b"PK\x03\x04zip")

    def pdftoppm(self, n, kod=0):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            prefiks = argv[-1]
            for i in range(1, n + 1):
                with open(f"{prefiks}-{i:02d}.jpg", "wb") as f:
                    f.write(JPG + bytes([i]))
            return subprocess.CompletedProcess(argv, kod, "", "zły PDF" if kod else "")
        return run, calls

    def test_pdf_na_strony_w_kolejnosci(self):
        run, calls = self.pdftoppm(3)
        obrazy, uciete = o.strony(PDF, run=run)
        self.assertEqual([b[-1] for _, b in obrazy], [1, 2, 3])
        self.assertFalse(uciete)
        argv = calls[0]
        self.assertEqual(argv[0], "pdftoppm")
        self.assertEqual(argv[argv.index("-l") + 1], str(o.MAX_STRON + 1))
        self.assertEqual(argv[argv.index("-scale-to") + 1], str(o.BOK))

    def test_pdf_dluzszy_niz_limit_jest_uciety(self):
        run, _ = self.pdftoppm(o.MAX_STRON + 1)
        obrazy, uciete = o.strony(PDF, run=run)
        self.assertEqual((len(obrazy), uciete), (o.MAX_STRON, True))

    def test_blad_pdftoppm(self):
        run, _ = self.pdftoppm(0, kod=1)
        with self.assertRaises(o.StronyError):
            o.strony(PDF, run=run)


class Tekst(unittest.TestCase):
    def test_czyszczenie(self):
        self.assertEqual(o.tekst("```text\nZakupy:\r\n- mleko\x07\n```"), "Zakupy:\n- mleko")
        with self.assertRaises(ValueError):
            o.tekst(" \n ")
        self.assertEqual(len(o.tekst("a" * (o.MAX_TEKST + 10))), o.MAX_TEKST)

    def test_nowa_tresc_trzyma_tesseract(self):
        n = o.nowa_tresc("Zakvpy m1eko", "Zakupy: mleko")
        self.assertEqual(n, f"Zakupy: mleko\n\n{o.ZNACZNIK}\nZakvpy m1eko")
        # second pass: only the Claude part changes
        self.assertEqual(o.nowa_tresc(n, "Zakupy: mleko, chleb"), f"Zakupy: mleko, chleb\n\n{o.ZNACZNIK}\nZakvpy m1eko")
        self.assertEqual(o.nowa_tresc("", "Notatka"), "Notatka")
        self.assertEqual(o.nowa_tresc("", o.BRAK_TEKSTU), o.BRAK_TEKSTU)
        self.assertEqual(o.nowa_tresc("szum", o.BRAK_TEKSTU), f"{o.ZNACZNIK}\nszum")

    def test_notatka(self):
        self.assertIn("1 strona)", o.notatka("x", 1, False, DZIS))
        self.assertIn("3 strony)", o.notatka("x", 3, False, DZIS))
        self.assertIn(f"tylko pierwsze {o.MAX_STRON}", o.notatka("x", 5, True, DZIS))

    def test_wiadomosc_obrazy_i_nazwa_jako_dane(self):
        w = json.loads(o.wiadomosc({"original_file_name": "IMG_0001.HEIC"}, [("image/jpeg", JPG), ("image/png", PNG)]))
        self.assertEqual((w["type"], w["message"]["role"]), ("user", "user"))
        c = w["message"]["content"]
        self.assertIn("IMG_0001.HEIC", c[0]["text"])
        self.assertEqual([(x["source"]["media_type"], base64.b64decode(x["source"]["data"])) for x in c[1:]],
                         [("image/jpeg", JPG), ("image/png", PNG)])


class Przebieg(unittest.TestCase):
    def setUp(self):
        self.stary_limit = u.LIMIT
        self.addCleanup(setattr, u, "LIMIT", self.stary_limit)

    def test_zapis_tresci_notatki_i_tagu(self):
        api = Api([doc(1, "Zakvpy", tags=[70, 72], plik="IMG_0001.HEIC")], TAGI)
        stan, wsp = {}, {"wywolania": 4}
        w = o.przebieg(True, DZIS, api, Claude("Zakupy: mleko"), pobierz_z({1: JPG}), stan=stan, wspolny=wsp)
        self.assertEqual(w[0]["blad"], None)
        i, body = api.patches[0]
        self.assertEqual((i, body["tags"]), (1, [71, 72]))
        self.assertTrue(body["content"].startswith("Zakupy: mleko\n\n" + o.ZNACZNIK))
        self.assertIn("Tekst rozpoznany przez Claude", api.notes[0][1])
        self.assertIn("Zakupy: mleko", api.notes[0][1])
        self.assertEqual((wsp["wywolania"], stan["dokumenty"], round(stan["koszt"], 2)), (5, 1, 0.02))
        # HOM-2010: a call without a cost is unknown in the row, the day and the comparison text
        stan, api = {}, Api([doc(1, "Zakvpy", tags=[70])], TAGI)
        w = o.przebieg(False, DZIS, api, lambda s, t: ("Zakupy", None), pobierz_z({1: JPG}), stan=stan, wspolny=wsp)
        self.assertEqual((w[0]["koszt"], u.state_cost(stan)), (None, {"koszt": None, "calls_without_cost": 1}))
        self.assertIn("nieznany (wywołania bez kosztu: 1)", o.raport_porownania(w))

    def test_bez_zapisu_nic_nie_zmienia(self):
        api = Api([doc(1, "Zakvpy", tags=[70])], TAGI)
        wsp = {"wywolania": 0}
        w = o.przebieg(False, DZIS, api, Claude("Zakupy"), pobierz_z({1: JPG}), stan={}, wspolny=wsp)
        self.assertEqual((api.patches, api.notes, w[0]["tekst"], w[0]["tesseract"]), ([], [], "Zakupy", "Zakvpy"))
        self.assertEqual(wsp["wywolania"], 1)   # the comparison still uses the shared limit

    def test_wspolny_limit_dzienny(self):
        u.LIMIT = 2
        api = Api([doc(i, "x", tags=[70]) for i in (1, 2, 3)], TAGI)
        wsp = {"wywolania": 1}
        claude = Claude("a", "b")
        o.przebieg(True, DZIS, api, claude, pobierz_z({1: JPG, 2: JPG, 3: JPG}), stan={}, wspolny=wsp)
        self.assertEqual((len(claude.wywolania), wsp["wywolania"], [i for i, _ in api.patches]), (1, 2, [1]))

    def test_blad_claude_konczy_przebieg_bez_proby(self):
        api = Api([doc(1, "x", tags=[70]), doc(2, "y", tags=[70])], TAGI)
        stan, wsp = {}, {"wywolania": 0}
        w = o.przebieg(True, DZIS, api, Claude(u.ClaudeError("usage limit")), pobierz_z({1: JPG, 2: JPG}),
                       stan=stan, wspolny=wsp)
        self.assertEqual((len(w), stan["proby"], wsp["wywolania"], api.patches), (1, {}, 1, []))
        self.assertIn("usage limit", w[0]["blad"])

    def test_zle_strony_i_odpowiedz_licza_proby(self):
        api = Api([doc(1, "x", tags=[70]), doc(2, "y", tags=[70])], TAGI)
        stan, wsp = {}, {"wywolania": 0}
        for _ in range(o.MAX_PROB):
            o.przebieg(True, DZIS, api, Claude("  "), pobierz_z({1: b"PK\x03\x04", 2: JPG}), stan=stan, wspolny=wsp)
        self.assertEqual(stan["proby"], {"1": o.MAX_PROB, "2": o.MAX_PROB})
        claude = Claude()
        self.assertEqual(o.przebieg(True, DZIS, api, claude, pobierz_z({}), stan=stan, wspolny=wsp), [])
        self.assertEqual(claude.wywolania, [])
        self.assertEqual(wsp["wywolania"], o.MAX_PROB)   # pages failed before any call for doc 1

    def test_odmowa_zapisu_bez_notatki(self):
        api = Api([doc(1, "x", tags=[70])], TAGI)
        api.odmowa.add(1)
        stan = {}
        w = o.przebieg(True, DZIS, api, Claude("tekst"), pobierz_z({1: JPG}), stan=stan, wspolny={})
        self.assertEqual((api.notes, stan["proby"], w[0]["blad"]), ([], {"1": 1}, "zapis dokumentu #1: HTTP 403"))

    def test_brak_tagow(self):
        with self.assertRaises(RuntimeError):
            o.przebieg(True, DZIS, Api([], {"do-claude": 50}), Claude(), pobierz_z({}), stan={}, wspolny={})


class Krok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.stare = (t.STAN, o.WLACZONE, u.WLACZONE)
        t.STAN = self.tmp.name
        self.addCleanup(self.przywroc)
        self.now = datetime.datetime(2026, 11, 12, 9).timestamp()

    def przywroc(self):
        t.STAN, o.WLACZONE, u.WLACZONE = self.stare

    def test_wylaczony_nie_wola(self):
        o.WLACZONE = False
        claude = Claude()
        s = o.krok(self.now, Api([doc(1, "x", tags=[70])], TAGI), claude, pobierz_z({}), strony_ok)
        self.assertEqual((s["wlaczone"], s["czeka"], s["blad"], claude.wywolania), (False, 1, None, []))

    def test_licznik_wspolny_z_krokiem_claude(self):
        o.WLACZONE = True
        t.zapisz_json(os.path.join(self.tmp.name, u.STAN_PLIK), {"dzien": "2026-11-12", "wywolania": 7, "koszt": 0.1})
        api = Api([doc(1, "x", tags=[70])], TAGI)
        s = o.krok(self.now, api, Claude("Notatka"), pobierz_z({1: JPG}), strony_ok)
        self.assertEqual((s["dokumenty"], s["wywolania"], s["czeka"], s["blad"]), (1, 8, 0, None))
        zapisany = t.wczytaj_json(os.path.join(self.tmp.name, u.STAN_PLIK))
        self.assertEqual((zapisany["wywolania"], zapisany["koszt"]), (8, 0.1))
        self.assertEqual(u.wczytaj_stan(DZIS)["wywolania"], 8)

    def test_terminy_wola_ocr_przed_claude(self):
        o.WLACZONE, u.WLACZONE = False, False
        api = Api([doc(1, "x", tags=[70], typ=7, kor=3)], TAGI)
        s = t.krok(self.now, api)
        self.assertEqual((s["ocr_ai"]["czeka"], s["ocr_ai"]["wlaczone"], s["blad"]), (1, False, None))


class Wywolanie(unittest.TestCase):
    """wolaj(): images on stdin as stream-json, the same token, flags and env as uzupelnij."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        token = os.path.join(self.tmp.name, "claude")
        with open(token, "w") as f:
            f.write("sk-ant-oat01-test\n")
        stary = u.TOKEN_PLIK
        u.TOKEN_PLIK = token
        self.addCleanup(setattr, u, "TOKEN_PLIK", stary)

    def run_(self, stdout, code=0):
        calls = []

        def run(argv, **kw):
            calls.append((argv, kw))
            return subprocess.CompletedProcess(argv, code, stdout, "err")
        return run, calls

    def test_strumien_bez_narzedzi(self):
        out = "\n".join(json.dumps(x) for x in (
            {"type": "system", "subtype": "init"}, {"type": "assistant", "message": {}},
            {"type": "result", "subtype": "success", "is_error": False, "result": "Zakupy", "total_cost_usd": 0.01}))
        run, calls = self.run_(out)
        wejscie = o.wiadomosc({}, [("image/jpeg", JPG)])
        self.assertEqual(o.wolaj("SYS", wejscie, run=run), ("Zakupy", 0.01))
        argv, kw = calls[0]
        for flaga, wartosc in (("--input-format", "stream-json"), ("--output-format", "stream-json"),
                               ("--tools", ""), ("--setting-sources", ""), ("--model", o.MODEL)):
            self.assertEqual(argv[argv.index(flaga) + 1], wartosc)
        for flaga in ("-p", "--verbose", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flaga, argv)
        self.assertEqual(kw["input"], wejscie)
        self.assertNotIn(base64.b64encode(JPG).decode(), " ".join(argv))
        self.assertEqual(set(kw["env"]), {"PATH", "HOME", "CLAUDE_CODE_OAUTH_TOKEN", "DISABLE_AUTOUPDATER",
                                          "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"})

    def test_bledy(self):
        for stdout in (json.dumps({"type": "result", "is_error": True, "result": "Claude AI usage limit reached"}),
                       "Invalid API key", json.dumps({"type": "assistant"}), ""):
            run, _ = self.run_(stdout, 1)
            with self.assertRaises(u.ClaudeError, msg=stdout):
                o.wolaj("SYS", "x", run=run)


if __name__ == "__main__":
    unittest.main()
