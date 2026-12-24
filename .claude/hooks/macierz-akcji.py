#!/usr/bin/env python3
"""PreToolUse hook (HOM-395): action matrix, a domain agent edits only its Bounded Context.

The second layer of the executability matrix: `.ai/platform/engine/pr-flow/kod/macierz` (HOM-382) decides whether
a task may start; this hook decides whether a session with a role may do one action on one
resource. Sessions without a role are left alone (the hook allows everything).

Role (first found wins):
    env HOMELAB_ROLA=<role>                       (CT 104 / Orca, manual runs)
    $CLAUDE_JOB_DIR/rola                          (written by `handoff --rola`, CT 103)
    <repo root>/.claude/rola                      (file in the worktree, git-ignored)
A role file holds a role name, or JSON {"rola": "<role>", "zadanie": "HOM-xx"}.

A role is a module or service (`.ai/modules/<role>/agent/agent.yaml`, which wins over
`.ai/platform/engine/<role>/agent/`, `.ai/infra/compute/<role>/agent/` (HOM-1794) and
`.ai/platform/services/<role>/agent/agent.yaml`, HOM-928, HOM-1127; the old service folders are
not read, HOM-1137; paths = `write_paths`, or the card's `code_refs` when there are none), a
domain (`.ai/domains/<role>/domena.yaml`: the paths of its services, of the `modules:` in its
wiring.yaml (HOM-2008) and of the platform agents whose agent.yaml says `domain: <role>`, plus every OKF card with `domain: <role>`, the agent card of
each such platform agent, and their `code_refs`), or the built-in role `zaleznosci` (dependency manifests only). Role files are read from the repo the
edited file lives in.

Rules (id in the deny message):
    role-unknown        a role is set but has no definition: every repo edit is denied
    role-file           Edit/Write of the session's own $CLAUDE_JOB_DIR/rola
    bounded-context     Edit/Write/MultiEdit/NotebookEdit of a repo path outside the role paths
    dependencies        a dependency manifest (requirements*.txt, pyproject.toml, package.json,
                        Pipfile, a Dockerfile that installs a new package), or
                        `npm|pip|yarn|pnpm|uv install/add <package>`, outside role `zaleznosci`
    pr-after-check      `gh pr create` before the issue's last ledger check is CHECK_PASSED
                        (skipped where there is no ledger file, e.g. CT 104)

Paths outside the repo (memory, job tmp) are not checked. Every denial is one ledger event
`execution.action.denied` (data: rule, role, tool, path or command) through .ai/platform/engine/ledger/kod/zdarzenie
when the ledger file exists (CT 103); without one (CT 104) the same line goes to MACIERZ_ODMOWY
(~/.local/state/homelab/macierz-akcji-odmowy.jsonl). A write error is ignored.
The hook is a guardrail for a cooperating agent, not a sandbox: shell writes (`sed -i`, `>`)
are not parsed; in CT 104 the Jev gate judges shell commands.
"""
import datetime
import fnmatch
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ZDARZENIE = os.environ.get("ZDARZENIE_BIN")
LEDGER = os.environ.get("ZDARZENIA_PLIK", os.path.expanduser("~/.local/state/homelab/zdarzenia.jsonl"))
FALLBACK = os.environ.get("MACIERZ_ODMOWY",
                          os.path.expanduser("~/.local/state/homelab/macierz-akcji-odmowy.jsonl"))
DEP_ROLE = "zaleznosci"
DEP_ALIASES = {"zaleznosci", "zależności", "dependencies"}
DEP_FILES = ("requirements*.txt", "pyproject.toml", "package.json", "Pipfile", "Pipfile.lock",
             "setup.py", "setup.cfg", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
             "poetry.lock", "uv.lock")
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
ISSUE_RE = re.compile(r"(?i)(?<![a-z0-9])hom-(\d{1,5})(?!\d)")
INSTALL_RE = re.compile(r"(?:pip3?|python3?\s+-m\s+pip|uv\s+pip)\s+install\b(.*)"
                        r"|(?:npm|pnpm|bun)\s+(?:install|i|add)\b(.*)"
                        r"|(?:yarn|uv|poetry)\s+add\b(.*)"
                        r"|(?:apt-get|apt)\s+install\b(.*)|apk\s+add\b(.*)")
CHECK_PASSED = {"CHECK_PASSED", "verification.check.passed"}
CHECK_FAILED = {"CHECK_FAILED", "verification.check.failed"}


# ---------- role ----------

