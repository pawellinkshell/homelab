#!/usr/bin/env python3
"""ASN label sheets and the barcode separator page for Paperless-ngx (HOM-162).

Runs inside the Paperless webserver container, which already has zxingcpp (QR codes), Pillow
(PDF pages) and Django (the highest ASN in use). Nothing extra to install.

  docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py            # 1 sheet
  docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py --sheets 2
  docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py --separator
  ... --dry-run    print what would be generated, write nothing

Numbers continue after max(highest ASN in Paperless, last printed number). The last printed
number is kept in data/asn-ostatni-wydrukowany.txt, so a printed sheet that is not scanned yet
never gets the same numbers twice. Run as uid 1000 (-u 1000), else the files become root-owned. Output: /usr/src/paperless/do-druku (FileBrowser source
"do-druku").
"""
import argparse
import os
import sys
from dataclasses import dataclass

DPI = 300
A4_MM = (210.0, 297.0)
PREFIX = os.environ.get("PAPERLESS_CONSUMER_ASN_BARCODE_PREFIX", "ASN")
SEPARATOR = os.environ.get("PAPERLESS_CONSUMER_BARCODE_STRING", "PATCHT")
OUT = "/usr/src/paperless/do-druku"
STATE = "/usr/src/paperless/data/asn-ostatni-wydrukowany.txt"
DIGITS = 5


@dataclass(frozen=True)
class Template:
    """An A4 label sheet: label size, grid and the top-left corner of the first label, in mm."""
    name: str
    cols: int
    rows: int
    width: float
    height: float
    left: float
    top: float
    pitch_x: float
    pitch_y: float

    @property
    def per_sheet(self):
        return self.cols * self.rows


TEMPLATES = {
    # Avery L4731REV (and compatible 25.4 x 10 mm sheets): 189 small labels, the usual ASN choice.
    "L4731": Template("L4731", 7, 27, 25.4, 10.0, 8.48, 13.5, 27.94, 10.0),
    # Avery L7651 (38.1 x 21.2 mm): 65 bigger labels, easier to scan from a phone photo.
    "L7651": Template("L7651", 5, 13, 38.1, 21.2, 4.75, 10.7, 40.6, 21.2),
}


def label_text(number):
    return f"{PREFIX}{number:0{DIGITS}d}"


def next_number(db_max, last_printed):
    return max(db_max or 0, last_printed or 0) + 1


def boxes(t):
    """Label rectangles (x, y, w, h) in mm, row by row."""
    return [(t.left + c * t.pitch_x, t.top + r * t.pitch_y, t.width, t.height)
            for r in range(t.rows) for c in range(t.cols)]


def px(mm):
    return round(mm / 25.4 * DPI)


def qr_image(text, size_px):
    import zxingcpp
    from PIL import Image
    code = zxingcpp.create_barcode(text, zxingcpp.BarcodeFormat.QRCode)
    raw = zxingcpp.write_barcode_to_image(code, scale=1, add_quiet_zones=False)
    img = Image.frombytes("L", (raw.shape[1], raw.shape[0]), bytes(memoryview(raw)))
    return img.resize((size_px, size_px), Image.NEAREST)


def font(size_px):
    from PIL import ImageFont
    return ImageFont.load_default(size=size_px)


PAD_MM = 1.5  # white margin (quiet zone) around the QR code; 1 mm lost codes when reading a whole page


def text_box(t):
    """Space for the number to the right of the QR code: (x offset, width, height) in px."""
    pad = px(PAD_MM)
    side = px(t.height) - 2 * pad
    return side + 2 * pad, px(t.width) - side - 3 * pad, side


def fit_text(text, width, height):
    """Largest font and line split that keep the number inside (width, height).

    One line ("ASN00042") or two ("ASN" over "00042"), whichever allows the bigger font.
    """
    lines_options = [[text], [text[:len(PREFIX)], text[len(PREFIX):]]]
    best = None
    for lines in lines_options:
        size = height // len(lines)
        while size > 8:
            f = font(size)
            if max(f.getlength(line) for line in lines) <= width and size * 1.15 * len(lines) <= height:
                break
            size -= 1
        if best is None or size > best[0]:
            best = (size, lines)
    return best


