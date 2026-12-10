#!/usr/bin/env python3
"""Paperless pre-consume script (HOM-361): smaller scans without losing OCR quality.

Paperless runs it for every new document (PAPERLESS_PRE_CONSUME_SCRIPT) with the working copy in
DOCUMENT_WORKING_PATH; Paperless 3.4 stores that working copy as the original, so the change
covers both the original and the archive copy. Existing documents are not touched.

Rules:
  (a) an image above MAX_PIXELS (9 Mpx, ~A4 at 300 dpi) is scaled down to 9 Mpx and saved as
      JPEG q80, only if the new stream is smaller;
  (b) an iPhone Files scan stores the page image as 1 px = 1 pt (72 ppi, a 74 x 111 cm page),
      so Paperless renders it at 300 dpi to ~116 Mpx. Such a page (image size equals page size,
      effective resolution below 150 ppi) is scaled to 300 ppi: MediaBox and content shrink,
      pixels stay the same.
A plain JPEG photo above 9 Mpx gets rule (a) only.

Fail-open: any error, an encrypted or signed PDF, or no gain leaves the file untouched and the
script exits 0, so it never blocks an import. One image is decoded at a time (the webserver
container has a memory limit, HOM-358).

Manual run on a copy: zmniejsz.py IN.pdf OUT.pdf  (prints what it would change).
"""
import io
import warnings
import os
import shutil
import sys
import tempfile

warnings.simplefilter("ignore", DeprecationWarning)  # pikepdf Page.images: fine for page-level images

MAX_PIXELS = 9_000_000
JPEG_QUALITY = 80
TARGET_PPI = 300
LOW_PPI = 150
# Above this an image is not decoded at all (Pillow would need >1 GB); left as it is.
DECODE_LIMIT = 200_000_000
# Image size matches page size within this fraction: the 1 px = 1 pt pattern of iPhone scans.
MATCH = 0.03


def log(msg):
    print(f"zmniejsz: {msg}", flush=True)


def downscaled_size(w, h, max_pixels=MAX_PIXELS):
    """Target size for an image above max_pixels (keeps aspect), or None if it is small enough."""
    if w <= 0 or h <= 0 or w * h <= max_pixels:
        return None
    s = (max_pixels / (w * h)) ** 0.5
    return max(1, int(w * s)), max(1, int(h * s))


def page_scale(img_orig, img_now, page_size):
    """Factor to shrink a page drawn as 1 px = 1 pt, or None.

    img_orig: (w, h) pixels of the largest image before downscaling (for the pattern check),
    img_now: (w, h) after downscaling (the page is sized so this image is TARGET_PPI),
    page_size: (w, h) of the MediaBox in points.
    """
    (iw, ih), (nw, _), (pw, ph) = img_orig, img_now, page_size
    if min(iw, ih, nw, pw, ph) <= 0:
        return None
    fits = abs(iw - pw) <= MATCH * pw and abs(ih - ph) <= MATCH * ph
    fits_rotated = abs(iw - ph) <= MATCH * ph and abs(ih - pw) <= MATCH * pw
    if not (fits or fits_rotated):
        return None
    side_px, side_pt = (iw, pw) if fits else (ih, pw)
    if side_px / (side_pt / 72) >= LOW_PPI:
        return None
    # New page width so that the (possibly downscaled) image covers it at TARGET_PPI.
    new_pw = side_px * (nw / iw) * 72 / TARGET_PPI
    return new_pw / pw


def _is_signed(pdf):
    acro = pdf.Root.get("/AcroForm")
    if acro is None:
        return False
    try:
        return int(acro.get("/SigFlags", 0)) != 0
    except (TypeError, ValueError):
        return True


