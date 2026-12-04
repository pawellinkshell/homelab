#!/usr/bin/env python3
"""Build the „Wiedza” page: OKF cards from .ai/ as one self-contained HTML file (HOM-453).

    python3 scripts/wiedza/zbuduj.py --out <dir> [--root <repo>] [--sha <git sha>]

Writes <dir>/index.html (graph, reader, filters, stale list; data and JS inline, no CDN)
and <dir>/zdrowie ("ok <sha> <time>", for smoke and Gatus). Standard library only; card
loading, domains and link rules come from scripts/checks/check_okf.py.
"""
import argparse
import datetime as dt
import html
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "checks"))
import check_okf as okf  # noqa: E402

REPO_URL = "https://github.com/pawellinkshell/homelab/blob/main/"
TEMPLATE = os.path.join(HERE, "szablon.html")

# Domain colours (colour-blind friendly palette, Okabe-Ito + grey).
COLOURS = {
    "agent-factory": "#0072B2", "platform": "#E69F00", "foundations": "#009E73",
    "data-continuity": "#CC79A7", "papers-and-money": "#D55E00", "personal-data": "#56B4E9",
    "home": "#F0E442", okf.CROSS_CUTTING: "#999999",
}


# --- Markdown → HTML (the subset the cards use) ---------------------------------------

INLINE_CODE = re.compile(r"`([^`]+)`")
LINK_MD = re.compile(r"\[([^\]]+)\]\(\s*<?([^)\s>]+)>?\s*\)")
BOLD = re.compile(r"\*\*([^*]+)\*\*")
ITALIC = re.compile(r"(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])")


def link_target(where, target, card_ids):
    """(href, card id or None) for a link written in the card file `where`."""
    if target.startswith(okf.ref_mod.OKF):  # okf:<root>/<path> names a tier card by its id (HOM-903)
        cid = target[len(okf.ref_mod.OKF):].split("#", 1)[0]
        if cid in card_ids:
            return "#karta=" + cid, cid
    if okf.SCHEME.match(target):
        return target, None
    path, _, frag = target.partition("#")
    if not path:
        return "#" + frag, None
    repo_path = okf.resolve(where, path)
    cid = okf.card_id(repo_path)
    if cid is None and repo_path.startswith(okf.CARDS_DIR + "/") and repo_path.endswith(".md"):
        cid = repo_path[len(okf.CARDS_DIR) + 1:-3]      # nested folders (decisions/, policies/)
    if cid in card_ids:
        return "#karta=" + cid, cid
    return REPO_URL + repo_path + ("#" + frag if frag else ""), None


def inline(text, where, card_ids):
    codes = []

    def keep(m):
        codes.append("<code>" + html.escape(m.group(1)) + "</code>")
        return f"\x00{len(codes) - 1}\x00"

    text = INLINE_CODE.sub(keep, text)
    links = []

    def link(m):
        href, cid = link_target(where, m.group(2), card_ids)
        label = html.escape(m.group(1))
        attr = f' data-karta="{html.escape(cid)}"' if cid else ' target="_blank" rel="noopener"'
        links.append(f'<a href="{html.escape(href)}"{attr}>{label}</a>')
        return f"\x01{len(links) - 1}\x01"

    text = LINK_MD.sub(link, text)
    text = html.escape(text, quote=False)
    text = BOLD.sub(r"<strong>\1</strong>", text)
    text = ITALIC.sub(r"<em>\1</em>", text)
    text = re.sub(r"\x01(\d+)\x01", lambda m: links[int(m.group(1))], text)
    # inline code may sit inside a link label: restore it after the links
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], text)


def markdown(body, where, card_ids):
    out, lines, i = [], body.split("\n"), 0
    para = []

    def flush():
        if para:
            out.append("<p>" + inline(" ".join(para), where, card_ids) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            flush()
            lang, code = line[3:].strip(), []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                code.append(lines[i])
                i += 1
            cls = f' class="jezyk-{html.escape(lang)}"' if lang else ""
            out.append(f"<pre{cls}><code>" + html.escape("\n".join(code)) + "</code></pre>")
            i += 1
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush()
            n = min(len(m.group(1)) + 1, 6)            # card H1 becomes h2 in the reader
            out.append(f"<h{n}>" + inline(m.group(2), where, card_ids) + f"</h{n}>")
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|\s*$", lines[i + 1]):
            flush()
            rows = [line]
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
            head = "".join("<th>" + inline(c, where, card_ids) + "</th>" for c in cells[0])
            body_rows = "".join("<tr>" + "".join("<td>" + inline(c, where, card_ids) + "</td>"
                                                  for c in r) + "</tr>" for r in cells[1:])
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body_rows}</tbody></table>")
            continue
        if re.match(r"^\s*([-*]|\d+\.)\s+", line):
            flush()
            i = _list(lines, i, out, where, card_ids)
            continue
        if not line.strip():
            flush()
        else:
            para.append(line.strip())
        i += 1
    flush()
    return "\n".join(out)


