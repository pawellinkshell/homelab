#!/usr/bin/env python3
"""Tests for the health collector (HOM-278): append-only archive, pulls with fake APIs, and the
rebuild of the charts database from the archive. Synthetic numbers only, no real health data.
Run: python3 .ai/modules/zdrowie/kod/zbieracz/test_zbieracz.py"""
import datetime
import json
import os
import stat
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import archiwum  # noqa: E402
import wykresy  # noqa: E402
import zbieracz  # noqa: E402

DAY = datetime.date(2026, 11, 10)
T0 = datetime.datetime(2026, 11, 14, 6, 30, tzinfo=datetime.timezone.utc)


class FakeInflux:
    db = "Zdrowie"

    def __init__(self):
        self.points, self.queries = {}, []

    def query(self, q):
        self.queries.append(q)
        if q.startswith("DROP"):
            self.points = {}

    def write(self, rows):
        for r in rows:                      # same series + timestamp = same point (Influx rule)
            series_fields, ts = r.rsplit(" ", 1)
            series, fields = series_fields.split(" ", 1)
            self.points.setdefault((series, ts), {}).update(
                dict(f.split("=", 1) for f in fields.split(",")))


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.join(self.tmp.name, "surowe")
        self.env = mock.patch.multiple(
            zbieracz, ARCHIVE=self.root, STATE_DIR=os.path.join(self.tmp.name, "stan"),
            SECRETS=os.path.join(self.tmp.name, "sekrety"),
            W_CLIENT_ID=os.path.join(self.tmp.name, "sekrety", "withings-client-id"),
            W_CLIENT_SECRET=os.path.join(self.tmp.name, "sekrety", "withings-client-secret"),
            W_REFRESH=os.path.join(self.tmp.name, "sekrety", "withings-refresh"),
            GARMIN_TOKENS=os.path.join(self.tmp.name, "sekrety", "garmin-tokeny"),
            TANITA_CSV=os.path.join(self.tmp.name, "tanita", "tanita.csv"),
            INBOX=os.path.join(self.tmp.name, "do-importu"),
            PUB_DIR=os.path.join(self.tmp.name, "pub"))
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def files(self, source):
        out = []
        for d, _, fs in os.walk(os.path.join(self.root, source)):
            out += [os.path.join(d, f) for f in fs]
        return sorted(out)


class ArchiveTest(Tmp):
    def test_write_once_and_versions(self):
        self.assertEqual(archiwum.save(self.root, "garmin", DAY, "sen", b"a", now=T0), "nowy")
        self.assertEqual(archiwum.save(self.root, "garmin", DAY, "sen", b"a", now=T0), "bez-zmian")
        later = T0 + datetime.timedelta(hours=1)
        self.assertEqual(archiwum.save(self.root, "garmin", DAY, "sen", b"b", now=later), "wersja")
        # an older content again is not a new version
        self.assertEqual(archiwum.save(self.root, "garmin", DAY, "sen", b"a", now=later), "bez-zmian")
        files = self.files("garmin")
        self.assertEqual([os.path.basename(f) for f in files],
                         ["2026-11-10-sen.json", "2026-11-10-sen.v20261114T073000Z.json"])
        for f in files:
            self.assertFalse(os.stat(f).st_mode & stat.S_IWUSR, f)   # read-only
        with open(files[0], "rb") as f:
            self.assertEqual(f.read(), b"a")                         # first version untouched
        latest = list(archiwum.latest(self.root, "garmin"))
        self.assertEqual(len(latest), 1)
        self.assertTrue(latest[0][3].endswith(".v20261114T073000Z.json"))

    def test_same_second_never_overwrites(self):
        archiwum.save(self.root, "garmin", DAY, "sen", b"a", now=T0)
        archiwum.save(self.root, "garmin", DAY, "sen", b"b", now=T0)
        self.assertEqual(archiwum.save(self.root, "garmin", DAY, "sen", b"c", now=T0), "bez-zmian")
        self.assertEqual(len(self.files("garmin")), 2)

    def test_inbox_import_once_and_keeps_source(self):
        d = os.path.join(self.tmp.name, "do-importu", "withings")
        os.makedirs(d)
        with open(os.path.join(d, "data_X.zip"), "wb") as f:
            f.write(b"zip-bytes")
        with open(os.path.join(d, ".partial"), "wb") as f:
            f.write(b"in transfer")
        fresh = os.path.getmtime(os.path.join(d, "data_X.zip"))
        self.assertEqual(zbieracz.import_inbox(now=fresh + 60), 0)      # may still be copying
        self.assertEqual(zbieracz.import_inbox(now=fresh + 601), 1)
        self.assertEqual(zbieracz.import_inbox(now=fresh + 700), 0)
        self.assertEqual(len(self.files("withings")), 1)
        self.assertTrue(os.path.exists(os.path.join(d, "data_X.zip")))
        state = zbieracz.load_state()["importy"]["withings"]
        self.assertIsNone(state["blad"])

    def test_bad_name(self):
        with self.assertRaises(ValueError):
            archiwum.save(self.root, "garmin", DAY, "../x", b"a")

    def test_import_export_once(self):
        src = os.path.join(self.tmp.name, "eksport garmin.zip")
        with open(src, "wb") as f:
            f.write(b"zip")
        p, how = archiwum.import_export(self.root, "garmin", src, now=T0)
        self.assertEqual(how, "nowy")
        self.assertTrue(p.endswith("/garmin/eksport/20261114T063000Z-eksport_garmin.zip"))
        self.assertEqual(archiwum.import_export(self.root, "garmin", src)[1], "bez-zmian")
        self.assertEqual(list(archiwum.latest(self.root, "garmin")), [])   # exports not loaded


