#!/usr/bin/env python3
"""Weekly voice dictionary update from the takeover log (HOM-378).

The takeover log (need `takeover-log`) holds every command that Assist did not know and Claude executed
with HA tools (HOM-376). Once a week this script, in CT 103:

1. reads the log through `ssh docker` (never prints command texts: logs carry counts only);
2. groups the last 7 days by normalised command text;
3. a command seen >= 2 times whose single tool call is an intent the dictionary already uses
   (`przyklady` / `ha` in .ai/modules/glos/kod/slownik/pl.yaml) becomes a template + example in the category
   `przejecia`, but only when hassil confirms it (HA side gives that intent, Speech-to-Phrase knows it,
   every other example still passes);
4. anything else repeated goes to a list in a Linear comment;
5. nothing new -> does nothing (no issue, no PR, no comment).

With something new it creates one HOM issue for the week, a PR `Closes HOM-n` (dictionary + generated
files) and hands the PR to a Sonnet session (CI, pr-review, automerge, `app-deploy glos`, HA files).

Usage:
  przejecia.py --cron                      the weekly run (fresh worktree from origin/main, then the real run)
  przejecia.py --proba [--plik F]          dry run: print the plan (with texts, terminal only), change nothing
Exit 0 also when there is nothing to do. Needs PyYAML + hassil: runs in test_slownik.py's venv.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))


def _potrzeba(name):
    """Path of a need from module.yaml, as the wiring binds it (HOM-2144); read on use: an installed copy has no repo."""
    with open(os.path.join(REPO, ".ai/domains/_spiecie/glos/potrzeby.json"), encoding="utf-8") as f:
        return json.load(f)[name]["path"]


def _kod(name, root=REPO):
    """Path of repo code this module needs, in the checkout `root`."""
    return os.path.join(root, _potrzeba(name))


SLOWNIK = os.path.join(HERE, "slownik", "pl.yaml")
# HOM-625: "docker-op" = the closed-list key (ct101-op in CT 101); "docker" = the full key.
SSH_HOST = os.environ.get("PRZEJECIA_SSH_HOST", "docker")
STAN = os.path.expanduser(os.environ.get("GLOS_PRZEJECIA_STAN", "~/.local/state/glos-przejecia/stan.json"))
GLOWNE = os.path.expanduser("~/homelab")
OKNO_DNI = 7
PROG = 2
PAMIEC_DNI = 90
KATEGORIA = "przejecia"
ZNACZNIK = "# Rozbudowa skryptem"
ODCZYTY = {"GetLiveContext"}  # read-only: they change nothing, so they do not name the command's intent
# A failed tool result; a regex because the log cuts results at 300 characters (not valid JSON).
BLAD = re.compile(r'"success"\s*:\s*false|"error"\s*:\s*(true|"|\{)|^(?!\s*\{).*error', re.I)


def log(msg):
    print("przejecia: " + msg, flush=True)


# ---------------------------------------------------------------- reading and grouping

def normalizuj(tekst):
    t = re.sub(r"[.,!?;:„”\"'()]+", " ", (tekst or "").lower())
    return re.sub(r"\s+", " ", t).strip()


def wczytaj_dziennik(tekst):
    """JSONL text -> list of entries; broken lines are skipped."""
    out = []
    for linia in (tekst or "").splitlines():
        try:
            w = json.loads(linia)
        except ValueError:
            continue
        if isinstance(w, dict) and isinstance(w.get("polecenie"), str) and isinstance(w.get("narzedzia"), list):
            out.append(w)
    return out


def _czas(ts):
    try:
        t = datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def _nazwa(n):
    """Intent name without the server prefix of the log (`light__HassLightSet` -> `HassLightSet`)."""
    return str(n.get("name")).split("__")[-1]


def _czynnosci(w):
    """Tool calls that name the command: without the reads, unless it did nothing but read."""
    n = [x for x in w["narzedzia"] if isinstance(x, dict)]
    return [x for x in n if _nazwa(x) not in ODCZYTY] or n


def _sygnatura(czynnosci):
    return json.dumps([[_nazwa(n), n.get("arguments") or {}] for n in czynnosci], ensure_ascii=False, sort_keys=True)


def grupuj(wpisy, teraz, dni=OKNO_DNI):
    """Entries of the last `dni` days -> {normalised text: {licz, wywolania (most common), blad}}."""
    od = teraz - datetime.timedelta(days=dni)
    grupy = {}
    for w in wpisy:
        t = _czas(w.get("ts"))
        tekst = normalizuj(w["polecenie"])
        if t is None or not (od <= t <= teraz) or not tekst:
            continue
        g = grupy.setdefault(tekst, {"licz": 0, "sygn": {}, "blad": 0, "zlozone": 0})
        g["licz"] += 1
        nazwy = {_nazwa(n) for n in w["narzedzia"] if isinstance(n, dict)}
        if nazwy & ODCZYTY and nazwy - ODCZYTY:  # action + read: an entry would drop the question (HOM-1891)
            g["zlozone"] += 1
        czynnosci = _czynnosci(w)
        s = _sygnatura(czynnosci)
        g["sygn"][s] = g["sygn"].get(s, 0) + 1
        if any(BLAD.search(str(n.get("wynik", ""))) for n in czynnosci):
            g["blad"] += 1
    for g in grupy.values():
        g["wywolania"] = json.loads(max(g["sygn"].items(), key=lambda kv: kv[1])[0])
        del g["sygn"]
    return grupy


# ---------------------------------------------------------------- proposing entries

def znane_intencje(s):
    out = set()
    for kat in s["kategorie"]:
        out |= {p["intencja"] for p in kat.get("przyklady", [])}
        out |= {h["intencja"] for h in kat.get("ha", [])}
    return out


def _slowo(tekst, fraza):
    """Position of `fraza` as whole words in `tekst`, or None."""
    m = re.search(r"(?<!\w)" + re.escape(fraza.lower()) + r"(?!\w)", tekst)
    return m


def _jedna_wartosc(v):
    if isinstance(v, list):
        return v[0] if len(v) == 1 else None
    return v


def propozycja(tekst, wywolania, s):
    """(entry, None) or (None, reason in Polish). Entry: przyklad, zdanie (s2p), ha (HA custom sentence)."""
    if len(wywolania) != 1:
        return None, "kilka wywołań narzędzi naraz"
    nazwa, arg = wywolania[0][0], dict(wywolania[0][1] or {})
    if nazwa not in znane_intencje(s):
        return None, f"intencja {nazwa} spoza słownika (nowa intencja: osobne zadanie)"
    szablon, sloty, kontekst_s2p, przyklad = tekst, {}, {}, {"tekst": tekst, "intencja": nazwa}
    if "{" in tekst or "}" in tekst or "<" in tekst or "[" in tekst or "|" in tekst:
        return None, "znaki składni hassil w tekście"
    area = arg.pop("area", None)
    if isinstance(area, str) and area:
        pokoj = next((p for p in s["pokoje"] if area.lower() in (p["nazwa"].lower(), p["miejscownik"].lower())), None)
        m = None
        for forma in ([pokoj["miejscownik"], pokoj["nazwa"]] if pokoj else []):
            m = _slowo(szablon, forma)
            if m:
                break
        if m:
            szablon = szablon[:m.start()] + "{area}" + szablon[m.end():]
        else:
            sloty["area"] = area
    name = arg.pop("name", None)
    if isinstance(name, str) and name:
        urz = next((u for u in s["urzadzenia"] if u["nazwa"].lower() == name.lower()), None)
        m = _slowo(szablon, name) if urz else None
        if m:
            szablon = szablon[:m.start()] + "{name}" + szablon[m.end():]
            kontekst_s2p = {"domain": [urz["domena"]]}
            przyklad["domena"] = urz["domena"]
        else:
            sloty["name"] = name
    for k, v in arg.items():
        v = _jedna_wartosc(v)
        if v is None or isinstance(v, (dict, list)):
            return None, f"argument {k} z kilkoma wartościami"
        sloty[k] = v
    if "domain" in sloty and "domena" not in przyklad and "{name}" not in szablon and "name" in sloty:
        przyklad["domena"] = sloty["domain"]
    zdanie = {"intencja": "Przejecia", "szablony": [szablon]}
    if kontekst_s2p:
        zdanie["kontekst"] = kontekst_s2p
    ha = {"intencja": nazwa, "szablony": [szablon]}
    if sloty:
        ha["sloty"] = sloty
    return {"przyklad": przyklad, "zdanie": zdanie, "ha": ha}, None


def kategoria(s):
    kat = next((k for k in s["kategorie"] if k.get("id") == KATEGORIA), None)
    if kat is None:
        kat = {"id": KATEGORIA, "tytul": "Zdania z dziennika przejęć (HOM-378, dopisuje .ai/modules/glos/kod/przejecia.py)",
               "zdania": [], "ha": [], "przyklady": []}
        s["kategorie"].append(kat)
    for k in ("zdania", "ha", "przyklady"):
        kat.setdefault(k, [])
    return kat


def _narzedzia_testu():
    """test_slownik.py helpers (hassil); imported lazily, test_slownik imports this module's tests."""
    sys.path.insert(0, HERE)
    import generuj
    import test_slownik as t
    return generuj, t


