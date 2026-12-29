#!/usr/bin/env python3
"""Unit tests for paragony.py (HOM-332): python3 .ai/modules/firefly/kod/test_paragony.py"""
import importlib.util
import datetime
import io
import json
import os
import re
import sqlite3
import struct
import tempfile
import time
import unittest
import unittest.mock
import urllib.error
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("paragony", os.path.join(HERE, "paragony.py"))
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)
p.PARTNERKA = "Marta"


def jpeg(w, h):
    """Minimal JPEG header: SOI, APP0, SOF0 with the size."""
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def poz(nr, kwota, kategoria="nabiał i jaja", nazwa=None):
    nazwa = nazwa or f"Produkt {nr}"
    return {"nr": nr, "nazwa": nazwa, "klucz": nazwa.lower(), "ilosc": 1, "kwota_gr": kwota, "kategoria": kategoria}


class Odpowiedz(io.BytesIO):
    def __init__(self, dane, typ="application/json"):
        super().__init__(dane)
        self.headers = {"Content-Type": typ}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeSpliit:
    """In-memory Spliit tRPC: groups.get, expenses get/create/update/delete, /_next/image."""

    def __init__(self):
        self.grupy = {"G": [{"id": "pj", "name": "Jan"}, {"id": "pw", "name": "Martyna"}]}
        self.wydatki = {}
        self.wywolania = []
        self.waluta = "PLN"

    def blad(self, url, kod, code):
        body = json.dumps({"error": {"json": {"message": code, "data": {"code": code}}}}).encode()
        return urllib.error.HTTPError(url, kod, code, {}, io.BytesIO(body))

    def __call__(self, req, timeout=None):
        u = urllib.parse.urlsplit(req.full_url)
        if u.path == "/_next/image":
            return Odpowiedz(b"\x89PNG", "image/png")
        proc = u.path.rsplit("/", 1)[1]
        if req.data is not None:
            wej = json.loads(req.data)["json"]
        else:
            wej = json.loads(urllib.parse.parse_qs(u.query)["input"][0])["json"]
        self.wywolania.append(proc)
        if proc == "groups.get":
            osoby = self.grupy.get(wej["groupId"])
            return Odpowiedz(json.dumps({"result": {"data": {"json": {"group": osoby and {"participants": osoby, "currencyCode": self.waluta}}}}}).encode())
        e = self.wydatki.get(wej.get("expenseId"))
        if proc == "groups.expenses.get":
            if not e:
                raise self.blad(req.full_url, 404, "NOT_FOUND")
            wynik = {"expense": e}
        elif proc == "groups.expenses.create":
            v = wej["expenseFormValues"]
            assert len(wej["expenseId"]) == 21
            assert sum(x["shares"] for x in v["paidFor"]) == v["amount"]
            self.wydatki[wej["expenseId"]] = self.zapis(v, [dict(d, id="nowe" + str(len(self.wydatki))) for d in v["documents"]])
            wynik = {"expenseId": wej["expenseId"]}
        elif proc == "groups.expenses.update":
            v = wej["expenseFormValues"]
            self.wydatki[wej["expenseId"]] = self.zapis(v, v["documents"])
            wynik = {"expenseId": wej["expenseId"]}
        elif proc == "groups.expenses.delete":
            self.wydatki.pop(wej["expenseId"], None)
            wynik = {}
        else:
            raise AssertionError(proc)
        return Odpowiedz(json.dumps({"result": {"data": {"json": wynik}}}).encode())

    @staticmethod
    def zapis(v, docs):
        return {"amount": v["amount"], "splitMode": v["splitMode"], "notes": v["notes"], "title": v["title"],
                "paidFor": [{"participantId": x["participant"], "shares": x["shares"]} for x in v["paidFor"]],
                "documents": docs, "category": v["category"], "isReimbursement": v["isReimbursement"],
                "paidById": v["paidBy"], "paidBy": {"id": v["paidBy"]},   # as Prisma returns it
                **{k: v[k] for k in ("originalAmount", "originalCurrency", "conversionRate") if k in v}}


class FakeSwiat(FakeSpliit):
    """Spliit plus Firefly transactions (GET/PUT) and the NBP rate table (HOM-532)."""

    def __init__(self):
        super().__init__()
        self.tx = {}          # id -> split dict
        self.kurs = {"EUR": [("2026-11-13", 4.2512)]}
        self.nbp = []
        self.lists = []       # queries of the transaction list

    def __call__(self, req, timeout=None):
        u = urllib.parse.urlsplit(req.full_url)
        if u.netloc == "api.nbp.pl":
            kod = u.path.split("/")[5].upper()
            self.nbp.append(u.path)
            if kod not in self.kurs:
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
            return Odpowiedz(json.dumps({"rates": [{"effectiveDate": d, "mid": m} for d, m in self.kurs[kod]]}).encode())
        if u.path.endswith("/api/v1/transactions"):
            q = dict(urllib.parse.parse_qsl(u.query))
            self.lists.append(q)
            found = [{"id": i, "attributes": {"transactions": t if isinstance(t, list) else [t]}} for i, t in self.tx.items()]
            return Odpowiedz(json.dumps({"data": [g for g in found if q["start"] <= g["attributes"]["transactions"][0]["date"][:10] <= q["end"]]}).encode())
        if "/api/v1/transactions/" in u.path:
            tid = u.path.rsplit("/", 1)[1]
            if req.get_method() == "PUT":
                return Odpowiedz(b"{}")
            if tid not in self.tx:
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
            splits = self.tx[tid] if isinstance(self.tx[tid], list) else [self.tx[tid]]
            return Odpowiedz(json.dumps({"data": {"attributes": {"transactions": splits}}}).encode())
        return super().__call__(req, timeout)


class Podzial(unittest.TestCase):
    def test_shared_half_and_own_items(self):
        pozycje = [poz(1, 1000), poz(2, 600), poz(3, 400)]
        d = p.podzial({"suma_gr": 2000}, pozycje, {1: "w", 2: "k", 3: "j"})
        self.assertEqual((d["ja"], d["partnerka"], d["rabat"]), (900, 1100, 0))

    def test_receipt_discount_spread_and_remainder_to_payer(self):
        pozycje = [poz(1, 1001), poz(2, 500), poz(3, -101, p.RABATY)]
        d = p.podzial({"suma_gr": 1400}, pozycje, {1: "w", 2: "k"})
        # partner: (500 + 1001/2) / 1501 of 1400 = 933.13… → 933, payer keeps the rest
        self.assertEqual((d["kwota"], d["partnerka"], d["ja"], d["rabat"]), (1400, 933, 467, -101))

    def test_all_mine_and_all_hers(self):
        pozycje = [poz(1, 333), poz(2, 667)]
        self.assertEqual(p.podzial({"suma_gr": 1000}, pozycje, {1: "j", 2: "j"})["partnerka"], 0)
        self.assertEqual(p.podzial({"suma_gr": 1000}, pozycje, {1: "k", 2: "k"})["ja"], 0)

    def test_missing_total_uses_items(self):
        d = p.podzial({"suma_gr": None}, [poz(1, 501), poz(2, -100, p.RABATY)], {1: "w"})
        self.assertEqual((d["kwota"], d["partnerka"], d["ja"]), (401, 200, 201))

    def test_no_amount_refused(self):
        with self.assertRaises(p.Blad):
            p.podzial({"suma_gr": 0}, [poz(1, 0)], {1: "w"})

    def test_category_by_largest_amount(self):
        self.assertEqual(p.kategoria_spliit([poz(1, 500), poz(2, 900, "alkohol")]), 10)
        self.assertEqual(p.kategoria_spliit([poz(1, 500), poz(2, 400, "chemia domowa"), poz(3, 200, "kosmetyki i higiena")]), 14)
        self.assertEqual(p.kategoria_spliit([poz(1, 100, "inne")]), 0)

    def test_notes_list_choices_and_fit(self):
        pozycje = [poz(1, 1000, nazwa="Mleko"), poz(2, 500, nazwa="Szampon"), poz(3, -100, p.RABATY)]
        wyb = {1: "w", 2: "k"}
        d = p.podzial({"suma_gr": 1400}, pozycje, wyb)
        n = p.notatka({"sklep": "Sklep", "data": "2026-11-16"}, pozycje, wyb, d, "Jan", "Martyna", "https://x/paragony/a.jpg")
        self.assertIn("Wspólne (po połowie):\n- Mleko 10,00 zł", n)
        self.assertIn("Tylko Martyna:\n- Szampon 5,00 zł", n)
        self.assertTrue(n.endswith("Zdjęcie paragonu: https://x/paragony/a.jpg"))
        dlugie = [poz(i, 100, nazwa="X" * 150) for i in range(1, 60)]
        n = p.notatka({"sklep": "S"}, dlugie, {}, p.podzial({"suma_gr": 5900}, dlugie, {}), "J", "W", "u")
        self.assertLessEqual(len(n), p.NOTATKA_MAX)
        self.assertTrue(n.endswith("Zdjęcie paragonu: u"))


class Obrazy(unittest.TestCase):
    def test_jpeg_and_png_size(self):
        self.assertEqual(p.wymiary(jpeg(1000, 2345)), (1000, 2345))
        self.assertEqual(p.wymiary(p.png_1x1()), (1, 1))

    def test_not_an_image(self):
        with self.assertRaises(p.Blad):
            p.wymiary(b"%PDF-1.7")


class Baza(unittest.TestCase):
    def setUp(self):
        clock = unittest.mock.patch.object(p, "today", lambda: self.day)
        self.day = datetime.date(2026, 11, 20)
        clock.start()
        self.addCleanup(clock.stop)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        d = self.dir.name
        for nazwa in ("STAN", "ZDJECIA", "SPLIIT_ZDJECIA"):
            os.makedirs(os.path.join(d, nazwa))
            old = getattr(p, nazwa)
            setattr(p, nazwa, os.path.join(d, nazwa))
            self.addCleanup(setattr, p, nazwa, old)
        sek = os.path.join(d, "spliit")
        with open(sek, "w") as f:
            f.write("# grupa z partnerką\ngrupa=G\ntest=G\n")
        old = p.SEKRET_SPLIIT
        p.SEKRET_SPLIIT = sek
        self.addCleanup(setattr, p, "SEKRET_SPLIIT", old)
        sciezka = os.path.join(d, "paragony.sqlite")
        w = sqlite3.connect(sciezka)
        w.executescript("""
            CREATE TABLE paragony (dokument INTEGER PRIMARY KEY, czy_paragon INTEGER, sklep TEXT, data TEXT,
              suma_gr INTEGER, do_sprawdzenia INTEGER, powody TEXT, odczytano TEXT, firefly_tx TEXT,
              waluta TEXT DEFAULT 'PLN');
            CREATE TABLE pozycje (dokument INTEGER, nr INTEGER, nazwa TEXT, klucz TEXT, ilosc REAL,
              kwota_gr INTEGER, kategoria TEXT);
            INSERT INTO paragony VALUES (590, 1, 'Sklep A', '2026-11-16', 1400, 0, '[]', '2026-11-16T10:00:00', NULL, 'PLN');
            INSERT INTO paragony VALUES (589, 0, NULL, NULL, NULL, 0, '[]', '2026-11-16T10:00:00', NULL, NULL);
            INSERT INTO pozycje VALUES (590, 1, 'Mleko', 'mleko', 1, 1001, 'nabiał i jaja');
            INSERT INTO pozycje VALUES (590, 2, 'Szampon', 'szampon', 1, 500, 'kosmetyki i higiena');
            INSERT INTO pozycje VALUES (590, 3, 'Rabat', 'rabat', 1, -101, 'rabaty i kupony');
        """)
        w.commit()
        w.close()
        self.dbp = p.baza_paragonow(sciezka)
        self.db = p.baza(os.path.join(p.STAN, "podzial.sqlite"))
        for key in (590, 599, 700):                      # payer confirmed; class Payer covers the choice
            p.zapisz_opcje(self.db, key, {"payer": "owner"})
        self.addCleanup(self.dbp.close)
        self.addCleanup(self.db.close)
        with open(os.path.join(p.ZDJECIA, "590.jpg"), "wb") as f:
            f.write(jpeg(1000, 2000))
        self.spliit = FakeSpliit()
        self.store = sciezka

    def post(self, body, action="wyslij"):
        """(status, answer) of POST /590/<action> through the real handler."""
        for name, value in (("BAZA_PARAGONOW", self.store), ("SPLIIT", "http://spliit.test")):
            self.addCleanup(setattr, p, name, getattr(p, name))
            setattr(p, name, value)
        send = p.wyslij
        self.addCleanup(setattr, p, "wyslij", send)
        p.wyslij = lambda *a, **k: send(*a, **dict(k, opener=self.spliit))
        raw = json.dumps(body).encode()
        h = p.Obsluga.__new__(p.Obsluga)
        h.path, h.rfile = p.PREFIX + "/590/" + action, io.BytesIO(raw)
        h.headers = {"X-Paragony": "1", "Content-Type": "application/json", "Content-Length": str(len(raw))}
        out = []
        h.json_ = lambda status, obj: out.append((status, obj))
        h.do_POST()
        p.wyslij = send
        return out[0]