def withings_page(groups, more=0, offset=0):
    return json.dumps({"status": 0, "body": {"measuregrps": groups, "more": more,
                                             "offset": offset}}).encode()


def group(gid, date, modified, measures, deleted=0):
    return {"grpid": gid, "date": date, "modified": modified, "deviceid": "dev1",
            "attrib": 0, "category": 1, "deleted": deleted,
            "measures": [{"type": t, "value": v, "unit": u} for t, v, u in measures]}


class WithingsTest(Tmp):
    def secrets(self):
        os.makedirs(os.path.dirname(zbieracz.W_REFRESH), exist_ok=True)
        for p, v in ((zbieracz.W_CLIENT_ID, "cid"), (zbieracz.W_CLIENT_SECRET, "csec"),
                     (zbieracz.W_REFRESH, "r1")):
            with open(p, "w") as f:
                f.write(v)

    def fake_post(self, pages):
        calls = []

        def post(url, params, token=None):
            calls.append((url, dict(params), token))
            if url == zbieracz.W_TOKEN_URL:
                n = len([c for c in calls if c[0] == url])
                return json.dumps({"status": 0, "body": {"access_token": f"a{n}",
                                                         "refresh_token": f"r{n + 1}"}}).encode()
            return pages.pop(0)
        return post, calls

    def test_missing_secret_is_waiting_not_error(self):
        ok = zbieracz.run_once(["withings"], now=T0.timestamp(), influx=FakeInflux())
        self.assertTrue(ok)
        e = zbieracz.load_state()["zrodla"]["withings"]
        self.assertIn("czeka na konfigurację", e["blad"])
        self.assertNotIn("ostatni_sukces", e)

    def test_full_history_paging_and_refresh_rotation(self):
        self.secrets()
        pages = [withings_page([group(1, 1700000000, 1700000000, [(10, 120, 0), (9, 80, 0)])],
                               more=1, offset=1),
                 withings_page([group(2, 1700086400, 1700086400, [(1, 72500, -3)])])]
        post, calls = self.fake_post(pages)
        n = zbieracz.pull_withings(T0.timestamp(), post=post)
        self.assertEqual(n, 2)
        self.assertEqual(calls[1][1]["lastupdate"], 0)            # first run: whole history
        self.assertEqual(calls[2][1]["offset"], 1)
        self.assertEqual(calls[1][2], "a1")
        with open(zbieracz.W_REFRESH) as f:
            self.assertEqual(f.read(), "r2")                       # rotated token saved
        self.assertEqual(oct(os.stat(zbieracz.W_REFRESH).st_mode & 0o777), "0o600")
        self.assertEqual(zbieracz.load_state()["withings_lastupdate"], int(T0.timestamp()) - 86400)
        rows = wykresy.withings_points(self.root)
        self.assertIn("withings,typ=cisnienie_skurczowe,urzadzenie=dev1 wartosc=120.0 1700000000", rows)
        self.assertIn("withings,typ=waga,urzadzenie=dev1 wartosc=72.5 1700086400", rows)

    def test_edited_and_deleted_groups(self):
        self.secrets()
        root = self.root
        archiwum.save(root, "withings", DAY, "getmeas_a_0",
                      withings_page([group(1, 1700000000, 10, [(1, 70000, -3)]),
                                     group(2, 1700000100, 10, [(1, 71000, -3)])]))
        archiwum.save(root, "withings", DAY, "getmeas_b_0",
                      withings_page([group(1, 1700000000, 20, [(1, 70500, -3)]),
                                     group(2, 1700000100, 20, [], deleted=1)]))
        rows = wykresy.withings_points(root)
        self.assertEqual(rows, ["withings,typ=waga,urzadzenie=dev1 wartosc=70.5 1700000000"])