class Sprawdzarka:
    def __init__(self):
        self.generuj, self.t = _narzedzia_testu()
        from home_assistant_intents import get_intents
        self.wbud = get_intents("pl")

    def bledy(self, s):
        """Failing examples of dictionary `s` (list of strings); [] = every example passes on both sides."""
        t = self.t
        ha_i = t.ha_intents(self.generuj.buduj_ha(s), self.wbud)
        s2p_i = t.intents_z(self.generuj.buduj_s2p(s), self.wbud)
        sl = t.listy_slotow(s)
        out = [f"odpowiedź HA: {x}" for x in t.bez_odpowiedzi(self.generuj.buduj_ha(s), self.wbud)]
        for kat in s["kategorie"]:
            for p in kat["przyklady"]:
                ctx = t.kontekst_przykladu(s, p)
                if t.dopasuj(ha_i, sl, p["tekst"], ctx, ha=True) != p["intencja"]:
                    out.append(f"HA: {p['tekst']}")
                # HA-only examples wait for the owner's HA install; Speech-to-Phrase must not know them yet.
                if (t.dopasuj(s2p_i, sl, p["tekst"], ctx) is None) != bool(p.get("tylko_ha")):
                    out.append(f"mowa: {p['tekst']}")
        return out

    def odpowiedz(self, ha):
        """(key or None, ok): the HA response key a new built-in intent sentence needs (HOM-2134)."""
        odp = self.wbud["responses"]["intents"].get(ha["intencja"], {})
        if ha["intencja"] not in self.wbud["intents"] or "default" in odp:
            return None, True
        klucze = [k for k in ha.get("sloty", {}) if k in odp]  # e.g. HassLightSet brightness -> "brightness"
        return (klucze[0], True) if len(klucze) == 1 else (None, False)

    def zna(self, s, przyklad):
        """(HA gives the intent, Speech-to-Phrase knows the text) for the current dictionary."""
        t = self.t
        ctx = t.kontekst_przykladu(s, przyklad)
        sl = t.listy_slotow(s)
        ha = t.dopasuj(t.ha_intents(self.generuj.buduj_ha(s), self.wbud), sl, przyklad["tekst"], ctx, ha=True)
        mowa = t.dopasuj(t.intents_z(self.generuj.buduj_s2p(s), self.wbud), sl, przyklad["tekst"], ctx)
        return ha == przyklad["intencja"], mowa is not None


