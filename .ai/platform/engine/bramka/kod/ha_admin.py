#!/usr/bin/env python3
"""ha_admin.py: allow-listed Home Assistant admin service of the agent gate (HOM-354).

Runs in CT 108 (container `ha-admin`, docker network only); Caddy :8206 lets in only CT 103 with
the agent token. The agent sends one websocket command of Home Assistant as JSON:

    POST /ha   {"type": "config/area_registry/update", "area_id": "living_room", "aliases": ["salon"]}

The service checks the command against OPERACJE (type and every field), then runs it over the HA
websocket API (ws://192.168.51.11/api/websocket) with the admin token HA_ADMIN_TOKEN, which never
leaves CT 108. Anything else is refused with 403 („Bramka podglądu: …”). Every write and every
refusal lands in /logi/ha-admin.log (JSON lines: op, target, fields; never a token).

Room lights (HOM-357): Hue bulbs sit behind Aqara relays. `bramka/swiatlo_pomieszczenia` builds a
template light helper (HA config flow over REST) from a name and entity lists only; the gate
writes every template and action itself, so the agent never sends free-form actions or Jinja.
On = relays on, wait for the Hue lamps, lamps on; off = relays off (the wall key keeps working).
Brightness (HOM-477): level = mean of the lamps that are on; set_level = power as on, then the
lamps at that brightness. Colour temperature (HOM-651): temperature = mean colour temperature of
the lamps that are on (mireds, as the template light expects), set_temperature = power as on, then
the lamps at that kelvin (and brightness, when HA sends both). Same name again = options flow
update of that entry (ids stay). `bramka/barwa_pomieszczenia` adds a template sensor „Barwa <pokój>”
(K) for Assist: HA's GetLiveContext shows a light's brightness only, never its colour temperature.
`bramka/swiatlo_adaptacyjne` (HOM-652) adds a template switch „Światło adaptacyjne <pokój>”: on =
room light on, then the room's Hue smart scene (the bridge changes colour over the day); state =
the scene's is_active (Hue stops it on any manual change); off = lamps frozen at their colour.
Deleting is limited to template entries whose title starts with ROOM_PREFIX or COLOR_PREFIX.

Areas and the „Dom” dashboard (HOM-265): new area by name, device area and name_by_user, and one
Lovelace dashboard (`dashboard-dom`). Its config is checked recursively (safe_dashboard): built-in
card types without iframe/webpage, no service calls, URLs, confirmations or Jinja; tap actions
only more-info/toggle/navigate/none. The log keeps only the sha256 and size of a saved config.

ASUS strip (HOM-602): `bramka/listwa_asus` writes one fixed automation (id ASUS_LISTWA_ID): a
local-only POST webhook plus 01:45 switch the Aqara plug ASUS_LISTWA_PLUG on. The webhook id is
ASUS_LISTWA_WEBHOOK unless the agent sends another (rotation); it is not a secret, since it only
switches the strip on from the LAN. The gate builds the rest and logs only the id's sha256 prefix.
The agent cannot pick the entity, the action or the trigger.
HOM-20: the same op also writes ASUS_LISTWA_OFF_ID: a local-only POST webhook (id
ASUS_LISTWA_WYLACZ_WEBHOOK or `webhook_wylacz_id`) that switches the same plug OFF, with a fixed
time condition that refuses it inside the night window 01:40-05:00 (backup and wake). pve calls
it only after the ASUS has been silent for minutes (.ai/platform/services/nightly-backup/kod/listwa-asus-wylacz).

Answers: 200 {"result": …}; 400 bad JSON or value; 401 no agent token; 403 not on the list;
422 HA refused the command ({"error": {"code", "message"}}); 502 HA unreachable or token
rejected; 503 HA_ADMIN_TOKEN empty. GET /zdrowie = "ok" (container health, no HA call).
Stdlib only.
"""
import base64
import hashlib
import hmac
import json
import logging
import logging.handlers
import os
import re
import socket
import struct
import sys
import threading
import time
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MARK = "Bramka podglądu"
HA_HOST = os.environ.get("HA_HOST", "192.168.51.11")
HA_PORT = int(os.environ.get("HA_PORT", "80"))
LOG_PATH = os.environ.get("HA_ADMIN_LOG", "/logi/ha-admin.log")
TIMEOUT = 15
MAX_BODY = 64 * 1024
MAX_MESSAGE = 32 * 1024 * 1024  # entity registry of a large home is a few MiB

ID = re.compile(r"^[a-z0-9_]{1,100}$")
ENTITY_ID = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]{1,200}$")


def is_id(v):
    return isinstance(v, str) and bool(ID.match(v))


def is_entity_id(v):
    return isinstance(v, str) and bool(ENTITY_ID.match(v))


def is_alias(v):
    return isinstance(v, str) and 0 < len(v.strip()) <= 100 and "\n" not in v


def aliases(v):
    return isinstance(v, list) and len(v) <= 30 and all(is_alias(a) for a in v)


def entity_aliases(v):
    # HA keeps null in an entity's alias list for "the entity's own name"; keep it writable.
    return isinstance(v, list) and len(v) <= 30 and all(a is None or is_alias(a) for a in v)


def area_or_none(v):
    return v is None or is_id(v)


def only_conversation(v):
    # Assist only; never the cloud assistants (Alexa, Google).
    return v == ["conversation"]


def entity_ids(v):
    return isinstance(v, list) and 0 < len(v) <= 200 and all(is_entity_id(e) for e in v)


