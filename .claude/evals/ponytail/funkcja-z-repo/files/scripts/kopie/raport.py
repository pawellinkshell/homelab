#!/usr/bin/env python3
"""Backup report: one line per job with its duration in seconds; keeps the last report.

  raport.py <jobs.json>     # [{"nazwa": "immich", "czas": "45m"}, ...]
"""
import json
import os
import sys

from czas import sekundy
from pliki import zapisz_json

OSTATNI = os.environ.get("KOPIE_RAPORT", os.path.expanduser("~/.local/state/kopie/raport.json"))


def wiersze(zadania):
    return [f"{z['nazwa']}: {sekundy(z['czas'])} s" for z in zadania]


def main(argv):
    with open(argv[1], encoding="utf-8") as f:
        linie = wiersze(json.load(f))
    print("\n".join(linie))
    zapisz_json(OSTATNI, linie)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
