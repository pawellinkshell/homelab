#!/usr/bin/env python3
"""Test słownika głosowego (HOM-375): każde zdanie przykładowe musi trafić w intencję.

1. Pliki generowane zgadzają się ze słownikiem (generuj.py --check).
2. Strona HA: wbudowane polskie intencje HA (home-assistant-intents) + ha-zdania/pl/homelab.yaml,
   dopasowanie biblioteką hassil: przykład daje oczekiwaną intencję.
3. Strona mowy: zdania z zdania/pl/homelab.yaml (Speech-to-Phrase) dopasowują przykład.
4. Każdy czasownik i pokój słownika pojawia się w jakimś zdaniu; miejscownik pokoju jest aliasem.

Wymaga PyYAML, hassil i home-assistant-intents. Brak: skrypt sam tworzy venv w
~/.cache/homelab-glos-venv (albo $HOMELAB_GLOS_VENV) i uruchamia się w nim ponownie.
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
WYMAGANE = ("pyyaml>=6,<7", "hassil", "home-assistant-intents")


def _w_venv():
    venv = os.environ.get("HOMELAB_GLOS_VENV") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "homelab-glos-venv")
    python = os.path.join(venv, "bin", "python")
    if not os.path.exists(python):
        subprocess.run([sys.executable, "-m", "venv", venv], check=True)
        subprocess.run([python, "-m", "pip", "install", "-q", *WYMAGANE], check=True)
    os.execv(python, [python, "-I", os.path.abspath(__file__), *sys.argv[1:]])


try:
    import yaml
    from hassil import Intents, recognize_all
    from hassil.intents import TextSlotList
    from home_assistant_intents import get_intents
except ImportError:
    if os.environ.get("HOMELAB_GLOS_REEXEC"):
        raise
    os.environ["HOMELAB_GLOS_REEXEC"] = "1"
    _w_venv()

sys.path.insert(0, HERE)
import generuj  # noqa: E402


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


def ha_intents(ha, wbudowane):
    """Wbudowane intencje HA z dołożonymi własnymi (tak ładuje je agent HA)."""
    d = {"language": wbudowane["language"],
         "intents": {k: {"data": list(v["data"])} for k, v in wbudowane["intents"].items()},
         "lists": {**wbudowane["lists"], **ha.get("lists", {})},
         "expansion_rules": wbudowane.get("expansion_rules", {}),
         "skip_words": wbudowane.get("skip_words", [])}
    for nazwa, blok in ha["intents"].items():
        d["intents"].setdefault(nazwa, {"data": []})["data"].extend(blok["data"])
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


def dopasuj(intents, slot_lists, tekst, kontekst):
    wyniki = recognize_all(tekst, intents, slot_lists=slot_lists, intent_context=kontekst or None) or []
    return [r.intent.name for r in wyniki]


def kontekst_przykladu(s, p):
    ctx = dict(p.get("kontekst") or {})
    if "area" in ctx:
        ctx["area"] = ctx["area"]
    if p.get("domena"):
        ctx["domain"] = p["domena"]
    return ctx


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
                trafione = dopasuj(self.ha_i, self.sl, p["tekst"], ctx)
                self.assertIn(p["intencja"], trafione,
                              f"HA nie rozumie „{p['tekst']}” jako {p['intencja']} (kontekst {ctx}); trafione: {trafione}")

    def test_przyklady_w_mowie(self):
        for kat in self.s["kategorie"]:
            for p in kat["przyklady"]:
                ctx = kontekst_przykladu(self.s, p)
                trafione = dopasuj(self.s2p_i, self.sl, p["tekst"], ctx)
                self.assertTrue(trafione, f"Speech-to-Phrase nie zna „{p['tekst']}” (kontekst {ctx})")

    def test_czasowniki_i_pokoje_w_przykladach(self):
        tekst = " ".join(p["tekst"] for k in self.s["kategorie"] for p in k["przyklady"])
        for lista in self.s["czasowniki"].values():
            for c in lista:
                self.assertIn(c, tekst, f"czasownik „{c}” nie ma zdania przykładowego")
        for p in self.s["pokoje"]:
            self.assertIn(p["miejscownik"], tekst, f"pokój „{p['nazwa']}” nie ma przykładu")

    def test_zdanie_spoza_slownika_nie_wchodzi(self):
        self.assertEqual(dopasuj(self.s2p_i, self.sl, "opowiedz mi dowcip", {}), [])
        self.assertEqual(dopasuj(self.ha_i, self.sl, "opowiedz mi dowcip", {}), [])

    def test_agd_ma_wpis_w_slownikach(self):
        for a in self.s["agd"]:
            self.assertTrue(a["dopelniacz"] and a["nazwa"])


if __name__ == "__main__":
    unittest.main()
