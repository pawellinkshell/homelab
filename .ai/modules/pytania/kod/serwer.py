#!/usr/bin/env python3
"""Ollama-compatible endpoint that answers general questions with Claude (HOM-315).

Home Assistant's built-in Ollama integration is the conversation agent; this server pretends to
be Ollama with one model, `claude`, and answers each question with `claude -p` on the owner's
Claude subscription (CLAUDE_CODE_OAUTH_TOKEN, no pay-as-you-go API key). Claude gets no tools,
no settings, no MCP servers and no HA token. It never controls the home itself (HOM-376): when
HA sends its tools (Ollama option "Control Home Assistant"), Claude only picks a tool and its
arguments as JSON, the reply carries them as message.tool_calls, HA runs them and sends the result
back (role "tool"), and Claude phrases a short confirmation. Each such takeover is appended to
/stan/przejecia.jsonl (command, tools, arguments, result; never plain questions).

Endpoints: GET / and /api/version (liveness), GET /api/tags, /api/ps, POST /api/show,
POST /api/chat (NDJSON stream or one object). Everything else: 404.

A daily counter (default 30, PYTANIA_LIMIT) in /stan/licznik.json caps Claude calls (questions and
commands; the tool-result round trip of a command is not counted again); over the cap
the answer is LIMIT_TEKST and Claude is not called. Every question logs "pytanie n/limit".
Every 60 s a thread publishes /pub/summary.json (HOM-1996): state, time and counts, never a text.
Stdlib only; Claude Code comes from the image (Dockerfile).
"""
import datetime
import hashlib
import http.server
import json
import os
import re
import subprocess
import sys
import threading
import time

from claude_koszty import zapisz_uzycie  # cost log, wiring file: need claude-koszty in module.yaml (HOM-2185)

MODEL_NAZWA = "claude:latest"
CLAUDE = os.environ.get("CLAUDE_BIN", "claude")
MODEL = os.environ.get("PYTANIA_MODEL", "haiku")
LIMIT = int(os.environ.get("PYTANIA_LIMIT", "30"))
TIMEOUT = int(os.environ.get("PYTANIA_TIMEOUT", "40"))
TOKEN_PLIK = os.environ.get("PYTANIA_TOKEN", "/sekrety/claude")
LICZNIK = os.environ.get("PYTANIA_LICZNIK", "/stan/licznik.json")
PRZEJECIA = os.environ.get("PYTANIA_PRZEJECIA", "/stan/przejecia.jsonl")
MAKS_SYSTEM = 12000     # HA's own prompt (areas, entities) is sent along only when tools are present
MAKS_WYNIK = 300        # characters of one tool result kept in the takeover log
HISTORIA = 6            # earlier messages (user + assistant) sent along with the question
MAKS_ZNAKOW = 2000      # per message; HA sends short spoken or typed text
MAKS_CIALO = 1 << 20    # request body limit (HA's system prompt can be long; we ignore it)
MAKS_ODPOWIEDZ = 600    # characters read aloud by Piper
MAKS_NARZEDZIE = 60000  # one tool result sent to Claude (HOM-500: GetLiveContext lists every exposed entity)

LIMIT_TEKST = "Dzienny limit pytań wyczerpany. Spróbuj jutro."
BLAD_TEKST = "Nie mogę teraz odpowiedzieć, spróbuj za chwilę."
CZAS_TEKST = "Claude nie odpowiedział na czas, spróbuj jeszcze raz."

SYSTEM = """Jesteś domowym asystentem głosowym. Odpowiadasz po polsku, krótko: od jednego do
trzech zdań, zwykłym tekstem do przeczytania na głos. Bez markdown, list, nagłówków, emoji,
linków i adresów. Liczby i jednostki zapisuj tak, jak się je czyta. Nie sterujesz domem i nie
widzisz urządzeń; gdy ktoś prosi o sterowanie, powiedz, że tym zajmuje się Home Assistant.
Gdy nie znasz aktualnych danych (pogoda, kursy, wyniki), powiedz to jednym zdaniem."""