def is_bool(v):
    return isinstance(v, bool)


def name_or_none(v):
    # None = back to the integration's own name.
    return v is None or (is_alias(v) and not set(v) & set("{}%#"))


def light_ids(lo, hi):
    def ok(v):
        return (isinstance(v, list) and lo <= len(v) <= hi and len(set(v)) == len(v)
                and all(is_entity_id(e) and e.startswith("light.") for e in v))
    return ok


def light_target(v):
    # turn_on/turn_off on named light entities (or the gate's adaptive switches, HOM-652) only:
    # no area/device/label targets. The domain must match (check()).
    if not (isinstance(v, dict) and set(v) == {"entity_id"}):
        return False
    ids = v["entity_id"]
    return light_ids(1, 50)(ids) or (isinstance(ids, list) and 0 < len(ids) <= 10 and len(set(ids)) == len(ids)
                                     and all(is_entity_id(e) and e.startswith(ADAPT_SWITCH) for e in ids))


KELVIN = (2000, 6535)   # template light defaults (153–500 mireds); Hue clamps to its own range


def light_data(v):
    # HOM-651: colour temperature (K) and brightness (%) only; nothing else reaches light.turn_on.
    if not (isinstance(v, dict) and v and set(v) <= {"color_temp_kelvin", "brightness_pct"}):
        return False
    k, b = v.get("color_temp_kelvin", KELVIN[0]), v.get("brightness_pct", 1)
    return (type(k) is int and KELVIN[0] <= k <= KELVIN[1]) and (type(b) is int and 1 <= b <= 100)


ROOM_PREFIX = "Światło "
COLOR_PREFIX = "Barwa "                    # HOM-651: colour temperature sensor of a room light
ADAPT_PREFIX = "Światło adaptacyjne "      # HOM-652: adaptive (Hue smart scene) switch of a room
ADAPT_SWITCH = "switch.swiatlo_adaptacyjne_"
ROOM_LIGHT = "light.swiatlo_"
ROOM_MARK = "{# bramka HOM-357: światło pomieszczenia #}"
ENTRY_ID = re.compile(r"^[A-Za-z0-9]{1,64}$")
AUTOMATION_NAME = re.compile(r"^[a-z0-9_]{1,40}$")
AUTOMATIONS_DIR = os.environ.get("AUTOMATYKI_DIR", "/automatyki")


def room_name(v):
    return (isinstance(v, str) and v.startswith(ROOM_PREFIX) and len(v.strip()) > len(ROOM_PREFIX)
            and len(v) <= 60 and "\n" not in v and not set(v) & set("{}%#"))


def helper_name(prefix):
    def ok(v):
        return (isinstance(v, str) and v.startswith(prefix) and len(v.strip()) > len(prefix)
                and len(v) <= 60 and "\n" not in v and not set(v) & set("{}%#"))
    return ok


def room_light_id(v):
    return is_entity_id(v) and v.startswith(ROOM_LIGHT)


def scene_id(v):
    return is_entity_id(v) and v.startswith("scene.")


def is_entry_id(v):
    return isinstance(v, str) and bool(ENTRY_ID.match(v))


DEVICE_ID = re.compile(r"^[0-9a-f]{32}$")
DASHBOARD = "dashboard-dom"   # HOM-265: the only dashboard the gate may create, read and save
SAFE_ACTIONS = {"more-info", "toggle", "navigate", "none"}
ACTION_KEYS = ("tap_action", "hold_action", "double_tap_action", "icon_tap_action", "icon_hold_action",
               "icon_double_tap_action")
BANNED_KEYS = {"perform_action", "service", "service_data", "data", "target", "url", "confirmation"}
CARD_TYPE = re.compile(r"^[a-z]+(-[a-z]+)*$")   # no "custom:…" cards
BANNED_TYPES = {"iframe", "webpage", "markdown"}   # markdown: free links and images


def is_device_id(v):
    return isinstance(v, str) and bool(DEVICE_ID.match(v))


def area_name(v):
    return is_alias(v) and len(v) <= 50 and not set(v) & set("{}%#")


def only_dashboard(v):
    return v == DASHBOARD


def safe_dashboard(v, depth=0):
    """Dashboard config (HOM-265): built-in card types only (no custom, iframe or markdown cards), taps only
    more-info/toggle/navigate/none, no service calls, URLs or templates. A dashboard never acts by
    itself; this keeps a tap on it to what a plain tile does."""
    if depth > 12:
        return False
    if isinstance(v, dict):
        t = v.get("type")
        if t is not None and not (isinstance(t, str) and CARD_TYPE.match(t) and t not in BANNED_TYPES):
            return False
        for k, x in v.items():
            if k in BANNED_KEYS:
                return False
            if k in ACTION_KEYS:
                if not (isinstance(x, dict) and x.get("action") in SAFE_ACTIONS
                        and set(x) <= {"action", "navigation_path"} and safe_dashboard(x, depth + 1)
                        and str(x.get("navigation_path", "/")).startswith("/")):
                    return False
            elif not safe_dashboard(x, depth + 1):
                return False
        return True
    if isinstance(v, list):
        return len(v) <= 500 and all(safe_dashboard(x, depth + 1) for x in v)
    if isinstance(v, str):
        return len(v) <= 300 and "{{" not in v and "{%" not in v
    return v is None or isinstance(v, (bool, int, float))


