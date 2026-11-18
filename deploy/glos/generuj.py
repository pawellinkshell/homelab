#!/usr/bin/env python3
"""Generator zdań głosowych z jednego słownika (HOM-375).

Wejście:  deploy/glos/slownik/pl.yaml
Wyjście:  deploy/glos/zdania/pl/homelab.yaml       (Speech-to-Phrase)
          deploy/glos/ha-zdania/pl/homelab.yaml    (HA custom_sentences)
          deploy/glos/ha-zdania/intent_script.yaml (odpowiedzi własnych intencji HA)
          tabela „Ściągawka” w docs/asystent-glosowy.md (między znacznikami)

Użycie: python3 deploy/glos/generuj.py          # zapisuje pliki
        python3 deploy/glos/generuj.py --check  # kod wyjścia 1, gdy pliki różnią się od słownika
Wymaga PyYAML (test_slownik.py sam przygotowuje venv).
"""
import os
import re
import sys

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SLOWNIK = os.path.join(HERE, "slownik", "pl.yaml")
S2P_OUT = os.path.join(HERE, "zdania", "pl", "homelab.yaml")
HA_OUT = os.path.join(HERE, "ha-zdania", "pl", "homelab.yaml")
SCRIPT_OUT = os.path.join(HERE, "ha-zdania", "intent_script.yaml")
DOC = os.path.join(HERE, "..", "..", "docs", "asystent-glosowy.md")
DOC_BEGIN = "<!-- SCIAGAWKA:POCZATEK (generuj.py, HOM-375) -->"
DOC_END = "<!-- SCIAGAWKA:KONIEC -->"

HEADER = ("# GENEROWANY z deploy/glos/slownik/pl.yaml przez deploy/glos/generuj.py (HOM-375). Nie edytuj ręcznie:\n"
          "# zmień słownik i uruchom generator.\n")


def wczytaj():
    with open(SLOWNIK, encoding="utf-8") as f:
        return yaml.safe_load(f)


def rozwin(szablon, slownik):
    """<regula> -> (a|b|c) według `czasowniki`."""
    def zamien(m):
        return "(" + "|".join(slownik["czasowniki"][m.group(1)]) + ")"
    return re.sub(r"<(\w+)>", zamien, szablon)


def _intents(wpisy, slownik, klucz, nazwa):
    """Zbiera wpisy kategorii do słownika intents; `klucz` = 'zdania' albo 'ha'."""
    out = {}
    for kat in slownik["kategorie"]:
        for w in kat.get(klucz, []):
            blok = {"sentences": [rozwin(s, slownik) for s in w["szablony"]]}
            if w.get("sloty"):
                blok["slots"] = w["sloty"]
            if w.get("kontekst"):
                blok["requires_context"] = w["kontekst"]
            intent = w["intencja"] if klucz == "ha" else "Homelab" + w["intencja"]
            out.setdefault(intent, {"data": []})["data"].append(blok)
    return out


def listy(slownik):
    agd = slownik["agd"]
    return {
        "agd": {"values": [{"in": a["nazwa"], "out": a["nazwa"]} for a in agd]},
        "agd_dop": {"values": [{"in": a["dopelniacz"], "out": a["nazwa"]} for a in agd]},
    }


def buduj_s2p(slownik):
    return {"language": slownik["language"], "lists": listy(slownik),
            "intents": _intents(None, slownik, "zdania", "s2p")}


def buduj_ha(slownik):
    return {"language": slownik["language"], "lists": listy(slownik),
            "intents": _intents(None, slownik, "ha", "ha")}


def buduj_intent_script(slownik):
    mapa = ", ".join("'%s': '%s'" % (a["nazwa"], a["encja"] or "") for a in slownik["agd"])
    praca = ", ".join("'%s'" % s for s in slownik["stany_pracy"])
    agd_opis = {a["nazwa"]: (a["praca"], a["spoczynek"]) for a in slownik["agd"]}
    opisy = ", ".join("'%s': ['%s', '%s']" % (n, p, s) for n, (p, s) in agd_opis.items())
    return {
        "HomelabPytajOPokoj": {"speech": {"text": "W którym pokoju?"}},
        "HomelabAgd": {"speech": {"text": (
            "{% set n = agd if agd is defined else agd_dop %}"
            "{% set e = {" + mapa + "}[n] %}"
            "{% set o = {" + opisy + "}[n] %}"
            "{% if e and states(e) not in ['unknown', 'unavailable'] %}"
            "{{ n | capitalize }} {{ o[0] if states(e) in [" + praca + "] else o[1] }}."
            "{% else %}Nie znam stanu: {{ n }}.{% endif %}")}},
        "HomelabWilgotnosc": {"speech": {"text": (
            "{% set a = area_id(area) %}"
            "{% set ids = (area_entities(a) | select('match', 'sensor[.]') "
            "| select('is_state_attr', 'device_class', 'humidity') "
            "| reject('is_state', 'unavailable') | reject('is_state', 'unknown') | list) if a else [] %}"
            "{% if ids %}Wilgotność: {{ states(ids[0]) | float | round(0) | int }} procent."
            "{% else %}Nie znam wilgotności w tym pokoju.{% endif %}")}},
    }


def dump(dane, naglowek=HEADER):
    return naglowek + yaml.safe_dump(dane, allow_unicode=True, sort_keys=False, width=110)


def sciagawka(slownik):
    wiersze = []
    for kat in slownik["kategorie"]:
        zdania = [p["tekst"] for p in kat["przyklady"]]
        wiersze.append("| %s | %s |" % (kat["tytul"], "; ".join("„%s”" % z for z in zdania)))
    return ("%s\n| Co | Przykładowe zdania |\n|---|---|\n%s\n%s" % (DOC_BEGIN, "\n".join(wiersze), DOC_END))


def zaktualizuj_doc(tresc, slownik):
    blok = sciagawka(slownik)
    if DOC_BEGIN not in tresc:
        return tresc
    return re.sub(re.escape(DOC_BEGIN) + r".*?" + re.escape(DOC_END), lambda _: blok, tresc, flags=re.S)


def wszystko(slownik):
    """Zwraca {ścieżka: zawartość} dla plików generowanych."""
    with open(DOC, encoding="utf-8") as f:
        doc = f.read()
    return {
        S2P_OUT: dump(buduj_s2p(slownik)),
        HA_OUT: dump(buduj_ha(slownik)),
        SCRIPT_OUT: dump(buduj_intent_script(slownik)),
        DOC: zaktualizuj_doc(doc, slownik),
    }


def main(argv):
    pliki = wszystko(wczytaj())
    rozne = []
    for sciezka, tresc in pliki.items():
        stara = open(sciezka, encoding="utf-8").read() if os.path.exists(sciezka) else None
        if stara != tresc:
            rozne.append(os.path.relpath(sciezka))
            if "--check" not in argv:
                os.makedirs(os.path.dirname(sciezka), exist_ok=True)
                with open(sciezka, "w", encoding="utf-8") as f:
                    f.write(tresc)
    if "--check" in argv:
        if rozne:
            print("Pliki nie zgadzają się ze słownikiem (uruchom deploy/glos/generuj.py): " + ", ".join(rozne))
            return 1
        print("OK: pliki zgodne ze słownikiem.")
        return 0
    print("Zapisano: " + (", ".join(rozne) if rozne else "bez zmian"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
