#!/usr/bin/env python3
"""Tests for the pre-consume scan shrinker (HOM-361): python3 .ai/modules/paperless/kod/pre-consume/test_zmniejsz.py

The size rules run everywhere. The PDF/JPEG tests need pikepdf and Pillow, which exist in the
Paperless image; elsewhere they are skipped. Full run, in a throwaway container with a limit:
  docker run --rm --memory 1g -v "$PWD/.ai/modules/paperless/kod/pre-consume:/t:ro" --entrypoint python3 \
    ghcr.io/paperless-ngx/paperless-ngx:3.4.2 /t/test_zmniejsz.py
"""
import importlib.util
import io
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("zmniejsz", os.path.join(HERE, "zmniejsz.py"))
z = importlib.util.module_from_spec(spec)
spec.loader.exec_module(z)

try:
    import pikepdf
    from PIL import Image
    HAVE_LIBS = True
except ImportError:
    HAVE_LIBS = False


class RulesTest(unittest.TestCase):
    def test_small_image_is_left(self):
        self.assertIsNone(z.downscaled_size(3000, 3000))

    def test_large_image_goes_to_9_mpx_keeping_aspect(self):
        w, h = z.downscaled_size(4032, 3024)
        self.assertLessEqual(w * h, z.MAX_PIXELS)
        self.assertGreater(w * h, z.MAX_PIXELS * 0.99)
        self.assertAlmostEqual(w / h, 4032 / 3024, places=2)

    def test_narrow_receipt_strip_is_not_cut_by_long_edge(self):
        # 1075 x 3810 = 4.1 Mpx: a long-edge cap would make it worse (research v1), Mpx cap keeps it.
        self.assertIsNone(z.downscaled_size(1075, 3810))

    def test_iphone_page_scaled_to_300_ppi(self):
        # Scan from HOM-358: image 2118 x 3153 px on a 2118 x 3153 pt page.
        s = z.page_scale((2118, 3153), (2118, 3153), (2118, 3153))
        self.assertAlmostEqual(2118 * s, 2118 * 72 / 300, places=1)

    def test_iphone_page_after_downscale(self):
        # 4032 x 3024 image downscaled to 3464 x 2598: the page fits the new pixels at 300 ppi.
        s = z.page_scale((4032, 3024), (3464, 2598), (4032, 3024))
        self.assertAlmostEqual(4032 * s, 3464 * 72 / 300, places=1)

    def test_rotated_image_on_page(self):
        s = z.page_scale((3153, 2118), (3153, 2118), (2118, 3153))
        self.assertAlmostEqual(2118 * s, 2118 * 72 / 300, places=1)

    def test_normal_a4_scan_is_left(self):
        # A4 page (595 x 842 pt) with a 2480 x 3508 image = 300 ppi.
        self.assertIsNone(z.page_scale((2480, 3508), (2480, 3508), (595, 842)))

    def test_logo_on_text_page_is_left(self):
        # A small image on a normal page has low ppi but does not match the page size.
        self.assertIsNone(z.page_scale((200, 80), (200, 80), (595, 842)))

    def test_image_matching_a4_page_at_72_ppi(self):
        # 595 x 842 px on an A4 page is 72 ppi too: rescale (OCR at 300 dpi gains nothing).
        s = z.page_scale((595, 842), (595, 842), (595, 842))
        self.assertIsNotNone(s)


def _jpeg(w, h, quality=95):
    im = Image.effect_noise((w, h), 60).convert("RGB")
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


def _image_pdf(path, w, h, page_w, page_h, signed=False, annots=False):
    pdf = pikepdf.new()
    img = pikepdf.Stream(pdf, _jpeg(w, h))
    img.Type, img.Subtype = pikepdf.Name.XObject, pikepdf.Name.Image
    img.Width, img.Height = w, h
    img.ColorSpace, img.BitsPerComponent = pikepdf.Name.DeviceRGB, 8
    img.Filter = pikepdf.Name.DCTDecode
    content = pikepdf.Stream(pdf, f"q {page_w} 0 0 {page_h} 0 0 cm /Im0 Do Q".encode())
    page = pikepdf.Dictionary(
        Type=pikepdf.Name.Page, MediaBox=[0, 0, page_w, page_h], Contents=content,
        Resources=pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im0=img)))
    if annots:
        page.Annots = pdf.make_indirect(pikepdf.Array())
    pdf.pages.append(pikepdf.Page(page))
    if signed:
        pdf.Root.AcroForm = pikepdf.Dictionary(Fields=pikepdf.Array(), SigFlags=3)
    pdf.save(path)


