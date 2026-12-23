#!/usr/bin/env python3
"""Build the homelab audit map (HOM-415): one self-contained HTML page for the Homepage tile „Audyt”.

Inputs (all from the repo, nothing from hosts):
- .ai/modules/homepage/kod/audyt-budowa/audyt.json   curated audit: areas, workflows, steps (auto/hybrid/manual), gates,
                             lifecycle, mismatches, graph nodes/edges, extra schedules (cron, containers)
- deploy/**/*.timer, *.timer.conf   systemd schedules (OnCalendar, OnUnitActiveSec) -> timeline
- deploy/*/manifest.json, .ai/platform/services/pve-op/kod/policy.toml [apps] stacks   -> coverage: how each part deploys
- .ai/modules/homepage/kod/config/services.yaml   -> coverage: Homepage tile; tile map of „Panel Homepage”
                             (with settings.yaml tabs, kafelki.py, HOM-447)
- .ai/infra/nodes/network/kod/README.md   -> address table (service, host, IP, port, Tailscale)
- .ai/okf/index.md   -> list of OKF cards
- .ai/modules/homepage/kod/audyt-budowa/szablon.html   page template; the data replaces the __DATA__ marker

- .ai/modules/homepage/kod/audyt-budowa/strony.py + strona.html   small pages with Mermaid diagrams (HOM-422): context,
                             containers, dark factory, use cases, schedule, gaps; extra pages from
                             .ai/modules/homepage/kod/audyt-budowa/strony/*.json

Output: .ai/modules/homepage/kod/audyt/index.html (full map) and .ai/modules/homepage/kod/audyt/<page>.html (served by
Homepage from /app/public/audyt, see .ai/modules/homepage/kod/README.md „Audyt”). Mermaid itself is vendored
by .ai/modules/homepage/kod/audyt-budowa/mermaid.py into .ai/modules/homepage/kod/audyt/lib/.

Usage (repo root):
    python3 .ai/modules/homepage/kod/audyt-budowa/buduj.py            # rebuild the page
    python3 .ai/modules/homepage/kod/audyt-budowa/buduj.py --sprawdz  # exit 1 when a committed page or the Mermaid copy is stale
Refresh: edit audyt.json when a workflow changes (same PR as the change), timers and addresses
are read on every build.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import mermaid
import strony
import wdrozenia

ROOT = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
OUT = ROOT / ".ai/modules/homepage/kod/audyt/index.html"
OUT_DIR = OUT.parent
# keys of audyt.json used only by the small pages (HOM-422), kept out of the full map
PAGE_KEYS = ("strony", "kontekst", "kontenery", "maszyny", "fabryka", "przypadki")
DAYS = {"Mon": 0, "Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6}
DAY_PL = ["pon", "wt", "śr", "czw", "pt", "sob", "nd"]


def parse_calendar(spec):
    """OnCalendar subset used in deploy/: '[Dow ]*-*-* HH:MM[:SS]' and '*:MM/N'.

    Returns dict(at=[[h, m]], days=[...]|None, every=N|None) or None when unknown."""
    spec = spec.strip()
    m = re.fullmatch(r"\*:(\d+)/(\d+)", spec)
    if m:
        return {"every": int(m.group(2)), "offset": int(m.group(1)), "at": [], "days": None}
    m = re.fullmatch(r"(?:([A-Z][a-z]{2}(?:,[A-Z][a-z]{2})*) )?\*-\*-\* (\d{1,2}):(\d{2})(?::\d{2})?", spec)
    if m:
        days = [DAYS[d] for d in m.group(1).split(",")] if m.group(1) else None
        return {"every": None, "at": [[int(m.group(2)), int(m.group(3))]], "days": days}
    return None


def parse_span(val):
    m = re.fullmatch(r"(\d+)\s*(min|m|h|s)", val.strip())
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2)
    return n * 60 if unit == "h" else (max(n // 60, 1) if unit == "s" else n)


def timer_files():
    """Timer units and drop-ins of every stack folder, in the order the drop-in merge expects."""
    dirs = wdrozenia.katalogi(ROOT).values()
    return [p for pat in ("*.timer", "*.timer.conf", "*-time.conf")
            for p in sorted(f for d in dirs for f in d.glob("**/" + pat))]


def timer_entries(meta):
    """One timeline entry per timer file; *.timer.conf drop-ins override the stock timer."""
    out = []
    for path in timer_files():
        rel = path.relative_to(ROOT).as_posix()
        name = path.name.replace(".timer.conf", ".timer").replace("-time.conf", ".timer")
        cal, every, boot = [], None, None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("OnCalendar="):
                val = line.split("=", 1)[1]
                if val:
                    cal.append(val)
                else:
                    cal = []      # empty OnCalendar= resets the stock value in a drop-in
            elif line.startswith("OnUnitActiveSec="):
                every = parse_span(line.split("=", 1)[1])
            elif line.startswith("OnBootSec="):
                boot = line.split("=", 1)[1]
        info = meta.get(name, {})
        entry = {"id": name, "name": info.get("name", name), "area": info.get("area", "inne"),
                 "kind": info.get("kind", "auto"), "host": info.get("host", "?"), "source": rel,
                 "dur": info.get("dur", 15), "when": ", ".join(cal) or (f"co {every} min" if every else f"po starcie +{boot}" if boot else "?")}
        if every:
            entry.update(every=every, at=[], days=None)
        parsed = [parse_calendar(c) for c in cal]
        if any(p is None for p in parsed):
            entry["unparsed"] = True
        for p in filter(None, parsed):
            if p["every"]:
                entry["every"] = p["every"]
            entry.setdefault("at", [])
            entry["at"] = entry.get("at", []) + p["at"]
            entry["days"] = p["days"]
        out.append(entry)
    # a drop-in (*-time.conf, *.timer.conf) replaces the stock timer of the same name
    merged = {}
    for e in out:
        if e["id"] in merged and not e.get("at") and not e.get("every"):
            continue
        merged[e["id"]] = e
    for e in merged.values():
        e["when"] = describe(e)
    return list(merged.values())


def describe(e):
    if e.get("every"):
        return f"co {e['every']} min"
    times = ", ".join(f"{h:02d}:{m:02d}" for h, m in e.get("at", []))
    if e.get("days"):
        return f"{'/'.join(DAY_PL[d] for d in e['days'])} {times}"
    return f"codziennie {times}" if times else e.get("when", "?")


def app_stacks():
    text = (ROOT / ".ai/platform/services/pve-op/kod/policy.toml").read_text(encoding="utf-8")
    m = re.search(r"\[apps\].*?stacks\s*=\s*\[(.*?)\]", text, re.S)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def deploy_components():
    text = (ROOT / ".ai/platform/services/pve-op/kod/pve-op").read_text(encoding="utf-8")
    comps = []
    for name, d in wdrozenia.katalogi(ROOT).items():
        mf = d / "manifest.json"
        if mf.exists() and "targets" in json.loads(mf.read_text(encoding="utf-8")):
            comps.append(name)
    return comps, text


def coverage(cfg):
    stacks = set(app_stacks())
    comps, _ = deploy_components()
    services = (ROOT / ".ai/modules/homepage/kod/config/services.yaml").read_text(encoding="utf-8").lower()
    rows = []
    for name, d in wdrozenia.katalogi(ROOT).items():
        over = cfg.get(name, {})
        if over.get("skip"):
            continue
        mf = d / "manifest.json"
        ct = "?"
        if mf.exists():
            data = json.loads(mf.read_text(encoding="utf-8"))
            ct = data.get("ct") or ",".join(data.get("targets", [])) or "?"
        if name in stacks:
            how = f"app-deploy (CT {ct})"
        elif name in comps:
            how = f"pve-op deploy ({ct})"
        else:
            how = over.get("deploy", "ręcznie")
        tile = over.get("tile")
        if tile is None:
            keys = [name] + over.get("tile_keys", [])
            tile = any(k.lower() in services for k in keys)
        compose = (d / "docker-compose.yml").exists()
        updates = over.get("updates", "Renovate + WUD" if compose else "—")
        rows.append([name, over.get("what", ""), tile, how, over.get("backup", "vzdump nocny"),
                     updates, over.get("monitoring", "—")])
    return {"head": ["deploy/", "Co to", "Kafelek", "Wdrożenie", "Kopia", "Aktualizacje", "Monitoring"],
            "rows": rows}


def strip_md(cell):
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)
    return cell.replace("`", "").replace("**", "").strip()


def addresses():
    rows, in_table = [], False
    for line in (ROOT / ".ai/infra/nodes/network/kod/README.md").read_text(encoding="utf-8").splitlines():
        if line.startswith("| Usługa | Host"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                break
            cells = [strip_md(c) for c in line.strip().strip("|").split("|")]
            if set(cells[0]) <= set("-: "):
                continue
            name, host, ip, port = (cells + [""] * 4)[:4]
            ts = re.findall(r"Tailscale (?:sidecar|węzeł) ([a-z0-9-]+)", ip)
            rows.append({"name": name, "host": host, "ip": ip, "port": port, "tailscale": ts})
    return rows


def okf_cards():
    cards = []
    for line in (ROOT / ".ai/okf/index.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\* \[([^\]]+)\]\(([^)]+)\) - (.*)", line)
        if m:
            cards.append({"name": m.group(1), "path": m.group(2), "desc": m.group(3)})
    return cards


def commit():
    try:
        return subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h|%cs"],
                              capture_output=True, text=True, check=True).stdout.strip().split("|")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return ["?", "?"]


def build():
    """Return {path: html} for the full map (index.html) and every small page (HOM-422)."""
    data = json.loads((HERE / "audyt.json").read_text(encoding="utf-8"))
    pages_data = {k: data.pop(k) for k in PAGE_KEYS}
    timers = timer_entries(data.pop("timer_meta", {}))
    data["timeline"] = timers + data.pop("timeline_extra", [])
    data["coverage"] = coverage(data.pop("coverage_meta", {}))
    data["addresses"] = addresses()
    data["okf"] = okf_cards()
    area_ids = {a["id"] for a in data["areas"]}
    for t in data["timeline"]:
        if t["area"] not in area_ids:
            raise SystemExit(f"timeline {t['id']}: unknown area {t['area']} (add it to timer_meta)")
    for e in data["edges"]:
        for n in (e["from"], e["to"]):
            if n not in data["nodes"]:
                raise SystemExit(f"edge {e['from']}->{e['to']}: unknown node {n}")
    # the date comes from the audit data, not from the build, so a rebuild without changes is identical
    data["meta"]["commit"] = data["meta"].get("commit", "?")
    page = (HERE / "szablon.html").read_text(encoding="utf-8")
    # one field per line: PRs that regenerate the page then merge instead of colliding on one line (HOM-1723)
    blob = json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")
    out = {OUT: page.replace("__DATA__", blob)}
    small = dict(data, **pages_data)
    meta = {"date": data["meta"]["date"], "mermaid": mermaid.load_pin()["wersja"]}
    template = (HERE / "strona.html").read_text(encoding="utf-8")
    pages = strony.all_pages(small, data["timeline"])
    for name, html in strony.render(pages, meta, template, mermaid.script_tags()).items():
        out[OUT_DIR / name] = html
    return out


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--sprawdz", action="store_true", help="exit 1 when a committed page is stale")
    args = ap.parse_args()
    pages = build()
    if args.sprawdz:
        stale = [p for p, html in pages.items() if not p.exists() or p.read_text(encoding="utf-8") != html]
        orphans = sorted(set(OUT_DIR.glob("*.html")) - set(pages))
        problems = [f"{p.relative_to(ROOT)} is stale: run python3 .ai/modules/homepage/kod/audyt-budowa/buduj.py" for p in stale]
        problems += [f"{p.relative_to(ROOT)} is no longer generated: remove it" for p in orphans]
        problems += mermaid.check(mermaid.load_pin())
        for p in problems:
            print(p, file=sys.stderr)
        if problems:
            return 1
        print(f"audit pages up to date ({len(pages)})")
        return 0
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for path, html in pages.items():
        path.write_text(html, encoding="utf-8")
    print(f"wrote {len(pages)} pages to {OUT_DIR.relative_to(ROOT)}")
    for p in mermaid.check(mermaid.load_pin()):
        print(p, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
