---
name: scan-shrink
description: Checks or changes the Paperless pre-consume script zmniejsz.py that shrinks large images and iPhone scan pages before OCR, with a manual run on a copy and the full tests in the Paperless image; run when an import is slow or huge, the webserver log shows zmniejsz errors, or the shrink rules change.
---

# Procedure: pre-consume shrink

Unit of work: `.ai/modules/paperless/kod/pre-consume/zmniejsz.py` (`PAPERLESS_PRE_CONSUME_SCRIPT`, mounted into `webserver` as `/usr/src/paperless/scripts/zmniejsz.py`). Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- A new scan is much larger than expected, OCR is slow, or memory of `webserver` peaks on one document. [`.ai/modules/paperless/kod/README.md` „Mniejsze skany”]
- `docker compose logs webserver | grep zmniejsz:` shows errors, or the owner wants other limits.

## Steps
1. Rules: an image above 9 Mpx → 9 Mpx JPEG q80, only if smaller; a page fully covered by an image below 150 ppi (iPhone Files scan, 1 px = 1 pt) → page resized to 300 ppi, pixels unchanged. Encrypted or signed PDFs, annotations, text PDFs and other files stay as they are. [script docstring; README table]
2. It is fail-open: any error leaves the file untouched and exits 0, so an import is never blocked. Keep it so (invariant `pre-consume-shrink`, documented rule `originals-untouched`, [invariants.yaml](@/agent/invariants.yaml)).
3. Try it on a copy, never on a stored original: `docker compose exec -T webserver /usr/src/paperless/scripts/zmniejsz.py IN.pdf OUT.pdf` prints what it would change. [README]
4. Existing documents are never reprocessed (the gain was ~25 MB of ~175 MB). [README; HOM-361]
5. Barcodes are read before the script, so `PAPERLESS_CONSUMER_BARCODE_DPI` stays `150` (invariant `barcode-dpi`). [compose `webserver.environment`]

## Check
- `python3 .ai/modules/paperless/kod/pre-consume/test_zmniejsz.py` (size rules anywhere); the full PDF/JPEG tests need the Paperless image: the `docker run --rm --memory 1g … /t/test_zmniejsz.py` command in the test header.
- A change is deployed per [DEPLOY.md](@/deploy/DEPLOY.md) (manifest restarts `webserver`); then import one scan and read the `zmniejsz:` log line.
