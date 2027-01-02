#!/usr/bin/env python3
"""Unit tests for terminy.py (HOM-163): python3 .ai/modules/paperless/kod/terminy/test_terminy.py
All document texts are made up."""
import datetime
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("terminy", os.path.join(HERE, "terminy.py"))
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
sys.modules["terminy"] = t   # uzupelnij.py imports terminy: the same module, as in the container
sys.path.insert(0, HERE)
WIRING = os.path.join(HERE, "..", "..", "..", "..", "domains", "_spiecie", "paperless")
sys.path.insert(0, os.path.join(WIRING, "terminy"))   # claude_koszty.py (HOM-2185)

D = datetime.date
DZIS = D(2026, 11, 12)


def ocen(tekst, **kw):
    return t.ocen(tekst, DZIS, **kw)


class Daty(unittest.TestCase):
    def test_formaty(self):
        for s in ("2026-09-25", "2026.09.25", "2026/09/25", "25.09.2026", "25-09-2026", "25/09/2026",
                  "25. 09. 2026", "25 września 2026"):
            self.assertEqual(t.data(s), D(2026, 9, 25), s)

    def test_zle_daty(self):
        for s in ("31.02.2026", "25.13.2026", "25 wrzesień 2026", "01.01.1999", "abc"):
            self.assertIsNone(t.data(s), s)

    def test_kwoty(self):
        self.assertEqual(t.kwota("1 234,56"), "1234.56")
        self.assertEqual(t.kwota("1.234,56"), "1234.56")
        self.assertEqual(t.kwota("20.00"), "20.00")
        self.assertEqual(t.kwota("410,00"), "410.00")

    def test_najblizsza(self):
        daty = [D(2026, 10, 1), D(2026, 12, 1), D(2027, 1, 1)]
        self.assertEqual(t.najblizsza(daty, DZIS), D(2026, 12, 1))
        self.assertEqual(t.najblizsza(daty[:1], DZIS), D(2026, 10, 1))


