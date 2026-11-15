"""Charts database (InfluxDB 1.x, database `Zdrowie`) built only from the raw archive (HOM-278).

`points(root)` reads the archive and returns line-protocol rows; it is deterministic, so a
rebuild (`odbuduj`: DROP + CREATE + write everything) gives the same database every time and
a daily `zaladuj` (write everything again) is idempotent: InfluxDB replaces a point with the
same measurement, tags and timestamp.

Measurements:
  withings     tag typ=<name>, field wartosc          one point per Withings measure group
  tanita       fields per CSV column                   one point per weighing
  garmin_dzien fields from the daily summary/sleep/HRV  one point per day (local midnight)
  apple        tag typ=<name>, zrodlo=<sourceName>, field wartosc
               Withings history (blood pressure, heart rate, weight) from an Apple Health
               export in apple/eksport/ (fallback while the Withings API is not authorised)

Tanita rows come from SmartScaleConnect CSV snapshots and from My TANITA export CSVs in
tanita/eksport/ (other column names, mapped to the same field names; snapshots win).
"""
import base64
import csv
import datetime
import io
import json
import os
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zoneinfo

import archiwum

TZ = zoneinfo.ZoneInfo("Europe/Warsaw")

# Withings meastype → name (https://developer.withings.com/api-reference#tag/measure).
WITHINGS_TYPES = {
    1: "waga", 4: "wzrost", 5: "masa_beztluszczowa", 6: "tluszcz_proc", 8: "masa_tluszczu",
    9: "cisnienie_rozkurczowe", 10: "cisnienie_skurczowe", 11: "tetno", 12: "temperatura",
    54: "spo2", 71: "temperatura_ciala", 73: "temperatura_skory", 76: "masa_miesni",
    77: "woda", 88: "masa_kosci", 91: "pwv", 123: "vo2max", 135: "qrs", 136: "pr",
    137: "qt", 138: "qtc", 155: "wiek_naczyniowy", 167: "masa_trzewna", 168: "woda_zewnatrzkom",
    169: "woda_wewnatrzkom", 170: "tluszcz_trzewny", 226: "bmr",
}

TANITA_FLOAT = ["Weight", "BMI", "BodyFat", "BodyWater", "BoneMass", "MuscleMass",
                "ProteinMass", "SkeletalMuscleMass"]
TANITA_INT = ["MetabolicAge", "PhysiqueRating", "VisceralFat", "BasalMetabolism", "HeartRate"]

# My TANITA export CSV column → SmartScaleConnect column (same field names in the database).
TANITA_EXPORT = {
    "Weight (kg)": "Weight", "BMI": "BMI", "Body Fat (%)": "BodyFat", "Visc Fat": "VisceralFat",
    "Muscle Mass (kg)": "MuscleMass", "Bone Mass (kg)": "BoneMass", "BMR (kcal)": "BasalMetabolism",
    "Metab Age": "MetabolicAge", "Body Water (%)": "BodyWater", "Physique Rating": "PhysiqueRating",
    "Heart rate": "HeartRate",
}
# Export-only columns (quality score, segmental values): stored as floats under a slug.
_SEGMENTS = {"right arm": "prawa_reka", "left arm": "lewa_reka", "right leg": "prawa_noga",
             "left leg": "lewa_noga", "trunk": "tulow"}
_SEGMENT_KIND = {"Muscle mass": "miesnie", "Muscle quality": "jakosc_miesni",
                 "Body fat (%)": "tluszcz_proc"}

# Apple Health record types kept from an export (Withings history fallback).
APPLE_TYPES = {
    "HKQuantityTypeIdentifierBloodPressureSystolic": "cisnienie_skurczowe",
    "HKQuantityTypeIdentifierBloodPressureDiastolic": "cisnienie_rozkurczowe",
    "HKQuantityTypeIdentifierHeartRate": "tetno",
    "HKQuantityTypeIdentifierBodyMass": "waga",
}

