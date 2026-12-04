#!/usr/bin/env python3
"""Backup alarm: prints `ALARM <job>` for every job that ran longer than LIMIT, exit 1 if any.

  alarm.py <jobs.json>      # same input as raport.py; run by a timer every 15 minutes
"""
import json
import sys

from czas import sekundy

LIMIT = "1h"


def za_dlugie(zadania, limit=LIMIT):
    return [z["nazwa"] for z in zadania if sekundy(z["czas"]) > sekundy(limit)]


def main(argv):
    with open(argv[1], encoding="utf-8") as f:
        nazwy = za_dlugie(json.load(f))
    for n in nazwy:
        print(f"ALARM {n}")
    return 1 if nazwy else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