@unittest.skipUnless(HAVE_LIBS, "needs pikepdf and Pillow (Paperless image)")
class FilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def p(self, name):
        return os.path.join(self.d, name)

    def test_iphone_scan_large_image(self):
        _image_pdf(self.p("in.pdf"), 4032, 3024, 4032, 3024)
        changes, written = z.process(self.p("in.pdf"), self.p("out.pdf"))
        self.assertTrue(written, changes)
        self.assertLess(os.path.getsize(self.p("out.pdf")), os.path.getsize(self.p("in.pdf")))
        with pikepdf.open(self.p("out.pdf")) as pdf:
            page = pdf.pages[0]
            img = next(iter(page.images.values()))
            self.assertLessEqual(int(img.Width) * int(img.Height), z.MAX_PIXELS)
            pw = float(page.MediaBox[2])
            self.assertAlmostEqual(int(img.Width) / (pw / 72), 300, delta=1)

    def test_iphone_scan_small_image_only_page_size(self):
        _image_pdf(self.p("in.pdf"), 1075, 3810, 1075, 3810)
        changes, written = z.process(self.p("in.pdf"), self.p("out.pdf"))
        self.assertTrue(written, changes)
        with pikepdf.open(self.p("out.pdf")) as pdf:
            page = pdf.pages[0]
            img = next(iter(page.images.values()))
            self.assertEqual((int(img.Width), int(img.Height)), (1075, 3810))
            self.assertAlmostEqual(float(page.MediaBox[2]), 1075 * 72 / 300, delta=0.1)

    def test_normal_scan_untouched(self):
        _image_pdf(self.p("in.pdf"), 2480, 3508, 595, 842)
        self.assertEqual(z.process(self.p("in.pdf"), self.p("out.pdf")), ([], False))

    def test_signed_pdf_untouched(self):
        _image_pdf(self.p("in.pdf"), 4032, 3024, 4032, 3024, signed=True)
        self.assertEqual(z.process(self.p("in.pdf"), self.p("out.pdf")), ([], False))

    def test_page_with_annotations_keeps_its_size(self):
        _image_pdf(self.p("in.pdf"), 4032, 3024, 4032, 3024, annots=True)
        z.process(self.p("in.pdf"), self.p("out.pdf"))
        if os.path.exists(self.p("out.pdf")):
            with pikepdf.open(self.p("out.pdf")) as pdf:
                self.assertEqual(float(pdf.pages[0].MediaBox[2]), 4032)

    def test_image_with_soft_mask_keeps_it(self):
        _image_pdf(self.p("in.pdf"), 4032, 3024, 4032, 3024)
        with pikepdf.open(self.p("in.pdf"), allow_overwriting_input=True) as pdf:
            img = next(iter(pdf.pages[0].images.values()))
            img.SMask = pdf.make_stream(b"\xff" * 16, Width=4, Height=4, BitsPerComponent=8,
                                        ColorSpace=pikepdf.Name.DeviceGray)
            pdf.save(self.p("in.pdf"))
        z.process(self.p("in.pdf"), self.p("out.pdf"))  # page size may change, the image may not
        if os.path.exists(self.p("out.pdf")):
            with pikepdf.open(self.p("out.pdf")) as pdf:
                img = next(iter(pdf.pages[0].images.values()))
                self.assertEqual(int(img.Width), 4032)
                self.assertIn("/SMask", img)

    def test_main_fails_open_when_scratch_dir_is_gone(self):
        os.environ["DOCUMENT_WORKING_PATH"] = self.p("in.pdf")
        try:
            _image_pdf(self.p("in.pdf"), 100, 100, 100, 100)
            orig = z.tempfile.mkdtemp
            z.tempfile.mkdtemp = lambda **kw: (_ for _ in ()).throw(OSError("read-only"))
            try:
                self.assertEqual(z.main(["zmniejsz.py"]), 0)
            finally:
                z.tempfile.mkdtemp = orig
        finally:
            del os.environ["DOCUMENT_WORKING_PATH"]

    def test_large_photo(self):
        with open(self.p("in.jpg"), "wb") as f:
            f.write(_jpeg(4032, 3024))
        changes, written = z.process(self.p("in.jpg"), self.p("out.jpg"))
        self.assertTrue(written, changes)
        with Image.open(self.p("out.jpg")) as im:
            self.assertLessEqual(im.size[0] * im.size[1], z.MAX_PIXELS)

    def test_not_a_document(self):
        with open(self.p("in.eml"), "wb") as f:
            f.write(b"From: a@b\n\nhello")
        self.assertEqual(z.process(self.p("in.eml"), self.p("out")), ([], False))

    def test_main_replaces_working_copy_and_fails_open(self):
        _image_pdf(self.p("in.pdf"), 2118, 3153, 2118, 3153)
        before = os.path.getsize(self.p("in.pdf"))
        os.environ["DOCUMENT_WORKING_PATH"] = self.p("in.pdf")
        try:
            self.assertEqual(z.main(["zmniejsz.py"]), 0)
            with pikepdf.open(self.p("in.pdf")) as pdf:
                self.assertLess(float(pdf.pages[0].MediaBox[2]), 600)
            self.assertLessEqual(os.path.getsize(self.p("in.pdf")), before * 1.05)
            # Broken file: no exception, file unchanged, nothing left behind.
            with open(self.p("bad.pdf"), "wb") as f:
                f.write(b"%PDF-1.7\ngarbage")
            os.environ["DOCUMENT_WORKING_PATH"] = self.p("bad.pdf")
            self.assertEqual(z.main(["zmniejsz.py"]), 0)
            with open(self.p("bad.pdf"), "rb") as f:
                self.assertEqual(f.read(), b"%PDF-1.7\ngarbage")
            self.assertEqual(sorted(os.listdir(self.d)), ["bad.pdf", "in.pdf"])
        finally:
            del os.environ["DOCUMENT_WORKING_PATH"]


if __name__ == "__main__":
    unittest.main()