class Reguly(unittest.TestCase):
    def test_polisa_okres_od_do(self):
        w = ocen("POLISA nr 123\nOkres ubezpieczenia od 2026-09-20 00:00 do 2027-09-19 24:00\n"
                 "RAZEM DO ZAPŁATY 410,00\n")
        self.assertEqual((w["termin"], w["akcja"], w["kwota"], w["regula"], w["archiwalny"]),
                         (D(2027, 9, 19), "odnowić", "410.00", "polisa", False))

    def test_polisa_dwujezyczna_i_koniec_okresu(self):
        w = ocen("OKRES UBEZPIECZENIA / POLICY PERIOD PODRÓŻY / TRAVEL od / from: 2027-01-08 godz. 00:00 "
                 "do / to: 2027-01-20 godz. 23:59\nŁączna składka do zapłaty / Total premium to be paid: 20.00 zł")
        self.assertEqual((w["termin"], w["kwota"]), (D(2027, 1, 20), "20.00"))
        w = ocen("Początek okresu ubezpieczenia: 26.09.2026 Koniec okresu ubezpieczenia: 25.09.2027")
        self.assertEqual((w["termin"], w["regula"]), (D(2027, 9, 25), "polisa"))
        w = ocen("Okres ubezpieczenia: 06.07.2026 - 05.07.2027")
        self.assertEqual(w["termin"], D(2027, 7, 5))

    def test_polisa_stara_jest_archiwalna(self):
        w = ocen("OKRES UBEZPIECZENIA od 06.07.2024 do 05.07.2025")
        self.assertEqual((w["termin"], w["archiwalny"]), (D(2025, 7, 5), True))

    def test_oferta_przed_polisa(self):
        w = ocen("Poniższa oferta ważna do dnia 2026-12-01 23:59. Oferta jest wznowieniem polisy.\n"
                 "Okres ubezpieczenia od 2026-12-05 do 2027-12-04")
        self.assertEqual((w["termin"], w["akcja"], w["regula"]), (D(2026, 12, 1), "odnowić", "oferta"))
        w = ocen("Oferta ważna do: 30.11.2026 na dostawę okien")
        self.assertEqual((w["akcja"], w["kwota"]), ("sprawdzić", None))

    def test_termin_platnosci(self):
        w = ocen("FAKTURA VAT 7/2026\nTermin płatności: 2026-11-30\nRazem do zapłaty: 1 234,56 zł")
        self.assertEqual((w["termin"], w["akcja"], w["kwota"], w["regula"]),
                         (D(2026, 11, 30), "opłacić", "1234.56", "płatność"))
        w = ocen("Forma płatności: przelew. Płatna do dnia: 20 listopada 2026 r.")
        self.assertEqual(w["termin"], D(2026, 11, 20))

    def test_platnosc_z_kilku_dat_bierze_najblizsza(self):
        w = ocen("TERMINY PŁATNOŚCI SKŁADKI\nTermin płatności raty 1 435,20 PLN 26.09.2026\n"
                 "Termin płatności raty 2 435,20 PLN 26.03.2027")
        self.assertEqual(w["termin"], D(2027, 3, 26))

    def test_platnosc_data_tylko_w_tym_samym_zdaniu(self):
        self.assertIsNone(ocen("Termin płatności: przelew 14 dni. Data sprzedaży 01.12.2026"))

    def test_umowa_obowiazuje_od_do(self):
        w = ocen("Umowa obowiązuje od dnia 01.01.2026 r. do dnia 31.12.2026 r.")
        self.assertEqual((w["termin"], w["regula"]), (D(2026, 12, 31), "umowa"))

    def test_ogolne_warunki_umowy_nie_pasuja(self):
        for s in ("Wypłata z kredytu musi nastąpić przed terminem płatności pierwszej raty kapitałowo-odsetkowej.",
                  "Odpowiedź na reklamację zostanie wysłana w terminie 30 dni od dnia jej otrzymania.",
                  "Kredytobiorca nie jest zobowiązany do zapłaty prowizji.",
                  "OKRESY PRZERW W OPŁACANIU SKŁADEK: Od dnia Do dnia Rodzaj świadczenia",
                  "Okres rozliczeniowy od dnia 01.10.2026 do dnia 31.10.2026"):
            self.assertIsNone(ocen(s), s)

    def test_wezwanie_z_data(self):
        w = ocen("WEZWANIE DO ZAPŁATY\nWzywamy do uregulowania zaległości w kwocie do zapłaty 250,00 zł "
                 "w terminie do dnia 25.11.2026 r.")
        self.assertEqual((w["termin"], w["akcja"], w["kwota"], w["regula"]),
                         (D(2026, 11, 25), "opłacić", "250.00", "wezwanie"))

    def test_wezwanie_dni_liczone_od_dodania(self):
        w = ocen("Przedsądowe wezwanie do zapłaty\nProsimy o spłatę zaległości w terminie 14 dni od otrzymania pisma.",
                 dodano=D(2026, 11, 10))
        self.assertEqual((w["termin"], w["akcja"]), (D(2026, 11, 24), "opłacić"))

    def test_wezwanie_tylko_w_naglowku(self):
        s = "UMOWA KREDYTU\n" + "x" * 1200 + "\nBank wysyła wezwanie do zapłaty. Spłata w terminie 14 dni roboczych."
        self.assertIsNone(ocen(s))

    def test_harmonogram_z_numerami(self):
        s = ("Harmonogram spłaty rat\nNumer raty Data spłaty Kapitał Odsetki Kwota do zapłaty\n"
             "1 2026-10-13 40,00 PLN 0,00 PLN 40,00 PLN\n2 2026-11-13 40,00 PLN 0,00 PLN 40,00 PLN\n"
             "3 2026-12-13 38,50 PLN 1,50 PLN 40,00 PLN\n")
        w = ocen(s)
        self.assertEqual((w["termin"], w["akcja"], w["kwota"], w["regula"]),
                         (D(2026, 11, 13), "opłacić", "40.00", "harmonogram"))

    def test_harmonogram_rata_w_dowolnej_kolumnie(self):
        s = ("L.P. TERMIN SPŁATY ŁĄCZNA KWOTA RATY KAPITAŁ ODSETKI SALDO\n"
             "1 2026.11.27 600.25 550.00 50.25 15 450.00\n\n2 2026.12.28 600.25 555.00 45.25 14 895.00\n")
        w = ocen(s)
        self.assertEqual((w["termin"], w["kwota"]), (D(2026, 11, 27), "600.25"))
        s = ("Dzień spłaty Kapitał Odsetki Rata Pozostałe zadłużenie\n"
             "2026/11/15 500,00 2 500,00 3 000,00 400 000,00\n2026/12/15 505,00 2 495,00 3 000,00 399 495,00\n")
        w = ocen(s)
        self.assertEqual((w["termin"], w["kwota"]), (D(2026, 11, 15), "3000.00"))

    def test_harmonogram_wymaga_naglowka_i_dwoch_wierszy(self):
        self.assertIsNone(ocen("Zestawienie\n2026-11-13 40,00 0,00 40,00\n2026-12-13 40,00 0,00 40,00\n"))
        self.assertIsNone(ocen("Harmonogram\n2026-11-13 40,00 0,00 40,00\n"))

    def test_rata_z_wiersza(self):
        self.assertEqual(t.rata_z_wiersza(["40.00", "0.00", "40.00"]), "40.00")
        self.assertEqual(t.rata_z_wiersza(["2000.50", "800.00", "1200.50", "450000.00"]), "2000.50")
        self.assertIsNone(t.rata_z_wiersza(["10.00", "20.00"]))
        self.assertIsNone(t.rata_z_wiersza(["0.00", "0.00", "0.00", "500.00"]))

    def test_umowa(self):
        w = ocen("Umowa została zawarta na czas określony do dnia 31.12.2026 r. Okres wypowiedzenia: 1 miesiąc.")
        self.assertEqual((w["termin"], w["akcja"], w["regula"]), (D(2026, 12, 31), "wypowiedzieć", "umowa"))
        w = ocen("Gwarancja obowiązuje do 15.01.2027.")
        self.assertEqual((w["termin"], w["akcja"]), (D(2027, 1, 15), "sprawdzić"))

    def test_przyklad_w_tekscie_to_nie_termin(self):
        self.assertIsNone(ocen("Przykład\nJeśli Karta jest ważna do „09/23”, oznacza to, że jest ważna do 30.09.2023 roku."))

    def test_do_dnia_akcja_z_kontekstu(self):
        w = ocen("Prosimy o dostarczenie zaświadczenia do dnia 30.11.2026.")
        self.assertEqual((w["termin"], w["akcja"], w["regula"]), (D(2026, 11, 30), "odpowiedzieć", "do dnia"))
        w = ocen("Należność prosimy wpłacić najpóźniej do 01.12.2026. Do zapłaty: 99,00 zł")
        self.assertEqual((w["akcja"], w["kwota"]), ("opłacić", "99.00"))
        w = ocen("Legitymacja: do dnia 05.12.2026")
        self.assertEqual(w["akcja"], "sprawdzić")

    def test_do_dnia_pomija_wyciagi(self):
        s = "Prosimy o wpłatę do dnia 30.11.2026."
        self.assertIsNone(ocen(s, typ="Wyciąg bankowy"))
        self.assertIsNotNone(ocen(s, typ="Umowa"))

    def test_kwota_nie_z_daty(self):
        w = ocen("Do zapłaty do dnia 25.11.2026 kwota 123,45 zł")
        self.assertEqual((w["termin"], w["kwota"]), (D(2026, 11, 25), "123.45"))
        w = ocen("Termin płatności: 25.11.2026\nDo zapłaty do 25.11.2026: 123,45 zł")
        self.assertEqual((w["termin"], w["kwota"]), (D(2026, 11, 25), "123.45"))
        self.assertIsNone(t.kwota_do_zaplaty("Do zapłaty do dnia 25.11.2026."))
        self.assertIsNone(t.kwota_do_zaplaty("Do zapłaty: 2026-11-25"))
        self.assertEqual(t.kwota_do_zaplaty("Do zapłaty: 1 234,56 zł"), "1234.56")

    def test_kwota_w_obcej_walucie(self):
        # WF-06 (HOM-532): 49,90 EUR is not PLN49.90 in the field
        self.assertEqual(t.kwota_do_zaplaty("Do zapłaty: 49,90 EUR"), "EUR49.90")
        self.assertEqual(t.kwota_do_zaplaty("Do zapłaty: € 49,90"), "EUR49.90")
        self.assertEqual(t.kwota_do_zaplaty("Do zapłaty 49,90 PLN"), "49.90")
        self.assertEqual(t.kwota_do_zaplaty("Do zapłaty 49,90"), "49.90")       # no currency = PLN
        self.assertEqual((t.waluta("40,00 CHF 0,00 CHF"), t.waluta("12 zł"), t.waluta("12,00")), ("CHF", "PLN", None))
        self.assertEqual((t.pole_kwoty("49.90"), t.pole_kwoty("EUR49.90")), ("PLN49.90", "EUR49.90"))
        self.assertEqual((t.waluta("120 SEK"), t.waluta("$12")), ("SEK", "USD"))
        self.assertEqual(t._zl(t.pole_kwoty("EUR1234.50")), "1 234,50 EUR")
        w = ocen("Termin płatności: 25.11.2026\nDo zapłaty: 49,90 EUR")
        self.assertEqual(w["kwota"], "EUR49.90")

    def test_kwota_nie_z_dlugiej_umowy(self):
        s = "Termin płatności: 2026-11-30\nCałkowita kwota do zapłaty wynosi 12.999,00 zł.\n" + "x" * 9000
        self.assertIsNone(ocen(s)["kwota"])

    def test_kategorie(self):
        self.assertEqual(t.kategorie("Polisa nr 5. Termin płatności raty: jutro"), ["polisa", "rata", "płatność"])
        self.assertEqual(t.kategorie("pismo", typ="Polisa"), ["polisa"])
        self.assertEqual(t.kategorie("Wezwanie do zapłaty"), ["wezwanie", "płatność"])


