"""Durations from backup job logs: '1h30m', '45m', '90s' -> seconds."""
import re

JEDNOSTKI = {"h": 3600, "m": 60, "s": 1}


def sekundy(tekst):
    """'45m' -> 2700. Raises ValueError on text that is not a duration."""
    tekst = tekst.strip()
    czesci = re.findall(r"(\d+)([hms])", tekst)
    if not czesci or "".join(a + b for a, b in czesci) != tekst:
        raise ValueError(f"not a duration: {tekst!r}")
    liczba, jednostka = czesci[0]
    return int(liczba) * JEDNOSTKI[jednostka]