def dashboard_config(v):
    return isinstance(v, dict) and set(v) <= {"title", "views"} and isinstance(v.get("views"), list) \
        and 0 < len(v["views"]) <= 20 and safe_dashboard(v)


def dashboard_icon(v):
    return isinstance(v, str) and bool(re.match(r"^mdi:[a-z0-9-]{1,60}$", v))


ASUS_LISTWA_ID = "hom602_asus_listwa"
ASUS_LISTWA_WEBHOOK = "asus-listwa-wlacz-hom602-lenovo-wol"   # = LISTWA_ID_DOMYSLNY in wake-pbs-for-backup
ASUS_LISTWA_OFF_ID = "hom020_asus_listwa_wylacz"
ASUS_LISTWA_WYLACZ_WEBHOOK = "asus-listwa-wylacz-hom20-lenovo-po-wylaczeniu"   # = listwa-asus-wylacz
ASUS_LISTWA_OKNO = ("01:40:00", "05:00:00")   # never off here: the night backup and its wake
ASUS_LISTWA_PLUG = "switch.aqara_power_plug_h2_eu_2"   # „ASUS Backup Power Plug RGB”: ASUS + WD12 strip
WEBHOOK_ID = re.compile(r"^[A-Za-z0-9_-]{32,64}$")


def is_webhook_id(v):
    return isinstance(v, str) and bool(WEBHOOK_ID.match(v))


# type → (validators of allowed fields, required fields, write?). Nothing else passes.
OPERACJE = {
    "config/area_registry/list": ({}, (), False),
    "config/device_registry/list": ({}, (), False),
    "config/entity_registry/list": ({}, (), False),
    "homeassistant/expose_entity/list": ({}, (), False),
    "config/area_registry/update": ({"area_id": is_id, "aliases": aliases}, ("area_id", "aliases"), True),
    "get_states": ({}, (), False),
    "config_entries/get": ({"domain": lambda v: v == "template"}, ("domain",), False),
    "config/entity_registry/update": ({"entity_id": is_entity_id, "aliases": entity_aliases,
                                       "area_id": area_or_none, "name": name_or_none},
                                      ("entity_id",), True),
    "call_service": ({"domain": lambda v: v in ("light", "switch"),
                      "service": lambda v: v in ("turn_on", "turn_off"),
                      "target": light_target, "service_data": light_data}, ("domain", "service", "target"), True),
    "bramka/swiatlo_pomieszczenia": ({"nazwa": room_name, "przekazniki": light_ids(1, 4),
                                      "lampy": light_ids(1, 30)}, ("nazwa", "przekazniki", "lampy"), True),
    "bramka/swiatlo_pomieszczenia/usun": ({"entry_id": is_entry_id}, ("entry_id",), True),
    # HOM-651: sensor „Barwa <pokój>” (K) of a room light; HOM-652: „Światło adaptacyjne <pokój>”.
    "bramka/barwa_pomieszczenia": ({"nazwa": helper_name(COLOR_PREFIX), "swiatlo": room_light_id},
                                   ("nazwa", "swiatlo"), True),
    "bramka/swiatlo_adaptacyjne": ({"nazwa": helper_name(ADAPT_PREFIX), "swiatlo": room_light_id,
                                    "scena": scene_id}, ("nazwa", "swiatlo", "scena"), True),
    "bramka/listwa_asus": ({"webhook_id": is_webhook_id, "webhook_wylacz_id": is_webhook_id},
                           (), True),   # HOM-602, HOM-20
    # HOM-265: areas named like Aqara rooms, every device in its room, the „Dom” dashboard.
    "config/area_registry/create": ({"name": area_name}, ("name",), True),
    "config/device_registry/update": ({"device_id": is_device_id, "area_id": area_or_none,
                                       "name_by_user": name_or_none}, ("device_id",), True),
    "lovelace/dashboards/list": ({}, (), False),
    "lovelace/dashboards/create": ({"url_path": only_dashboard, "title": lambda v: v == "Dom",
                                    "icon": dashboard_icon, "show_in_sidebar": is_bool,
                                    "require_admin": lambda v: v is False},
                                   ("url_path", "title"), True),
    "lovelace/config": ({"url_path": only_dashboard}, ("url_path",), False),
    "lovelace/config/save": ({"url_path": only_dashboard, "config": dashboard_config},
                             ("url_path", "config"), True),
    # HOM-421: automations from the repo (.ai/platform/engine/bramka/kod/automatyki/<nazwa>.json); the agent sends a name only.
    "bramka/automatyka": ({"nazwa": lambda v: isinstance(v, str) and bool(AUTOMATION_NAME.match(v))},
                          ("nazwa",), True),
    "homeassistant/expose_entity": ({"assistants": only_conversation, "entity_ids": entity_ids,
                                     "should_expose": is_bool},
                                    ("assistants", "entity_ids", "should_expose"), True),
}
TARGET_FIELDS = ("area_id", "entity_id", "entity_ids", "target", "nazwa", "entry_id", "device_id", "url_path",
                 "name", "swiatlo", "scena")