def plan(grupy, s, zgloszone, sprawdzarka):
    """-> (dopisane: [(tekst, licz, wpis)], reszta: [(tekst, licz, powód)], s with additions)."""
    import copy
    s = copy.deepcopy(s)
    dopisane, reszta = [], []
    for tekst in sorted(grupy, key=lambda k: (-grupy[k]["licz"], k)):
        g = grupy[tekst]
        if g["licz"] < PROG or tekst in zgloszone:
            continue
        if g["blad"] * 2 > g["licz"]:
            reszta.append((tekst, g["licz"], "narzędzie HA zwracało błąd"))
            continue
        if g["zlozone"]:
            reszta.append((tekst, g["licz"], "czynność i odczyt naraz: wpis zgubiłby pytanie"))
            continue
        wpis, powod = propozycja(tekst, g["wywolania"], s)
        if wpis is None:
            reszta.append((tekst, g["licz"], powod))
            continue
        try:
            ha_zna, mowa_zna = sprawdzarka.zna(s, wpis["przyklad"])
        except Exception:  # noqa: BLE001 - one odd command must not stop the week
            reszta.append((tekst, g["licz"], "hassil nie przetworzył zdania"))
            continue
        if ha_zna and mowa_zna:
            reszta.append((tekst, g["licz"], "już w słowniku: sprawdź, czy pliki HA są wgrane (HOM-375)"))
            continue
        proba = copy.deepcopy(s)
        kat = kategoria(proba)
        kat["przyklady"].append(wpis["przyklad"])
        kat["zdania"].append(wpis["zdanie"])
        if not ha_zna:
            klucz, ok = sprawdzarka.odpowiedz(wpis["ha"])
            if not ok:
                reszta.append((tekst, g["licz"], "brak jednej pasującej odpowiedzi HA dla " + wpis["ha"]["intencja"]))
                continue
            if klucz:
                wpis["ha"]["odpowiedz"] = klucz
            kat["ha"].append(wpis["ha"])
        else:
            wpis = {**wpis, "ha": None}
        try:
            bledy = sprawdzarka.bledy(proba)
        except Exception as e:  # noqa: BLE001 - e.g. a template hassil cannot parse
            bledy = [f"hassil: {type(e).__name__}"]
        if bledy:
            reszta.append((tekst, g["licz"], "test hassil nie przechodzi: " + "; ".join(bledy[:3])))
            continue
        s = proba
        dopisane.append((tekst, g["licz"], wpis))
    return dopisane, reszta, s


