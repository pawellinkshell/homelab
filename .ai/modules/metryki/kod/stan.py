"""State files of CT 101 apps for hoststats in CT 109 (HOM-367, stage 2 of HOM-359).

hoststats moved to CT 109 `krytyczne` and no longer sees /opt/<app>/stan or /mnt/crucial.
This server reads a fixed list of small JSON state files (no secrets: they are what the panel
tiles show) from read-only mounts and serves them as one bundle:

  GET /stan.json   {"czas": <unix>, "pliki": {"<dir>/<name>": <parsed JSON or null>}}
                   only to the addresses in STAN_KLIENCI (default 192.168.51.26), else 403
  GET /zdrowie     200 {"ok": true} to anyone (Gatus, smoke)

A missing or broken file is null: hoststats then shows ⚪/❌ for that tile, as before.
Standard library only; nothing is cached, every request reads the files (< 20 KB in total).
"""

import http.server
import json
import os
import time

PORT = int(os.environ.get("PORT", "9185"))
ROOT = os.environ.get("STAN_ROOT", "/stan")
KLIENCI = {a.strip() for a in os.environ.get("STAN_KLIENCI", "192.168.51.26").split(",") if a.strip()}
MAX_BYTES = 256 * 1024  # one state file is < 40 KB; a bigger one is not a state file

# Directory under ROOT (= mount in the container) -> files hoststats reads from it.
PLIKI = {
    "poczta": ("wp.json", "gmail.json", "gmail2.json", "gmail3.json", "outlook.json", "hotmail.json",
               "zyje.json", "odsiew.json"),
    "finanse": ("eb-sync.json", "kredyty.json"),  # kredyty: tab „Kredyty i pożyczki” (HOM-540)
    "spliit": ("spliit.json",),            # Spliit groups for the tile (paragony, HOM-541)
    "dokumenty": ("terminy.json",),
    "zrzuty": ("stan.json", "poza-domem.json", "poza-domem-narzedzia.json",
               "lacze.json"),  # lacze: network cards of the Lenovo tile (straznik-lacza, HOM-649)
    "zdrowie": ("stan.json",),
}


def read_one(path):
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_BYTES + 1)
    except OSError:
        return None
    if len(raw) > MAX_BYTES:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


def bundle(root=ROOT, now=None):
    files = {f"{d}/{n}": read_one(os.path.join(root, d, n)) for d, names in PLIKI.items() for n in names}
    return {"czas": int(time.time() if now is None else now), "pliki": files}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "stan"
    sys_version = ""

    def _send(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/zdrowie":
            return self._send(200, {"ok": True})
        if path == "/stan.json":
            if self.client_address[0] not in KLIENCI:
                return self._send(403, {"blad": "tylko hoststats w CT 109"})
            return self._send(200, bundle())
        return self._send(404, {"blad": "nie ma"})

    def log_message(self, fmt, *args):  # no access log: the panel asks every minute
        pass


def main():
    srv = http.server.ThreadingHTTPServer(("", PORT), Handler)
    print(f"stan: :{PORT}, klienci {sorted(KLIENCI)}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
