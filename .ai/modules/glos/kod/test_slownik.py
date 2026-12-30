#!/usr/bin/env python3
"""Test słownika głosowego (HOM-375): każde zdanie przykładowe musi trafić w intencję.

1. Pliki generowane zgadzają się ze słownikiem (generuj.py --check).
2. Strona HA: wbudowane polskie intencje HA (home-assistant-intents) + ha-zdania/pl/homelab.yaml,
   dopasowanie biblioteką hassil: przykład daje oczekiwaną intencję.
3. Strona mowy: zdania z zdania/pl/homelab.yaml (Speech-to-Phrase) dopasowują przykład.
4. Każdy czasownik i pokój słownika pojawia się w jakimś zdaniu; miejscownik pokoju jest aliasem.

Wymaga PyYAML, hassil i home-assistant-intents. Brak: skrypt sam tworzy venv w
~/.cache/homelab-glos-venv (albo $HOMELAB_GLOS_VENV) i uruchamia się w nim ponownie.
Gdy venv nie powstaje (brak python3-venv, brak sieci dla pip), a `.ai/modules/glos/kod/` nie różni się
od bazy ($HOMELAB_BASE, inaczej origin/main), test kończy się wierszem
`SKIP .ai/modules/glos/kod/test_slownik.py: …` i kodem 0, żeby środowisko nie dawało czerwonego wyniku
(HOM-731). Gdy `.ai/modules/glos/kod/` się zmienił albo różnicy nie da się odczytać, brak venv jest błędem.
"""
import os
import re
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
# Wersje przypięte do tego, co niesie HA 2026.11 (VM 100). Podbicie: razem z aktualizacją HA, w tym PR
# (sprawdź wersje `hassil` i `home-assistant-intents` w manifeście jądra HA) i ponowny przebieg testu.
WYMAGANE = ("pyyaml==6.0.3", "hassil==3.12.1", "home-assistant-intents==2026.10.27", "jinja2==3.1.6")