class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def check(cmd):
    """Validates one command; returns (type, fields, write). Raises Refused."""
    if not isinstance(cmd, dict):
        raise Refused(400, "oczekiwano obiektu JSON z polem type")
    op = cmd.get("type")
    if op not in OPERACJE:
        raise Refused(403, f"operacja {str(op)[:80]!r} poza listą dozwolonych")
    allowed, required, write = OPERACJE[op]
    fields = {k: v for k, v in cmd.items() if k != "type"}
    extra = sorted(set(fields) - set(allowed))
    if extra:
        raise Refused(403, f"{op}: pola {', '.join(e[:40] for e in extra)} niedozwolone")
    missing = [f for f in required if f not in fields]
    if missing:
        raise Refused(400, f"{op}: brak pól {', '.join(missing)}")
    if op == "config/entity_registry/update" and len(fields) < 2:
        raise Refused(400, f"{op}: podaj aliases, area_id lub name")
    if op == "config/device_registry/update" and len(fields) < 2:
        raise Refused(400, f"{op}: podaj area_id lub name_by_user")
    for k, v in fields.items():
        if not allowed[k](v):
            raise Refused(400, f"{op}: niepoprawna wartość pola {k}")
    if op == "bramka/swiatlo_pomieszczenia" and set(fields["przekazniki"]) & set(fields["lampy"]):
        raise Refused(400, f"{op}: encja jednocześnie przekaźnikiem i lampą")
    if op == "call_service":
        if not all(e.startswith(fields["domain"] + ".") for e in fields["target"]["entity_id"]):
            raise Refused(400, f"{op}: encje spoza domeny {fields['domain']}")
        if "service_data" in fields and (fields["domain"], fields["service"]) != ("light", "turn_on"):
            raise Refused(400, f"{op}: service_data tylko dla light.turn_on")
    return op, fields, write


# --- minimal websocket client (RFC 6455, client side, text frames) ---------------------------

class WsError(Exception):
    pass


