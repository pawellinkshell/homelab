"""Tests of the weekly takeover-log step (HOM-378, przejecia.py), on fixtures.

Run by test_slownik.py (it imports these classes, so CI runs them with the hassil venv):
  python3 .ai/modules/glos/kod/test_slownik.py
"""
import copy
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import przejecia  # noqa: E402

TERAZ = datetime.datetime(2026, 11, 23, 5, 40, tzinfo=datetime.timezone.utc)


def wpis(tekst, narzedzia, dni_temu=1, wynik='{"success": true}'):
    ts = (TERAZ - datetime.timedelta(days=dni_temu)).isoformat(timespec="seconds")
    return json.dumps({"ts": ts, "polecenie": tekst,
                       "narzedzia": [{"name": n, "arguments": a, "wynik": wynik} for n, a in narzedzia]},
                      ensure_ascii=False)


# Fixture verb outside the dictionary: "przyciemnij" became a known HA sentence (HOM-1477).
PRZYCIEMNIJ = [("HassLightSet", {"area": "Sypialnia", "brightness": 30})]
LAMPKA = [("HassTurnOff", {"name": "lampka", "area": "Kuchnia", "domain": ["light"]})]
ZNANE = [("HassTurnOn", {"area": "Salon", "domain": ["light"]})]
OCZYSZCZACZ = [("HassTurnOn", {"name": "oczyszczacz"})]
# HOM-2134: HassLightSet has no `default` response; two setting slots leave no single response key.
PODWOJNE = [("HassLightSet", {"area": "Salon", "brightness": 50, "temperature": 3000})]

DZIENNIK = "\n".join([
    wpis("Przygaś światło w sypialni.", PRZYCIEMNIJ, 1),
    wpis("przygaś  światło w sypialni", PRZYCIEMNIJ, 3),
    wpis("przygaś światło w sypialni", PRZYCIEMNIJ, 10),        # outside the 7-day window
    wpis("Zgaś lampkę w kuchni", LAMPKA, 2),
    wpis("zgaś lampkę w kuchni!", LAMPKA, 4),
    wpis("odpal oczyszczacz", OCZYSZCZACZ, 1),
    wpis("odpal oczyszczacz", OCZYSZCZACZ, 2),
    wpis("włącz światło w salonie", ZNANE, 1),                      # already in the dictionary
    wpis("włącz światło w salonie", ZNANE, 2),
    wpis("co dziś w kalendarzu", [("GetLiveContext", {})], 1),       # tool outside the dictionary
    wpis("co dziś w kalendarzu", [("GetLiveContext", {})], 2),
    wpis("zgaś wszystko i włącz radio", [("HassTurnOff", {"area": "Salon"}), ("HassTurnOn", {"name": "radio"})], 1),
    wpis("zgaś wszystko i włącz radio", [("HassTurnOff", {"area": "Salon"}), ("HassTurnOn", {"name": "radio"})], 2),
    wpis("wyłącz piec", [("HassTurnOff", {"name": "piec"})], 1, wynik='{"error": "no entity"}'),
    wpis("wyłącz piec", [("HassTurnOff", {"name": "piec"})], 2, wynik='{"error": "no entity"}'),
    wpis("włącz światło w sypialni i sprawdź jaka jest barwa",   # action + read (HOM-1891)
         [("HassTurnOn", {"area": "Sypialnia", "domain": ["light"]}), ("GetLiveContext", {})], 1),
    wpis("włącz światło w sypialni i sprawdź jaka jest barwa",
         [("HassTurnOn", {"area": "Sypialnia", "domain": ["light"]}), ("GetLiveContext", {})], 2),
    wpis("przygaś ciepło w salonie", PODWOJNE, 1),
    wpis("przygaś ciepło w salonie", PODWOJNE, 2),
    wpis("opowiedz dowcip i zgaś światło", [("HassTurnOff", {"area": "Salon"})], 1),   # single
    "to nie jest json",
])


