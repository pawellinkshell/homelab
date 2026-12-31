"""Per-container and per-stack metrics of CT 101 in Prometheus text format (HOM-360).

Reads the Docker API only through a read-only docker-socket-proxy of the platform (network need `odczyt-systemu`):
  GET /containers/json?all=1          names, compose project, state, mounts (no Env)
  GET /containers/<id>/stats?one-shot  memory, CPU, network, block I/O, pids
  GET /system/df                       volume, image and writable-layer sizes
and the JSON written by rozmiary.py (sizes of /opt/<stack> and data dirs).
Never calls /containers/<id>/json (inspect): its Env carries secrets.

Serves GET /metrics, GET /zdrowie and GET /zdrowie/<compose project>[?uslugi=a,b] (HOM-424) on PORT. Standard library only.
"""

import http.client
import http.server
import json
import os
import socket
import threading
import time
import urllib.parse

DOCKER_HOST = os.environ.get("DOCKER_HOST", "tcp://system-proxy:2375")
PORT = int(os.environ.get("PORT", "9180"))
STATS_EVERY = int(os.environ.get("STATS_EVERY", "15"))
DF_EVERY = int(os.environ.get("DF_EVERY", "1800"))
SIZES_FILE = os.environ.get("SIZES_FILE", "/rozmiary/rozmiary.json")
PREFIX = "ct101"
NO_STACK = "bez-stosu"

LOCK = threading.Lock()
STATE = {
    "containers": [],      # list of dicts from parse_container
    "stats": {},           # id -> dict from parse_stats
    "stats_time": 0.0,
    "df": None,            # dict from parse_df
    "df_time": 0.0,
    "errors": {"stats": 0, "df": 0},
}


# ---------- Docker API ----------

class _UnixConnection(http.client.HTTPConnection):
    """unix:///var/run/docker.sock, only for a manual test run on the host."""

    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


def docker_get(path, timeout=10):
    u = urllib.parse.urlparse(DOCKER_HOST)
    if u.scheme == "unix":
        conn = _UnixConnection(u.path, timeout)
    else:
        conn = http.client.HTTPConnection(u.hostname or "system-proxy", u.port or 2375, timeout=timeout)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        if resp.status != 200:
            raise RuntimeError(f"{path}: HTTP {resp.status}")
        return json.loads(body)
    finally:
        conn.close()


# ---------- parsing (pure, tested) ----------

def parse_container(c):
    labels = c.get("Labels") or {}
    names = c.get("Names") or ["/" + c.get("Id", "")[:12]]
    mounts = []
    for m in c.get("Mounts") or []:
        if m.get("Type") == "bind" and m.get("Source"):
            mounts.append(("bind", m["Source"]))
        elif m.get("Type") == "volume" and m.get("Name"):
            mounts.append(("volume", m["Name"]))
    return {
        "id": c.get("Id", ""),
        "name": names[0].lstrip("/"),
        "stack": labels.get("com.docker.compose.project") or NO_STACK,
        "service": labels.get("com.docker.compose.service") or "",
        "running": c.get("State") == "running",
        "unhealthy": "(unhealthy)" in (c.get("Status") or ""),
        "image_id": c.get("ImageID", ""),
        "mounts": mounts,
    }


def parse_stats(s):
    """Docker stats (cgroup v2) -> numbers. Memory = usage minus inactive file cache, as `docker stats`."""
    mem = s.get("memory_stats") or {}
    mstats = mem.get("stats") or {}
    usage = mem.get("usage") or 0
    inactive = mstats.get("inactive_file", mstats.get("total_inactive_file", 0)) or 0
    out = {
        "mem": max(usage - inactive, 0),
        "rss": mstats.get("anon", mstats.get("rss", 0)) or 0,
        "mem_limit": mem.get("limit") or 0,
        "cpu": ((s.get("cpu_stats") or {}).get("cpu_usage") or {}).get("total_usage", 0) / 1e9,
        "pids": (s.get("pids_stats") or {}).get("current", 0) or 0,
        "io_read": 0,
        "io_write": 0,
        "net": None,
    }
    for e in ((s.get("blkio_stats") or {}).get("io_service_bytes_recursive") or []):
        op = (e.get("op") or "").lower()
        if op == "read":
            out["io_read"] += e.get("value", 0)
        elif op == "write":
            out["io_write"] += e.get("value", 0)
    nets = s.get("networks")
    if nets:  # absent for network_mode: service:/container:/host (shared namespace)
        out["net"] = (sum(n.get("rx_bytes", 0) for n in nets.values()),
                      sum(n.get("tx_bytes", 0) for n in nets.values()))
    return out


