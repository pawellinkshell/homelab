#!/usr/bin/env python3
"""Generate and check .ai/okf/index.md from the front matter of the cards of every root (HOM-1113).

Cards come from check_okf.load_cards(): .ai/okf/*.md and the roots .ai/infra, .ai/platform, .ai/domains, .ai/modules. Memory cards (decisions/,
policies/) stay in their own folder index. A card's section is its `domain`, else (a module card)
the domain whose wiring.yaml lists it in `modules:` (HOM-2008), else its `parent` when that is a known domain, else the `domain` of the agent.yaml beside a platform agent card, else its parent card's section;
anything else fails.

  python3 .ai/platform/engine/okf/kod/indeks.py            check: index.md equals the output (exit 1 otherwise)
  python3 .ai/platform/engine/okf/kod/indeks.py --write    regenerate .ai/okf/index.md

Stdlib only, like check_okf.py.
"""
import difflib
import os
import posixpath
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(HERE, "..", ".."))
sys.path[:0] = [str(_REPO / ".ai/platform/engine/checks/kod"), HERE]
import check_okf as okf  # noqa: E402
import miniyaml  # noqa: E402

ROOT = okf.ROOT
INDEX = f"{okf.CARDS_DIR}/index.md"
FIX = "(run: python3 .ai/platform/engine/okf/kod/indeks.py --write)"
# today's section order; a domain file outside it fails instead of landing in a guessed place
ORDER = ("cross-cutting", "agent-factory", "platform", "foundations", "data-continuity",
         "papers-and-money", "personal-data", "home")
FIRST = "quickstart"  # first card of Cross-cutting: the entry point

PREAMBLE = f"""# OKF cards

Format: [okf-format.md](../okf-format.md) (OKF v0.3, bundle root `.ai/`, see [.ai/index.md](../index.md)). Start with [quickstart](quickstart.md) (task → card), then read only the cards the task touches.

Generated from the cards' front matter by `.ai/platform/engine/okf/kod/indeks.py` (HOM-1113); do not edit by hand {FIX}. Sections follow the 7 domains of the event storming (`.ai/domains/<d>/domena.yaml`, HOM-439): a card is listed under its `domain`, a module card under its `parent` domain. Cards of `.ai/infra`, `.ai/platform`, `.ai/domains` and `.ai/modules` are listed with their path.
"""

MEMORY = """## Agent memory

Owner decisions and durable agent rules (HOM-452), class C. Search them with `okf search "<words>" .ai` or MCP `okf_search` (card [agent-memory](agent-memory.md)). The cards that apply are listed in [platform decisions](../platform/decisions/index.md) and [platform policies](../platform/policies/index.md); the two folders below hold pointer cards to them (HOM-1029).
"""
MEMORY_ROWS = (
    ("decisions", "owner decisions (`type: Decision`): event storming 2026-11-20, merge settings, "
                  "AI from the subscription, review limit, language, models"),
    ("policies", "durable agent rules (`type: Policy`): owner asks, session lifecycle, PR loop, "
                 "host safety, new service, Linear"),
)


def headings(root):
    """{section domain: `## ` heading} from name_pl of .ai/domains/<d>/domena.yaml."""
    out = {okf.CROSS_CUTTING: "## Cross-cutting"}
    for dom in set(okf.domain_sections(root).values()) - {okf.CROSS_CUTTING}:
        data = miniyaml.load(os.path.join(root, okf.DOMAINS_DIR, dom, okf.DOMAIN_FILE)) or {}
        out[dom] = f"## {data.get('name_pl') or dom} (`{dom}`)"
    return out


def label(cid, fm):
    name = cid.rsplit("/", 1)[-1] if okf.tier_id(cid) else cid
    if cid.endswith("/agent"):  # platform/services/<s>/agent is the card of <s>
        name = cid.split("/")[-2]
    return f"{name} (moved)" if fm.get("status") == "deprecated" else name


def agent_domain(cid, root):
    """`domain` of the agent.yaml next to a platform agent card (those cards carry no domain), or None."""
    path = os.path.join(root, posixpath.dirname(okf.card_file(cid)), "agent.yaml")
    if not os.path.exists(path):
        return None
    try:
        return (miniyaml.load(path) or {}).get("domain")
    except (ValueError, AttributeError):
        return None


def section_of(cid, cards, sections, root, owner, seen=()):
    """`owner` = {module: domain} from the domains' wiring.yaml."""
    fm = cards[cid][0]
    if fm.get("domain") in sections:
        return sections[fm["domain"]]
    if cid.startswith("modules/"):
        return sections.get(owner.get(cid.split("/")[1]))
    if not fm.get("parent") and agent_domain(cid, root) in sections:
        return sections[agent_domain(cid, root)]
    parent = str(fm.get("parent") or "")
    if parent in sections:
        return sections[parent]
    if parent in cards and parent not in seen and cards[parent][0]:
        return section_of(parent, cards, sections, root, owner, seen + (cid,))
    return None


def generate(root=ROOT):
    """The index text; raises ValueError naming every card without a section."""
    cards = {c: v for c, v in okf.load_cards(root).items() if not okf.memory_dir(c)}
    sections = okf.domain_sections(root)
    owner = {m: d for d, mods in okf.domain_modules(root).items() for m in mods}
    rows, errors = {}, []
    for cid, (fm, _, err) in sorted(cards.items(), key=lambda kv: (kv[0] != FIRST, kv[0])):
        where = okf.card_file(cid)
        sec = None if err or not fm else section_of(cid, cards, sections, root, owner)
        if sec is None:
            errors.append(f"{where}: {err or 'no domain, no parent that is a known domain, and (a module) in no modules: list of a wiring.yaml'}")
            continue
        link = posixpath.relpath(where, okf.CARDS_DIR)
        desc = " ".join(str(fm.get("description", "")).split())
        row = f"* [{label(cid, fm)}]({link}) - {desc}"
        rows.setdefault(sec, []).append(row)
    heads = headings(root)
    errors += [f"{okf.DOMAINS_DIR}/{d}.yaml: section {d} is not in indeks.ORDER" for d in heads if d not in ORDER]
    if errors:
        raise ValueError("\n".join(errors))
    parts = [PREAMBLE]
    for dom in ORDER:
        if dom in rows or dom == okf.CROSS_CUTTING:
            parts.append(heads[dom] + "\n\n" + "".join(r + "\n" for r in rows.get(dom, [])))
    memory = [f"* [{sub}]({sub}/index.md) - {text}\n" for sub, text in MEMORY_ROWS
              if os.path.exists(os.path.join(root, okf.CARDS_DIR, sub, "index.md"))]
    parts.append(MEMORY + ("\n" + "".join(memory) if memory else ""))
    return "\n".join(parts)


def main(argv=None, root=ROOT):
    argv = sys.argv[1:] if argv is None else argv
    try:
        want = generate(root)
    except ValueError as e:
        for line in str(e).split("\n"):
            print("FAIL " + line)
        return 1
    path = os.path.join(root, INDEX)
    if "--write" in argv:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(want)
        print(f"wrote {INDEX}")
        return 0
    have = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            have = f.read()
    if have == want:
        print(f"OK {INDEX}")
        return 0
    diff = difflib.unified_diff(have.splitlines(), want.splitlines(), INDEX, "generated", lineterm="", n=0)
    for line in list(diff)[:20]:
        print(line)
    print(f"FAIL {INDEX} differs from the cards {FIX}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
