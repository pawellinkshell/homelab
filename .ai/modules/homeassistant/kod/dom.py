#!/usr/bin/env python3
"""Home Assistant rooms and the „Dom” dashboard (HOM-265).

Usage: dom.py [--aqara FILE] COMMAND
  plan                  device → area plan (HA registry + Aqara cloud rooms), changes only
  obszary [--zapisz]    apply the plan through the gate (ha-admin); dry run without --zapisz
  panel [--plik F]      build the dashboard JSON from the live registry (default: print)
  panel --zapisz        build and save it as dashboard „Dom” (dashboard-dom) through the gate

Rules:
- HA areas carry the Aqara room names (Living room, Kitchen, …). An Aqara device goes to its Aqara
  room, matched by serial number (HA serial = Aqara did without the `lumi.` prefix). Aqara room
  "Mobile" is not a place: the room comes from the device name suffix ("… Kitchen").
- Other devices: FIXED_AREAS by name fragment (DIRIGERA: all in the kitchen; washer and dryer
  stand in the hall next to the Aqara outlet "Wall Outlet Washing Machine Hall").
- A device with no physical room (phones, the Aqara scene "Włącz gniazdka", services) stays
  without an area; `plan` lists them.
- Aqara devices also get the Aqara app name as name_by_user, so HA and the Aqara app agree
  (only when the owner has not named the device in HA).
Aqara rooms come from the newest smart-home-inwentarz export (~/smart-home-inwentarz/*/aqara.json,
CT 103 only, never in the repo). Writes go only through .ai/platform/engine/bramka/kod/ha-admin (gate :8206).
"""
import argparse
import glob
import importlib.machinery
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# HOM-1810: the new unit folder first, then scripts/agent
_HA_ADMIN = [os.path.join(HERE, *[".."] * 4, d, "ha-admin") for d in (".ai/platform/engine/bramka/kod", "scripts/agent")]
HA_ADMIN = next((p for p in _HA_ADMIN if os.path.exists(p)), _HA_ADMIN[-1])
INWENTARZ = os.path.expanduser("~/smart-home-inwentarz")

# Aqara room name → HA area_id (areas already exist; "Outdoor" is created on first apply).
ROOMS = {"Living room": "living_room", "Kitchen": "kitchen", "Hall": "hall", "Working room": "working_room",
         "Bedroom": "bedroom", "Bathroom": "bathroom", "Dining room": "dining_room", "Balcony": "balcony",
         "Outdoor": "outdoor"}
NEW_AREAS = {"outdoor": "Outdoor"}
# Polish headings and order of the dashboard sections.
PL = [("living_room", "Salon"), ("kitchen", "Kuchnia"), ("dining_room", "Jadalnia"), ("hall", "Przedpokój"),
      ("working_room", "Pracownia"), ("bedroom", "Sypialnia"), ("bathroom", "Łazienka"),
      ("balcony", "Balkon"), ("outdoor", "Na zewnątrz")]
# Non-Aqara devices without an area, by fragment of manufacturer + name (lower case).
FIXED_AREAS = [("ikea of sweden", "kitchen"), ("samsung dryer", "hall"), ("samsung washer", "hall"),
               ("electrolux", "kitchen"), ("piekarnik", "kitchen"), ("zmywarka", "kitchen")]
# These win over an area the integration set (SmartThings put the washer and dryer in the bathroom).
OVERRIDE_AREAS = [("pralka", "hall"), ("suszarka", "hall")]

DASHBOARD = "dashboard-dom"
ICONS = {"living_room": "mdi:sofa", "kitchen": "mdi:countertop", "dining_room": "mdi:silverware-fork-knife",
         "hall": "mdi:door", "working_room": "mdi:desk", "bedroom": "mdi:bed", "bathroom": "mdi:shower",
         "balcony": "mdi:balcony", "outdoor": "mdi:tree"}
RELAY_MODELS = ("Aqara Single Switch Module T1", "Aqara Light Switch H2 EU", "Aqara Wall Switch EU",
                "Aqara Dual Relay Module T2")
