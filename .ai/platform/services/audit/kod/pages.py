"""Small audit pages with Mermaid diagrams (HOM-422), built by buduj.py from the same audyt.json.

Each page is a dict rendered by strona.html (client side, same file for every page):
    plik, tytul, kolejnosc, opis (2-3 Polish sentences), udzial {auto, hybrid, manual} (optional),
    diagramy [{tytul, opis, mermaid}], tabele [{tytul, naglowki, wiersze, filtr, filtr_kolumny}],
    podstrony [{tytul, plik, opis}] (sub-navigation, e.g. use cases),
    warianty {id: {tytul, opis, udzial, diagramy}} (views of the same file under #id: the use cases live
    in przypadki.html because pve-op deploys at most 40 files per manifest).
Extra pages from other issues: .ai/modules/homepage/kod/audyt-budowa/strony/<name>.json with the same keys (tytul, kolejnosc,
opis required); when .ai/modules/homepage/kod/audyt-budowa/strony/<name>.html exists it is used as the template instead and
`/*__DANE__*/` is replaced by the page JSON plus "nav" and `<!--__MERMAID__-->` by the script tags of
the vendored Mermaid parts. A table with "opisy_kafelkow" instead of "wiersze" gets its rows from the
Homepage config (kafelki.py, HOM-447).
"""
import json
import re
from collections import Counter, OrderedDict
from pathlib import Path

import kafelki
import wdrozenia

HERE = Path(__file__).resolve().parent
EXTRA = HERE / "strony"
KINDS = ("auto", "hybrid", "manual")
HUMAN = {"auto": 0, "hybrid": 1, "manual": 2}
RECT = {"auto": "rgba(47,125,109,0.10)", "hybrid": "rgba(196,140,26,0.16)", "manual": "rgba(178,58,91,0.13)"}
EDGE_COLOR = {"auto": "#2f7d6d", "hybrid": "#b07c12", "manual": "#b23a5b"}
EDGE_TYPE = {"api": "API", "file": "pliki", "token": "token", "deploy": "wdrożenie", "ssh": "ssh",
             "schedule": "harmonogram"}
GAP_KIND = OrderedDict([("manual-to-automate", "Ręczne do automatyzacji"), ("no-schedule", "Brak harmonogramu"),
                        ("okf-vs-code", "Karta OKF a kod"), ("other", "Inne")])
SEVERITY = {"high": "wysoka", "med": "średnia", "low": "niska"}


def q(text):
    """Text for a quoted Mermaid flowchart label."""
    return str(text).replace('"', "#quot;")


def msg(text):
    """Text for a sequence message or a gantt task: no statement separators."""
    return str(text).replace("#", "#35;").replace(";", ",").replace("\n", " ")


def task(text):
    return msg(text).replace(":", " ")


def most_human(kinds):
    return max(kinds, key=lambda k: HUMAN[k]) if kinds else "auto"


def share(kinds):
    c = Counter(kinds)
    return {k: c.get(k, 0) for k in KINDS}


# --- Kontekst (C4 level 1) -------------------------------------------------------------------

def page_kontekst(data):
    ctx = data["kontekst"]
    nodes = data["nodes"]
    ext = ctx["zewnetrzne"]
    missing = [n for n, v in nodes.items() if v["layer"] == "ludzie" and n != "owner" and n not in ext]
    if missing:
        raise SystemExit(f"kontekst: external nodes without a C4 entry: {', '.join(missing)} (audyt.json kontekst)")
    lines = ["flowchart LR"]
    for p in ctx["osoby"]:
        lines.append(f'  {p["id"]}(["<b>{q(p["nazwa"])}</b><br/><i>osoba</i><br/>{q(p["opis"])}"]):::osoba')
    s = ctx["system"]
    lines.append(f'  homelab["<b>{q(s["nazwa"])}</b><br/><i>system</i><br/>{q(s["opis"])}"]:::system')
    for nid, e in ext.items():
        lines.append(f'  {nid}["<b>{q(e["nazwa"])}</b><br/><i>system zewnętrzny</i><br/>{q(e["opis"])}"]:::zewn')
    dev = ctx["urzadzenia"]
    names = ", ".join(v["label"] for v in nodes.values() if v["layer"] == "urzadzenia")
    lines.append(f'  urzadzenia["<b>{q(dev["nazwa"])}</b><br/><i>urządzenia</i><br/>{q(names)}"]:::zewn')
    edges = []
    for r in ctx["relacje_osob"]:
        edges.append((r["z"], r["do"], r["opis"], "manual" if r["z"] != "homelab" else "auto"))
    for nid, e in ext.items():
        src, dst = ("homelab", nid) if e["kierunek"] == "z" else (nid, e.get("przez", "homelab"))
        edges.append((src, dst, e["relacja"], "auto"))
    edges.append(("homelab", "urzadzenia", dev["relacja"], "auto"))
    for i, (a, b, label, kind) in enumerate(edges):
        lines.append(f'  {a} -->|"{q(label)}"| {b}')
    for i, (*_, kind) in enumerate(edges):
        lines.append(f"  linkStyle {i} stroke:{EDGE_COLOR[kind]},stroke-width:2px")
    page = data["strony"]["kontekst"]
    return {
        "plik": "kontekst.html", "tytul": page["tytul"], "kolejnosc": 10, "opis": page["opis"],
        "udzial": share([e[3] for e in edges]),
        "diagramy": [{"tytul": "Homelab i jego otoczenie",
                      "opis": "Prostokąty z ciemnym tłem to ludzie i nasz system, jasne to usługi spoza domu.",
                      "mermaid": "\n".join(lines)}],
    }