TANITA_HEADER = ("Date,Weight,BMI,BodyFat,BodyWater,BoneMass,MetabolicAge,MuscleMass,"
                 "PhysiqueRating,ProteinMass,VisceralFat,BasalMetabolism,HeartRate,"
                 "SkeletalMuscleMass,User,Source\n")


class TanitaTest(Tmp):
    def write_csv(self, rows):
        os.makedirs(os.path.dirname(zbieracz.TANITA_CSV), exist_ok=True)
        with open(zbieracz.TANITA_CSV, "w") as f:
            f.write(TANITA_HEADER + "".join(rows))

    def test_snapshot_only_on_change(self):
        with self.assertRaises(zbieracz.Missing):
            zbieracz.pull_tanita(DAY)
        self.write_csv(["2026-11-09 07:00:00,70.1,22.1,15.2,60.1,3.1,30,56.2,5,0,4,1700,0,0,,RD-545\n"])
        self.assertEqual(zbieracz.pull_tanita(DAY), 1)
        self.assertEqual(zbieracz.pull_tanita(DAY), 0)
        self.write_csv(["2026-11-09 07:00:00,70.1,22.1,15.2,60.1,3.1,30,56.2,5,0,4,1700,0,0,,RD-545\n",
                        "2026-11-10 07:00:00,70.3,22.2,15.1,60.2,3.1,30,56.3,5,0,4,1702,0,0,,RD-545\n"])
        self.assertEqual(zbieracz.pull_tanita(DAY + datetime.timedelta(days=1)), 1)
        rows = wykresy.tanita_points(self.root)
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0].startswith("tanita basalmetabolism=1700i,bmi=22.1,"), rows[0])
        self.assertNotIn("heartrate", rows[0])                  # zero = not measured

    def test_mytanita_export_is_charted_and_snapshot_wins(self):
        inbox = os.path.join(self.tmp.name, "inbox", "tanita")
        os.makedirs(inbox)
        cols = ['Date', '"Weight (kg)"', 'BMI', '"Body Fat (%)"', '"Visc Fat"',
                '"Muscle Quality"', '"Muscle mass - right arm"', '"Heart rate"']
        path = os.path.join(inbox, "mytanita.csv")
        with open(path, "w") as f:
            f.write(",".join(cols) + "\n"
                    '"2021-08-10 07:30:00",80.5,24.1,20.5,7.5,50.0,3.5,-\n'
                    '"2026-11-09 07:00:00",99.9,30.0,30.0,9.0,-,-,-\n')
        archiwum.import_export(self.root, "tanita", path)
        rows = wykresy.tanita_points(self.root)
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0].startswith(
            "tanita bmi=24.1,bodyfat=20.5,jakosc_miesni=50.0,miesnie_prawa_reka=3.5,"
            "visceralfat=7i,weight=80.5 "), rows[0])
        self.assertNotIn("heartrate", rows[0])                  # '-' = not measured
        self.write_csv(["2026-11-09 07:00:00,70.1,22.1,15.2,60.1,3.1,30,56.2,5,0,4,1700,0,0,,RD-545\n"])
        zbieracz.pull_tanita(DAY)
        rows = wykresy.tanita_points(self.root)
        self.assertEqual(len(rows), 2)
        self.assertIn("weight=70.1", rows[1])                   # API snapshot replaces export row

    def test_bad_cells_are_skipped_not_raised(self):
        self.write_csv(["2026-11-09 07:00:00,70.1,x,15.2,60.1,3.1,30,56.2,5,0,4,1700,0,0,,RD-545\n",
                        "zła data,70.1,22.1,15.2,60.1,3.1,30,56.2,5,0,4,1700,0,0,,RD-545\n"])
        zbieracz.pull_tanita(DAY)
        rows = wykresy.tanita_points(self.root)
        self.assertEqual(len(rows), 1)
        self.assertNotIn("bmi=", rows[0])
        self.assertEqual(wykresy._num("72,5"), 72.5)