def render_sheet(t, numbers):
    """One A4 page with a QR code and the number on each label; nothing leaves its label."""
    from PIL import Image, ImageDraw
    page = Image.new("L", (px(A4_MM[0]), px(A4_MM[1])), 255)
    draw = ImageDraw.Draw(page)
    pad = px(PAD_MM)
    off, width, height = text_box(t)
    for (x, y, w, h), n in zip(boxes(t), numbers):
        page.paste(qr_image(label_text(n), height), (px(x) + pad, px(y) + pad))
        size, lines = fit_text(label_text(n), width, height)
        draw.multiline_text((px(x) + off, px(y) + px(h) / 2), "\n".join(lines), font=font(size), fill=0,
                            anchor="lm", spacing=round(size * 0.15))
    return page


def render_separator():
    """A4 page with a big separator code: Paperless splits the scan here and drops this page."""
    from PIL import Image, ImageDraw
    page = Image.new("L", (px(A4_MM[0]), px(A4_MM[1])), 255)
    side = px(80)
    page.paste(qr_image(SEPARATOR, side), ((page.width - side) // 2, px(60)))
    draw = ImageDraw.Draw(page)
    mid = page.width // 2
    draw.text((mid, px(160)), "ROZDZIELACZ", font=font(px(12)), fill=0, anchor="mm")
    draw.text((mid, px(180)), "Włóż między dokumenty w stosie do skanowania.", font=font(px(5)), fill=0, anchor="mm")
    draw.text((mid, px(190)), "Paperless podzieli skan w tym miejscu i usunie tę kartkę.", font=font(px(5)), fill=0, anchor="mm")
    draw.text((mid, px(200)), "Kartkę można używać wiele razy.", font=font(px(5)), fill=0, anchor="mm")
    return page


def save_pdf(pages, path):
    pages[0].save(path, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])


def read_state(path):
    try:
        with open(path) as f:
            return int(f.read().strip() or 0)
    except FileNotFoundError:
        return 0


def write_state(path, number):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(f"{number}\n")
    os.replace(tmp, path)


def db_max_asn():
    sys.path.insert(0, "/usr/src/paperless/src")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paperless.settings")
    import django
    django.setup()
    from django.db.models import Max
    from documents.models import Document
    # global_objects includes the trash: a trashed document still holds its ASN.
    return Document.global_objects.aggregate(m=Max("archive_serial_number"))["m"] or 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sheets", type=int, default=1, help="how many label sheets (default 1)")
    ap.add_argument("--template", choices=sorted(TEMPLATES), default="L4731")
    ap.add_argument("--separator", action="store_true", help="write the separator page instead of labels")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--state", default=STATE)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    if args.separator:
        path = os.path.join(args.out, "rozdzielacz.pdf")
        print(f"separator {SEPARATOR} -> {path}")
        if not args.dry_run:
            save_pdf([render_separator()], path)
        return 0

    if args.sheets < 1:
        ap.error("--sheets must be at least 1")
    t = TEMPLATES[args.template]
    db_max, last = db_max_asn(), read_state(args.state)
    first = next_number(db_max, last)
    last_new = first + args.sheets * t.per_sheet - 1
    path = os.path.join(args.out, f"naklejki-{t.name}-{label_text(first)}-{label_text(last_new)}.pdf")
    print(f"highest ASN in Paperless {db_max}, last printed {last}: {label_text(first)}..{label_text(last_new)} "
          f"({args.sheets} x {t.per_sheet}) -> {path}")
    if args.dry_run:
        return 0
    numbers = list(range(first, last_new + 1))
    pages = [render_sheet(t, numbers[i:i + t.per_sheet]) for i in range(0, len(numbers), t.per_sheet)]
    save_pdf(pages, path)
    write_state(args.state, last_new)
    return 0


if __name__ == "__main__":
    sys.exit(main())
