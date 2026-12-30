#!/usr/bin/env python3
"""Smart home inventory: export everything each hub/cloud knows, then report what works (HOM-267).

Usage: inwentarz.py [--sekrety DIR] [--katalog DIR] COMMAND
  hue-paruj --ip IP            press the Hue Bridge link button, then run (polls 3 min); saves key + cert pin
  dirigera-paruj --ip IP       run, then press the action button on the DIRIGERA hub (polls 3 min)
  aqara-paruj --konto LOGIN    sends a code to the Aqara account; asks for it (hidden) and saves tokens
  roomba-paruj --ip IP --nazwa N   robot on its dock: run, then hold HOME on the robot ~2 s; saves BLID + password
  roomba-dodaj --nazwa N --model M [--sku S] [--firmware F]   manual entry for a robot CT 103 cannot reach
  withings-paruj [--callback URL]  prints the consent link; paste back the address the browser was sent to
  reczne-dodaj --nazwa N --producent P --model M [--aplikacja A] [--polaczenie C]
                               device without any API (e.g. a Bluetooth scale): listed in the report only
  garmin-paruj                 one login (e-mail, password, MFA prompted, never stored); saves tokens only
  eksport [SYSTEM ...]         export every configured system (or the named ones) to KATALOG/<date>/<system>.json
  raport [--wyjscie FILE]      Polish Markdown report from the newest export (stdout by default)
  stan                         which systems are configured (file names only, never values)

Systems and sources (stdlib only; libraries named are the references the API calls follow):
  hue        local CLIP v2, GET /clip/v2/resource (aiohue, openhue spec)       hue-key, hue.pin
  dirigera   local API :8443/v1 (Leggin/dirigera, lpgera/dirigera)            dirigera-token, dirigera.pin
  lg         ThinQ Connect cloud with a PAT (thinq-connect/pythinqconnect)    lg-pat [lg-country]
  electrolux Electrolux Group Developer API (electrolux-group-developer-sdk)  electrolux-api-key, electrolux-refresh-token
  aqara      Aqara Open API v3, query.linkage.* (ha-aqara-devices, opendoc)     aqara-app-id, aqara-key-id, aqara-app-key
  tuya       Tuya IoT OpenAPI, cloud project linked to Smart Life (tinytuya)  tuya-api-key, tuya-api-secret [tuya-region]
  roomba     local MQTT 8883 via roombapy (pinned, venv)                      roomba-<n>-ip, -blid, -haslo, -opis
  withings   Withings Public API, OAuth2 scope user.info: devices only          withings-client-id, -client-secret, -refresh
  garmin     Garmin Connect via garminconnect (pinned, venv): devices only      garmin-tokeny/
  reczne     manual entries, no network                                       reczne-<n>
Roomba and Garmin need the venv VENV (requirements.txt next to this script); when it exists the tool
re-runs itself with the venv Python. Health measurements are never requested or saved.
Secrets: SEKRETY (default ~/.config/homelab/smart-home), dir 700, files 600; never printed.
Hub certificates are self-signed: the SHA-256 of the certificate seen at pairing is pinned and
checked before any request carries the key. Exports: KATALOG (default ~/smart-home-inwentarz),
local keys (Tuya `local_key`) are removed before saving.
"""
import argparse, asyncio, base64, datetime, getpass, hashlib, hmac, http.client, importlib, json, os, re, secrets
import socket, ssl, sys, time, urllib.error, urllib.parse, urllib.request, uuid

SEKRETY = os.path.expanduser("~/.config/homelab/smart-home")
KATALOG = os.path.expanduser("~/smart-home-inwentarz")
VENV = os.path.expanduser("~/.local/share/smart-home-inwentarz/venv")
SYSTEMS = ("hue", "dirigera", "lg", "electrolux", "aqara", "tuya", "roomba", "withings", "garmin", "reczne")
REQUIRED = {"hue": ("hue-key", "hue.pin", "hue-ip"), "dirigera": ("dirigera-token", "dirigera.pin", "dirigera-ip"),
            "lg": ("lg-pat",), "electrolux": ("electrolux-api-key", "electrolux-refresh-token"),
            "aqara": ("aqara-app-id", "aqara-key-id", "aqara-app-key", "aqara-refresh-token"),
            "tuya": ("tuya-api-key", "tuya-api-secret"), "roomba": (),
            "withings": ("withings-client-id", "withings-client-secret", "withings-refresh"),
            "garmin": ("garmin-tokeny/garmin_tokens.json",), "reczne": ()}
SECRET_KEYS = {"local_key", "localKey", "key", "access_token", "refresh_token", "accessToken",
               "refreshToken", "password", "token"}
LG_API_KEY = "v6GFvkweNo7DK7yD3ylIZ9w52aKBU0eJ7wLXkSR3"  # public client key from pythinqconnect
LG_BASE = {"eic": "https://api-eic.lgthinq.com", "aic": "https://api-aic.lgthinq.com",
           "kic": "https://api-kic.lgthinq.com"}
ELX_BASE = "https://api.developer.electrolux.one/api/v1"
AQARA_BASE = {"eu": "https://open-ger.aqara.com/v3.0/open/api", "cn": "https://open-cn.aqara.com/v3.0/open/api",
              "us": "https://open-usa.aqara.com/v3.0/open/api", "kr": "https://open-kr.aqara.com/v3.0/open/api",
              "ru": "https://open-ru.aqara.com/v3.0/open/api", "sg": "https://open-sg.aqara.com/v3.0/open/api"}
TUYA_BASE = {"eu": "https://openapi.tuyaeu.com", "weu": "https://openapi-weaz.tuyaeu.com",
             "us": "https://openapi.tuyaus.com", "cn": "https://openapi.tuyacn.com",
             "in": "https://openapi.tuyain.com"}


class Blad(Exception):
    """Error shown to the user as one Polish line."""


# ---------------------------------------------------------------- secrets

class Sekrety:
    def __init__(self, path):
        self.path = path

    def p(self, name):
        return os.path.join(self.path, name)

    def has(self, name):
        try:
            return os.path.getsize(self.p(name)) > 0
        except OSError:
            return False

    def get(self, name, default=None):
        if not self.has(name):
            if default is not None:
                return default
            raise Blad(f"brak pliku {self.p(name)}")
        with open(self.p(name), encoding="utf-8") as f:
            return f.read().strip()

    def put(self, name, value):
        os.makedirs(self.path, mode=0o700, exist_ok=True)
        os.chmod(self.path, 0o700)
        tmp = self.p(name) + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(value.strip() + "\n")
        os.replace(tmp, self.p(name))

    def configured(self, system):
        if system == "roomba":  # one set of files per robot
            return bool(roomba_names(self))
        if system == "reczne":
            return bool(reczne_names(self))
        return all(self.has(n) for n in REQUIRED[system])


def scrub(obj):
    """Drop secret-looking keys (Tuya local_key, tokens) from an export."""
    if isinstance(obj, dict):
        return {k: scrub(v) for k, v in obj.items() if k not in SECRET_KEYS}
    if isinstance(obj, list):
        return [scrub(v) for v in obj]
    return obj


# ---------------------------------------------------------------- HTTP

def cert_sha256(ip, port):
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # the hash below is compared to the pin before any key is sent
    with socket.create_connection((ip, port), timeout=10) as raw, ctx.wrap_socket(raw) as s:
        return hashlib.sha256(s.getpeercert(binary_form=True)).hexdigest()