# garmin_dzien: (archive name, path in the JSON, field name)
GARMIN_FIELDS = [
    ("podsumowanie", ("totalSteps",), "kroki"),
    ("podsumowanie", ("restingHeartRate",), "tetno_spoczynkowe"),
    ("podsumowanie", ("minHeartRate",), "tetno_min"),
    ("podsumowanie", ("maxHeartRate",), "tetno_max"),
    ("podsumowanie", ("averageStressLevel",), "stres_sredni"),
    ("podsumowanie", ("bodyBatteryHighestValue",), "body_battery_max"),
    ("podsumowanie", ("bodyBatteryLowestValue",), "body_battery_min"),
    ("podsumowanie", ("totalKilocalories",), "kcal"),
    ("podsumowanie", ("activeKilocalories",), "kcal_aktywne"),
    ("podsumowanie", ("floorsAscended",), "pietra"),
    ("podsumowanie", ("averageSpo2",), "spo2_srednie"),
    ("podsumowanie", ("avgWakingRespirationValue",), "oddech_sredni"),
    ("sen", ("dailySleepDTO", "sleepTimeSeconds"), "sen_s"),
    ("sen", ("dailySleepDTO", "deepSleepSeconds"), "sen_gleboki_s"),
    ("sen", ("dailySleepDTO", "lightSleepSeconds"), "sen_lekki_s"),
    ("sen", ("dailySleepDTO", "remSleepSeconds"), "sen_rem_s"),
    ("sen", ("dailySleepDTO", "awakeSleepSeconds"), "sen_czuwanie_s"),
    ("sen", ("dailySleepDTO", "sleepScores", "overall", "value"), "sen_wynik"),
    ("hrv", ("hrvSummary", "lastNightAvg"), "hrv_noc"),
    ("hrv", ("hrvSummary", "weeklyAvg"), "hrv_tydzien"),
]


def _esc_tag(v):
    return str(v).replace("\\", "\\\\").replace(",", "\\,").replace("=", "\\=").replace(" ", "\\ ")