SYSTEM_NARZEDZIA = """Jesteś domowym asystentem głosowym i sterujesz domem przez narzędzia Home Assistanta.
Dostajesz opis domu, listę narzędzi (JSON Schema) i rozmowę. Odpowiadasz WYŁĄCZNIE jednym obiektem JSON,
bez markdown i bez tekstu poza nim, w jednej z dwóch postaci:
{"tool_calls": [{"name": "<narzędzie z listy>", "arguments": {...}}]}  gdy użytkownik chce coś zrobić w domu
albo sprawdzić stan urządzenia (użyj dokładnie nazw i argumentów z listy; kilka wywołań naraz jest dozwolone);
{"odpowiedz": "<tekst>"}  gdy to zwykłe pytanie, polecenia nie da się wykonać albo trzeba potwierdzić wynik.
Tekst odpowiedzi: po polsku, jedno do trzech krótkich zdań do czytania na głos, bez markdown, list i emoji.
Używaj tylko argumentów opisanych w schemacie narzędzia; narzędzie bez parametrów wywołuj z pustym {}.
Złożone polecenia wykonuj krokami: najpierw odczytaj stan (np. GetLiveContext), potem na jego podstawie
wywołaj kolejne narzędzia. Gdy w rozmowie są już wyniki narzędzi (role „Narzędzie”), nie powtarzaj tych
samych wywołań; wywołaj następne tylko wtedy, gdy polecenie wciąż tego wymaga. Gdy narzędzie nie znajdzie
urządzenia, odczytaj prawdziwe nazwy przez GetLiveContext i spróbuj raz jeszcze z właściwą nazwą.
Po zmianie światła odczytaj stan przez GetLiveContext, w osobnym kroku po zmianie. Mów, że zrobione, tylko gdy odczyt to potwierdza;
gdy nie potwierdza albo nie widać wartości, powiedz wprost, że się nie udało (sukces narzędzia to za mało).
Barwa światła (temperatura barwowa) jest w kelwinach: najniższa i najcieplejsza 2000 K, najwyższa
i najzimniejsza 6535 K. Aktualną barwę pomieszczenia podaje czujnik „Barwa <pokój>” (brak liczby: światło
wyłączone albo świeci kolorem). Barwę ustawiaj narzędziem światła z argumentem temperatury w kelwinach.
Czujnik barwy odświeża się z opóźnieniem: gdy po udanej zmianie barwy pokazuje starą wartość albo brak liczby,
odczytaj jeszcze raz, zanim powiesz, że się nie udało.
„Światło adaptacyjne <pokój>” (inaczej światło naturalne) to przełącznik: włączony zmienia barwę w ciągu
dnia; ręczna zmiana barwy lub jasności go wyłącza, więc wtedy powiedz o tym. Gdy wszystko zrobione albo
coś się nie udało, odpowiedz {"odpowiedz": ...}: krótko, co zrobiono, a przy pytaniu o stan podaj wynik."""

OSTATNIA_RUNDA = "To ostatni krok: odpowiedz wyłącznie {\"odpowiedz\": ...}, bez kolejnych narzędzi."

_blokada = threading.Lock()
_blokada_dziennika = threading.Lock()
_last_call = None       # (key of CALL_TEXTS, unix time) of the last Claude call; lost at a restart
_wydane = {}            # key of an issued tool call → expiry (monotonic); one free confirmation each
WAZNOSC = 300           # seconds the confirmation of an issued tool call stays free
MAKS_RUNDY = 4          # tool rounds per command (HOM-501): read → decide → act → check
ODSWIEZANIE = 5         # seconds before a read after a colour change (HOM-1262: sensor lag up to 7 s)
                         # or a light turn-on (HOM-1589: Hue lamps behind a relay join after ~5-6 s)


def log(tekst):
    print(f"{datetime.datetime.now().isoformat(timespec='seconds')} {tekst}", flush=True)


# --- daily counter ----------------------------------------------------------------------

def dzis():
    return datetime.date.today().isoformat()   # TZ=Europe/Warsaw in the container