class AppleTest(Tmp):
    XML = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE HealthData [\n<!ELEMENT HealthData ANY>\n]>\n'
           '<HealthData locale="pl_PL"><ExportDate value="2026-11-14 10:00:00 +0100"/>'
           '<Record type="HKQuantityTypeIdentifierBloodPressureSystolic" sourceName="Withings" '
           'unit="mmHg" startDate="2024-03-01 08:00:00 +0100" endDate="2024-03-01 08:00:00 +0100" value="120"/>'
           '<Record type="HKQuantityTypeIdentifierBloodPressureDiastolic" sourceName="Withings" '
           'unit="mmHg" startDate="2024-03-01 08:00:00 +0100" endDate="2024-03-01 08:00:00 +0100" value="80"/>'
           '<Record type="HKQuantityTypeIdentifierStepCount" sourceName="iPhone" unit="count" '
           'startDate="2024-03-01 08:00:00 +0100" endDate="2024-03-01 09:00:00 +0100" value="500"/>'
           '<Record type="HKQuantityTypeIdentifierBodyMass" sourceName="Withings" unit="lb" '
           'startDate="2024-03-02 08:00:00 +0100" endDate="2024-03-02 08:00:00 +0100" value="200"/>'
           '</HealthData>\n')

    def test_apple_export_zip_gives_withings_history(self):
        self._apple_zip("export.xml")

    def test_apple_export_from_polish_iphone(self):            # HOM-299: eksport.xml inside
        self._apple_zip("eksport.xml")

    def _apple_zip(self, member):
        import zipfile
        inbox = os.path.join(self.tmp.name, "inbox")
        os.makedirs(inbox)
        path = os.path.join(inbox, "eksport.zip")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("apple_health_export/export_cda.xml", "<ClinicalDocument/>")
            z.writestr(f"apple_health_export/{member}", self.XML)
        archiwum.import_export(self.root, "apple", path)
        rows = wykresy.apple_points(self.root)
        ts = int(datetime.datetime(2024, 3, 1, 7, 0, tzinfo=datetime.timezone.utc).timestamp())
        self.assertEqual(rows[0], f"apple,typ=cisnienie_rozkurczowe,zrodlo=Withings wartosc=80.0 {ts}")
        self.assertEqual(rows[1], f"apple,typ=cisnienie_skurczowe,zrodlo=Withings wartosc=120.0 {ts}")
        self.assertIn("typ=waga", rows[2])
        self.assertIn("wartosc=90.718", rows[2])                 # lb → kg
        self.assertEqual(len(rows), 3)                           # steps ignored
        self.assertEqual(rows, wykresy.apple_points(self.root))
        self.assertTrue(set(rows) <= set(wykresy.points(self.root)))