def pinned(ip, port, pin, method, path, headers=None, body=None):
    """HTTPS to a hub with a self-signed certificate: request only if the certificate matches the pin."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    conn = http.client.HTTPSConnection(ip, port, timeout=30, context=ctx)
    conn.connect()
    seen = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
    if seen != pin:
        conn.close()
        raise Blad(f"certyfikat {ip}:{port} inny niż przypięty (sparuj ponownie, jeśli hub był resetowany)")
    data = body if body is None or isinstance(body, bytes) else body.encode()
    conn.request(method, path, body=data, headers=headers or {})
    r = conn.getresponse()
    raw = r.read()
    conn.close()
    return r.status, raw


def http_json(method, url, headers=None, body=None, form=False):
    data = None
    h = dict(headers or {})
    if body is not None:
        if form:
            data = urllib.parse.urlencode(body).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise Blad(f"{method} {url.split('?')[0]} → HTTP {e.code}: {e.read()[:200].decode(errors='replace')}")
    return json.loads(raw) if raw else None


def safe(errors, label, fn, default=None):
    """Run one optional export step; record the error instead of stopping the whole export."""
    try:
        return fn()
    except (Blad, OSError, ValueError, KeyError) as e:
        errors.append(f"{label}: {e}")
        return default


# ---------------------------------------------------------------- Hue

def hue_pair(sek, ip, wait=180):
    pin = cert_sha256(ip, 443)
    body = json.dumps({"devicetype": "homelab#inwentarz", "generateclientkey": True})
    print(f"Hue {ip}: naciśnij przycisk na mostku (czekam do {wait // 60} min)…", file=sys.stderr)
    end = time.time() + wait
    while time.time() < end:
        st, raw = pinned(ip, 443, pin, "POST", "/api", {"Content-Type": "application/json"}, body)
        for item in json.loads(raw):
            if "success" in item:
                sek.put("hue-key", item["success"]["username"])
                sek.put("hue.pin", pin)
                sek.put("hue-ip", ip)
                print("Hue: sparowano, klucz zapisany.", file=sys.stderr)
                return
        time.sleep(3)
    raise Blad("Hue: nie naciśnięto przycisku na czas")


def hue_export(sek):
    ip, pin, key = sek.get("hue-ip"), sek.get("hue.pin"), sek.get("hue-key")
    st, raw = pinned(ip, 443, pin, "GET", "/clip/v2/resource", {"hue-application-key": key})
    if st != 200:
        raise Blad(f"Hue: HTTP {st}")
    doc = json.loads(raw)
    out = {"resources": doc.get("data", []), "errors": [e.get("description") for e in doc.get("errors", [])]}
    st, raw = pinned(ip, 443, pin, "GET", "/api/config")
    out["config"] = json.loads(raw) if st == 200 else None
    return out


def hue_normalize(raw):
    res = raw.get("resources", [])
    by_type = {}
    for r in res:
        by_type.setdefault(r.get("type"), []).append(r)
    def owner_map(t, fn):
        return {r["owner"]["rid"]: fn(r) for r in by_type.get(t, []) if r.get("owner")}
    conn = owner_map("zigbee_connectivity", lambda r: r.get("status"))
    conn.update(owner_map("zgp_connectivity", lambda r: r.get("status")))
    conn.update(owner_map("matter", lambda r: "connected"))
    batt = owner_map("device_power", lambda r: (r.get("power_state") or {}).get("battery_level"))
    upd = owner_map("device_software_update", lambda r: r.get("state"))
    room_of, rooms = {}, []
    for kind in ("room", "zone"):
        for g in by_type.get(kind, []):
            name = (g.get("metadata") or {}).get("name")
            rooms.append({"id": g["id"], "nazwa": name, "rodzaj": "strefa" if kind == "zone" else "pokój"})
            if kind == "room":
                for c in g.get("children", []):
                    if c.get("rtype") == "device":
                        room_of[c["rid"]] = name
    service_owner = {}
    devices = []
    for d in by_type.get("device", []):
        for s in d.get("services", []):
            service_owner[s["rid"]] = d["id"]
        pd = d.get("product_data") or {}
        status = conn.get(d["id"])
        devices.append({
            "id": d["id"], "nazwa": (d.get("metadata") or {}).get("name"),
            "typ": pd.get("product_archetype") or (d.get("metadata") or {}).get("archetype"),
            "model": pd.get("product_name") or pd.get("model_id"), "producent": pd.get("manufacturer_name"),
            "firmware": pd.get("software_version"), "pokoj": room_of.get(d["id"]),
            "online": None if status is None else status == "connected",
            "uwagi": None if status in (None, "connected") else status,
            "bateria": batt.get(d["id"]),
            "aktualizacja": None if upd.get(d["id"]) is None else upd[d["id"]] not in ("no_update",),
        })
    group_name = {g["id"]: (g.get("metadata") or {}).get("name") for g in by_type.get("room", []) + by_type.get("zone", [])}
    scenes = [{"id": s["id"], "nazwa": (s.get("metadata") or {}).get("name"),
               "pokoj": group_name.get((s.get("group") or {}).get("rid"))}
              for s in by_type.get("scene", []) + by_type.get("smart_scene", [])]
    scripts = {s["id"]: (s.get("metadata") or {}).get("name") or s.get("description")
               for s in by_type.get("behavior_script", [])}
    autos = []
    for b in by_type.get("behavior_instance", []):
        targets = set()
        for dep in b.get("dependees", []):
            rid = (dep.get("target") or {}).get("rid")
            targets.add(service_owner.get(rid, rid))
        autos.append({"id": b["id"], "nazwa": (b.get("metadata") or {}).get("name"),
                      "wlaczona": b.get("enabled"), "rodzaj": scripts.get(b.get("script_id")),
                      "urzadzenia": sorted(t for t in targets if t), "stan": b.get("status")})
    return {"urzadzenia": devices, "pokoje": rooms, "sceny": scenes, "automatyzacje": autos}


# ---------------------------------------------------------------- IKEA DIRIGERA

def dirigera_pair(sek, ip, wait=180):
    pin = cert_sha256(ip, 8443)
    verifier = "".join(secrets.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
                       for _ in range(128))
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    q = urllib.parse.urlencode({"audience": "homesmart.local", "response_type": "code",
                                "code_challenge": challenge, "code_challenge_method": "S256"})
    st, raw = pinned(ip, 8443, pin, "GET", "/v1/oauth/authorize?" + q)
    if st != 200:
        raise Blad(f"DIRIGERA: authorize HTTP {st}")
    code = json.loads(raw)["code"]
    print(f"DIRIGERA {ip}: naciśnij przycisk akcji na spodzie huba (czekam do {wait // 60} min)…", file=sys.stderr)
    form = urllib.parse.urlencode({"code": code, "name": socket.gethostname(), "grant_type": "authorization_code",
                                   "code_verifier": verifier})
    end = time.time() + wait
    while time.time() < end:
        st, raw = pinned(ip, 8443, pin, "POST", "/v1/oauth/token",
                         {"Content-Type": "application/x-www-form-urlencoded"}, form)
        if st == 200:
            sek.put("dirigera-token", json.loads(raw)["access_token"])
            sek.put("dirigera.pin", pin)
            sek.put("dirigera-ip", ip)
            print("DIRIGERA: sparowano, token zapisany.", file=sys.stderr)
            return
        time.sleep(3)
    raise Blad("DIRIGERA: nie naciśnięto przycisku na czas")


DIRIGERA_PATHS = ("home", "devices", "rooms", "scenes", "device-sets", "hub/status", "users", "music")


def dirigera_export(sek):
    ip, pin, tok = sek.get("dirigera-ip"), sek.get("dirigera.pin"), sek.get("dirigera-token")
    out, errors = {"errors": []}, []
    for p in DIRIGERA_PATHS:
        st, raw = pinned(ip, 8443, pin, "GET", "/v1/" + p, {"Authorization": "Bearer " + tok})
        if st == 200:
            out[p] = json.loads(raw)
        else:
            out["errors"].append(f"/v1/{p}: HTTP {st}")
    if "devices" not in out and isinstance(out.get("home"), dict):
        out["devices"] = out["home"].get("devices", [])
    return out


def dirigera_normalize(raw):
    devices = []
    for d in raw.get("devices") or []:
        a = d.get("attributes") or {}
        ota = a.get("otaStatus") or a.get("otaState")
        devices.append({
            "id": d.get("id"), "nazwa": a.get("customName") or a.get("model"),
            "typ": d.get("deviceType") or d.get("type"), "model": a.get("model"),
            "producent": a.get("manufacturer"), "firmware": a.get("firmwareVersion"),
            "pokoj": (d.get("room") or {}).get("name"), "online": d.get("isReachable"),
            "bateria": a.get("batteryPercentage"),
            "aktualizacja": None if ota is None else ota not in ("upToDate", "readyToCheck"),
            "uwagi": None,
        })
    rooms = [{"id": r.get("id"), "nazwa": r.get("name"), "rodzaj": "pokój"} for r in raw.get("rooms") or []]
    scenes, autos = [], []
    for s in raw.get("scenes") or []:
        info = s.get("info") or {}
        trig = [t.get("type") for t in s.get("triggers") or []]
        targets = sorted({a.get("deviceId") or a.get("id") for a in s.get("actions") or []} - {None})
        for t in s.get("triggers") or []:
            dev = (t.get("trigger") or {}).get("deviceId") or t.get("deviceId")
            if dev:
                targets.append(dev)
        if any(t not in ("app", None) for t in trig):
            autos.append({"id": s.get("id"), "nazwa": info.get("name"), "wlaczona": s.get("enabled", True),
                          "rodzaj": ", ".join(t for t in trig if t), "urzadzenia": sorted(set(targets)),
                          "stan": None})
        else:
            scenes.append({"id": s.get("id"), "nazwa": info.get("name"), "pokoj": None})
    return {"urzadzenia": devices, "pokoje": rooms, "sceny": scenes, "automatyzacje": autos}


# ---------------------------------------------------------------- LG ThinQ Connect

def lg_headers(sek):
    return {"Authorization": "Bearer " + sek.get("lg-pat"), "x-country": sek.get("lg-country", "PL"),
            "x-message-id": base64.urlsafe_b64encode(uuid.uuid4().bytes).decode().rstrip("="),
            "x-client-id": sek.get("lg-client-id", "homelab-inwentarz-" + socket.gethostname()),
            "x-api-key": LG_API_KEY, "x-service-phase": "OP"}


def lg_export(sek):
    base = LG_BASE[sek.get("lg-region", "eic")]
    devs = http_json("GET", base + "/devices", lg_headers(sek)).get("response") or []
    out = {"devices": devs, "profile": {}, "state": {}, "errors": []}
    for d in devs:
        did = d.get("deviceId")
        out["profile"][did] = safe(out["errors"], f"profil {did}",
                                   lambda: http_json("GET", f"{base}/devices/{did}/profile", lg_headers(sek)).get("response"))
        out["state"][did] = safe(out["errors"], f"stan {did}",
                                 lambda: http_json("GET", f"{base}/devices/{did}/state", lg_headers(sek)).get("response"))
    return out


def lg_normalize(raw):
    devices = []
    for d in raw.get("devices", []):
        info, did = d.get("deviceInfo") or {}, d.get("deviceId")
        state = (raw.get("state") or {}).get(did)
        devices.append({"id": did, "nazwa": info.get("alias"), "typ": info.get("deviceType"),
                        "model": info.get("modelName"), "producent": "LG", "firmware": None, "pokoj": None,
                        "online": None if state is None else True, "bateria": None, "aktualizacja": None,
                        "uwagi": None if state is not None else "brak stanu z chmury (wyłączone albo offline)"})
    return {"urzadzenia": devices, "pokoje": [], "sceny": [], "automatyzacje": []}


# ---------------------------------------------------------------- Electrolux

def electrolux_token(sek):
    r = http_json("POST", ELX_BASE + "/token/refresh", {"x-api-key": sek.get("electrolux-api-key")},  # SDK 0.7.0
                  {"refreshToken": sek.get("electrolux-refresh-token")})
    if r.get("refreshToken"):
        sek.put("electrolux-refresh-token", r["refreshToken"])  # the old one stops working
    return r["accessToken"]


def electrolux_export(sek):
    h = {"x-api-key": sek.get("electrolux-api-key"), "Authorization": "Bearer " + electrolux_token(sek)}
    apps = http_json("GET", ELX_BASE + "/appliances", h) or []
    out = {"appliances": apps, "info": {}, "state": {}, "errors": []}
    for a in apps:
        aid = a.get("applianceId")
        out["info"][aid] = safe(out["errors"], f"info {aid}", lambda: http_json("GET", f"{ELX_BASE}/appliances/{aid}/info", h))
        out["state"][aid] = safe(out["errors"], f"stan {aid}", lambda: http_json("GET", f"{ELX_BASE}/appliances/{aid}/state", h))
    return out


def electrolux_normalize(raw):
    devices = []
    for a in raw.get("appliances", []):
        aid = a.get("applianceId")
        info = ((raw.get("info") or {}).get(aid) or {}).get("applianceInfo") or {}
        state = (raw.get("state") or {}).get(aid) or {}
        cs = state.get("connectionState") or state.get("connectivityState")
        devices.append({"id": aid, "nazwa": a.get("applianceName"), "typ": a.get("applianceType") or info.get("deviceType"),
                        "model": info.get("model") or info.get("pnc"), "producent": info.get("brand") or "Electrolux",
                        "firmware": None, "pokoj": None,
                        "online": None if cs is None else str(cs).lower() == "connected",
                        "bateria": None, "aktualizacja": None, "uwagi": None if cs in (None, "connected", "Connected") else cs})
    return {"urzadzenia": devices, "pokoje": [], "sceny": [], "automatyzacje": []}


# ---------------------------------------------------------------- Aqara Open API v3

def aqara_sign(token, app_id, key_id, nonce, ts, app_key):
    parts = (f"Accesstoken={token}&" if token else "") + f"Appid={app_id}&Keyid={key_id}&Nonce={nonce}&Time={ts}"
    return hashlib.md5((parts + app_key).lower().encode()).hexdigest()


AQARA_RETRY = (2, 5, 10, 20, 40)  # seconds; the Open API answers code 429 when the detail calls run too fast
AQARA_GIVE_UP = 5  # detail calls in a row still at 429 after all retries: the quota is gone, stop


def aqara_call(sek, intent, data, token=None, retry=AQARA_RETRY):
    app_id, key_id, app_key = sek.get("aqara-app-id"), sek.get("aqara-key-id"), sek.get("aqara-app-key")
    for wait in list(retry) + [None]:
        nonce, ts = secrets.token_hex(8), str(int(time.time() * 1000))
        h = {"Appid": app_id, "Keyid": key_id, "Nonce": nonce, "Time": ts, "Lang": "en",
             "Sign": aqara_sign(token, app_id, key_id, nonce, ts, app_key)}
        if token:
            h["Accesstoken"] = token
        r = http_json("POST", AQARA_BASE[sek.get("aqara-region", "eu")], h, {"intent": intent, "data": data})
        if r.get("code") != 429 or wait is None:
            break
        time.sleep(wait)
    if r.get("code") != 0:
        raise Blad(f"Aqara {intent}: kod {r.get('code')} {r.get('message') or r.get('msgDetails') or ''}")
    return r.get("result")


def aqara_pair(sek, account):
    aqara_call(sek, "config.auth.getAuthCode",
               {"account": account, "accountType": 0, "accessTokenValidity": "7d"})
    code = getpass.getpass("Kod z e-maila/SMS-a od Aqary (nie będzie widoczny): ").strip()
    r = aqara_call(sek, "config.auth.getToken", {"authCode": code, "account": account, "accountType": 0})
    sek.put("aqara-refresh-token", r["refreshToken"])
    print("Aqara: tokeny zapisane.", file=sys.stderr)


def aqara_token(sek):
    r = aqara_call(sek, "config.auth.refreshToken", {"refreshToken": sek.get("aqara-refresh-token")})
    sek.put("aqara-refresh-token", r["refreshToken"])
    return r["accessToken"]


def aqara_pages(sek, tok, intent, data, size=100, pause=0.25):
    out, page = [], 1
    while True:
        r = aqara_call(sek, intent, dict(data, pageNum=page, pageSize=size), tok) or {}
        rows = r.get("data") or []
        out += rows
        if not rows or len(out) >= int(r.get("totalCount") or 0):
            return out
        page += 1
        time.sleep(pause)


def aqara_export(sek):
    tok = aqara_token(sek)
    out = {"errors": []}
    positions, todo = [], [""]
    while todo:  # positions are a tree: home → floors → rooms
        parent = todo.pop()
        kids = safe(out["errors"], f"pozycje {parent or 'korzeń'}",
                    lambda: aqara_pages(sek, tok, "query.position.info", {"parentPositionId": parent}), [])
        positions += kids
        todo += [k["positionId"] for k in kids if k.get("positionId")]
    out["positions"] = positions
    out["devices"] = aqara_pages(sek, tok, "query.device.info", {})
    out["scenes"], out["automations"] = [], []
    for p in positions:
        pid = p.get("positionId")
        out["scenes"] += [dict(s, positionId=s.get("positionId", pid)) for s in safe(
            out["errors"], f"sceny {pid}", lambda: aqara_pages(sek, tok, "query.scene.listByPositionId", {"positionId": pid}), [])]
        out["automations"] += [dict(a, positionId=a.get("positionId", pid)) for a in safe(
            out["errors"], f"automatyzacje {pid}", lambda: aqara_pages(sek, tok, "query.linkage.listByPositionId", {"positionId": pid}), [])]
    out["scene_detail"], out["automation_detail"] = {}, {}
    # which devices each scene drives (HOM-11: HA must not automate those)
    aqara_details(sek, tok, out, "scene_detail", out["scenes"], "sceneId", "query.scene.detail", "scena")
    aqara_details(sek, tok, out, "automation_detail", out["automations"], "linkageId", "query.linkage.detail",
                  "automatyzacja")
    return out


def aqara_details(sek, tok, out, key, rows, idkey, intent, label, give_up=AQARA_GIVE_UP):
    """Detail calls one by one; stop after GIVE_UP calls in a row still at 429 after every retry."""
    streak = 0
    for row in rows:
        rid = row.get(idkey)
        before = len(out["errors"])
        out[key][rid] = safe(out["errors"], f"{label} {rid}", lambda: aqara_call(sek, intent, {idkey: rid}, tok))
        streak = streak + 1 if len(out["errors"]) > before and "kod 429" in out["errors"][-1] else 0
        if streak >= give_up:
            out["errors"].append(f"{label}: przerwane po {give_up} odmowach z rzędu (limit Aqary 429); "
                                 "spróbuj później")
            return
        time.sleep(0.5)


def aqara_normalize(raw):
    pos = {p.get("positionId"): p.get("positionName") for p in raw.get("positions") or []}
    devices = [{"id": d.get("did"), "nazwa": d.get("deviceName"), "typ": d.get("modelType") or d.get("model"),
                "model": d.get("model"), "producent": "Aqara", "firmware": d.get("firmwareVersion"),
                "pokoj": pos.get(d.get("positionId")),
                "online": None if d.get("state") is None else int(d["state"]) == 1,
                "bateria": None, "aktualizacja": None, "uwagi": None}
               for d in raw.get("devices") or []]
    rooms = [{"id": k, "nazwa": v, "rodzaj": "pozycja"} for k, v in pos.items()]
    scenes = []
    for s in raw.get("scenes") or []:
        det = (raw.get("scene_detail") or {}).get(s.get("sceneId")) or {}
        scenes.append({"id": s.get("sceneId"), "nazwa": s.get("name"), "pokoj": pos.get(s.get("positionId")),
                       "urzadzenia": sorted({a.get("subjectId") for a in det.get("action") or [] if a.get("subjectId")})})
    autos = []
    for a in raw.get("automations") or []:
        det = (raw.get("automation_detail") or {}).get(a.get("linkageId")) or {}
        dids = set(re.findall(r'"subjectId"\s*:\s*"([^"]+)"', json.dumps(det)))
        autos.append({"id": a.get("linkageId"), "nazwa": a.get("name"),
                      "wlaczona": None if a.get("enable") is None else int(a["enable"]) == 1,
                      "rodzaj": None, "urzadzenia": sorted(dids), "stan": None})
    return {"urzadzenia": devices, "pokoje": rooms, "sceny": scenes, "automatyzacje": autos}


# ---------------------------------------------------------------- Tuya (Smart Life) OpenAPI

class Tuya:
    def __init__(self, sek):
        self.key, self.secret = sek.get("tuya-api-key"), sek.get("tuya-api-secret")
        self.base = TUYA_BASE[sek.get("tuya-region", "eu")]
        self.token = None

    def sign(self, method, path, body, t, nonce, token):
        content = hashlib.sha256(body).hexdigest()
        string = f"{method}\n{content}\n\n{path}"
        msg = self.key + (token or "") + t + nonce + string
        return hmac.new(self.secret.encode(), msg.encode(), hashlib.sha256).hexdigest().upper()

    def call(self, method, path, body=None):
        if self.token is None and not path.startswith("/v1.0/token"):
            self.token = self.call("GET", "/v1.0/token?grant_type=1")["access_token"]
        data = json.dumps(body).encode() if body is not None else b""
        t, nonce = str(int(time.time() * 1000)), uuid.uuid4().hex
        h = {"client_id": self.key, "t": t, "nonce": nonce, "sign_method": "HMAC-SHA256",
             "sign": self.sign(method, path, data, t, nonce, self.token)}
        if self.token:
            h["access_token"] = self.token
        r = http_json(method, self.base + path, h, data if body is not None else None)
        if not r.get("success"):
            raise Blad(f"Tuya {path.split('?')[0]}: {r.get('code')} {r.get('msg')}")
        return r.get("result")


def tuya_devices_path(row):
    # Tuya signs the query with parameters sorted by key: last_row_key must come before size.
    q = {"size": "100", **({"last_row_key": row} if row else {})}
    return "/v1.0/iot-01/associated-users/devices?" + urllib.parse.urlencode(sorted(q.items()))


def tuya_export(sek):
    tu = Tuya(sek)
    out = {"devices": [], "homes": {}, "errors": []}
    row = ""
    while True:
        r = tu.call("GET", tuya_devices_path(row))
        out["devices"] += r.get("devices") or []
        row = r.get("last_row_key")
        if not r.get("has_more") or not row:
            break
    for hid in sorted({str(d.get("owner_id")) for d in out["devices"] if d.get("owner_id")}):
        home = {"rooms": safe(out["errors"], f"pokoje {hid}", lambda: tu.call("GET", f"/v1.0/homes/{hid}/rooms"), {})}
        home["room_devices"] = {}
        for room in (home["rooms"] or {}).get("rooms", []):
            rid = room.get("room_id")
            home["room_devices"][str(rid)] = safe(out["errors"], f"pokój {rid}",
                                                  lambda: tu.call("GET", f"/v1.0/homes/{hid}/rooms/{rid}/devices"), [])
        home["scenes"] = safe(out["errors"], f"sceny {hid}", lambda: tu.call("GET", f"/v1.1/homes/{hid}/scenes"), [])
        home["automations"] = safe(out["errors"], f"automatyzacje {hid}",
                                   lambda: tu.call("GET", f"/v1.0/homes/{hid}/automations"), [])
        out["homes"][hid] = home
    return out


def tuya_normalize(raw):
    room_of, rooms, scenes, autos = {}, [], [], []
    for hid, home in (raw.get("homes") or {}).items():
        names = {str(r.get("room_id")): r.get("name") for r in (home.get("rooms") or {}).get("rooms", [])}
        rooms += [{"id": k, "nazwa": v, "rodzaj": "pokój"} for k, v in names.items()]
        for rid, devs in (home.get("room_devices") or {}).items():
            for d in devs or []:
                room_of[d.get("id") or d.get("dev_id")] = names.get(rid)
        scenes += [{"id": s.get("scene_id") or s.get("id"), "nazwa": s.get("name"), "pokoj": None}
                   for s in home.get("scenes") or []]
        for a in home.get("automations") or []:
            dids = {c.get("entity_id") for c in (a.get("conditions") or []) + (a.get("actions") or [])
                    if c.get("entity_type") in (1, "1", None) and c.get("entity_id")}
            autos.append({"id": a.get("automation_id") or a.get("id"), "nazwa": a.get("name"),
                          "wlaczona": a.get("enabled"), "rodzaj": None, "urzadzenia": sorted(dids), "stan": None})
    devices = [{"id": d.get("id"), "nazwa": d.get("name"), "typ": d.get("category"),
                "model": d.get("product_name") or d.get("model"), "producent": "Tuya",
                "firmware": None, "pokoj": room_of.get(d.get("id")), "online": d.get("online"),
                "bateria": None, "aktualizacja": None,
                "uwagi": "podurządzenie bramki" if d.get("sub") else None}
               for d in raw.get("devices") or []]
    return {"urzadzenia": devices, "pokoje": rooms, "sceny": scenes, "automatyzacje": autos}


# ---------------------------------------------------------------- pinned dependencies (HOM-267)

def need(module):
    """Import a pinned third-party module (Roomba, Garmin); the rest of the tool is stdlib only."""
    try:
        return importlib.import_module(module)
    except ImportError:
        raise Blad(f"brak modułu {module}: zainstaluj zależności w {VENV} "
                   "(.ai/modules/homeassistant/kod/README.md, „Zależności”)") from None


def in_venv():
    return os.path.realpath(sys.prefix) == os.path.realpath(VENV)


# ---------------------------------------------------------------- iRobot Roomba / Braava

ROOMBA_FILE = re.compile(r"roomba-([a-z0-9][a-z0-9-]*)-(blid|opis)")
ROOMBA_KEEP = ("name", "sku", "softwareVer", "batPct", "bin", "dock", "lastCommand", "bbrun", "bbchg3")
ROOMBA_MISSION = ("cycle", "phase", "error", "notReady", "nMssn", "mssnStrtTm", "mssnM", "initiator")


def roomba_tls(rp):
    """Like roombapy's context, plus @SECLEVEL=0: the robots' certificates fail OpenSSL 3 level 2 (tested 2026-11-14)."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # self-signed robot certificate; LAN only
    ctx.set_ciphers("DEFAULT:!DH:@SECLEVEL=0")
    ctx.options |= getattr(ssl, "OP_LEGACY_SERVER_CONNECT", 0x4)
    return ctx