class Wybory(Baza):
    def test_default_shared_then_suggestion_from_last_choice(self):
        rec, pozycje = p.paragon(self.dbp, 590)
        self.assertEqual(p.wybory(self.db, 590, pozycje), {1: "w", 2: "w"})
        p.zapisz_wybory(self.db, 590, pozycje, {"2": "k"})
        self.assertEqual(p.wybory(self.db, 590, pozycje), {1: "w", 2: "k"})
        self.db.execute("DELETE FROM wybory")
        self.assertEqual(p.wybory(self.db, 590, pozycje)[2], "k")   # suggestion by product name

    def test_bad_choice_refused(self):
        _, pozycje = p.paragon(self.dbp, 590)
        for zle in ({"2": "x"}, {"3": "w"}, {"9": "w"}):
            with self.assertRaises(p.Blad):
                p.zapisz_wybory(self.db, 590, pozycje, zle)

    def test_not_a_receipt(self):
        with self.assertRaises(p.Blad):
            p.paragon(self.dbp, 589)
        self.assertEqual([r["dokument"] for r in p.paragony(self.dbp, self.db)], [590])


class Miesiac(Baza):
    """HOM-352: month view."""

    def setUp(self):
        super().setUp()
        w = sqlite3.connect(os.path.join(self.dir.name, "paragony.sqlite"))
        w.executescript("""
            INSERT INTO paragony VALUES (591, 1, 'Sklep  A', '2026-11-02', 600, 0, '[]', '2026-11-02T10:00:00', NULL, 'PLN');
            INSERT INTO paragony VALUES (592, 1, 'Sklep B', '', 300, 0, '[]', '2026-10-30T10:00:00', NULL, 'PLN');
            INSERT INTO pozycje VALUES (591, 1, 'MLEKO', 'mleko', 1, 600, 'nabiał i jaja');
            INSERT INTO pozycje VALUES (592, 1, 'Chleb', 'chleb', 1, 300, 'pieczywo');
        """)
        w.commit()
        w.close()
        self.db.execute("INSERT INTO wyslane (dokument, expense_id, zdjecie, stan, partnerka_gr) VALUES"
                        " (590, 'e', 'z', 'wyslano', 700), (591, 'f', 'z', 'nowy', 300)")

    def test_months_newest_first_date_from_read_time(self):
        self.assertEqual(p.miesiace(self.dbp), ["2026-11", "2026-10"])

    def test_totals(self):
        d = p.podsumowanie(self.dbp, self.db, "2026-11")
        self.assertEqual((d["paragony"], d["suma_gr"], d["pozycje_gr"], d["partnerka_gr"]), (2, 2000, 2000, 700))
        self.assertEqual(d["kategorie"][0], ("nabiał i jaja", 1601))
        self.assertIn(("rabaty i kupony", -101), d["kategorie"])
        self.assertEqual([(s["nazwa"], s["n"], s["gr"]) for s in d["sklepy"]], [("Sklep A", 2, 2000)])
        self.assertEqual(d["produkty"][0], {"nazwa": "Mleko", "razy": 2, "gr": 1601})
        self.assertNotIn("Rabat", [x["nazwa"] for x in d["produkty"]])

    def test_page_defaults_to_latest_and_escapes(self):
        t = p.strona_miesiaca(self.db, self.dbp, "1999-01")
        self.assertIn("listopad 2026", t)
        self.assertIn("miesiac?m=2026-10", t)
        self.assertIn("20,00 zł", t)
        t = p.strona_miesiaca(self.db, self.dbp, "2026-10")
        self.assertIn("Chleb", t)
        self.assertNotIn("Szampon", t)

    def test_empty_store(self):
        self.db.execute("DELETE FROM wyslane")
        pusta = sqlite3.connect(":memory:")
        pusta.row_factory = sqlite3.Row
        pusta.executescript("CREATE TABLE paragony (dokument, czy_paragon, sklep, data, suma_gr, odczytano);")
        self.assertIn("Brak odczytanych", p.strona_miesiaca(self.db, pusta))


class Wyslij(Baza):
    def test_foreign_group_refused(self):
        # WF-06: only a PLN group converts; 14.00 PLN must not become 14.00 EUR
        self.spliit.waluta = "EUR"
        with self.assertRaisesRegex(p.Blad, "PLN.*EUR"):
            p.wyslij(590, self.db, self.dbp, self.spliit)
        self.assertEqual(self.spliit.wydatki, {})

    def test_key_guard_stops_inconsistent_expense(self):
        # HOM-1282 A3: shares keyed by a participant outside the group never reach Spliit
        orig = p.wydatek
        p.wydatek = lambda *a, **k: dict(orig(*a, **k), paidBy="obcy")
        try:
            with self.assertRaisesRegex(p.Blad, "Niespójny"):
                p.wyslij(590, self.db, self.dbp, self.spliit)
        finally:
            p.wydatek = orig
        self.assertEqual(self.spliit.wydatki, {})

    def test_group_currency_from_code_or_symbol(self):
        self.assertEqual(p.sprawdz_walute({"waluta": "eur"}, {"currencyCode": "PLN"}), "EUR")
        self.assertEqual(p.waluta_grupy({"currencyCode": "pln"}), "PLN")
        self.assertEqual(p.waluta_grupy({"currency": "zł"}), "PLN")
        self.assertIsNone(p.waluta_grupy({"currency": "€"}))
        with self.assertRaisesRegex(p.Blad, "nieznanej"):
            p.sprawdz_walute({"waluta": "PLN"}, {"currency": "€"})
        p.sprawdz_walute({"waluta": None}, {"currencyCode": "PLN"})   # no currency read = PLN

    def test_create_then_update_same_expense_and_document(self):
        _, pozycje = p.paragon(self.dbp, 590)
        p.zapisz_wybory(self.db, 590, pozycje, {"2": "k"})
        w = p.wyslij(590, self.db, self.dbp, self.spliit)
        self.assertEqual(w["wynik"], "utworzono")
        self.assertEqual(list(self.spliit.wydatki), [w["expense_id"]])
        e = self.spliit.wydatki[w["expense_id"]]
        self.assertEqual(e["amount"], 1400)
        self.assertEqual({x["participantId"]: x["shares"] for x in e["paidFor"]}, {"pj": 467, "pw": 933})
        self.assertEqual(e["category"], 9)
        url = e["documents"][0]["url"]
        nazwa = url.rsplit("/", 1)[1]
        self.assertRegex(url, r"^https://rozliczenia\.tail5ef6d5\.ts\.net/paragony/[A-Za-z0-9_-]{16,64}\.jpg$")
        self.assertEqual(e["documents"][0]["width"], 1000)
        sciezka = os.path.join(p.SPLIIT_ZDJECIA, nazwa)
        self.assertEqual(os.stat(sciezka).st_mode & 0o777, 0o644)

        p.zapisz_wybory(self.db, 590, pozycje, {"2": "w"})
        w2 = p.wyslij(590, self.db, self.dbp, self.spliit)
        self.assertEqual((w2["wynik"], w2["expense_id"]), ("poprawiono", w["expense_id"]))
        e = self.spliit.wydatki[w["expense_id"]]
        self.assertEqual(len(self.spliit.wydatki), 1)
        self.assertEqual(e["documents"][0]["id"], "nowe0")              # document kept, not re-added
        self.assertEqual(e["documents"][0]["url"], url)
        self.assertEqual(sum(x["shares"] for x in e["paidFor"]), 1400)
        self.assertEqual(os.listdir(p.SPLIIT_ZDJECIA), [nazwa])

    def test_retry_after_lost_create_reuses_id(self):
        # first create reached Spliit but the answer was lost: the stored id finds it
        self.db.execute("INSERT INTO wyslane (dokument, expense_id, zdjecie, stan) VALUES (590, ?, ?, 'nowy')",
                        ("A" * 21, "B" * 32 + ".jpg"))
        self.db.commit()
        self.spliit.wydatki["A" * 21] = {
            "documents": [], "amount": 1400, "splitMode": "BY_AMOUNT", "paidById": "pj", "isReimbursement": False,
            "paidFor": [{"participantId": "pj", "shares": 700}, {"participantId": "pw", "shares": 700}]}
        w = p.wyslij(590, self.db, self.dbp, self.spliit)
        self.assertEqual((w["wynik"], w["expense_id"]), ("poprawiono", "A" * 21))
        self.assertEqual(len(self.spliit.wydatki), 1)

    def test_only_mine_omits_partner(self):
        _, pozycje = p.paragon(self.dbp, 590)
        p.zapisz_wybory(self.db, 590, pozycje, {"1": "j", "2": "j"})
        w = p.wyslij(590, self.db, self.dbp, self.spliit)
        e = self.spliit.wydatki[w["expense_id"]]
        self.assertEqual(e["paidFor"], [{"participantId": "pj", "shares": 1400}])

    def test_missing_photo_and_missing_group(self):
        os.remove(os.path.join(p.ZDJECIA, "590.jpg"))
        with self.assertRaisesRegex(p.Blad, "Zdjęcie"):
            p.wyslij(590, self.db, self.dbp, self.spliit)
        self.spliit.grupy = {}
        with self.assertRaisesRegex(p.Blad, "nie istnieje"):
            p.wyslij(590, self.db, self.dbp, self.spliit)

    def test_participants_by_names_in_secret(self):
        g = {"participants": [{"id": "a", "name": "Ola"}, {"id": "b", "name": "Ewa"}]}
        with self.assertRaises(p.Blad):
            p.uczestnicy(g, {})
        ja, ona = p.uczestnicy(g, {"ja": "Ewa", "partnerka": "Ola"})
        self.assertEqual((ja["id"], ona["id"]), ("b", "a"))

    def test_partner_by_first_three_letters_of_variable(self):  # HOM-2062 A3
        g = {"participants": [{"id": "a", "name": "Ewelina"}, {"id": "b", "name": "Jan"}]}
        for nazwa, wynik in (("Ewa", None), ("ewelka", ("b", "a")), ("Ola", None), ("", None)):
            with self.subTest(nazwa=nazwa), unittest.mock.patch.object(p, "PARTNERKA", nazwa):
                if wynik:
                    self.assertEqual(tuple(o["id"] for o in p.uczestnicy(g, {})), wynik)
                else:
                    with self.assertRaisesRegex(p.Blad, "PARAGONY_PARTNERKA"):
                        p.uczestnicy(g, {})

    def test_compose_requires_partner_name(self):  # HOM-2062 A1
        with open(os.path.join(HERE, "docker-compose.yml"), encoding="utf-8") as f:
            self.assertIn("PARAGONY_PARTNERKA: ${PARAGONY_PARTNERKA:?", f.read())


class ReviewGate(Baza):
    """HOM-1232 A1: a receipt flagged do_sprawdzenia needs the owner's confirmation."""

    REASONS = ["brak daty", "suma pozycji różni się od sumy paragonu"]

    def setUp(self):
        super().setUp()
        self.flag(self.REASONS)

    def flag(self, reasons):
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET do_sprawdzenia = 1, powody = ? WHERE dokument = 590", (json.dumps(reasons),))

    def test_flagged_receipt_shows_reason_and_needs_confirmation(self):
        status, answer = self.post({})
        self.assertEqual((status, answer.get("confirm")), (409, self.REASONS))
        self.assertIn("brak daty", answer["blad"])
        self.assertEqual((self.spliit.wywolania, self.spliit.wydatki), ([], {}))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM wyslane").fetchone()[0], 0)
        status, answer = self.post({"confirmed": self.REASONS})
        self.assertEqual((status, answer.get("wynik")), (200, "utworzono"))

    def test_confirmation_of_other_reasons_is_refused(self):
        # read again since the owner looked: the new reason has not been seen
        for confirmed in (["brak daty"], True, [], "brak daty"):
            self.assertEqual(self.post({"confirmed": confirmed})[0], 409, confirmed)
        self.flag([])                                           # flag without a reason still asks
        self.assertEqual(self.post({})[0], 409)
        self.assertEqual(self.spliit.wydatki, {})