class WithingsExport(Tmp):
    """Health Mate „Download my data” zip (HOM-328); all values below are made up."""

    def _zip(self, name="data_ABC_1.zip", **extra):
        import zipfile
        inbox = os.path.join(self.tmp.name, "inbox")
        os.makedirs(inbox, exist_ok=True)
        path = os.path.join(inbox, name)
        files = {
            "bp.csv": 'Date,"Heart rate",Systolic,Diastolic,Comments\n'
                      '"2024-03-01 08:00:00",61,120,80,\n'
                      '"2024-07-01 08:00:00",,121,81,\n'
                      '"2024-07-02 08:00:00",62,,,\n'
                      '"zła data",60,120,80,\n',
            "weight.csv": 'Date,"Weight (kg)","Fat mass (kg)","Bone mass (kg)","Muscle mass (kg)",'
                          '"Hydration (kg)",Comments\n'
                          '"2023-01-05 07:30:00",80.5,,,,,\n'
                          '"2023-01-05 07:30:00",80.25,,,,,\n'
                          '"2023-01-06 07:30:00",x,,,,,\n',
            "height.csv": 'Date,"Height (m)",Comments\n"2022-05-12 10:00:00",1.80,\n',
            "other.csv": 'type,date,value,unit,position\n'
                         '"QRS interval duration","2024-03-01 09:00:00",90,,\n'
                         '"Atrial fibrillation result","2024-03-01 09:00:00",0,,\n'
                         '"Nowy typ (test)","2024-03-01 09:00:00",5,,\n',
            "aggregates_steps.csv": "date,value\n2022-05-01,1234\n",
            "signal.csv": "date,type,frequency,duration,wearposition,signal\n"
                          '2024-03-01T09:00:00+01:00,x,300,30,1,"1,2,3"\n',
            "raw_tracker_steps.csv": "start,duration,value\n2022-05-01T10:00:00+02:00,[60],[10]\n",
            "README.txt": "x",
        }
        files.update(extra)
        with zipfile.ZipFile(path, "w") as z:
            for n, body in files.items():
                z.writestr(n, body)
        return archiwum.import_export(self.root, "withings", path)[0]

    @staticmethod
    def _ts(*a):
        return int(datetime.datetime(*a, tzinfo=wykresy.TZ).timestamp())

    def test_export_csvs_are_charted_in_local_time(self):
        self._zip()
        rows = wykresy.withings_points(self.root)
        ts = self._ts(2024, 3, 1, 8)
        self.assertEqual(ts, int(datetime.datetime(2024, 3, 1, 7, tzinfo=datetime.timezone.utc)
                                 .timestamp()))                  # CET = UTC+1
        self.assertIn(f"withings,typ=cisnienie_skurczowe,zrodlo=eksport wartosc=120.0 {ts}", rows)
        self.assertIn(f"withings,typ=cisnienie_rozkurczowe,zrodlo=eksport wartosc=80.0 {ts}", rows)
        self.assertIn(f"withings,typ=tetno,zrodlo=eksport wartosc=61.0 {ts}", rows)
        self.assertIn(f"withings,typ=cisnienie_skurczowe,zrodlo=eksport wartosc=121.0 "
                      f"{self._ts(2024, 7, 1, 8)}", rows)            # CEST: summer time
        self.assertIn(f"withings,typ=tetno,zrodlo=eksport wartosc=62.0 {self._ts(2024, 7, 2, 8)}",
                      rows)
        self.assertIn(f"withings,typ=waga,zrodlo=eksport wartosc=80.25 "
                      f"{self._ts(2023, 1, 5, 7, 30)}", rows)        # same time twice: last wins
        self.assertIn(f"withings,typ=wzrost,zrodlo=eksport wartosc=1.8 "
                      f"{self._ts(2022, 5, 12, 10)}", rows)
        t9 = self._ts(2024, 3, 1, 9)
        self.assertIn(f"withings,typ=qrs,zrodlo=eksport wartosc=90.0 {t9}", rows)
        self.assertIn(f"withings,typ=ekg_migotanie,zrodlo=eksport wartosc=0.0 {t9}", rows)
        self.assertIn(f"withings,typ=nowy_typ_test,zrodlo=eksport wartosc=5.0 {t9}", rows)
        self.assertIn(f"withings,typ=kroki,zrodlo=eksport wartosc=1234.0 "
                      f"{self._ts(2022, 5, 1)}", rows)
        # 6 bp + 1 waga + 1 wzrost + 3 other + 1 kroki; bad dates/values, ECG waveforms and
        # tracker samples are not charted
        self.assertEqual(len(rows), 6 + 1 + 1 + 3 + 1)
        self.assertEqual(rows, wykresy.withings_points(self.root))
        self.assertTrue(set(rows) <= set(wykresy.points(self.root)))

    def test_api_wins_and_apple_copy_is_dropped(self):
        self._zip()
        ts = self._ts(2024, 3, 1, 8)
        page = withings_page([group(1, ts, ts, [(10, 120, 0)])])
        archiwum.save(self.root, "withings", datetime.date(2024, 3, 1), "getmeas_x_0", page)
        apple = os.path.join(self.tmp.name, "apple.xml")
        with open(apple, "w") as f:
            f.write('<?xml version="1.0"?>\n<HealthData>'
                    '<Record type="HKQuantityTypeIdentifierBloodPressureDiastolic" '
                    'sourceName="Withings" unit="mmHg" startDate="2024-03-01 08:00:00 +0100" '
                    'endDate="2024-03-01 08:00:00 +0100" value="80"/>'
                    '<Record type="HKQuantityTypeIdentifierBloodPressureDiastolic" '
                    'sourceName="Withings" unit="mmHg" startDate="2024-03-02 08:00:00 +0100" '
                    'endDate="2024-03-02 08:00:00 +0100" value="79"/>'
                    '<Record type="HKQuantityTypeIdentifierBodyMass" sourceName="Zdrowie" '
                    'unit="kg" startDate="2024-03-01 08:00:00 +0100" '
                    'endDate="2024-03-01 08:00:00 +0100" value="70"/>'
                    '</HealthData>\n')
        archiwum.import_export(self.root, "apple", apple)
        rows = wykresy.points(self.root)
        sys_rows = [r for r in rows if r.startswith("withings,typ=cisnienie_skurczowe")
                    and r.endswith(f" {ts}")]
        self.assertEqual(sys_rows, [f"withings,typ=cisnienie_skurczowe,urzadzenie=dev1 "
                                    f"wartosc=120.0 {ts}"])       # API, no export duplicate
        self.assertIn(f"withings,typ=cisnienie_rozkurczowe,zrodlo=eksport wartosc=80.0 {ts}", rows)
        apple_rows = [r for r in rows if r.startswith("apple,")]
        self.assertEqual(len(apple_rows), 2)                     # Withings copy at ts dropped
        self.assertTrue(any("zrodlo=Zdrowie" in r for r in apple_rows))
        self.assertTrue(any(r.endswith(f" {ts + 86400}") for r in apple_rows))

    def test_later_export_wins_and_rebuild_is_stable(self):
        self._zip("data_ABC_1.zip")
        self._zip("data_ABC_2.zip", **{"height.csv": 'Date,"Height (m)",Comments\n'
                                                     '"2022-05-12 10:00:00",1.81,\n'})
        rows = wykresy.withings_points(self.root)
        self.assertEqual([r for r in rows if "typ=wzrost" in r],
                         [f"withings,typ=wzrost,zrodlo=eksport wartosc=1.81 "
                          f"{self._ts(2022, 5, 12, 10)}"])
        a, b = FakeInflux(), FakeInflux()
        wykresy.load(self.root, a, rebuild=True)
        wykresy.load(self.root, b, rebuild=True)
        self.assertEqual(a.points, b.points)
        self.assertTrue(a.points)

    def test_hand_copied_unstamped_export_is_oldest(self):
        later = self._zip("data_ABC_9.zip", **{"height.csv": 'Date,"Height (m)",Comments\n'
                                                             '"2022-05-12 10:00:00",1.82,\n'})
        self.assertRegex(os.path.basename(later), r"^\d{8}T\d{6}Z-")
        d = os.path.dirname(later)
        first = self._zip("data_ABC_1.zip")          # 1.80, then moved to an unstamped name
        os.rename(first, os.path.join(d, "data_ABC_1.zip"))
        rows = [r for r in wykresy.withings_points(self.root) if "typ=wzrost" in r]
        self.assertEqual(rows, [f"withings,typ=wzrost,zrodlo=eksport wartosc=1.82 "
                                f"{self._ts(2022, 5, 12, 10)}"])

    def test_zip_without_known_csvs_gives_nothing(self):
        import zipfile
        path = os.path.join(self.tmp.name, "inny.zip")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("README.txt", "x")
        archiwum.import_export(self.root, "withings", path)
        self.assertEqual(wykresy.withings_points(self.root), [])