# ---------------------------------------------------------------- writing the dictionary

def _flow(v):
    return json.dumps(v, ensure_ascii=False)


def blok_kategorii(kat):
    """YAML text of the `przejecia` category (the script owns this block; rest of pl.yaml is untouched)."""
    w = [f"  - id: {kat['id']}", f"    tytul: {_flow(kat['tytul'])}"]
    if kat.get("zdania"):
        w.append("    zdania:")
        for z in kat["zdania"]:
            w.append(f"      - intencja: {z['intencja']}")
            w.append(f"        szablony: {_flow(z['szablony'])}")
            if z.get("kontekst"):
                w.append(f"        kontekst: {_flow(z['kontekst'])}")
    if kat.get("ha"):
        w.append("    ha:")
        for h in kat["ha"]:
            w.append(f"      - intencja: {h['intencja']}")
            w.append(f"        szablony: {_flow(h['szablony'])}")
            if h.get("sloty"):
                w.append(f"        sloty: {_flow(h['sloty'])}")
            if h.get("kontekst"):
                w.append(f"        kontekst: {_flow(h['kontekst'])}")
            if h.get("odpowiedz"):
                w.append(f"        odpowiedz: {h['odpowiedz']}")
    w.append("    przyklady:")
    for p in kat["przyklady"]:
        w.append(f"      - {_flow(p)}")
    return "\n".join(w) + "\n"


def wstaw_blok(tekst, blok):
    """Replace the existing `przejecia` category in the pl.yaml text, or insert it before the closing comment."""
    linie = tekst.splitlines(keepends=True)
    start = next((i for i, l in enumerate(linie) if l.rstrip("\n") == f"  - id: {KATEGORIA}"), None)
    if start is not None:
        koniec = start + 1
        while koniec < len(linie) and not linie[koniec].startswith("  - id:") and (
                linie[koniec].startswith("    ") or not linie[koniec].strip()):
            koniec += 1
        while koniec > start + 1 and not linie[koniec - 1].strip():
            koniec -= 1
        return "".join(linie[:start]) + blok + "".join(linie[koniec:])
    zn = next((i for i, l in enumerate(linie) if l.startswith(ZNACZNIK)), len(linie))
    przed = "".join(linie[:zn]).rstrip("\n") + "\n\n"
    po = "".join(linie[zn:])
    return przed + blok + ("\n" + po if po else "")


# ---------------------------------------------------------------- state

def wczytaj_stan(sciezka=None):
    sciezka = sciezka or STAN
    try:
        with open(sciezka, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"zgloszone": {}}


def zapisz_stan(stan, teraz, sciezka=None):
    sciezka = sciezka or STAN
    granica = (teraz - datetime.timedelta(days=PAMIEC_DNI)).date().isoformat()
    stan["zgloszone"] = {k: v for k, v in stan.get("zgloszone", {}).items() if v >= granica}
    os.makedirs(os.path.dirname(sciezka), exist_ok=True)
    tmp = sciezka + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(stan, f, ensure_ascii=False, indent=1)
    os.replace(tmp, sciezka)