class FakeApi:
    """Paperless API double: custom fields, document types, documents with content."""

    def __init__(self, docs, tagi=None, korespondenci=None):
        self.docs = {d["id"]: d for d in docs}
        self.tagi = tagi or {}                    # name -> id
        self.korespondenci = korespondenci or {}  # name -> id
        self.patches, self.notes, self.posts = [], [], []
        self.odmowa = set()   # document ids whose PATCH is refused

    def __call__(self, metoda, sciezka, body=None):
        if metoda == "PATCH":
            i = int(sciezka.split("/")[3])
            if i in self.odmowa:
                raise t.urllib.error.HTTPError(sciezka, 403, "Forbidden", None, None)
            self.patches.append((i, body))
            self.docs[i].update(body)
            return {}
        if metoda == "POST" and sciezka.endswith("/notes/"):
            self.notes.append((int(sciezka.split("/")[3]), body["note"]))
            return {}
        if metoda == "POST" and sciezka == "/api/correspondents/":
            self.posts.append(body)
            self.korespondenci[body["name"]] = 100 + len(self.korespondenci)
            return {"id": self.korespondenci[body["name"]]}
        if sciezka.startswith("/api/tags/"):
            return {"next": None, "results": [{"id": i, "name": n} for n, i in self.tagi.items()]}
        if sciezka.startswith("/api/correspondents/"):
            return {"next": None, "results": [{"id": i, "name": n} for n, i in self.korespondenci.items()]}
        if sciezka.startswith("/api/custom_fields/"):
            return {"next": None, "results": [
                {"id": 1, "name": "Termin", "extra_data": {}},
                {"id": 2, "name": "Akcja", "extra_data": {"select_options": [
                    {"id": a[:4], "label": a} for a in t.AKCJE]}},
                {"id": 3, "name": "Kwota", "extra_data": {}},
                {"id": 4, "name": "Załatwione", "extra_data": {}},
                {"id": 9, "name": "Inne", "extra_data": {}}]}
        if sciezka.startswith("/api/document_types/"):
            return {"next": None, "results": [{"id": 7, "name": "Wyciąg bankowy"}]}
        if sciezka.startswith("/api/documents/?"):
            if "page=2" in sciezka:
                return {"next": None, "results": []}
            docs = self.docs.values()
            m = t.re.search(r"tags__id__all=(\d+)", sciezka)
            if m:
                docs = [d for d in docs if int(m.group(1)) in (d.get("tags") or [])]
            return {"next": "http://inny-host:8000/api/documents/?page=2", "results": [
                {k: v for k, v in d.items() if k != "content"} for d in docs]}
        i = int(sciezka.split("/")[3])
        return {"id": i, "content": self.docs[i]["content"]}