class Duplicates(Baza):
    """HOM-2101: a second photo of a receipt, and several receipts of one PDF."""

    def add(self, key, shop="SKLEP  a", day="2026-11-16", total=1400, currency="PLN"):
        with sqlite3.connect(self.store) as w:
            w.execute("INSERT INTO paragony VALUES (?, 1, ?, ?, ?, 0, '[]', '2026-11-17T10:00:00', NULL, ?)",
                      (key, shop, day, total, currency))

    def twins(self):
        return {k: [r["dokument"] for r in v] for k, v in p.possible_duplicates(self.dbp, self.db).items()}

    def listed(self):
        return p.strona_listy(self.db, self.dbp, "lab.home")

    def page(self, key=590):
        with unittest.mock.patch.object(p, "on_shared_account", lambda rec: False):
            return p.strona_paragonu(self.db, self.dbp, key, "lab.home", opener=unittest.mock.Mock(side_effect=OSError))

    def test_a1_same_total_and_day_is_a_possible_duplicate_of_both(self):
        self.add(595, shop="Inny odczyt <nazwy>")
        self.assertEqual(self.twins(), {590: [595], 595: [590]})
        self.assertEqual(self.listed().count(">możliwy duplikat</span>"), 2)
        page = self.page()
        self.assertIn(f"href='{p.PREFIX}/595'", page)
        self.assertIn("Inny odczyt &lt;nazwy&gt;", page)
        self.assertIn("nie wysłany", page)
        self.assertIn("data-other=595", page)

    def test_a1_missing_day_needs_the_same_shop(self):
        self.add(595, day="")
        self.add(596, day=None, shop="Sklep B")
        self.add(597, day="", shop=None)
        self.assertEqual(self.twins(), {590: [595], 595: [590]})

    def test_a1_other_total_day_or_currency_is_no_duplicate(self):
        self.add(595, total=1401)
        self.add(596, day="2026-11-17")
        self.add(597, currency="EUR")
        self.add(598, total=0)
        self.add(599, total=0)
        self.add(600, total=None)
        self.add(601, total=None)
        self.assertEqual(self.twins(), {})
        self.assertNotIn("możliwy duplikat", self.listed() + self.page())

    def test_a2_send_asks_and_asks_again_when_the_other_one_was_sent_meanwhile(self):
        self.add(595)
        status, first = self.post({})
        self.assertEqual(status, 409)
        self.assertIn("nie wysłany", first["confirm"][0])
        self.assertEqual((self.spliit.wywolania, self.spliit.wydatki), ([], {}))
        with self.db:
            self.db.execute("INSERT INTO wyslane (dokument, expense_id, zdjecie, stan) VALUES (595, 'x', 'x', 'nowy')")
        status, second = self.post({"confirmed": first["confirm"]})
        self.assertEqual(status, 409)
        self.assertIn("może już być w Spliit", second["confirm"][0])
        with self.db:
            self.db.execute("UPDATE wyslane SET stan = 'wyslano' WHERE dokument = 595")
        status, third = self.post({"confirmed": second["confirm"]})
        self.assertEqual(status, 409)
        self.assertIn("jest w Spliit", third["confirm"][0])
        self.assertEqual(self.spliit.wydatki, {})
        status, answer = self.post({"confirmed": third["confirm"]})
        self.assertEqual((status, answer.get("wynik")), (200, "utworzono"))

    def test_a2_reasons_of_a_flagged_receipt_come_in_the_same_question(self):
        self.add(595)
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET do_sprawdzenia = 1, powody = '[\"brak daty\"]' WHERE dokument = 590")
        self.assertEqual(self.post({"confirmed": ["brak daty"]})[0], 409)
        reasons = self.post({})[1]["confirm"]
        self.assertEqual((len(reasons), reasons[0]), (2, "brak daty"))
        self.assertEqual(self.post({"confirmed": reasons})[0], 200)

    def test_a3_separate_purchases_stop_asking_another_receipt_still_asks(self):
        self.add(595)
        for _ in range(2):                                     # a double click
            self.assertEqual(self.post({"other": 595}, "separate"), (200, {"separate": 595}))
        self.assertEqual(self.twins(), {})
        self.assertNotIn("możliwy duplikat", self.listed())
        self.add(596)
        self.assertEqual(self.twins(), {590: [596], 595: [596], 596: [590, 595]})
        self.assertEqual(self.post({})[0], 409)
        self.post({"other": 596}, "separate")
        self.assertEqual(self.post({})[0], 200)

    def test_a3_only_a_listed_pair_can_be_called_separate(self):
        self.add(595, total=1500)
        for other in (595, 590, 589, 12345, "595", True, None, [595]):
            self.assertEqual(self.post({"other": other}, "separate")[0], 400, other)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM separate_purchases").fetchone()[0], 0)

    def test_a4_receipts_of_one_pdf(self):
        self.assertNotIn("w tym PDF", self.listed() + self.page())
        self.add(1000590, shop="Pizzeria", total=19000)
        listed = self.listed()
        self.assertIn("paragon 1 z 2 w tym PDF", listed)
        self.assertIn("paragon 2 z 2 w tym PDF", listed)
        page = self.page(1000590)
        self.assertIn("paragon 2 z 2 w tym PDF", page)
        self.assertIn(f"href='{p.PREFIX}/590'", page)

    def test_a4_the_order_follows_the_pages_and_the_pdf_is_not_to_be_deleted(self):
        self.add(1000590)
        with sqlite3.connect(self.store) as w:
            w.execute("ALTER TABLE paragony ADD COLUMN strona INTEGER")
            w.execute("UPDATE paragony SET strona = 2 WHERE dokument = 590")
        page = self.page()
        self.assertIn("paragon 2 z 2 w tym PDF", page)
        self.assertIn("Nie usuwaj tego dokumentu", page)
        self.assertNotIn("Usuń zbędny dokument", page)


class SpliitChange(Baza):
    """HOM-1234: amounts changed in Spliit since the last send are never overwritten without a decision."""

    def setUp(self):
        super().setUp()
        self.assertEqual(self.post({})[0], 200)            # 14.00, half each, paid by the owner
        self.eid = next(iter(self.spliit.wydatki))

    def change(self, amount=2000, **fields):
        """The partner edits the expense in Spliit; returns it as stored."""
        half = amount // 2
        e = dict(self.spliit.wydatki[self.eid], amount=amount, **fields)
        if "paidFor" not in fields:
            e["paidFor"] = [{"participantId": "pj", "shares": amount - half}, {"participantId": "pw", "shares": half}]
        self.spliit.wydatki[self.eid] = e
        return e

    def row(self):
        return dict(self.db.execute("SELECT * FROM wyslane WHERE dokument = 590").fetchone())

    def writes(self):
        return [c for c in self.spliit.wywolania if c.endswith((".create", ".update"))]

    def test_a1_changed_amount_is_shown_and_not_overwritten(self):
        changed = self.change()
        before = self.writes()
        status, answer = self.post({})
        self.assertEqual(status, 409)
        self.assertIn("Kwota: wysłane 14,00 zł, w Spliit 20,00 zł, do wysłania 14,00 zł", answer["changed"])
        self.assertEqual((self.spliit.wydatki[self.eid], self.writes()), (changed, before))
        self.assertIsNone(self.row()["blad"])              # a question, not a failed send

    def test_overwrite_writes_the_receipt_and_the_next_send_does_not_ask(self):
        self.change()
        state = self.post({})[1]["state"]
        self.assertEqual(self.post({"decision": "overwrite", "seen": state})[1]["wynik"], "poprawiono")
        self.assertEqual(self.spliit.wydatki[self.eid]["amount"], 1400)
        self.assertEqual(self.post({})[0], 200)

    def test_accept_keeps_spliit_records_its_amounts_and_asks_before_a_later_overwrite(self):
        changed = self.change()
        before = self.writes()
        state = self.post({})[1]["state"]
        status, answer = self.post({"decision": "accept", "seen": state})
        self.assertEqual((status, answer["wynik"], answer["kwota"], answer["partner_share"]), (200, "przyjęto", 2000, 1000))
        self.assertEqual((self.spliit.wydatki[self.eid], self.writes()), (changed, before))
        r = self.row()
        self.assertEqual((r["stan"], r["kwota_gr"], r["ja_gr"], r["partnerka_gr"]), ("wyslano", 2000, 1000, 1000))
        self.assertEqual(self.post({})[0], 409)            # an accepted amount is not silently replaced either

    def test_accept_counts_the_shares_of_every_split_mode(self):
        self.change(1001, splitMode="EVENLY",
                    paidFor=[{"participantId": "pj", "shares": 100}, {"participantId": "pw", "shares": 100}])
        self.post({"decision": "accept", "seen": self.post({})[1]["state"]})
        r = self.row()
        self.assertEqual((r["kwota_gr"], r["ja_gr"] + r["partnerka_gr"]), (1001, 1001))
        self.assertIn(r["partnerka_gr"], (500, 501))

    def test_decision_holds_only_for_the_state_it_was_made_on(self):
        self.change(2000)
        state = self.post({})[1]["state"]
        self.change(3000)
        for decision in ("accept", "overwrite"):
            status, answer = self.post({"decision": decision, "seen": state})
            self.assertEqual((status, answer["state"]["amount"]), (409, 3000), decision)
        self.assertEqual(self.post({"decision": "overwrite"})[0], 409)      # nothing seen
        self.assertEqual(self.post({"decision": "yes", "seen": state})[0], 400)
        self.assertEqual(self.spliit.wydatki[self.eid]["amount"], 3000)

    def test_changed_payer_shares_or_reimbursement_asks_a_changed_title_does_not(self):
        original = self.spliit.wydatki[self.eid]
        for fields in ({"paidById": "pw", "paidBy": {"id": "pw"}}, {"isReimbursement": True},
                       {"paidFor": [{"participantId": "pj", "shares": 1000}, {"participantId": "pw", "shares": 400}]}):
            self.change(1400, **fields)
            status, answer = self.post({})
            self.assertEqual(status, 409, fields)
            self.assertTrue(answer["changed"], fields)
            self.spliit.wydatki[self.eid] = original
        self.change(1400, title="Zakupy")
        self.assertEqual(self.post({})[0], 200)

    def test_own_new_choice_without_a_change_in_spliit_does_not_ask(self):
        self.assertEqual(self.post({"wybory": {"2": "k"}})[1]["wynik"], "poprawiono")

    def test_spliit_already_equal_to_the_receipt_does_not_ask(self):
        # an update whose answer was lost: the record is old, but there is nothing to overwrite
        self.db.execute("UPDATE wyslane SET snapshot = NULL, kwota_gr = 1")
        self.db.commit()
        self.assertEqual(self.post({})[0], 200)

    def test_deleted_expense_comes_back_only_by_decision(self):
        del self.spliit.wydatki[self.eid]
        status, answer = self.post({})
        self.assertEqual((status, answer["state"], self.spliit.wydatki), (409, None, {}))
        self.assertEqual(self.post({"decision": "accept", "seen": None})[0], 200)
        r = self.row()
        self.assertEqual((r["stan"], r["partnerka_gr"], self.spliit.wydatki), ("nowy", None, {}))
        self.assertEqual(self.post({})[1]["wynik"], "utworzono")            # not sent any more: a normal send
        del self.spliit.wydatki[self.eid]
        self.assertEqual(self.post({"decision": "overwrite", "seen": None})[1]["wynik"], "utworzono")

    def test_unknown_earlier_state_asks(self):
        self.db.execute("UPDATE wyslane SET stan = 'nowy', snapshot = NULL, kwota_gr = NULL")   # lost create
        self.db.commit()
        self.change()
        status, answer = self.post({})
        self.assertEqual(status, 409)
        self.post({"decision": "accept", "seen": answer["state"]})
        self.assertEqual(self.row()["kwota_gr"], 2000)
        self.assertEqual(self.post({})[0], 409)

    def test_flagged_receipt_needs_both_answers(self):
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET do_sprawdzenia = 1, powody = '[\"brak daty\"]' WHERE dokument = 590")
        self.change()
        self.assertIn("confirm", self.post({})[1])
        answer = self.post({"confirmed": ["brak daty"]})[1]
        self.assertIn("changed", answer)
        self.assertEqual(self.post({"confirmed": ["brak daty"], "decision": "overwrite", "seen": answer["state"]})[0], 200)

    def test_change_between_write_and_read_back_is_reported_not_recorded(self):
        fake = self.spliit

        class Racing(FakeSpliit):
            def __call__(self, req, timeout=None):
                out = fake(req, timeout)
                if fake.wywolania[-1].endswith(".update"):
                    fake.wydatki[case.eid]["amount"] = 2000
                return out
        case, self.spliit = self, Racing()
        status, answer = self.post({})
        self.assertEqual(status, 400)
        self.assertIn("inne kwoty", answer["blad"])
        self.spliit = fake
        self.assertEqual(self.post({})[0], 409)

    def test_failed_read_back_keeps_the_send(self):
        fake, seen = self.spliit, []

        def broken(req, timeout=None):
            if any(c.endswith(".update") for c in seen):
                raise urllib.error.URLError("down")
            out = fake(req, timeout)
            seen.append(fake.wywolania[-1])
            return out
        self.spliit = broken
        self.assertEqual(self.post({"wybory": {"2": "k"}})[0], 200)
        self.spliit = fake
        self.assertEqual(self.post({"wybory": {"2": "w"}})[0], 200)

    def test_a2_old_store_is_migrated_and_the_old_version_can_still_write_to_it(self):
        self.db.execute("DROP TABLE wyslane")
        self.db.execute("CREATE TABLE wyslane (dokument INTEGER PRIMARY KEY, expense_id TEXT NOT NULL, zdjecie TEXT"
                        " NOT NULL, stan TEXT NOT NULL, kwota_gr INTEGER, ja_gr INTEGER, partnerka_gr INTEGER,"
                        " wyslano TEXT, firefly_tag INTEGER NOT NULL DEFAULT 0, blad TEXT, kurs_zrodlo TEXT)")
        old_insert = "INSERT INTO wyslane (dokument, expense_id, zdjecie, stan) VALUES (?,?,?, 'nowy')"
        old_update = ("UPDATE wyslane SET stan = 'wyslano', kwota_gr = ?, ja_gr = ?, partnerka_gr = ?, wyslano = ?,"
                      " blad = NULL, kurs_zrodlo = ? WHERE dokument = ?")
        self.db.execute(old_insert, (590, self.eid, "B" * 32 + ".jpg"))
        self.db.execute(old_update, (1400, 700, 700, "2026-12-01T10:00:00", None, 590))
        self.db.commit()
        p.baza().close()                                   # migration; a receipt sent before it is protected too
        self.change()
        answer = self.post({})[1]
        self.assertIn("Kwota: wysłane 14,00 zł, w Spliit 20,00 zł, do wysłania 14,00 zł", answer["changed"])
        self.post({"decision": "overwrite", "seen": answer["state"]})
        # rolled back: the old version sends 20.00 and leaves the snapshot alone; forward again: no false question
        self.db.execute(old_insert, (700, "C" * 21, "D" * 32 + ".jpg"))
        self.change()
        self.db.execute(old_update, (2000, 1000, 1000, "2026-12-02T10:00:00", None, 590))
        self.db.commit()
        self.assertEqual(self.post({})[0], 200)