class Ws:
    GUID = b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

    def __init__(self, host, port, path="/api/websocket", timeout=TIMEOUT):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16))
        req = (f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key.decode()}\r\n"
               "Sec-WebSocket-Version: 13\r\n\r\n").encode()
        self.sock.sendall(req)
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise WsError("HA zamknął połączenie przy otwieraniu WebSocket")
            head += chunk
            if len(head) > 16384:
                raise WsError("za długi nagłówek odpowiedzi HA")
        head, self.buf = head.split(b"\r\n\r\n", 1)
        lines = head.decode("latin-1").split("\r\n")
        if " 101 " not in lines[0] + " ":
            raise WsError(f"HA: {lines[0][:80]}")
        accept = base64.b64encode(hashlib.sha1(key + self.GUID).digest()).decode()
        hdrs = {k.strip().lower(): v.strip() for k, _, v in (ln.partition(":") for ln in lines[1:])}
        if hdrs.get("sec-websocket-accept") != accept:
            raise WsError("HA: zły Sec-WebSocket-Accept")

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WsError("HA zamknął połączenie")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send_frame(self, opcode, payload):
        mask = os.urandom(4)
        n = len(payload)
        if n < 126:
            head = struct.pack("!BB", 0x80 | opcode, 0x80 | n)
        elif n < 65536:
            head = struct.pack("!BBH", 0x80 | opcode, 0x80 | 126, n)
        else:
            head = struct.pack("!BBQ", 0x80 | opcode, 0x80 | 127, n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(head + mask + masked)

    def send(self, obj):
        self._send_frame(0x1, json.dumps(obj).encode())

    def recv(self):
        parts, size = [], 0
        while True:
            b1, b2 = self._read(2)
            fin, opcode, n = b1 & 0x80, b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack("!H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            size += n
            if size > MAX_MESSAGE:
                raise WsError("za duża odpowiedź HA")
            data = self._read(n)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:      # ping
                self._send_frame(0xA, data)
                continue
            if opcode == 0xA:      # pong
                continue
            if opcode == 0x8:
                raise WsError("HA zamknął WebSocket")
            parts.append(data)
            if fin:
                return json.loads(b"".join(parts))

    def close(self):
        try:
            self._send_frame(0x8, b"")
        except OSError:
            pass
        self.sock.close()


def ha_call(token, cmd, host=HA_HOST, port=HA_PORT):
    """One authenticated websocket session, one command. Returns the HA result message."""
    ws = Ws(host, port)
    try:
        if ws.recv().get("type") != "auth_required":
            raise WsError("HA: nie poprosił o uwierzytelnienie")
        ws.send({"type": "auth", "access_token": token})
        auth = ws.recv()
        if auth.get("type") != "auth_ok":
            raise WsError("HA odrzucił token administratora (auth_invalid)")
        ws.send({"id": 1, **cmd})
        while True:
            msg = ws.recv()
            if msg.get("id") == 1 and msg.get("type") == "result":
                return msg
    finally:
        ws.close()


# --- room lights (HOM-357): template light helpers via the HA config flow (REST) -------------

def ha_rest(token, method, path, body=None, host=None, port=None):
    """One REST call to HA with the admin token. Returns (status, parsed JSON or None)."""
    c = http.client.HTTPConnection(host or HA_HOST, port or HA_PORT, timeout=TIMEOUT)
    try:
        data = json.dumps(body).encode() if body is not None else None
        c.request(method, path, body=data, headers={"Authorization": f"Bearer {token}",
                                                    "Content-Type": "application/json"})
        r = c.getresponse()
        raw = r.read(MAX_BODY * 16)
    finally:
        c.close()
    if r.status == 401:
        raise WsError("HA odrzucił token administratora (REST 401)")
    try:
        return r.status, json.loads(raw) if raw else None
    except ValueError:
        return r.status, None


def _lamps_on(lampy, lamp_data=None):
    last = {"action": "light.turn_on", "target": {"entity_id": lampy}, "continue_on_error": True}
    if lamp_data:
        last["data"] = lamp_data
    return last


def _power_then(przekazniki, lampy, lamp_data=None, with_brightness=False):
    """Relays on, wait for the Hue lamps to join, then the lamps on (with lamp_data, e.g. brightness).
    with_brightness: HA runs set_temperature alone when a call carries kelvin and brightness, so the
    brightness goes along when the variable is defined."""
    p, l = json.dumps(przekazniki), json.dumps(lampy)
    last = _lamps_on(lampy, lamp_data)
    if with_brightness:
        last = {"if": [{"condition": "template", "value_template": "{{ brightness is defined }}"}],
                "then": [_lamps_on(lampy, {**lamp_data, "brightness": "{{ brightness }}"})],
                "else": [last]}
    return [
        {"variables": {"bylo_wlaczone": f"{{{{ {p} | reject('is_state', 'on') | list | count == 0 }}}}"}},
        {"action": "light.turn_on", "target": {"entity_id": przekazniki}},
        {"if": [{"condition": "template", "value_template": "{{ not bylo_wlaczone }}"}],
         "then": [{"delay": {"seconds": 2}}]},
        {"wait_template": f"{{{{ {l} | select('is_state', 'unavailable') | list | count == 0 }}}}",
         "timeout": "00:00:30", "continue_on_timeout": True},
        last,
    ]


def room_light_options(nazwa, przekazniki, lampy):
    """Template light options. Entity ids are regex-checked, so json.dumps gives safe Jinja lists."""
    p, l = json.dumps(przekazniki), json.dumps(lampy)
    return {
        "name": nazwa,
        # On while a relay is on and some lamp is not reported off (unavailable = still joining).
        "state": (f"{ROOM_MARK}{{{{ {p} | select('is_state', 'on') | list | count > 0 and "
                  f"{l} | reject('is_state', 'off') | list | count > 0 }}}}"),
        "turn_on": _power_then(przekazniki, lampy),
        # HOM-477: without level/set_level the light is on/off only and HA drops the brightness of
        # „przyciemnij”. Level = mean brightness of the lamps that are on (0 when none).
        "level": (f"{{% set b = {l} | select('is_state', 'on') | map('state_attr', 'brightness') "
                  f"| select('number') | list %}}{{{{ ((b | sum) / (b | count)) | round | int if b else 0 }}}}"),
        "set_level": _power_then(przekazniki, lampy, {"brightness": "{{ brightness }}"}),
        # HOM-651: without temperature/set_temperature HA drops color_temp_kelvin of HassLightSet and
        # still reports success. Template value = mireds (153–500) of the mean kelvin of lamps that are on.
        "temperature": (f"{{% set k = {l} | select('is_state', 'on') | map('state_attr', 'color_temp_kelvin') "
                        f"| select('number') | list %}}{{{{ [153, [(1000000 / ((k | sum) / (k | count))) | round "
                        f"| int, 500] | min] | max if k else None }}}}"),
        "set_temperature": _power_then(przekazniki, lampy, {"color_temp_kelvin": "{{ color_temp_kelvin }}"},
                                       with_brightness=True),
        # Relays only: Hue keeps its own on state, so the wall key lights the lamps again.
        "turn_off": [{"action": "light.turn_off", "target": {"entity_id": przekazniki}}],
    }


def template_entries(token):
    msg = ha_call(token, {"type": "config_entries/get", "domain": "template"})
    if not msg.get("success"):
        raise WsError(f"config_entries/get: {msg.get('error')}")
    return msg.get("result") or []


def template_helper(token, step, title, opts):
    """Config flow template → <step> (light/sensor/switch); an existing entry with that title gets new
    options (options flow, HOM-477), so entity id, area, aliases and Assist exposure stay. HA-like result."""
    own = [e for e in template_entries(token) if e.get("title") == title]
    if own:
        return template_helper_update(token, own[0].get("entry_id"), step, title, opts)
    base = "/api/config/config_entries/flow"
    st, flow = ha_rest(token, "POST", base, {"handler": "template", "show_advanced_options": False})
    if st != 200 or not isinstance(flow, dict) or flow.get("type") != "menu":
        return {"success": False, "error": {"code": "flow", "message": f"start: HTTP {st} {str(flow)[:200]}"}}
    fid = flow.get("flow_id")
    if not ENTRY_ID.match(str(fid)):
        return {"success": False, "error": {"code": "flow", "message": "nieoczekiwany flow_id"}}
    try:
        st, form = ha_rest(token, "POST", f"{base}/{fid}", {"next_step_id": step})
        if st != 200 or not isinstance(form, dict) or form.get("step_id") != step:
            raise WsError(f"menu → {step}: HTTP {st} {str(form)[:200]}")
        st, done = ha_rest(token, "POST", f"{base}/{fid}", {"name": title, **opts})
        if st != 200 or not isinstance(done, dict) or done.get("type") != "create_entry":
            raise WsError(f"formularz {step}: HTTP {st} {str(done)[:300]}")
    except (WsError, OSError) as e:
        ha_rest(token, "DELETE", f"{base}/{fid}")
        return {"success": False, "error": {"code": "flow", "message": str(e)}}
    entry = done.get("result") or {}
    return {"success": True, "result": {"entry_id": entry.get("entry_id"), "title": entry.get("title")}}


def template_helper_update(token, eid, step, title, opts):
    """Options flow of an own template helper: same options as create, without the name."""
    if not ENTRY_ID.match(str(eid)):
        return {"success": False, "error": {"code": "flow", "message": "nieoczekiwany entry_id"}}
    base = "/api/config/config_entries/options/flow"
    st, form = ha_rest(token, "POST", base, {"handler": eid, "show_advanced_options": False})
    if st != 200 or not isinstance(form, dict) or form.get("step_id") != step:
        return {"success": False, "error": {"code": "flow", "message": f"opcje: HTTP {st} {str(form)[:200]}"}}
    fid = form.get("flow_id")
    if not ENTRY_ID.match(str(fid)):
        return {"success": False, "error": {"code": "flow", "message": "nieoczekiwany flow_id"}}
    try:
        st, done = ha_rest(token, "POST", f"{base}/{fid}", opts)
        if st != 200 or not isinstance(done, dict) or done.get("type") != "create_entry":
            raise WsError(f"opcje {step}: HTTP {st} {str(done)[:300]}")
    except (WsError, OSError) as e:
        ha_rest(token, "DELETE", f"{base}/{fid}")
        return {"success": False, "error": {"code": "flow", "message": str(e)}}
    return {"success": True, "result": {"entry_id": eid, "title": title, "zmienione": True}}


def room_light_create(token, fields):
    opts = room_light_options(fields["nazwa"], fields["przekazniki"], fields["lampy"])
    opts.pop("name")
    return template_helper(token, "light", fields["nazwa"], opts)


def color_sensor_options(swiatlo):
    """HOM-651: „Barwa <pokój>” = colour temperature (K) of the room light; unknown while it is off or
    its lamps show a colour instead. Assist reads it through GetLiveContext (state and unit)."""
    e = json.dumps(swiatlo)
    return {"state": (f"{{% set k = state_attr({e}, 'color_temp_kelvin') %}}"
                      f"{{{{ k | round | int if is_state({e}, 'on') and k is number else None }}}}"),
            "unit_of_measurement": "K", "state_class": "measurement"}


def color_sensor_create(token, fields):
    return template_helper(token, "sensor", fields["nazwa"], color_sensor_options(fields["swiatlo"]))


def adaptive_options(swiatlo, scena):
    """HOM-652: on = room light on (relays, lamps), then the Hue smart scene, which the bridge runs.
    State = the room light is on and the scene is active. Off = lamps frozen at their current colour
    temperature (any manual change stops a Hue smart scene)."""
    e, sc = json.dumps(swiatlo), json.dumps(scena)
    return {
        "value_template": f"{{{{ is_state({e}, 'on') and is_state_attr({sc}, 'is_active', true) }}}}",
        "turn_on": [
            {"action": "light.turn_on", "target": {"entity_id": swiatlo}},
            {"action": "scene.turn_on", "target": {"entity_id": scena}},
        ],
        "turn_off": [
            {"if": [{"condition": "template", "value_template":
                     f"{{{{ is_state({e}, 'on') and state_attr({e}, 'color_temp_kelvin') is number }}}}"}],
             "then": [{"action": "light.turn_on", "target": {"entity_id": swiatlo},
                       "data": {"color_temp_kelvin": f"{{{{ state_attr({e}, 'color_temp_kelvin') | int }}}}"}}]},
        ],
    }


def adaptive_create(token, fields):
    """Only a Hue smart scene (state attribute is_active) and an existing room light pass."""
    msg = ha_call(token, {"type": "get_states"})
    if not msg.get("success"):
        return msg
    states = {s.get("entity_id"): s for s in msg.get("result") or [] if isinstance(s, dict)}
    if "is_active" not in ((states.get(fields["scena"]) or {}).get("attributes") or {}):
        return {"success": False, "error": {"code": "not_allowed",
                                            "message": "scena musi być sceną inteligentną Hue (atrybut is_active)"}}
    if fields["swiatlo"] not in states:
        return {"success": False, "error": {"code": "not_found", "message": f"brak {fields['swiatlo']}"}}
    return template_helper(token, "switch", fields["nazwa"], adaptive_options(fields["swiatlo"], fields["scena"]))


def room_light_delete(token, fields):
    eid = fields["entry_id"]
    entry = next((e for e in template_entries(token) if e.get("entry_id") == eid), None)
    if not entry or not str(entry.get("title", "")).startswith((ROOM_PREFIX, COLOR_PREFIX)):
        return {"success": False, "error": {"code": "not_allowed",
                                            "message": f"tylko pomocnik szablonu z tytułem „{ROOM_PREFIX}…” "
                                                       f"lub „{COLOR_PREFIX}…”"}}
    st, res = ha_rest(token, "DELETE", f"/api/config/config_entries/entry/{eid}")
    if st != 200:
        return {"success": False, "error": {"code": "delete", "message": f"HTTP {st} {str(res)[:200]}"}}
    return {"success": True, "result": {"entry_id": eid, "title": entry.get("title"), **(res or {})}}


def automation_deploy(token, fields):
    """Save repo automation <nazwa> (JSON in AUTOMATIONS_DIR) through the HA REST config API.
    An automation with the same alias keeps its id (overwritten), else a new id homelab_<nazwa>."""
    name = fields["nazwa"]
    try:
        with open(os.path.join(AUTOMATIONS_DIR, name + ".json"), encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        return {"success": False, "error": {"code": "not_found", "message": f"brak automatyki {name}: {e}"[:200]}}
    alias = cfg.get("alias") if isinstance(cfg, dict) else None
    if not alias:
        return {"success": False, "error": {"code": "invalid", "message": "plik bez alias"}}
    msg = ha_call(token, {"type": "get_states"})
    if not msg.get("success"):
        return msg
    aid = f"homelab_{name}"
    for s in msg.get("result") or []:
        a = s.get("attributes") or {}
        if str(s.get("entity_id", "")).startswith("automation.") and a.get("friendly_name") == alias and a.get("id"):
            aid = str(a["id"])
            break
    if not re.match(r"^[A-Za-z0-9_]{1,64}$", aid):
        return {"success": False, "error": {"code": "invalid", "message": "nietypowe id automatyki"}}
    st, res = ha_rest(token, "POST", f"/api/config/automation/config/{aid}", cfg)
    if st != 200:
        return {"success": False, "error": {"code": "save", "message": f"HTTP {st} {str(res)[:200]}"}}
    return {"success": True, "result": {"nazwa": name, "id": aid, "alias": alias, **(res or {})}}


LIGHT_ATTRS = ("friendly_name", "brightness", "color_mode", "supported_color_modes", "color_temp_kelvin",
               "min_color_temp_kelvin", "max_color_temp_kelvin")   # HOM-651: colour temperature read-back

# HOM-1471: read-only view of the strip for diagnosis; exact ids, never a pattern
ASUS_LISTWA_ODCZYT = {ASUS_LISTWA_PLUG: (),
                      "automation.asus_wlacz_listwe_przed_wybudzeniem_hom_602": ("last_triggered",),
                      "automation.asus_wylacz_listwe_po_wylaczeniu_asus_a_hom_20": ("last_triggered",)}


def _shown(s):
    """Attributes get_states keeps for an entity; None = entity not shown."""
    eid, a = str(s.get("entity_id", "")), s.get("attributes") or {}
    if eid in ASUS_LISTWA_ODCZYT:
        return ASUS_LISTWA_ODCZYT[eid]
    if eid.startswith("light."):
        return LIGHT_ATTRS
    if eid.startswith("scene.") and "is_active" in a:            # HOM-652: Hue smart scenes
        return ("friendly_name", "is_active", "group_name")
    if eid.startswith("sensor.") and str(a.get("friendly_name") or "").startswith(COLOR_PREFIX):
        return ("friendly_name", "unit_of_measurement")
    if eid.startswith(ADAPT_SWITCH):
        return ("friendly_name",)
    return None


def light_states(states):
    """get_states narrowed to lights, Hue smart scenes, the gate's colour helpers and the ASUS strip:
    other entities carry camera tokens, GPS and the like."""
    out = []
    for s in states or []:
        keep = _shown(s) if isinstance(s, dict) else None
        if keep is None:
            continue
        a = s.get("attributes") or {}
        attrs = {k: a[k] for k in keep if k in a}
        if "friendly_name" in keep:
            attrs["friendly_name"] = a.get("friendly_name")
        out.append({"entity_id": s.get("entity_id"), "state": s.get("state"),
                    "last_changed": s.get("last_changed"), "attributes": attrs})
    return out


def asus_strip_config(webhook_id):
    """The only automation the gate writes (HOM-602); same id again = update."""
    return {
        "id": ASUS_LISTWA_ID,
        "alias": "ASUS – włącz listwę przed wybudzeniem (HOM-602)",
        "description": "Zapisane przez bramkę agenta. Listwa z ASUS-em i WD12 w gniazdku Aqara.",
        "mode": "single",
        "triggers": [
            {"trigger": "webhook", "webhook_id": webhook_id, "allowed_methods": ["POST"], "local_only": True},
            {"trigger": "time", "at": "01:45:00"},
        ],
        "conditions": [],
        "actions": [{"action": "switch.turn_on", "target": {"entity_id": ASUS_LISTWA_PLUG}}],
    }


def asus_strip_off_config(webhook_id):
    """HOM-20: strip OFF by webhook, refused by HA inside the night window (time wraps midnight)."""
    return {
        "id": ASUS_LISTWA_OFF_ID,
        "alias": "ASUS – wyłącz listwę po wyłączeniu ASUS-a (HOM-20)",
        "description": "Zapisane przez bramkę agenta. Lenovo woła je, gdy ASUS milczy od kilku minut; "
                       "nigdy w oknie nocnej kopii 01:40–05:00.",
        "mode": "single",
        "triggers": [
            {"trigger": "webhook", "webhook_id": webhook_id, "allowed_methods": ["POST"], "local_only": True},
        ],
        "conditions": [{"condition": "time", "after": ASUS_LISTWA_OKNO[1], "before": ASUS_LISTWA_OKNO[0]}],
        "actions": [{"action": "switch.turn_off", "target": {"entity_id": ASUS_LISTWA_PLUG}}],
    }


def asus_strip_save(token, fields):
    wid_on = fields.get("webhook_id", ASUS_LISTWA_WEBHOOK)
    wid_off = fields.get("webhook_wylacz_id", ASUS_LISTWA_WYLACZ_WEBHOOK)
    if wid_on == wid_off:
        return {"success": False, "error": {"code": "webhook", "message": "on and off webhook ids must differ"}}
    for aid, config in ((ASUS_LISTWA_ID, asus_strip_config(wid_on)),
                        (ASUS_LISTWA_OFF_ID, asus_strip_off_config(wid_off))):
        st, res = ha_rest(token, "POST", f"/api/config/automation/config/{aid}", config)
        if st != 200:
            return {"success": False, "error": {"code": "automation",
                                                "message": f"{aid}: HTTP {st} {str(res)[:200]}"}}
    return {"success": True, "result": {"automation": [ASUS_LISTWA_ID, ASUS_LISTWA_OFF_ID],
                                        "encja": ASUS_LISTWA_PLUG}}


CUSTOM = {"bramka/swiatlo_pomieszczenia": room_light_create,
          "bramka/swiatlo_pomieszczenia/usun": room_light_delete,
          "bramka/barwa_pomieszczenia": color_sensor_create,
          "bramka/swiatlo_adaptacyjne": adaptive_create,
          "bramka/listwa_asus": asus_strip_save,
          "bramka/automatyka": automation_deploy}


# --- HTTP side ------------------------------------------------------------------------------

LOCK = threading.Lock()   # one HA command at a time: writes stay ordered, HA sees one session
log = logging.getLogger("ha-admin")


def setup_log(path=LOG_PATH):
    log.setLevel(logging.INFO)
    handlers = [logging.StreamHandler(sys.stdout)]   # docker logs of ha-admin
    try:
        handlers.append(logging.handlers.RotatingFileHandler(path, maxBytes=5 * 1024 * 1024, backupCount=5))
    except OSError as e:
        print(f"ha-admin: log {path} niedostępny ({e}); tylko stdout", flush=True)
    for h in handlers:
        h.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(h)


def record(entry):
    entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **entry}
    log.info(json.dumps(entry, ensure_ascii=False))


class Handler(BaseHTTPRequestHandler):
    server_version = "bramka-ha-admin"
    sys_version = ""

    def log_message(self, fmt, *args):  # Caddy logs every request; keep stdout for the audit lines
        pass

    def reply(self, status, obj):
        body = (json.dumps(obj, ensure_ascii=False) if not isinstance(obj, str) else obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json" if not isinstance(obj, str)
                         else "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def refuse(self, status, message):
        self.reply(status, f"{MARK}: {message}")

    def do_GET(self):
        if self.path == "/zdrowie":
            return self.reply(200, "ok")
        self.refuse(404, "tylko POST /ha")

    def do_HEAD(self):
        self.refuse(405, "tylko POST /ha")

    def _other(self):
        self.refuse(405, "tylko POST /ha")

    do_PUT = do_PATCH = do_DELETE = do_OPTIONS = _other

    def do_POST(self):
        if self.path != "/ha":
            return self.refuse(404, "tylko POST /ha")
        agent = os.environ.get("BRAMKA_TOKEN", "")
        got = self.headers.get("Authorization", "")
        if not agent or not hmac.compare_digest(got.encode(), f"Bearer {agent}".encode()):
            return self.refuse(401, "brak tokenu agenta")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if n <= 0 or n > MAX_BODY:
            return self.refuse(400, f"treść JSON 1 B–{MAX_BODY // 1024} KiB")
        try:
            cmd = json.loads(self.rfile.read(n))
        except ValueError:
            return self.refuse(400, "niepoprawny JSON")
        try:
            op, fields, write = check(cmd)
        except Refused as e:
            op = cmd.get("type") if isinstance(cmd, dict) else None
            record({"op": str(op)[:80], "status": e.status, "odmowa": str(e)})
            return self.refuse(e.status, str(e))
        target = {k: fields[k] for k in TARGET_FIELDS if k in fields}
        if op == "lovelace/config/save":   # log the dashboard by hash, not 60 KB of cards
            raw = json.dumps(fields["config"], sort_keys=True).encode()
            fields_log = {"url_path": fields["url_path"], "sha256": hashlib.sha256(raw).hexdigest()[:16],
                          "bajty": len(raw)}
        elif op == "bramka/listwa_asus":   # log only a hash of the webhook id (not a secret; keeps logs short)
            fields_log = {"webhook_sha256": hashlib.sha256(fields.get("webhook_id", ASUS_LISTWA_WEBHOOK).encode()).hexdigest()[:12],
                          "webhook_wylacz_sha256": hashlib.sha256(fields.get("webhook_wylacz_id", ASUS_LISTWA_WYLACZ_WEBHOOK).encode()).hexdigest()[:12]}
        else:
            fields_log = fields
        token = os.environ.get("HA_ADMIN_TOKEN", "")
        if not token:
            return self.refuse(503, "brak danych logowania do usługi (HA_ADMIN_TOKEN)")
        try:
            with LOCK:
                msg = CUSTOM[op](token, fields) if op in CUSTOM else ha_call(token, {"type": op, **fields})
        except (OSError, WsError, ValueError) as e:
            if write:
                record({"op": op, **target, "pola": fields_log, "status": 502, "blad": str(e)[:200]})
            return self.refuse(502, f"Home Assistant: {str(e)[:200]}")
        if not msg.get("success"):
            err = msg.get("error") or {}
            if write:
                record({"op": op, **target, "pola": fields_log, "status": 422, "blad": err})
            return self.reply(422, {"error": err})
        if write:
            record({"op": op, **target, "pola": fields_log, "status": 200})
        result = msg.get("result")
        if op == "get_states":
            result = light_states(result)
        return self.reply(200, {"result": result})


def main():
    setup_log()
    port = int(os.environ.get("PORT", "8080"))
    srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    print(f"ha-admin: :{port} → HA {HA_HOST}:{HA_PORT}, token administratora "
          f"{'ustawiony' if os.environ.get('HA_ADMIN_TOKEN') else 'pusty (503)'}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
