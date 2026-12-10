#!/usr/bin/env python3
"""Unit tests for the ASN label generator (HOM-162): python3 .ai/modules/paperless/kod/asn/test_naklejki_asn.py

Only the pure parts (numbering, layout, state file). Rendering needs zxingcpp and Pillow, which
exist only in the Paperless container; it is checked there by decoding the generated PDF.
"""
import importlib.util
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("naklejki_asn", os.path.join(HERE, "naklejki_asn.py"))
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)


class NumberingTest(unittest.TestCase):
    def test_label_text_matches_paperless_prefix(self):
        self.assertEqual(n.label_text(7), "ASN00007")
        self.assertEqual(n.label_text(123456), "ASN123456")

    def test_next_number_skips_used_and_printed(self):
        self.assertEqual(n.next_number(None, None), 1)
        self.assertEqual(n.next_number(40, 189), 190)  # printed, not scanned yet
        self.assertEqual(n.next_number(250, 189), 251)  # someone typed a higher ASN by hand

    def test_state_file_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state.txt")
            self.assertEqual(n.read_state(path), 0)
            n.write_state(path, 189)
            self.assertEqual(n.read_state(path), 189)
            self.assertEqual(os.listdir(d), ["state.txt"])


class LayoutTest(unittest.TestCase):
    def test_labels_fit_the_page_and_do_not_overlap(self):
        for t in n.TEMPLATES.values():
            b = n.boxes(t)
            self.assertEqual(len(b), t.per_sheet, t.name)
            for x, y, w, h in b:
                self.assertGreaterEqual(x, 0, t.name)
                self.assertGreaterEqual(y, 0, t.name)
                self.assertLessEqual(x + w, n.A4_MM[0] + 1e-6, t.name)
                self.assertLessEqual(y + h, n.A4_MM[1] + 1e-6, t.name)
            self.assertGreaterEqual(t.pitch_x, t.width, t.name)
            self.assertGreaterEqual(t.pitch_y, t.height, t.name)

    def test_sheets_are_centred(self):
        for t in n.TEMPLATES.values():
            right = n.A4_MM[0] - (t.left + (t.cols - 1) * t.pitch_x + t.width)
            bottom = n.A4_MM[1] - (t.top + (t.rows - 1) * t.pitch_y + t.height)
            self.assertAlmostEqual(right, t.left, delta=0.1, msg=t.name)
            self.assertAlmostEqual(bottom, t.top, delta=0.1, msg=t.name)

    def test_room_for_the_number_next_to_the_code(self):
        for t in n.TEMPLATES.values():
            off, width, height = n.text_box(t)
            self.assertGreater(width, 0.8 * height, t.name)  # room for "ASN" over "00042" at least
            self.assertLessEqual(off + width, n.px(t.width), t.name)

    def test_known_sheet_sizes(self):
        self.assertEqual(n.TEMPLATES["L4731"].per_sheet, 189)
        self.assertEqual(n.TEMPLATES["L7651"].per_sheet, 65)


if __name__ == "__main__":
    unittest.main()