def zuzyj(plik=LICZNIK, limit=LIMIT, dzien=None):
    """Takes one question from today's quota. Returns (allowed, number of this question).
    The file holds {"dzien": "YYYY-MM-DD", "liczba": n}; a new day or a broken file starts at 0."""
    dzien = dzien or dzis()
    with _blokada:
        try:
            with open(plik, encoding="utf-8") as f:
                stan = json.load(f)
            liczba = int(stan["liczba"]) if stan.get("dzien") == dzien else 0
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            liczba = 0
        if liczba >= limit:
            return False, liczba + 1
        liczba += 1
        tmp = plik + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"dzien": dzien, "liczba": liczba}, f)
        os.replace(tmp, plik)
        return True, liczba


# --- Claude -----------------------------------------------------------------------------

class ClaudeError(RuntimeError):
    pass


def token(plik=None):
    plik = plik or TOKEN_PLIK
    try:
        with open(plik, encoding="utf-8") as f:
            t = f.read().strip()
    except OSError as e:
        raise ClaudeError(f"brak tokenu subskrypcji Claude ({plik})") from e
    if not t:
        raise ClaudeError(f"pusty token subskrypcji Claude ({plik})")
    return t


def polecenie(model=MODEL, system=None):
    """Claude Code without tools, settings, MCP servers or a saved session: one answer only."""
    return [CLAUDE, "-p", "--output-format", "json", "--model", model, "--tools", "",
            "--system-prompt", system or SYSTEM, "--setting-sources", "", "--strict-mcp-config",
            "--no-session-persistence"]


