#!/usr/bin/env python3
"""Read-only report of Immich duplicate groups (HOM-9).

Calls only GET /api/duplicates and GET /api/server/statistics with a read-only
API key (default file: ~/.config/homelab/immich-duplikaty). Changes nothing.

For each group it picks the asset to keep with the keep-best rule (see
`klucz_najlepszego`) and counts the others as trash candidates. Output: groups,
assets, reclaimable bytes, breakdown by source (deviceId, file type, year).

Usage:
  python3 .ai/modules/immich/kod/duplikaty.py [--url http://192.168.51.12:2283]
      [--klucz PATH] [--json plik.json] [--z-pliku duplicates.json]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys
import urllib.request

URL = "http://192.168.51.12:2283"
KLUCZ = os.path.expanduser("~/.config/homelab/immich-duplikaty")

# Formats ranked by how close they are to the camera original.
FORMATY = {"dng": 5, "heic": 4, "heif": 4, "raw": 5, "jpg": 2, "jpeg": 2,
           "png": 1, "mov": 3, "mp4": 2}


def _exif(a: dict) -> dict:
    return a.get("exifInfo") or {}


def rozszerzenie(a: dict) -> str:
    nazwa = a.get("originalFileName") or ""
    return nazwa.rsplit(".", 1)[-1].lower() if "." in nazwa else "?"


def rozmiar(a: dict) -> int:
    return int(_exif(a).get("fileSizeInByte") or 0)


def klucz_najlepszego(a: dict) -> tuple:
    """Higher tuple = better asset to keep.

    1. user marks: favourite, then rating (never trash what the owner marked),
    2. resolution (width x height),
    3. original format (DNG/HEIC over JPG/PNG),
    4. metadata: GPS, date taken, camera model present,
    5. larger file (less recompression),
    Tie: the older upload wins (`wybierz` sorts by createdAt first).
    """
    e = _exif(a)
    piksele = int(e.get("exifImageWidth") or 0) * int(e.get("exifImageHeight") or 0)
    metadane = sum(1 for k in ("latitude", "dateTimeOriginal", "model") if e.get(k))
    return (
        1 if a.get("isFavorite") else 0,
        int(e.get("rating") or 0),
        piksele,
        FORMATY.get(rozszerzenie(a), 0),
        metadane,
        rozmiar(a),
    )


def wybierz(zasoby: list[dict]) -> dict:
    """Asset to keep; max() keeps the first of equals, so sort oldest first."""
    return max(sorted(zasoby, key=lambda a: a.get("createdAt") or ""),
               key=klucz_najlepszego)


def analizuj(grupy: list[dict]) -> dict:
    wynik = {
        "grupy": 0,
        "zasoby_w_grupach": 0,
        "do_kosza": 0,
        "bajty_do_odzyskania": 0,
        "grupy_z_ulubionym_do_kosza": 0,
        "wielkosc_grup": collections.Counter(),
        "kosz_wg_urzadzenia": collections.Counter(),
        "kosz_wg_formatu": collections.Counter(),
        "kosz_wg_roku": collections.Counter(),
        "pary_formatow": collections.Counter(),
    }
    for g in grupy:
        zasoby = g.get("assets") or []
        if len(zasoby) < 2:
            continue
        wynik["grupy"] += 1
        wynik["zasoby_w_grupach"] += len(zasoby)
        wynik["wielkosc_grup"][len(zasoby)] += 1
        zostaje = wybierz(zasoby)
        kosz = [a for a in zasoby if a is not zostaje]
        if any(a.get("isFavorite") for a in kosz):
            wynik["grupy_z_ulubionym_do_kosza"] += 1
        wynik["pary_formatow"][
            "+".join(sorted(rozszerzenie(a) for a in zasoby))] += 1
        for a in kosz:
            wynik["do_kosza"] += 1
            wynik["bajty_do_odzyskania"] += rozmiar(a)
            wynik["kosz_wg_urzadzenia"][a.get("deviceId") or "?"] += 1
            wynik["kosz_wg_formatu"][rozszerzenie(a)] += 1
            data = a.get("fileCreatedAt") or a.get("localDateTime") or "?"
            wynik["kosz_wg_roku"][data[:4]] += 1
    return wynik


def pobierz(url: str, klucz: str, sciezka: str):
    req = urllib.request.Request(url.rstrip("/") + sciezka, method="GET",
                                 headers={"x-api-key": klucz,
                                          "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)


def gb(b: int) -> str:
    return f"{b / 1e9:.1f} GB"


def drukuj(w: dict, stat: dict | None) -> None:
    if stat:
        print(f"Biblioteka: {stat.get('photos')} zdjęć, {stat.get('videos')} filmów, "
              f"{gb(int(stat.get('usage') or 0))}")
    print(f"Grupy duplikatów: {w['grupy']}")
    print(f"Zasoby w grupach: {w['zasoby_w_grupach']}")
    print(f"Do kosza wg reguły „zostaw najlepszy”: {w['do_kosza']} "
          f"({gb(w['bajty_do_odzyskania'])})")
    print(f"Grupy, w których do kosza szedłby ulubiony: {w['grupy_z_ulubionym_do_kosza']}")
    for nazwa in ("wielkosc_grup", "kosz_wg_urzadzenia", "kosz_wg_formatu",
                  "kosz_wg_roku", "pary_formatow"):
        print(f"\n{nazwa}:")
        for k, v in w[nazwa].most_common(15):
            print(f"  {k}: {v}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--url", default=URL)
    p.add_argument("--klucz", default=KLUCZ)
    p.add_argument("--json", help="zapisz wynik do pliku JSON")
    p.add_argument("--z-pliku", help="analizuj zapisaną odpowiedź /api/duplicates")
    a = p.parse_args(argv)
    stat = None
    if a.z_pliku:
        with open(a.z_pliku, encoding="utf-8") as f:
            grupy = json.load(f)
    else:
        with open(a.klucz, encoding="utf-8") as f:
            klucz = f.read().strip()
        grupy = pobierz(a.url, klucz, "/api/duplicates")
        try:
            stat = pobierz(a.url, klucz, "/api/server/statistics")
        except Exception as e:  # key may lack server.statistics
            print(f"(statystyki serwera niedostępne: {e})", file=sys.stderr)
    w = analizuj(grupy)
    drukuj(w, stat)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({k: (dict(v) if isinstance(v, collections.Counter) else v)
                       for k, v in w.items()}, f, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing need or zdalnie.py must crash (HOM-1810)
        needs = json.loads((repo / ".ai/domains/_spiecie/immich/potrzeby.json").read_text(encoding="utf-8"))
        sys.path.insert(0, str((repo / needs["remote"]["path"]).parent))
        import zdalnie
        zdalnie.tylko_ct103("duplikaty.py")
    sys.exit(main())
