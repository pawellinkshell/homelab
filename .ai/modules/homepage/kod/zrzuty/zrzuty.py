#!/usr/bin/env python3
"""Screenshots of every Homepage page at laptop and iPhone width (HOM-239).

Runs in CT 103 (no browser there). The browser is a throwaway Gotenberg container in CT 101
over `ssh docker` (same image as Paperless, nothing pulled, default bridge, no shared network);
it reaches the panel over the LAN. Images stream back over ssh. Containers and temp files are
removed at the end, also on error.

Two sources:
  --zrodlo panel   the running panel (http://192.168.51.26:3000, CT 109); since HOM-621 that port
                   answers only Caddy and the gate, so this works for --panel dom (:3001) only
  --zrodlo galaz   the config of this checkout (.ai/modules/homepage/kod/config, or dom/ with --panel dom), served by a
                   throwaway Homepage container in CT 109 (`ssh krytyczne`; same image, live .env
                   and hoststats data from /opt/homepage there, own Docker network, --memory limits),
                   published on 192.168.51.26:39000-39900 for the duration of the run; default.
                   Tiles read a throwaway hoststats run from this checkout's hoststats/*.py
                   on a copy of the live data (HOM-240), so new endpoints show up too;
                   chart iframes (https://lab.home:8080/wykres/..., HOM-243) point at it too.
                   Claude toggles and menu badges in custom.js fail there (CORS: :3000 only).

Full height: Gotenberg has no full-page screenshot and Homepage scrolls inside
`#inner_wrapper`, so each page is measured first. A small JS expression loads the
page in an iframe of the wanted width and writes the content height into
document.title; Gotenberg prints a PDF and the height is read back from its /Title.
The screenshot then uses that height.

--panel dom (HOM-245): the family panel „Dom” (.ai/modules/homepage/kod/dom, live on :3001); it has no
tabs, so it is one page named „Dom”.

Optional --linear HOM-xx: upload the images to Linear (.ai/platform/engine/pr-flow/kod/linear key) and
post them as one comment on the issue; the PR description links that comment.
Not committed to git on purpose: the pages show balances, document names and mail
counts, and git history cannot be cleaned without force push; a Linear comment can.

Usage:
  python3 .ai/modules/homepage/kod/zrzuty/zrzuty.py [--zrodlo panel|galaz] [--panel admin|dom] [--strony start,ai]
      [--szerokosci 1440,390] [--wyjscie DIR] [--czekaj 7] [--linear HOM-xx]
"""
import argparse
import datetime as dt
import io
import os
import re
import shlex
import subprocess
import sys
import tarfile
import unicodedata

SSH = ["ssh", "docker"]  # CT 101: Gotenberg (Paperless image), the shared browser
SSH_PANEL = ["ssh", "krytyczne"]  # CT 109: live panel, its config, .env and hoststats data (HOM-367)
PANEL_HOST = "192.168.51.26"
PANEL_URL = f"http://{PANEL_HOST}:3000"
PANELS = {"admin": (".ai/modules/homepage/kod/config", PANEL_URL), "dom": (".ai/modules/homepage/kod/dom", f"http://{PANEL_HOST}:3001")}
GOTENBERG_FALLBACK = "gotenberg/gotenberg:8.40.0"
MAX_HEIGHT = 12000

# Gotenberg evaluates waitForExpression in its default 780 px window, not at the paper
# width, so the page is measured inside an iframe of the wanted width (same origin).
# The expression is polled until it returns true: the first call adds the iframe,
# later calls wait {delay} ms, then write the content height into document.title.
MEASURE_JS = (
    "(() => {{ let f = document.getElementById('hl-m');"
    " if (!f) {{ f = document.createElement('iframe'); f.id = 'hl-m';"
    " f.style.cssText = 'position:absolute;left:0;top:0;width:{width}px;height:300px;border:0';"
    " f.src = location.href; window.hlT = Date.now(); document.body.appendChild(f); return false; }}"
    " if (Date.now() - window.hlT < {delay}) return false;"
    " const d = f.contentDocument, w = d.getElementById('inner_wrapper');"
    " const h = Math.max(d.documentElement.scrollHeight,"
    " w ? w.scrollHeight + w.getBoundingClientRect().top : 0);"
    " document.title = 'HLH ' + Math.ceil(h); return true; }})()"
)


def tabs_from_settings(text):
    """Page names in menu order: unique `tab:` values from settings.yaml → layout."""
    tabs = []
    for m in re.finditer(r"^\s+tab:\s*['\"]?([^'\"#\n]+?)['\"]?\s*(?:#.*)?$", text, re.M):
        name = m.group(1).strip()
        if name and name not in tabs:
            tabs.append(name)
    return tabs


