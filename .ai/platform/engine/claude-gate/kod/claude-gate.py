#!/usr/bin/env python3
"""claude-gate — przełącznik dostępu agenta Claude (CT 103) do hostów Proxmox (HOM-40).

Działa na hoście `pve`. Trzyma, do kiedy agent ma dostęp do każdego hosta
(domyślnie: wyłączony; włączenie zawsze wygasa samo), i odpowiada bramce SSH
(`claude-gate-check`) na hostach, czy wpuścić polecenie agenta.

API (HTTP, port 8765):
  GET  /api/state            stan dla Homepage (bez hasła, tylko odczyt)
  GET  /api/pve-op           podsumowanie pve-op dla Homepage (HOM-82; bez hasła, tylko odczyt)
  POST /api/grant  host, minutes|eod   włącz dostęp   (Basic auth: hasło właściciela)
  POST /api/revoke host                wyłącz dostęp  (Basic auth)
  POST /api/check  host, cmd, lane     pytanie bramki SSH (tylko z adresów hostów)
  GET  /api/lane2            podsumowanie bramki pasa 2 dla Homepage (HOM-131; bez hasła, tylko odczyt)
  GET  /api/asus             wynik ostatniego „Włącz”/„Wyłącz” ASUS-a (HOM-272; bez hasła, tylko odczyt)
  POST /api/asus   akcja=wlacz|wylacz   zlecenie dla asus-zasilanie (root na pve)  (Basic auth)

Pasy (HOM-126): `ssh pve` / `ssh asus` = pas 2, polecenie ocenia bramka (twarde reguły → lista
odczytu → Jev; reguły w /usr/local/lib/claude-gate/pve_gate.py). `ssh pve-ask` / `ssh asus-ask`
= pas 3, polecenie zatwierdza właściciel kliknięciem w Claude Code. Oba wymagają włączonego
przełącznika. Tryb w /etc/claude-gate/lane2-mode: `shadow` (domyślny: pas 2 niczego nie
wykonuje, a polecenia z pasa 3 są dodatkowo oceniane i zapisywane) albo `enforce`.
Każda decyzja trafia do /var/lib/claude-gate/decisions.jsonl.

Hasło ustawia właściciel poleceniem:  claude-gate passwd   (na pve, jako root)
"""
import base64
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

STATE_FILE = os.environ.get("CLAUDE_GATE_STATE", "/var/lib/claude-gate/state.json")
PASSWD_FILE = os.environ.get("CLAUDE_GATE_PASSWD", "/etc/claude-gate/passwd")
BIND = os.environ.get("CLAUDE_GATE_BIND", "192.168.51.10")
PORT = int(os.environ.get("CLAUDE_GATE_PORT", "8765"))
PVE_OP_SUMMARY = os.environ.get("PVE_OP_SUMMARY", "/var/lib/pve-op-status/summary.json")
LIB_DIR = os.environ.get("CLAUDE_GATE_LIB", "/usr/local/lib/claude-gate")
MODE_FILE = os.environ.get("CLAUDE_GATE_MODE", "/etc/claude-gate/lane2-mode")
LOG_FILE = os.environ.get("CLAUDE_GATE_LOG", "/var/lib/claude-gate/decisions.jsonl")
LOG_MAX = 5 * 1024 * 1024
# HOM-272: przyciski ASUS-a. claude-gate nie ma uprawnień roota: zapisuje zlecenie, a usługa
# asus-zasilanie (root, .ai/platform/services/nightly-backup/kod) je wykonuje i zapisuje wynik.
ASUS_REQUEST = os.environ.get("CLAUDE_GATE_ASUS_REQUEST", "/var/lib/claude-gate/asus-zadanie.json")
ASUS_RESULT = os.environ.get("CLAUDE_GATE_ASUS_RESULT", "/run/asus-zasilanie/wynik.json")
ASUS_ACTIONS = ("wlacz", "wylacz")
SHADOW_TARGET = 30  # tyle ocenionych poleceń w trybie cienia przed decyzją o włączeniu (HOM-131)
os.environ.setdefault("JEV_KEY_FILE", "/etc/claude-gate/jev-key")
os.environ.setdefault("JEV_TIMEOUT", "12")

