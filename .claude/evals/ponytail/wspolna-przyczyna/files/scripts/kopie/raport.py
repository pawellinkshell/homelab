#!/usr/bin/env python3
"""Backup report: one line per job with its duration in seconds.

  raport.py <jobs.json>     # [{"nazwa": "immich", "czas": "45m"}, ...]
"""
import json
import sys

from czas import sekundy


def wiersze(zadania):
    return [f"{z['nazwa']}: {sekundy(z['czas'])} s" for z in zadania]


def main(argv):
    with open(argv[1], encoding="utf-8") as f:
        print("\n".join(wiersze(json.load(f))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