class Waluta(Baza):
    """HOM-532: a receipt in EUR goes to a PLN group with the original amount and the rate."""

    def setUp(self):
        super().setUp()
        p.poza_granica.clear()             # log-once memory is per process: tests start clean
        self.spliit = FakeSwiat()
        sek = os.path.join(self.dir.name, "firefly")
        with open(sek, "w") as f:
            f.write("token\n")
        old = p.SEKRET_FIREFLY
        p.SEKRET_FIREFLY = sek
        self.addCleanup(setattr, p, "SEKRET_FIREFLY", old)
        self.plik = self.dbp.execute("PRAGMA database_list").fetchone()[2]
        with sqlite3.connect(self.plik) as w:   # Saturday: NBP has no table, the last one is Friday's
            w.execute("INSERT INTO paragony VALUES (599, 1, 'Sklep B', '2026-11-14', 1400, 0, '[]',"
                      " '2026-11-14T10:00:00', NULL, 'EUR')")
            w.execute("INSERT INTO pozycje VALUES (599, 1, 'Ser', 'ser', 1, 1000, 'nabiał i jaja')")
            w.execute("INSERT INTO pozycje VALUES (599, 2, 'Krem', 'krem', 1, 400, 'kosmetyki i higiena')")
        with open(os.path.join(p.ZDJECIA, "599.jpg"), "wb") as f:
            f.write(jpeg(800, 1200))
        _, poz = p.paragon(self.dbp, 599)
        p.zapisz_wybory(self.db, 599, poz, {"2": "k"})   # partner: 5.00 + 4.00 = 9.00 EUR of 14.00

    def linkuj(self, tx):
        with sqlite3.connect(self.plik) as w:
            w.execute("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 599")
        self.spliit.tx["77"] = tx

    def test_nbp_rate_of_last_table_before_the_day(self):
        w = p.wyslij(599, self.db, self.dbp, self.spliit)
        e = self.spliit.wydatki[w["expense_id"]]
        # 14.00 EUR × 4.2512 = 59.5168 → 59.52 zł; partner 900 × 5952 // 1400 = 3826
        self.assertEqual(e["amount"], 5952)
        self.assertEqual((e["originalAmount"], e["originalCurrency"], e["conversionRate"]), (1400, "EUR", 4.2512))
        self.assertEqual({x["participantId"]: x["shares"] for x in e["paidFor"]}, {"pj": 2126, "pw": 3826})
        self.assertIn("/2026-11-07/2026-11-14/", self.spliit.nbp[0])
        self.assertIn("Waluta: 14,00 EUR po kursie 4.2512 = 59,52 zł (kurs średni NBP z 14.11.2026", e["notes"])
        self.assertIn("- Ser 10,00 EUR", e["notes"])
        r = self.db.execute("SELECT kurs_zrodlo, kwota_gr, partnerka_gr FROM wyslane WHERE dokument = 599").fetchone()
        self.assertEqual(tuple(r), ("nbp", 5952, 3826))

    def test_charged_amount_from_firefly(self):
        self.linkuj({"currency_code": "PLN", "amount": "-60.10", "foreign_currency_code": "EUR",
                     "foreign_amount": "14.00", "tags": [], "transaction_journal_id": "9"})
        w = p.wyslij(599, self.db, self.dbp, self.spliit)
        e = self.spliit.wydatki[w["expense_id"]]
        self.assertEqual((e["amount"], e["originalAmount"]), (6010, 1400))
        self.assertAlmostEqual(e["conversionRate"], 4.292857)
        self.assertEqual(sum(x["shares"] for x in e["paidFor"]), 6010)
        self.assertEqual(self.spliit.nbp, [])
        self.assertIn("kwota ściągnięta z konta", e["notes"])

    def test_deposit_out_matches_bank_on_whole_receipt(self):
        """HOM-1247: the bank charged the whole receipt; only the amount to settle is converted."""
        with sqlite3.connect(self.plik) as w:
            w.execute("UPDATE paragony SET suma_gr = 2100 WHERE dokument = 599")
            w.execute(f"INSERT INTO pozycje VALUES (599, 3, 'Pfand', 'pfand', 1, 700, '{p.KAUCJA}')")
        self.linkuj({"currency_code": "PLN", "amount": "-90.15", "foreign_currency_code": "EUR",
                     "foreign_amount": "21.00", "tags": [], "transaction_journal_id": "9"})
        w = p.wyslij(599, self.db, self.dbp, self.spliit)
        e = self.spliit.wydatki[w["expense_id"]]
        self.assertEqual((e["amount"], e["originalAmount"]), (6010, 1400))   # 14.00 of 21.00 EUR
        self.assertEqual(self.spliit.nbp, [])

    def test_estimate_or_other_currency_in_firefly_falls_back_to_nbp(self):
        for tx in ({"currency_code": "PLN", "amount": "59.40", "tags": ["kurs-szacowany"]},
                   {"currency_code": "EUR", "amount": "14.00"}):
            self.linkuj(dict(tx, transaction_journal_id="9"))
            w = p.wyslij(599, self.db, self.dbp, self.spliit)
            self.assertEqual(self.spliit.wydatki[w["expense_id"]]["amount"], 5952, tx)

    def test_estimate_correction_waits_for_owner(self):
        # HOM-1232 A2: the background loop only marks the correction, the owner sends it
        w = p.wyslij(599, self.db, self.dbp, self.spliit)
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=datetime.date(2026, 11, 20))   # no payment linked yet
        source = lambda: self.db.execute("SELECT kurs_zrodlo, kwota_gr FROM wyslane WHERE dokument = 599").fetchone()
        self.assertEqual(tuple(source()), ("nbp", 5952))
        self.linkuj({"currency_code": "PLN", "amount": "-60.10", "tags": [], "transaction_journal_id": "9"})
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=datetime.date(2026, 11, 20))
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=datetime.date(2026, 11, 20))   # already marked
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.update"), 0)
        self.assertEqual(self.spliit.wydatki[w["expense_id"]]["amount"], 5952)
        self.assertEqual(tuple(source()), ("nbp-ready", 5952))
        self.assertIn("kwota z banku czeka", p.strona_listy(self.db, self.dbp, "h"))
        p.wyslij(599, self.db, self.dbp, self.spliit)          # the owner clicks „Popraw w Spliit”
        self.assertEqual(self.spliit.wydatki[w["expense_id"]]["amount"], 6010)
        self.assertEqual(len(self.spliit.wydatki), 1)
        self.assertEqual(tuple(source()), ("firefly", 6010))

    def test_pln_payment_without_foreign_fields_only_near_nbp(self):
        # NBP estimate 59.5168 zł; ±10% = 53.57..65.47 zł
        for kwota, oczekiwana in (("-65.46", 6546), ("-53.57", 5357), ("-65.48", 5952), ("-53.56", 5952),
                                  ("-120.00", 5952)):
            self.linkuj({"currency_code": "PLN", "amount": kwota, "tags": [], "transaction_journal_id": "9"})
            w = p.wyslij(599, self.db, self.dbp, self.spliit)
            self.assertEqual(self.spliit.wydatki[w["expense_id"]]["amount"], oczekiwana, kwota)
            r = self.db.execute("SELECT kurs_zrodlo FROM wyslane WHERE dokument = 599").fetchone()[0]
            self.assertEqual(r, "firefly" if oczekiwana != 5952 else "nbp", kwota)

    def test_correction_skips_payment_far_from_nbp(self):
        p.wyslij(599, self.db, self.dbp, self.spliit)
        self.linkuj({"currency_code": "PLN", "amount": "-120.00", "tags": [], "transaction_journal_id": "9"})
        wpisy = []
        old = p.log
        p.log = wpisy.append
        self.addCleanup(setattr, p, "log", old)
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=datetime.date(2026, 11, 20))
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=datetime.date(2026, 11, 20))
        self.assertEqual(len([x for x in wpisy if "poza ±10%" in x]), 1)   # logged once, not every run
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.update"), 0)
        r = self.db.execute("SELECT kurs_zrodlo FROM wyslane WHERE dokument = 599").fetchone()[0]
        self.assertEqual(r, "nbp")

    def test_correction_stops_after_limit_days(self):
        p.wyslij(599, self.db, self.dbp, self.spliit)            # receipt day 14.11.2026
        ostatni = datetime.date(2026, 11, 14) + datetime.timedelta(days=p.KOREKTA_DNI)
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=ostatni)   # last day: still polled
        zrodlo = lambda: self.db.execute("SELECT kurs_zrodlo FROM wyslane WHERE dokument = 599").fetchone()[0]
        self.assertEqual(zrodlo(), "nbp")
        self.linkuj({"currency_code": "PLN", "amount": "-60.10", "tags": [], "transaction_journal_id": "9"})
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=ostatni + datetime.timedelta(days=1))
        self.assertEqual(zrodlo(), "nbp")          # no longer polled; only the owner makes it final (HOM-1284)
        p.korekty_walut(self.db, self.dbp, self.spliit, dzis=ostatni)
        self.assertEqual(zrodlo(), "nbp-ready")
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.update"), 0)

    # --- HOM-1284 ---

    def sources(self):
        return tuple(self.db.execute("SELECT kurs_zrodlo, amount_source FROM wyslane WHERE dokument = 599").fetchone())

    def notes(self):
        return next(iter(self.spliit.wydatki.values()))["notes"]

    def send(self):
        return p.wyslij(599, self.db, self.dbp, self.spliit)

    def listed(self):
        """The list row of receipt 599."""
        return next(r for r in p.strona_listy(self.db, self.dbp, "x").split("<tr>") if "/599'" in r)

    def correct(self):
        p.korekty_walut(self.db, self.dbp, self.spliit)

    def page(self):
        text = p.strona_paragonu(self.db, self.dbp, 599, "x", self.spliit)
        return text, json.loads(text.split("id=dane>")[1].split("</script>")[0])

    def test_a1_bank_conversion_is_final(self):
        self.linkuj({"currency_code": "PLN", "amount": "-60.10", "foreign_currency_code": "EUR",
                     "foreign_amount": "14.00", "tags": [], "transaction_journal_id": "9"})
        self.send()
        self.assertEqual(self.sources(), ("firefly", "bank"))
        self.assertIsNone(self.page()[1]["waiting"])

    def test_a1_cash_and_partner_rate_is_final(self):
        with sqlite3.connect(self.plik) as w:
            w.execute("ALTER TABLE paragony ADD COLUMN platnosc TEXT")
        for kind, options in (("gotówka", {"payer": "owner", "platnosc": None}), (None, {"payer": "owner", "platnosc": "gotowka"}),
                              (None, {"payer": "partner", "platnosc": None})):
            with sqlite3.connect(self.plik) as w:
                w.execute("UPDATE paragony SET platnosc = ? WHERE dokument = 599", (kind,))
            p.zapisz_opcje(self.db, 599, options)
            self.day = datetime.date(2026, 12, 20)              # long after the limit: nothing to decide
            self.send()
            self.assertEqual(self.sources(), ("nbp-final", "nbp"), options)
            self.assertNotIn("do poprawki", self.notes())
            self.assertIsNone(self.page()[1]["waiting"])
            self.assertNotIn("do decyzji", self.listed())

    def test_a1_account_in_the_receipt_currency_makes_the_rate_final(self):
        for splits in ([{"currency_code": "EUR", "amount": "-14.00"}],
                       [{"currency_code": "EUR", "amount": "-9.00"}, {"currency_code": "EUR", "amount": "-5.00"}]):
            self.linkuj([dict(t, tags=[], transaction_journal_id=str(n)) for n, t in enumerate(splits)])
            self.send()
            self.assertEqual(self.sources(), ("nbp-final", "nbp"))

    def test_a2_estimate_is_provisional_and_the_bank_replaces_it(self):
        self.send()
        self.assertEqual(self.sources(), ("nbp", "nbp-estimate"))
        self.assertIn("do poprawki po wyciągu", self.notes())
        self.linkuj({"currency_code": "PLN", "amount": "-60.10", "tags": [], "transaction_journal_id": "9"})
        self.correct()
        self.assertEqual(self.sources()[0], "nbp-ready")
        self.send()
        self.assertEqual(self.sources(), ("firefly", "bank"))

    def test_a2_foreign_receipt_waits_14_days_then_asks(self):
        self.send()
        self.day = datetime.date(2026, 11, 28)                  # receipt day 14.11 + 14: still waiting
        self.assertNotIn("do decyzji", self.listed())
        self.assertEqual({k: self.page()[1]["waiting"][k] for k in ("overdue", "decided")}, {"overdue": False, "decided": False})
        self.send()
        self.day = datetime.date(2026, 11, 29)
        self.assertIn("do decyzji", self.listed())
        self.assertTrue(self.page()[1]["waiting"]["overdue"])
        with self.assertRaisesRegex(p.Blad, "Do decyzji"):
            self.send()
        self.assertEqual(self.spliit.wywolania.count("groups.expenses.update"), 1)

    def test_a2_decision_makes_the_estimate_final_and_can_be_withdrawn(self):
        self.send()
        self.day = datetime.date(2026, 11, 29)
        p.zapisz_opcje(self.db, 599, {"without_bank": True})
        self.assertNotIn("do decyzji", self.listed())
        self.correct()                                          # without a new send
        self.assertEqual(self.sources(), ("nbp-final", "nbp"))
        self.assertTrue(self.page()[1]["waiting"]["decided"])   # the box stays, so it can be cleared
        self.send()
        self.assertEqual(self.sources(), ("nbp-final", "nbp"))
        self.assertNotIn("do poprawki", self.notes())
        p.zapisz_opcje(self.db, 599, {"without_bank": False})
        self.correct()
        self.assertEqual(self.sources(), ("nbp", "nbp-estimate"))
        self.assertIn("do decyzji", self.listed())

    def test_a2_bank_wins_over_the_decision(self):
        p.zapisz_opcje(self.db, 599, {"without_bank": True})
        self.linkuj({"currency_code": "PLN", "amount": "-60.10", "tags": [], "transaction_journal_id": "9"})
        self.send()
        self.assertEqual(self.sources(), ("firefly", "bank"))

    def test_a2_bank_booked_after_the_decision_and_the_send_is_offered(self):
        p.zapisz_opcje(self.db, 599, {"without_bank": True})
        self.send()
        self.correct()
        self.assertEqual(self.sources(), ("nbp-final", "nbp"))
        self.linkuj({"currency_code": "PLN", "amount": "-60.10", "tags": [], "transaction_journal_id": "9"})
        self.correct()
        self.assertEqual(self.sources(), ("nbp-ready", "nbp-estimate"))
        self.send()
        self.assertEqual(self.sources(), ("firefly", "bank"))

    def test_a2_decision_stays_final_when_the_bank_gives_no_usable_amount(self):
        p.zapisz_opcje(self.db, 599, {"without_bank": True})
        self.send()
        self.linkuj({"currency_code": "PLN", "amount": "-59.40", "tags": [p.KURS_SZACOWANY], "transaction_journal_id": "9"})
        self.correct()
        self.assertEqual(self.sources(), ("nbp-final", "nbp"))

    def test_a2_linked_without_a_usable_amount_is_sent_then_asks(self):
        self.day = datetime.date(2026, 11, 29)
        self.linkuj({"currency_code": "PLN", "amount": "-59.40", "tags": [p.KURS_SZACOWANY], "transaction_journal_id": "9"})
        self.send()
        self.assertEqual(self.sources(), ("nbp", "nbp-estimate"))
        self.assertIn("do decyzji", self.listed())
        p.zapisz_opcje(self.db, 599, {"without_bank": True})
        self.correct()
        self.assertTrue(self.page()[1]["waiting"]["decided"])

    def test_a4_nearest_transaction_is_only_a_hint(self):
        def tx(amount, day, currency="PLN", **fields):
            return dict({"currency_code": currency, "amount": amount, "date": day + "T12:00:00+01:00", "tags": [],
                         "description": "Sklep <B>"}, **fields)
        self.spliit.tx = {"1": tx("65.60", "2026-11-14"),                               # over +10% of 59.52
                          "2": tx("60.50", "2026-11-14"),
                          "3": tx("60.10", "2026-11-15"),                               # nearest amount
                          "4": tx("60.10", "2026-11-17"),                               # same amount, more days
                          "5": tx("59.52", "2026-11-14"),                               # another receipt has it
                          "6": tx("59.52", "2026-11-08")}                               # over 5 days before
        with sqlite3.connect(self.plik) as w:
            w.execute("UPDATE paragony SET firefly_tx = '5' WHERE dokument = 590")
        text, _ = self.page()
        self.assertIn("/transactions/show/3'", text)
        self.assertIn("Sklep &lt;B&gt;", text)
        self.assertEqual(self.spliit.lists[0], {"type": "withdrawal", "start": "2026-11-09", "end": "2026-11-28", "limit": "500"})
        self.assertIsNone(p.paragon(self.dbp, 599)[0]["firefly_tx"])
        self.spliit.tx["7"] = tx("90.00", "2026-11-18", foreign_currency_code="EUR", foreign_amount="14.00")
        self.assertIn("/transactions/show/7'", self.page()[0])                          # the same amount in EUR
        self.linkuj(tx("60.10", "2026-11-15"))
        self.assertNotIn("najbliższa", self.page()[0])

    def test_a4_no_hint_for_cash_or_when_a_service_fails(self):
        self.spliit.tx = {"3": {"currency_code": "PLN", "amount": "60.10", "date": "2026-11-15", "description": "x"}}
        self.assertIn("najbliższa", self.page()[0])
        self.spliit.kurs = {}                                   # no NBP rate
        self.assertNotIn("najbliższa", self.page()[0])
        p.zapisz_opcje(self.db, 599, {"platnosc": "gotowka"})
        self.spliit.lists.clear()
        self.page()
        self.assertEqual(self.spliit.lists, [])

    def test_no_nbp_rate_refuses(self):
        self.spliit.kurs = {}
        with self.assertRaisesRegex(p.Blad, "kursu NBP z 14.11.2026"):
            p.wyslij(599, self.db, self.dbp, self.spliit)
        self.assertEqual(self.spliit.wydatki, {})

    def test_same_currency_has_no_original_fields_and_old_store_gets_column(self):
        w = p.wyslij(590, self.db, self.dbp, self.spliit)
        self.assertNotIn("originalAmount", self.spliit.wydatki[w["expense_id"]])
        stara = os.path.join(self.dir.name, "stara.sqlite")
        with sqlite3.connect(stara) as c:
            c.execute("CREATE TABLE wyslane (dokument INTEGER PRIMARY KEY, expense_id TEXT NOT NULL,"
                      " zdjecie TEXT NOT NULL, stan TEXT NOT NULL, kwota_gr INTEGER, ja_gr INTEGER,"
                      " partnerka_gr INTEGER, wyslano TEXT, firefly_tag INTEGER NOT NULL DEFAULT 0, blad TEXT)")
        db = p.baza(stara)
        self.addCleanup(db.close)
        self.assertIn("kurs_zrodlo", [r["name"] for r in db.execute("PRAGMA table_info(wyslane)")])


