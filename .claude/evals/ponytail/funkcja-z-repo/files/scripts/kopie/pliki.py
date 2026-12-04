"""State files of the backup scripts: JSON read with a default, written atomically."""
import json
import os


def wczytaj_json(sciezka, domyslne):
    """The JSON in `sciezka`, or `domyslne` when the file is missing or broken."""
    try:
        with open(sciezka, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return domyslne


def zapisz_json(sciezka, dane):
    """Write JSON atomically (temp file + rename), creating the folder; a crash never leaves half a file."""
    os.makedirs(os.path.dirname(sciezka) or ".", exist_ok=True)
    tmp = f"{sciezka}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dane, f, ensure_ascii=False, indent=1)
    os.replace(tmp, sciezka)