def read_role_file(path):
    try:
        text = Path(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not text:
        return None
    if text.startswith("{"):
        try:
            d = json.loads(text)
        except ValueError:
            return {"rola": "?niepoprawny-plik", "zadanie": None}
        return {"rola": str(d.get("rola") or "").strip() or None, "zadanie": d.get("zadanie")}
    return {"rola": text.splitlines()[0].strip(), "zadanie": None}


def find_role(env, root):
    if env.get("HOMELAB_ROLA", "").strip():
        return {"rola": env["HOMELAB_ROLA"].strip(), "zadanie": env.get("HOMELAB_ZADANIE")}
    for p in ([Path(env["CLAUDE_JOB_DIR"]) / "rola"] if env.get("CLAUDE_JOB_DIR") else []) + \
             ([Path(root) / ".claude" / "rola"] if root else []):
        r = read_role_file(p)
        if r and r.get("rola"):
            return r
    return None


def repo_root(path):
    """The nearest directory holding a real `.git`: a dir with `HEAD`, or the file of a worktree.
    An empty `.git` dir (left in /tmp by a killed Codex sandbox, HOM-897) is not a repo."""
    p = Path(path)
    for d in [p] + list(p.parents):
        g = d / ".git"
        if g.is_file() or (g / "HEAD").is_file():
            return d
    return None


# ---------- role definitions (no PyYAML: inline lists only, as in the repo files) ----------

def yaml_key(text, key):
    """Value of a top-level `key:` line; inline `[a, b]` lists become Python lists."""
    m = re.search(rf"(?m)^{re.escape(key)}:\s*(.*?)\s*(?:#.*)?$", text)
    if not m:
        return None
    v = m.group(1)
    if v.startswith("[") and v.endswith("]"):
        return [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
    return v.strip("'\"")


def as_list(v):
    return v if isinstance(v, list) else ([v] if v else [])


def frontmatter(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    return m.group(1) if m else ""


# Card folders of an agent, first wins: the unit card next to agent/ (modules HOM-928, engine and
# compute units HOM-1794), then a platform service whose agent/card.md is the card (HOM-1127, HOM-1137).
AGENT_HOMES = (".ai/modules/{}", ".ai/platform/engine/{}", ".ai/infra/compute/{}", ".ai/platform/services/{}/agent")
AGENT_ROOTS = tuple(h.split("/{}")[0] for h in AGENT_HOMES)


def agent_folder(home, svc):
    """The folder holding agent.yaml for a card folder of AGENT_HOMES."""
    f = home.format(svc)
    return f if f.endswith("/agent") else f + "/agent"


def agent_yaml(root, svc):
    """(text, card folder) of the agent's agent.yaml, first of AGENT_HOMES; None when none exists."""
    for home in AGENT_HOMES:
        try:
            return (Path(root) / agent_folder(home, svc) / "agent.yaml").read_text(encoding="utf-8"), home.format(svc)
        except OSError:
            continue
    return None


def agent_names(root):
    """Agent names of every root with <name>/agent/agent.yaml."""
    out = set()
    for r in AGENT_ROOTS:
        out |= {p.parent.parent.name for p in (Path(root) / r).glob("*/agent/agent.yaml")}
    return sorted(out)


def service_paths(root, svc):
    got = agent_yaml(root, svc)
    if got is None:
        return None
    text, folder = got
    paths = as_list(yaml_key(text, "write_paths"))
    if not paths:
        paths = as_list(yaml_key(frontmatter(Path(root) / folder / "card.md"), "code_refs")) + \
                [f"{folder}/card.md"]
    return list(paths)


def role_paths(root, role):
    """Repo globs the role may edit, or None when the role has no definition."""
    if role in DEP_ALIASES:
        return [f"**/{n}" for n in DEP_FILES] + list(DEP_FILES) + ["**/Dockerfile*", "Dockerfile*"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", role or ""):
        return None
    got = service_paths(root, role)
    if got is not None:
        return got
    try:
        dom = (Path(root) / f".ai/domains/{role}/domena.yaml").read_text(encoding="utf-8")
    except OSError:
        return None
    paths = []
    svcs = as_list(yaml_key(dom, "services"))
    try:
        wiring = (Path(root) / f".ai/domains/{role}/wiring.yaml").read_text(encoding="utf-8")
    except OSError:
        wiring = ""  # check_okf.py fails on a domain without it
    svcs += [m for m in as_list(yaml_key(wiring, "modules")) if m not in svcs]
    cards = [c for c in sorted((Path(root) / ".ai/okf").glob("*.md"))
             if yaml_key(frontmatter(c), "domain") == role]
    for r in AGENT_ROOTS[1:]:  # HOM-1137: the domain of a platform agent is in agent.yaml; modules: above
        for m in sorted((Path(root) / r).glob("*/agent/agent.yaml")):
            if yaml_key(m.read_text(encoding="utf-8"), "domain") != role:
                continue
            if m.parent.parent.name not in svcs:
                svcs.append(m.parent.parent.name)
            card = m.parent / "card.md" if r == ".ai/platform/services" else m.parent.parent / "card.md"
            if card.is_file():
                cards.append(card)
    for svc in svcs:
        paths += service_paths(root, svc) or []
    for card in cards:
        paths.append(card.relative_to(root).as_posix())
        paths += as_list(yaml_key(frontmatter(card), "code_refs"))
    return paths


# ---------- matching ----------

def glob_re(pattern):
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def allowed(rel, paths):
    for p in paths:
        p = p.strip().removeprefix("./")
        if any(c in p for c in "*?["):
            if glob_re(p).match(rel):
                return p
        elif rel == p.rstrip("/") or rel.startswith(p.rstrip("/") + "/"):
            return p
    return None


def is_dep_manifest(rel):
    name = rel.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatchcase(name, n) for n in DEP_FILES)


def is_dockerfile(rel):
    return rel.rsplit("/", 1)[-1].startswith("Dockerfile")


def packages(cmd_tail):
    """Package names after an install verb (no flags, no `-r FILE`, no local paths)."""
    try:
        words = shlex.split(cmd_tail, comments=True)
    except ValueError:
        words = cmd_tail.split()
    out, skip = [], False
    for w in words:
        if w in ("&&", "||", ";", "|", "\\") or w.startswith(("&", "|", ";")):
            break
        if skip:
            skip = False
            continue
        if w in ("-r", "--requirement", "-c", "--constraint", "-e", "--editable", "-t",
                 "--target", "--prefix", "-i", "--index-url", "--extra-index-url"):
            skip = True
            continue
        if w.startswith(("-", ".", "/", "~", "$")):
            continue
        out.append(w)
    return out


MESSAGE_ARG = re.compile(r"""(\s(?:-m|--message|--body|--title|-b|-t)[\s=]+)(?:'[^']*'|"(?:[^"\\]|\\.)*")""",
                         re.S)
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.S | re.M)


def installs(text, shell=False):
    """Set of packages installed by commands in a text (shell command or Dockerfile).
    shell=True first drops heredoc bodies and quoted -m/--body/--title texts (file contents,
    commit and PR messages), not commands."""
    got = set()
    if shell:
        text = MESSAGE_ARG.sub(r"\1MSG", HEREDOC.sub("", text))
    for seg in re.split(r"&&|\|\||;|\n|\|", text.replace("\\\n", " ")):
        m = INSTALL_RE.search(seg)
        if m:
            tail = next(g for g in m.groups() if g is not None)
            got |= set(packages(tail))
    return got


# ---------- decision (pure: inputs in, (rule, message) or None out) ----------

def new_text(tool, inp, old):
    if tool == "Write":
        return inp.get("content") or ""
    if tool == "Edit":
        return (old or "").replace(inp.get("old_string") or "", inp.get("new_string") or "", 1) \
            if inp.get("old_string") else (inp.get("new_string") or "")
    if tool == "MultiEdit":
        text = old or ""
        for e in inp.get("edits") or []:
            text = text.replace(e.get("old_string") or "", e.get("new_string") or "", 1)
        return text
    return ""


def decide_edit(role, paths, rel, tool, inp, old):
    if paths is None:
        return ("role-unknown", f"rola „{role}” nie ma definicji (brak .ai/modules/{role}/agent/agent.yaml, "
                f".ai/platform/services/{role}/agent/agent.yaml i .ai/domains/{role}/domena.yaml); edycje w repo są zablokowane")
    dep_role = role in DEP_ALIASES
    if not dep_role and is_dep_manifest(rel):
        return ("dependencies", f"{rel} to manifest zależności: zmienia go tylko sesja z rolą „{DEP_ROLE}” "
                "albo właściciel (ochrona przed zmyśloną paczką i złośliwym postinstall)")
    if not dep_role and is_dockerfile(rel):
        added = sorted(installs(new_text(tool, inp, old)) - installs(old or ""))
        if added:
            return ("dependencies", f"{rel} instaluje nowe paczki ({', '.join(added)}): tylko rola "
                    f"„{DEP_ROLE}” albo właściciel")
    if dep_role and is_dockerfile(rel):
        return None
    if allowed(rel, paths):
        return None
    return ("bounded-context", f"{rel} jest poza Bounded Contextem roli „{role}” "
            f"(dozwolone: {', '.join(paths[:8])}{' …' if len(paths) > 8 else ''})")


def last_check(events, issue):
    last = None
    for e in events:
        if e.get("issue") == issue and e.get("type") in CHECK_PASSED | CHECK_FAILED:
            last = e.get("type")
    return last


def decide_bash(role, command, issue, events):
    """events None = no ledger here (rule skipped)."""
    if role not in DEP_ALIASES:
        pk = sorted(installs(command, shell=True))
        if pk:
            return ("dependencies", f"instalacja nowej paczki ({', '.join(pk)}) tylko z rolą „{DEP_ROLE}” "
                    "albo za zgodą właściciela; `npm ci` i `pip install -r` z istniejącego pliku są dozwolone")
    if re.search(r"(?:^|[;&|(`\s])gh\s+pr\s+create\b", command) and events is not None:
        if not issue:
            return ("pr-after-check", "nie znam zadania sesji (rola bez `zadanie`, gałąź bez hom-N), "
                    "więc nie sprawdzę CHECK_PASSED w dzienniku")
        got = last_check(events, issue)
        if got not in CHECK_PASSED:
            return ("pr-after-check", f"PR dopiero po zielonym `python3 .ai/platform/engine/checks/kod/run_checks.py`: "
                    f"ostatnie sprawdzenie {issue} w dzienniku to {got or 'brak'}, nie CHECK_PASSED")
    return None


# ---------- I/O ----------

def read_events(path):
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        return None
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def branch_issue(cwd):
    try:
        r = subprocess.run(["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    m = ISSUE_RE.search(r.stdout.strip()) if r.returncode == 0 else None
    return f"HOM-{m.group(1)}" if m else None


def zdarzenie(root):
    """The ledger script: ZDARZENIE, else the repo's."""
    if ZDARZENIE or not root:
        return ZDARZENIE or None
    return str(Path(root) / ".ai/platform/engine/ledger/kod/zdarzenie")


def log_denial(root, issue, session, rule, role, tool, target):
    """Ledger event through .ai/platform/engine/ledger/kod/zdarzenie where the ledger exists (CT 103). Elsewhere
    (CT 104: no ledger, and no repo code run from a run worktree) one line of the same shape in
    MACIERZ_ODMOWY. Any error is ignored: the denial stands."""
    data = {"rule": rule, "role": role, "tool": tool, "target": target[:300]}
    zd = zdarzenie(root)
    if not Path(LEDGER).exists() or not zd or not Path(zd).exists():
        ev = {"v": 1, "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
              "type": "execution.action.denied", "issue": issue, "session": session,
              "source": "macierz-akcji", "data": data}
        try:
            Path(FALLBACK).parent.mkdir(parents=True, exist_ok=True)
            with open(FALLBACK, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return
    cmd = [sys.executable, zd, "dodaj", "execution.action.denied", "--source", "macierz-akcji",
           "--data", json.dumps(data, ensure_ascii=False)]
    cmd += ["--issue", issue] if issue else []
    cmd += ["--session", session] if session else []
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def deny(rule, msg):
    reason = f"Macierz akcji (HOM-395), reguła {rule}: {msg}."
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                             "permissionDecision": "deny",
                                             "permissionDecisionReason": reason}},
                     ensure_ascii=False))


def main(stdin=sys.stdin, env=os.environ):
    try:
        data = json.load(stdin)
    except ValueError:
        return 0
    tool = data.get("tool_name") or ""
    inp = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()
    path = Path(cwd)
    if tool in EDIT_TOOLS:
        target = inp.get("file_path") or inp.get("notebook_path") or ""
        if not target:
            return 0
        path = Path(target if os.path.isabs(target) else os.path.join(cwd, target))
        path = Path(os.path.normpath(path))
        root = repo_root(path.parent)
    elif tool == "Bash":
        target = inp.get("command") or ""
        root = repo_root(Path(cwd))
    else:
        return 0
    role = find_role(env, root)
    if not role:
        return 0
    name = role["rola"]
    issue = role.get("zadanie") or env.get("HOMELAB_ZADANIE") or branch_issue(cwd)
    job_role = Path(env["CLAUDE_JOB_DIR"]) / "rola" if env.get("CLAUDE_JOB_DIR") else None
    if tool in EDIT_TOOLS and job_role and os.path.realpath(path) == os.path.realpath(job_role):
        got = ("role-file", "sesja nie zmienia własnej roli")
        log_denial(root, issue, data.get("session_id"), got[0], name, tool, str(path))
        deny(*got)
        return 0
    if tool in EDIT_TOOLS:
        if root is None:
            return 0                                   # outside any repo: not a Bounded Context
        try:
            rel = path.resolve().relative_to(Path(root).resolve()).as_posix()
        except ValueError:
            rel = path.relative_to(root).as_posix()
        try:
            old = path.read_text(encoding="utf-8") if path.is_file() else ""
        except (OSError, UnicodeDecodeError):
            old = ""
        got = decide_edit(name, role_paths(root, name), rel, tool, inp, old)
        target = rel
    else:
        got = decide_bash(name, target, issue, read_events(LEDGER))
    if got:
        log_denial(root, issue, data.get("session_id"), got[0], name, tool, target)
        deny(*got)
    return 0


if __name__ == "__main__":
    sys.exit(main())
