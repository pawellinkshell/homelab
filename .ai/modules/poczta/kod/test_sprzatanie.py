#!/usr/bin/env python3
"""Unit tests for sprzatanie.py (HOM-173). Run: python3 .ai/modules/poczta/kod/test_sprzatanie.py"""
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
# odsiew.py imports jev.py, which another unit supplies (kod/render.py)
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "domains", "_spiecie", "poczta"))
TERAZ = time.mktime((2026, 11, 10, 12, 0, 0, 0, 0, -1))


def load(tmp):
    env = {"POCZTA_DANE": os.path.join(tmp, "poczta"), "SPRZATANIE_WYNIKI": os.path.join(tmp, "w"),
           "POCZTA_STAN": os.path.join(tmp, "stan"), "JEV_KEY_FILE": os.path.join(tmp, "k")}
    with mock.patch.dict(os.environ, env):
        spec = importlib.util.spec_from_file_location("sprzatanie", os.path.join(HERE, "sprzatanie.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


def mail(od, temat="Promocja", msgid=None, masowa=True):
    h = [f"From: Sklep <{od}>", f"Subject: {temat}"]
    if msgid:
        h.append(f"Message-ID: {msgid}")
    if masowa:
        h.append("List-Unsubscribe: <mailto:u@x>")
    return ("\r\n".join(h) + "\r\n\r\nTresc\r\n").encode()


class FakeImap:
    """Minimal imaplib stand-in that records every command."""

    def __init__(self, foldery, sep="/", capab="IMAP4rev1 MOVE UIDPLUS", uidvalidity=7):
        self.foldery = {k: dict(v) for k, v in foldery.items()}   # name -> {uid: msgid}
        self.sep, self.capab, self.uv = sep, capab, uidvalidity
        self.wybrany, self.tylko_odczyt, self.log = None, None, []
        self.usuniete = set()
        self.expunge_nie = False

    def capability(self):
        return "OK", [self.capab.encode()]

    def list(self):
        out = []
        for name in self.foldery:
            flagi = "\\HasNoChildren \\Trash" if name in ("Kosz", "[Gmail]/Kosz") else "\\HasNoChildren"
            out.append(f'({flagi}) "{self.sep}" "{name}"'.encode())
        return "OK", out

    def select(self, name, readonly=False):
        self.log.append(("SELECT", name, readonly))
        name = name.strip('"')
        if name not in self.foldery:
            return "NO", [b"no"]
        self.wybrany, self.tylko_odczyt = name, readonly
        return "OK", [str(len(self.foldery[name])).encode()]

    def response(self, code):
        return code, [str(self.uv).encode()]

    def uid(self, cmd, *args):
        self.log.append((cmd,) + args)
        f = self.foldery[self.wybrany]
        if cmd == "FETCH":
            out = []
            for u in (int(x) for x in args[0].split(",")):
                if u in f:
                    out.append((f"1 (UID {u} BODY[HEADER.FIELDS (MESSAGE-ID)] {{40}}".encode(),
                                f"Message-ID: {f[u]}\r\n\r\n".encode()))
                    out.append(b")")
            return "OK", out
        if cmd == "SEARCH" and args[0] == "ALL":
            return "OK", [" ".join(str(u) for u in f).encode()]
        if cmd == "SEARCH":
            szukany = args[2].strip('"')
            return "OK", [" ".join(str(u) for u, m in f.items() if m == szukany).encode()]
        assert not self.tylko_odczyt, f"{cmd} in a read-only SELECT"
        cel = args[1].strip('"') if len(args) > 1 else None
        uidy = [int(x) for x in args[0].split(",")]
        if cmd in ("MOVE", "COPY"):
            for u in uidy:
                self.foldery[cel][1000 + u] = f[u]
            if cmd == "MOVE":
                for u in uidy:
                    del f[u]
            return "OK", [None]
        if cmd == "STORE":
            (self.usuniete.update if args[1].startswith("+") else self.usuniete.difference_update)(uidy)
            return "OK", [None]
        if cmd == "EXPUNGE" and self.expunge_nie:
            return "NO", [b"expunge failed"]
        if cmd == "EXPUNGE":
            for u in uidy:
                if u in self.usuniete:
                    del f[u]
            return "OK", [None]
        raise AssertionError(cmd)

    def close(self):
        self.log.append(("CLOSE", self.tylko_odczyt))
        self.wybrany = None

    def unselect(self):
        self.log.append(("UNSELECT",))
        self.wybrany = None

    def logout(self):
        self.log.append(("LOGOUT",))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = self.tmpdir.name
        self.s = load(self.tmp)
        self.od = self.s._odsiew()
        self.drzewo = self.od.wczytaj_drzewo("[szum]\ninfopigula.pl\n[rachunki]\npilot.wp.pl\n")
        self.nr = 0

    def tearDown(self):
        self.tmpdir.cleanup()

    def folder(self, konto, folder, far_uv=7, wpisy=()):
        d = os.path.join(self.tmp, "poczta", konto, folder)
        for sub in ("cur", "new", "tmp"):
            os.makedirs(os.path.join(d, sub), exist_ok=True)
        with open(os.path.join(d, ".mbsyncstate"), "w") as f:
            f.write(f"FarUidValidity {far_uv}\nNearUidValidity 99\nMaxPulledUid 50\n")
            for far, near in wpisy:
                f.write(f"{far} {near} \n")
        return d

    def plik(self, katalog, near, tresc, flagi="", mtime=TERAZ):
        self.nr += 1
        path = os.path.join(katalog, "cur", f"17000{self.nr}.1_{self.nr}.h,U={near}:2,{flagi}")
        with open(path, "wb") as f:
            f.write(tresc)
        os.utime(path, (mtime, mtime))
        return path

    def skanuj(self, konta=("gmail",)):
        do = time.mktime((2026, 11, 15, 0, 0, 0, 0, 0, -1))
        return self.s.skanuj(list(konta), self.drzewo, {"ja@example.com"}, do)


class TestStan(Base):
    def test_state_maps_near_to_far_uid(self):
        d = self.folder("gmail", "[Gmail]/Wszystkie", far_uv=624, wpisy=[(17, 1), (18, 2), (5, 0)])
        uv, mapa = self.s.stan_mbsync(d)
        self.assertEqual(uv, 624)
        self.assertEqual(mapa, {1: 17, 2: 18})

    def test_missing_state(self):
        self.assertEqual(self.s.stan_mbsync(os.path.join(self.tmp, "nic")), (None, {}))


class TestPlan(Base):
    def test_lists_and_exclusions(self):
        d = self.folder("gmail", "[Gmail]/Wszystkie", wpisy=[(10 + i, i) for i in range(1, 12)])
        self.plik(d, 1, mail("news@infopigula.pl", msgid="<a1@x>", masowa=False))      # A
        self.plik(d, 2, mail("deals@wish.com", msgid="<b1@x>"))                        # B
        self.plik(d, 3, mail("deals@wish.com", msgid="<b2@x>"), flagi="S")             # read
        self.plik(d, 4, mail("deals@wish.com", msgid="<b3@x>", masowa=False))          # not bulk
        self.plik(d, 5, mail("news@infopigula.pl", "Reset hasła", msgid="<a2@x>"))     # account
        self.plik(d, 6, mail("deals@wish.com", "Confirm your email", msgid="<b4@x>"))  # account
        self.plik(d, 7, mail("news@infopigula.pl"))                                    # no id
        self.plik(d, 8, mail("x@nieznana.pl", msgid="<c1@x>"))                         # not approved
        self.plik(d, 9, mail("biuro@pilot.wp.pl", msgid="<c2@x>"))                     # in tree
        self.plik(d, 10, mail("deals@wish.com", msgid="<b5@x>"),
                  mtime=time.mktime((2026, 11, 16, 0, 0, 0, 0, 0, -1)))              # too new
        self.plik(d, 99, mail("deals@wish.com", msgid="<b6@x>"))                       # no far uid
        plan, pom = self.skanuj()
        self.assertEqual(sorted((p["lista"], p["msgid"], p["uid"]) for p in plan),
                         [("A", "<a1@x>", 11), ("B", "<b1@x>", 12)])
        self.assertEqual(pom["temat-o-koncie"], 2)
        self.assertEqual(pom["bez-message-id"], 1)
        self.assertEqual(pom["po-zatwierdzeniu"], 1)
        self.assertEqual(pom["bez-uid-serwera"], 1)
        self.assertEqual(plan[0]["folder"], "[Gmail]/Wszystkie")
        self.assertNotIn(":2,", plan[0]["plik"])

    def test_trash_spam_sent_and_own_mail_are_skipped(self):
        for folder in ("Kosz", "Spam", "Sent", "Drafts"):
            d = self.folder("wp", folder, wpisy=[(1, 1)])
            self.plik(d, 1, mail("deals@wish.com", msgid=f"<{folder}@x>"))
        d = self.folder("wp", "INBOX", wpisy=[(1, 1)])
        self.plik(d, 1, mail("ja@example.com", msgid="<own@x>"))
        plan, _ = self.skanuj(("wp",))
        self.assertEqual(plan, [])

    def test_approved_lists_are_exact_domains(self):
        self.assertIn("wish.com", self.s.ZATWIERDZONE_B)
        self.assertIn("infopigula.pl", self.s.ZATWIERDZONE_A)
        self.assertFalse(self.s.ZATWIERDZONE_A & self.s.ZATWIERDZONE_B)
        d = self.folder("gmail", "INBOX", wpisy=[(1, 1)])
        self.plik(d, 1, mail("x@pl.wish.com", msgid="<sub@x>"))
        self.assertEqual(self.skanuj()[0], [])

    def test_summary_has_counts_only(self):
        plan = [{"konto": "gmail", "domena": "wish.com", "lista": "B", "msgid": "<tajne@x>"}]
        out = []
        self.s.podsumuj(plan, {}, wypisz=out.append)
        tekst = "\n".join(out)
        self.assertIn("wish.com 1", tekst)
        self.assertNotIn("tajne", tekst)
        self.assertNotIn("@", tekst)


class TestImap(Base):
    def wpis(self, uid, msgid, folder="[Gmail]/Wszystkie", uv=7):
        return {"konto": "gmail", "folder": folder, "plik": f"p{uid}", "uid": uid,
                "uidvalidity": uv, "msgid": msgid, "domena": "wish.com", "lista": "B"}

    def imap(self, **kw):
        return FakeImap({"[Gmail]/Wszystkie": {1: "<a@x>", 2: "<b@x>", 3: "<inny@x>"},
                         "[Gmail]/Kosz": {}}, **kw)

    def test_dry_run_selects_read_only_and_moves_nothing(self):
        imap = self.imap()
        wynik = self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=False, imap=imap,
                                wypisz=lambda *_: None)
        self.assertEqual(wynik["do-przeniesienia"], 1)
        self.assertEqual(imap.foldery["[Gmail]/Kosz"], {})
        self.assertTrue(all(e[2] for e in imap.log if e[0] == "SELECT"))
        self.assertFalse(os.path.exists(self.s.DZIENNIK))

    def test_moves_only_verified_messages_to_trash(self):
        imap = self.imap()
        wpisy = [self.wpis(1, "<a@x>"), self.wpis(3, "<zly@x>"), self.wpis(9, "<brak@x>"),
                 self.wpis(2, "<b@x>", uv=8)]
        wynik = self.s.przenies("gmail", wpisy, tak=True, imap=imap, wypisz=lambda *_: None)
        self.assertEqual(wynik["przeniesione"], 1)
        self.assertEqual(wynik["inny-message-id"], 1)
        self.assertEqual(wynik["nie-ma-na-serwerze"], 1)
        self.assertEqual(wynik["inna-uidvalidity"], 1)
        self.assertEqual(imap.foldery["[Gmail]/Wszystkie"], {2: "<b@x>", 3: "<inny@x>"})
        self.assertEqual(list(imap.foldery["[Gmail]/Kosz"].values()), ["<a@x>"])
        self.assertIn(("MOVE", "1", '"[Gmail]/Kosz"'), imap.log)
        with open(self.s.DZIENNIK) as f:
            log = [json.loads(x) for x in f]
        self.assertEqual([(w["uid"], w["ok"], w["kosz"]) for w in log], [(1, True, "[Gmail]/Kosz")])

    def test_without_move_uses_copy_and_uid_expunge(self):
        imap = self.imap(capab="IMAP4rev1 UIDPLUS")
        self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=True, imap=imap,
                        wypisz=lambda *_: None)
        cmds = [e[0] for e in imap.log if e[0] not in ("SELECT", "FETCH", "LOGOUT")]
        self.assertEqual(cmds, ["COPY", "STORE", "EXPUNGE"])
        self.assertEqual(imap.foldery["[Gmail]/Wszystkie"], {2: "<b@x>", 3: "<inny@x>"})

    def test_write_run_never_sends_close(self):
        # CLOSE after a read-write SELECT expunges every \Deleted message, also other clients'.
        for capab, koniec in (("IMAP4rev1 MOVE UIDPLUS UNSELECT", [("UNSELECT",)]),
                              ("IMAP4rev1 MOVE UIDPLUS", []),
                              ("IMAP4rev1 UIDPLUS UNSELECT", [("UNSELECT",)])):
            imap = self.imap(capab=capab)
            self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=True, imap=imap,
                            wypisz=lambda *_: None)
            self.assertNotIn("CLOSE", [e[0] for e in imap.log], capab)
            self.assertEqual([e for e in imap.log if e[0] == "UNSELECT"], koniec, capab)
            self.assertTrue(all(len(e) > 1 for e in imap.log if e[0] == "EXPUNGE"), capab)

    def test_dry_run_closes_read_only(self):
        imap = self.imap()
        self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=False, imap=imap,
                        wypisz=lambda *_: None)
        self.assertIn(("CLOSE", True), imap.log)

    def test_failed_uid_expunge_removes_deleted_flag(self):
        imap = self.imap(capab="IMAP4rev1 UIDPLUS")
        imap.expunge_nie = True
        wynik = self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=True, imap=imap,
                                wypisz=lambda *_: None)
        self.assertEqual(wynik["blad-przeniesienia"], 1)
        self.assertEqual(imap.usuniete, set())
        self.assertIn(("STORE", "1", "-FLAGS.SILENT", "(\\Deleted)"), imap.log)
        with open(self.s.DZIENNIK) as f:
            self.assertFalse(json.loads(f.readline())["ok"])

    def test_without_move_or_uidplus_nothing_happens(self):
        imap = self.imap(capab="IMAP4rev1")
        with self.assertRaises(RuntimeError):
            self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=True, imap=imap,
                            wypisz=lambda *_: None)
        self.assertEqual(len(imap.foldery["[Gmail]/Wszystkie"]), 3)

    def test_no_trash_no_move(self):
        imap = FakeImap({"[Gmail]/Wszystkie": {1: "<a@x>"}})
        with self.assertRaises(RuntimeError):
            self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=True, imap=imap,
                            wypisz=lambda *_: None)

    def test_check_after_move(self):
        d = self.folder("gmail", "[Gmail]/Wszystkie", wpisy=[(1, 1)])
        p = self.plik(d, 1, mail("deals@wish.com", msgid="<a@x>"))
        imap = self.imap()
        w = self.wpis(1, "<a@x>")
        w["plik"] = os.path.basename(p).partition(":2,")[0]
        self.s.przenies("gmail", [w], tak=True, imap=imap, wypisz=lambda *_: None)
        os.rename(p, p + "S")  # a flag change renames the file; it must still count
        wynik = self.s.sprawdz("gmail", imap=self.imap_po(imap), wypisz=lambda *_: None)
        self.assertEqual(dict(wynik), {"w-archiwum": 1, "w-koszu": 1})

    def imap_po(self, imap):
        imap.log.clear()
        return imap

    def test_check_reports_missing_archive_copy(self):
        imap = self.imap()
        self.s.przenies("gmail", [self.wpis(1, "<a@x>")], tak=True, imap=imap,
                        wypisz=lambda *_: None)
        wynik = self.s.sprawdz("gmail", imap=imap, wypisz=lambda *_: None)
        self.assertEqual(wynik["BRAK-W-ARCHIWUM"], 1)

    def test_already_moved_entries_are_not_selected_again(self):
        plan = {"wpisy": [self.wpis(1, "<a@x>"), self.wpis(2, "<b@x>")]}
        wybrane = self.s.wybierz(plan, "gmail", "wish.com", None, {("gmail", "[Gmail]/Wszystkie", 1)})
        self.assertEqual([w["uid"] for w in wybrane], [2])
        self.assertEqual(len(self.s.wybierz(plan, "gmail", limit=1)), 1)