def parse_df(df, containers):
    """/system/df + container list -> per-stack disk usage {stack: {kind: bytes}}.

    volumes: named and anonymous volumes, owned by the stack of the containers that mount them
             (label com.docker.compose.project first); a volume used by two stacks goes to the first.
    obrazy:  size of each image a stack's containers use (an image shared by stacks counts in each).
    warstwy: writable layers (SizeRw) of the stack's containers.
    """
    by_id = {c["id"]: c for c in containers}
    vol_owner = {}
    for c in containers:
        for kind, name in c["mounts"]:
            if kind == "volume":
                vol_owner.setdefault(name, c["stack"])
    out = {}

    def add(stack, kind, value):
        out.setdefault(stack, {}).setdefault(kind, 0)
        out[stack][kind] += max(int(value or 0), 0)

    for v in df.get("Volumes") or []:
        size = (v.get("UsageData") or {}).get("Size", 0)
        if size is None or size < 0:
            continue
        stack = (v.get("Labels") or {}).get("com.docker.compose.project") or vol_owner.get(v.get("Name"))
        add(stack or NO_STACK, "wolumeny", size)
    img_size = {i.get("Id"): i.get("Size", 0) for i in df.get("Images") or []}
    seen = set()
    for c in containers:
        key = (c["stack"], c["image_id"])
        if c["image_id"] in img_size and key not in seen:
            seen.add(key)
            add(c["stack"], "obrazy", img_size[c["image_id"]])
    for dc in df.get("Containers") or []:
        c = by_id.get(dc.get("Id"))
        stack = c["stack"] if c else ((dc.get("Labels") or {}).get("com.docker.compose.project") or NO_STACK)
        add(stack, "warstwy", dc.get("SizeRw", 0))
    return out