# ---------------------------------------------------------------- texts for Linear and the PR (Polish)

def tydzien(teraz):
    r, t, _ = teraz.isocalendar()
    return f"{r}-W{t:02d}"


def opis_zadania(tyg, n_dop, n_reszta):
    return (f"Cotygodniowy przegląd dziennika przejęć głosu ([HOM-378](https://linear.app/pawel-linkshell-homelab/"
            f"issue/HOM-378)), tydzień {tyg}: {n_dop} zdań do słownika, {n_reszta} poleceń do decyzji.\n\n"
            "## Kryteria akceptacji\n\n"
            + ("* PR ze słownikiem przechodzi test hassil w CI, przegląd i scalenie (`automerge`).\n"
               "* Po scaleniu `app-deploy glos` (Speech-to-Phrase trenuje się od nowa); zmienione pliki "
               "`ha-zdania/` wgrane do HA przez `ssh pve-op ha-zdania` (HOM-617).\n" if n_dop else "")
            + ("* Lista poleceń spoza słownika (komentarz) przejrzana: nowe intencje jako osobne zadania.\n"
               if n_reszta else "")
            + "\n## Poza zakresem\n\n* Nowe intencje wymagające `intent_script`.\n")


def komentarz(dopisane, reszta, pr_url, n_pojedyncze):
    w = []
    if dopisane:
        w.append(f"Dopisane do słownika ({len(dopisane)}), PR: {pr_url}")
        for tekst, licz, wpis in dopisane:
            w.append(f"* „{tekst}” ×{licz} → `{wpis['przyklad']['intencja']}`"
                     + ("" if wpis.get("ha") else " (HA już zna, tylko Speech-to-Phrase)"))
        w.append("")
    if reszta:
        w.append(f"Powtórzone, ale bez wpisu ({len(reszta)}):")
        for tekst, licz, powod in reszta:
            w.append(f"* „{tekst}” ×{licz}: {powod}")
        w.append("")
    w.append(f"Pojedyncze polecenia w tygodniu (pominięte): {n_pojedyncze}.")
    return "\n".join(w) + "\n"


def opis_pr(issue, dopisane, ha_zmiana, n_reszta=0):
    """PR body in the check_forma shape (HOM-1542); A<n> follow the criteria of opis_zadania()."""
    w = ["Cotygodniowe uzupełnienie słownika głosowego z dziennika przejęć (HOM-378): polecenia, których Assist "
         "nie znał, powtórzone co najmniej 2 razy w tygodniu i pasujące do istniejącej intencji.", "",
         "## Zmiany",
         "- Kategoria `przejecia` w `.ai/modules/glos/kod/slownik/pl.yaml`, pliki z `generuj.py`."]
    for tekst, licz, wpis in dopisane:
        w.append(f"- „{tekst}” ×{licz} → `{wpis['przyklad']['intencja']}`")
    w += ["", "## Weryfikacja",
          "- A1: `python3 .ai/modules/glos/kod/test_slownik.py` zielony przed commitem; CI, przegląd i `automerge` na PR.",
          "- A2: N/A: `app-deploy glos` i pliki HA dopiero po scaleniu."]
    if n_reszta:
        w.append("- A3: N/A: lista poleceń spoza słownika jest w komentarzu zadania, do przejrzenia.")
    w += ["", "Wdrożenie: `ssh pve-op app-deploy glos`; Sprawdzenie: smoke stosu `glos`"
          + (", potem `ssh pve-op ha-zdania` (pliki `ha-zdania/` w HA, HOM-617)" if ha_zmiana else "")
          + "; Wycofanie: revert tego PR",
          "Klasa: B", "", f"Closes {issue}"]
    return "\n".join(w) + "\n"