class TestFoldery(Base):
    def test_dot_separator_and_modified_utf7(self):
        imap = FakeImap({"INBOX": {}, "Segregator.Spo&AUI-eczno&AVs-ci": {}, "Kosz": {}}, sep=".")
        mapa = self.s.foldery(imap)
        self.assertEqual(mapa["Segregator/Społeczności"][0], "Segregator.Spo&AUI-eczno&AVs-ci")
        self.assertEqual(self.s.kosz(mapa), "Kosz")

    def test_trash_by_name_without_flag(self):
        self.assertEqual(self.s.kosz({"INBOX": ("INBOX", ""), "Trash": ("Trash", "\\HasNoChildren")}),
                         "Trash")


class TestPolacz(Base):
    def test_connection_has_timeout(self):
        # Without a timeout a silent server hangs sprawdz forever (HOM-173).
        zapis = {}

        class Zapis:
            def __init__(self, host, port, **kw):
                zapis.update(kw)

            def authenticate(self, *a):
                pass

        fake_poczta = mock.Mock(ACCOUNTS={"gmail": "oauth"})
        fake_poczta.token.return_value = "T"
        with mock.patch.dict(os.environ, {"POCZTA_GMAIL_LOGIN": "x@example.invalid"}), \
                mock.patch.dict(sys.modules, {"poczta": fake_poczta}):
            self.s.polacz("gmail", imap_cls=Zapis)
        self.assertEqual(zapis["timeout"], 120)