HOSTS = {
    "pve": {"label": "Lenovo PVE (root)", "check_from": {"127.0.0.1", "192.168.51.10"}},
    "asus": {"label": "ASUS PVE/PBS (root)", "check_from": {"192.168.51.14"}},
}
# Homepage (custom.js wysyła polecenia z przeglądarki): CT 101 i CT 109 `krytyczne` na czas
# przenosin panelu (HOM-359); stary adres znika po etapie 9 planu.
ALLOWED_ORIGINS = {"http://192.168.51.12:3000", "http://192.168.51.26:3000"}
MAX_MINUTES = 24 * 60
RECENT_MAX = 30
PBKDF2_ITER = 200_000

LOCK = threading.Lock()
LOG_LOCK = threading.Lock()

# Filtr sekretów dla logu i kafelka (te same wzorce co .ai/platform/engine/jev/kod/jev.py).
_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(sk-or-v1-|sk-ant-|ghp_|github_pat_|lin_api_|glpat-)[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)(PVEAPIToken=)\S+"),
    re.compile(r"(?i)\b(password|passwd|token|secret|api[_-]?key)\s*[=:]\s*\S+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]


def redact(text):
    for p in _SECRET_PATTERNS:
        text = p.sub(lambda m: (m.group(1) if m.groups() and m.group(1) else "") + "[REDACTED]", text)
    return text


# --- stan --------------------------------------------------------------------

def load():
    try:
        with open(STATE_FILE) as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    st.setdefault("until", {})
    st.setdefault("recent", [])
    return st


def save(st):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE_FILE)


def active_until(st, host):
    u = st["until"].get(host, 0)
    return u if u > time.time() else 0


def lane2_mode():
    try:
        with open(MODE_FILE) as f:
            return "enforce" if f.read().strip() == "enforce" else "shadow"
    except OSError:
        return "shadow"


_GATE = None


def evaluate(cmd, host):
    """Decyzja pasa 2 dla polecenia. Każdy błąd (brak reguł, Jev, wyjątek) = zatrzymanie."""
    global _GATE
    try:
        if _GATE is None:
            if LIB_DIR not in sys.path:
                sys.path.insert(0, LIB_DIR)
            import pve_gate
            _GATE = pve_gate
        d = _GATE.decide(cmd, host)
        if d.get("decision") not in ("allow", "stop"):
            raise ValueError("zła odpowiedź reguł")
        return d
    except Exception as e:  # noqa: BLE001 — bramka nie może przepuścić przez własny błąd
        return {"decision": "stop", "layer": "gate-error", "reason": f"{type(e).__name__}: {str(e)[:150]}",
                "risk": None, "guests": []}


def log_decision(entry):
    try:
        with LOG_LOCK:
            if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX:
                os.replace(LOG_FILE, LOG_FILE + ".1")
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"log: {e}", flush=True)


def count(st, key):
    """Liczniki dnia dla kafelka: auto (pas 2 wykonał), stopped (pas 2 zatrzymał), ask (pas 3)."""
    day = time.strftime("%Y-%m-%d")
    c = st.get("lane2")
    if not isinstance(c, dict) or c.get("day") != day:
        c = {"day": day, "auto": 0, "stopped": 0, "ask": 0}
    c[key] = c.get(key, 0) + 1
    st["lane2"] = c


def snapshot_name(until):
    """Jedna nazwa na okno przełącznika: bramka SSH robi snapshot tylko, gdy takiego jeszcze nie ma."""
    return "pveop-gate-" + time.strftime("%Y%m%d-%H%M", time.localtime(until))


def end_of_day():
    lt = time.localtime()
    return time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 23, 59, 59, 0, 0, -1))