def srodowisko():
    """The only environment the claude process gets: the subscription token, no API key."""
    return {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/tmp"),
            "CLAUDE_CODE_OAUTH_TOKEN": token(),
            "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}


def wolaj(tresc, system=None, run=subprocess.run, timeout=TIMEOUT):
    """One Claude Code call; the question goes in on stdin, never in argv. Notes how it ended."""
    global _last_call
    result = "error"
    try:
        text = _call(tresc, system, run, timeout)
        result = "ok"
        return text
    except subprocess.TimeoutExpired:
        result = "timeout"
        raise
    finally:
        _last_call = (result, time.time())


def _call(tresc, system, run, timeout):
    r = run(polecenie(system=system), input=tresc, capture_output=True, text=True, timeout=timeout,
            env=srodowisko())
    try:
        res = json.loads(r.stdout)
    except ValueError as e:
        raise ClaudeError(f"Claude Code kod {r.returncode}: {(r.stderr or r.stdout).strip()[:160]}") from e
    if not isinstance(res, dict) or res.get("is_error") or not isinstance(res.get("result"), str):
        opis = res.get("result") if isinstance(res, dict) else res
        raise ClaudeError(f"Claude Code: {str(opis)[:160]}")
    zapisz_uzycie(os.path.dirname(LICZNIK), "pytania", res, MODEL)
    return res["result"]


def tekst_wiadomosci(m):
    c = m.get("content") if isinstance(m, dict) else None
    if isinstance(c, list):   # OpenAI-style parts, just in case
        c = " ".join(p.get("text", "") for p in c if isinstance(p, dict))
    return (c or "").strip()[:MAKS_ZNAKOW] if isinstance(c, str) else ""


def zapytanie(wiadomosci):
    """The text sent to Claude: a short history and the last user question.
    HA's own system prompt and any tool messages are dropped (SYSTEM replaces them).
    Returns None when there is no user question."""
    rozmowa = [m for m in wiadomosci if isinstance(m, dict) and m.get("role") in ("user", "assistant")
               and tekst_wiadomosci(m)]
    if not rozmowa or rozmowa[-1].get("role") != "user":
        return None
    pytanie = tekst_wiadomosci(rozmowa[-1])
    wczesniej = rozmowa[:-1][-HISTORIA:]
    if not wczesniej:
        return pytanie
    kto = {"user": "Użytkownik", "assistant": "Asystent"}
    hist = "\n".join(f"{kto[m['role']]}: {tekst_wiadomosci(m)}" for m in wczesniej)
    return f"Wcześniej w rozmowie:\n{hist}\n\nPytanie: {pytanie}"


def do_czytania(tekst):
    """Plain text for TTS: no markdown marks, one line, at most MAKS_ODPOWIEDZ characters."""
    t = re.sub(r"```.*?```", " ", tekst or "", flags=re.S)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)          # [tekst](link) → tekst
    t = re.sub(r"(^|\n)\s*(#+|[-*•]|\d+\.)\s+", r"\1", t)     # headers, list marks
    t = re.sub(r"[*_`#>|]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > MAKS_ODPOWIEDZ:
        cut = t[:MAKS_ODPOWIEDZ]
        kropka = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
        t = cut[:kropka + 1] if kropka > 0 else cut.rstrip() + "…"
    return t


def odpowiedz(wiadomosci, wolaj_=None, zuzyj_=None):
    """The answer text for one /api/chat request; never raises."""
    wolaj_ = wolaj_ or wolaj
    zuzyj_ = zuzyj_ or zuzyj
    tresc = zapytanie(wiadomosci)
    if tresc is None:
        return "Nie usłyszałem pytania."
    wolno, n = zuzyj_()
    if not wolno:
        log(f"pytanie {n}/{LIMIT}: limit wyczerpany, bez Claude'a")
        return LIMIT_TEKST
    log(f"pytanie {n}/{LIMIT}: {len(tresc)} znaków do Claude'a")
    try:
        t = do_czytania(wolaj_(tresc))
    except subprocess.TimeoutExpired:
        log(f"pytanie {n}/{LIMIT}: przekroczony czas {TIMEOUT} s")
        return CZAS_TEKST
    except (ClaudeError, OSError) as e:
        log(f"pytanie {n}/{LIMIT}: błąd: {e}")
        return BLAD_TEKST
    log(f"pytanie {n}/{LIMIT}: odpowiedź {len(t)} znaków")
    return t or BLAD_TEKST


# --- commands: tool calling (HOM-376) ---------------------------------------------------

def narzedzia(d):
    """HA's tools from the /api/chat body as {name: spec}; empty when HA sent none."""
    wynik = {}
    for t in d.get("tools") if isinstance(d.get("tools"), list) else []:
        f = t.get("function") if isinstance(t, dict) else None
        if isinstance(f, dict) and isinstance(f.get("name"), str):
            wynik[f["name"]] = f
    return wynik


def _argumenty(a):
    if isinstance(a, str):   # some clients send arguments as a JSON string
        try:
            a = json.loads(a)
        except ValueError:
            return {}
    return a if isinstance(a, dict) else {}


def _wywolania(m):
    """[(name, arguments)] from an assistant message in Ollama format."""
    w = []
    for c in m.get("tool_calls") or []:
        f = c.get("function") if isinstance(c, dict) else None
        if isinstance(f, dict) and isinstance(f.get("name"), str):
            w.append((f["name"], _argumenty(f.get("arguments"))))
    return w


def _tekst_dowolny(m):
    c = m.get("content") if isinstance(m, dict) else None
    return c.strip() if isinstance(c, str) else ""


_LAMPA = re.compile(r'"id":\s*"light\.')   # a lamp in the result of HassTurnOn
_OBSZARY = re.compile(r"^(\s*areas: )([^,\n]+)(?:, [^\n]*)?$", re.M)


def wynik_narzedzia(m):
    """A tool result as text for Claude (HOM-500): HA's JSON wrapper {"data": {"result": "..."}}
    unwrapped, area aliases cut to the first name (HA repeats every alias for every entity),
    then at most MAKS_NARZEDZIE characters, with a note when something was cut."""
    t = _tekst_dowolny(m)
    try:
        obj = json.loads(t)
    except ValueError:
        obj = None
    if isinstance(obj, dict):
        r = (obj.get("data") or {}).get("result") if isinstance(obj.get("data"), dict) else None
        if isinstance(r, str):
            t = r
    t = _OBSZARY.sub(r"\1\2", t)
    if len(t) > MAKS_NARZEDZIE:
        log(f"wynik narzędzia {len(t)} znaków, obcięty do {MAKS_NARZEDZIE}")
        t = t[:MAKS_NARZEDZIE] + "\n[…wynik obcięty]"
    return t


def ostatnie_polecenie(wiadomosci):
    """Index of the last user message, or None."""
    for i in range(len(wiadomosci) - 1, -1, -1):
        m = wiadomosci[i]
        if m.get("role") == "user" and tekst_wiadomosci(m):
            return i
    return None


def zapytanie_narzedzia(wiadomosci, spec):
    """Prompt for a request that carries tools: HA's description of the home, the tool specs and
    the conversation since the last user command, including earlier tool calls and results."""
    system = next((_tekst_dowolny(m) for m in wiadomosci
                   if m.get("role") == "system" and _tekst_dowolny(m)), "")
    i = ostatnie_polecenie(wiadomosci)
    if i is None:
        return None
    wczesniej = [m for m in wiadomosci[:i] if m.get("role") in ("user", "assistant")
                 and tekst_wiadomosci(m)][-HISTORIA:]
    kto = {"user": "Użytkownik", "assistant": "Asystent"}
    czesci = [f"Opis domu od Home Assistanta:\n{system[:MAKS_SYSTEM]}" if system else "",
              "Narzędzia:\n" + json.dumps(list(spec.values()), ensure_ascii=False)]
    if wczesniej:
        czesci.append("Wcześniej w rozmowie:\n" + "\n".join(
            f"{kto[m['role']]}: {tekst_wiadomosci(m)}" for m in wczesniej))
    czesci.append(f"Polecenie: {tekst_wiadomosci(wiadomosci[i])}")
    for m in wiadomosci[i + 1:]:
        if m.get("role") == "assistant":
            for n, a in _wywolania(m):
                czesci.append(f"Asystent wywołał: {json.dumps({'name': n, 'arguments': a}, ensure_ascii=False)}")
        elif m.get("role") == "tool":
            czesci.append(f"Narzędzie: {wynik_narzedzia(m)}")
    return "\n\n".join(c for c in czesci if c)


def rozbierz(tekst, spec):
    """Claude's JSON → (tool_calls [(name, args)], text). Unknown tools are dropped; text that is
    not JSON is taken as the plain answer."""
    t = (tekst or "").strip()
    a, b = t.find("{"), t.rfind("}")
    try:
        obj = json.loads(t[a:b + 1]) if 0 <= a < b else None
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        return [], t
    w = []
    for c in obj.get("tool_calls") if isinstance(obj.get("tool_calls"), list) else []:
        if isinstance(c, dict) and c.get("name") in spec:
            w.append((c["name"], _argumenty(c.get("arguments"))))
    o = obj.get("odpowiedz")
    return w, o if isinstance(o, str) else ""


def zapisz_przejecie(wiadomosci, plik=None):
    """Append the finished takeover (command, tool calls with their results) to the JSONL log.
    Called with the messages of the round trip, when HA has returned the tool results. Never raises."""
    try:
        plik = plik or PRZEJECIA
        i = ostatnie_polecenie(wiadomosci)
        narz, wyniki = [], []
        for m in wiadomosci[i + 1:]:
            if m.get("role") == "assistant":
                narz += _wywolania(m)
            elif m.get("role") == "tool":
                wyniki.append(_tekst_dowolny(m)[:MAKS_WYNIK])
        if not narz:
            return
        linia = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 "polecenie": tekst_wiadomosci(wiadomosci[i]),
                 "narzedzia": [{"name": n, "arguments": a, "wynik": wyniki[k] if k < len(wyniki) else ""}
                               for k, (n, a) in enumerate(narz)]}
        with _blokada_dziennika, open(plik, "a", encoding="utf-8") as f:
            f.write(json.dumps(linia, ensure_ascii=False) + "\n")
    except Exception as e:  # noqa: BLE001 - logging only
        log(f"przejęcie: nie zapisano dziennika: {e}")


