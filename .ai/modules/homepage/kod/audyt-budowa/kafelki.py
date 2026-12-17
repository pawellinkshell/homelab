"""Tile map of the audit page „Panel Homepage” built from the Homepage config (HOM-447).

The first three columns (page, group, tile) and the row order come from
.ai/modules/homepage/kod/config/services.yaml and the `layout` tabs in settings.yaml. The other columns are
curated in .ai/modules/homepage/kod/audyt-budowa/strony/homepage.json under "opisy_kafelkow", keyed "<group> / <tile>".
A tile without a description, or a description without a tile, stops the build, so the page cannot
drift from the panel: buduj.py --sprawdz then fails until homepage.json is updated.

The YAML files are read line by line (no PyYAML in CT 103): a group is `- Name:` at column 0, a tile
is `    - Name:` at column 4, a layout entry is `  Name:` under `layout:` with `    tab: X`.
test_buduj.py checks the result against PyYAML where it is installed (CI).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
SERVICES = ROOT / ".ai/modules/homepage/kod/config/services.yaml"
SETTINGS = ROOT / ".ai/modules/homepage/kod/config/settings.yaml"
SOURCE_KEY = "opisy_kafelkow"

_GROUP = re.compile(r"^- (?P<name>[^#].*?):\s*$")
_TILE = re.compile(r"^    - (?P<name>[^#].*?):\s*$")
_LAYOUT_ENTRY = re.compile(r"^  (?P<name>[^\s#].*?):\s*$")
_TAB = re.compile(r"^    tab:\s*(?P<tab>.+?)\s*$")


def _unquote(name):
    if len(name) > 1 and name[0] == name[-1] and name[0] in "'\"":
        return name[1:-1]
    return name


def tiles(text):
    """[(group, tile)] in panel order."""
    out, group = [], None
    for line in text.splitlines():
        m = _GROUP.match(line)
        if m:
            group = _unquote(m["name"])
            continue
        m = _TILE.match(line)
        if m and group:
            out.append((group, _unquote(m["name"])))
    return out


def tabs(text):
    """{group: tab} from the `layout:` block of settings.yaml."""
    out, inside, entry = {}, False, None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line.startswith(" "):
            inside = line.rstrip() == "layout:"
            entry = None
            continue
        if not inside:
            continue
        m = _LAYOUT_ENTRY.match(line)
        if m:
            entry = _unquote(m["name"])
            continue
        m = _TAB.match(line)
        if m and entry:
            out[entry] = _unquote(m["tab"])
    return out


def key(group, tile):
    return f"{group} / {tile}"


def rows(described, services_text=None, settings_text=None):
    """Table rows [page, group, tile, *description] for every tile, in panel order.

    described: {"<group> / <tile>": [the other columns]}. Raises SystemExit listing every tile
    without a description, every description without a tile and every group without a tab.
    """
    services_text = SERVICES.read_text(encoding="utf-8") if services_text is None else services_text
    settings_text = SETTINGS.read_text(encoding="utf-8") if settings_text is None else settings_text
    found, layout = tiles(services_text), tabs(settings_text)
    keys = [key(g, t) for g, t in found]
    problems = [f"tile „{k}” has no entry in {SOURCE_KEY}" for k in keys if k not in described]
    problems += [f"{SOURCE_KEY}: „{k}” is not a tile in services.yaml" for k in described if k not in keys]
    problems += [f"group „{g}” has no tab in settings.yaml layout" for g in dict.fromkeys(g for g, _ in found)
                 if g not in layout]
    if len(set(keys)) != len(keys):
        problems.append("services.yaml: two tiles share a group and a name")
    if problems:
        raise SystemExit(".ai/modules/homepage/kod/audyt-budowa/strony/homepage.json, tile map (HOM-447):\n  " + "\n  ".join(problems))
    return [[layout[g], g, t, *described[key(g, t)]] for g, t in found]


def fill(page):
    """Replace the "wiersze" of every table in an extra page that names SOURCE_KEY."""
    for table in page.get("tabele", []):
        if SOURCE_KEY in table:
            table["wiersze"] = rows(table.pop(SOURCE_KEY))
    return page
