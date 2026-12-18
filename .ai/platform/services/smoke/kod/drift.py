#!/usr/bin/env python3
"""Kontrola rozjazdu wdrożeń z main (HOM-313): raz na dobę jedno `ssh pve-op drift json`.

`pve-op drift` (tylko odczyt, bez licznika zmian) porównuje wszystkie komponenty `deploy`
i stosy `app-deploy` z origin/main. Ten skrypt zapisuje wynik dla kafelka Homepage
(`--zapisz /var/lib/claude-usage/drift.json`, wiersze „Stan”, „Wynik”, „Najstarsza zmiana”)
i gdy jakiś komponent odstaje dłużej niż 24 h, zakłada jedno zadanie dla agentów
(`renowacja.linear_issue`). Niczego nie wdraża. Zadanie nie powstaje drugi raz, dopóki
poprzednie jest otwarte i wymienia każdy z tych komponentów (HOM-1342; stan: `--stan`,
domyślnie /var/lib/homelab-drift/stan.json).

    python3 .ai/platform/services/smoke/kod/drift.py --sucho          # tylko wypisz, bez zapisu i zadania
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_AGE_H = 24
# kind "owner" (HOM-420): pve-op only compares, the owner installs (claude-gate, tier 3).
OWNER_NOTE = {"owner": " (instaluje właściciel według .ai/platform/engine/claude-gate/kod/README.md: prośba "
                       "„Dla właściciela” w zadaniu)"}
RETRIES = 4          # pve-op ma jeden zamek: inna operacja trwa → ponów po minucie
RETRY_WAIT = 60


def fetch():
    """Wynik `pve-op drift json` jako dict; wyjątek RuntimeError z powodem."""
    err = "?"
    for i in range(RETRIES):
        r = subprocess.run(["ssh", "pve-op", "drift", "json"], capture_output=True, text=True,
                           timeout=600)
        if r.returncode == 0:
            try:
                return json.loads(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError) as e:
                raise RuntimeError(f"nieczytelny wynik drift: {e}")
        err = (r.stderr or r.stdout).strip()[-200:]
        if "another pve-op operation is running" not in err or i == RETRIES - 1:
            break
        time.sleep(RETRY_WAIT)
    raise RuntimeError(err)


def parse(ts):
    return dt.datetime.fromisoformat(ts).replace(tzinfo=None) if ts else None


def short(ts):
    d = parse(ts)
    return d.strftime("%d.%m %H:%M") if d else "?"


def summarize(data, now):
    """Dict dla kafelka + lista komponentów starszych niż MAX_AGE_H."""
    rows = data["components"]
    differs = [r for r in rows if r["state"] == "differs"]
    errors = [r for r in rows if r["state"] == "error"]
    old = []
    for r in differs:
        d = parse(r.get("oldest"))
        if d is None or now - d > dt.timedelta(hours=MAX_AGE_H):
            old.append(r)
    ages = [parse(r["oldest"]) for r in differs if r.get("oldest")]
    if differs:
        lista = ", ".join(f"{r['name']} (od {short(r.get('oldest'))})" for r in differs)
    else:
        lista = "wszystko zgodne z main"
    if errors:
        lista += " · nie sprawdzono: " + ", ".join(r["name"] for r in errors)
    stan = "rozjazd" if differs else "błąd kontroli" if errors else "OK"
    return {
        "stan": stan,
        "wynik": lista,
        "rozjazd": len(differs),
        "sprawdzono": len(rows) - len(errors),
        "najstarsza": short(min(ages).isoformat()) if ages else "-",
        "main": data.get("commit", "")[:8],
        "czas": now.strftime("%Y-%m-%d %H:%M"),
    }, old


def write_json(path, out):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def load_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def report(old, state_path, dry, issue_fn=None, open_fn=None):
    """Zadanie dla agentów o starych rozjazdach; None gdy nic do zrobienia lub już jest."""
    if not old:
        return None
    st = load_state(state_path)
    if issue_fn is None:
        if HERE not in sys.path:  # python3 -I nie dodaje katalogu skryptu
            sys.path.insert(0, HERE)
        import renowacja
        issue_fn, open_fn = renowacja.linear_issue, renowacja.linear_open
    # HOM-1342: skip only when the open issue already names every old component (an open issue
    # about immich hid 16 days of new drift); state without "nazwy" covers nothing
    if (set(r["name"] for r in old) <= set(st.get("nazwy", ()))
            and st.get("zadanie") and open_fn and open_fn(st["zadanie"])):
        return None
    names = ", ".join(r["name"] for r in old)
    lines = "\n".join(f"- `{r['name']}`: {len(r['files'])} plik(ów), najstarsza niewdrożona "
                      f"zmiana {short(r.get('oldest'))}" + OWNER_NOTE.get(r.get("kind"), "")
                      for r in old)
    desc = (f"Kontrola rozjazdu (HOM-313) znalazła komponenty, w których host odstaje od `main` "
            f"dłużej niż {MAX_AGE_H} h:\n\n{lines}\n\nCo zrobić: `ssh pve-op deploy-diff <komponent>` "
            f"albo `app-diff <stos>`, sprawdzić zmianę, wdrożyć (`deploy`, `wdroz.py <stos>`) "
            f"i zweryfikować. Jeśli rozjazd jest zamierzony (zmiana klasy C czeka na właściciela), "
            f"zapisać to w zadaniu. Kontrola sama niczego nie wdraża.")
    if dry:
        print(f"[zadanie] Rozjazd wdrożeń: {names}\n{desc}")
        return None
    ident, url = issue_fn(f"Rozjazd wdrożeń z main: {names}", desc,
                          labels=["Bug", "Obszar/lenovo-pve"])
    write_json(state_path, {"zadanie": ident, "url": url, "nazwy": [r["name"] for r in old],
                            "czas": dt.datetime.now().strftime("%Y-%m-%d %H:%M")})
    return ident


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--zapisz", help="plik JSON dla kafelka Homepage")
    ap.add_argument("--stan", default="/var/lib/homelab-drift/stan.json")
    ap.add_argument("--sucho", action="store_true", help="nic nie zapisuj ani nie zakładaj")
    a = ap.parse_args(argv)
    now = dt.datetime.now()
    try:
        data = fetch()
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        out = {"stan": "błąd kontroli", "wynik": f"pve-op drift: {e}"[:200], "rozjazd": "-",
               "sprawdzono": 0, "najstarsza": "-", "main": "",
               "czas": now.strftime("%Y-%m-%d %H:%M")}
        if a.zapisz and not a.sucho:
            write_json(a.zapisz, out)
        print(out["wynik"], file=sys.stderr)
        return 1
    out, old = summarize(data, now)
    print(json.dumps(out, ensure_ascii=False))
    if a.zapisz and not a.sucho:
        write_json(a.zapisz, out)
    ident = report(old, a.stan, a.sucho)
    if ident:
        print(f"zadanie: {ident}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