def doc(i, content, fields=None, typ=None, title=None, added="2026-11-11T10:00:00+01:00",
        tags=None, kor=None, plik=None):
    return {"id": i, "title": title or f"dokument {i}", "added": added, "document_type": typ,
            "correspondent": kor, "tags": tags or [], "original_file_name": plik,
            "custom_fields": fields or [], "content": content}


TAGI = {"do-claude": 50, "uzupełnione-claude": 51, "do-decyzji": 52, "finanse": 60, "auto": 61}


FAKTURA = "Termin płatności: 2026-11-30\nDo zapłaty: 100,00 zł"


class Przebieg(unittest.TestCase):
    def test_zapisuje_pola_i_nie_wraca_do_dokumentu(self):
        api = FakeApi([doc(1, FAKTURA), doc(2, "list bez dat", typ=7, kor=3), doc(3, "")])
        znane = set()
        docs, wyniki = t.przebieg(True, DZIS, api, znane)
        self.assertEqual(len(docs), 3)
        self.assertEqual(api.patches, [(1, {"custom_fields": [
            {"field": 1, "value": "2026-11-30"}, {"field": 2, "value": "opła"},
            {"field": 3, "value": "PLN100.00"}, {"field": 4, "value": False}]})])
        self.assertEqual(znane, {1, 2})  # 3 has no text yet: read again next pass
        self.assertEqual([w["zapisano"] for w in wyniki], [True, False])
        api.patches.clear()
        _, wyniki = t.przebieg(True, DZIS, api, znane)
        self.assertEqual((api.patches, wyniki), ([], []))

    def test_raport_niczego_nie_zmienia(self):
        api = FakeApi([doc(1, FAKTURA)])
        znane = set()
        _, wyniki = t.przebieg(False, DZIS, api, znane)
        self.assertEqual((api.patches, znane), ([], set()))
        self.assertEqual(wyniki[0]["wynik"]["termin"], D(2026, 11, 30))
        self.assertIn("reguła „płatność”: 1", t.raport(wyniki, [1]))

    def test_termin_wlasciciela_zostaje(self):
        api = FakeApi([doc(1, FAKTURA, [{"field": 1, "value": "2027-01-01"}])])
        _, wyniki = t.przebieg(True, DZIS, api)
        self.assertEqual((api.patches, wyniki), ([], []))

    def test_inne_pola_zostaja_a_puste_sa_uzupelniane(self):
        api = FakeApi([doc(1, FAKTURA, [{"field": 9, "value": "x"}, {"field": 2, "value": "spra"},
                                        {"field": 3, "value": None}])])
        t.przebieg(True, DZIS, api)
        self.assertEqual(api.patches[0][1]["custom_fields"], [
            {"field": 9, "value": "x"}, {"field": 2, "value": "spra"}, {"field": 3, "value": "PLN100.00"},
            {"field": 1, "value": "2026-11-30"}, {"field": 4, "value": False}])

    def test_archiwalny_od_razu_zalatwiony(self):
        api = FakeApi([doc(1, "Termin płatności: 2024-01-15")])
        t.przebieg(True, DZIS, api)
        self.assertIn({"field": 4, "value": True}, api.patches[0][1]["custom_fields"])

    def test_typ_dokumentu_trafia_do_regul(self):
        api = FakeApi([doc(1, "Prosimy o wpłatę do dnia 30.11.2026.", typ=7)])
        _, wyniki = t.przebieg(True, DZIS, api)
        self.assertIsNone(wyniki[0]["wynik"])

    def test_brak_pol_to_blad(self):
        with self.assertRaises(RuntimeError):
            t.pola(lambda m, s, b=None: {"next": None, "results": []})