# --- Kontenery (C4 level 2) ------------------------------------------------------------------

def container_map(data):
    where = {}
    for c in data["kontenery"]:
        for n in c["zawiera"]:
            if n in where:
                raise SystemExit(f"kontenery: node {n} in {where[n]} and {c['id']}")
            where[n] = c["id"]
    for n, v in data["nodes"].items():
        if v["layer"] == "urzadzenia":
            where[n] = "urzadzenia"
        elif v["layer"] == "ludzie":
            where[n] = n
        elif n not in where:
            raise SystemExit(f"kontenery: node {n} ({v['layer']}) is in no container (audyt.json kontenery)")
    return where


def edge_kind(e):
    if "owner" in (e["from"], e["to"]):
        return "manual"
    if "claude-gate" in (e["from"], e["to"]):
        return "hybrid"
    return "auto"


def page_kontenery(data):
    where = container_map(data)
    pairs = OrderedDict()
    for e in data["edges"]:
        a, b = where[e["from"]], where[e["to"]]
        if a == b:
            continue
        key = tuple(sorted((a, b)))
        p = pairs.setdefault(key, {"dirs": set(), "types": [], "kinds": [], "n": 0})
        p["dirs"].add((a, b))
        p["types"].append(EDGE_TYPE.get(e["type"], e["type"]))
        p["kinds"].append(edge_kind(e))
        p["n"] += 1
    used = {x for k in pairs for x in k}
    lines = ["flowchart LR"]
    machines = data["maszyny"]
    for m, mname in machines.items():
        members = [c for c in data["kontenery"] if c["maszyna"] == m]
        lines.append(f'  subgraph m_{m}["{q(mname)}"]')
        for c in members:
            lines.append(f'    {c["id"]}["<b>{q(c["nazwa"])}</b><br/>{q(c["adres"])}<br/><small>{q(c["co"])}</small>"]:::kontener')
        lines.append("  end")
    ext = data["kontekst"]["zewnetrzne"]
    for nid, v in data["nodes"].items():
        if v["layer"] == "ludzie" and nid in used:
            cls = "osoba" if nid == "owner" else "zewn"
            name = "Właściciel" if nid == "owner" else ext.get(nid, {}).get("nazwa", v["label"])
            lines.append(f'  {nid}["<b>{q(name)}</b>"]:::{cls}')
    if "urzadzenia" in used:
        lines.append(f'  urzadzenia["<b>{q(data["kontekst"]["urzadzenia"]["nazwa"])}</b>"]:::zewn')
    kinds = []
    for (a, b), p in pairs.items():
        types = ", ".join(dict.fromkeys(p["types"]))
        label = f"{types} ({p['n']})" if p["n"] > 1 else types
        if len(p["dirs"]) == 2:
            lines.append(f'  {a} <-->|"{q(label)}"| {b}')
        else:
            src, dst = next(iter(p["dirs"]))
            lines.append(f'  {src} -->|"{q(label)}"| {dst}')
        kinds.append(most_human(p["kinds"]))
    for i, k in enumerate(kinds):
        lines.append(f"  linkStyle {i} stroke:{EDGE_COLOR[k]},stroke-width:{2 if k == 'auto' else 3}px")
    rows = [[c["nazwa"], c["adres"], machines[c["maszyna"]], c["co"]] for c in data["kontenery"]]
    page = data["strony"]["kontenery"]
    return {
        "plik": "kontenery.html", "tytul": page["tytul"], "kolejnosc": 20, "opis": page["opis"], "udzial": share(kinds),
        "diagramy": [{"tytul": "Hosty, kontenery i połączenia",
                      "opis": "Linia czerwona zaczyna się u Ciebie, żółta idzie przez przełącznik claude-gate, "
                              "zielona działa sama. Liczba w nawiasie mówi, ile połączeń audyt opisuje na tej linii.",
                      "mermaid": "\n".join(lines)}],
        "tabele": [{"tytul": "Adresy", "naglowki": ["Host", "Adres", "Maszyna", "Co tam działa"], "wiersze": rows}],
    }