def slug(tab):
    """URL fragment Homepage uses for a tab: lower case, spaces → '-'."""
    return re.sub(r"\s+", "-", tab.strip()).lower()


def file_slug(tab):
    """File-name-safe version (no Polish letters)."""
    s = unicodedata.normalize("NFKD", slug(tab).replace("ł", "l"))
    return re.sub(r"[^a-z0-9-]", "", s.encode("ascii", "ignore").decode())


def height_from_pdf(data):
    """Height written by MEASURE_JS into the PDF /Title, or None."""
    m = re.search(rb"/Title\s*\(HLH (\d+)\)", data)
    if m:
        return int(m.group(1))
    m = re.search(rb"/Title\s*<([0-9A-Fa-f]+)>", data)  # UTF-16 hex form
    if m:
        try:
            raw = bytes.fromhex(m.group(1).decode())
            text = raw.decode("utf-16") if raw[:2] in (b"\xfe\xff", b"\xff\xfe") else raw.decode("latin-1")
        except ValueError:
            return None
        t = re.search(r"HLH (\d+)", text)
        return int(t.group(1)) if t else None
    return None


def ssh(cmd, data=None, check=True, host=None):
    host = host or SSH
    r = subprocess.run(host + [cmd], input=data, capture_output=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"ssh {host[-1]}: {cmd[:80]}… → {r.returncode}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def gotenberg(name, route, fields, stdin_field=None, stdin=None):
    """POST a multipart form to Gotenberg inside its container; returns the body."""
    args = []
    for k, v in fields.items():
        args += ["-F", f"{k}={v}"]
    if stdin_field:
        args += ["-F", f"{stdin_field}=<-"]
    cmd = (f"docker exec -i {name} curl -sS --fail-with-body --max-time 120 -o - "
           + " ".join(shlex.quote(a) for a in args)
           + f" http://localhost:3000{route}")
    return ssh(cmd, data=stdin)


def wait_ready(name, url_cmd, what, tries=30):
    for _ in range(tries):
        r = subprocess.run(SSH + [f"docker exec {name} {url_cmd} >/dev/null 2>&1 && echo ok"], capture_output=True)
        if b"ok" in r.stdout:
            return
        subprocess.run(SSH + ["sleep 1"], capture_output=True)
    raise RuntimeError(f"{what} nie wstał w {tries} s")


def start_preview(config_dir, hoststats_dir, tag):
    """Copy this checkout's config to CT 109 and start Homepage + hoststats there from it.

    Everything comes from the live panel in CT 109 (/opt/homepage: .env, hoststats-data, same
    images), on a throwaway Docker network, both containers with --memory (CT 109 has 2 GiB).
    Homepage and hoststats are published on a random-ish port of the CT 109 LAN address so that
    Gotenberg in CT 101 reaches them over the LAN; nothing depends on a Docker network in CT 101.
    Returns (name, hs, net, tmp, base_url); name/hs/net/tmp are for cleanup.
    """
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for f in sorted(os.listdir(config_dir)):
            tar.add(os.path.join(config_dir, f), arcname=f)
        for f in sorted(os.listdir(hoststats_dir)):  # hoststats.py and its modules, not the tests
            if f.endswith(".py") and not f.startswith("test_"):
                tar.add(os.path.join(hoststats_dir, f), arcname=f"hs/app/{f}")
        mods = os.path.join(hoststats_dir, "dziedziny")  # domain modules (HOM-448)
        for f in sorted(os.listdir(mods)) if os.path.isdir(mods) else []:
            if f.endswith(".py"):
                tar.add(os.path.join(mods, f), arcname=f"hs/app/dziedziny/{f}")
    run = lambda cmd, **kw: ssh(cmd, host=SSH_PANEL, **kw)  # noqa: E731
    tmp = run("d=$(mktemp -d /tmp/hl-podglad.XXXXXX) && tar -x -C \"$d\" && mkdir -p \"$d/logs\" && echo \"$d\"",
              data=buf.getvalue()).decode().strip()
    name, hs, net = f"hl-podglad-{tag}", f"hl-podglad-hs-{tag}", f"hl-podglad-{tag}"
    port = 39000 + int(tag) % 900
    base = f"http://{PANEL_HOST}:{port}"
    hs_url = f"http://{PANEL_HOST}:{port + 1}"
    q = shlex.quote(tmp)
    try:
        run(f"cp -a /opt/homepage/hoststats-data {q}/hs/data"
            f" && sed -i 's#http://hoststats:8080#http://{hs}:8080#g; s#http://{PANEL_HOST}:8080#{hs_url}#g; s#https://lab.home:8080#{hs_url}#g'"
            f" {q}/*.yaml")
        hs_image = run("docker inspect -f '{{.Image}}' hoststats").decode().strip()
        wud = run("docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' hoststats"
                  " | grep -E '^(WUD_URL|HOSTSTATS_[A-Z_]+)=' | grep -v '^HOSTSTATS_PANEL_ORIGIN='").decode().split()
        envs = " ".join(f"-e {shlex.quote(e)}" for e in wud)
        run(f"docker network create {net} >/dev/null")
        run(f"docker run -d --rm --name {hs} --network {net} --memory 128m --security-opt no-new-privileges"
            f" --user 1000:1000 --read-only --env-file /opt/homepage/.env {envs}"
            f" -e HOSTSTATS_PANEL_ORIGIN={base} -p {PANEL_HOST}:{port + 1}:8080"
            f" -v {q}/hs/app:/app:ro -v {q}/hs/data:/data -v /etc/localtime:/etc/localtime:ro"
            f" {hs_image} python -u /app/hoststats.py >/dev/null")
        image = run("docker inspect -f '{{.Image}}' homepage").decode().strip()
        run(f"docker run -d --rm --name {name} --network {net} --memory 384m --security-opt no-new-privileges"
            f" -e PUID=$(id -u) -e PGID=$(id -g) -e HOMEPAGE_ALLOWED_HOSTS={PANEL_HOST}:{port}"
            f" -p {PANEL_HOST}:{port}:3000"
            f" --env-file /opt/homepage/.env -v {q}:/app/config {image} >/dev/null")
        for _ in range(30):
            r = subprocess.run(SSH_PANEL + [f"curl -sf {hs_url}/health >/dev/null && echo ok"], capture_output=True)
            if b"ok" in r.stdout:
                break
            subprocess.run(SSH_PANEL + ["sleep 1"], capture_output=True)
        else:
            raise RuntimeError("Podgląd hoststats nie wstał w 30 s")
    except BaseException:
        # main() only learns the names from the return value, so clean up here on failure.
        cleanup_preview(name, hs, net, tmp)
        raise
    return name, hs, net, tmp, base


def cleanup_preview(name, hs, net, tmp):
    ssh(f"docker rm -f {name} {hs} >/dev/null 2>&1; docker network rm {net} >/dev/null 2>&1;"
        f" rm -rf {shlex.quote(tmp)}", check=False, host=SSH_PANEL)


def load_linear(repo_root):
    """The agent's Linear API client (.ai/platform/engine/pr-flow/kod/linear, HOM-210) as a module."""
    import importlib.machinery
    import importlib.util
    path = os.path.join(repo_root, ".ai/platform/engine/pr-flow/kod/linear")
    loader = importlib.machinery.SourceFileLoader("hl_linear", path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("hl_linear", loader))
    loader.exec_module(mod)
    return mod


def upload_to_linear(files, issue, label, repo_root):
    """Upload images to Linear and post one comment on the issue; returns its URL."""
    import urllib.request
    lin = load_linear(repo_root)
    q = ("mutation($t: String!, $n: String!, $s: Int!) { fileUpload(contentType: $t, filename: $n, size: $s)"
         " { success uploadFile { uploadUrl assetUrl headers { key value } } } }")
    urls = {}
    for f in files:
        data = open(f, "rb").read()
        up = lin.gql(q, {"t": "image/jpeg", "n": os.path.basename(f), "s": len(data)})["fileUpload"]["uploadFile"]
        headers = {h["key"]: h["value"] for h in up["headers"]}
        headers.update({"Content-Type": "image/jpeg", "Cache-Control": "public, max-age=31536000"})
        req = urllib.request.Request(up["uploadUrl"], data=data, method="PUT", headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            if r.status >= 300:
                raise RuntimeError(f"upload {f}: HTTP {r.status}")
        urls[os.path.basename(f)] = up["assetUrl"]
    body = f"**Zrzuty panelu** — {label}\n\n" + markdown(files, urls)
    c = "mutation($i: CommentCreateInput!) { commentCreate(input: $i) { success comment { url } } }"
    return lin.gql(c, {"i": {"issueId": lin._issue_uuid(issue), "body": body}})["commentCreate"]["comment"]["url"]


def markdown(files, urls):
    """One section per page: images side by side are not supported in Linear, so laptop then phone."""
    out = []
    for f in files:
        name = os.path.basename(f)
        page, width = os.path.splitext(name)[0].rsplit("-", 1)
        out.append(f"**{page}** · {width} px\n\n![{page} {width} px]({urls[name]})")
    return "\n\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zrodlo", choices=["panel", "galaz"], default="galaz")  # HOM-621: Gotenberg in CT 101 no longer reaches :3000
    ap.add_argument("--panel", choices=sorted(PANELS), default="admin", help="admin (:3000) albo dom (:3001, HOM-245)")
    ap.add_argument("--strony", help="np. start,ai (domyślnie wszystkie z settings.yaml)")
    ap.add_argument("--szerokosci", default="1440,390")
    ap.add_argument("--wyjscie", help="katalog na pliki (domyślnie ./zrzuty-homepage/<czas>)")
    ap.add_argument("--czekaj", type=int, default=7, help="sekundy na doczytanie kafelków")
    ap.add_argument("--linear", metavar="HOM-xx", help="wyślij zrzuty jako komentarz do zadania w Linear")
    a = ap.parse_args()

    repo_root = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                               check=True).stdout.strip()
    config_dir = os.path.join(repo_root, PANELS[a.panel][0])
    with open(os.path.join(config_dir, "settings.yaml"), encoding="utf-8") as fh:
        tabs = tabs_from_settings(fh.read()) or ["Dom"]  # panel without tabs = one page
    if a.strony:
        wanted = {s.strip().lower() for s in a.strony.split(",")}
        known = {slug(t) for t in tabs} | {t.lower() for t in tabs}
        unknown = sorted(wanted - known)
        if unknown:
            print("Nie ma takich stron: " + ", ".join(unknown) + " (są: " + ", ".join(tabs) + ")",
                  file=sys.stderr)
        tabs = [t for t in tabs if slug(t) in wanted or t.lower() in wanted]
    if not tabs:
        sys.exit("Brak stron do zrzutu (settings.yaml → layout → tab).")
    widths = [int(w) for w in a.szerokosci.split(",")]
    out_dir = a.wyjscie or os.path.join("zrzuty-homepage", dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)

    tag = f"{os.getpid()}"
    shot = f"hl-zrzuty-{tag}"
    preview = None
    files = []
    try:
        image = ssh("docker inspect -f '{{.Config.Image}}' paperless-gotenberg-1 2>/dev/null || true").decode().strip()
        image = image or GOTENBERG_FALLBACK
        ssh(f"docker run -d --rm --name {shot} --memory 768m --security-opt no-new-privileges"
            f" {shlex.quote(image)} >/dev/null")
        base = PANELS[a.panel][1]
        if a.zrodlo == "galaz":
            preview = start_preview(config_dir, os.path.join(repo_root, ".ai/modules/homepage/kod/hoststats"), tag)
            base = preview[4]
        wait_ready(shot, "curl -sf http://localhost:3000/health", "Gotenberg")
        if preview:
            wait_ready(shot, f"curl -sf {base}/", "Podgląd Homepage (z CT 101 po LAN)", tries=60)

        for t in tabs:
            url = f"{base}/#{slug(t)}"
            for w in widths:
                pdf = gotenberg(shot, "/forms/chromium/convert/url", {
                    "url": url, "paperWidth": f"{w / 96:.4f}in", "marginTop": "0", "marginBottom": "0",
                    "marginLeft": "0", "marginRight": "0",
                    }, stdin_field="waitForExpression",
                    stdin=MEASURE_JS.format(width=w, delay=a.czekaj * 1000).encode())
                h = height_from_pdf(pdf)
                if h is None:
                    h = 3000
                    print(f"Uwaga: {url} @ {w}px — nie udało się zmierzyć wysokości, biorę {h} px",
                          file=sys.stderr, flush=True)
                h = min(max(h + 16, 600), MAX_HEIGHT)
                img = gotenberg(shot, "/forms/chromium/screenshot/url", {
                    "url": url, "width": str(w), "height": str(h), "clip": "true",
                    "format": "jpeg", "quality": "75", "waitDelay": f"{a.czekaj}s"})
                if img[:2] != b"\xff\xd8":
                    raise RuntimeError(f"{url} @ {w}px: Gotenberg nie zwrócił obrazu: {img[:200]!r}")
                path = os.path.join(out_dir, f"{file_slug(t)}-{w}.jpg")
                with open(path, "wb") as fh:
                    fh.write(img)
                files.append(path)
                print(f"{path}  ({w}×{h}, {len(img) // 1024} KB)", flush=True)
    finally:
        ssh(f"docker rm -f {shot} >/dev/null 2>&1; true", check=False)
        if preview:
            cleanup_preview(*preview[:4])

    if a.linear:
        branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True,
                                cwd=repo_root).stdout.strip()
        src = f"gałąź {branch}" if a.zrodlo == "galaz" else "działający panel"
        print("Komentarz w Linear:", upload_to_linear(files, a.linear, src, repo_root))


if __name__ == "__main__":
    main()