class TagDoClaude(unittest.TestCase):
    def test_tag_gdy_regula_nic_nie_znalazla_albo_brak_opisu(self):
        api = FakeApi([doc(1, "Harmonogram spłat, rata kredytu", typ=7, kor=3),   # kind, no deadline
                       doc(2, "zwykły list", typ=7, kor=3),                       # nothing missing
                       doc(3, "zwykły list", kor=3),                              # no type
                       doc(4, FAKTURA, typ=7, kor=3),                             # rules found it
                       doc(5, "rata kredytu", typ=7, kor=3, tags=[51])], TAGI)    # Claude already read it
        _, wyniki = t.przebieg(True, DZIS, api)
        self.assertEqual({w["id"]: w["do_claude"] for w in wyniki}, {1: True, 2: False, 3: True, 4: False, 5: False})
        self.assertEqual(api.docs[1]["tags"], [50])
        self.assertEqual(api.docs[4].get("tags"), [])
        self.assertNotIn("tags", dict(api.patches)[4])

    def test_raport_liczy_bez_zapisu(self):
        api = FakeApi([doc(1, "rata kredytu", typ=7, kor=3)], TAGI)
        docs, wyniki = t.przebieg(False, DZIS, api)
        self.assertEqual(api.patches, [])
        self.assertIn("Dostaną tag do-claude (HOM-166): 1", t.raport(wyniki, docs))

    def test_bez_tagu_w_paperless_nic_nie_oznacza(self):
        api = FakeApi([doc(1, "rata kredytu")])
        _, wyniki = t.przebieg(True, DZIS, api)
        self.assertEqual((api.patches, wyniki[0]["do_claude"]), ([], False))

    def test_bez_tagu_dokument_wraca_po_schemacie(self):
        # deploy before terminy-schemat.py (HOM-215): the document must not be marked seen
        api = FakeApi([doc(1, "zwykły list"), doc(2, FAKTURA)])
        znane = set()
        t.przebieg(True, DZIS, api, znane)
        self.assertEqual(znane, {2})   # 2 got its Termin; 1 waits for the tag
        api.tagi = dict(TAGI)
        _, wyniki = t.przebieg(True, DZIS, api, znane)
        self.assertEqual([(w["id"], w["do_claude"]) for w in wyniki], [(1, True)])
        self.assertEqual(znane, {1, 2})