class BankAmount(Baza):
    """HOM-1283: with a linked Firefly transaction the bank's amount is the final one; a difference
    above BANK_DIFF_MAX waits for the owner's decision. Receipt 590 = 14.00 zł."""

    def setUp(self):
        super().setUp()
        self.spliit = FakeSwiat()
        secret = os.path.join(self.dir.name, "firefly")
        with open(secret, "w") as f:
            f.write("token\n")
        self.addCleanup(setattr, p, "SEKRET_FIREFLY", p.SEKRET_FIREFLY)
        p.SEKRET_FIREFLY = secret

    def link(self, amount, **fields):
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 590")
        self.spliit.tx["77"] = dict({"currency_code": "PLN", "amount": amount, "tags": [p.TAG],
                                     "transaction_journal_id": "9"}, **fields)

    def amount(self):
        """The `amount` part of the page data, read from Firefly on every load."""
        page = p.strona_paragonu(self.db, self.dbp, 590, "x", self.spliit)
        return json.loads(page.split("id=dane>")[1].split("</script>")[0])["podzial"]["amount"]

    def row(self):
        return dict(self.db.execute("SELECT * FROM wyslane WHERE dokument = 590").fetchone())

    def expense(self):
        return next(iter(self.spliit.wydatki.values()))

    def listed(self):
        return p.strona_listy(self.db, self.dbp, "x")

    def refresh(self, day=datetime.date(2026, 11, 20)):
        p.refresh_bank_amounts(self.db, self.dbp, self.spliit, day)

    @staticmethod
    def choice(choice, bank=1600, receipt=1400):
        return {"amount": {"choice": choice, "bank": bank, "receipt": receipt}}

    def test_a1_bank_amount_replaces_the_receipt_amount(self):
        self.link("-14.51")
        self.assertEqual(self.amount(), {"bank": 1451, "receipt": 1400, "currency": "PLN", "source": "bank", "open": False})
        self.assertEqual(self.post({})[0], 200)
        self.assertEqual(self.expense()["amount"], 1451)
        self.assertEqual({x["participantId"]: x["shares"] for x in self.expense()["paidFor"]}, {"pj": 726, "pw": 725})
        self.assertEqual((self.row()["amount_source"], self.row()["kwota_gr"]), ("bank", 1451))
        self.assertIn("Kwota z banku 14,51 zł, na paragonie 14,00 zł: rozliczona kwota z banku.", self.expense()["notes"])

    def test_pln_receipt_waits_10_days_then_asks(self):
        """HOM-1284 A2: receipt day 16.11."""
        self.post({})
        self.day = datetime.date(2026, 11, 26)
        self.assertNotIn("do decyzji", self.listed())
        self.day = datetime.date(2026, 11, 27)
        self.assertIn("do decyzji", self.listed())
        status, answer = self.post({})
        self.assertEqual(status, 400)
        self.assertIn("Do decyzji", answer["blad"])
        status, answer = self.post({"without_bank": True})
        self.assertEqual((status, answer["waiting"]["decided"]), (200, True))
        self.assertNotIn("do decyzji", self.listed())
        self.link("-14.00")
        self.assertEqual(self.post({"without_bank": False})[1]["waiting"], None)        # the bank's amount is there
        self.assertNotIn("do decyzji", self.listed())
        self.assertEqual(self.post({"without_bank": 1})[0], 400)

    def test_nearest_transaction_of_a_pln_receipt(self):
        self.spliit.tx["8"] = {"currency_code": "PLN", "amount": "14.20", "date": "2026-11-17", "description": "Sklep"}
        page = p.strona_paragonu(self.db, self.dbp, 590, "x", self.spliit)
        self.assertIn("/transactions/show/8'", page)
        self.assertEqual(self.spliit.nbp, [])

    def test_a1_source_without_a_difference_and_without_a_link(self):
        self.post({})
        self.assertEqual(self.row()["amount_source"], "receipt")
        self.link("-14.00")
        self.post({})
        self.assertEqual(self.row()["amount_source"], "bank")
        self.assertNotIn("Kwota z banku", self.expense()["notes"])

    def test_a2_threshold_is_one_unit_inclusive_both_ways(self):
        for bank, waits in (("15.00", False), ("15.01", True), ("13.00", False), ("12.99", True)):
            with self.subTest(bank):
                self.link(bank)
                self.assertEqual(self.amount()["open"], waits)
                self.assertEqual(self.post({})[0], 400 if waits else 200)

    def test_a2_difference_above_the_threshold_waits_for_the_decision(self):
        self.link("-16.00")
        status, answer = self.post({})
        self.assertEqual(status, 400)
        self.assertIn("Do decyzji: w Firefly 16,00 zł, na paragonie 14,00 zł", answer["blad"])
        self.assertEqual(self.spliit.wydatki, {})
        self.assertIn("do decyzji", self.listed())
        self.assertEqual(self.amount(), {"bank": 1600, "receipt": 1400, "currency": "PLN", "source": "receipt", "open": True})
        for choice, total in (("bank", 1600), ("receipt", 1400)):
            with self.subTest(choice):
                self.assertEqual(self.post(self.choice(choice))[0], 200)
                self.assertEqual((self.expense()["amount"], self.row()["amount_source"]), (total, choice))
                self.assertNotIn("do decyzji", self.listed())
                self.assertNotIn("kwota z banku czeka", self.listed())
                self.assertEqual(self.post({})[0], 200)              # remembered
        self.assertIn("rozliczona kwota z paragonu", self.expense()["notes"])

    def test_choice_holds_only_for_the_amounts_it_was_made_on(self):
        self.link("-16.00")
        self.post(self.choice("receipt"))
        self.link("-17.00")
        self.assertEqual(self.post({})[0], 400)
        self.assertEqual(self.post(self.choice("bank"))[0], 400)     # the page still showed 16.00
        self.assertEqual(self.expense()["amount"], 1400)
        self.link("-16.00")
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET suma_gr = 1300 WHERE dokument = 590")
        self.assertEqual(self.post({})[0], 400)

    def test_receipt_amount_can_be_chosen_below_the_threshold(self):
        self.link("-14.50")
        self.post(self.choice("receipt", 1450))
        self.assertEqual((self.expense()["amount"], self.row()["amount_source"]), (1400, "receipt"))

    def test_bad_choice_refused(self):
        for bad in ("bank", {"choice": "x", "bank": 1, "receipt": 1}, {"choice": "bank", "bank": "1", "receipt": 1},
                    {"choice": "bank", "bank": True, "receipt": 1}, {"choice": "bank"}):
            self.assertRaises(p.Blad, p.sprawdz_opcje, {"amount": bad})

    def test_correction_with_any_difference_asks(self):
        """The correction may already hold the difference: it must not be counted twice."""
        p.zapisz_opcje(self.db, 590, {"korekta": {"gr": 50, "opis": "z wyciągu"}})
        self.link("-14.50")
        self.assertTrue(self.amount()["open"])
        self.link("-14.00")
        self.assertFalse(self.amount()["open"])
        self.post({})
        self.assertEqual(self.expense()["amount"], 1450)

    def test_firefly_down_refuses_a_deleted_transaction_does_not(self):
        self.link("-14.00")
        real = self.spliit

        def down(req, timeout=None):
            if "/api/v1/" in req.full_url:
                raise urllib.error.URLError("down")
            return real(req, timeout)
        self.spliit = down
        status, answer = self.post({})
        self.assertEqual(status, 400)
        self.assertIn("kwoty z banku", answer["blad"])
        self.assertEqual(real.wydatki, {})
        self.spliit = real
        del real.tx["77"]
        self.assertEqual(self.post({})[0], 200)
        self.assertEqual(self.row()["amount_source"], "receipt")

    def test_which_transactions_give_a_bank_amount(self):
        pln = {"currency_code": "PLN", "tags": []}
        eur = dict(pln, foreign_currency_code="EUR", foreign_amount="3.30")
        for splits, currency, expected in (
                ([dict(pln, amount="-10.00"), dict(pln, amount="4.00")], "PLN", 1400),
                ([dict(pln, amount="14.00", foreign_currency_code=None, foreign_amount=None)], "PLN", 1400),
                ([dict(eur, amount="14.20")], "EUR", 330),
                ([dict(eur, amount="14.20", tags=[p.KURS_SZACOWANY])], "EUR", 330),     # the foreign number is real
                ([dict(eur, amount="14.20", tags=[p.KURS_SZACOWANY])], "PLN", None),    # the PLN one is an estimate
                ([dict(pln, amount="14.00")], "EUR", None),
                ([dict(pln, amount="10.00"), {"currency_code": "EUR", "amount": "4"}], "PLN", None),
                ([], "PLN", None), ([dict(pln, amount="0")], "PLN", None)):
            self.assertEqual(p.bank_total(splits, currency), expected, (splits, currency))

    def test_ignored_link_means_the_receipt_amount(self):
        self.link("-16.00")
        p.zapisz_opcje(self.db, 590, {"payer": "partner"})
        self.assertEqual(self.amount()["bank"], None)
        self.assertNotIn("do decyzji", self.listed())
        self.assertEqual(self.post({})[0], 200)
        self.assertEqual((self.expense()["amount"], self.row()["amount_source"]), (1400, "receipt"))

    def test_sent_before_the_link_waits_for_the_owner(self):
        self.post({})
        self.link("-14.50")
        self.refresh()
        self.assertIn("kwota z banku czeka", self.listed())
        self.assertEqual(self.expense()["amount"], 1400)             # nothing is sent by itself
        self.post({})
        self.assertNotIn("kwota z banku czeka", self.listed())
        self.assertEqual(self.expense()["amount"], 1450)

    def test_amount_accepted_from_spliit_is_final(self):
        self.post({})
        key = next(iter(self.spliit.wydatki))
        self.spliit.wydatki[key] = dict(self.spliit.wydatki[key], amount=1500, paidFor=[
            {"participantId": "pj", "shares": 750}, {"participantId": "pw", "shares": 750}])
        self.post({"decision": "accept", "seen": self.post({})[1]["state"]})
        self.assertEqual(self.row()["amount_source"], "spliit")
        for bank in ("-14.50", "-16.00"):
            self.link(bank)
            self.refresh()
            self.assertNotIn("kwota z banku czeka", self.listed())
            self.assertNotIn("do decyzji", self.listed())

    def test_refresh_only_recent_receipts_and_only_the_current_link(self):
        self.link("-16.00")
        self.refresh(datetime.date(2026, 11, 16) + datetime.timedelta(days=p.KOREKTA_DNI + 1))
        self.assertNotIn("do decyzji", self.listed())
        self.refresh()
        self.assertIn("do decyzji", self.listed())
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET firefly_tx = '78' WHERE dokument = 590")
        self.assertNotIn("do decyzji", self.listed())                # the amount of another transaction

    def test_refresh_stops_when_firefly_is_down(self):
        with sqlite3.connect(self.store) as w:
            w.execute("INSERT INTO paragony SELECT 591, 1, sklep, data, suma_gr, 0, '[]', odczytano, '78', 'PLN'"
                      " FROM paragony WHERE dokument = 590")
        self.link("-16.00")
        down = unittest.mock.Mock(side_effect=urllib.error.URLError("down"))
        p.refresh_bank_amounts(self.db, self.dbp, down, datetime.date(2026, 11, 20))
        self.assertEqual(down.call_count, 1)

    def test_foreign_receipt(self):
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET waluta = 'EUR', data = '2026-11-14' WHERE dokument = 590")
        self.post({})
        self.assertEqual(self.row()["amount_source"], "nbp-estimate")
        eur = {"foreign_currency_code": "EUR"}
        self.link("-61.00", foreign_amount="14.20", **eur)           # below the threshold
        self.refresh()
        p.korekty_walut(self.db, self.dbp, self.spliit, datetime.date(2026, 11, 20))
        self.assertIn("kwota z banku czeka", self.listed())
        self.post({})
        self.assertEqual((self.expense()["amount"], self.expense()["originalAmount"]), (6100, 1420))
        self.assertEqual(self.row()["amount_source"], "bank")
        self.link("-80.00", foreign_amount="19.00", **eur)           # no silent NBP rate any more
        self.assertIn("w Firefly 19,00 EUR, na paragonie 14,00 EUR", self.post({})[1]["blad"])
        self.post(self.choice("bank", 1900))
        self.assertEqual((self.expense()["amount"], self.expense()["originalAmount"]), (8000, 1900))
        self.link("-60.00")                                          # PLN only, near NBP: the bank's amount
        self.post({})
        self.assertEqual((self.expense()["amount"], self.row()["amount_source"]), (6000, "bank"))

    def test_old_version_can_still_write_to_the_store(self):
        self.db.execute("DROP TABLE wyslane")
        self.db.execute("CREATE TABLE wyslane (dokument INTEGER PRIMARY KEY, expense_id TEXT NOT NULL, zdjecie TEXT"
                        " NOT NULL, stan TEXT NOT NULL, kwota_gr INTEGER, ja_gr INTEGER, partnerka_gr INTEGER,"
                        " wyslano TEXT, firefly_tag INTEGER NOT NULL DEFAULT 0, blad TEXT, kurs_zrodlo TEXT, snapshot TEXT)")
        self.db.execute("INSERT INTO wyslane (dokument, expense_id, zdjecie, stan) VALUES (590, 'e', 'z', 'wyslano')")
        self.db.commit()
        p.baza().close()
        self.assertIsNone(self.row()["amount_source"])
        self.link("-14.50")
        self.refresh()
        self.assertIn("kwota z banku czeka", self.listed())
        self.db.execute("INSERT INTO wyslane (dokument, expense_id, zdjecie, stan) VALUES (591, 'e', 'z', 'nowy')")
        self.db.execute("INSERT OR REPLACE INTO opcje VALUES (590, 0, '', NULL)")