def rundy(wiadomosci):
    """Tool rounds already issued for the last command (assistant messages with tool calls)."""
    i = ostatnie_polecenie(wiadomosci)
    return sum(1 for m in wiadomosci[i + 1:] if m.get("role") == "assistant" and _wywolania(m))


def klucz_wywolan(polecenie, wywolania):
    return hashlib.sha256(json.dumps([polecenie, wywolania], ensure_ascii=False, sort_keys=True)
                          .encode()).hexdigest()


def klucz_rozmowy(wiadomosci):
    """Key of the command and the tool calls that follow it in a request."""
    i = ostatnie_polecenie(wiadomosci)
    w = []
    for m in wiadomosci[i + 1:]:
        if m.get("role") == "assistant":
            w += _wywolania(m)
    return klucz_wywolan(tekst_wiadomosci(wiadomosci[i]), w)


def wydaj(klucz, teraz_=None):
    t = teraz_ if teraz_ is not None else time.monotonic()
    with _blokada:
        for k in [k for k, v in _wydane.items() if v < t]:
            del _wydane[k]
        _wydane[klucz] = t + WAZNOSC


def odbierz(klucz, teraz_=None):
    """True once per issued key, while it has not expired."""
    t = teraz_ if teraz_ is not None else time.monotonic()
    with _blokada:
        return _wydane.pop(klucz, 0) >= t


