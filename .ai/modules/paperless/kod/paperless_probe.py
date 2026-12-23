"""Probe run inside paperless-webserver-1 (HOM-213, lesson of HOM-214).

`ct101-op sonda paperless` pipes /opt/paperless/paperless_probe.py to
`docker exec -i paperless-webserver-1 python3 -`; wdroz.py calls it. It converts a tiny
HTML page (Chromium route, used for e-mails) and a tiny text file (LibreOffice route, used for
office documents) through Gotenberg with Paperless's own gotenberg_client, so a Gotenberg version
whose API the client does not speak fails here, not only on the next real document.
Prints one line; exit 0 = both conversions returned a PDF. Writes nothing outside a temp dir.
"""
import os
import sys
import tempfile
from pathlib import Path

from gotenberg_client import GotenbergClient

URL = os.environ.get("PAPERLESS_TIKA_GOTENBERG_ENDPOINT", "http://gotenberg:3000")


def convert(route, src):
    with route as r:
        if hasattr(r, "index"):
            r.index(src)
        else:
            r.convert(src)
        body = r.run().content
    if not body.startswith(b"%PDF"):
        raise RuntimeError(f"odpowiedź to nie PDF ({len(body)} B)")
    return len(body)


def main():
    out = []
    with tempfile.TemporaryDirectory() as d, GotenbergClient(host=URL, timeout=60) as c:
        html = Path(d, "index.html")
        html.write_text("<html><body><p>homelab smoke</p></body></html>")
        txt = Path(d, "smoke.txt")
        txt.write_text("homelab smoke\n")
        for name, route, src in (("Chromium", c.chromium.html_to_pdf(), html),
                                 ("LibreOffice", c.libre_office.to_pdf(), txt)):
            try:
                out.append(f"{name} {convert(route, src)} B")
            except Exception as e:  # noqa: BLE001 - any error = conversion broken
                print(f"Gotenberg {URL}: {name}: {type(e).__name__}: {str(e)[:150]}")
                return 1
    print("Gotenberg: " + ", ".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
