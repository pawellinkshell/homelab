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
  POST /api/check  host, cmd           pytanie bramki SSH (tylko z adresów hostów)

Hasło ustawia właściciel poleceniem:  claude-gate passwd   (na pve, jako root)
"""
import base64
import getpass
import hashlib
import hmac
import json
import os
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

HOSTS = {
    "pve": {"label": "Lenovo PVE (root)", "check_from": {"127.0.0.1", "192.168.51.10"}},
    "asus": {"label": "ASUS PVE/PBS (root)", "check_from": {"192.168.51.14"}},
}
ALLOWED_ORIGINS = {"http://192.168.51.12:3000"}  # Homepage (custom.js wysyła polecenia z przeglądarki)
MAX_MINUTES = 24 * 60
RECENT_MAX = 30
PBKDF2_ITER = 200_000

LOCK = threading.Lock()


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


def pve_op_view():
    """Kafelek pve-op: tryb, licznik dzienny, 3 ostatnie operacje (plik pisze pve-op, HOM-82)."""
    try:
        with open(PVE_OP_SUMMARY) as f:
            s = json.load(f)
    except (OSError, ValueError):
        return {"tryb": "brak danych (pve-op nie zainstalowany albo jeszcze nie użyty)",
                "dzis": "—", "ostatnie_1": "—", "ostatnie_2": "—", "ostatnie_3": "—"}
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
    return out


# --- HTTP --------------------------------------------------------------------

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
        n = min(int(self.headers.get("Content-Length") or 0), 4096)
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
        if self.path == "/health":
            return self._send(200, {"ok": True})
        return self._send(404, {"error": "nieznana ścieżka"})

    def do_POST(self):
        form = self._form()
        host = form.get("host", "")
        if self.path == "/api/check":
            return self._check(host, form.get("cmd", ""))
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

    def _check(self, host, cmd):
        if host not in HOSTS or self.client_address[0] not in HOSTS[host]["check_from"]:
            return self._send(403, "deny")
        with LOCK:
            st = load()
            allowed = bool(active_until(st, host))
            st["recent"] = (st["recent"] + [{
                "ts": time.time(), "host": host, "cmd": cmd.replace("\n", " ")[:300], "allowed": allowed,
            }])[-RECENT_MAX:]
            save(st)
        print(f"check host={host} allowed={allowed} cmd={cmd[:200]!r}", flush=True)
        return self._send(200, "allow" if allowed else "deny")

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