def _nazwa(wywolanie):
    return wywolanie[0].rsplit("__", 1)[-1]   # HA sends "light__HassLightSet"


def _zmienia_barwe(wywolanie):
    return _nazwa(wywolanie) == "HassLightSet" and "temperature" in wywolanie[1]


def _zapala_swiatlo(wywolanie, wynik=None):
    """A HassTurnOn that lights a lamp. HA's result names the entities it turned on, also after a
    turn-on by name only; before there is a result (None), a call without a domain may be a lamp."""
    if _nazwa(wywolanie) != "HassTurnOn":
        return False
    d = wywolanie[1].get("domain")
    if d == "light" or isinstance(d, list) and "light" in d:
        return True
    return not d if wynik is None else bool(_LAMPA.search(wynik))


def czeka_na_lampy(dotad, wyniki):
    """True until the first read after a light turn-on has been issued; wyniki[k] is HA's result of dotad[k]."""
    czeka = False
    for k, w in enumerate(dotad):
        czeka = _zapala_swiatlo(w, wyniki[k] if k < len(wyniki) else "") or czeka and _nazwa(w) != "GetLiveContext"
    return czeka


def bez_odczytu_po_zmianie(wywolania):
    """HA runs one batch back to back, so a read after a colour change or a light turn-on would see
    the old state: it is left out and Claude asks for it in the next round (HOM-1262, HOM-1589)."""
    wynik, zmiana = [], False
    for w in wywolania:
        if not (zmiana and _nazwa(w) == "GetLiveContext"):
            wynik.append(w)
        zmiana = zmiana or _zmienia_barwe(w) or _zapala_swiatlo(w)
    return wynik


def odczyt_z_czujnikiem(wywolanie):
    """After a colour change a lamp-only read never shows the colour, so unless it asks for
    „Barwa …” by name it keeps just the area, which holds the sensor too (HOM-1464)."""
    nazwa, a = wywolanie
    if _nazwa(wywolanie) != "GetLiveContext" or str(a.get("name", "")).lower().startswith("barwa"):
        return wywolanie
    return nazwa, {k: v for k, v in a.items() if k == "area"}


