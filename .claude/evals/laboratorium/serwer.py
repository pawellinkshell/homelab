"""Browser front of lab.py (HOM-801): one page on 127.0.0.1.

Text typed in the page is only graded, never run: commits come from the fixture files in the repo.
A request must name this host (no DNS rebinding) and API calls need the X-Lab header, which another
site cannot send without a CORS preflight this server never answers.
"""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_BODY = 200_000


def catalogue(lab):
    out = []
    for case in lab.cases():
        graders = lab.ab.graders_of(lab.case_dir(case))
        out.append({
            "case": case,
            "graders": [{"file": g["file"], "type": g["type"], "text": g["text"]} for g in graders],
            "runs": [{"name": r["name"], "opis": r.get("opis", ""), "final": r.get("final", ""),
                      "answer": r.get("answer", ""),
                      "tools": "\n".join(f"{t}: {a}" for t, a in r.get("tools", [])),
                      "commits": [f"{c['msg']}: {', '.join(c['files']) or '(pusty)'}"
                                  for c in r.get("commits", [])],
                      "files": list(r.get("files", {})), "expect": r.get("expect", {}),
                      "luka": r.get("luka", {})} for r in lab.fixtures(case)]})
    return out


def make_handler(lab):
    class Handler(BaseHTTPRequestHandler):
        def send(self, code, body, kind="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def allowed(self, api):
            port = self.server.server_address[1]
            if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return False
            return not api or self.headers.get("X-Lab") == "1"

        def do_GET(self):
            api = self.path.startswith("/api/")
            if not self.allowed(api):
                return self.send(403, {"error": "forbidden"})
            if self.path == "/":
                with open(os.path.join(HERE, "strona.html"), "rb") as f:
                    return self.send(200, f.read(), "text/html")
            if self.path == "/api/przypadki":
                return self.send(200, catalogue(lab))
            if self.path == "/api/sprawdz":
                return self.send(200, {"rows": lab.check_all(), "uncovered": lab.uncovered()})
            return self.send(404, {"error": "not found"})

        def do_POST(self):
            if not self.allowed(True) or self.path != "/api/ocen":
                return self.send(403, {"error": "forbidden"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= MAX_BODY:
                    return self.send(413, {"error": "body too large"})
                req = json.loads(self.rfile.read(size))
                text = {k: str(req.get(k, "")) for k in ("final", "answer", "tools")}
                result = lab.trial(str(req["case"]), req.get("run") or None, text["final"],
                                   text["answer"], lab.parse_tools(text["tools"]))
            except (ValueError, KeyError, TypeError) as e:
                return self.send(400, {"error": str(e)})
            return self.send(200, result)

        def log_message(self, *args):
            pass

    return Handler


def server(lab, port):
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(lab))


def serve(lab, port):
    with server(lab, port) as srv:
        print(f"Stanowisko graderów: http://127.0.0.1:{srv.server_address[1]}  (Ctrl+C kończy)",
              flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