class Stan(unittest.TestCase):
    IDS = {"Termin": 1, "Akcja": 2, "Kwota": 3, "Załatwione": 4}
    OPCJE = {"opłacić": "o1", "odnowić": "o2"}

    def _doc(self, i, termin, akcja="o1", kwota=None, done=None):
        return {"id": i, "title": f"dok {i}", "custom_fields": [
            {"field": 1, "value": termin}, {"field": 2, "value": akcja}, {"field": 3, "value": kwota},
            {"field": 4, "value": done}]}

    def test_listy(self):
        docs = [self._doc(1, "2026-11-20", kwota="PLN1234.50"), self._doc(2, "2026-11-01", "o2"),
                self._doc(3, "2026-10-01", done=True), self._doc(4, "2027-06-01"),
                self._doc(5, "2026-11-12", done=False), {"id": 6, "title": "bez", "custom_fields": []}]
        s = t.stan(docs, self.IDS, self.OPCJE, DZIS)
        self.assertEqual((s["dokumenty"], s["z_terminem"]), (6, 5))
        self.assertEqual([p["id"] for p in s["najblizsze"]], [5, 1])
        self.assertEqual([p["id"] for p in s["po_terminie"]], [2])
        self.assertEqual(s["raport"], [
            "⏰ Dokumenty po terminie (1)",
            "• 01.11 (11 dni po terminie) — odnowić — dok 2",
            "",
            "📅 Terminy z dokumentów, 30 dni (2)",
            "• 12.11 (dziś) — opłacić — dok 5",
            "• 20.11 (za 8 dni) — opłacić 1 234,50 zł — dok 1"])

    def test_pusto(self):
        s = t.stan([], self.IDS, self.OPCJE, DZIS)
        self.assertEqual((s["najblizsze"], s["po_terminie"], s["raport"]), ([], [], []))

    def test_dluga_lista_jest_skracana(self):
        docs = [self._doc(i, "2026-11-20") for i in range(1, 10)]
        s = t.stan(docs, self.IDS, self.OPCJE, DZIS)
        self.assertEqual(s["raport"][-1], "… i 4 więcej")