# --- Ciemna fabryka --------------------------------------------------------------------------

def page_fabryka(data):
    life = {s["name"]: s for s in data["lifecycle"]}
    fab = data["fabryka"]
    lines = ["flowchart TB"]
    kinds = []
    gates = []
    for n in fab["wezly"]:
        if "etap" in n:
            s = life.get(n["etap"])
            if s is None:
                raise SystemExit(f"fabryka: unknown lifecycle stage {n['etap']}")
            text, kind = f"<b>{q(s['name'])}</b><br/>{q(s['short'])}", s["kind"]
            if s.get("gates"):
                gates.append((n["id"], s["gates"]))
        else:
            text, kind = q(n["tekst"]), n["rodzaj"]
        kinds.append(kind)
        shape = n.get("ksztalt")
        if shape == "romb":
            lines.append(f'  {n["id"]}{{"{text}"}}:::{kind}')
        elif shape == "koniec":
            lines.append(f'  {n["id"]}(["{text}"]):::{kind}')
        else:
            lines.append(f'  {n["id"]}["{text}"]:::{kind}')
    count = 0
    for a, b, label in fab["krawedzie"]:
        lines.append(f'  {a} -->|"{q(label)}"| {b}' if label else f"  {a} --> {b}")
        count += 1
    for nid, g in gates:
        lines.append(f'  g_{nid}{{{{"{q("<br/>".join(g))}"}}}}:::brama')
        lines.append(f"  g_{nid} -.- {nid}")
    page = data["strony"]["fabryka"]
    rows = [[s["name"], {"auto": "automatyczne", "hybrid": "hybrydowe", "manual": "ręczne"}[s["kind"]],
             s["short"], ", ".join(s.get("gates", [])) or "—"] for s in data["lifecycle"]]
    # HOM-580: a variant of przypadki.html; fabryka.html is now the page „Wdrożenia i klasa C” (wdrozenia.py)
    return {
        "id": "fabryka", "plik": "przypadki.html#fabryka", "tytul": page["tytul"], "opis": page["opis"],
        "udzial": share(kinds),
        "diagramy": [{"tytul": "Jedna zmiana od zadania do przekazania sesji",
                      "opis": "Romby to decyzje, które podejmuje automat; strzałka FAIL wraca do poprawek, "
                              "wyczerpane rundy (6, najwyżej 11) zatrzymują zmianę u Ciebie.",
                      "mermaid": "\n".join(lines)}],
        "tabele": [{"tytul": "Etapy i bramki", "naglowki": ["Etap", "Kto", "Co się dzieje", "Bramki"], "wiersze": rows}],
    }


# --- Przypadki użycia ------------------------------------------------------------------------

def flat_steps(steps):
    for s in steps:
        if isinstance(s, dict):
            yield from flat_steps(s["kroki"])
            for alt in s.get("inaczej", []):
                yield from flat_steps(alt["kroki"])
        else:
            yield s


def seq_lines(steps, ids, indent="  "):
    out, run_kind = [], None

    def close():
        nonlocal run_kind
        if run_kind is not None:
            out.append(f"{indent}end")
            run_kind = None

    for s in steps:
        if isinstance(s, dict):
            close()
            out.append(f"{indent}{s['blok']} {msg(s['warunek'])}")
            out.extend(seq_lines(s["kroki"], ids, indent + "  "))
            for alt in s.get("inaczej", []):
                out.append(f"{indent}else {msg(alt['warunek'])}")
                out.extend(seq_lines(alt["kroki"], ids, indent + "  "))
            out.append(f"{indent}end")
            continue
        a, b, text, kind = s
        for p in (a, b):
            if p not in ids:
                raise SystemExit(f"przypadek: unknown participant {p}")
        if kind != run_kind:
            close()
            out.append(f"{indent}rect {RECT[kind]}")
            run_kind = kind
        out.append(f"{indent}  {a}->>{b}: {msg(text)}")
    close()
    return out