class TestPrzejecia(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import generuj
        # Plan against the base dictionary: the fixtures must stay "new" after real weekly additions.
        cls.s = generuj.wczytaj()
        cls.s["kategorie"] = [k for k in cls.s["kategorie"] if k.get("id") != przejecia.KATEGORIA]
        # Fixture device: the takeover fixtures must not depend on which real names the dictionary lists.
        cls.s["urzadzenia"] = cls.s["urzadzenia"] + [{"nazwa": "oczyszczacz", "domena": "switch"}]
        cls.spr = przejecia.Sprawdzarka()
        cls.grupy = przejecia.grupuj(przejecia.wczytaj_dziennik(DZIENNIK), TERAZ)
        cls.dop, cls.reszta, cls.s_nowy = przejecia.plan(cls.grupy, cls.s, {}, cls.spr)

    def test_opis_pr_bez_stopki_claude_code(self):
        # HOM-613: opis PR bez stopki „Generated with Claude Code”.
        wpis = {"przyklad": {"intencja": "HassTurnOn"}}
        opis = przejecia.opis_pr("HOM-1", [("włącz lampę", 2, wpis)], False)
        self.assertIn("Closes HOM-1", opis)
        self.assertNotIn("Generated with", opis)

    def test_grupowanie_okno_i_normalizacja(self):
        self.assertEqual(self.grupy["przygaś światło w sypialni"]["licz"], 2)
        self.assertEqual(self.grupy["zgaś lampkę w kuchni"]["licz"], 2)
        self.assertEqual(self.grupy["opowiedz dowcip i zgaś światło"]["licz"], 1)

    def test_powtorzone_znane_intencje_do_slownika(self):
        teksty = {t: w for t, _, w in self.dop}
        self.assertIn("przygaś światło w sypialni", teksty)
        self.assertIn("zgaś lampkę w kuchni", teksty)
        self.assertIn("odpal oczyszczacz", teksty)
        w = teksty["przygaś światło w sypialni"]
        self.assertEqual(w["zdanie"]["szablony"], ["przygaś światło w {area}"])
        self.assertEqual(w["ha"]["sloty"], {"brightness": 30})
        self.assertEqual(w["ha"]["odpowiedz"], "brightness")  # HOM-2134: HassLightSet has no `default`
        w = teksty["zgaś lampkę w kuchni"]
        self.assertEqual(w["ha"]["szablony"], ["zgaś lampkę w {area}"])
        self.assertEqual(w["ha"]["sloty"], {"name": "lampka", "domain": "light"})
        w = teksty["odpal oczyszczacz"]
        self.assertEqual(w["zdanie"]["szablony"], ["odpal {name}"])
        self.assertEqual(w["przyklad"]["domena"], "switch")

    def test_reszta_do_listy(self):
        powody = {t: p for t, _, p in self.reszta}
        self.assertIn("już w słowniku", powody["włącz światło w salonie"])
        self.assertIn("spoza słownika", powody["co dziś w kalendarzu"])
        self.assertIn("kilka wywołań", powody["zgaś wszystko i włącz radio"])
        self.assertIn("błąd", powody["wyłącz piec"])
        self.assertNotIn("opowiedz dowcip i zgaś światło", powody)
        self.assertIn("odpowiedzi HA", powody["przygaś ciepło w salonie"])

    def test_czynnosc_z_odczytem_do_decyzji_nie_do_slownika(self):
        # HOM-1891: a dictionary entry would keep only the action and drop the question.
        tekst = "włącz światło w sypialni i sprawdź jaka jest barwa"
        self.assertIn("odczyt", dict((t, p) for t, _, p in self.reszta)[tekst])
        self.assertNotIn(tekst, {t for t, _, _ in self.dop})

    def test_slownik_po_dopisaniu_przechodzi(self):
        self.assertEqual(self.spr.bledy(self.s_nowy), [])

    def test_blok_yaml_wstawiony_i_zamieniony(self):
        import yaml
        with open(przejecia.SLOWNIK, encoding="utf-8") as f:
            tekst = f.read()
        # Base file without a `przejecia` block from earlier weeks (the block is replaced, so drop it first).
        tekst = przejecia.wstaw_blok(tekst, "") if "  - id: przejecia\n" in tekst else tekst
        blok = przejecia.blok_kategorii(przejecia.kategoria(self.s_nowy))
        nowy = przejecia.wstaw_blok(tekst, blok)
        self.assertTrue(nowy.startswith(tekst[:200]))
        self.assertIn(przejecia.ZNACZNIK, nowy)
        dane = yaml.safe_load(nowy)
        self.assertEqual(dane["kategorie"][-1], przejecia.kategoria(self.s_nowy))
        self.assertEqual(dane["kategorie"][:-1], self.s["kategorie"])
        # Second week: the block is replaced, not duplicated; everything else stays byte for byte.
        s2 = yaml.safe_load(nowy)
        przejecia.kategoria(s2)["przyklady"].append({"tekst": "x", "intencja": "HassTurnOn"})
        drugi = przejecia.wstaw_blok(nowy, przejecia.blok_kategorii(przejecia.kategoria(s2)))
        self.assertEqual(drugi.count("  - id: przejecia"), 1)
        self.assertEqual(yaml.safe_load(drugi)["kategorie"][-1], przejecia.kategoria(s2))
        self.assertEqual(drugi.replace(przejecia.blok_kategorii(przejecia.kategoria(s2)), ""),
                         nowy.replace(blok, ""))

    def test_zgloszone_pomijane_i_pusto_nic(self):
        zgl = {t: "2026-11-16" for t in self.grupy}
        dop, reszta, _ = przejecia.plan(self.grupy, self.s, zgl, self.spr)
        self.assertEqual((dop, reszta), ([], []))

    def test_pusty_dziennik_nic_nie_robi(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(przejecia, "STAN", os.path.join(d, "stan.json")), \
                mock.patch.object(przejecia, "utworz_zadanie") as zad, \
                mock.patch.object(przejecia, "otworz_pr") as pr, \
                mock.patch.object(przejecia, "skomentuj") as kom:
            for tekst in ("", wpis("opowiedz dowcip", [("HassTurnOn", {"area": "Salon"})], 1)):
                self.assertEqual(przejecia.uruchom(tekst, proba=False, teraz=TERAZ), 0)
            zad.assert_not_called(); pr.assert_not_called(); kom.assert_not_called()
            self.assertFalse(os.path.exists(os.path.join(d, "stan.json")))

    def test_przebieg_tworzy_zadanie_pr_i_pamieta(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(przejecia, "STAN", os.path.join(d, "stan.json")), \
                mock.patch.object(przejecia, "utworz_zadanie", return_value="HOM-999") as zad, \
                mock.patch.object(przejecia, "otworz_pr", return_value=("https://x/pull/1", True)) as pr, \
                mock.patch.object(przejecia, "skomentuj") as kom, \
                mock.patch.object(przejecia, "przekaz", return_value=0) as prz, \
                mock.patch("generuj.wczytaj", side_effect=lambda: copy.deepcopy(self.s)), \
                mock.patch.object(przejecia, "log") as log:
            przejecia.uruchom(DZIENNIK, proba=False, teraz=TERAZ)
            zad.assert_called_once_with("2026-W48", 3, 6)
            pr.assert_called_once()
            prz.assert_called_once_with("HOM-999", "https://x/pull/1", True)
            tekst = kom.call_args[0][1]
            self.assertIn("https://x/pull/1", tekst)
            self.assertIn("„co dziś w kalendarzu” ×2", tekst)
            self.assertEqual(kom.call_args[0][2], "przejecia:2026-W48:lista")  # HOM-548
            # Logs carry counts only, never command texts.
            for c in log.call_args_list:
                self.assertNotIn("sypialni", c[0][0])
                self.assertNotIn("kalendarz", c[0][0])
            stan = przejecia.wczytaj_stan(os.path.join(d, "stan.json"))
            self.assertEqual(len(stan["zgloszone"]), 9)
            # Next run in the same week: nothing new, nothing happens.
            zad.reset_mock(); pr.reset_mock(); kom.reset_mock()
            przejecia.uruchom(DZIENNIK, proba=False, teraz=TERAZ)
            zad.assert_not_called(); pr.assert_not_called(); kom.assert_not_called()

    def test_blad_hassil_jednego_polecenia_idzie_na_liste(self):
        class Zepsuta:
            def zna(self, s, p):
                raise ValueError("parse")
        dop, reszta, _ = przejecia.plan(self.grupy, self.s, {}, Zepsuta())
        self.assertEqual(dop, [])
        self.assertIn("hassil nie przetworzył zdania", {p for _, _, p in reszta})

    def test_blad_kroku_bez_tresci(self):
        r = przejecia.subprocess.CompletedProcess([], 1, "", "HA rozumie „zgaś lampkę w kuchni”")
        with self.assertRaises(RuntimeError) as e:
            przejecia._sprawdz(r, "test_slownik.py", tresc=False)
        self.assertNotIn("lampkę", str(e.exception))

    def test_opis_pr_zamyka_zadanie(self):
        t = przejecia.opis_pr("HOM-999", self.dop, True)
        self.assertIn("Closes HOM-999", t)
        self.assertIn("ha-zdania/", t)

    def test_commit_message_waives_every_owning_card(self):
        # HOM-1042 A4: the weekly commit changes dictionary files only; check_okf drift must accept it.
        sys.path.insert(0, przejecia._kod("checks"))
        import check_okf
        pliki = [".ai/modules/glos/kod/slownik/pl.yaml", ".ai/modules/glos/kod/zdania/pl/homelab.yaml",
                 ".ai/modules/glos/kod/ha-zdania/pl/homelab.yaml"]
        msg = przejecia.wiadomosc_commitu("HOM-999", self.dop, "2026-W48", pliki)
        waived = {x.strip() for m in check_okf.WAIVER.findall(msg) for x in m.split(",") if x.strip()}
        errors, _ = check_okf.drift(pliki, check_okf.load_cards(przejecia.REPO), waived, przejecia.REPO)
        self.assertEqual(errors, [])


class ArchiwalnePowiazanie(unittest.TestCase):
    """HOM-1484: a relation to an archived issue (HOM-378) failed `linear create` after the issue existed."""

    def test_zadanie_bez_powiazan(self):
        sent = []

        def run(cmd, **kw):
            sent.append(cmd)
            return mock.Mock(returncode=0, stdout="HOM-999 https://x", stderr="")
        with mock.patch.object(przejecia, "run", run):
            self.assertEqual(przejecia.utworz_zadanie("2026-W48", 1, 1), "HOM-999")
        self.assertNotIn("--related", sent[0])


# HOM-1483: tool names and results as the takeover log really holds them (results cut at 300 characters).
UDANE = '{"data":{},"error":false}'
UCIETE = ('{"data":{"speech":{},"response_type":"action_done","data":{"success":[{"name":"Living room"' + " " * 300)[:300]
NIEUDANE = '{"data":{"error":"No exposed entities matched name \'Hue\'"},"error":true}'


class PrawdziwyKsztalt(unittest.TestCase):
    def grupa(self, *narzedzia):
        wpis = json.dumps({"ts": TERAZ.isoformat(), "polecenie": "przyciemnij salon",
                           "narzedzia": [{"name": n, "arguments": a, "wynik": w} for n, a, w in narzedzia]})
        return przejecia.grupuj(przejecia.wczytaj_dziennik(wpis), TERAZ)["przyciemnij salon"]

    def test_blad_tylko_przy_faktycznym_bledzie(self):
        for wynik, blad in ((UDANE, 0), (UCIETE, 0), (NIEUDANE, 1), ('{"success": false}', 1),
                            ('{"error": "no entity"}', 1), ("Error: timeout", 1)):
            with self.subTest(wynik=wynik[:40]):
                self.assertEqual(self.grupa(("intent__HassTurnOn", {}, wynik))["blad"], blad)

    def test_odczyt_po_zmianie_nie_blokuje_propozycji(self):
        g = self.grupa(("light__HassLightSet", {"area": "Salon", "brightness": 30}, UCIETE),
                       ("homeassistant__GetLiveContext", {"area": "Salon"}, NIEUDANE))
        self.assertEqual(g["blad"], 0)
        s = {"pokoje": [], "urzadzenia": [], "kategorie": [{"przyklady": [{"intencja": "HassLightSet"}]}]}
        wpis, powod = przejecia.propozycja("przyciemnij salon", g["wywolania"], s)
        self.assertIsNone(powod)
        self.assertEqual(wpis["ha"]["intencja"], "HassLightSet")


class FormaPr(unittest.TestCase):
    def test_commit_i_opis_pr_przechodza_check_forma(self):
        # HOM-1542: PR #1284 opened by the script failed check_forma on body and commit subject.
        sys.path.insert(0, przejecia._kod("checks"))
        import check_forma
        dop = [("włącz lampę", 2, {"przyklad": {"intencja": "HassTurnOn"}, "ha": {}})]
        pliki = [".ai/modules/glos/kod/slownik/pl.yaml", ".ai/modules/glos/kod/zdania/pl/homelab.yaml",
                 ".ai/modules/glos/kod/ha-zdania/pl/homelab.yaml"]
        temat, tresc = check_forma.clean_message(przejecia.wiadomosc_commitu("HOM-999", dop, "2026-W50", pliki))
        self.assertEqual(check_forma.commit_findings(temat, tresc), [])
        files = [{"filename": p, "status": "modified"} for p in pliki]
        for n_reszta, ha_zmiana in ((0, False), (2, True)):
            opis = przejecia.opis_pr("HOM-999", dop, ha_zmiana, n_reszta)
            zadanie = przejecia.opis_zadania("2026-W50", len(dop), n_reszta)
            tytul = "Głos: słownik z dziennika przejęć, tydzień 2026-W50 (HOM-999)"
            self.assertEqual(check_forma.pr_findings(tytul, opis, files, zadanie), [])


class PrzekazOdmowa(unittest.TestCase):
    def test_odmowa_przekazania_idzie_do_zadania(self):
        # HOM-1540: a refused handoff (6 = another session is live) crashed on skomentuj()'s missing key.
        def run(cmd, **kw):
            return przejecia.subprocess.CompletedProcess(cmd, 6 if "--model" in cmd else 0, "", "")
        with mock.patch.object(przejecia, "run", side_effect=run) as r:
            self.assertEqual(przejecia.przekaz("HOM-999", "https://x/pull/1", False), 6)
        cmd = r.call_args[0][0]
        self.assertEqual(cmd[1:3], ["comment", "HOM-999"])
        self.assertEqual(cmd[-2:], ["--key", "przejecia:HOM-999:przekazanie"])


class DeployDocs(unittest.TestCase):
    def test_commit_zmienia_readme(self):
        # HOM-1548: a commit with dictionary files only fails run_checks deploy-docs.
        ostatnie = "Ostatnie uzupełnienie słownika z dziennika przejęć:"
        with open(os.path.join(HERE, "README.md"), encoding="utf-8") as f:
            self.assertEqual(f.read().count(ostatnie), 1)
        dop = [("włącz lampę", 2, {"przyklad": {"intencja": "HassTurnOn"}, "ha": {}})]
        for przed in ("# Głos\n", f"# Głos\n\n{ostatnie} tydzień 2026-W50, 2 zdania.\n\nRęcznie.\n"):
            with tempfile.TemporaryDirectory() as tmp:
                readme, slownik = os.path.join(tmp, "README.md"), os.path.join(tmp, "pl.yaml")
                for sciezka, tresc in ((readme, przed), (slownik, "x\n")):
                    with open(sciezka, "w", encoding="utf-8") as f:
                        f.write(tresc)
                w_commicie = []

                def run(cmd, **kw):
                    if "add" in cmd:
                        with open(readme, encoding="utf-8") as f:
                            w_commicie.append(f.read())
                    return przejecia.subprocess.CompletedProcess(cmd, 0, "https://x/pull/1\n", "")
                with mock.patch.multiple(przejecia, HERE=tmp, SLOWNIK=slownik, run=run,
                                         wstaw_blok=lambda t, b: t, blok_kategorii=lambda k: "",
                                         kategoria=lambda s: {}, wiadomosc_commitu=lambda *a: "m"):
                    przejecia.otworz_pr("HOM-999", {}, dop, "2026-W51")
                po = w_commicie[0]
                self.assertEqual(po.count(ostatnie), 1)
                self.assertIn("tydzień 2026-W51, zdań: 1 ([HOM-999](", po)
                self.assertIn("# Głos\n", po)
                self.assertEqual("Ręcznie." in przed, "Ręcznie." in po)


class PublicText(unittest.TestCase):
    def test_match_stops_before_commit(self):
        """HOM-2029: a spoken phrase with owner data: no commit, no push, no PR; kind and line only."""
        for kind, value in (("kwota", "1 234,56 zł"), ("numer rachunku", "53123400001111222233334444"),
                            ("numer umowy", "umowa nr 98/7654/X")):
            with self.subTest(kind), tempfile.TemporaryDirectory() as tmp:
                for name in ("README.md", "pl.yaml"):
                    with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                        f.write("# Głos\n")
                calls = []

                def run(cmd, **kw):
                    calls.append(cmd)
                    return przejecia.subprocess.CompletedProcess(cmd, 0, "", "")
                with mock.patch.multiple(przejecia, HERE=tmp, SLOWNIK=os.path.join(tmp, "pl.yaml"), run=run,
                                         wstaw_blok=lambda t, b: t, blok_kategorii=lambda k: "",
                                         kategoria=lambda s: {}, wiadomosc_commitu=lambda *a: "m"), \
                        self.assertRaises(RuntimeError) as e:
                    przejecia.otworz_pr("HOM-999", {}, [("dodaj " + value, 2, {"przyklad": {"intencja": "X"}, "ha": {}})],
                                        "2026-W51")
                self.assertFalse([c for c in calls if {"commit", "push", "gh"} & set(c)])
                self.assertRegex(str(e.exception), kind + r" \(wiersz \d+\)")
                self.assertNotIn(value, str(e.exception))


class OpMode(unittest.TestCase):
    """HOM-625: PRZEJECIA_SSH_HOST=docker-op reads the log with `czytaj <path>`; empty = ''."""

    def test_pobierz_dziennik(self):
        sent = []

        def run(cmd, **kw):
            sent.append(cmd)
            return mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(przejecia, "SSH_HOST", "docker-op"), mock.patch.object(przejecia, "run", run):
            self.assertEqual(przejecia.pobierz_dziennik(), "")
        self.assertEqual(sent, [["ssh", "docker-op", "czytaj " + przejecia._potrzeba("takeover-log")]])

    def test_every_code_need_is_bound_to_a_file(self):
        """HOM-2144: a name used here but missing in the wiring would only fail in the weekly run."""
        with open(przejecia.__file__, encoding="utf-8") as f:
            nazwy = set(re.findall(r"""_kod\(["']([\w-]+)["']|_potrzeba\(["'](deploy-check)["']""", f.read()))
        nazwy = {a or b for a, b in nazwy}
        self.assertEqual(nazwy, {"tasks", "handoff", "checks", "session", "deploy-check"})
        for nazwa in nazwy:
            self.assertTrue(os.path.exists(przejecia._kod(nazwa)), nazwa)

    def test_weekly_entrypoint(self):
        """HOM-2006: ct103-weekly runs the --cron step through docker-op unless the host is set."""
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "python3")
            with open(fake, "w") as f:
                f.write('#!/bin/sh\necho "$PRZEJECIA_SSH_HOST $*"\n')
            os.chmod(fake, 0o755)
            env = {k: v for k, v in os.environ.items() if k != "PRZEJECIA_SSH_HOST"}
            env["PATH"] = d + ":" + env["PATH"]
            for extra, host in (({}, "docker-op"), ({"PRZEJECIA_SSH_HOST": "docker"}, "docker")):
                out = subprocess.run([os.path.join(HERE, "ct103-weekly")], env={**env, **extra},
                                     capture_output=True, text=True).stdout
                self.assertEqual(out.split(), [host, ".ai/modules/glos/kod/przejecia.py", "--cron"])

