#!/usr/bin/env python3
"""Ollama-compatible endpoint that answers general questions with Claude (HOM-315).

Home Assistant's built-in Ollama integration is the conversation agent; this server pretends to
be Ollama with one model, `claude`, and answers each question with `claude -p` on the owner's
Claude subscription (CLAUDE_CODE_OAUTH_TOKEN, no pay-as-you-go API key). Claude gets no tools,
no settings, no MCP servers and no HA token: it only answers, it never controls the home.

Endpoints: GET / and /api/version (liveness), GET /api/tags, /api/ps, POST /api/show,
POST /api/chat (NDJSON stream or one object). Everything else: 404.

A daily counter (default 30, PYTANIA_LIMIT) in /stan/licznik.json caps Claude calls; over the cap
the answer is LIMIT_TEKST and Claude is not called. Every question logs "pytanie n/limit".
Stdlib only; Claude Code comes from the image (Dockerfile).
"""
import datetime
import http.server
import json
import os
import re
import subprocess
import sys
import threading

MODEL_NAZWA = "claude:latest"
CLAUDE = os.environ.get("CLAUDE_BIN", "claude")
MODEL = os.environ.get("PYTANIA_MODEL", "haiku")
LIMIT = int(os.environ.get("PYTANIA_LIMIT", "30"))
TIMEOUT = int(os.environ.get("PYTANIA_TIMEOUT", "40"))
TOKEN_PLIK = os.environ.get("PYTANIA_TOKEN", "/sekrety/claude")
LICZNIK = os.environ.get("PYTANIA_LICZNIK", "/stan/licznik.json")
HISTORIA = 6            # earlier messages (user + assistant) sent along with the question
MAKS_ZNAKOW = 2000      # per message; HA sends short spoken or typed text
MAKS_CIALO = 1 << 20    # request body limit (HA's system prompt can be long; we ignore it)
MAKS_ODPOWIEDZ = 600    # characters read aloud by Piper

LIMIT_TEKST = "Dzienny limit pytań wyczerpany. Spróbuj jutro."
BLAD_TEKST = "Nie mogę teraz odpowiedzieć, spróbuj za chwilę."
CZAS_TEKST = "Claude nie odpowiedział na czas, spróbuj jeszcze raz."

SYSTEM = """Jesteś domowym asystentem głosowym. Odpowiadasz po polsku, krótko: od jednego do
trzech zdań, zwykłym tekstem do przeczytania na głos. Bez markdown, list, nagłówków, emoji,
linków i adresów. Liczby i jednostki zapisuj tak, jak się je czyta. Nie sterujesz domem i nie
widzisz urządzeń; gdy ktoś prosi o sterowanie, powiedz, że tym zajmuje się Home Assistant.
Gdy nie znasz aktualnych danych (pogoda, kursy, wyniki), powiedz to jednym zdaniem."""

_blokada = threading.Lock()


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


def polecenie(model=MODEL):
    """Claude Code without tools, settings, MCP servers or a saved session: one answer only."""
    return [CLAUDE, "-p", "--output-format", "json", "--model", model, "--tools", "",
            "--system-prompt", SYSTEM, "--setting-sources", "", "--strict-mcp-config",
            "--no-session-persistence"]


def srodowisko():
    """The only environment the claude process gets: the subscription token, no API key."""
    return {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
            "HOME": os.environ.get("HOME", "/tmp"),
            "CLAUDE_CODE_OAUTH_TOKEN": token(),
            "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"}


def zapisz_uzycie(katalog, usluga, res, model=None):
    """HOM-348: append one JSONL line (ts, service, model, tokens, total_cost_usd) of a finished
    Claude Code call to <katalog>/claude-koszty.jsonl; claude-usage in CT 103 sums them. Never
    raises: a full disk must not fail the call. tokens = input + cache writes + output."""
    try:
        u = res.get("usage") if isinstance(res.get("usage"), dict) else {}
        mu = res.get("modelUsage")
        if isinstance(mu, dict) and mu:
            model = next(iter(mu))
        linia = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                 "service": usluga, "model": model or "",
                 "tokens": sum(int(u.get(k) or 0) for k in
                               ("input_tokens", "cache_creation_input_tokens", "output_tokens")),
                 "total_cost_usd": float(res.get("total_cost_usd") or 0)}
        with open(os.path.join(katalog, "claude-koszty.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(linia, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 - logging only
        pass


def wolaj(tresc, run=subprocess.run, timeout=TIMEOUT):
    """One Claude Code call; the question goes in on stdin, never in argv."""
    r = run(polecenie(), input=tresc, capture_output=True, text=True, timeout=timeout,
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
            "model_info": {}, "capabilities": ["completion"], "modified_at": "2026-11-17T00:00:00Z"}


def kawalek(tekst, koniec=False):
    d = {"model": MODEL_NAZWA, "created_at": teraz(),
         "message": {"role": "assistant", "content": tekst}, "done": koniec}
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
        tekst = odpowiedz(wiadomosci)
        if d.get("stream", True) is False:
            self._json(kawalek(tekst, koniec=True))
            return
        linie = b"".join(json.dumps(x, ensure_ascii=False).encode() + b"\n"
                         for x in (kawalek(tekst), kawalek("", koniec=True)))
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Content-Length", str(len(linie)))
        self.end_headers()
        self.wfile.write(linie)


def main():
    host = os.environ.get("PYTANIA_HOST", "0.0.0.0")
    port = int(os.environ.get("PYTANIA_PORT", "11434"))
    try:
        token()
    except ClaudeError as e:
        log(f"uwaga: {e}; pytania dostaną odpowiedź o błędzie")
    log(f"nasłuch {host}:{port}, model {MODEL}, limit {LIMIT}/dobę")
    http.server.ThreadingHTTPServer((host, port), Obsluga).serve_forever()


if __name__ == "__main__":
    sys.exit(main())