# Appliances („AGD”) shown on their own view: entity_id fragment → tile name.
AGD = [("samsung_washer_da_wm_tp2_20_common_postep", "Pralka"),
       ("samsung_washer_da_wm_tp2_20_common_czas_zakonczenia", "Pralka — koniec"),
       ("samsung_dryer_da_wm_tp2_20_common_postep", "Suszarka"),
       ("samsung_dryer_da_wm_tp2_20_common_czas_zakonczenia", "Suszarka — koniec"),
       ("electrolux_zmywarka_cyclephase", "Zmywarka"),
       ("electrolux_zmywarka_timetoend", "Zmywarka — do końca"),
       ("electrolux_piekarnik_displaytemperaturec", "Piekarnik"),
       ("electrolux_piekarnik_timetoend", "Piekarnik — do końca")]


def load_ha_admin():
    loader = importlib.machinery.SourceFileLoader("ha_admin_cli", HA_ADMIN)
    spec = importlib.util.spec_from_loader("ha_admin_cli", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def newest_aqara(path=None):
    if path:
        return path
    files = sorted(glob.glob(os.path.join(INWENTARZ, "*", "aqara.json")))
    if not files:
        raise SystemExit(f"dom.py: brak eksportu Aqara w {INWENTARZ} (smart-home-inwentarz eksport aqara)")
    return files[-1]


def aqara_rooms(export):
    """serial (lower case) → (HA area_id or None, Aqara device name)."""
    pos = {p["positionId"]: p["positionName"] for p in export.get("positions", [])}
    out = {}
    for d in export.get("devices", []):
        did, name = d.get("did", ""), d.get("deviceName", "")
        serial = did.split(".", 1)[1].lower() if "." in did else did.lower()
        room = pos.get(d.get("positionId") or "")
        if room not in ROOMS:      # "Mobile", default rooms: take the room from the name suffix
            room = next((r for r in ROOMS if name.lower().endswith(" " + r.lower())), None)
        out[serial] = (ROOMS.get(room), name)
    return out


def display_name(d):
    return d.get("name_by_user") or d.get("name") or ""


def plan(devices, rooms):
    """Returns (changes, without_room). change = (device, area_id, new_name or None)."""
    changes, without = [], []
    for d in devices:
        if d.get("entry_type") == "service" or d.get("disabled_by"):
            continue
        name = display_name(d)
        key = f"{d.get('manufacturer') or ''} {name}".lower()
        area, new_name = d.get("area_id"), None
        if d.get("manufacturer") == "Aqara" and (d.get("serial_number") or "").lower() in rooms:
            target, aqara_name = rooms[d["serial_number"].lower()]
            area = target or area
            if not d.get("name_by_user") and aqara_name and aqara_name != d.get("name"):
                new_name = aqara_name
        else:
            area = next((a for frag, a in OVERRIDE_AREAS if frag in key), area)
            if not area:
                area = next((a for frag, a in FIXED_AREAS if frag in key), None)
        if not area:
            without.append(d)
            continue
        if area != d.get("area_id") or new_name:
            changes.append((d, area, new_name))
    return changes, without


def short(name, area_name):
    """Tile name: the Aqara/Hue name without the room suffix ("Wall Outlet Oven Kitchen" → "Wall Outlet Oven")."""
    for suffix in (" " + area_name, " " + area_name.title()):
        if name.endswith(suffix) and len(name) > len(suffix):
            return name[: -len(suffix)]
    return name


def entity_area(e, devices):
    return e.get("area_id") or (devices.get(e.get("device_id")) or {}).get("area_id")


def tile(e, name=None, features=None, small=False):
    t = {"type": "tile", "entity": e["entity_id"]}
    if name:
        t["name"] = name
    if features:
        t["features"] = features
        t["features_position"] = "bottom"
    if small:   # three per row on a phone
        t["vertical"] = True
        t["grid_options"] = {"columns": 4}
    return t


def visible(e):
    return not (e.get("disabled_by") or e.get("hidden_by") or e.get("entity_category"))


def domain(e):
    return e["entity_id"].split(".")[0]


def kind(e, *names):
    return (e.get("original_name") or "") in names


def is_relay(e, devices):
    """Aqara relays and wall switches: they feed the Hue lamps (HOM-357) or appliances (Roomba,
    shoe dryer, fans, mirror heater). Room lights cover them; never a tile of their own."""
    model = (devices.get(e.get("device_id")) or {}).get("model") or ""
    return domain(e) == "light" and model in RELAY_MODELS


def is_room_group(e, devices):
    return (devices.get(e.get("device_id")) or {}).get("model") in ("Room", "Zone")


def classify(ents, devices):
    """Room entities by dashboard group; relays, Hue room groups and noise are dropped."""
    g = {k: [] for k in ("room_light", "lamps", "covers", "climate", "media", "outlets", "sensors", "temps")}
    for e in ents:
        d, plat = domain(e), e.get("platform")
        if is_room_group(e, devices) or is_relay(e, devices):
            continue
        if d == "light":
            g["room_light" if plat == "template" else "lamps"].append(e)
        elif d == "cover":
            g["covers"].append(e)
        elif d == "climate":
            g["climate"].append(e)
        elif d == "media_player":
            g["media"].append(e)
        elif d == "switch" and plat in ("matter", "tuya"):
            g["outlets"].append(e)
        elif d == "binary_sensor" and plat in ("matter", "hue") and kind(e, "Drzwi", "Water leak", "Zajętość", "Ruch"):
            g["sensors"].append(e)
        elif d == "sensor" and plat in ("matter", "hue") and kind(e, "Temperatura", "Wilgotność"):
            g["temps"].append(e)
    return g


def build_dashboard(entities, devices, areas):
    """View „Dom”: one section per room (heading with temperature, room light, blinds, heating);
    the heading opens the room's subview (lamps, blinds, outlets, sensors). View „AGD”: appliances.
    Built-in cards only; the gate refuses anything else (HOM-265)."""
    area_names = {a["area_id"]: a["name"] for a in areas}
    per_area = {}
    for e in entities:
        if visible(e) and entity_area(e, devices):
            per_area.setdefault(entity_area(e, devices), []).append(e)
    overview, rooms = [], []
    for area_id, heading in PL:
        ents = sorted(per_area.get(area_id, []), key=lambda e: e["entity_id"])
        if not ents:
            continue
        area_name = area_names.get(area_id, heading)

        def name_of(e):
            dev = devices.get(e.get("device_id")) or {}
            return short(e.get("name") or display_name(dev) or e.get("original_name") or "", area_name)

        g = classify(ents, devices)
        path = area_id.replace("_", "-")
        badges = [{"type": "entity", "entity": e["entity_id"]} for e in g["temps"]][:4]
        head = {"type": "heading", "heading": heading, "heading_style": "title", "icon": ICONS.get(area_id),
                "tap_action": {"action": "navigate", "navigation_path": f"/{DASHBOARD}/{path}"}}
        if badges:
            head["badges"] = badges
        cards = [head]
        cards += [tile(e, "Światło") for e in g["room_light"]]
        cards += [tile(e, name_of(e), [{"type": "cover-open-close"}]) for e in g["covers"]]
        cards += [tile(e, name_of(e), [{"type": "target-temperature"}]) for e in g["climate"]]
        overview.append({"type": "grid", "cards": cards})

        sections = []
        if g["room_light"] or g["lamps"]:
            sections.append({"type": "grid", "cards": [{"type": "heading", "heading": "Światła"}]
                             + [tile(e, "Światło") for e in g["room_light"]]
                             + [tile(e, name_of(e), [{"type": "light-brightness"}]) for e in g["lamps"]]})
        if g["covers"] or g["climate"] or g["media"]:
            sections.append({"type": "grid", "cards": [{"type": "heading", "heading": "Rolety i urządzenia"}]
                             + [tile(e, name_of(e), [{"type": "cover-open-close"}]) for e in g["covers"]]
                             + [tile(e, name_of(e), [{"type": "target-temperature"}]) for e in g["climate"]]
                             + [tile(e, name_of(e)) for e in g["media"]]})
        if g["outlets"]:
            sections.append({"type": "grid", "cards": [{"type": "heading", "heading": "Gniazdka"}]
                             + [tile(e, name_of(e), small=True) for e in g["outlets"]]})
        if g["sensors"] or g["temps"]:
            sections.append({"type": "grid", "cards": [{"type": "heading", "heading": "Czujniki"}]
                             + [tile(e, name_of(e), small=True) for e in g["sensors"] + g["temps"]]})
        rooms.append({"title": heading, "path": path, "icon": ICONS.get(area_id), "type": "sections",
                      "subview": True, "back_path": f"/{DASHBOARD}/dom", "max_columns": 3,
                      "sections": sections})
    agd = []
    for frag, name in AGD:
        e = next((e for e in entities if visible(e) and e["entity_id"].endswith(frag)), None)
        if e:
            agd.append(tile(e, name))
    views = [{"title": "Dom", "path": "dom", "icon": "mdi:home-outline", "type": "sections",
              "max_columns": 3, "sections": overview}]
    if agd:
        views.append({"title": "AGD", "path": "agd", "icon": "mdi:washing-machine", "type": "sections",
                      "max_columns": 2, "sections": [{"type": "grid", "cards": [
                          {"type": "heading", "heading": "AGD", "heading_style": "title"}] + agd}]})
    for v in views + rooms:
        for s in v["sections"]:
            for c in s["cards"]:
                if c.get("icon") is None:
                    c.pop("icon", None)
    return {"title": "Dom", "views": views + rooms}


def main(argv=None):
    p = argparse.ArgumentParser(prog="dom.py", description=(__doc__ or "").split("\n")[0])
    p.add_argument("--aqara", help="eksport aqara.json (domyślnie najnowszy z ~/smart-home-inwentarz)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    s = sub.add_parser("obszary")
    s.add_argument("--zapisz", action="store_true")
    s = sub.add_parser("panel")
    s.add_argument("--plik")
    s.add_argument("--zapisz", action="store_true")
    a = p.parse_args(argv)
    ha = load_ha_admin()
    try:
        devs = ha.call({"type": "config/device_registry/list"})
        if a.cmd in ("plan", "obszary"):
            with open(newest_aqara(a.aqara), encoding="utf-8") as f:
                rooms = aqara_rooms(json.load(f))
            changes, without = plan(devs, rooms)
            for d, area, name in changes:
                print(f"{d['id']}\t{d.get('area_id') or '-'} → {area}\t{display_name(d)}"
                      + (f" → „{name}”" if name else ""))
            print(f"zmian: {len(changes)}; bez pomieszczenia: "
                  + ", ".join(sorted(display_name(d) for d in without)), file=sys.stderr)
            if a.cmd == "obszary" and a.zapisz:
                have = {x["area_id"] for x in ha.call({"type": "config/area_registry/list"})}
                for area_id, name in NEW_AREAS.items():
                    if area_id not in have and any(c[1] == area_id for c in changes):
                        res = ha.call({"type": "config/area_registry/create", "name": name})
                        if res.get("area_id") != area_id:
                            raise SystemExit(f"dom.py: HA nadał {res.get('area_id')} zamiast {area_id}")
                for d, area, name in changes:
                    cmd = {"type": "config/device_registry/update", "device_id": d["id"], "area_id": area}
                    if name:
                        cmd["name_by_user"] = name
                    ha.call(cmd)
                print(f"zapisano {len(changes)} urządzeń", file=sys.stderr)
            return 0
        ents = ha.call({"type": "config/entity_registry/list"})
        areas = ha.call({"type": "config/area_registry/list"})
        config = build_dashboard(ents, {d["id"]: d for d in devs}, areas)
        text = json.dumps(config, ensure_ascii=False, indent=1)
        if a.plik:
            with open(a.plik, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        elif not a.zapisz:
            print(text)
        n = sum(len(s["cards"]) for v in config["views"] for s in v["sections"])
        print(f"panel: {len(config['views'])} widoki, {n} kart, {len(text.encode())} B", file=sys.stderr)
        if a.zapisz:
            if not any(d.get("url_path") == DASHBOARD for d in ha.call({"type": "lovelace/dashboards/list"})):
                ha.call({"type": "lovelace/dashboards/create", "url_path": DASHBOARD, "title": "Dom",
                         "icon": "mdi:home-outline", "show_in_sidebar": True, "require_admin": False})
            ha.call({"type": "lovelace/config/save", "url_path": DASHBOARD, "config": config})
            print(f"zapisano panel {DASHBOARD}", file=sys.stderr)
    except ha.Error as e:
        print(f"dom.py: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