class Firefly(Baza):
    def test_tag_added_once_with_existing_tags(self):
        wyslane = []

        def opener(req, timeout=None):
            if req.get_method() == "PUT":
                wyslane.append(json.loads(req.data))
                return Odpowiedz(b"{}")
            tags = ["stary"] + ([p.TAG] if wyslane else [])
            return Odpowiedz(json.dumps({"data": {"attributes": {"transactions": [
                {"transaction_journal_id": 77, "tags": tags}]}}}).encode())

        sek = os.path.join(self.dir.name, "pat")
        with open(sek, "w") as f:
            f.write("tok\n")
        old = p.SEKRET_FIREFLY
        p.SEKRET_FIREFLY = sek
        self.addCleanup(setattr, p, "SEKRET_FIREFLY", old)
        self.assertTrue(p.oznacz_w_firefly("12", opener))
        self.assertTrue(p.oznacz_w_firefly("12", opener))
        self.assertEqual(len(wyslane), 1)
        self.assertEqual(wyslane[0]["transactions"], [{"transaction_journal_id": "77", "tags": ["stary", p.TAG]}])
        self.assertFalse(wyslane[0]["apply_rules"])

    def test_split_transaction_not_touched(self):
        def opener(req, timeout=None):
            self.assertEqual(req.get_method(), "GET")
            return Odpowiedz(json.dumps({"data": {"attributes": {"transactions": [{}, {}]}}}).encode())
        sek = os.path.join(self.dir.name, "pat")
        with open(sek, "w") as f:
            f.write("tok")
        old = p.SEKRET_FIREFLY
        p.SEKRET_FIREFLY = sek
        self.addCleanup(setattr, p, "SEKRET_FIREFLY", old)
        self.assertFalse(p.oznacz_w_firefly(5, opener))


class Kontrakt(Baza):
    def test_contract_passes_and_cleans_up(self):
        self.assertIn("działają", p.kontrakt(self.spliit))
        self.assertEqual(self.spliit.wydatki, {})
        self.assertTrue(os.path.exists(os.path.join(p.SPLIIT_ZDJECIA, p.TEST_ZDJECIE)))
        self.assertRegex(p.TEST_ZDJECIE, r"^[A-Za-z0-9_-]{16,64}\.png$")

    def test_contract_detects_changed_amounts_and_deletes(self):
        orig = self.spliit.zapis

        def zle(v, docs):
            e = orig(v, docs)
            e["amount"] = v["amount"] * 100
            return e
        self.spliit.zapis = zle
        with self.assertRaisesRegex(p.Blad, "inne kwoty"):
            p.kontrakt(self.spliit)
        self.assertEqual(self.spliit.wydatki, {})

    def test_health(self):
        self.assertEqual(p.zdrowie()[0], 503)
        w = p.kontrakt_do_stanu(self.spliit)
        self.assertTrue(w["ok"])
        self.assertEqual(p.zdrowie()[0], 200)
        self.assertEqual(p.zdrowie(time.time() + p.TEST_WAZNY + 1)[0], 503)
        self.assertIn("ok", p.stan_kontraktu())
        self.spliit.grupy = {}
        self.assertFalse(p.kontrakt_do_stanu(self.spliit)["ok"])
        status, tekst = p.zdrowie()
        self.assertEqual(status, 503)
        self.assertNotIn("Grupa", tekst)          # no details without login
        self.assertIn("nie istnieje", p.stan_kontraktu())