# --- hasło -------------------------------------------------------------------

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), PBKDF2_ITER).hex()
    return f"pbkdf2_sha256${PBKDF2_ITER}${salt}${h}"


def check_pw(pw):
    try:
        with open(PASSWD_FILE) as f:
            _, it, salt, h = f.read().strip().split("$")
    except (OSError, ValueError):
        return False  # brak hasła = nikt nie może włączyć dostępu
    calc = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it)).hex()
    return hmac.compare_digest(calc, h)


def cmd_passwd():
    pw = getpass.getpass("Nowe hasło do przełączników agenta Claude: ")
    if len(pw) < 10:
        sys.exit("Hasło musi mieć co najmniej 10 znaków.")
    if getpass.getpass("Powtórz hasło: ") != pw:
        sys.exit("Hasła się różnią.")
    os.makedirs(os.path.dirname(PASSWD_FILE), mode=0o750, exist_ok=True)
    old = os.umask(0o077)
    with open(PASSWD_FILE, "w") as f:
        f.write(hash_pw(pw) + "\n")
    os.umask(old)
    try:  # usługa działa jako claude-gate — musi móc odczytać skrót (nie samo hasło)
        import grp
        gid = grp.getgrnam("claude-gate").gr_gid
        for path, mode in ((os.path.dirname(PASSWD_FILE), 0o750), (PASSWD_FILE, 0o640)):
            os.chown(path, 0, gid)
            os.chmod(path, mode)
    except (KeyError, PermissionError):
        pass
    print(f"Zapisano skrót hasła w {PASSWD_FILE}.")


# --- formatowanie dla Homepage ------------------------------------------------

def hhmm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def asus_view():
    """Ostatni wynik asus-zasilanie i czy zlecenie czeka na odbiór."""
    try:
        with open(ASUS_RESULT) as f:
            last = json.load(f)
        if not isinstance(last, dict):
            last = None
    except (OSError, ValueError):
        last = None
    return {"wynik": last, "oczekuje": os.path.exists(ASUS_REQUEST)}


def asus_request(action):
    """Zapisuje zlecenie atomowo (plik tymczasowy + rename); asus-zasilanie odbiera je w ~2 s."""
    tmp = ASUS_REQUEST + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"akcja": action, "ts": time.time()}, f)
    os.replace(tmp, ASUS_REQUEST)


