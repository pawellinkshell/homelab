#!/usr/bin/env python3
"""Tests for scripts/homepage/zrzuty.py: pure helpers only, no ssh, no network (HOM-239)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zrzuty  # noqa: E402

SETTINGS = """\
layout:
  Stan:
    tab: Start
    icon: mdi-heart-pulse
  Muzyka:
    tab: Start
  Kopie zapasowe:
    tab: "Kopie i aktualizacje"   # komentarz
  Agenci:
    tab: 'AI'
  Linki: {}
"""


class Tabs(unittest.TestCase):
    def test_unique_in_menu_order(self):
        self.assertEqual(zrzuty.tabs_from_settings(SETTINGS), ["Start", "Kopie i aktualizacje", "AI"])

    def test_repo_settings_has_pages(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..", ".ai", "modules", "homepage", "kod", "config", "settings.yaml")
        with open(path, encoding="utf-8") as fh:
            tabs = zrzuty.tabs_from_settings(fh.read())
        self.assertIn("Start", tabs)
        self.assertEqual(len(tabs), len(set(tabs)))

    def test_slug(self):
        self.assertEqual(zrzuty.slug("Kopie i aktualizacje"), "kopie-i-aktualizacje")
        self.assertEqual(zrzuty.slug("AI"), "ai")

    def test_file_slug_ascii(self):
        self.assertEqual(zrzuty.file_slug("Zdjęcia i Łódź"), "zdjecia-i-lodz")


class Height(unittest.TestCase):
    def test_literal_title(self):
        self.assertEqual(zrzuty.height_from_pdf(b"1 0 obj <</Title (HLH 2173)/Creator (x)>>"), 2173)

    def test_hex_utf16_title(self):
        hexed = ("FEFF" + "HLH 980".encode("utf-16-be").hex()).encode()
        self.assertEqual(zrzuty.height_from_pdf(b"<</Title <" + hexed + b">>>"), 980)

    def test_missing(self):
        self.assertIsNone(zrzuty.height_from_pdf(b"%PDF-1.4 no title"))
        self.assertIsNone(zrzuty.height_from_pdf(b"<</Title (Homepage)>>"))

    def test_measure_js_formats(self):
        js = zrzuty.MEASURE_JS.format(width=390, delay=7000)
        self.assertIn("width:390px", js)
        self.assertIn("< 7000", js)
        self.assertIn("'HLH '", js)


class Markdown(unittest.TestCase):
    def test_sections(self):
        files = ["x/start-1440.jpg", "x/start-390.jpg"]
        md = zrzuty.markdown(files, {"start-1440.jpg": "https://u/a", "start-390.jpg": "https://u/b"})
        self.assertIn("**start** · 1440 px", md)
        self.assertIn("![start 390 px](https://u/b)", md)


if __name__ == "__main__":
    unittest.main()