def page_przypadek(case):
    ids = {p[0] for p in case["uczestnicy"]}
    lines = ["sequenceDiagram", "  autonumber"]
    for pid, name in case["uczestnicy"]:
        kind = "actor" if name == "Właściciel" else "participant"
        lines.append(f"  {kind} {pid} as {msg(name)}")
    lines += seq_lines(case["kroki"], ids)
    return {
        "id": case["id"], "plik": f"przypadki.html#{case['id']}", "tytul": case["tytul"], "opis": case["opis"],
        "udzial": share([s[3] for s in flat_steps(case["kroki"])]),
        "diagramy": [{"tytul": "Kto co robi, krok po kroku",
                      "opis": "Numery to kolejność kroków; ramki alt i opt to rozgałęzienia.",
                      "mermaid": "\n".join(lines)}],
    }


def page_przypadki(data, cases, extra=()):
    """extra: variants that are not use cases (the factory path, HOM-580), listed after them."""
    lines = ["flowchart LR"]
    triggers = OrderedDict()
    for c in data["przypadki"]:
        first = next(flat_steps(c["kroki"]))
        name = dict(c["uczestnicy"])[first[0]]
        triggers.setdefault(name, []).append(c)
    for t, (name, cs) in enumerate(triggers.items()):
        cls = "osoba" if name == "Właściciel" else "zewn"
        lines.append(f'  t{t}(["{q(name)}"]):::{cls}')
        for c in cs:
            kind = most_human([s[3] for s in flat_steps(c["kroki"])])
            cid = c["id"].replace("-", "_")
            lines.append(f'  {cid}["{q(c["tytul"])}"]:::{kind}')
            lines.append(f"  t{t} --> {cid}")
            lines.append(f'  click {cid} href "przypadki.html#{c["id"]}"')
    page = data["strony"]["przypadki"]
    kinds = [s[3] for c in data["przypadki"] for s in flat_steps(c["kroki"])]
    return {
        "plik": "przypadki.html", "tytul": page["tytul"], "kolejnosc": 40, "opis": page["opis"], "udzial": share(kinds),
        "diagramy": [{"tytul": "Co uruchamia który przypadek",
                      "opis": "Kolor przypadku to najbardziej ręczny krok w środku. Kliknij przypadek, żeby zobaczyć jego diagram.",
                      "mermaid": "\n".join(lines)}],
        "podstrony": [{"tytul": p["tytul"], "plik": p["plik"], "opis": p["opis"]} for p in [*cases, *extra]],
        "warianty": {p["id"]: {k: p[k] for k in ("tytul", "opis", "udzial", "diagramy")} for p in [*cases, *extra]},
    }


# --- Harmonogram -----------------------------------------------------------------------------

def page_harmonogram(data, timeline):
    day_names = ["pon", "wt", "śr", "czw", "pt", "sob", "nd"]
    sections = OrderedDict()
    weekly, often, other = [], [], []
    kinds = []
    for t in sorted(timeline, key=lambda t: (t.get("host", ""), t.get("at") or [[99, 0]])):
        kinds.append(t.get("kind", "auto"))
        if t.get("every"):
            often.append([t["name"], f"co {t['every']} min", t.get("host", "?"), t.get("source", "")])
            continue
        if not t.get("at"):
            other.append([t["name"], t.get("when", "?"), t.get("host", "?"), t.get("source", "")])
            continue
        if t.get("days") and len(t["days"]) < 7:
            days = "/".join(day_names[d] for d in t["days"])
            for h, m in t["at"]:
                weekly.append([days, f"{h:02d}:{m:02d}", t["name"], t.get("host", "?")])
            continue
        for h, m in t["at"]:
            start = h * 60 + m
            dur = max(min(int(t.get("dur", 15)), 24 * 60 - start), 5)
            tag = {"auto": "", "hybrid": "active, ", "manual": "crit, "}[t.get("kind", "auto")]
            sections.setdefault(t.get("host", "?"), []).append(
                f"  {task(t['name'])} :{tag}{h:02d}:{m:02d}, {dur}m")
    lines = ["gantt", "  dateFormat HH:mm", "  axisFormat %H:%M", "  tickInterval 2hour", "  todayMarker off"]
    for host, tasks in sections.items():
        lines.append(f"  section {task(host)}")
        lines.extend(tasks)
    weekly.sort(key=lambda r: (day_names.index(r[0].split("/")[0]), r[1]))
    page = data["strony"]["harmonogram"]
    tables = [{"tytul": "Raz w tygodniu", "naglowki": ["Dzień", "Godzina", "Co", "Gdzie"], "wiersze": weekly},
              {"tytul": "Co kilka minut", "naglowki": ["Co", "Jak często", "Gdzie", "Źródło"], "wiersze": often}]
    if other:
        tables.append({"tytul": "Bez stałej godziny", "naglowki": ["Co", "Kiedy", "Gdzie", "Źródło"], "wiersze": other})
    return {
        "plik": "harmonogram.html", "tytul": page["tytul"], "kolejnosc": 50, "opis": page["opis"], "udzial": share(kinds),
        "diagramy": [{"tytul": "Doba",
                      "opis": "Pasek to zadanie od godziny startu przez typowy czas trwania; sekcje to hosty.",
                      "mermaid": "\n".join(lines)}],
        "tabele": tables,
    }