class TestBezpieczenstwo(unittest.TestCase):
    def test_source_never_deletes_or_expunges_whole_folders(self):
        with open(os.path.join(HERE, "sprzatanie.py")) as f:
            kod = f.read()
        self.assertNotRegex(kod, r"\.expunge\(|\.delete\(|\"DELETE\"|'DELETE'")
        self.assertEqual(re.findall(r'imap\.uid\("(\w+)"', kod),
                         ["FETCH", "MOVE", "COPY", "STORE", "EXPUNGE", "STORE", "SEARCH"])

    def test_compose_service_is_manual_and_archive_read_only(self):
        with open(os.path.join(HERE, "docker-compose.yml")) as f:
            compose = f.read()
        blok = compose.split("\n  sprzatanie:\n", 1)[1].split("\n  dovecot:\n", 1)[0]
        self.assertIn("profiles: [reczne]", blok)
        self.assertIn("/mnt/crucial/poczta:/poczta:ro", blok)
        self.assertNotIn("restart:", blok)
        self.assertIn("./sprzatanie.py:/app/sprzatanie.py:ro", blok)
        with open(os.path.join(HERE, "manifest.json")) as f:
            pliki = [p["src"] for p in json.load(f)["files"]]
        self.assertIn("sprzatanie.py", pliki)


    def test_compose_mounts_everything_odsiew_needs(self):
        """sprzatanie imports odsiew.py: every /app mount of odsiew must be in sprzatanie too
        (a missing wyjazdy/loty mount broke `przenies` with ModuleNotFoundError, HOM-173)."""
        with open(os.path.join(HERE, "docker-compose.yml")) as f:
            compose = f.read()
        blok_s = compose.split("\n  sprzatanie:\n", 1)[1].split("\n  dovecot:\n", 1)[0]
        blok_o = compose.split("\n  odsiew:\n", 1)[1].split("\n  sprzatanie:\n", 1)[0]
        mont = lambda b: set(re.findall(r"- (\./[\w.-]+:/app/[\w.-]+:ro)", b))
        brak = mont(blok_o) - mont(blok_s)
        self.assertEqual(brak, set(), f"sprzatanie lacks mounts: {sorted(brak)}")

if __name__ == "__main__":
    unittest.main()
