#!/usr/bin/env python3
"""Unit tests for konwerter.py (HOM-109): python3 .ai/modules/paperless/kod/konwerter/test_konwerter.py"""
import http.server
import importlib.util
import io
import os
import tempfile
import threading
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("konwerter", os.path.join(HERE, "konwerter.py"))
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)


class FakeGotenberg(http.server.BaseHTTPRequestHandler):
    calls = []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        FakeGotenberg.calls.append((self.path, body))
        if b"PRZECIAZONY" in body:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"may be retried")
            return
        if b"ZEPSUTY" in body:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"LibreOffice failed to process a document")
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.end_headers()
        self.wfile.write(b"%PDF-1.7 fake")

    def log_message(self, *a):
        pass


class KonwerterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.HTTPServer(("127.0.0.1", 0), FakeGotenberg)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        k.GOTENBERG = f"http://127.0.0.1:{cls.srv.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        k.IN_DIR, k.OUT_DIR, k.ORIG_DIR = (os.path.join(base, d) for d in ("in", "out", "orig"))
        for d in (k.IN_DIR, k.OUT_DIR, k.ORIG_DIR):
            os.makedirs(d)
        k.STABLE_SECONDS = 60
        k.RETRY_SECONDS = 0
        k.TRANSIENT.clear()
        FakeGotenberg.calls = []
        k.log = lambda msg: None

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, rel, data=b"x", age=120):
        path = os.path.join(k.IN_DIR, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        t = os.path.getmtime(path) - age
        os.utime(path, (t, t))
        return path

    def run_passes(self, n=2):
        seen = {}
        for _ in range(n):
            seen = k.scan(seen)
            # Age everything so files created by the pass (unpacked ZIPs) become stable.
            for root, _, files in os.walk(k.IN_DIR):
                for f in files:
                    p = os.path.join(root, f)
                    t = os.path.getmtime(p) - 120
                    os.utime(p, (t, t))
            seen = {os.path.join(r, f): (os.path.getsize(os.path.join(r, f)),
                                         os.path.getmtime(os.path.join(r, f)))
                    for r, _, fs in os.walk(k.IN_DIR) for f in fs}

    def files(self, d):
        out = set()
        for root, _, files in os.walk(d):
            for f in files:
                out.add(os.path.relpath(os.path.join(root, f), d))
        return out

    def test_waits_for_stable_file(self):
        self.put("a.pdf", age=0)
        self.run_passes(1)
        self.assertEqual(self.files(k.OUT_DIR), set())
        self.assertEqual(self.files(k.IN_DIR), {"a.pdf"})

    def test_first_pass_only_records(self):
        self.put("a.pdf")
        k.scan({})
        self.assertEqual(self.files(k.OUT_DIR), set())

    def test_passthrough_keeps_subfolders(self):
        self.put("auto/polisa.pdf")
        self.put("auto/skan.JPG")
        self.run_passes()
        self.assertEqual(self.files(k.OUT_DIR), {"auto/polisa.pdf", "auto/skan.JPG"})
        self.assertEqual(self.files(k.ORIG_DIR), set())
        self.assertEqual(FakeGotenberg.calls, [])

    def test_pptx_converted_original_kept(self):
        self.put("praca/prezentacja.pptx")
        self.run_passes()
        self.assertEqual(self.files(k.OUT_DIR), {"praca/prezentacja.pdf"})
        self.assertEqual(self.files(k.ORIG_DIR), {"praca/prezentacja.pptx"})
        self.assertEqual(FakeGotenberg.calls[0][0], "/forms/libreoffice/convert")
        self.assertIn(b'filename="plik.pptx"', FakeGotenberg.calls[0][1])

    def test_html_uses_chromium(self):
        self.put("strona.html", b"<p>hi</p>")
        self.run_passes()
        self.assertEqual(FakeGotenberg.calls[0][0], "/forms/chromium/convert/html")
        self.assertIn(b'filename="index.html"', FakeGotenberg.calls[0][1])
        self.assertEqual(self.files(k.OUT_DIR), {"strona.pdf"})

    def test_conversion_error_goes_to_bledy(self):
        self.put("x/zly.pages", b"ZEPSUTY")
        self.run_passes(3)
        self.assertEqual(self.files(k.OUT_DIR), set())
        self.assertEqual(self.files(k.IN_DIR), {"_bledy/x/zly.pages", "_bledy/x/zly.pages.blad.txt"})
        with open(os.path.join(k.IN_DIR, "_bledy/x/zly.pages.blad.txt"), encoding="utf-8") as f:
            self.assertIn("Gotenberg 400", f.read())

    def test_5xx_retried_then_bledy(self):
        self.put("ciezki.pptx", b"PRZECIAZONY")
        self.run_passes()
        self.assertEqual(len(FakeGotenberg.calls), 3)
        self.assertIn("_bledy/ciezki.pptx", self.files(k.IN_DIR))

    def test_gotenberg_down_keeps_file(self):
        k.GOTENBERG, saved = "http://127.0.0.1:9", k.GOTENBERG
        try:
            self.put("a.pptx")
            self.run_passes()
        finally:
            k.GOTENBERG = saved
        self.assertEqual(self.files(k.IN_DIR), {"a.pptx"})

    def test_pdf_name_collision(self):
        self.put("a.docx")
        os.makedirs(k.OUT_DIR, exist_ok=True)
        with open(os.path.join(k.OUT_DIR, "a.pdf"), "wb") as f:
            f.write(b"old")
        self.run_passes()
        self.assertEqual(self.files(k.OUT_DIR), {"a.pdf", "a (2).pdf"})

    def zip_bytes(self, members):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, data in members.items():
                z.writestr(zipfile.ZipInfo(name), data)
        return buf.getvalue()

    def test_zip_unpacked_with_folders(self):
        data = self.zip_bytes({
            "dom/rachunek.pdf": b"%PDF-1.4",
            "dom/umowa.docx": b"docx",
            "__MACOSX/dom/._umowa.docx": b"junk",
            "dom/.DS_Store": b"junk",
            "../ucieczka.pdf": b"evil",
            "zagniezdzone.zip": self.zip_bytes({"auto/oc.pdf": b"%PDF"}),
        })
        self.put("archiwa/paczka.zip", data)
        self.run_passes(5)
        self.assertEqual(self.files(k.OUT_DIR), {
            "archiwa/dom/rachunek.pdf", "archiwa/dom/umowa.pdf", "archiwa/auto/oc.pdf",
            })
        self.assertEqual(self.files(k.ORIG_DIR), {
            "archiwa/paczka.zip", "archiwa/zagniezdzone.zip", "archiwa/dom/umowa.docx"})
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(k.IN_DIR), "ucieczka.pdf")))
        self.assertEqual(self.files(k.IN_DIR), set())

    def test_zip_polish_cp852_names(self):
        # Polish Windows zips store CP852 names without the UTF-8 flag: write an ASCII
        # placeholder of the same length and swap the raw bytes.
        name = "żółć.pdf".encode("cp852")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr(zipfile.ZipInfo("abcd.pdf"), b"%PDF")
        raw = buf.getvalue().replace(b"abcd.pdf", name)
        self.put("p.zip", raw)
        self.run_passes(3)
        self.assertEqual(self.files(k.OUT_DIR), {"żółć.pdf"})

    def test_corrupt_deflate_zip_to_bledy_and_pass_continues(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("a.txt", "tekst " * 2000)
        raw = bytearray(buf.getvalue())
        start = 30 + len("a.txt")
        for i in range(start + 5, start + 40):
            raw[i] ^= 0xFF
        self.put("a/zepsuty.zip", bytes(raw))
        self.put("b/dobry.pdf")
        self.run_passes()
        self.assertEqual(self.files(k.IN_DIR),
                         {"_bledy/a/zepsuty.zip", "_bledy/a/zepsuty.zip.blad.txt"})
        self.assertEqual(self.files(k.OUT_DIR), {"b/dobry.pdf"})

    def test_zip_not_unpacked_twice_when_keeping_original_fails(self):
        self.put("p.zip", self.zip_bytes({"x.pdf": b"%PDF"}))
        real_move = k.move
        def broken(src, dst):
            if dst.startswith(k.ORIG_DIR):
                raise OSError("dysk pełny")
            return real_move(src, dst)
        k.move = broken
        try:
            self.run_passes()
        finally:
            k.move = real_move
        self.assertEqual(self.files(k.IN_DIR), {"p.zip"})
        self.run_passes(3)
        self.assertEqual(self.files(k.OUT_DIR), {"x.pdf"})
        self.assertEqual(self.files(k.ORIG_DIR), {"p.zip"})

    def test_transient_error_limit(self):
        k.MAX_TRANSIENT = 3
        k.GOTENBERG, saved = "http://127.0.0.1:9", k.GOTENBERG
        try:
            self.put("a.pptx")
            self.run_passes(4)
        finally:
            k.GOTENBERG, k.MAX_TRANSIENT = saved, 10
        self.assertIn("_bledy/a.pptx", self.files(k.IN_DIR))

    def test_bad_zip_goes_to_bledy(self):
        self.put("zle.zip", b"not a zip")
        self.run_passes()
        self.assertEqual(self.files(k.IN_DIR), {"_bledy/zle.zip", "_bledy/zle.zip.blad.txt"})

    def test_bledy_not_rescanned(self):
        self.put("_bledy/stary.pages", b"x")
        self.run_passes()
        self.assertEqual(FakeGotenberg.calls, [])
        self.assertEqual(self.files(k.IN_DIR), {"_bledy/stary.pages"})

    def test_old_empty_dirs_removed(self):
        old, new = os.path.join(k.OUT_DIR, "a", "b"), os.path.join(k.IN_DIR, "nowy")
        bledy = os.path.join(k.IN_DIR, "_bledy")
        for d in (old, new, bledy):
            os.makedirs(d)
        for d in (old, os.path.join(k.OUT_DIR, "a"), bledy):
            os.utime(d, (0, 0))
        k.remove_empty_dirs(os.path.getmtime(new) + 1)
        self.assertFalse(os.path.exists(os.path.join(k.OUT_DIR, "a")))
        self.assertTrue(os.path.isdir(new))
        self.assertTrue(os.path.isdir(bledy))

    def test_mount_source_kept(self):
        # consume/poczta is mounted into poczta-odsiew: it stays, its empty subfolders go
        poczta, zal = os.path.join(k.OUT_DIR, "poczta"), os.path.join(k.OUT_DIR, "poczta", "zalaczniki")
        os.makedirs(zal)
        for d in (zal, poczta):
            os.utime(d, (0, 0))
        k.remove_empty_dirs(10**10)
        self.assertTrue(os.path.isdir(poczta))
        self.assertFalse(os.path.exists(zal))

    def test_junk_deleted(self):
        self.put("folder/.DS_Store")
        self.put("Thumbs.db")
        self.run_passes()
        self.assertEqual(self.files(k.IN_DIR) | self.files(k.OUT_DIR), set())


if __name__ == "__main__":
    unittest.main()
