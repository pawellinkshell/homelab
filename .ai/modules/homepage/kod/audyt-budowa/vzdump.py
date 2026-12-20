#!/usr/bin/env python3
"""Compare the vzdump jobs on pve with .ai/modules/homepage/kod/audyt-budowa/vzdump.json (HOM-468). Read only.

The schedule and retention live in /etc/pve/jobs.cfg (root, set by the owner). This script
reads them through the PVE API (`GET /cluster/backup`, token PVEAuditor in
~/.config/homelab/pve-token, certificate key pinned as in .ai/platform/engine/orca/kod/pve-diag) and prints
every difference against the repo file. Volatile fields (id, next-run) are ignored; a job is
matched by its schedule and storage.

Usage (repo root, CT 103):
    python3 .ai/modules/homepage/kod/audyt-budowa/vzdump.py            # exit 0 same, 1 differences, 3 API error
    python3 .ai/modules/homepage/kod/audyt-budowa/vzdump.py --plik F   # JSON of /cluster/backup from a file instead of the API
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WZOR = HERE / "vzdump.json"
CONF = Path(os.path.expanduser("~/.config/homelab"))
HOST = "192.168.51.10:8006"
POMIJANE = {"id", "next-run"}


def klucz(job):
    return (job.get("schedule"), job.get("storage"))


def porownaj(wzor, jobs):
    """Return a list of Polish difference lines; empty = repo and host agree."""
    roznice = []
    host = {klucz(j): j for j in jobs if j.get("type", "vzdump") == "vzdump"}
    repo = {klucz(j): j for j in wzor}
    for k, w in repo.items():
        h = host.get(k)
        if h is None:
            roznice.append("brak na hoście: zadanie %s → %s" % k)
            continue
        for pole in sorted((set(w) | set(h)) - POMIJANE):
            if w.get(pole) != h.get(pole):
                roznice.append("%s → %s: %s repo=%s host=%s" % (k + (pole, json.dumps(w.get(pole), ensure_ascii=False),
                                                                     json.dumps(h.get(pole), ensure_ascii=False))))
    for k in host.keys() - repo.keys():
        roznice.append("nie ma w repo: zadanie %s → %s" % k)
    return roznice


def z_api():
    token = (CONF / "pve-token").read_text().strip()
    pin = (CONF / "pve-pubkey-pin").read_text().strip()
    # -k only together with --pinnedpubkey: the key is checked, the self-signed chain is not.
    p = subprocess.run(["curl", "-sS", "-k", "--pinnedpubkey", pin, "--max-time", "20", "-f",
                        "-H", "Authorization: " + token, "https://%s/api2/json/cluster/backup" % HOST],
                       capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError("curl %d: %s" % (p.returncode, p.stderr.strip()))
    return json.loads(p.stdout)["data"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plik", help="JSON of GET /cluster/backup (the API answer or its data list)")
    a = ap.parse_args(argv)
    wzor = json.loads(WZOR.read_text())["zadania"]
    try:
        if a.plik:
            dane = json.loads(Path(a.plik).read_text())
            jobs = dane["data"] if isinstance(dane, dict) else dane
            if not isinstance(jobs, list) or not all(isinstance(j, dict) for j in jobs):
                raise ValueError("expected a list of job objects")
        else:
            jobs = z_api()
    except (OSError, ValueError, KeyError, RuntimeError) as e:
        print("vzdump: nie udało się odczytać zadań: %s" % e, file=sys.stderr)
        return 3
    roznice = porownaj(wzor, jobs)
    for r in roznice:
        print(r)
    if not roznice:
        print("vzdump: %d zadanie(a) na hoście zgodne z %s" % (len(wzor), WZOR.relative_to(HERE.parents[4])))
    return 1 if roznice else 0


if __name__ == "__main__":
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path[:0] = [str(repo / d) for d in (".ai/platform/engine/claude-code/kod", "scripts/agent")]
        import zdalnie
        zdalnie.tylko_ct103("vzdump.py")
    sys.exit(main())
