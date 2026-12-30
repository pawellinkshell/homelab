#!/usr/bin/env python3
"""Generator zdań głosowych z jednego słownika (HOM-375).

Wejście:  .ai/modules/glos/kod/slownik/pl.yaml
Wyjście:  .ai/modules/glos/kod/zdania/pl/homelab.yaml       (Speech-to-Phrase)
          .ai/modules/glos/kod/ha-zdania/pl/homelab.yaml    (HA custom_sentences)
          .ai/modules/glos/kod/ha-zdania/intent_script.yaml (odpowiedzi własnych intencji HA)

Użycie: python3 .ai/modules/glos/kod/generuj.py          # zapisuje pliki
        python3 .ai/modules/glos/kod/generuj.py --check  # kod wyjścia 1, gdy pliki różnią się od słownika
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

HEADER = ("# GENEROWANY z .ai/modules/glos/kod/slownik/pl.yaml przez .ai/modules/glos/kod/generuj.py (HOM-375). Nie edytuj ręcznie:\n"
          "# zmień słownik i uruchom generator.\n")


def wczytaj():
    with open(SLOWNIK, encoding="utf-8") as f:
        return yaml.safe_load(f)


def rozwin(szablon, slownik):
    """<regula> -> (a|b|c) według `czasowniki`."""
    def zamien(m):
        return "(" + "|".join(slownik["czasowniki"][m.group(1)]) + ")"
    return re.sub(r"<(\w+)>", zamien, szablon)


def _intents(slownik, klucz):
    """Zbiera wpisy kategorii do słownika intents; `klucz` = 'zdania' albo 'ha'."""
    out = {}
    for kat in slownik["kategorie"]:
        for w in kat.get(klucz, []):
            blok = {"sentences": [rozwin(s, slownik) for s in w["szablony"]]}
            if w.get("sloty"):
                blok["slots"] = w["sloty"]
            if w.get("odpowiedz"):
                blok["response"] = w["odpowiedz"]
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
        "nastroj": {"values": [{"in": f, "out": n["nazwa"]} for n in slownik["nastroje"] for f in n["formy"]]},
    }


def buduj_s2p(slownik):
    return {"language": slownik["language"], "lists": listy(slownik),
            "intents": _intents(slownik, "zdania")}


def buduj_ha(slownik):
    return {"language": slownik["language"], "lists": listy(slownik),
            "intents": _intents(slownik, "ha")}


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
            "{{ n | capitalize }} {{ o[0] if states(e) | lower in [" + praca + "] else o[1] }}."
            "{% else %}Nie znam stanu: {{ n }}.{% endif %}")}},
        "HomelabWilgotnosc": {"speech": {"text": (
            "{% set a = area_id(area) %}"
            "{% set ids = (area_entities(a) | select('match', 'sensor[.]') "
            "| select('is_state_attr', 'device_class', 'humidity') "
            "| reject('is_state', 'unavailable') | reject('is_state', 'unknown') | list) if a else [] %}"
            "{% if ids %}Wilgotność: {{ states(ids[0]) | float | round(0) | int }} procent."
            "{% else %}Nie znam wilgotności w tym pokoju.{% endif %}")}},
        # Room sensor „Barwa <pokój>” (HOM-651), not the lamps: Hue groups stay „on” without power.
        "HomelabBarwaSwiatla": {"speech": {"text": (
            "{% set a = area_id(area) %}"
            "{% set e = area_entities(a) if a else [] %}"
            "{% set s = e | select('match', 'sensor[.]barwa_') | list %}"
            "{% set k = states(s[0]) | int(0) if s else 0 %}"
            "{% if k %}Barwa światła: "
            "{{ 'ciepła' if k <= 3300 else 'neutralna' if k <= 5000 else 'zimna' }}, "
            "około {{ (k / 100) | round | int * 100 }} kelwinów."
            "{% elif s and e | select('match', 'light[.]swiatlo_') | select('is_state', 'off') | list %}"
            "Światło jest wyłączone."
            "{% elif s %}Nie znam barwy, światło może świecić kolorem."
            "{% else %}Nie znam barwy światła w tym pokoju.{% endif %}")}},
        # The room light's level is the mean of the lamps that are on, 0 if none (HOM-477).
        "HomelabJasnoscSwiatla": {"speech": {"text": (
            "{% set a = area_id(area) %}"
            "{% set l = area_entities(a) | select('match', 'light[.]swiatlo_') | list if a else [] %}"
            "{% set s = states(l[0]) if l else '' %}"
            "{% set b = state_attr(l[0], 'brightness') | int(0) if s == 'on' else 0 %}"
            "{% if b %}Jasność: {{ [(b / 2.55) | round | int, 1] | max }} procent."
            "{% elif s == 'off' %}Światło jest wyłączone."
            "{% else %}Nie znam jasności światła w tym pokoju.{% endif %}")}},
        # HOM-1475: script.turn_on does not wait for the ~20 s script; options of its field `pomieszczenie`.
        "HomelabNastroj": {
            "action": [
                {"variables": {"p": "{{ " + POKOJE_NASTROJU + ".get(area_id(area), '') }}"}},
                {"condition": "template", "value_template": "{{ p != '' }}"},
                {"action": "script.turn_on", "target": {"entity_id": "script.nastroj"},
                 "data": {"variables": {"pomieszczenie": "{{ p }}", "nastroj": "{{ nastroj }}"}}}],
            "speech": {"text": ("{% if area_id(area) in " + POKOJE_NASTROJU + " %}Ustawiam nastrój {{ nastroj }}."
                                "{% else %}Nie znam tego pokoju.{% endif %}")}},
        # HOM-1477: fixed step on the room light only; never 0 % (HA would turn it off), never turns a light on.
        "HomelabJasnoscWzgledna": {
            "action": [
                {"variables": {"e": "{{ " + SWIATLA_POKOJU + " }}"}},
                {"condition": "template", "value_template": "{{ e | count > 0 and is_state(e[0], 'on') }}"},
                {"action": "light.turn_on", "target": {"entity_id": "{{ e[0] }}"},
                 "data": {"brightness_pct": "{{ [[" + PROCENT + " + krok | int, 10] | max, 100] | min }}"}}],
            "speech": {"text": ("{% set e = " + SWIATLA_POKOJU + " %}"
                                "{% if not e %}Nie znam światła w tym pokoju."
                                "{% elif is_state(e[0], 'on') %}{{ 'Przyciemniam.' if krok | int < 0 else 'Rozjaśniam.' }}"
                                "{% else %}Światło jest wyłączone.{% endif %}")}},
        # HOM-1480: the room's switch „Światło adaptacyjne <pokój>” (HOM-652), never every switch of the area.
        "HomelabSwiatloAdaptacyjne": {
            "action": [
                {"variables": {"s": "{{ " + ADAPTACYJNE_POKOJU + " }}"}},
                {"condition": "template", "value_template": "{{ s | count > 0 }}"},
                {"action": "switch.turn_{{ stan }}", "target": {"entity_id": "{{ s[0] }}"}}],
            "speech": {"text": ("{% if " + ADAPTACYJNE_POKOJU + " %}"
                                "{{ 'Włączam' if stan == 'on' else 'Wyłączam' }} światło adaptacyjne."
                                "{% else %}Nie znam światła adaptacyjnego w tym pokoju.{% endif %}")}},
    }


def _w_pokoju(wzor):
    # Parenthesised: Jinja's {% if %} does not accept a bare conditional expression.
    return "((area_entities(area_id(area)) | select('match', '%s') | list) if area_id(area) else [])" % wzor


SWIATLA_POKOJU = _w_pokoju("light[.]swiatlo_")
ADAPTACYJNE_POKOJU = _w_pokoju("switch[.]swiatlo_adaptacyjne_")
PROCENT = "((state_attr(e[0], 'brightness') | int(0)) / 2.55) | round(0) | int"
POKOJE_NASTROJU = ("{'living_room': 'salon', 'dining_room': 'jadalnia', 'kitchen': 'kuchnia', 'hall': 'przedpokój', "
                   "'bathroom': 'łazienka', 'bedroom': 'sypialnia', 'working_room': 'pracownia', 'balcony': 'balkon'}")


def dump(dane, naglowek=HEADER):
    return naglowek + yaml.safe_dump(dane, allow_unicode=True, sort_keys=False, width=110)


def wszystko(slownik):
    """Zwraca {ścieżka: zawartość} dla plików generowanych."""
    return {
        S2P_OUT: dump(buduj_s2p(slownik)),
        HA_OUT: dump(buduj_ha(slownik)),
        SCRIPT_OUT: dump(buduj_intent_script(slownik)),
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
            print("Pliki nie zgadzają się ze słownikiem (uruchom .ai/modules/glos/kod/generuj.py): " + ", ".join(rozne))
            return 1
        print("OK: pliki zgodne ze słownikiem.")
        return 0
    print("Zapisano: " + (", ".join(rozne) if rozne else "bez zmian"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