def _under(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


def data_dirs(containers, sizes):
    """Bind-mount sources outside /opt -> rows (path, stacks, bytes).

    A source that is an ancestor of another stack's source (e.g. FileBrowser mounting all of
    /mnt/crucial) is reported as a row but never counted in a stack: it would double count.
    Nested sources of one stack count once (the top one). Sources missing from sizes are skipped.
    """
    users = {}
    for c in containers:
        for kind, src in c["mounts"]:
            if kind == "bind" and not _under(src, "/opt"):
                users.setdefault(src.rstrip("/") or "/", set()).add(c["stack"])
    foreign = {src for src, stacks in users.items()
               if any(_under(o, src) and o != src and not users[o] <= stacks for o in users)}
    rows = []
    for src, stacks in sorted(users.items()):
        if src not in sizes:
            continue
        nested = any(_under(src, o) and o != src and o in sizes and o not in foreign
                     and users[o] >= stacks for o in users)
        own = src not in foreign and not nested
        rows.append({"path": src, "stacks": sorted(stacks), "bytes": sizes[src],
                     "counted": own and len(stacks) == 1, "shared": own and len(stacks) > 1})
    return rows


def opt_dirs(sizes):
    return {p[len("/opt/"):]: b for p, b in sizes.items()
            if p.startswith("/opt/") and "/" not in p[len("/opt/"):]}


# ---------- rendering ----------

def _esc(v):
    return str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


def _lbl(**kw):
    return "{" + ",".join(f'{k}="{_esc(v)}"' for k, v in kw.items()) + "}"


def render(state, sizes_doc, host_mem=None, now=None):
    now = now or time.time()
    lines = []

    def metric(name, kind, help_, samples):
        lines.append(f"# HELP {PREFIX}_{name} {help_}")
        lines.append(f"# TYPE {PREFIX}_{name} {kind}")
        for labels, value in samples:
            lines.append(f"{PREFIX}_{name}{labels} {value}")

    cs = state["containers"]
    st = state["stats"]
    run = [c for c in cs if c["running"] and c["id"] in st]

    def per(field, cond=lambda s: True):
        return [(_lbl(kontener=c["name"], stos=c["stack"]), st[c["id"]][field]) for c in run if cond(st[c["id"]])]

    metric("kontener_dziala", "gauge", "1 = container running", [
        (_lbl(kontener=c["name"], stos=c["stack"]), 1 if c["running"] else 0) for c in cs])
    metric("kontener_pamiec_bajty", "gauge", "memory as docker stats (usage minus inactive file cache)", per("mem"))
    metric("kontener_pamiec_rss_bajty", "gauge", "anonymous memory (RSS)", per("rss"))
    metric("kontener_limit_pamieci_bajty", "gauge", "mem_limit; only containers with a limit below the CT memory",
           per("mem_limit", lambda s: host_mem is None or 0 < s["mem_limit"] < host_mem))
    metric("kontener_cpu_sekundy_total", "counter", "CPU time used", per("cpu"))
    metric("kontener_procesy", "gauge", "processes (pids)", per("pids"))
    metric("kontener_dysk_odczyt_bajty_total", "counter", "block I/O read", per("io_read"))
    metric("kontener_dysk_zapis_bajty_total", "counter", "block I/O written", per("io_write"))
    netrun = [c for c in run if st[c["id"]]["net"]]
    metric("kontener_siec_odebrane_bajty_total", "counter",
           "network received; containers sharing another's network namespace have none",
           [(_lbl(kontener=c["name"], stos=c["stack"]), st[c["id"]]["net"][0]) for c in netrun])
    metric("kontener_siec_wyslane_bajty_total", "counter", "network sent",
           [(_lbl(kontener=c["name"], stos=c["stack"]), st[c["id"]]["net"][1]) for c in netrun])

    disk = []
    if state["df"]:
        for stack, kinds in sorted(state["df"].items()):
            for kind, value in sorted(kinds.items()):
                disk.append((_lbl(stos=stack, rodzaj=kind), value))
    sizes = (sizes_doc or {}).get("rozmiary") or {}
    for name, value in sorted(opt_dirs(sizes).items()):
        disk.append((_lbl(stos=name, rodzaj="opt"), value))
    rows = data_dirs(cs, sizes)
    dane = {}
    for r in rows:
        if r["counted"] or r["shared"]:
            kind = "dane" if r["counted"] else "dane_wspolne"
            for stack in r["stacks"]:
                dane[(stack, kind)] = dane.get((stack, kind), 0) + r["bytes"]
    for (stack, kind), value in sorted(dane.items()):
        disk.append((_lbl(stos=stack, rodzaj=kind), value))
    metric("stos_dysk_bajty", "gauge",
           "disk per stack: opt=/opt/<stack>, dane=own bind dirs outside /opt, dane_wspolne=dirs shared "
           "with other stacks (in each of them), wolumeny, obrazy, warstwy", disk)
    metric("katalog_danych_bajty", "gauge", "bind-mount source outside /opt; liczony=1 if counted as dane of one stack",
           [(_lbl(sciezka=r["path"], stosy=",".join(r["stacks"]), liczony=int(r["counted"])), r["bytes"])
            for r in rows])

    metric("zbieracz_ostatni_odczyt_sekundy", "gauge", "unix time of the last successful read", [
        (_lbl(zrodlo="stats"), int(state["stats_time"])),
        (_lbl(zrodlo="df"), int(state["df_time"])),
        (_lbl(zrodlo="rozmiary"), int((sizes_doc or {}).get("czas", 0)))])
    metric("zbieracz_bledy_total", "counter", "failed reads", [
        (_lbl(zrodlo=k), v) for k, v in sorted(state["errors"].items())])
    return "\n".join(lines) + "\n"


def stack_health(containers, stack, age, max_age, required=()):
    """GET /zdrowie/<stack>[?uslugi=a,b] (HOM-424): (code, body). 200 = every container of the compose
    project runs, none is unhealthy and every required compose service has a container; 503 = one is
    down or missing, or the list is stale; 404 = no such project."""
    cs = [c for c in containers if c["stack"] == stack]
    if not cs:
        return 404, {"stos": stack, "ok": False, "blad": "brak stosu"}
    down = sorted(c["name"] for c in cs if not c["running"] or c.get("unhealthy"))
    missing = sorted(set(required) - {c.get("service") for c in cs})
    ok = not down and not missing and age < max_age
    return (200 if ok else 503), {"stos": stack, "ok": ok, "kontenery": len(cs), "niedzialajace": down,
                                  "brakujace_uslugi": missing, "stats_wiek_s": round(age)}


# ---------- loops ----------

def read_sizes():
    try:
        with open(SIZES_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def poll_stats():
    containers = [parse_container(c) for c in docker_get("/containers/json?all=1")]
    stats = {}
    for c in containers:
        if not c["running"]:
            continue
        try:
            stats[c["id"]] = parse_stats(docker_get(f"/containers/{c['id']}/stats?stream=false&one-shot=true"))
        except (OSError, RuntimeError, ValueError):
            pass  # container stopped between list and stats
    with LOCK:
        STATE["containers"] = containers
        STATE["stats"] = stats
        STATE["stats_time"] = time.time()


def poll_df():
    df = docker_get("/system/df", timeout=300)
    with LOCK:
        containers = list(STATE["containers"])
    parsed = parse_df(df, containers)
    with LOCK:
        STATE["df"] = parsed
        STATE["df_time"] = time.time()


def loop(fn, every, key):
    while True:
        start = time.time()
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - a dead thread would freeze the metrics silently
            with LOCK:
                STATE["errors"][key] += 1
            print(f"{key}: {e}", flush=True)
        time.sleep(max(every - (time.time() - start), 1))


def host_memory():
    try:
        return docker_get("/info").get("MemTotal")
    except (OSError, RuntimeError, ValueError):
        return None


class Handler(http.server.BaseHTTPRequestHandler):
    host_mem = None

    def do_GET(self):
        if self.path == "/metrics":
            with LOCK:
                snap = {k: (dict(v) if isinstance(v, dict) else v) for k, v in STATE.items()}
            body = render(snap, read_sizes(), Handler.host_mem).encode()
            ctype = "text/plain; version=0.0.4; charset=utf-8"
            code = 200
        elif self.path == "/zdrowie":
            with LOCK:
                age = time.time() - STATE["stats_time"]
            code = 200 if age < 4 * STATS_EVERY else 503
            body = json.dumps({"stats_wiek_s": round(age)}).encode()
            ctype = "application/json"
        elif self.path.startswith("/zdrowie/") and urllib.parse.urlsplit(self.path).path.count("/") == 2:
            url = urllib.parse.urlsplit(self.path)
            required = [x for v in urllib.parse.parse_qs(url.query).get("uslugi", []) for x in v.split(",") if x]
            with LOCK:
                containers, age = list(STATE["containers"]), time.time() - STATE["stats_time"]
            code, doc = stack_health(containers, url.path.split("/")[2], age, 4 * STATS_EVERY, required)
            body = json.dumps(doc, ensure_ascii=False).encode()
            ctype = "application/json; charset=utf-8"
        else:
            code, body, ctype = 404, b"", "text/plain"
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def main():
    Handler.host_mem = host_memory()
    try:
        poll_stats()
    except (OSError, RuntimeError, ValueError) as e:
        print(f"stats: {e}", flush=True)
    threading.Thread(target=loop, args=(poll_stats, STATS_EVERY, "stats"), daemon=True).start()
    threading.Thread(target=loop, args=(poll_df, DF_EVERY, "df"), daemon=True).start()
    http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