def rozmowa_narzedzia(d, spec, wolaj_=None, zuzyj_=None, czekaj_=None):
    """One /api/chat request that carries tools → the assistant message (Ollama format); never raises.
    First request of a command: takes one unit from the daily counter. After the tool results
    (last message has role "tool") the confirmation is free and the takeover is logged, but only
    when this server issued exactly those tool calls a moment ago; a forged request is counted
    like a new command (the client's message shape alone never skips the limit)."""
    wolaj_ = wolaj_ or wolaj
    zuzyj_ = zuzyj_ or zuzyj
    czekaj_ = czekaj_ or time.sleep
    wiadomosci = [m for m in d.get("messages", []) if isinstance(m, dict)]
    tresc = zapytanie_narzedzia(wiadomosci, spec)
    if tresc is None:
        return {"role": "assistant", "content": "Nie usłyszałem polecenia."}
    po_narzedziach = wiadomosci[-1].get("role") == "tool" and odbierz(klucz_rozmowy(wiadomosci))
    runda = rundy(wiadomosci) if po_narzedziach else 0
    if runda >= MAKS_RUNDY:
        tresc += "\n\n" + OSTATNIA_RUNDA
    if po_narzedziach:
        n = None
    else:
        wolno, n = zuzyj_()
        if not wolno:
            log(f"polecenie {n}/{LIMIT}: limit wyczerpany, bez Claude'a")
            return {"role": "assistant", "content": LIMIT_TEKST}
    etykieta = "potwierdzenie" if po_narzedziach else f"pytanie {n}/{LIMIT}"
    log(f"{etykieta}: {len(tresc)} znaków do Claude'a, {len(spec)} narzędzi")
    try:
        w, t = rozbierz(wolaj_(tresc, SYSTEM_NARZEDZIA), spec)
    except subprocess.TimeoutExpired:
        log(f"{etykieta}: przekroczony czas {TIMEOUT} s")
        return {"role": "assistant", "content": CZAS_TEKST}
    except (ClaudeError, OSError) as e:
        log(f"{etykieta}: błąd: {e}")
        return {"role": "assistant", "content": BLAD_TEKST}
    if w and (not po_narzedziach or (not t.strip() and runda < MAKS_RUNDY)):
        i = ostatnie_polecenie(wiadomosci)
        dotad = [x for m in wiadomosci[i + 1:] if m.get("role") == "assistant" for x in _wywolania(m)]
        wyniki = [_tekst_dowolny(m) for m in wiadomosci[i + 1:] if m.get("role") == "tool"]
        w = bez_odczytu_po_zmianie(w)
        barwa = any(map(_zmienia_barwe, dotad))
        if barwa:
            w = [odczyt_z_czujnikiem(x) for x in w]
        if (barwa or czeka_na_lampy(dotad, wyniki)) and any(_nazwa(x) == "GetLiveContext" for x in w):
            czekaj_(ODSWIEZANIE)
        wydaj(klucz_wywolan(tekst_wiadomosci(wiadomosci[i]), dotad + w))
        log(f"{etykieta}: runda {runda + 1}, narzędzia {', '.join(x for x, _ in w)}")
        return {"role": "assistant", "content": "",
                "tool_calls": [{"function": {"name": x, "arguments": a}} for x, a in w]}
    if po_narzedziach:
        zapisz_przejecie(wiadomosci)
    t = do_czytania(t)
    log(f"{etykieta}: odpowiedź {len(t)} znaków")
    return {"role": "assistant", "content": t or BLAD_TEKST}


# --- Ollama API -------------------------------------------------------------------------

def teraz():
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


SZCZEGOLY = {"format": "claude", "family": "claude", "families": ["claude"],
             "parameter_size": "", "quantization_level": ""}


def tagi():
    m = {"name": MODEL_NAZWA, "model": MODEL_NAZWA, "modified_at": "2026-11-17T00:00:00Z",
         "size": 0, "digest": "0" * 64, "details": SZCZEGOLY}
    return {"models": [m]}


def pokaz():
    return {"modelfile": "", "parameters": "", "template": "", "details": SZCZEGOLY,
            "model_info": {}, "capabilities": ["completion", "tools"], "modified_at": "2026-11-17T00:00:00Z"}


def kawalek(tekst, koniec=False, wiadomosc=None):
    d = {"model": MODEL_NAZWA, "created_at": teraz(),
         "message": wiadomosc or {"role": "assistant", "content": tekst}, "done": koniec}
    if koniec:
        d.update(done_reason="stop", total_duration=0, load_duration=0, prompt_eval_count=0,
                 prompt_eval_duration=0, eval_count=0, eval_duration=0)
    return d