def _field(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return f"{v}i"
    if isinstance(v, float):
        return repr(v)
    return '"' + str(v).replace("\\", "\\\\").replace('"', '\\"') + '"'


def line(measurement, tags, fields, ts):
    tag_s = "".join(f",{_esc_tag(k)}={_esc_tag(v)}" for k, v in sorted(tags.items()) if v != "")
    field_s = ",".join(f"{_esc_tag(k)}={_field(v)}" for k, v in sorted(fields.items()))
    return f"{_esc_tag(measurement)}{tag_s} {field_s} {int(ts)}"


def _load_json(path):
    with open(path, "rb") as f:
        return json.loads(f.read().decode("utf-8"))


def withings_points(root):
    groups = {}
    for _day, name, ext, path in archiwum.latest(root, "withings"):
        if ext != "json" or not name.startswith("getmeas"):
            continue
        body = (_load_json(path) or {}).get("body") or {}
        for g in body.get("measuregrps") or []:
            gid = g.get("grpid")
            if gid is None:
                continue
            if gid not in groups or (g.get("modified") or 0) >= (groups[gid].get("modified") or 0):
                groups[gid] = g
    rows = []
    for gid, g in sorted(groups.items()):
        if g.get("deleted"):
            continue
        for m in g.get("measures") or []:
            t = m.get("type")
            val = m.get("value")
            if t is None or val is None:
                continue
            value = round(val * 10 ** (m.get("unit") or 0), 6)
            rows.append(line("withings", {"typ": WITHINGS_TYPES.get(t, f"typ_{t}"),
                                          "urzadzenie": g.get("deviceid") or ""},
                             {"wartosc": float(value)}, g["date"]))
    return rows


def _export_files(root, source, exts):
    d = os.path.join(root, source, "eksport")
    try:
        names = sorted(os.listdir(d))
    except FileNotFoundError:
        return []
    return [os.path.join(d, n) for n in names if n.lower().endswith(exts)]


def _export_column(col):
    if col in TANITA_EXPORT:
        return TANITA_EXPORT[col]
    if col == "Muscle Quality":
        return "jakosc_miesni"
    kind, _, seg = col.partition(" - ")
    if kind in _SEGMENT_KIND and seg in _SEGMENTS:
        return f"{_SEGMENT_KIND[kind]}_{_SEGMENTS[seg]}"
    return None


def _num(v):
    """Parse a CSV cell; None for empty or unparseable cells (never raise with the value)."""
    if v in (None, "", "-"):
        return None
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def _tanita_export_rows(path):
    """My TANITA export → rows keyed like SmartScaleConnect CSV (missing values are '-')."""
    with open(path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(io.StringIO(f.read()))
        if "Date" not in (reader.fieldnames or []) or "Weight (kg)" not in reader.fieldnames:
            return []
        out = []
        for r in reader:
            row = {"Date": r.get("Date") or "", "User": ""}
            for col, v in r.items():
                key = _export_column(col or "")
                if key and v not in (None, "", "-"):
                    row[key] = v
            out.append(row)
        return out


def tanita_points(root):
    seen = {}
    for path in _export_files(root, "tanita", (".csv",)):
        for r in _tanita_export_rows(path):
            if r["Date"]:
                seen[(r["Date"], "")] = r
    for _day, name, ext, path in archiwum.latest(root, "tanita"):
        if ext != "csv":
            continue
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(io.StringIO(f.read())):
                if not r.get("Date"):
                    continue
                seen[(r["Date"], "")] = r     # newer files (and snapshots over exports) win
    rows = []
    for (date_s, user), r in sorted(seen.items()):
        try:
            ts = datetime.datetime.strptime(date_s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=TZ).timestamp()
        except ValueError:
            continue
        fields = {}
        for k in TANITA_FLOAT:
            if _num(r.get(k)):
                fields[k.lower()] = _num(r[k])
        for k in TANITA_INT:
            if _num(r.get(k)):
                fields[k.lower()] = int(_num(r[k]))
        for k, v in r.items():
            if k and k[0].islower() and _num(v) is not None:
                fields[k] = _num(v)
        if fields.get("weight"):
            rows.append(line("tanita", {"uzytkownik": user}, fields, ts))
    return rows


def _dig(d, path):
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d


def garmin_points(root):
    days = {}
    for day, name, ext, path in archiwum.latest(root, "garmin"):
        if ext == "json":
            days.setdefault(day, {})[name] = path
    rows = []
    for day, files in sorted(days.items()):
        cache, fields = {}, {}
        for name, path_in, field in GARMIN_FIELDS:
            if name not in files:
                continue
            if name not in cache:
                cache[name] = _load_json(files[name])
            v = _dig(cache[name], path_in)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                fields[field] = float(v)
        if fields:
            ts = datetime.datetime.combine(day, datetime.time(), TZ).timestamp()
            rows.append(line("garmin_dzien", {}, fields, ts))
    return rows


_APPLE_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) ([+-]\d{4})$")


def _apple_records(stream):
    for _ev, el in ET.iterparse(stream, events=("end",)):
        if el.tag == "Record":
            typ = APPLE_TYPES.get(el.get("type"))
            m = _APPLE_DATE.match(el.get("startDate") or "")
            if typ and m and el.get("value"):
                try:
                    value = float(el.get("value"))
                except ValueError:
                    value = None
                if value is not None:
                    ts = datetime.datetime.strptime(" ".join(m.groups()), "%Y-%m-%d %H:%M:%S %z")
                    if typ == "waga" and (el.get("unit") or "kg") == "lb":
                        value = round(value * 0.45359237, 3)
                    yield typ, el.get("sourceName") or "", int(ts.timestamp()), value
        if el.tag in ("Record", "Workout", "ActivitySummary", "Correlation"):
            el.clear()


# The XML inside the zip is named after the phone's language: "eksport.xml" on a Polish
# iPhone (HOM-299). export_cda.xml (clinical documents) is a different format.
APPLE_XML = ("export.xml", "eksport.xml")


def apple_points(root):
    """Apple Health export (zip or export.xml) → selected records; later exports win."""
    seen = {}
    for path in _export_files(root, "apple", (".zip", ".xml")):
        if path.lower().endswith(".xml"):
            with open(path, "rb") as f:
                recs = list(_apple_records(f))
        else:
            with zipfile.ZipFile(path) as z:
                member = next((n for n in z.namelist()
                               if n.rsplit("/", 1)[-1] in APPLE_XML), None)
                if member is None:
                    continue
                with z.open(member) as f:
                    recs = list(_apple_records(f))
        for typ, src, ts, value in recs:
            seen[(typ, src, ts)] = value
    return [line("apple", {"typ": typ, "zrodlo": src}, {"wartosc": value}, ts)
            for (typ, src, ts), value in sorted(seen.items())]


def points(root):
    return withings_points(root) + tanita_points(root) + garmin_points(root) + apple_points(root)


class Influx:
    """Minimal InfluxDB 1.x HTTP client (stdlib only)."""

    def __init__(self, url, db, user, password, opener=urllib.request.urlopen, reader=""):
        self.url, self.db, self.opener, self.reader = url.rstrip("/"), db, opener, reader
        self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()

    def _post(self, path, params, data=b""):
        req = urllib.request.Request(f"{self.url}{path}?{urllib.parse.urlencode(params)}",
                                     data=data, method="POST", headers={"Authorization": self.auth})
        with self.opener(req, timeout=60) as r:
            return r.read()

    def query(self, q):
        return self._post("/query", {"q": q})

    def write(self, rows, batch=5000):
        for i in range(0, len(rows), batch):
            self._post("/write", {"db": self.db, "precision": "s"},
                       ("\n".join(rows[i:i + batch]) + "\n").encode())


def load(root, influx, rebuild=False):
    rows = points(root)
    if rebuild:
        influx.query(f'DROP DATABASE "{influx.db}"')
    influx.query(f'CREATE DATABASE "{influx.db}"')
    if getattr(influx, "reader", ""):       # Grafana's read-only user (created by the image)
        influx.query(f'GRANT READ ON "{influx.db}" TO "{influx.reader}"')
    influx.write(rows)
    return len(rows)