def dopisz_readme(tekst, issue, tyg, n):
    """The dictionary files are no docs: without a changed .md run_checks fails deploy-docs (HOM-1548)."""
    poczatek = "Ostatnie uzupełnienie słownika z dziennika przejęć:"
    linia = (f"{poczatek} tydzień {tyg}, zdań: {n} "
             f"([{issue}](https://linear.app/pawel-linkshell-homelab/issue/{issue})).")
    nowy, ile = re.subn(rf"(?m)^{poczatek}.*$", lambda _: linia, tekst)
    return nowy if ile else f"{tekst.rstrip()}\n\n{linia}\n"


# ---------------------------------------------------------------- side effects (cron mode)

def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def pobierz_dziennik():
    """Log text via `ssh docker`; '' when the file does not exist yet. Raises on ssh failure."""
    plik = _potrzeba("takeover-log")
    cmd = f"czytaj {plik}" if SSH_HOST.endswith("-op") else f"test -f {plik} && cat {plik} || true"
    r = run(["ssh", SSH_HOST, cmd], timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"ssh {SSH_HOST}: kod {r.returncode}")
    return r.stdout


def _sprawdz(r, co, tresc=True):
    """Raise on failure; tresc=False keeps stderr out (it may quote command texts: the log has counts only)."""
    if r.returncode != 0:
        raise RuntimeError(f"{co}: kod {r.returncode}" + (f": {r.stderr.strip()[-300:]}" if tresc else ""))
    return r.stdout.strip()


def utworz_zadanie(tyg, n_dop, n_reszta):
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(opis_zadania(tyg, n_dop, n_reszta))
    try:
        out = _sprawdz(run([_kod("tasks"), "create",
                            "--title", f"Głos: słownik z dziennika przejęć, tydzień {tyg}", "-f", f.name,
                            "--label", "Obszar/smart-home", "--label", "Improvement", "--state", "Todo",
                            "--key", f"przejecia:{tyg}"]), "linear create")
    finally:
        os.unlink(f.name)
    m = re.search(r"HOM-\d+", out)
    if not m:
        raise RuntimeError("linear create: brak identyfikatora w odpowiedzi")
    return m.group(0)


def skomentuj(issue, tekst, klucz):
    """`linear comment --key` (HOM-523): a rerun of the same week does not repeat the comment."""
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(tekst)
    try:
        _sprawdz(run([_kod("tasks"), "comment", issue, "-f", f.name,
                      "--key", klucz]), "linear comment")
    finally:
        os.unlink(f.name)


def wiadomosc_commitu(issue, dopisane, tyg, pliki):
    """Commit message waiving every card that owns a changed file (HOM-1042: check_okf drift, not a fixed list)."""
    sys.path.insert(0, _kod("checks"))
    import check_okf
    karty = check_okf.load_cards(REPO)
    wlasciciele = sorted({c for p in pliki for c in check_okf.owners(p, karty, REPO)})
    return (f"feat(glos): dictionary entries from the takeover log, week {tyg} ({issue})\n\n"
            f"{len(dopisane)} repeated commands Claude took over, added to category przejecia by\n"
            ".ai/modules/glos/kod/przejecia.py (HOM-378); generated files from generuj.py.\n"
            + (f"\nOKF-unchanged: {', '.join(wlasciciele)}\n" if wlasciciele else ""))