class FakeGarmin:
    class ActivityDownloadFormat:
        ORIGINAL = "orig"

    def __init__(self, fail=()):
        self.fail, self.downloads = set(fail), []

    def __getattr__(self, name):
        if not name.startswith("get_"):
            raise AttributeError(name)

        def call(*a):
            if name in self.fail:
                raise ConnectionError("x")
            if name == "get_user_summary":
                return {"totalSteps": 1000 + int(a[0][-2:]), "restingHeartRate": 50}
            if name == "get_sleep_data":
                return {"dailySleepDTO": {"sleepTimeSeconds": 25000,
                                          "sleepScores": {"overall": {"value": 80}}}}
            if name == "get_activities_by_date":
                return [{"activityId": 111}] if a[0].endswith("11") else []
            return {"day": a[0]}
        return call

    def download_activity(self, aid, dl_fmt=None):
        self.downloads.append((aid, dl_fmt))
        return b"PK-fit"


class GarminTest(Tmp):
    def test_days_back_not_today_and_fit(self):
        g = FakeGarmin()
        n = zbieracz.pull_garmin(datetime.date(2026, 11, 14), client=g)
        days = sorted({os.path.basename(f)[:10] for f in self.files("garmin")
                       if f.endswith(".json")})
        self.assertEqual(days, ["2026-11-11", "2026-11-12", "2026-11-13"])
        self.assertEqual(g.downloads, [(111, "orig")])
        self.assertTrue(os.path.exists(os.path.join(self.root, "garmin", "fit", "2026", "11", "111.zip")))
        self.assertEqual(n, 3 * (len(zbieracz.GARMIN_DAILY) + 1) + 1)
        self.assertEqual(zbieracz.pull_garmin(datetime.date(2026, 11, 14), client=g), 0)
        self.assertEqual(len(g.downloads), 1)                   # FIT never fetched twice
        rows = wykresy.garmin_points(self.root)
        self.assertEqual(len(rows), 3)
        self.assertIn("kroki=1011.0", rows[0])

    def test_partial_failure_is_ok_total_failure_is_error(self):
        zbieracz.pull_garmin(datetime.date(2026, 11, 14), client=FakeGarmin(fail={"get_hrv_data"}))
        everything = {m for m, _ in zbieracz.GARMIN_DAILY.values()} | {"get_activities_by_date"}
        with self.assertRaises(RuntimeError):
            zbieracz.pull_garmin(datetime.date(2026, 11, 14), client=FakeGarmin(fail=everything))


