#!/usr/bin/env python3
"""zdalnie: on the owner's laptop, run a homelab command in CT 103 over SSH (HOM-757).

`pr-review`, `automerge`, `handoff` and `.ai/platform/services/smoke/kod/wdroz.py` call `przekaz` first;
scripts that need CT 103 state call `tylko_ct103` (list: `skrypty` in zdalne.json). On the
laptop (WSL) it sends the call to CT 103 (`ssh ct103`, forced command
.ai/platform/engine/claude-code/kod/laptop-brama), prints the same output and exits with the same code; state,
tokens and kill switches stay in CT 103. Everywhere else it does nothing. Nothing ever falls
back to a local run. The allowed commands and flags: .ai/platform/engine/claude-code/kod/zdalne.json, checked
here and again by the gate.

    python3 .ai/platform/engine/claude-code/kod/zdalnie.py ping              # does the connection work?
    python3 .ai/platform/engine/claude-code/kod/zdalnie.py tylko-ct103 NAME  # exit 69 with a message on the laptop

Exit codes of its own: 2 refused (nothing ran), 69 CT 103 unreachable (nothing ran), 75 the
connection dropped after the start (result unknown: read the state before a retry).
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2])
TABLE = REPO / ".ai/platform/engine/claude-code/kod/zdalne.json"
HOST = "ct103"
MARK = "\x1ezdalnie "  # control lines of the gate on stderr: start | koniec N | odmowa <why>
REFUSED, UNREACHABLE, UNKNOWN = 2, 69, 75
MAX_REQUEST = 2_000_000
VALUES = {"liczba": r"[0-9]{1,9}", "nazwa": r"[a-z0-9][a-z0-9_-]{0,63}",
          "id": r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", "tekst": r"[^\x00]{0,20000}"}
SESSION = r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}"


class Odmowa(Exception):
    pass


def na_laptopie():
    # native Windows has no /proc; ZDALNIE_OSRELEASE (tests, the fake CT 103) still decides alone
    if sys.platform == "win32" and "ZDALNIE_OSRELEASE" not in os.environ:
        return True
    path = os.environ.get("ZDALNIE_OSRELEASE", "/proc/sys/kernel/osrelease")
    try:
        return "microsoft" in Path(path).read_text().lower()
    except OSError:
        return False


def tabela():
    return json.loads(TABLE.read_text(encoding="utf-8"))["polecenia"]


def pasuje(rodzaj, wartosc):
    if not re.fullmatch(VALUES[rodzaj], wartosc):
        raise Odmowa("niedozwolona wartość: %r" % wartosc[:80])


def sprawdz(polecenie, argv):
    """Check argv against the table. Returns [(index, prefix)] of the file values: argv[index]
    is prefix + path. Raises Odmowa for anything off the list (exact flag names only, so an
    argparse abbreviation is refused too)."""
    spec = tabela().get(polecenie)
    if spec is None:
        raise Odmowa("polecenie spoza listy: %r" % str(polecenie)[:80])
    if not isinstance(argv, list) or not all(isinstance(a, str) and "\0" not in a for a in argv):
        raise Odmowa("argumenty muszą być listą napisów")
    pliki, pozycyjne, i = [], 0, 0
    while i < len(argv):
        arg = argv[i]
        if not (arg.startswith("-") and len(arg) > 1):
            pozycyjne += 1
            if pozycyjne > 1:
                raise Odmowa("za dużo argumentów")
            pasuje(spec["pozycyjne"], arg)
            i += 1
            continue
        flaga, rowne, wartosc = arg.partition("=")
        if flaga not in spec["flagi"]:
            raise Odmowa("flaga spoza listy: %s" % flaga[:80])
        rodzaj, prefix = spec["flagi"][flaga], flaga + "="
        if rodzaj is None:
            if rowne:
                raise Odmowa("flaga %s nie przyjmuje wartości" % flaga)
            i += 1
            continue
        if not rowne:
            if i + 1 >= len(argv) or argv[i + 1].startswith("-"):
                if rodzaj.endswith("?"):
                    i += 1
                    continue
                raise Odmowa("flaga %s wymaga wartości" % flaga)
            i, prefix = i + 1, ""
            wartosc = argv[i]
        if rodzaj == "plik":
            pliki.append((i, prefix))
        else:
            pasuje(rodzaj.rstrip("?"), wartosc)
        i += 1
    return pliki


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, timeout=60)


def niewyslana_praca():
    """Why the laptop work in the current directory is not safe to hand off, or "" (A5)."""
    status = git("status", "--porcelain")
    if status.returncode:
        return "ten katalog nie jest checkoutem repozytorium"
    if status.stdout.strip():
        return "są niezapisane zmiany (git status); zrób commit i push"
    branches = git("branch", "-r", "--contains", "HEAD")
    if branches.returncode or not branches.stdout.strip():
        return "są niewypchnięte commity (HEAD nie ma na żadnej gałęzi zdalnej); zrób push"
    return ""


def zapytanie(polecenie, argv):
    """The JSON sent to the gate: checked argv, file contents instead of laptop paths."""
    files = {}
    if polecenie != "ping":
        for index, prefix in sprawdz(polecenie, argv):
            path = argv[index][len(prefix):]
            try:
                files[str(index)] = {"name": os.path.basename(path),
                                     "text": Path(path).read_text(encoding="utf-8")}
            except (OSError, UnicodeError) as e:
                raise Odmowa("nie mogę odczytać pliku %s (%s)" % (path, type(e).__name__))
        argv = list(argv)
        for index, prefix in sprawdz(polecenie, argv):
            argv[index] = prefix + "plik"  # the laptop path means nothing in CT 103
    session = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    data = json.dumps({"v": 1, "cmd": polecenie, "argv": argv, "files": files,
                       "session": session if re.fullmatch(SESSION, session) else ""})
    if len(data) > MAX_REQUEST:
        raise Odmowa("za duże zapytanie (%d bajtów)" % len(data))
    return data


def powiedz(text):
    print("zdalnie: " + text, file=sys.stderr, flush=True)


def wyslij(data):
    """Run the request in CT 103; stdout goes straight through, stderr minus the markers."""
    cmd = [os.environ.get("ZDALNIE_SSH", "ssh"), "-T", "-o", "BatchMode=yes",
           "-o", "ConnectTimeout=" + os.environ.get("ZDALNIE_CONNECT_TIMEOUT", "5"),
           "-o", "ServerAliveInterval=30", HOST]
    sys.stdout.flush()
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as e:
        powiedz("nie mogę uruchomić ssh (%s). Nic nie zostało uruchomione." % e.strerror)
        return UNREACHABLE
    try:
        p.stdin.write(data.encode())
        p.stdin.close()
    except OSError:
        pass  # ssh ended already; the missing start marker tells the rest
    started, code, refusal, noise = False, None, None, []
    for raw in p.stderr:
        line = raw.decode(errors="replace")
        before, mark, control = line.partition(MARK)
        if before:
            if started:
                sys.stderr.write(before)
                sys.stderr.flush()
            else:
                noise.append(before)
        if not mark:
            continue
        word, _, rest = control.strip().partition(" ")
        if word == "start":
            started = True
        elif word == "koniec" and rest.isdigit():
            code = int(rest)
        elif word == "odmowa":
            refusal = rest
    p.wait()
    if code is not None:
        return code
    if refusal is not None:
        powiedz("CT 103 odmówił: %s. Nic nie zostało uruchomione." % refusal)
        return REFUSED
    sys.stderr.write("".join(noise))
    if started:
        powiedz("połączenie z CT 103 zerwane w trakcie; wynik nieznany. Sprawdź stan (PR, "
                "pr-review --result, handoff --tree, ssh pve-op recent) przed ponowieniem.")
        return UNKNOWN
    powiedz("brak połączenia z CT 103 (`ssh %s`, kod %d). Nic nie zostało uruchomione. Sprawdź "
            "`python3 .ai/platform/engine/claude-code/kod/stanowisko-check`; poza siecią domową użyj Remote Control."
            % (HOST, p.returncode))
    return UNREACHABLE


def deleguj(polecenie, argv):
    """Exit code of the run in CT 103, or None when the command has to run here."""
    if not na_laptopie():
        return None
    spec = tabela()[polecenie]
    # usage text, local-only flags, and runs with stubbed tools (tests) stay on this machine
    if (not argv or {"-h", "--help", *spec.get("lokalne_flagi", [])} & set(argv)
            or any(name in os.environ for name in spec.get("lokalnie_gdy", []))):
        return None
    try:
        data = zapytanie(polecenie, argv)
        if polecenie == "handoff" and not {a.split("=")[0] for a in argv} & {"--check", "--tree"}:
            why = niewyslana_praca()
            if why:
                raise Odmowa("handoff wymaga wysłanej pracy: " + why)
    except Odmowa as e:
        powiedz("%s. Nic nie zostało uruchomione." % e)
        return REFUSED
    return wyslij(data)


def przekaz(polecenie, argv):
    code = deleguj(polecenie, argv)
    if code is not None:
        sys.exit(code)


def tylko_ct103(nazwa):
    """Guard of a script that needs CT 103 state: on the laptop, say so and exit 69."""
    if na_laptopie():
        powiedz("%s działa tylko w CT 103. Uruchom to w sesji CT 103 (Remote Control)." % nazwa)
        sys.exit(UNREACHABLE)


def main(argv):
    if argv == ["ping"]:
        return wyslij(zapytanie("ping", []))
    if len(argv) == 2 and argv[0] == "tylko-ct103":
        tylko_ct103(argv[1])
        return 0
    print(__doc__.strip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