def otworz_pr(issue, s_nowy, dopisane, tyg, n_reszta=0):
    """Branch in this worktree (from origin/main), dictionary + generated files, test, commit, push, PR."""
    galaz = f"{issue.lower()}-slownik-przejecia"
    _sprawdz(run(["git", "-C", REPO, "checkout", "-q", "-b", galaz]), "git checkout")
    with open(SLOWNIK, encoding="utf-8") as f:
        tekst = f.read()
    with open(SLOWNIK, "w", encoding="utf-8") as f:
        f.write(wstaw_blok(tekst, blok_kategorii(kategoria(s_nowy))))
    readme = os.path.join(HERE, "README.md")
    with open(readme, encoding="utf-8") as f:
        tekst = f.read()
    with open(readme, "w", encoding="utf-8") as f:
        f.write(dopisz_readme(tekst, issue, tyg, len(dopisane)))
    _sprawdz(run([sys.executable, os.path.join(HERE, "generuj.py")], cwd=REPO), "generuj.py", tresc=False)
    _sprawdz(run([sys.executable, os.path.join(HERE, "test_slownik.py")], cwd=REPO, timeout=900), "test_slownik.py",
             tresc=False)
    zmiany = _sprawdz(run(["git", "-C", REPO, "status", "--porcelain"]), "git status")
    ha_zmiana = "ha-zdania/" in zmiany
    tytul = f"Głos: słownik z dziennika przejęć, tydzień {tyg} ({issue})"
    opis = opis_pr(issue, dopisane, ha_zmiana, n_reszta)
    sys.path.insert(0, _kod("checks"))
    import public_text
    trafienia = public_text.findings(tytul + "\n" + opis)  # HOM-2029: public repo; before the commit and push
    if trafienia:
        raise RuntimeError(f"treść PR wstrzymana: {public_text.describe(trafienia)}")
    _sprawdz(run(["git", "-C", REPO, "add", ".ai/modules/glos/kod"]), "git add")
    pliki = _sprawdz(run(["git", "-C", REPO, "diff", "--cached", "--name-only"]), "git diff").splitlines()
    _sprawdz(run(["git", "-C", REPO, "commit", "-q", "-F", "-"], input=wiadomosc_commitu(issue, dopisane, tyg, pliki)),
             "git commit")
    _sprawdz(run(["git", "-C", REPO, "push", "-q", "-u", "origin", galaz], timeout=120), "git push")
    url = _sprawdz(run(["gh", "pr", "create", "--base", "main", "--head", galaz,
                        "--title", tytul, "--body", opis], cwd=REPO, timeout=120), "gh pr create")
    return url.splitlines()[-1], ha_zmiana


def przekaz(issue, pr_url, ha_zmiana):
    """Hand the PR to a Sonnet session; a refusal is recorded in Linear (the PR waits, pr-powiadomienia watches)."""
    prompt = (f"Weekly voice dictionary PR {pr_url} for {issue}, opened by .ai/modules/glos/kod/przejecia.py (HOM-378). "
              "Wait for CI (gh run list --branch), fix only what the dictionary test needs, one pr-review, "
              f"automerge (class B, stack glos), then python3 {_potrzeba('deploy-check')} glos and verify. "
              + ("ha-zdania/ changed: after the deploy run ssh pve-op ha-zdania (HOM-617) and check it printed ok. "
                 if ha_zmiana else "")
              + "Then close the issue, checkpoint and archive yourself.")
    hp = os.path.expanduser("~/.local/bin/handoff-par")
    cmd = [hp] if os.path.exists(hp) else [_kod("handoff", GLOWNE)]
    r = run(cmd + ["--model", "sonnet", "--issue", issue, "--domain", "review", prompt], timeout=300)
    if r.returncode != 0:
        skomentuj(issue, f"Przekazanie sesji odmówione (kod {r.returncode}). Następny krok: CI, `pr-review`, "
                         f"`automerge`, `{_potrzeba('deploy-check')} glos` dla {pr_url}.\n", f"przejecia:{issue}:przekazanie")
    return r.returncode