# --- Luki ------------------------------------------------------------------------------------

def page_luki(data):
    gaps = data["mismatches"]
    areas = {a["id"]: a["name"].split(":")[0] for a in data["areas"]}
    c = Counter(m["kind"] for m in gaps)
    pie = ["pie showData"] + [f'  "{GAP_KIND[k]}" : {c[k]}' for k in GAP_KIND if c.get(k)]
    by_area = Counter(areas.get(m["area"], m["area"]) for m in gaps).most_common()
    rows = [[m["id"], areas.get(m["area"], m["area"]), GAP_KIND.get(m["kind"], m["kind"]),
             SEVERITY.get(m["severity"], m["severity"]), m["desc"]]
            for m in sorted(gaps, key=lambda m: ({"high": 0, "med": 1, "low": 2}[m["severity"]], m["id"]))]
    page = data["strony"]["luki"]
    return {
        "plik": "luki.html", "tytul": page["tytul"], "kolejnosc": 60, "opis": page["opis"],
        "diagramy": [{"tytul": "Rodzaje luk", "opis": f"Razem {len(gaps)} pozycji.", "mermaid": "\n".join(pie)}],
        "slupki": [{"tytul": "Gdzie jest ich najwięcej", "opis": "Obszary według liczby luk.",
                    "pozycje": [[a, n] for a, n in by_area]}],
        "tabele": [{"tytul": "Lista", "naglowki": ["Nr", "Obszar", "Rodzaj", "Waga", "Opis"], "wiersze": rows,
                    "filtr": True, "filtr_kolumny": [1, 2, 3]}],
    }


# --- Składanie -------------------------------------------------------------------------------

def extra_pages():
    pages = []
    for path in sorted(EXTRA.glob("*.json")) if EXTRA.is_dir() else []:
        p = kafelki.fill(json.loads(path.read_text(encoding="utf-8")))
        for key in ("tytul", "kolejnosc", "opis"):
            if key not in p:
                raise SystemExit(f"{path.relative_to(HERE.parents[4])}: missing key {key}")
        p["plik"] = f"{path.stem}.html"
        tpl = path.with_suffix(".html")
        if tpl.exists():
            p["_szablon"] = tpl
        pages.append(p)
    return pages


def sentences(text):
    return len([s for s in re.split(r"(?<=[.!?])\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ„])", text.strip()) if s])


def all_pages(data, timeline):
    cases = [page_przypadek(c) for c in data["przypadki"]]
    pages = [page_kontekst(data), page_kontenery(data), wdrozenia.page(), page_przypadki(data, cases, [page_fabryka(data)]),
             page_harmonogram(data, timeline), page_luki(data)] + extra_pages()
    files = [p["plik"] for p in pages]
    if len(files) != len(set(files)) or "index.html" in files:
        raise SystemExit(f"audit pages: duplicate file name in {files}")
    return sorted(pages, key=lambda p: p["kolejnosc"])


def render(pages, meta, template, scripts):
    """scripts: the <script> tags that load Mermaid (mermaid.script_tags())."""
    nav = [{"tytul": p["tytul"], "plik": p["plik"]} for p in pages]
    out = {}
    for p in pages:
        tpl = p.pop("_szablon", None)
        blob = dict(p, nav=nav, meta=meta)
        text = json.dumps(blob, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        if tpl:
            html = tpl.read_text(encoding="utf-8").replace("/*__DANE__*/", text)
        else:
            html = template.replace("__DANE__", text)
        out[p["plik"]] = html.replace("<!--__MERMAID__-->", scripts)
    return out