class Krok(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(setattr, t, "STAN", t.STAN)
        t.STAN = self.tmp.name
        self.pub = os.path.join(self.tmp.name, "pub")
        os.mkdir(self.pub)
        self.addCleanup(setattr, t, "PUB_DIR", t.PUB_DIR)
        t.PUB_DIR = self.pub
        self.now = datetime.datetime(2026, 11, 12, 12, 0).timestamp()

    def _stan(self):
        with open(os.path.join(self.tmp.name, "terminy.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_pliki_stanu(self):
        api = FakeApi([doc(1, FAKTURA), doc(2, "nic", typ=7, kor=3)])
        s = t.krok(self.now, api)
        self.assertEqual((s["nowe"], s["blad"], s["z_terminem"], s["ts"]), (1, None, 1, self.now))
        self.assertEqual(self._stan()["najblizsze"][0]["id"], 1)
        self.assertEqual(t.wczytaj_znane(), {1, 2})
        self.assertEqual(t.krok(self.now + 600, api)["nowe"], 0)

    def test_odmowa_zapisu_jednego_dokumentu_nie_zatrzymuje_przebiegu(self):
        api = FakeApi([doc(1, FAKTURA), doc(2, FAKTURA)])
        api.odmowa = {1}
        s = t.krok(self.now, api)
        self.assertEqual((s["nowe"], s["ts"]), (1, self.now))
        self.assertEqual(s["blad"], "zapis dokumentu #1: HTTP 403 (błędów zapisu: 1)")
        self.assertEqual(t.wczytaj_znane(), {2})   # 1 is tried again
        api.odmowa = set()
        s = t.krok(self.now + 600, api)
        self.assertEqual((s["nowe"], s["blad"], t.wczytaj_znane()), (1, None, {1, 2}))

    def test_nowa_wersja_regul_czyta_od_nowa(self):
        t.zapisz_json(os.path.join(self.tmp.name, t.ZNANE_PLIK), {"wersja": t.WERSJA_REGUL - 1, "ids": [1, 2]})
        self.assertEqual(t.wczytaj_znane(), set())

    def test_blad_api_zostawia_poprzednie_listy(self):
        api = FakeApi([doc(1, FAKTURA)])
        t.krok(self.now, api)

        def zepsute(*a, **k):
            raise OSError("connection refused")
        s = t.krok(self.now + 600, zepsute)
        self.assertIn("OSError", s["blad"])
        self.assertEqual((s["ts"], len(s["najblizsze"])), (self.now, 1))

    def published(self):
        with open(os.path.join(self.pub, "summary.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_pass_publishes_and_a_failed_pass_keeps_the_old_date(self):
        api = FakeApi([doc(1, FAKTURA)])
        t.krok(self.now, api)
        first = self.published()
        self.assertEqual(os.listdir(self.pub), ["summary.json"])
        self.assertEqual(datetime.datetime.fromisoformat(first["generated_at"]).timestamp(), self.now)
        self.assertNotIn("error", first)

        def broken(*a, **k):
            raise OSError("connection refused: secret")
        t.krok(self.now + 600, broken)
        self.assertEqual(self.published(), {**first, "pairs": [
            [k, "błąd" if k == "Zapis" else v] for k, v in first["pairs"]], "error": "nie udał się ostatni przebieg"})
        t.krok(self.now + 1200, api)
        self.assertNotIn("error", self.published())

    def test_report_section(self):   # HOM-2144: the offer `raport-terminy`, read by the daily report
        t.krok(self.now, FakeApi([doc(1, FAKTURA)]))
        with open(os.path.join(self.tmp.name, "raport", "terminy.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), t.report_section(self._stan()))
        self.assertEqual(os.listdir(os.path.join(self.tmp.name, "raport")), ["terminy.json"])
        lines = ["⏰ Dokumenty po terminie (1)", "• 01.11 (11 dni po terminie) — odnowić — Polisa OC", "",
                 "📅 Terminy z dokumentów, 30 dni (1)", "• 20.11 (za 8 dni) — opłacić 99,00 zł — Faktura"]
        self.assertEqual(t.report_section({"ts": 5, "po_terminie": [{"id": 2}], "raport": lines}), {
            "schema": 1, "ts": 5, "max_age": 26 * 3600, "title": "Terminy z dokumentów", "lines": lines,
            "headers": [lines[0], lines[3]], "count": 1, "alert": "dokumenty po terminie"})
        self.assertEqual(t.report_section({})["ts"], 0)

    def test_a_publishing_error_does_not_stop_the_pass(self):
        t.PUB_DIR = os.path.join(self.tmp.name, "missing")
        with mock.patch("builtins.print") as out:
            self.assertEqual(t.krok(self.now, FakeApi([doc(1, FAKTURA)]))["ts"], self.now)
            t.publish({"ts": self.now, "najblizsze": None})
        self.assertEqual([c.args[0] for c in out.call_args_list],
                         ["summary.json: BŁĄD FileNotFoundError", "summary.json: BŁĄD KeyError"])


class Summary(unittest.TestCase):
    """The published summary.json (HOM-1994)."""
    LEAK = "Jan Kowalski"

    def state(self, **changed):
        item = {"id": 987654, "tytul": self.LEAK, "akcja": self.LEAK, "kwota": self.LEAK, "dni": 1}
        return {"ts": 1_800_000_000, "co_ile": 600, "blad": None, "dokumenty": 480, "z_terminem": 9, "nowe": 1,
                "najblizsze": [dict(item, termin="2027-01-20"), dict(item, termin="2027-01-25")],
                "po_terminie": [dict(item, termin="2026-12-01")] * 11, "raport": [self.LEAK],
                "daty": {"blad": None}, "ocr_ai": {"blad": None}, "claude": {"blad": None, "raport": [self.LEAK]},
                "paragony": {"wlaczone": True, "paragony": 12, "do_sprawdzenia": 1, "w_firefly": 5, "odczytane": 2,
                             "raport": [self.LEAK], "blad": None}, **changed}

    def test_only_allowed_fields_pass(self):
        """A1: titles, amounts, actions, ids, report lines and error texts never get out."""
        got = t.summary(self.state(blad=self.LEAK, blad_ts=1, sender=self.LEAK, daty={"blad": self.LEAK},
                                   claude={"blad": self.LEAK}, ocr_ai={"blad": self.LEAK}))
        self.assertEqual(set(got), {"schema", "pairs", "generated_at", "error"})
        self.assertEqual(got["pairs"], [
            ["W archiwum", "480"], ["Po terminie", "11"], ["W 30 dni", "2"], ["Najbliższy termin", "2027-01-20"],
            ["Zapis", "błąd"], ["Kroki z błędem", "daty, OCR, Claude"],
            ["Paragony", "12 · 1 do sprawdzenia · 5 w Firefly · dziś odczytane 2"]])
        for secret in (self.LEAK, "987654"):
            self.assertNotIn(secret, json.dumps(got, ensure_ascii=False))

    def test_step_and_write_errors_keep_the_counts(self):
        got = t.summary(self.state(blad="x", claude={"blad": "x"}))
        self.assertNotIn("error", got)
        self.assertEqual((dict(got["pairs"])["Zapis"], dict(got["pairs"])["Kroki z błędem"]), ("błąd", "Claude"))

    def test_nothing_due_and_no_pass_yet(self):
        rows = dict(t.summary(self.state(najblizsze=[], po_terminie=[]))["pairs"])
        self.assertEqual((rows["Po terminie"], rows["W 30 dni"], rows["Najbliższy termin"]), ("0", "0", "brak"))
        self.assertEqual(t.summary({"blad": self.LEAK, "blad_ts": 1}),
                         {"schema": 1, "pairs": [], "error": "jeszcze bez udanego przebiegu"})

    def test_receipts(self):
        self.assertEqual(t.receipts_line({"wlaczone": False}), "wyłączone")
        for bad in ({}, {"wlaczone": True, "blad": "x"}, {"wlaczone": True, "paragony": self.LEAK}):
            self.assertEqual(t.receipts_line(bad), "błąd odczytu")

    def test_the_sample_has_the_same_rows(self):
        with open(os.path.join(HERE, "..", "summary.sample.json"), encoding="utf-8") as f:
            sample = json.load(f)
        got = t.summary(self.state())
        self.assertEqual(set(sample), set(got))
        self.assertEqual([k for k, _ in sample["pairs"]], [k for k, _ in got["pairs"]])

    def test_only_terminy_mounts_its_own_folder(self):
        with open(os.path.join(HERE, "..", "docker-compose.yml"), encoding="utf-8") as f:
            compose = f.read()
        self.assertEqual((compose.count("/opt/pub"), compose.count("source: /opt/pub/paperless\n")), (1, 1))


if __name__ == "__main__":
    unittest.main()