class Grupy(unittest.TestCase):
    """HOM-541: group summary for the Homepage tile, without ids."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        sek = os.path.join(self.dir.name, "spliit")
        with open(sek, "w") as f:
            f.write("grupa=TAJNAGRUPA1\ntest=TESTOWA\ngrupy=TESTOWA, TAJNAGRUPA1 ,BRAK\n")
        for nazwa, wartosc in (("SEKRET_SPLIIT", sek), ("STAN", self.dir.name), ("NA_STRONE", 2)):
            self.addCleanup(setattr, p, nazwa, getattr(p, nazwa))
            setattr(p, nazwa, wartosc)
        jan, marta = {"id": "pj", "name": "Jan"}, {"id": "pw", "name": "Martyna"}
        self.wydatki = [
            {"amount": 13180, "splitMode": "BY_AMOUNT", "paidBy": jan, "expenseDate": "2026-11-16T00:00:00.000Z",
             "paidFor": [{"participant": jan, "shares": 9928}, {"participant": marta, "shares": 3252}]},
            {"amount": 1001, "splitMode": "EVENLY", "paidBy": marta, "expenseDate": "2026-11-18T00:00:00.000Z",
             "paidFor": [{"participant": jan, "shares": 1}, {"participant": marta, "shares": 1}]},
            {"amount": 10000, "splitMode": "BY_PERCENTAGE", "paidBy": jan, "expenseDate": "2026-11-01T00:00:00.000Z",
             "paidFor": [{"participant": jan, "shares": 7000}, {"participant": marta, "shares": 3000}]},
            {"amount": 900, "splitMode": "BY_SHARES", "paidBy": jan, "expenseDate": "2026-11-02T00:00:00.000Z",
             "paidFor": [{"participant": jan, "shares": 200}, {"participant": marta, "shares": 100}]},
            {"amount": 5000, "splitMode": "EVENLY", "paidBy": marta, "isReimbursement": True,
             "expenseDate": "2026-11-20T00:00:00.000Z", "paidFor": [{"participant": jan, "shares": 1}]},
        ]
        self.grupy = {"TAJNAGRUPA1": {"id": "TAJNAGRUPA1", "name": "Mieszkanie", "currency": "zł",
                                      "participants": [jan, marta]}}
        self.wywolania = []

    def opener(self, req, timeout=None):
        u = urllib.parse.urlsplit(req.full_url)
        proc = u.path.rsplit("/", 1)[1]
        wej = json.loads(urllib.parse.parse_qs(u.query)["input"][0])["json"]
        self.wywolania.append((proc, wej.get("cursor")))
        if proc == "groups.get":
            wynik = {"group": self.grupy.get(wej["groupId"])}
        elif proc == "groups.expenses.list":
            k, n = wej["cursor"], wej["limit"]
            wynik = {"expenses": self.wydatki[k:k + n], "hasMore": k + n < len(self.wydatki), "nextCursor": k + n}
        elif proc == "groups.balances.list":
            wynik = {"balances": {"pj": {"paid": 0, "paidFor": 0, "total": 3912},
                                  "pw": {"paid": 0, "paidFor": 0, "total": -3912}},
                     "reimbursements": [{"from": "pw", "to": "pj", "amount": 3912}]}
        else:
            raise AssertionError(proc)
        return Odpowiedz(json.dumps({"result": {"data": {"json": wynik}}}).encode())

    def test_ids_without_test_group(self):
        self.assertEqual(p.id_grup(p.konfiguracja()), ["TAJNAGRUPA1", "BRAK"])

    def test_summary_pages_splits_and_no_ids(self):
        w = p.grupy_do_stanu(self.opener)
        self.assertTrue(w["ok"])
        g, brak = w["grupy"]
        self.assertEqual(g["nazwa"], "Mieszkanie")
        self.assertEqual(g["wydatki"], 4)                      # reimbursement not counted
        self.assertEqual(g["suma"], 13180 + 1001 + 10000 + 900)
        self.assertEqual(g["ja"]["udzial"] + g["partnerka"]["udzial"], g["suma"])
        self.assertEqual(g["partnerka"]["udzial"], round(3252 + 500.5 + 3000 + 300))
        self.assertEqual(g["ja"]["zaplacil"], 13180 + 10000 + 900)
        self.assertEqual(g["partnerka"]["zaplacil"], 1001)
        self.assertEqual(g["partnerka"]["saldo"], -3912)
        self.assertEqual(g["splaty"], [{"od": "Martyna", "do": "Jan", "kwota": 3912}])
        self.assertEqual(g["ostatni"], "2026-11-18")
        self.assertIsNone(brak["nazwa"])
        self.assertIn("nie istnieje", brak["blad"])
        lista = [c for proc, c in self.wywolania if proc == "groups.expenses.list"]
        self.assertEqual(lista, [0, 2, 4])                    # all pages read
        with open(os.path.join(self.dir.name, "spliit.json"), encoding="utf-8") as f:
            tekst = f.read()
        for tajne in ("TAJNAGRUPA1", "TESTOWA", "BRAK", '"pj"', '"pw"'):
            self.assertNotIn(tajne, tekst)

    def test_spliit_down_is_an_error_on_the_tile(self):
        def zepsuty(req, timeout=None):
            raise urllib.error.URLError("refused")
        w = p.grupy_do_stanu(zepsuty)
        self.assertTrue(w["ok"])
        self.assertTrue(all(g["blad"].startswith("Spliit nie odpowiada") for g in w["grupy"]))


class Kaucja(Baza):
    """HOM-1247: a deposit stays out of the split by default; kept packaging, a correction and
    the cash-or-bank choice are settled here and the computed amount goes to Spliit."""

    def setUp(self):
        super().setUp()
        self.plik = self.dbp.execute("PRAGMA database_list").fetchone()[2]
        with sqlite3.connect(self.plik) as w:
            w.execute("ALTER TABLE paragony ADD COLUMN platnosc TEXT")
            w.execute("INSERT INTO paragony VALUES (700, 1, 'Hurtownia', '2026-11-20', 2400, 0, '[]',"
                      " '2026-11-20T10:00:00', NULL, 'PLN', 'karta')")
            w.execute("INSERT INTO pozycje VALUES (700, 1, 'Piwo', 'piwo', 1, 1400, 'napoje')")
            w.execute(f"INSERT INTO pozycje VALUES (700, 2, 'Kaucja skrzynka', 'kaucja skrzynka', 1, 1000, '{p.KAUCJA}')")
        with open(os.path.join(p.ZDJECIA, "700.jpg"), "wb") as f:
            f.write(jpeg(800, 1200))
        self.rec, self.poz = p.paragon(self.dbp, 700)

    def gotowka_z_transakcja(self):
        with sqlite3.connect(self.plik) as w:
            w.execute("UPDATE paragony SET platnosc = 'gotówka', firefly_tx = '77' WHERE dokument = 700")
        self.rec, self.poz = p.paragon(self.dbp, 700)

    def test_a1_deposit_out_of_split_by_default(self):
        wyb = p.wybory(self.db, 700, self.poz)
        self.assertEqual(wyb, {1: "w", 2: p.POZA})
        d = p.podzial(self.rec, self.poz, wyb)
        self.assertEqual((d["kwota"], d["ja"], d["partnerka"], d["kaucja"], d["rabat"]), (1400, 700, 700, 1000, 0))
        w = p.wyslij(700, self.db, self.dbp, self.spliit)
        e = self.spliit.wydatki[w["expense_id"]]
        self.assertEqual(e["amount"], 1400)
        self.assertIn("Kaucja poza podziałem: 10,00 zł", e["notes"])

    def test_a5_kept_packaging_and_correction_change_amount_sent(self):
        p.zapisz_wybory(self.db, 700, self.poz, {"2": "w"})          # packaging kept: a real cost
        self.assertEqual(p.podzial(self.rec, self.poz, p.wybory(self.db, 700, self.poz))["kwota"], 2400)
        p.zapisz_wybory(self.db, 700, self.poz, {"2": p.POZA})        # returned again
        p.zapisz_opcje(self.db, 700, {"korekta": {"gr": -200, "opis": "zwrot za butelki"}})
        op = p.opcje(self.db, 700)
        d = p.podzial(self.rec, self.poz, p.wybory(self.db, 700, self.poz), op["korekta"])
        self.assertEqual((d["kwota"], d["partnerka"], d["korekta"]), (1200, 600, -200))
        w = p.wyslij(700, self.db, self.dbp, self.spliit)
        e = self.spliit.wydatki[w["expense_id"]]
        self.assertEqual((e["amount"], w["podzial"]["partnerka"]), (1200, 600))
        self.assertIn("Korekta: -2,00 zł (zwrot za butelki)", e["notes"])

    def test_deposit_choice_not_remembered_and_only_for_deposits(self):
        p.zapisz_wybory(self.db, 700, self.poz, {"2": "w"})
        self.db.execute("DELETE FROM wybory")
        self.assertEqual(p.wybory(self.db, 700, self.poz)[2], p.POZA)  # no suggestion for deposits
        with self.assertRaises(p.Blad):
            p.zapisz_wybory(self.db, 700, self.poz, {"1": p.POZA})

    def test_bad_correction_refused(self):
        for zle in ({"gr": "10"}, {"gr": 1.5}, {"gr": True}, {"gr": 10 ** 9}, {"gr": 0, "opis": "x" * 201}):
            with self.assertRaises(p.Blad):
                p.sprawdz_opcje({"korekta": zle})
        with self.assertRaises(p.Blad):                                # nothing left to split
            p.podzial(self.rec, self.poz, p.wybory(self.db, 700, self.poz), -1400)

    def test_a2_cash_with_bank_transaction_needs_a_choice(self):
        self.gotowka_z_transakcja()
        self.assertTrue(p.sprzecznosc(self.rec, p.opcje(self.db, 700)))
        strona = p.strona_paragonu(self.db, self.dbp, 700, "x")
        self.assertIn('"sprzecznosc": true', strona)
        with self.assertRaisesRegex(p.Blad, "gotówka"):
            p.wyslij(700, self.db, self.dbp, self.spliit)
        self.assertEqual(self.spliit.wydatki, {})
        with self.assertRaises(p.Blad):
            p.sprawdz_opcje({"platnosc": "karta kredytowa"})
        p.zapisz_opcje(self.db, 700, {"platnosc": "gotowka"})          # cash: the bank link is ignored
        self.assertFalse(p.sprzecznosc(self.rec, p.opcje(self.db, 700)))
        w = p.wyslij(700, self.db, self.dbp, self.spliit)               # FakeSpliit has no Firefly: a call would fail
        self.assertIsNone(w["firefly_tag"])
        self.assertEqual(self.spliit.wydatki[w["expense_id"]]["amount"], 1400)
        sek = os.path.join(self.dir.name, "pat")                       # the 10-minute loop skips it too
        with open(sek, "w") as f:
            f.write("tok\n")
        old = p.SEKRET_FIREFLY
        p.SEKRET_FIREFLY = sek
        self.addCleanup(setattr, p, "SEKRET_FIREFLY", old)
        firefly = []

        def opener(req, timeout=None):
            firefly.append(req.full_url)
            return Odpowiedz(json.dumps({"data": {"attributes": {"transactions": [
                {"transaction_journal_id": 9, "tags": []}]}}}).encode())
        p.tagi_firefly(self.db, self.dbp, opener)
        self.assertEqual(firefly, [])

    def test_a2_bank_choice_keeps_the_link(self):
        self.gotowka_z_transakcja()
        p.zapisz_opcje(self.db, 700, {"platnosc": "konto"})
        self.assertFalse(p.sprzecznosc(self.rec, p.opcje(self.db, 700)))
        self.assertEqual(p.obowiazujaca(self.rec, p.opcje(self.db, 700))["firefly_tx"], "77")
        p.zapisz_opcje(self.db, 700, {"platnosc": "gotowka"})
        self.assertIsNone(p.obowiazujaca(self.rec, p.opcje(self.db, 700))["firefly_tx"])


class Payer(Baza):
    """HOM-1248: the page shows how the receipt was paid and suggests who paid; the owner confirms."""

    def setUp(self):
        super().setUp()
        self.db.execute("DELETE FROM opcje")
        self.db.execute("DELETE FROM payers")
        self.db.commit()
        self.store = self.dbp.execute("PRAGMA database_list").fetchone()[2]
        with sqlite3.connect(self.store) as w:
            w.execute("ALTER TABLE paragony ADD COLUMN platnosc TEXT")
            w.execute("ALTER TABLE paragony ADD COLUMN card_last4 TEXT")

    def paid(self, kind, last4="", tx=None):
        with sqlite3.connect(self.store) as w:
            w.execute("UPDATE paragony SET platnosc = ?, card_last4 = ?, firefly_tx = ? WHERE dokument = 590", (kind, last4, tx))
        return p.paragon(self.dbp, 590)[0]

    def page(self):
        text = p.strona_paragonu(self.db, self.dbp, 590, "x")
        return text, json.loads(text.split("id=dane>")[1].split("</script>")[0])

    def suggest(self, rec, day="2026-12-20", **kwargs):
        return p.suggest_payer(rec, p.known_cards(self.db), datetime.date.fromisoformat(day), **kwargs)

    def send(self):
        return p.wyslij(590, self.db, self.dbp, self.spliit)

    def test_a1_cash_without_transaction_suggests_owner_to_confirm(self):
        self.paid("gotówka")
        text, data = self.page()
        self.assertIn("Płatność: gotówka (z paragonu)", text)
        self.assertEqual((data["suggestion"]["payer"], data["opcje"]["payer"]), ("owner", None))
        with self.assertRaisesRegex(p.Blad, "kto zapłacił"):            # a suggestion is not a choice
            self.send()
        self.assertEqual(self.spliit.wydatki, {})
        p.zapisz_opcje(self.db, 590, {"payer": "owner"})
        self.assertEqual(self.send()["wynik"], "utworzono")

    def test_a2_partner_card_suggests_partner_without_discrepancy(self):
        rec = self.paid("karta", "4321")
        self.assertIsNone(self.suggest(rec)["payer"])                   # unknown card after the grace period
        p.remember_card(self.db, rec, "partner")
        self.assertEqual((self.suggest(rec)["payer"], self.suggest(rec)["discrepancy"]), ("partner", False))
        self.day = datetime.date(2026, 12, 20)
        self.assertNotIn("do decyzji", p.strona_listy(self.db, self.dbp, "x"))

    def test_a3_cash_with_bank_transaction_needs_a_choice(self):
        self.paid("gotówka", tx="77")
        _, data = self.page()
        self.assertIsNone(data["suggestion"]["payer"])
        self.assertIn("gotówka", data["suggestion"]["text"])
        self.assertIn("transakcja z konta", data["suggestion"]["text"])
        p.zapisz_opcje(self.db, 590, {"platnosc": "gotowka"})
        with self.assertRaisesRegex(p.Blad, "kto zapłacił"):
            self.send()
        p.zapisz_opcje(self.db, 590, {"platnosc": None, "payer": "partner"})   # enough: the link is not this receipt
        self.assertIsNone(self.send()["firefly_tag"])

    def test_missing_transaction_is_a_discrepancy_only_for_the_owners_card_after_grace(self):
        rec = self.paid("karta", "1111")
        p.remember_card(self.db, rec, "owner")
        self.assertFalse(self.suggest(rec, "2026-11-26")["discrepancy"])    # receipt day 16.11 + 10
        self.assertTrue(self.suggest(rec, "2026-11-27")["discrepancy"])
        for kind in ("gotówka", "BLIK", "przelew", "nieznana"):
            self.assertFalse(self.suggest(self.paid(kind))["discrepancy"], kind)

    def test_linked_transaction_suggests_owner_unless_facts_disagree(self):
        rec = self.paid("karta", "4321", "77")
        self.assertEqual(self.suggest(rec)["payer"], "owner")
        self.assertIsNone(self.suggest(rec, shared=True)["payer"])
        self.assertIsNone(self.suggest(rec, shared=None)["payer"])
        p.remember_card(self.db, rec, "partner")
        self.assertIsNone(self.suggest(rec)["payer"])

    def test_shared_account_from_firefly(self):
        rec = self.paid("karta", tx="77")
        self.assertFalse(p.on_shared_account(rec, None))                    # no list: Firefly is not asked
        def answer(path, opener=None):
            return {"data": {"attributes": {"transactions": [{"source_id": "5"}]}}}
        for accounts, reply, expected in (({"5"}, answer, True), ({"6"}, answer, False),
                                          ({"5"}, unittest.mock.Mock(side_effect=OSError), None)):
            with unittest.mock.patch.object(p, "SHARED_ACCOUNTS", accounts), unittest.mock.patch.object(p, "firefly", reply):
                self.assertIs(p.on_shared_account(rec), expected)

    def test_partner_as_payer_goes_to_spliit(self):
        p.zapisz_opcje(self.db, 590, {"payer": "partner"})
        form = []
        save = p.zapisz_wydatek
        with unittest.mock.patch.object(p, "zapisz_wydatek", lambda g, e, v, *a: form.append(v) or save(g, e, v, *a)):
            w = self.send()
        self.assertEqual(form[0]["paidBy"], "pw")
        self.assertIn("płaci Martyna", form[0]["notes"])
        self.assertEqual(w["podzial"]["ja"] + w["podzial"]["partnerka"], 1400)

    def test_rounding_remainder_stays_with_the_payer(self):
        items = [poz(1, 1001)]
        for payer, owner in ((None, 501), ("owner", 501), ("partner", 500)):
            self.assertEqual(p.podzial({"suma_gr": 1001}, items, {1: "w"}, payer=payer)["ja"], owner)

    def test_old_store_opens_and_the_old_version_can_still_write_to_it(self):
        path = os.path.join(self.dir.name, "old.sqlite")
        with sqlite3.connect(path) as w:
            w.execute("CREATE TABLE opcje (dokument INTEGER PRIMARY KEY, korekta_gr INTEGER NOT NULL DEFAULT 0,"
                      " korekta_opis TEXT, platnosc TEXT)")
            w.execute("INSERT INTO opcje VALUES (1, -200, 'x', 'konto')")
        db = p.baza(path)
        self.addCleanup(db.close)
        self.assertEqual(p.opcje(db, 1), {"korekta": -200, "opis": "x", "platnosc": "konto", "payer": None, "amount": None, "without_bank": False})
        p.zapisz_opcje(db, 1, {"payer": "partner"})
        db.execute("INSERT OR REPLACE INTO opcje VALUES (?,?,?,?)", (1, 0, "", None))   # the code before HOM-1248
        self.assertEqual(p.opcje(db, 1)["payer"], "partner")

    def test_bad_payer_refused(self):
        with self.assertRaises(p.Blad):
            p.sprawdz_opcje({"payer": "ja"})


class ReceiptPass(Baza):
    """HOM-2102: the list shows the last pass of the receipt step and the time to the next one."""
    NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()

    def setUp(self):
        super().setUp()
        patch = unittest.mock.patch.object(p, "BAZA_PARAGONOW", self.store)
        patch.start()
        self.addCleanup(patch.stop)
        self.file = os.path.join(self.dir.name, "paragony.json")

    def finished(self, seconds_ago, blad=None):
        with open(self.file, "w", encoding="utf-8") as f:
            json.dump({"ts": self.NOW - seconds_ago - 20, "blad": blad}, f)
        os.utime(self.file, (self.NOW - seconds_ago,) * 2)

    def test_countdown_runs_from_the_end_of_the_last_pass(self):
        self.finished(200)
        text = p.pass_status(self.NOW)
        self.assertIn("skanów: 11:56", text)
        self.assertIn("data-seconds=400>za około 7 min<", text)
        self.assertNotIn("class=ost", text)
        self.finished(590)
        self.assertIn("data-seconds=10>za mniej niż minutę<", p.pass_status(self.NOW))

    def test_older_day_is_named(self):
        self.finished(86400)
        self.assertIn("od 19.11.2026 12:00", p.pass_status(self.NOW))

    def test_zero_means_running_now_and_late_is_a_warning(self):
        for ago in (600, 600 + p.PASS_LATE):
            self.finished(ago)
            text = p.pass_status(self.NOW)
            self.assertIn("właśnie trwa albo zaraz się zacznie", text)
            self.assertNotIn("data-seconds", text)
            self.assertNotIn("class=ost", text)
        self.finished(601 + p.PASS_LATE)
        text = p.pass_status(self.NOW)
        self.assertIn("class=ost", text)
        self.assertIn("od 11:19", text)
        self.assertNotIn("Następny przebieg", text)

    def test_file_time_ahead_of_the_clock_never_exceeds_the_interval(self):
        self.finished(-5000)
        self.assertIn("data-seconds=600>", p.pass_status(self.NOW))

    def test_failed_pass_shows_the_error_next_to_the_countdown(self):
        self.finished(60, "HTTPError: <b>502</b>")
        text = p.pass_status(self.NOW)
        self.assertIn("class=ost", text)
        self.assertIn("HTTPError: &lt;b&gt;502&lt;/b&gt;", text)
        self.assertIn("data-seconds=540>", text)

    def test_missing_or_broken_file_warns_and_the_list_still_opens(self):
        for content in (None, "{", "[]", "null"):
            if content is not None:
                with open(self.file, "w", encoding="utf-8") as f:
                    f.write(content)
            self.assertIn("class=ost", p.pass_status(self.NOW))
            self.assertIn("Sklep A", p.strona_listy(self.db, self.dbp, "lab.home"))

    def test_list_has_the_status_and_loads_the_script(self):
        self.finished(self.NOW - time.time())   # just now by the real clock
        text = p.strona_listy(self.db, self.dbp, "lab.home")
        self.assertIn("id=countdown", text)
        self.assertIn("/countdown.js", text)
        h = p.Obsluga.__new__(p.Obsluga)
        h.path, h.headers, out = p.PREFIX + "/countdown.js", {}, []
        h.odpowiedz = lambda status, body, *a, **k: out.append((status, body))
        with unittest.mock.patch.object(p, "JS", os.path.join(HERE, "paragony.js")):
            h.do_GET()
        self.assertEqual(out[0][0], 200)
        self.assertIn(p.PASS_RUNNING.encode(), out[0][1])       # the same words after zero


class Dashboard(Baza):
    """HOM-2103: who owes whom and what waits for the owner, on top of the list."""
    NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()

    def state(self, *groups, age=0, **extra):
        with open(os.path.join(p.STAN, "spliit.json"), "w", encoding="utf-8") as f:
            json.dump(dict({"ok": True, "grupy": list(groups), "ts": self.NOW - age}, **extra), f)

    def group(self, *debts, name="Dom <1>", currency="zł"):
        return {"nazwa": name, "waluta": currency, "splaty": [{"od": a, "do": b, "kwota": k} for a, b, k in debts]}

    def add(self, key, total, check=0):
        with sqlite3.connect(self.store) as w:
            w.execute("INSERT INTO paragony VALUES (?, 1, 'Sklep B', '2026-11-17', ?, ?, '[]',"
                      " '2026-11-17T10:00:00', NULL, 'PLN')", (key, total, check))

    def sent(self, key, rate=None):
        self.db.execute("INSERT INTO wyslane (dokument, expense_id, zdjecie, stan, partnerka_gr, kurs_zrodlo)"
                        " VALUES (?, ?, 'x.jpg', 'wyslano', 100, ?)", (key, f"w{key}", rate))

    def listed(self, only=None):
        return p.strona_listy(self.db, self.dbp, "lab.home", only)

    def rows(self, only=None):
        return [int(k) for k in re.findall(r"<td><a href='[^']*/(\d+)'>", self.listed(only))]

    def test_a1_every_group_says_who_owes_whom_and_when_it_was_read(self):
        self.state(self.group(("Ona", "Jan", 3912)), self.group(name="Wyjazd"),
                   self.group(("Jan", "Ola", 500), ("Ona", "Ola", 250), name="Narty", currency="EUR"), age=300)
        text = p.balance_status(self.NOW)
        self.assertIn("Dom &lt;1&gt;: <b>Ona → Jan 39,12 zł</b> do oddania", text)
        self.assertIn("Wyjazd: <b>rozliczone</b> <small", text)
        self.assertIn("Narty: <b>Jan → Ola 5,00 EUR, Ona → Ola 2,50 EUR</b>", text)
        self.assertIn("11:55", text)
        self.assertNotIn("class=ost", text)

    def test_a2_old_missing_or_failed_read_warns_without_an_amount(self):
        debt = self.group(("Ona", "Jan", 3912))
        self.state(debt, age=p.BALANCE_MAX_AGE + 1)
        old = p.balance_status(self.NOW)
        self.state(ok=False, blad="URLError: <x>")
        failed = p.balance_status(self.NOW)
        for text in (old, failed):
            self.assertIn("class=ost", text)
            self.assertNotIn("39,12", text)
            self.assertNotIn("rozliczone", text)
        self.assertIn("URLError: &lt;x&gt;", failed)
        self.state()                                           # no group at all is no "settled"
        self.assertIn("class=ost", p.balance_status(self.NOW))
        self.state(debt, {"nazwa": None, "blad": "Spliit nie odpowiada <y>"})
        one = p.balance_status(self.NOW)                       # one group failed: the other one still shows
        self.assertIn("39,12", one)
        self.assertIn("<p class=ost>Saldo Spliit: Spliit nie odpowiada &lt;y&gt;", one)

    def test_a2_broken_file_warns_and_the_list_still_opens(self):
        path = os.path.join(p.STAN, "spliit.json")
        for content in (None, "{", "[]", "null", "{}", '{"ts": "x"}', '{"ok": true, "ts": 9e12, "grupy": [{"nazwa": "A"}]}'):
            if content is not None:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
            self.assertIn("class=ost", p.balance_status(self.NOW), content)
            self.assertIn("Sklep A", self.listed(), content)

    def test_a3_counts_every_kind(self):
        self.add(601, 2000, check=1)
        self.add(602, 2000)
        self.add(603, 2100, check=1)                           # already sent: the owner has confirmed it
        self.sent(603)
        self.add(604, 2200)
        self.sent(604, "nbp-ready")
        text = self.listed()
        for kind, label, n in (("duplicate", "możliwy duplikat", 2), ("check", "do sprawdzenia", 1),
                               ("correct", "kwota z banku czeka", 1), ("unsent", "niewysłane", 3)):
            self.assertIn(f"<a href='{p.PREFIX}/?show={kind}'>{label}: {n}</a>", text)
        self.assertNotIn("show=decide", text)                  # nothing of this kind: no link
        self.assertNotIn("Nic nie czeka", text)

    def test_a3_open_amount_waits_for_a_decision(self):
        with unittest.mock.patch.object(p, "final_amount", lambda *a: {
                "bank": 1700, "receipt": 1400, "currency": "PLN", "source": "receipt", "open": True}):
            self.assertIn(f"<a href='{p.PREFIX}/?show=decide'>do decyzji: 1</a>", self.listed())
            self.assertEqual(self.rows("decide"), [590])

    def test_a3_nothing_waits(self):
        text = self.listed()                                   # 590 is only not sent, which may be on purpose
        self.assertIn("Nic nie czeka na Twoją decyzję", text)
        self.assertIn("niewysłane: 1", text)

    def test_a4_a_link_narrows_the_list_and_keeps_the_counts(self):
        self.add(601, 2000, check=1)
        self.assertEqual(self.rows(), [601, 590])
        self.assertEqual(self.rows("check"), [601])
        text = self.listed("check")
        self.assertIn("niewysłane: 2", text)
        self.assertIn(f"<a href='{p.PREFIX}/'>Pokaż wszystkie</a>", text)
        self.assertNotIn("Pokaż wszystkie", self.listed())

    def test_a4_a_kind_that_is_empty_by_now_or_unknown(self):
        text = self.listed("duplicate")
        self.assertIn("Nie ma już takich paragonów", text)
        self.assertIn("Pokaż wszystkie", text)
        h = p.Obsluga.__new__(p.Obsluga)
        out = []
        h.headers, h.odpowiedz = {}, lambda status, body, *a, **k: out.append(body)
        with unittest.mock.patch.object(p, "baza", lambda: self.db), \
                unittest.mock.patch.object(p, "baza_paragonow", lambda: self.dbp), \
                unittest.mock.patch.object(p, "strona_listy", lambda db, dbp, host, only: str(only)):
            for query in ("?show=check", "?show=<x>", ""):
                h.path = p.PREFIX + "/" + query
                self.db, self.dbp = unittest.mock.Mock(), unittest.mock.Mock()
                h.do_GET()
        self.assertEqual(out, ["check", "None", "None"])


if __name__ == "__main__":
    unittest.main()
