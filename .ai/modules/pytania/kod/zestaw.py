#!/usr/bin/env python3
"""Replay complex assistant questions against a simulated home (HOM-501).

Runs serwer.rozmowa_narzedzia exactly as HA would drive it (tool calls → simulated HA → tool
results → next round), with real Claude calls through the local `claude` login, but never touches
HA or the daily counter in CT 101. Cases live in zestaw.json (the owner may append).

    python3 .ai/modules/pytania/kod/zestaw.py [--model haiku] [--tylko 1,5] [--json]

Stdlib only. Exit 0 when every case passes. Each case costs 1–5 Claude calls on the subscription.
"""
import argparse
import copy
import json
import os
import subprocess
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "domains", "_spiecie", "pytania"))   # claude_koszty.py (HOM-2185)
sys.path.insert(0, HERE)
import serwer  # noqa: E402

PLIK = os.path.join(HERE, "zestaw.json")
CEL = {"type": "object", "properties": {
    "name": {"type": "string", "description": "Name of the device or entity"},
    "area": {"type": "string", "description": "Name of the area"},
    "domain": {"type": "array", "items": {"type": "string"}, "description": "Domain of devices"}}}
TOOLS = [
    {"type": "function", "function": {"name": "GetLiveContext", "description":
        "Provides real-time information about the CURRENT state, value, or mode of devices, sensors, "
        "entities, or areas. Use this tool for questions about the current state.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "HassTurnOn", "description": "Turns on/opens a device or entity",
                                      "parameters": CEL}},
    {"type": "function", "function": {"name": "HassTurnOff", "description": "Turns off/closes a device or entity",
                                      "parameters": CEL}},
    {"type": "function", "function": {"name": "HassLightSet", "description": "Sets the brightness of a light",
                                      "parameters": {"type": "object", "properties": {
                                          **CEL["properties"], "brightness": {"type": "integer"}}}}},
]
STEROWALNE = ("light", "switch", "fan")


class Dom:
    """Minimal HA: live context and on/off by name, area and domain."""

    def __init__(self, encje):
        self.e = copy.deepcopy(encje)

    def kontekst(self):
        t = "Live Context: An overview of the areas and the devices in this smart home:\n"
        for x in self.e:
            t += f"- names: {x['nazwa']}\n  domain: {x['domena']}\n  state: '{x['stan']}'\n  areas: {x['obszar']}\n"
            if x.get("jednostka") or x.get("klasa"):
                t += "  attributes:\n"
                if x.get("jednostka"):
                    t += f"    unit_of_measurement: {x['jednostka']}\n"
                if x.get("klasa"):
                    t += f"    device_class: {x['klasa']}\n"
        return t

    def cele(self, a):
        nazwa, obszar = (a.get("name") or "").lower().strip(), (a.get("area") or "").lower().strip()
        domeny = a.get("domain") or []
        domeny = [domeny] if isinstance(domeny, str) else domeny
        w = [x for x in self.e if x["domena"] in STEROWALNE]
        if nazwa:
            w = [x for x in w if x["nazwa"].lower() == nazwa or x["id"] == nazwa]
        if obszar:
            w = [x for x in w if x["obszar"].lower() == obszar]
        if domeny:
            w = [x for x in w if x["domena"] in domeny]
        return w if (nazwa or obszar) else []

    def wykonaj(self, nazwa, a):
        if nazwa == "GetLiveContext":
            return {"data": {"result": self.kontekst()}}
        if nazwa not in ("HassTurnOn", "HassTurnOff", "HassLightSet"):
            return {"error": f"unknown tool {nazwa}"}
        cele = self.cele(a)
        if not cele:
            return {"error": "MatchFailedError: no matching entities"}
        stan = "on" if nazwa == "HassTurnOn" or (nazwa == "HassLightSet" and a.get("brightness", 1)) else "off"
        for x in cele:
            x["stan"] = stan
        return {"data": {"response_type": "action_done",
                         "success": [{"name": x["nazwa"], "type": "entity", "id": x["id"]} for x in cele]}}

    def stan(self, eid):
        return next((x["stan"] for x in self.e if x["id"] == eid), None)


def claude(model, timeout):
    def wolaj(tresc, system=None):
        r = subprocess.run(serwer.polecenie(model=model, system=system), input=tresc, capture_output=True,
                           text=True, timeout=timeout)
        res = json.loads(r.stdout)
        if res.get("is_error"):
            raise serwer.ClaudeError(str(res.get("result"))[:160])
        return res["result"]
    return wolaj


def przypadek(p, encje, wolaj):
    dom = Dom(encje)
    obszary = sorted({x["obszar"] for x in encje})
    msgs = [{"role": "system", "content": "You are a voice assistant for Home Assistant. Areas: " + ", ".join(obszary)}]
    msgs += [{"role": r, "content": t} for r, t in p.get("historia", [])]
    msgs.append({"role": "user", "content": p["pytanie"]})
    spec = serwer.narzedzia({"tools": TOOLS})
    wywolania, odp = [], ""
    for _ in range(serwer.MAKS_RUNDY + 2):
        m = serwer.rozmowa_narzedzia({"messages": msgs, "tools": TOOLS}, spec, wolaj_=wolaj,
                                     zuzyj_=lambda: (True, 0))
        if not m.get("tool_calls"):
            odp = m.get("content", "")
            break
        msgs.append(m)
        for c in m["tool_calls"]:
            f = c["function"]
            wywolania.append(f)
            msgs.append({"role": "tool", "content": json.dumps(dom.wykonaj(f["name"], f["arguments"]),
                                                               ensure_ascii=False)})
    bledy = []
    for eid, oczek in (p.get("stan") or {}).items():
        if dom.stan(eid) != oczek:
            bledy.append(f"{eid} = {dom.stan(eid)}, oczekiwano {oczek}")
    for z in p.get("zawiera", []):
        if not any(w.lower() in odp.lower() for w in z.split("|")):
            bledy.append(f"brak „{z}” w odpowiedzi")
    for z in p.get("nie_zawiera", []):
        if z.lower() in odp.lower():
            bledy.append(f"niepotrzebne „{z}” w odpowiedzi")
    return {"pytanie": p["pytanie"], "ok": not bledy, "bledy": bledy, "odpowiedz": odp,
            "rundy": serwer.rundy(msgs), "wywolania": wywolania}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", default=serwer.MODEL)
    ap.add_argument("--tylko", help="case numbers from 1, comma separated")
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(PLIK, encoding="utf-8") as f:
        z = json.load(f)
    numery = [int(x) for x in a.tylko.split(",")] if a.tylko else range(1, len(z["przypadki"]) + 1)
    wolaj = claude(a.model, a.timeout)
    wyniki = []
    with tempfile.TemporaryDirectory() as d, mock.patch.object(serwer, "PRZEJECIA", os.path.join(d, "p.jsonl")), \
            mock.patch.object(serwer, "log", lambda t: None):
        for n in numery:
            w = przypadek(z["przypadki"][n - 1], z["dom"], wolaj)
            w["nr"] = n
            wyniki.append(w)
            if not a.json:
                print(f"{'✅' if w['ok'] else '❌'} {n:2} [{w['rundy']} r.] {w['pytanie']}\n      → {w['odpowiedz']}")
                for b in w["bledy"]:
                    print(f"      ! {b}")
    ok = sum(w["ok"] for w in wyniki)
    if a.json:
        print(json.dumps(wyniki, ensure_ascii=False, indent=1))
    else:
        print(f"Wynik: {ok}/{len(wyniki)} ({a.model})")
    return 0 if ok == len(wyniki) else 1


if __name__ == "__main__":
    sys.exit(main())