def roomba_name(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name or ""):
        raise Blad("nazwa robota: małe litery, cyfry i myślniki, np. s9 albo braava")
    return name


def roomba_names(sek):
    try:
        files = os.listdir(sek.path)
    except OSError:
        return []
    return sorted({m.group(1) for f in files for m in [ROOMBA_FILE.fullmatch(f)] if m and sek.has(f)})


def roomba_pair(sek, ip, name, wait=120):
    """UDP discovery gives the BLID; the password comes once HOME is held on the robot (roombapy)."""
    roomba_name(name)
    rp = need("roombapy")

    async def go():
        async with rp.RoombaDiscovery() as d:
            info = await d.get(ip)
        if info is None:
            raise Blad(f"robot {ip} nie odpowiada na UDP 5678: śpi albo jest w innej sieci Wi-Fi niż CT 103")
        print(f"{info.robot_name}: {info.sku}, firmware {info.firmware}. Robot stoi na stacji: przytrzymaj "
              "przycisk HOME na robocie ok. 2 s, aż zagra sygnał (skrypt czeka 2 min) …", file=sys.stderr)
        end = time.monotonic() + wait
        while time.monotonic() < end:
            pw = await rp.RoombaPassword(ip, tls_context=roomba_tls(rp)).get_password()
            if pw:
                return info, pw
            await asyncio.sleep(3)
        raise Blad("robot nie podał hasła; przytrzymaj HOME dłużej i uruchom ponownie")

    info, pw = asyncio.run(go())
    sek.put(f"roomba-{name}-ip", ip)
    sek.put(f"roomba-{name}-blid", info.blid)
    sek.put(f"roomba-{name}-haslo", pw)
    sek.put(f"roomba-{name}-opis", json.dumps({"model": info.robot_name, "sku": info.sku, "firmware": info.firmware}))
    print(f"Roomba {name}: BLID i hasło zapisane.", file=sys.stderr)