def shrink_pdf(src, dst):
    """Write a smaller/rescaled copy of src to dst. Returns a list of changes ([] = nothing to do)."""
    import pikepdf
    from pikepdf import Name, PdfImage, Stream
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = DECODE_LIMIT
    changes = []
    try:
        pdf = pikepdf.open(src)
    except pikepdf.PasswordError:
        log("encrypted PDF, left as it is")
        return []
    with pdf:
        if _is_signed(pdf):
            log("signed PDF, left as it is")
            return []
        seen = {}  # objgen -> (orig size, size now)
        for no, page in enumerate(pdf.pages, 1):
            largest = None
            for _key, raw in page.images.items():
                try:
                    w, h = int(raw.Width), int(raw.Height)
                except Exception:
                    continue
                if raw.objgen not in seen:
                    seen[raw.objgen] = ((w, h), (w, h))
                    target = downscaled_size(w, h)
                    # Masks and transparency would be lost in a plain JPEG: leave such images.
                    masked = any(k in raw for k in ("/ImageMask", "/SMask", "/Mask"))
                    if target and not masked and w * h <= DECODE_LIMIT:
                        try:
                            im = PdfImage(raw).as_pil_image()
                            im = im.convert("L" if im.mode in ("L", "1", "LA") else "RGB")
                            im = im.resize(target, Image.LANCZOS)
                            buf = io.BytesIO()
                            im.save(buf, "JPEG", quality=JPEG_QUALITY, optimize=True)
                            before = len(raw.read_raw_bytes())
                            if len(buf.getvalue()) < before:
                                raw.write(buf.getvalue(), filter=Name.DCTDecode)
                                raw.Width, raw.Height = im.size
                                raw.ColorSpace = Name.DeviceGray if im.mode == "L" else Name.DeviceRGB
                                raw.BitsPerComponent = 8
                                for k in ("/DecodeParms", "/Decode"):
                                    if k in raw:
                                        del raw[k]
                                seen[raw.objgen] = ((w, h), im.size)
                                changes.append(
                                    f"page {no}: image {w}x{h} -> {im.size[0]}x{im.size[1]}, "
                                    f"{before // 1024} -> {len(buf.getvalue()) // 1024} KB")
                            del im, buf
                        except Exception as e:  # one bad image must not stop the rest
                            log(f"page {no}: image skipped ({e})")
                orig, now = seen[raw.objgen]
                if largest is None or orig[0] * orig[1] > largest[0][0] * largest[0][1]:
                    largest = (orig, now)
            if largest is None or "/Annots" in page:
                continue
            mb = [float(x) for x in page.MediaBox]
            pw, ph = mb[2] - mb[0], mb[3] - mb[1]
            s = page_scale(largest[0], largest[1], (pw, ph))
            if s is None or s >= 1:
                continue
            page.contents_add(Stream(pdf, f"q {s:.6f} 0 0 {s:.6f} {-mb[0] * s:.4f} {-mb[1] * s:.4f} cm\n".encode()),
                              prepend=True)
            page.contents_add(Stream(pdf, b"\nQ\n"))
            page.MediaBox = [0, 0, round(pw * s, 2), round(ph * s, 2)]
            for box in ("/CropBox", "/TrimBox", "/BleedBox", "/ArtBox"):
                if box in page:
                    del page[box]
            changes.append(f"page {no}: {pw:.0f}x{ph:.0f} pt -> {pw * s:.0f}x{ph * s:.0f} pt")
        if changes:
            pdf.save(dst, compress_streams=True, deterministic_id=True,
                     object_stream_mode=pikepdf.ObjectStreamMode.generate)
    return changes


def shrink_jpeg(src, dst):
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = DECODE_LIMIT
    with Image.open(src) as im:
        target = downscaled_size(*im.size)
        if not target:
            return []
        small = im.convert("L" if im.mode in ("L", "1") else "RGB").resize(target, Image.LANCZOS)
        kwargs = {"quality": JPEG_QUALITY, "optimize": True}
        # EXIF keeps the Orientation tag and the date taken; ICC keeps the colours.
        for key in ("exif", "icc_profile"):
            if im.info.get(key):
                kwargs[key] = im.info[key]
        small.save(dst, "JPEG", **kwargs)
        return [f"photo {im.size[0]}x{im.size[1]} -> {target[0]}x{target[1]}"]


def kind(path):
    with open(path, "rb") as f:
        head = f.read(1024)
    if b"%PDF-" in head:
        return "pdf"
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    return None


def process(src, dst):
    """Write the result to dst. Returns (changes, written); written=False means keep src."""
    k = kind(src)
    if k is None:
        return [], False
    changes = shrink_pdf(src, dst) if k == "pdf" else shrink_jpeg(src, dst)
    if not changes:
        return [], False
    before, after = os.path.getsize(src), os.path.getsize(dst)
    rescaled = any(" pt -> " in c for c in changes)
    # A rescaled page is worth it even at the same size (it is what saves memory in OCR);
    # otherwise only a smaller file counts.
    if after >= before and not (rescaled and after <= before * 1.05):
        changes.append(f"no gain ({before // 1024} -> {after // 1024} KB), kept")
        return changes, False
    changes.append(f"file {before // 1024} -> {after // 1024} KB")
    return changes, True


def main(argv):
    if len(argv) == 3:  # manual run on a copy
        try:
            changes, written = process(argv[1], argv[2])
        except Exception as e:
            changes, written = [f"error, file left as it is: {e!r}"], False
        for c in changes:
            log(c)
        if not written:
            log("nothing written")
        return 0
    path = os.environ.get("DOCUMENT_WORKING_PATH")
    if not path or not os.path.isfile(path):
        log("no DOCUMENT_WORKING_PATH, nothing to do")
        return 0
    tmpdir = None
    try:
        tmpdir = tempfile.mkdtemp(prefix="zmniejsz-", dir=os.path.dirname(path))
        out = os.path.join(tmpdir, "out")
        changes, written = process(path, out)
        for c in changes:
            log(c)
        if written:
            os.replace(out, path)  # same directory, so atomic: a kill never leaves half a file
    except Exception as e:  # fail-open: never block an import
        log(f"error, file left as it is: {e!r}")
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