def tryb_cron():
    """Fresh detached worktree from origin/main, then the real run with test_slownik.py's venv."""
    _sprawdz(run(["git", "-C", GLOWNE, "fetch", "-q", "origin", "main"], timeout=120), "git fetch")
    teraz = datetime.datetime.now(datetime.timezone.utc)
    wt = os.path.join(GLOWNE, ".claude", "worktrees", "glos-przejecia-" + teraz.strftime("%Y%m%d-%H%M"))
    _sprawdz(run(["git", "-C", GLOWNE, "worktree", "add", "-q", "--detach", wt, "origin/main"]), "worktree add")
    try:
        skrypt = os.path.join(wt, ".ai", "modules", "glos", "kod", "przejecia.py")
        venv = os.environ.get("HOMELAB_GLOS_VENV") or os.path.expanduser("~/.cache/homelab-glos-venv")
        py = os.path.join(venv, "bin", "python")
        # test_slownik.py creates the venv when missing and proves main's dictionary is green first.
        _sprawdz(run([sys.executable, os.path.join(wt, ".ai", "modules", "glos", "kod", "test_slownik.py")], cwd=wt, timeout=900),
                 "test_slownik.py na origin/main")
        return subprocess.run([py, "-I", skrypt, "--uruchom"], cwd=wt).returncode
    finally:
        galaz = run(["git", "-C", wt, "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
        run(["git", "-C", GLOWNE, "worktree", "remove", "--force", wt])
        if galaz.endswith("-slownik-przejecia"):  # pushed already; the PR session makes its own worktree
            run(["git", "-C", GLOWNE, "branch", "-D", galaz])


def uruchom(dziennik_tekst, proba, teraz=None):
    teraz = teraz or datetime.datetime.now(datetime.timezone.utc)
    sys.path.insert(0, HERE)
    import generuj
    s = generuj.wczytaj()
    wpisy = wczytaj_dziennik(dziennik_tekst)
    grupy = grupuj(wpisy, teraz)
    stan = wczytaj_stan()
    dopisane, reszta, s_nowy = plan(grupy, s, stan.get("zgloszone", {}), Sprawdzarka())
    pojedyncze = sum(1 for g in grupy.values() if g["licz"] < PROG)
    log(f"{len(wpisy)} wpisów, {len(grupy)} poleceń w {OKNO_DNI} dniach: {len(dopisane)} do słownika, "
        f"{len(reszta)} do listy, {pojedyncze} pojedynczych")
    if proba:
        print(komentarz(dopisane, reszta, "(PR w trybie prawdziwym)", pojedyncze), end="")
        if dopisane:
            print(blok_kategorii(kategoria(s_nowy)), end="")
        return 0
    if not dopisane and not reszta:
        log("brak nowych pozycji: nic do zrobienia")
        return 0
    tyg = tydzien(teraz)
    issue = utworz_zadanie(tyg, len(dopisane), len(reszta))  # --key przejecia:<tyg> (HOM-548)
    pr_url, ha_zmiana = "", False
    if dopisane:
        try:
            pr_url, ha_zmiana = otworz_pr(issue, s_nowy, dopisane, tyg, len(reszta))
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            skomentuj(issue, f"PR nie powstał: {e}. Lista poniżej, wpisy do dopisania ręcznie.\n\n"
                      + komentarz(dopisane, reszta, "(brak)", pojedyncze), f"przejecia:{tyg}:bez-pr")
            raise
    skomentuj(issue, komentarz(dopisane, reszta, pr_url, pojedyncze), f"przejecia:{tyg}:lista")
    dzis = teraz.date().isoformat()
    stan.setdefault("zgloszone", {}).update({t: dzis for t, _, _ in dopisane + reszta})
    zapisz_stan(stan, teraz)
    log(f"{issue}: zadanie" + (", PR, przekazanie" if dopisane else ", komentarz"))
    if dopisane:
        kod = przekaz(issue, pr_url, ha_zmiana)
        log(f"przekazanie: kod {kod}")
    return 0


def _w_venv():
    """Re-run under test_slownik.py's venv when hassil is missing (create it with test_slownik.py)."""
    try:
        import hassil  # noqa: F401
        import yaml  # noqa: F401
        return
    except ImportError:
        pass
    venv = os.environ.get("HOMELAB_GLOS_VENV") or os.path.expanduser("~/.cache/homelab-glos-venv")
    py = os.path.join(venv, "bin", "python")
    if os.environ.get("GLOS_PRZEJECIA_REEXEC") or not os.path.exists(py):
        raise RuntimeError("brak hassil: uruchom najpierw python3 .ai/modules/glos/kod/test_slownik.py (tworzy venv)")
    os.environ["GLOS_PRZEJECIA_REEXEC"] = "1"
    os.execv(py, [py, "-I", os.path.abspath(__file__), *sys.argv[1:]])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--cron", action="store_true", help="weekly run: worktree from origin/main + --uruchom")
    g.add_argument("--uruchom", action="store_true", help="real run in the current checkout (called by --cron)")
    g.add_argument("--proba", action="store_true", help="dry run, prints the plan")
    ap.add_argument("--plik", help="log file instead of ssh docker (with --proba)")
    a = ap.parse_args(argv)
    try:
        if a.cron:
            return tryb_cron()
        _w_venv()
        if a.plik:
            with open(a.plik, encoding="utf-8") as f:
                tekst = f.read()
        else:
            tekst = pobierz_dziennik()
        return uruchom(tekst, proba=a.proba)
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        log(f"błąd: {e}")
        return 1


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path.insert(0, os.path.dirname(_kod("session")))
        import zdalnie
        zdalnie.tylko_ct103("przejecia.py")
    sys.exit(main())