def roomba_add(sek, name, model, sku=None, firmware=None):
    """Manual entry for a robot CT 103 cannot reach (separate Wi-Fi): model, SKU, firmware from the app."""
    roomba_name(name)
    sek.put(f"roomba-{name}-opis", json.dumps({"model": model, "sku": sku, "firmware": firmware}))
    print(f"Roomba {name}: wpis ręczny zapisany.", file=sys.stderr)


def roomba_state(sek, name, wait=25):
    """Local MQTT (TLS 8883): collect the reported shadow until battery and firmware arrive."""
    rp = need("roombapy")

    async def go():
        async with asyncio.timeout(wait + 20):
            async with rp.RoombaClient(sek.get(f"roomba-{name}-ip"), sek.get(f"roomba-{name}-blid"),
                                       sek.get(f"roomba-{name}-haslo"),
                                       transport=rp.TransportOptions(tls_context=roomba_tls(rp))) as c:
                try:
                    async with asyncio.timeout(wait):
                        async for _ in c.watch():
                            rep = (c.master_state.get("state") or {}).get("reported") or {}
                            if "batPct" in rep and "softwareVer" in rep:
                                break
                except TimeoutError:
                    pass
                return dict((c.master_state.get("state") or {}).get("reported") or {})

    try:
        rep = asyncio.run(go())
    except rp.RoombaError as e:
        raise Blad(f"połączenie MQTT: {e}") from None
    keep = {k: rep[k] for k in ROOMBA_KEEP if k in rep}
    keep["cleanMissionStatus"] = {k: v for k, v in (rep.get("cleanMissionStatus") or {}).items() if k in ROOMBA_MISSION}
    return keep