class RebuildTest(Tmp):
    """Acceptance (HOM-278): the charts database can be rebuilt from the archive alone."""

    def fill(self):
        zbieracz.pull_garmin(datetime.date(2026, 11, 14), client=FakeGarmin())
        archiwum.save(self.root, "withings", DAY, "getmeas_a_0",
                      withings_page([group(1, 1700000000, 1, [(10, 120, 0), (9, 80, 0), (11, 60, 0)])]))
        os.makedirs(os.path.dirname(zbieracz.TANITA_CSV), exist_ok=True)
        with open(zbieracz.TANITA_CSV, "w") as f:
            f.write(TANITA_HEADER +
                    "2026-11-09 07:00:00,70.1,22.1,15.2,60.1,3.1,30,56.2,5,0,4,1700,0,0,,RD-545\n")
        zbieracz.pull_tanita(DAY)

    def test_rebuild_equals_incremental_and_is_repeatable(self):
        self.fill()
        incremental = FakeInflux()
        wykresy.load(self.root, incremental)
        wykresy.load(self.root, incremental)                    # daily reload: idempotent
        rebuilt = FakeInflux()
        rebuilt.points = {("stale", "1"): {"x": "1"}}           # rubbish from before
        n = wykresy.load(self.root, rebuilt, rebuild=True)
        self.assertEqual(rebuilt.queries, ['DROP DATABASE "Zdrowie"', 'CREATE DATABASE "Zdrowie"'])
        self.assertEqual(rebuilt.points, incremental.points)
        self.assertEqual(n, 3 + 1 + 3)                          # 3 BP types, 1 weighing, 3 days
        self.assertEqual(wykresy.points(self.root), wykresy.points(self.root))

    def test_run_once_state_has_no_values(self):
        self.fill()
        with open(zbieracz.TANITA_CSV, "a") as f:
            f.write("2026-11-10 07:00:00,70.3,22.2,15.1,60.2,3.1,30,56.3,5,0,4,1702,0,0,,RD-545\n")
        ok = zbieracz.run_once(["tanita"], now=T0.timestamp(), influx=FakeInflux(),
                               pullers={"tanita": lambda: zbieracz.pull_tanita(DAY)})
        self.assertTrue(ok)
        s = zbieracz.load_state()
        self.assertEqual(s["zrodla"]["tanita"]["ostatni_sukces"], int(T0.timestamp()))
        self.assertEqual(s["wykresy"]["punkty"], 7 + 1)
        text = json.dumps(s)
        for value in ("70.3", "1702", "120"):
            self.assertNotIn(value, text)

    def test_influx_down_marks_charts_not_sources(self):
        class Down(FakeInflux):
            def query(self, q):
                raise OSError("refused")
        ok = zbieracz.run_once(["tanita"], now=T0.timestamp(), influx=Down(),
                               pullers={"tanita": lambda: 0})
        self.assertFalse(ok)
        s = zbieracz.load_state()
        self.assertIsNone(s["zrodla"]["tanita"]["blad"])
        self.assertEqual(s["wykresy"]["blad"], "OSError")          # no message: could quote a value


