---
name: asn-labels
description: Prints ASN barcode label sheets or the PATCHT separator page for Paperless with naklejki_asn.py inside the webserver container, numbering after the highest ASN in use and the last printed one; run when the owner asks for new ASN stickers or a separator page, or an import fails with a duplicate ASN.
---

# Procedure: ASN labels and separator page

Unit of work: `.ai/modules/paperless/kod/asn/naklejki_asn.py` (mounted read-only into `webserver` as `/usr/src/paperless/scripts/naklejki_asn.py`). Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- The owner wants a sheet of ASN stickers (`ASN00042` → ASN 42) or the `PATCHT` separator page that splits a scan. [`.ai/modules/paperless/kod/README.md` „Kody kreskowe i ASN”]
- An import failed because the ASN is already taken (duplicate). [README table „Kod”]

## Steps
1. Preview the number range, nothing written: `docker compose exec -u 1000 webserver python3 /usr/src/paperless/scripts/naklejki_asn.py --dry-run`. The first number is max(highest ASN in Paperless, last printed) + 1. [script docstring]
2. Write the sheets: same command without `--dry-run`, plus `--sheets N` and `--template L4731` (default, 189 labels 25.4 × 10 mm) or `--template L7651` (65 labels). Always `-u 1000`, else the files become root-owned. [script `TEMPLATES`, argparse]
3. Separator page: `--separator` writes `rozdzielacz.pdf` instead of labels. [README]
4. Output lands in `/mnt/crucial/dokumenty/do-druku` (FileBrowser source `do-druku`); tell the owner the file name. The last printed number is kept in `data/asn-ostatni-wydrukowany.txt` (CT 101 disk, vzdump), so an unscanned sheet never repeats numbers. [compose `webserver.volumes`; script `STATE`]
5. Duplicate ASN on import: the sticker was used twice; the owner re-scans with a fresh sticker. Never edit the state file to lower the number.

## Check
- `python3 .ai/modules/paperless/kod/asn/test_naklejki_asn.py` after any change to the script (numbering, sheet layout, state file).
- A change to the script is deployed per [DEPLOY.md](@/deploy/DEPLOY.md) (manifest restarts `webserver`).