def roomba_export(sek):
    out = {"errors": [], "robots": []}
    for name in roomba_names(sek):
        opis = json.loads(sek.get(f"roomba-{name}-opis", "{}"))
        paired = all(sek.has(f"roomba-{name}-{k}") for k in ("ip", "blid", "haslo"))
        rep = safe(out["errors"], f"roomba {name}", lambda: roomba_state(sek, name)) if paired else None
        out["robots"].append({"nazwa": name, "opis": opis, "sparowany": paired, "reported": rep})
    return out


RECZNE_FILE = re.compile(r"reczne-([a-z0-9][a-z0-9-]*)")


def reczne_names(sek):
    try:
        files = os.listdir(sek.path)
    except OSError:
        return []
    return sorted({m.group(1) for f in files for m in [RECZNE_FILE.fullmatch(f)] if m and sek.has(f)})


def reczne_add(sek, name, producer, model, app=None, link=None):
    """Device with no API (e.g. Tanita RD-545: BLE → phone → My Tanita): kept so the report lists it."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name or ""):
        raise Blad("nazwa: małe litery, cyfry i myślniki, np. tanita")
    sek.put(f"reczne-{name}", json.dumps({"producent": producer, "model": model, "aplikacja": app,
                                          "polaczenie": link}, ensure_ascii=False))
    print(f"{name}: wpis ręczny zapisany.", file=sys.stderr)


def reczne_export(sek):
    return {"errors": [], "devices": [dict(json.loads(sek.get(f"reczne-{n}")), nazwa=n) for n in reczne_names(sek)]}


def reczne_normalize(raw):
    devices = [{"id": d.get("nazwa"), "nazwa": d.get("nazwa"), "typ": "wpis ręczny", "model": d.get("model"),
                "producent": d.get("producent"), "firmware": None, "pokoj": None, "online": None, "bateria": None,
                "aktualizacja": None,
                "uwagi": ", ".join(x for x in (d.get("aplikacja"), d.get("polaczenie")) if x) or None}
               for d in raw.get("devices") or []]
    return {"urzadzenia": devices, "pokoje": [], "sceny": [], "automatyzacje": []}


def czas(ts):
    """Epoch seconds or milliseconds → local date and time, or None."""
    if isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0:
        return None
    return datetime.datetime.fromtimestamp(ts / 1000 if ts > 1e11 else ts).strftime("%Y-%m-%d %H:%M")


def roomba_normalize(raw):
    devices = []
    for r in raw.get("robots") or []:
        o, rep = r.get("opis") or {}, r.get("reported")
        if rep:
            m = rep.get("cleanMissionStatus") or {}
            notes = [f"faza {m['phase']}" if m.get("phase") else "",
                     f"błąd {m['error']}" if m.get("error") else "",
                     "pojemnik pełny" if (rep.get("bin") or {}).get("full") else "",
                     f"ostatnia misja {czas(m.get('mssnStrtTm'))}" if czas(m.get("mssnStrtTm")) else ""]
            online = True
        elif r.get("sparowany"):
            notes, online = ["brak połączenia MQTT"], False
        else:
            notes, online = ["wpis ręczny: robot poza zasięgiem CT 103"], None
        rep = rep or {}
        devices.append({"id": r.get("nazwa"), "nazwa": rep.get("name") or o.get("model") or r.get("nazwa"),
                        "typ": "robot", "model": rep.get("sku") or o.get("sku") or o.get("model"),
                        "producent": "iRobot", "firmware": rep.get("softwareVer") or o.get("firmware"),
                        "pokoj": None, "online": online, "bateria": rep.get("batPct"), "aktualizacja": None,
                        "uwagi": ", ".join(n for n in notes if n) or None})
    return {"urzadzenia": devices, "pokoje": [], "sceny": [], "automatyzacje": []}


# ---------------------------------------------------------------- Withings (devices only, never measurements)

WITHINGS_AUTH = "https://account.withings.com/oauth2_user/authorize2"
WITHINGS_API = "https://wbsapi.withings.net"
WITHINGS_CALLBACK = "http://localhost:8765/withings"
WITHINGS_DEVICE_KEEP = ("type", "model", "model_id", "battery", "fw", "network_status", "timezone",
                        "first_session_date", "last_session_date", "hash_deviceid")


def withings_url(client_id, callback, state):
    q = {"response_type": "code", "client_id": client_id, "scope": "user.info", "redirect_uri": callback,
         "state": state}
    return WITHINGS_AUTH + "?" + urllib.parse.urlencode(q)


def withings_code(pasted, state):
    """The owner pastes the address the browser was sent to (the page itself need not load)."""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(pasted.strip()).query)
    if q.get("state", [""])[0] != state:
        raise Blad("adres nie pasuje do tej próby (inny parametr state): uruchom withings-paruj ponownie")
    if not q.get("code"):
        raise Blad("w adresie nie ma parametru code: zgoda nie została udzielona")
    return q["code"][0]


def withings_token(sek, **grant):
    r = http_json("POST", WITHINGS_API + "/v2/oauth2", body=dict(
        action="requesttoken", client_id=sek.get("withings-client-id"),
        client_secret=sek.get("withings-client-secret"), **grant), form=True) or {}
    if r.get("status") != 0:
        raise Blad(f"Withings oauth2: status {r.get('status')} {r.get('error') or ''}")
    sek.put("withings-refresh", r["body"]["refresh_token"])  # rotates on every use
    return r["body"]["access_token"]


def withings_pair(sek, callback=WITHINGS_CALLBACK):
    state = secrets.token_urlsafe(16)
    print("1. Otwórz w przeglądarce (telefon albo komputer) i zaloguj się kontem Withings:\n\n"
          + withings_url(sek.get("withings-client-id"), callback, state)
          + "\n\n2. Po „Allow” przeglądarka przejdzie pod adres zaczynający się od " + callback
          + ". Strona się nie otworzy, to normalne.\n3. Skopiuj cały adres z paska przeglądarki i wklej tutaj.",
          file=sys.stderr)
    code = withings_code(input("Adres: "), state)
    withings_token(sek, grant_type="authorization_code", code=code, redirect_uri=callback)
    print("Withings: token zapisany.", file=sys.stderr)


def withings_export(sek):
    tok = withings_token(sek, grant_type="refresh_token", refresh_token=sek.get("withings-refresh"))
    r = http_json("POST", WITHINGS_API + "/v2/user", {"Authorization": f"Bearer {tok}"},
                  {"action": "getdevice"}, form=True) or {}
    if r.get("status") != 0:
        raise Blad(f"Withings getdevice: status {r.get('status')} {r.get('error') or ''}")
    return {"devices": [{k: d.get(k) for k in WITHINGS_DEVICE_KEEP}
                        for d in (r.get("body") or {}).get("devices") or []]}


def withings_normalize(raw):
    devices = []
    for d in raw.get("devices") or []:
        sync = czas(d.get("last_session_date"))
        devices.append({"id": d.get("hash_deviceid"), "nazwa": d.get("model"), "typ": d.get("type"),
                        "model": d.get("model"), "producent": "Withings", "firmware": d.get("fw"), "pokoj": None,
                        "online": None, "bateria": d.get("battery"), "aktualizacja": None,
                        "uwagi": f"ostatnia synchronizacja {sync}" if sync else None})
    return {"urzadzenia": devices, "pokoje": [], "sceny": [], "automatyzacje": []}


# ---------------------------------------------------------------- Garmin Connect (devices only)

GARMIN_DEVICE_KEEP = ("deviceId", "unitId", "displayName", "productDisplayName", "partNumber", "deviceTypeName",
                      "currentFirmwareVersion", "deviceStatus", "primary", "lastSyncTime", "lastUploadTime")


def garmin_dir(sek):
    return sek.p("garmin-tokeny")


def garmin_pair(sek):
    """One interactive login (e-mail, password, MFA); only the tokens are kept, never the password."""
    gc = need("garminconnect")
    os.makedirs(garmin_dir(sek), mode=0o700, exist_ok=True)
    os.chmod(sek.path, 0o700)
    os.chmod(garmin_dir(sek), 0o700)
    email = input("E-mail konta Garmin: ").strip()
    g = gc.Garmin(email, getpass.getpass("Hasło Garmin (nie będzie widoczne ani zapisane): "),
                  prompt_mfa=lambda: getpass.getpass("Kod MFA z e-maila albo aplikacji: ").strip())
    g.login(garmin_dir(sek))
    print("Garmin: tokeny zapisane w garmin-tokeny/.", file=sys.stderr)


def garmin_export(sek):
    gc = need("garminconnect")
    g = gc.Garmin()
    try:
        g.login(garmin_dir(sek))
        devices = g.get_devices() or []
        last = g.get_device_last_used() or {}
    except Exception as e:  # the library raises its own error types; report one Polish line instead
        raise Blad(f"Garmin Connect: {type(e).__name__}: {str(e)[:200]}") from None
    return {"devices": [{k: d.get(k) for k in GARMIN_DEVICE_KEEP if k in d} for d in devices],
            "last_used": {k: last.get(k) for k in ("userDeviceId", "lastUsedDeviceName", "lastUsedDeviceUploadTime")}}


def garmin_normalize(raw):
    last = raw.get("last_used") or {}
    devices = []
    for d in raw.get("devices") or []:
        sync = czas(d.get("lastSyncTime") or d.get("lastUploadTime"))
        if not sync and last.get("userDeviceId") in (d.get("deviceId"), d.get("unitId")):
            sync = czas(last.get("lastUsedDeviceUploadTime"))
        devices.append({"id": d.get("deviceId") or d.get("unitId"),
                        "nazwa": d.get("displayName") or d.get("productDisplayName"),
                        "typ": d.get("deviceTypeName"), "model": d.get("productDisplayName") or d.get("partNumber"),
                        "producent": "Garmin", "firmware": d.get("currentFirmwareVersion"), "pokoj": None,
                        "online": None, "bateria": None, "aktualizacja": None,
                        "uwagi": f"ostatnia synchronizacja {sync}" if sync else None})
    return {"urzadzenia": devices, "pokoje": [], "sceny": [], "automatyzacje": []}


EXPORT = {"hue": hue_export, "dirigera": dirigera_export, "lg": lg_export, "electrolux": electrolux_export,
          "aqara": aqara_export, "tuya": tuya_export, "roomba": roomba_export, "withings": withings_export,
          "garmin": garmin_export, "reczne": reczne_export}
NORMALIZE = {"hue": hue_normalize, "dirigera": dirigera_normalize, "lg": lg_normalize,
             "electrolux": electrolux_normalize, "aqara": aqara_normalize, "tuya": tuya_normalize,
             "roomba": roomba_normalize, "withings": withings_normalize, "garmin": garmin_normalize,
             "reczne": reczne_normalize}
LABEL = {"hue": "Philips Hue", "dirigera": "IKEA DIRIGERA", "lg": "LG ThinQ", "electrolux": "Electrolux",
         "aqara": "Aqara", "tuya": "SmartGateway (Tuya)", "roomba": "iRobot", "withings": "Withings",
         "garmin": "Garmin", "reczne": "Wpisy ręczne"}
HA_PATH = {"hue": "integracja Philips Hue (lokalnie)", "dirigera": "Matter (multi-admin)",
           "lg": "integracja LG ThinQ (PAT)", "electrolux": "HACS Electrolux (tylko odczyt)",
           "aqara": "Matter z M3 (HOM-258)", "tuya": "Matter albo integracja Tuya",
           "roomba": "integracja iRobot Roomba (lokalnie, ta sama sieć)", "withings": "integracja Withings (chmura)",
           "garmin": "brak oficjalnej integracji (HACS garmin_connect)", "reczne": "brak API"}


# ---------------------------------------------------------------- report

def norm_name(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def latest_dir(katalog):
    days = sorted(d for d in os.listdir(katalog) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d)) if os.path.isdir(katalog) else []
    if not days:
        raise Blad(f"brak eksportu w {katalog}; najpierw: inwentarz.py eksport")
    return os.path.join(katalog, days[-1])


def load(day_dir):
    data = {}
    for s in SYSTEMS:
        p = os.path.join(day_dir, s + ".json")
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                data[s] = json.load(f)
    return data


def md_safe(x):
    """Names go into Markdown tables: escape | and flatten newlines in every string."""
    if isinstance(x, str):
        return x.replace("|", "\\|").replace("\r", " ").replace("\n", " ")
    if isinstance(x, list):
        return [md_safe(v) for v in x]
    if isinstance(x, dict):
        return {k: md_safe(v) for k, v in x.items()}
    return x


def battery(b):
    return "" if b is None else f"{b} %" if isinstance(b, (int, float)) else str(b)


def report(data, when=""):
    norm = {s: md_safe(NORMALIZE[s](raw)) for s, raw in data.items() if "blad" not in raw}
    L = [f"# Inwentarz smart home{(' — ' + when) if when else ''}", ""]
    L += ["## Podsumowanie", "", "| System | Urządzenia | Online | Offline | Pokoje | Sceny | Automatyzacje | Do HA przez |",
          "|---|---|---|---|---|---|---|---|"]
    for s in SYSTEMS:
        if s not in data:
            L.append(f"| {LABEL[s]} | — | | | | | | brak kluczy, nie eksportowano |")
            continue
        if "blad" in data[s]:
            L.append(f"| {LABEL[s]} | błąd | | | | | | {data[s]['blad']} |")
            continue
        n = norm[s]
        u = n["urzadzenia"]
        L.append(f"| {LABEL[s]} | {len(u)} | {sum(1 for d in u if d['online'] is True)} | "
                 f"{sum(1 for d in u if d['online'] is False)} | {len(n['pokoje'])} | {len(n['sceny'])} | "
                 f"{len(n['automatyzacje'])} | {HA_PATH[s]} |")
    all_dev = [(s, d) for s, n in norm.items() for d in n["urzadzenia"]]
    by_id = {(s, d["id"]): d for s, d in all_dev}

    L += ["", "## Co nie działa", ""]
    bad = [(s, d) for s, d in all_dev if d["online"] is False]
    low = [(s, d) for s, d in all_dev if (isinstance(d["bateria"], (int, float)) and d["bateria"] <= 20)
           or d["bateria"] == "low"]
    upd = [(s, d) for s, d in all_dev if d["aktualizacja"]]
    if not (bad or low or upd):
        L.append("Wszystkie urządzenia online, baterie powyżej 20 %, brak oczekujących aktualizacji.")
    for title, rows, extra in (("Offline / bez łączności", bad, lambda d: d.get("uwagi") or ""),
                               ("Bateria ≤ 20 %", low, lambda d: battery(d["bateria"])),
                               ("Czeka aktualizacja firmware", upd, lambda d: d.get("firmware") or "")):
        if rows:
            L += [f"### {title} ({len(rows)})", "", "| System | Urządzenie | Pokój | Uwagi |", "|---|---|---|---|"]
            L += [f"| {LABEL[s]} | {d['nazwa']} | {d['pokoj'] or '—'} | {extra(d)} |" for s, d in rows]
            L.append("")

    broken = []
    for s, n in norm.items():
        for a in n["automatyzacje"]:
            gone = [i for i in a["urzadzenia"] if (s, i) in by_id and by_id[(s, i)]["online"] is False]
            missing = [i for i in a["urzadzenia"] if (s, i) not in by_id and s in ("hue", "dirigera")]
            if gone or missing or a.get("wlaczona") is False:
                why = []
                if a.get("wlaczona") is False:
                    why.append("wyłączona")
                if gone:
                    why.append("offline: " + ", ".join(by_id[(s, i)]["nazwa"] or i for i in gone))
                if missing:
                    why.append(f"{len(missing)} nieistniejących celów")
                broken.append((s, a, "; ".join(why)))
    L += ["## Automatyzacje do sprawdzenia", ""]
    if broken:
        L += ["| System | Automatyzacja | Powód |", "|---|---|---|"]
        L += [f"| {LABEL[s]} | {a['nazwa']} | {why} |" for s, a, why in broken]
    else:
        L.append("Brak automatyzacji wyłączonych albo opartych na urządzeniach offline.")

    driven = {}
    for sc in (norm.get("aqara") or {}).get("sceny", []):
        for i in sc.get("urzadzenia") or []:
            driven.setdefault(i, []).append(sc["nazwa"])
    if driven:
        L += ["", f"## Urządzenia sterowane scenami Aqara ({len(driven)})", "",
              "Zasada HOM-11: Home Assistant nie automatyzuje tych urządzeń; sceny zostają w Aqarze.", "",
              "| Urządzenie | Pokój | Scen |", "|---|---|---|"]
        for i, names in sorted(driven.items(), key=lambda kv: -len(kv[1])):
            d = by_id.get(("aqara", i)) or {"nazwa": i, "pokoj": None}
            L.append(f"| {d['nazwa']} | {d['pokoj'] or '—'} | {len(names)} |")

    L += ["", "## Urządzenia bez pokoju", ""]
    noroom = [(s, d) for s, d in all_dev if not d["pokoj"] and s in ("hue", "dirigera", "aqara", "tuya")]
    L += [f"- {LABEL[s]}: {d['nazwa']}" for s, d in noroom] or ["Brak."]

    names = {}
    for s, d in all_dev:
        names.setdefault(norm_name(d["nazwa"]), set()).add(s)
    dup = sorted((k, v) for k, v in names.items() if k and len(v) > 1)
    L += ["", "## Ta sama nazwa w kilku systemach", "",
          "Kandydaci na to samo urządzenie dodane dwa razy (np. przez Matter) albo na kolizję nazw w HA.", ""]
    L += [f"- „{k}”: {', '.join(LABEL[s] for s in sorted(v))}" for k, v in dup] or ["Brak."]

    areas = {}
    for s, n in norm.items():
        for r in n["pokoje"]:
            if r.get("rodzaj") != "strefa" and r["nazwa"]:
                areas.setdefault(norm_name(r["nazwa"]), {"nazwa": r["nazwa"], "systemy": set(), "urz": 0})["systemy"].add(s)
        for d in n["urzadzenia"]:
            if d["pokoj"]:
                areas.setdefault(norm_name(d["pokoj"]), {"nazwa": d["pokoj"], "systemy": set(), "urz": 0})
                areas[norm_name(d["pokoj"])]["urz"] += 1
                areas[norm_name(d["pokoj"])]["systemy"].add(s)
    L += ["", "## Propozycja obszarów w Home Assistancie", "",
          "Pokoje ze wszystkich systemów, scalone po nazwie. Różne nazwy tego samego pokoju trzeba ujednolicić ręcznie.", "",
          "| Obszar | Urządzeń | Systemy |", "|---|---|---|"]
    L += [f"| {a['nazwa']} | {a['urz']} | {', '.join(LABEL[s] for s in sorted(a['systemy']))} |"
          for _, a in sorted(areas.items())]

    for s, n in norm.items():
        L += ["", f"## {LABEL[s]}: urządzenia ({len(n['urzadzenia'])})", "",
              "| Nazwa | Typ | Model | Pokój | Online | Bateria | Firmware |", "|---|---|---|---|---|---|---|"]
        for d in sorted(n["urzadzenia"], key=lambda d: (d["pokoj"] or "~", d["nazwa"] or "")):
            on = {True: "tak", False: "**nie**", None: "?"}[d["online"]]
            bat = battery(d["bateria"])
            L.append(f"| {d['nazwa']} | {d['typ'] or ''} | {d['model'] or ''} | {d['pokoj'] or '—'} | {on} | {bat} | {d['firmware'] or ''} |")
        if n["automatyzacje"]:
            L += ["", f"Automatyzacje ({len(n['automatyzacje'])}): " + "; ".join(
                f"{a['nazwa']}{'' if a.get('wlaczona') is not False else ' (wył.)'}" for a in n["automatyzacje"])]
        if n["sceny"]:
            L += ["", f"Sceny ({len(n['sceny'])}): " + "; ".join(sorted(str(x['nazwa']) for x in n["sceny"]))]
        errs = data[s].get("errors") or []
        if errs:
            L += ["", "Błędy częściowe eksportu: " + "; ".join(errs[:10]) + (" …" if len(errs) > 10 else "")]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- CLI

def cmd_export(sek, katalog, names):
    day = os.path.join(katalog, datetime.date.today().isoformat())
    os.makedirs(day, mode=0o700, exist_ok=True)
    os.chmod(katalog, 0o700)
    rc = 0
    for s in names or SYSTEMS:
        if not sek.configured(s):
            miss = ", ".join(n for n in REQUIRED[s] if not sek.has(n)) or {"roomba": "robotów: roomba-paruj albo roomba-dodaj",
                                                                      "reczne": "wpisów: reczne-dodaj"}[s]
            print(f"{LABEL[s]}: pominięty (brak: {miss})", file=sys.stderr)
            continue
        try:
            raw = scrub(EXPORT[s](sek))
            n = NORMALIZE[s](raw)  # fails early if the shape is unexpected
            print(f"{LABEL[s]}: {len(n['urzadzenia'])} urządzeń, {len(n['sceny'])} scen, "
                  f"{len(n['automatyzacje'])} automatyzacji", file=sys.stderr)
        except (Blad, OSError, ValueError, KeyError, TypeError) as e:
            raw, rc = {"blad": str(e)[:300]}, 1
            print(f"{LABEL[s]}: błąd: {e}", file=sys.stderr)
        p = os.path.join(day, s + ".json")
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False, indent=1)
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sekrety", default=SEKRETY)
    ap.add_argument("--katalog", default=KATALOG)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("hue-paruj", "dirigera-paruj"):  # hubs sit in the DHCP pool: the address is saved at pairing
        sub.add_parser(name).add_argument("--ip", required=True)
    sub.add_parser("aqara-paruj").add_argument("--konto", required=True)
    rp = sub.add_parser("roomba-paruj")
    rp.add_argument("--ip", required=True)
    rp.add_argument("--nazwa", required=True)
    rd = sub.add_parser("roomba-dodaj")
    rd.add_argument("--nazwa", required=True)
    rd.add_argument("--model", required=True)
    rd.add_argument("--sku")
    rd.add_argument("--firmware")
    sub.add_parser("withings-paruj").add_argument("--callback", default=WITHINGS_CALLBACK)
    sub.add_parser("garmin-paruj")
    rr = sub.add_parser("reczne-dodaj")
    for f in ("--nazwa", "--producent", "--model"):
        rr.add_argument(f, required=True)
    rr.add_argument("--aplikacja")
    rr.add_argument("--polaczenie")
    sub.add_parser("eksport").add_argument("systemy", nargs="*", choices=SYSTEMS)
    sub.add_parser("raport").add_argument("--wyjscie")
    sub.add_parser("stan")
    a = ap.parse_args(argv)
    sek = Sekrety(a.sekrety)
    try:
        if a.cmd == "hue-paruj":
            hue_pair(sek, a.ip)
        elif a.cmd == "dirigera-paruj":
            dirigera_pair(sek, a.ip)
        elif a.cmd == "aqara-paruj":
            aqara_pair(sek, a.konto)
        elif a.cmd == "roomba-paruj":
            roomba_pair(sek, a.ip, a.nazwa)
        elif a.cmd == "roomba-dodaj":
            roomba_add(sek, a.nazwa, a.model, a.sku, a.firmware)
        elif a.cmd == "withings-paruj":
            withings_pair(sek, a.callback)
        elif a.cmd == "garmin-paruj":
            garmin_pair(sek)
        elif a.cmd == "reczne-dodaj":
            reczne_add(sek, a.nazwa, a.producent, a.model, a.aplikacja, a.polaczenie)
        elif a.cmd == "eksport":
            return cmd_export(sek, a.katalog, a.systemy)
        elif a.cmd == "raport":
            day = latest_dir(a.katalog)
            text = report(load(day), os.path.basename(day))
            if a.wyjscie:
                fd = os.open(a.wyjscie, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                os.fchmod(fd, 0o600)  # the report is a full map of the house
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(text)
            else:
                sys.stdout.write(text)
        elif a.cmd == "stan":
            for s in SYSTEMS:
                if s == "roomba":
                    robots = [f"{n} ({'lokalnie' if sek.has(f'roomba-{n}-haslo') else 'wpis ręczny'})"
                              for n in roomba_names(sek)]
                    print(f"{LABEL[s]:22} {'gotowy: ' + ', '.join(robots) if robots else 'brak robotów'}")
                    continue
                if s == "reczne":
                    print(f"{LABEL[s]:22} {', '.join(reczne_names(sek)) or 'brak'}")
                    continue
                miss = [n for n in REQUIRED[s] if not sek.has(n)]
                print(f"{LABEL[s]:22} {'gotowy' if not miss else 'brak: ' + ', '.join(miss)}")
            if not in_venv() and not os.path.exists(os.path.join(VENV, "bin", "python3")):
                print(f"{'zależności':22} brak {VENV} (potrzebne dla Roomby i Garmina)")
    except Blad as e:
        print(f"Błąd: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing need or zdalnie.py must crash (HOM-1810)
        needs = json.loads((repo / ".ai/domains/_spiecie/homeassistant/potrzeby.json").read_text(encoding="utf-8"))
        sys.path.insert(0, str((repo / needs["remote"]["path"]).parent))
        import zdalnie
        zdalnie.tylko_ct103("inwentarz.py")
    VPY = os.path.join(VENV, "bin", "python3")
    if not in_venv() and os.path.exists(VPY):  # Roomba and Garmin need the pinned libraries
        os.execv(VPY, [VPY, os.path.abspath(__file__)] + sys.argv[1:])
    sys.exit(main())