class SummaryTest(Tmp):
    """HOM-1992: the published file has source states and the age of the data, nothing else."""
    T = int(T0.timestamp())

    def read(self):
        with open(os.path.join(zbieracz.PUB_DIR, "summary.json"), encoding="utf-8") as f:
            return json.load(f)

    def pull(self, now, influx=None, sources=None, **pullers):
        def withings():
            raise zbieracz.Missing("brak withings-refresh")
        zbieracz.run_once(sources, now=now, influx=influx or FakeInflux(),
                          pullers={"garmin": lambda: 1, "tanita": lambda: 1, "withings": withings, **pullers})
        return self.read()

    def at(self, ts):
        return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()

    def test_good_pull_and_unconfigured_source(self):
        got = self.pull(self.T)
        self.assertEqual(got, {"schema": 1, "generated_at": self.at(self.T), "pairs": [
            ["Garmin", "OK 14.11 07:30"], ["Withings", "czeka na konfigurację"],
            ["Tanita", "OK 14.11 07:30"], ["Wykresy", "OK 14.11 07:30"]]})
        sample = os.path.join(os.path.dirname(os.path.abspath(zbieracz.__file__)), "..", "summary.sample.json")
        with open(sample, encoding="utf-8") as f:
            sample = json.load(f)
        self.assertEqual(sorted(sample), sorted(got))
        self.assertEqual([k for k, _ in sample["pairs"]], [k for k, _ in got["pairs"]])

    def test_partial_failure_keeps_the_date_and_hides_the_message(self):
        def fail():
            raise ValueError("weight 70.3")
        self.pull(self.T)
        got = self.pull(self.T + 86400, garmin=fail)
        self.assertEqual(got["generated_at"], self.at(self.T))
        self.assertEqual(got["error"], "Garmin: ValueError")
        self.assertEqual(got["pairs"][0], ["Garmin", "błąd, ostatnio OK 14.11 07:30"])
        self.assertNotIn("70.3", json.dumps(got))
        got = self.pull(self.T + 90000, sources=["garmin"])     # one source by hand: tanita is still older
        self.assertNotIn("error", got)
        self.assertEqual(got["generated_at"], self.at(self.T + 86400))

    def test_charts_failure_keeps_their_last_success(self):
        class Down(FakeInflux):
            def query(self, q):
                raise OSError("refused")
        self.pull(self.T)
        for day in (1, 2):
            got = self.pull(self.T + day * 86400, influx=Down())
            self.assertEqual((got["generated_at"], got["error"]), (self.at(self.T), "Wykresy: OSError"))

    def test_states_without_a_date(self):
        got = zbieracz.summary({})
        self.assertNotIn("generated_at", got)
        self.assertIn("Garmin: brak udanego odczytu", got["error"])
        # a source that worked once and lost its login is an error, not an owner step to come
        s = {"zrodla": {k: {"ostatni_sukces": self.T, "blad": None} for k in zbieracz.SOURCES},
             "wykresy": {"ts": self.T, "punkty": 5, "blad": None}}      # the state from before HOM-1992
        self.assertEqual(zbieracz.summary(s)["generated_at"], self.at(self.T))
        s["zrodla"]["withings"]["blad"] = "czeka na konfigurację: brak withings-refresh"
        self.assertEqual(zbieracz.summary(s)["error"], "Withings: czeka na konfigurację")

    def test_interrupted_write_leaves_the_previous_file(self):
        before = self.pull(self.T)
        for broken in ("fsync", "replace"):
            with mock.patch.object(zbieracz.os, broken, side_effect=OSError("disk")):
                zbieracz.publish()              # logged, not raised
            self.assertEqual(self.read(), before)
        path = os.path.join(zbieracz.PUB_DIR, "summary.json")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode) & 0o044, 0o044)    # another container reads it

    def test_loop_publishes_the_saved_state_at_start(self):
        s = {"zrodla": {"garmin": {"ostatnia_proba": time.time(), "ostatni_sukces": self.T}}}
        zbieracz.save_state(s)
        with mock.patch.object(zbieracz, "run_once") as run, \
             mock.patch.object(zbieracz.time, "sleep", side_effect=KeyboardInterrupt), \
             self.assertRaises(KeyboardInterrupt):
            zbieracz.loop()
        run.assert_not_called()
        self.assertEqual(self.read()["pairs"][0], ["Garmin", "OK 14.11 07:30"])


class LineProtocolTest(unittest.TestCase):
    def test_grafana_reader_gets_read_grant(self):
        influx = FakeInflux()
        influx.reader = "grafana"
        with tempfile.TemporaryDirectory() as root:
            wykresy.load(root, influx)
        self.assertIn('GRANT READ ON "Zdrowie" TO "grafana"', influx.queries)

    def test_escaping(self):
        self.assertEqual(wykresy.line("m", {"a b": "x,y", "e": ""}, {"f": 1, "g": "q\""}, 5),
                         'm,a\\ b=x\\,y f=1i,g="q\\"" 5')


if __name__ == "__main__":
    unittest.main(verbosity=1)