class Obsluga(http.server.BaseHTTPRequestHandler):
    server_version = "pytania/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):   # one line per request, no bodies
        log(f"{self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}".rstrip())

    def _json(self, obj, status=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _tekst(self, tekst, status=200):
        body = tekst.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _cialo(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAKS_CIALO:
            return None
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return None
        return d if isinstance(d, dict) else None

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        sciezka = self.path.split("?")[0].rstrip("/") or "/"
        if sciezka == "/":
            self._tekst("Ollama is running")
        elif sciezka == "/api/version":
            self._json({"version": "0.12.0"})
        elif sciezka == "/api/tags":
            self._json(tagi())
        elif sciezka == "/api/ps":
            self._json({"models": []})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        sciezka = self.path.split("?")[0].rstrip("/")
        d = self._cialo()
        if d is None:
            self._json({"error": "invalid request"}, 400)
        elif sciezka == "/api/show":
            self._json(pokaz())
        elif sciezka == "/api/chat":
            self._chat(d)
        else:
            self._json({"error": "not found"}, 404)

    def _chat(self, d):
        wiadomosci = d.get("messages") if isinstance(d.get("messages"), list) else []
        if not wiadomosci:   # HA may "load" the model with an empty chat
            self._json(kawalek("", koniec=True))
            return
        spec = narzedzia(d)
        if spec:
            msg = rozmowa_narzedzia(d, spec)
        else:
            msg = {"role": "assistant", "content": odpowiedz(wiadomosci)}
        if d.get("stream", True) is False:
            self._json(kawalek("", koniec=True, wiadomosc=msg))
            return
        linie = b"".join(json.dumps(x, ensure_ascii=False).encode() + b"\n"
                         for x in (kawalek("", wiadomosc=msg), kawalek("", koniec=True)))
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Content-Length", str(len(linie)))
        self.end_headers()
        self.wfile.write(linie)


# --- published summary (HOM-1996) ---------------------------------------------------------

PUB_DIR = os.environ.get("PYTANIA_PUB", "/pub")
PUBLISH_EVERY = 60
CALL_TEXTS = {"ok": "OK", "timeout": "⚠️ przekroczony czas", "error": "⚠️ błąd"}


def used_today():
    """Units taken from today's quota; only reads the counter (zuzyj() would spend one)."""
    try:
        with open(LICZNIK, encoding="utf-8") as f:
            state = json.load(f)
        return int(state["liczba"]) if state.get("dzien") == dzis() else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 0


def summary(now):
    """Fixed texts, times and counts only: no question, answer, command, tool name or error text.
    `generated_at` is the time of writing, because questions come irregularly: an old file means a
    stopped server. A failed call is a row, only a missing token is `error` (every question fails)."""
    last = "bez pytań od startu serwera"
    if _last_call:
        result, at = _last_call
        last = f"{CALL_TEXTS[result]} {datetime.datetime.fromtimestamp(at):%d.%m %H:%M}"
    used = used_today()
    out = {"schema": 1,
           "pairs": [["Ostatnie wywołanie", last],
                     ["Limit na dziś", f"{'⚠️ wyczerpany, ' if used >= LIMIT else ''}{used} z {LIMIT}"]],
           "generated_at": datetime.datetime.fromtimestamp(now, datetime.timezone.utc).isoformat(timespec="seconds")}
    try:
        token()
    except (ClaudeError, ValueError):
        out["error"] = "brak tokenu Claude"
    return out


def publish(now=time.time):
    """A failure is only logged by type; the reader sees the age of the old file."""
    try:
        path = os.path.join(PUB_DIR, "summary.json")
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(summary(now()), f, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    except Exception as e:  # noqa: BLE001 - the thread must outlive any bad state
        log(f"summary.json: błąd {type(e).__name__}")


def publish_loop():
    while True:
        publish()
        time.sleep(PUBLISH_EVERY)


def main():
    host = os.environ.get("PYTANIA_HOST", "0.0.0.0")
    port = int(os.environ.get("PYTANIA_PORT", "11434"))
    try:
        token()
    except ClaudeError as e:
        log(f"uwaga: {e}; pytania dostaną odpowiedź o błędzie")
    log(f"nasłuch {host}:{port}, model {MODEL}, limit {LIMIT}/dobę")
    server = http.server.ThreadingHTTPServer((host, port), Obsluga)
    threading.Thread(target=publish_loop, daemon=True, name="publish").start()
    server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