def _list(lines, i, out, where, card_ids):
    """Nested lists by indentation; returns the index after the list."""
    stack = []      # (indent, tag)
    item_open = []
    while i < len(lines):
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", lines[i])
        if not m:
            if lines[i].strip() and lines[i].startswith("  ") and item_open:
                out.append(" " + inline(lines[i].strip(), where, card_ids))
                i += 1
                continue
            break
        ind, tag = len(m.group(1)), ("ol" if m.group(2)[0].isdigit() else "ul")
        while stack and ind < stack[-1][0]:
            out.append("</li></" + stack.pop()[1] + ">")
            item_open.pop()
        if not stack or ind > stack[-1][0]:
            out.append(f"<{tag}>")
            stack.append((ind, tag))
            item_open.append(False)
        elif item_open[-1]:
            out.append("</li>")
        out.append("<li>" + inline(m.group(3), where, card_ids))
        item_open[-1] = True
        i += 1
    while stack:
        out.append("</li></" + stack.pop()[1] + ">")
    return i


# --- Cards → data ----------------------------------------------------------------------

def card_path(cid):
    if cid.startswith(okf.SERVICE_PREFIX) or okf.tier_id(cid):  # tier cards: .ai/<root>/.../card.md (HOM-903)
        return okf.card_file(cid)
    return f"{okf.CARDS_DIR}/{cid}.md"


def trust(fm):
    if fm.get("status") == "deprecated":
        return "deprecated"
    one = {"x": (fm, 0, None)}
    return "verified" if okf.trust_tiers(one)["verified"] else "unverified"


def domain_names(root):
    names = {okf.CROSS_CUTTING: "Przekrojowe"}
    ddir = os.path.join(root, okf.DOMAINS_DIR)
    for name in sorted(os.listdir(ddir)) if os.path.isdir(ddir) else []:
        if name.endswith(".yaml"):
            try:
                data = okf.miniyaml.load(os.path.join(ddir, name)) or {}
            except ValueError:
                continue
            if isinstance(data, dict) and not data.get("parent"):
                names[name[:-5]] = str(data.get("name_pl") or name[:-5])
    return names


def build_data(root, now):
    cards = okf.load_cards(root)
    sections = okf.domain_sections(root)
    ids = set(cards)
    nodes, edges = [], []
    for cid, (fm, _, err) in sorted(cards.items()):
        if err or fm is None:
            continue
        where = card_path(cid)
        with open(os.path.join(root, where), encoding="utf-8") as f:
            _, body, _ = okf.split_frontmatter(f.read())
        dom = sections.get(str(fm.get("domain") or ""), okf.CROSS_CUTTING)
        stale = okf.parse_instant(str(fm.get("stale_after") or ""))
        title = fm.get("title") or next((l[2:].strip() for l in body.split("\n")
                                         if l.startswith("# ")), cid)
        gen = fm.get("generated") if isinstance(fm.get("generated"), dict) else {}
        nodes.append({
            "id": cid, "tytul": str(title), "opis": str(fm.get("description") or ""),
            "typ": str(fm.get("type") or ""), "domena": dom, "zaufanie": trust(fm),
            "przeterminowana": bool(stale and stale < now),
            "waznosc": stale.strftime("%Y-%m-%d") if stale else "",
            "wygenerowano": str(gen.get("at") or "")[:10], "plik": where,
            "html": markdown(body, where, ids),
        })
        seen = set()
        if fm.get("domain") != okf.CROSS_CUTTING:
            for target in okf.LINK.findall(re.sub(r"`[^`]*`", "", body)):
                _, other = link_target(where, target, ids)
                if other and other != cid and other not in seen:
                    seen.add(other)
                    edges.append({"z": cid, "do": other, "rodzaj": "link"})
        sup = fm.get("superseded_by")
        for target in (sup if isinstance(sup, list) else [sup] if sup else []):
            t = str(target)
            other = t if t in ids else link_target(where, t, ids)[1]
            if other:
                edges.append({"z": cid, "do": other, "rodzaj": "zastapiona"})
    names = domain_names(root)
    domains = [{"id": d, "nazwa": names.get(d, d), "kolor": COLOURS.get(d, "#777777")}
               for d in sorted({n["domena"] for n in nodes}, key=lambda d: (d == okf.CROSS_CUTTING, d))]
    return {"karty": nodes, "krawedzie": edges, "domeny": domains}


def render(data, sha, now):
    with open(TEMPLATE, encoding="utf-8") as f:
        page = f.read()
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    stamp = now.strftime("%Y-%m-%d %H:%M UTC")
    # card data last, so tokens inside cards are never replaced
    return (page.replace("__SHA__", html.escape(sha[:7] or "?"))
                .replace("__CZAS__", stamp)
                .replace("__DANE__", blob))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--root", default=okf.ROOT)
    ap.add_argument("--sha", default="")
    args = ap.parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    data = build_data(os.path.abspath(args.root), now)
    os.makedirs(args.out, exist_ok=True)
    tmp = os.path.join(args.out, ".index.html.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(render(data, args.sha, now))
    os.replace(tmp, os.path.join(args.out, "index.html"))
    with open(os.path.join(args.out, "zdrowie"), "w", encoding="utf-8") as f:
        f.write(f"ok {args.sha[:7] or '?'} {now.isoformat().replace('+00:00', 'Z')} "
                f"karty={len(data['karty'])}\n")
    print(f"wiedza: {len(data['karty'])} kart, {len(data['krawedzie'])} krawędzi → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