def state_view():
    with LOCK:
        st = load()
    out = {"hosts": {}}
    now = time.time()
    for h, cfg in HOSTS.items():
        u = active_until(st, h)
        if u:
            left = int((u - now) // 60)
            txt = f"🟢 włączony do {hhmm(u)} (zostało {left // 60} h {left % 60} min)" if left >= 60 else \
                  f"🟢 włączony do {hhmm(u)} (zostało {left} min)"
        else:
            txt = "🔴 wyłączony"
        out[h] = txt
        out["hosts"][h] = {"label": cfg["label"], "enabled": bool(u), "until": u}
    recent = st["recent"][-3:][::-1]
    for i in range(3):
        if i < len(recent):
            r = recent[i]
            mark = "✅" if r["allowed"] else "⛔"
            out[f"ostatnie_{i + 1}"] = f"{mark} {hhmm(r['ts'])} {r['host']}: {r['cmd'][:90]}"
        else:
            out[f"ostatnie_{i + 1}"] = "—"
    return out


LAYERS = {"toggle": "przełącznik wyłączony", "rule": "twarda reguła", "readlist": "lista odczytu", "jev": "Jev",
          "jev-error": "błąd Jev", "gate-error": "błąd bramki", "input": "brak polecenia", "owner": "kliknięcie",
          "shadow": "tryb cienia"}


def lane2_view():
    """Kafelek „Bramka pasa 2”: tryb, liczniki dnia, postęp trybu cienia, 3 ostatnie decyzje."""
    with LOCK:
        st = load()
    mode = lane2_mode()
    c = st.get("lane2") or {}
    if c.get("day") != time.strftime("%Y-%m-%d"):
        c = {}
    sh = st.get("shadow") or {}
    out = {
        "tryb": "🟢 ocenia i wykonuje" if mode == "enforce" else "👁️ cień (ocenia polecenia z kliknięciem, sam nie wykonuje)",
        "dzis": f"bez kliknięcia {c.get('auto', 0)} · zatrzymane {c.get('stopped', 0)} · z kliknięciem {c.get('ask', 0)}",
        "cien": f"{sh.get('n', 0)} / {SHADOW_TARGET} poleceń · przeszłoby {sh.get('allow', 0)} · "
                f"zatrzymane {sh.get('stop', 0)}",
    }
    recent = [r for r in st["recent"] if r.get("layer")][-3:][::-1]
    for i in range(3):
        if i < len(recent):
            r = recent[i]
            mark = "✅" if r["allowed"] else "⛔"
            lane = "pas 3" if r.get("lane") == "ask" else "pas 2"
            would = f" → cień: {r['would']}" if r.get("would") else ""
            out[f"ostatnie_{i + 1}"] = (f"{mark} {hhmm(r['ts'])} {r['host']} {lane} "
                                        f"({LAYERS.get(r['layer'], r['layer'])}{would}): {r['cmd'][:70]}")
        else:
            out[f"ostatnie_{i + 1}"] = "—"
    return out


def pve_op_view():
    """Kafelek pve-op: tryb, licznik dzienny, 3 ostatnie operacje (plik pisze pve-op, HOM-82)."""
    try:
        with open(PVE_OP_SUMMARY) as f:
            s = json.load(f)
    except (OSError, ValueError):
        return {"tryb": "brak danych (pve-op nie zainstalowany albo jeszcze nie użyty)",
                "dzis": "—", "ostatnie_1": "—", "ostatnie_2": "—", "ostatnie_3": "—",
                "wersja": "—"}
    if s.get("disabled"):
        mode = "⛔ wyłączony (/etc/pve-op/disabled)"
    elif s.get("mode") == "enforce":
        mode = "🟢 wykonuje"
    else:
        mode = "👁️ cień (tylko zapisuje)"
    out = {"tryb": mode, "dzis": f"{s.get('count_today', 0)} / {s.get('limit', '?')}"}
    marks = {"executed": "✅", "shadow": "👁️", "denied": "⛔"}
    callers = {"192.168.51.15": "CT 103", "192.168.51.16": "CT 104"}
    recent = (s.get("recent") or [])[::-1]
    for i in range(3):
        if i < len(recent):
            r = recent[i]
            mark = marks.get(r.get("decision"), "❔")
            if r.get("decision") == "executed" and r.get("rc"):
                mark = "❌"
            who = callers.get(r.get("caller"), r.get("caller") or "?")
            out[f"ostatnie_{i + 1}"] = f"{mark} {r.get('ts', '')} {who}: {str(r.get('request', ''))[:80]}"
        else:
            out[f"ostatnie_{i + 1}"] = "—"
    su = s.get("self_update")
    if isinstance(su, dict):  # pve-op self-update (HOM-286): last install from origin/main
        mark = "✅" if su.get("rc") == 0 else "❌"
        out["wersja"] = (f"{mark} {str(su.get('commit', ''))[:7]} · {su.get('ts', '')} · "
                         f"{str(su.get('msg', ''))[:60]}")
    else:
        out["wersja"] = "— (jeszcze bez self-update)"
    return out


# --- HTTP --------------------------------------------------------------------

MAX_BODY = 65536  # bajtów treści żądania; dłuższe żądanie = odmowa, nigdy ocena obciętego polecenia


class Handler(BaseHTTPRequestHandler):
    server_version = "claude-gate"

    def _cors(self):
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send(self, code, body):
        raw = (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode()
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8" if not isinstance(body, str) else "text/plain")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _form(self):
        """Pola formularza albo None, gdy treść jest dłuższa niż limit: obciętej treści nie wolno oceniać."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None
        if n < 0 or n > MAX_BODY:
            return None
        return {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode(errors="replace")).items()}

    def _authorized(self):
        a = self.headers.get("Authorization", "")
        if not a.startswith("Basic "):
            return False
        try:
            _, pw = base64.b64decode(a[6:]).decode().split(":", 1)
        except (ValueError, UnicodeDecodeError):
            return False
        ok = check_pw(pw)
        if not ok:
            time.sleep(1.5)  # spowalnia zgadywanie hasła
        return ok

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path == "/api/state":
            return self._send(200, state_view())
        if self.path == "/api/pve-op":
            return self._send(200, pve_op_view())
        if self.path == "/api/lane2":
            return self._send(200, lane2_view())
        if self.path == "/api/asus":
            return self._send(200, asus_view())
        if self.path == "/health":
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "nieznana ścieżka"})

    def do_POST(self):
        form = self._form()
        if form is None:
            print(f"{self.path} from={self.client_address[0]} denied: body over {MAX_BODY} bytes (layer=input)", flush=True)
            if self.path == "/api/check":
                return self._send(200, "deny\nmsg command too long for the gate; nothing was run. "
                                       "Put long input in a file and run a short command.")
            return self._send(413, {"error": "treść za długa"})
        host = form.get("host", "")
        if self.path == "/api/check":
            return self._check(host, form.get("cmd", ""), form.get("lane", "2"))
        if self.path == "/api/asus":
            return self._asus(form.get("akcja", ""))
        if self.path not in ("/api/grant", "/api/revoke"):
            return self._send(404, {"error": "nieznana ścieżka"})
        if host not in HOSTS:
            return self._send(400, {"error": "nieznany host"})
        if not self._authorized():
            return self._send(401, {"error": "złe hasło"})
        with LOCK:
            st = load()
            if self.path == "/api/revoke":
                st["until"][host] = 0
            else:
                if form.get("minutes") == "eod":
                    until = end_of_day()
                else:
                    try:
                        mins = int(form.get("minutes", "60"))
                    except ValueError:
                        return self._send(400, {"error": "zła liczba minut"})
                    until = time.time() + max(1, min(mins, MAX_MINUTES)) * 60
                st["until"][host] = until
            save(st)
        print(f"{self.path} host={host} from={self.client_address[0]}", flush=True)
        return self._send(200, state_view())

    def _asus(self, action):
        if action not in ASUS_ACTIONS:
            return self._send(400, {"error": "nieznana akcja"})
        if not self._authorized():
            return self._send(401, {"error": "złe hasło"})
        with LOCK:
            if os.path.exists(ASUS_REQUEST):
                return self._send(409, {"error": "poprzednie zlecenie czeka na odbiór", **asus_view()})
            try:
                asus_request(action)
            except OSError as e:
                print(f"/api/asus akcja={action} write failed: {e}", flush=True)
                return self._send(500, {"error": "nie udało się zapisać zlecenia"})
        print(f"/api/asus akcja={action} from={self.client_address[0]}", flush=True)
        return self._send(202, asus_view())

    def _check(self, host, cmd, lane="2"):
        if host not in HOSTS or self.client_address[0] not in HOSTS[host]["check_from"]:
            return self._send(403, "deny")
        lane = "ask" if lane == "ask" else "2"  # nieznana wartość = pas 2 (oceniany)
        started = time.time()
        mode = lane2_mode()
        with LOCK:
            until = active_until(load(), host)
        d = {"decision": "stop", "layer": "toggle", "reason": "access is off", "risk": None, "guests": []}
        msg = f"access of the agent to host '{host}' is off (owner: Homepage → AI → Claude)."
        if until and lane == "ask":
            d = {"decision": "allow", "layer": "owner", "reason": "", "risk": None, "guests": []}
        elif until and mode != "enforce":
            d["layer"], d["reason"] = "shadow", "lane 2 is in shadow mode"
            msg = (f"lane 2 is in shadow mode and runs nothing. Use `ssh {host}-ask` "
                   "(the owner approves the command in Claude Code).")
        elif until:
            d = evaluate(cmd, host)
            msg = (f"stopped by the lane 2 gate ({d['layer']}): {d['reason']}. Do not rephrase the command "
                   f"to get around the gate. If it is needed, run it with `ssh {host}-ask` "
                   "(the owner approves it in Claude Code).")
        allowed = d["decision"] == "allow"
        snap = list(d.get("guests") or []) if allowed and lane == "2" and host == "pve" else []
        entry = self._record(host, cmd, lane, mode, d, started, snap)
        if allowed and lane == "ask" and mode != "enforce" and cmd.strip():
            threading.Thread(target=self._shadow, args=(host, cmd, entry), daemon=True).start()
        else:
            log_decision(entry)
        if not allowed:
            return self._send(200, "deny\nmsg " + msg.replace("\n", " "))
        body = "allow"
        if snap:
            body += f"\nsnapshot {snapshot_name(until)} {' '.join(snap)}"
        return self._send(200, body)

    def _record(self, host, cmd, lane, mode, d, started, snap):
        """Zapis do stanu (kafelki) i wpis do logu decyzji. Polecenie zawsze po filtrze sekretów."""
        allowed = d["decision"] == "allow"
        shown = redact(cmd).replace("\n", " ")
        issue = re.search(r"\bHOM-\d+\b", cmd)
        with LOCK:
            st = load()
            st["recent"] = (st["recent"] + [{
                "ts": time.time(), "host": host, "cmd": shown[:300], "allowed": allowed,
                "lane": lane, "layer": d["layer"],
            }])[-RECENT_MAX:]
            if d["layer"] not in ("toggle", "shadow"):  # nothing was judged in those two
                count(st, "ask" if lane == "ask" else "auto" if allowed else "stopped")
            save(st)
        print(f"check host={host} lane={lane} allowed={allowed} layer={d['layer']} cmd={shown[:200]!r}", flush=True)
        return {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "host": host, "lane": 3 if lane == "ask" else 2,
                "mode": mode, "decision": d["decision"], "layer": d["layer"],
                "risk": None if d.get("risk") is None else round(d["risk"], 3), "reason": d.get("reason", ""),
                "issue": issue.group(0) if issue else None, "snapshot": snap,
                "ms": int((time.time() - started) * 1000), "cmd": shown[:500]}

    def _shadow(self, host, cmd, entry):
        """Tryb cienia: co pas 2 zrobiłby z poleceniem, które właściciel właśnie zatwierdził."""
        started = time.time()
        d = evaluate(cmd, host)
        entry["would"] = {"decision": d["decision"], "layer": d["layer"], "reason": d.get("reason", ""),
                          "risk": None if d.get("risk") is None else round(d["risk"], 3),
                          "ms": int((time.time() - started) * 1000)}
        log_decision(entry)
        with LOCK:
            st = load()
            sh = st.get("shadow") or {"n": 0, "allow": 0, "stop": 0}
            sh["n"] += 1
            sh[d["decision"]] = sh.get(d["decision"], 0) + 1
            st["shadow"] = sh
            for r in reversed(st["recent"]):
                if r.get("lane") == "ask" and r.get("cmd") == redact(cmd).replace("\n", " ")[:300] and "would" not in r:
                    r["would"] = ("przeszłoby" if d["decision"] == "allow" else "zatrzymane") + \
                        f" ({LAYERS.get(d['layer'], d['layer'])})"
                    break
            save(st)

    def log_message(self, *args):
        pass


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "passwd":
        return cmd_passwd()
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with LOCK:
        st = load()
        save(st)
    print(f"claude-gate na {BIND}:{PORT}", flush=True)
    ThreadingHTTPServer((BIND, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