def _glos_bez_zmian():
    """HOM-731: True only when git shows .ai/modules/glos/kod/ equal to the base and clean in the tree.
    Any git error counts as a change, so a broken dictionary never skips its own test."""
    baza = os.environ.get("HOMELAB_BASE") or "origin/main"
    repo = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
    for cmd in (["git", "diff", "--quiet", baza, "--", HERE],  # committed and uncommitted changes
                ["git", "ls-files", "--others", "--exclude-standard", "--error-unmatch", HERE]):
        try:
            r = subprocess.run(cmd, cwd=repo, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return False
        if cmd[1] == "diff" and r.returncode != 0:
            return False
        if cmd[1] == "ls-files" and r.returncode == 0:  # an untracked file is a change
            return False
    return True


def _w_venv():
    """Venv powstaje w katalogu tymczasowym i trafia na miejsce dopiero po udanym `pip install`."""
    venv = os.environ.get("HOMELAB_GLOS_VENV") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "homelab-glos-venv")
    python = os.path.join(venv, "bin", "python")
    sprawdz = [python, "-c", "import yaml, hassil, home_assistant_intents, jinja2"]
    if not (os.path.exists(python) and subprocess.run(sprawdz, capture_output=True).returncode == 0):
        shutil.rmtree(venv, ignore_errors=True)
        tmp = venv + ".tmp-%d" % os.getpid()
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            os.makedirs(os.path.dirname(venv), exist_ok=True)
            subprocess.run([sys.executable, "-m", "venv", tmp], check=True)
            subprocess.run([os.path.join(tmp, "bin", "python"), "-m", "pip", "install", "-q", *WYMAGANE], check=True)
            os.rename(tmp, venv)
        except (OSError, subprocess.CalledProcessError) as e:
            if not _glos_bez_zmian():
                raise
            # HOM-731: an environment gap (no python3-venv, no network) on an unchanged
            # .ai/modules/glos/kod/ is not a red check; a changed one must be tested.
            print("SKIP .ai/modules/glos/kod/test_slownik.py: no venv with %s (%s)" % (", ".join(WYMAGANE), e),
                  flush=True)
            sys.exit(0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    os.execv(python, [python, "-I", os.path.abspath(__file__), *sys.argv[1:]])


try:
    import yaml
    from hassil import Intents, recognize_best
    from hassil.intents import TextSlotList
    from home_assistant_intents import get_intents
except ImportError:
    if os.environ.get("HOMELAB_GLOS_REEXEC"):
        raise
    os.environ["HOMELAB_GLOS_REEXEC"] = "1"
    _w_venv()

sys.path.insert(0, HERE)
import generuj  # noqa: E402
# HOM-378: tests of the weekly takeover-log step run here, in the same venv (CI runs only this file).
from test_przejecia import (ArchiwalnePowiazanie, DeployDocs, FormaPr, OpMode,  # noqa: E402,F401
                            PrawdziwyKsztalt, PrzekazOdmowa, PublicText, TestPrzejecia)


def zaladuj():
    s = generuj.wczytaj()
    s2p = generuj.buduj_s2p(s)
    ha = generuj.buduj_ha(s)
    wbudowane = get_intents(s["language"])
    return s, s2p, ha, wbudowane


def intents_z(dane, wbudowane):
    """Intents z danych + listy i reguły wbudowane (Speech-to-Phrase i HA dostarczają je same)."""
    d = {"language": dane["language"], "intents": dane["intents"],
         "lists": {**wbudowane["lists"], **dane.get("lists", {})},
         "expansion_rules": wbudowane.get("expansion_rules", {})}
    return Intents.from_dict(d)


METADANE = "hass_custom_sentence"


def bez_odpowiedzi(ha, wbudowane):
    """Built-in intent sentences whose `response` key (default `default`) HA's Polish responses lack."""
    odp = wbudowane["responses"]["intents"]
    return [f"{i}: {d['sentences'][0]}" for i, blok in ha["intents"].items() if i in wbudowane["intents"]
            for d in blok["data"] if d.get("response", "default") not in odp.get(i, {})]


def ha_intents(ha, wbudowane):
    """Wbudowane intencje HA z dołożonymi własnymi (tak ładuje je agent HA)."""
    d = {"language": wbudowane["language"],
         "intents": {k: {"data": list(v["data"])} for k, v in wbudowane["intents"].items()},
         "lists": {**wbudowane["lists"], **ha.get("lists", {})},
         "expansion_rules": wbudowane.get("expansion_rules", {}),
         "skip_words": wbudowane.get("skip_words", [])}
    for nazwa, blok in ha["intents"].items():
        # Jak w HA: własne zdania mają pierwszeństwo przed wbudowanymi (metadane hass_custom_sentence).
        wlasne = [{**b, "metadata": {**b.get("metadata", {}), METADANE: True}} for b in blok["data"]]
        d["intents"].setdefault(nazwa, {"data": []})["data"].extend(wlasne)
    return Intents.from_dict(d)


def listy_slotow(s):
    obszary = []
    for p in s["pokoje"]:
        obszary += [p["nazwa"], p["miejscownik"]]
    return {
        "area": TextSlotList.from_strings(obszary),
        "floor": TextSlotList.from_strings(["parter"]),
        "name": TextSlotList.from_strings([u["nazwa"] for u in s["urzadzenia"]]),
    }


def dopasuj(intents, slot_lists, tekst, kontekst, ha=False):
    """Nazwa intencji, która wygrywa (dla HA: z pierwszeństwem własnych zdań); None = brak dopasowania."""
    wynik = recognize_best(tekst, intents, slot_lists=slot_lists, intent_context=kontekst or None,
                           best_metadata_key=METADANE if ha else None, best_slot_name="name" if ha else None)
    return wynik.intent.name if wynik else None


def kontekst_przykladu(s, p):
    ctx = dict(p.get("kontekst") or {})
    if p.get("domena"):
        ctx["domain"] = p["domena"]
    return ctx


class TestBrakVenv(unittest.TestCase):
    """HOM-731: without a venv the test skips only an unchanged .ai/modules/glos/kod/."""

    def uruchom(self, baza):
        env = dict(os.environ, HOMELAB_GLOS_VENV="/proc/nope/venv", HOMELAB_BASE=baza)
        env.pop("HOMELAB_GLOS_REEXEC", None)
        # the system python has no hassil, so the script goes to _w_venv() and cannot build it
        return subprocess.run(["/usr/bin/python3", "-I", os.path.abspath(__file__)], env=env,
                              capture_output=True, text=True, timeout=120)

    def ostatnia_zmiana(self):
        return subprocess.run(["git", "log", "-1", "--format=%H", "--", HERE], cwd=HERE,
                              capture_output=True, text=True, check=True).stdout.strip()

    def test_bez_zmian_skip(self):
        if subprocess.run(
                ["git", "status", "--porcelain", "--", HERE], cwd=HERE,
                capture_output=True, text=True).stdout.strip():
            self.skipTest(".ai/modules/glos/kod/ has uncommitted changes")
        r = self.uruchom("HEAD")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SKIP .ai/modules/glos/kod/test_slownik.py:", r.stdout)

    def test_zmiana_blad(self):
        r = self.uruchom(self.ostatnia_zmiana() + "~1")  # .ai/modules/glos/kod/ differs from this base
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("SKIP", r.stdout)

    def test_nieczytelna_baza_blad(self):
        r = self.uruchom("no-such-ref-hom-731")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("SKIP", r.stdout)


class TestSlownik(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s, cls.s2p, cls.ha, cls.wbud = zaladuj()
        cls.sl = listy_slotow(cls.s)
        cls.ha_i = ha_intents(cls.ha, cls.wbud)
        cls.s2p_i = intents_z(cls.s2p, cls.wbud)

    def test_pliki_zgodne_ze_slownikiem(self):
        for sciezka, tresc in generuj.wszystko(self.s).items():
            with open(sciezka, encoding="utf-8") as f:
                self.assertEqual(f.read(), tresc, f"{sciezka} nie zgadza się ze słownikiem: uruchom generuj.py")

    def test_przyklady_w_ha(self):
        for kat in self.s["kategorie"]:
            for p in kat["przyklady"]:
                ctx = kontekst_przykladu(self.s, p)
                wygrywa = dopasuj(self.ha_i, self.sl, p["tekst"], ctx, ha=True)
                self.assertEqual(p["intencja"], wygrywa,
                                 f"HA rozumie „{p['tekst']}” (kontekst {ctx}) jako {wygrywa}, a nie {p['intencja']}")

    def test_przyklady_w_mowie(self):
        for kat in self.s["kategorie"]:
            for p in kat["przyklady"]:
                ctx = kontekst_przykladu(self.s, p)
                trafione = dopasuj(self.s2p_i, self.sl, p["tekst"], ctx)
                if p.get("tylko_ha"):
                    # Mowa nie może rozpoznać zdania, zanim HA dostanie swoją połowę (wtedy idzie do Claude'a).
                    self.assertIsNone(trafione, f"„{p['tekst']}” ma tylko_ha, a Speech-to-Phrase je zna")
                    continue
                self.assertIsNotNone(trafione, f"Speech-to-Phrase nie zna „{p['tekst']}” (kontekst {ctx})")

    def test_czasowniki_i_pokoje_w_przykladach(self):
        tekst = " ".join(p["tekst"] for k in self.s["kategorie"] for p in k["przyklady"])
        for lista in self.s["czasowniki"].values():
            for c in lista:
                self.assertIn(c, tekst, f"czasownik „{c}” nie ma zdania przykładowego")
        for p in self.s["pokoje"]:
            self.assertIn(p["miejscownik"], tekst, f"pokój „{p['nazwa']}” nie ma przykładu")

    def test_zdanie_spoza_slownika_nie_wchodzi(self):
        self.assertIsNone(dopasuj(self.s2p_i, self.sl, "opowiedz mi dowcip", {}))
        self.assertIsNone(dopasuj(self.ha_i, self.sl, "opowiedz mi dowcip", {}, ha=True))

    def test_agd_ma_wpis_w_slownikach(self):
        for a in self.s["agd"]:
            self.assertTrue(a["dopelniacz"] and a["nazwa"])

    def test_agd_ma_encje_stanu_w_intent_script(self):
        """Pusta encja = HomelabAgd zawsze odpowiada „Nie znam stanu” (błąd z przeglądu HOM-375)."""
        import yaml
        sciezka = os.path.join(HERE, "ha-zdania", "intent_script.yaml")
        with open(sciezka, encoding="utf-8") as f:
            tekst = yaml.safe_load(f)["HomelabAgd"]["speech"]["text"]
        for a in self.s["agd"]:
            self.assertRegex(a["encja"] or "", r"^sensor\.[a-z0-9_]+$", f"{a['nazwa']}: brak encji stanu")
            self.assertIn(f"'{a['nazwa']}': '{a['encja']}'", tekst)
        self.assertNotIn("'': ''", tekst)
        self.assertIn("states(e) | lower in", tekst)
        for stan in ("active", "running"):
            self.assertIn(stan, self.s["stany_pracy"])

    def test_cieple_zimne_swiatlo_ma_temperature_i_obszar(self):
        """HOM-1478: HassLightSet z temperaturą barwową i obszarem, bez Claude'a."""
        for tekst, kelwiny in (("ustaw w salonie ciepłe światło", 2700), ("ustaw zimne światło w pracowni", 6535)):
            w = recognize_best(tekst, self.ha_i, slot_lists=self.sl, best_metadata_key=METADANE)
            self.assertEqual("HassLightSet", w.intent.name, tekst)
            self.assertEqual(kelwiny, w.entities["temperature"].value, tekst)
            self.assertIn("area", w.entities, tekst)

    def test_odpowiedz_o_barwe_swiatla(self):
        """HOM-1552: szablon odpowiedzi na atrapach funkcji HA (area_id, area_entities, states)."""
        import jinja2
        tekst = generuj.buduj_intent_script(self.s)["HomelabBarwaSwiatla"]["speech"]["text"]
        env = jinja2.Environment()
        env.tests["match"] = lambda v, wzor: re.match(wzor, v) is not None
        encje = ["light.swiatlo_salon", "sensor.barwa_salon", "sensor.temperatura_salon"]

        def powiedz(czujnik, swiatlo="on", w_pokoju=encje):
            stany = {"sensor.barwa_salon": czujnik, "light.swiatlo_salon": swiatlo}
            env.tests["is_state"] = lambda e, v: stany.get(e) == v
            return env.from_string(tekst).render(
                area="salonie", area_id=lambda a: "living_room" if a == "salonie" else None,
                area_entities=lambda a: w_pokoju, states=lambda e: stany.get(e, "unknown"))

        self.assertEqual(powiedz("2242"), "Barwa światła: ciepła, około 2200 kelwinów.")
        self.assertEqual(powiedz("4329"), "Barwa światła: neutralna, około 4300 kelwinów.")
        self.assertEqual(powiedz("6535"), "Barwa światła: zimna, około 6500 kelwinów.")
        self.assertEqual(powiedz("unknown", "off"), "Światło jest wyłączone.")
        self.assertEqual(powiedz("unknown"), "Nie znam barwy, światło może świecić kolorem.")
        self.assertEqual(powiedz("2242", w_pokoju=[]), "Nie znam barwy światła w tym pokoju.")

    def test_odpowiedz_o_jasnosc_swiatla(self):
        """HOM-1479 A1: pytanie o jasność z pokojem trafia w intencję; odpowiedź z atrybutu brightness."""
        import jinja2
        for i, intencja in ((self.ha_i, "HomelabJasnoscSwiatla"), (self.s2p_i, "HomelabJasnoscPytanie")):
            for tekst in ("jaka jest jasność w salonie", "jaka jest jasność światła w kuchni"):
                w = recognize_best(tekst, i, slot_lists=self.sl, best_metadata_key=METADANE)
                self.assertEqual(intencja, w.intent.name, tekst)
                self.assertIn("area", w.entities, tekst)
        for i, intencja in ((self.ha_i, "HomelabBarwaSwiatla"), (self.s2p_i, "HomelabBarwaPytanie")):
            w = recognize_best("jaka jest barwa światła w salonie", i, slot_lists=self.sl, best_metadata_key=METADANE)
            self.assertEqual(intencja, w.intent.name)
            self.assertIn("area", w.entities)
        tekst = generuj.buduj_intent_script(self.s)["HomelabJasnoscSwiatla"]["speech"]["text"]
        env = jinja2.Environment()
        env.tests["match"] = lambda v, wzor: re.match(wzor, v) is not None

        def powiedz(stan, jasnosc=None, w_pokoju=("sensor.barwa_salon", "light.swiatlo_salon")):
            return env.from_string(tekst).render(
                area="salonie", area_id=lambda a: "living_room", area_entities=lambda a: list(w_pokoju),
                states=lambda e: stan, state_attr=lambda e, n: jasnosc)

        self.assertEqual(powiedz("on", 128), "Jasność: 50 procent.")
        self.assertEqual(powiedz("on", 255), "Jasność: 100 procent.")
        self.assertEqual(powiedz("on", 1), "Jasność: 1 procent.")
        self.assertEqual(powiedz("off"), "Światło jest wyłączone.")
        self.assertEqual(powiedz("on", 0), "Nie znam jasności światła w tym pokoju.")
        self.assertEqual(powiedz("unavailable"), "Nie znam jasności światła w tym pokoju.")
        self.assertEqual(powiedz("on", 128, w_pokoju=()), "Nie znam jasności światła w tym pokoju.")

    def test_szablony_swiatla_wiecej(self):
        """HOM-1475/1477/1480: szablony intent_script na atrapach funkcji HA."""
        import jinja2
        skr = generuj.buduj_intent_script(self.s)
        env = jinja2.Environment()
        env.tests["match"] = lambda v, wzor: re.match(wzor, v) is not None
        encje = ["light.swiatlo_salon", "switch.swiatlo_adaptacyjne_salon", "sensor.barwa_salon"]

        def r(szablon, jasnosc=128, stan="on", w_pokoju=encje, **zm):
            e = [x for x in w_pokoju if x.startswith("light.swiatlo_")]
            return env.from_string(szablon).render(
                area=zm.pop("area", "salonie"), e=e,
                area_id=lambda a: {"salonie": "living_room", "sypialni": "bedroom"}.get(a),
                area_entities=lambda a: w_pokoju, is_state=lambda x, v: stan == v,
                state_attr=lambda x, a: jasnosc, stan=stan, **zm)

        akcja = skr["HomelabJasnoscWzgledna"]["action"]
        warunek, ustaw = akcja[1]["value_template"], akcja[2]["data"]["brightness_pct"]
        self.assertEqual(r(ustaw, jasnosc=25, krok=-20), "10")  # nigdy 0: HA by zgasiło światło
        self.assertEqual(r(ustaw, jasnosc=128, krok=-20), "30")
        self.assertEqual(r(ustaw, jasnosc=230, krok=20), "100")
        self.assertEqual(r(warunek, stan="off"), "False")  # zgaszonego nie zapala
        self.assertEqual(r(skr["HomelabJasnoscWzgledna"]["speech"]["text"], krok=-20), "Przyciemniam.")

        nastroj = skr["HomelabNastroj"]
        self.assertEqual(r(nastroj["action"][0]["variables"]["p"], area="sypialni"), "sypialnia")
        self.assertEqual(r(nastroj["action"][0]["variables"]["p"], area="garażu"), "")
        self.assertEqual(r(nastroj["speech"]["text"], nastroj="relaks"), "Ustawiam nastrój relaks.")

        adapt = skr["HomelabSwiatloAdaptacyjne"]
        self.assertEqual(r(adapt["action"][0]["variables"]["s"]), "['switch.swiatlo_adaptacyjne_salon']")
        self.assertEqual(r(adapt["action"][2]["action"], stan="off"), "switch.turn_off")
        self.assertEqual(r(adapt["speech"]["text"], stan="on"), "Włączam światło adaptacyjne.")

    def test_swiatlo_wiecej_ma_sloty(self):
        """HOM-1475/1477/1480: intencja z obszarem i właściwymi slotami."""
        for tekst, intencja, sloty in (
                ("ustaw nastrój relaks w salonie", "HomelabNastroj", {"nastroj": "relaks"}),
                ("włącz lampkę nocną w sypialni", "HomelabNastroj", {"nastroj": "lampka nocna"}),
                ("przyciemnij światło w salonie", "HomelabJasnoscWzgledna", {"krok": -20}),
                ("rozjaśnij światło w pracowni", "HomelabJasnoscWzgledna", {"krok": 20}),
                ("włącz adaptacyjne światło w salonie", "HomelabSwiatloAdaptacyjne", {"stan": "on"})):
            w = recognize_best(tekst, self.ha_i, slot_lists=self.sl, best_metadata_key=METADANE)
            self.assertEqual(intencja, w.intent.name, tekst)
            self.assertIn("area", w.entities, tekst)
            for k, v in sloty.items():
                self.assertEqual(v, w.entities[k].value, tekst)

    def test_wbudowane_intencje_maja_odpowiedz(self):
        """HA mówi szablonem z `response` (bez niego `default`); brak klucza w danych HA = pusta odpowiedź."""
        self.assertEqual([], bez_odpowiedzi(self.ha, self.wbud))
        w = recognize_best("jakie światła są włączone", self.ha_i, slot_lists=self.sl, best_metadata_key=METADANE)
        self.assertEqual("which", w.response)

    def test_pytania_o_urzadzenia_zostaja_claude(self):
        """HOM-1476 (decyzja: światła lokalnie, „urządzenia” Claude): żadna lokalna intencja ich nie łapie."""
        for tekst in ("jakie urządzenia są włączone", "jakie urządzenia są teraz wyłączone",
                      "jakie urządzenia są uruchomione"):
            self.assertIsNone(dopasuj(self.ha_i, self.sl, tekst, {}, ha=True), tekst)
            self.assertIsNone(dopasuj(self.s2p_i, self.sl, tekst, {}), tekst)


if __name__ == "__main__":
    unittest.main()
