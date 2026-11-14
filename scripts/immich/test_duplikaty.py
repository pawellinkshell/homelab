"""Tests for the read-only duplicate report (HOM-9)."""
import unittest

import duplikaty as d


def zasob(i, w=4032, h=3024, ext="heic", size=3_000_000, fav=False,
          created="2026-01-01T00:00:00Z", device="iphone"):
    return {"id": i, "originalFileName": f"IMG_{i}.{ext}", "isFavorite": fav,
            "createdAt": created, "deviceId": device,
            "fileCreatedAt": "2023-05-01T10:00:00Z",
            "exifInfo": {"exifImageWidth": w, "exifImageHeight": h,
                         "fileSizeInByte": size, "latitude": 52.0,
                         "dateTimeOriginal": "2023-05-01", "model": "iPhone"}}


class Wybor(unittest.TestCase):
    def test_wieksza_rozdzielczosc_wygrywa(self):
        a, b = zasob("a", w=2048, h=1536, ext="jpg"), zasob("b")
        self.assertEqual(d.wybierz([a, b])["id"], "b")

    def test_ulubiony_zostaje_mimo_gorszej_jakosci(self):
        a, b = zasob("a", w=1024, h=768, fav=True), zasob("b")
        self.assertEqual(d.wybierz([a, b])["id"], "a")

    def test_heic_przed_jpg_przy_tej_samej_rozdzielczosci(self):
        a, b = zasob("a", ext="jpg", size=5_000_000), zasob("b", ext="heic")
        self.assertEqual(d.wybierz([a, b])["id"], "b")

    def test_remis_starszy_upload(self):
        a = zasob("a", created="2026-02-01T00:00:00Z")
        b = zasob("b", created="2026-01-01T00:00:00Z")
        self.assertEqual(d.wybierz([a, b])["id"], "b")


class Raport(unittest.TestCase):
    def test_liczby(self):
        grupy = [
            {"duplicateId": "g1", "assets": [
                zasob("a"),
                zasob("b", ext="jpg", w=2048, h=1536, size=1_000_000,
                      device="immich-go")]},
            {"duplicateId": "g2", "assets": [
                zasob("c"), zasob("d"), zasob("e", size=1_000_000)]},
            {"duplicateId": "g3", "assets": [zasob("f")]},
        ]
        w = d.analizuj(grupy)
        self.assertEqual(w["grupy"], 2)  # g3 has one asset: skipped
        self.assertEqual(w["zasoby_w_grupach"], 5)
        self.assertEqual(w["do_kosza"], 3)
        # g1: b (1 MB); g2: c wins (oldest of equal c/d), d (3 MB) + e (1 MB)
        self.assertEqual(w["bajty_do_odzyskania"], 5_000_000)
        self.assertEqual(w["kosz_wg_urzadzenia"]["immich-go"], 1)
        self.assertEqual(w["kosz_wg_roku"]["2023"], 3)


if __name__ == "__main__":
    unittest.main()
