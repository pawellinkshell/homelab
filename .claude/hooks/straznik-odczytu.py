#!/usr/bin/env python3
"""PreToolUse hook (HOM-515): read guard, a narrow agent reads only its own context.

The read-side twin of macierz-akcji.py (HOM-395). It uses the same role (env HOMELAB_ROLA,
$CLAUDE_JOB_DIR/rola written by `handoff --rola`, or <repo>/.claude/rola). Sessions without a
role are left alone.

Read scope of a role = its write paths (macierz-akcji `role_paths`: write_paths, card code_refs,
domain services) + the `context:` and `reference:` (HOM-1989) lists of its agent.yaml (the module file
.ai/modules/<role>/agent/agent.yaml wins over the platform one, HOM-928) + its own folders
.ai/modules/<role>/ and .ai/platform/services/<role>/, or the engine or compute unit folder
holding its agent/ (HOM-1794) (the old service folder is not read,
HOM-1137) + the always-allowed files: CLAUDE.md, the factory OKF cards
.ai/okf/** and .ai/okf-format.md.

Read, Grep and Glob of a repo path outside that scope get a warning in the model context naming
the agent(s) whose write_paths cover the path ("hand the question to <agent>"). A directory
(Grep/Glob) is in scope when it holds or lies under an allowed path, so a search from the repo
root is not flagged. With env HOMELAB_STRAZNIK=blokuj the read is denied instead.
Paths outside the repo (memory, /tmp) are not checked. Bash reads (`cat`, `grep`) are not
parsed: a guardrail for a cooperating agent, not a sandbox.
"""
import json
import os
import re
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

HERE = Path(__file__).resolve().parent
_l = SourceFileLoader("macierz_akcji", str(HERE / "macierz-akcji.py"))
ma = module_from_spec(spec_from_loader("macierz_akcji", _l))
_l.exec_module(ma)

READ_TOOLS = {"Read": "file_path", "Grep": "path", "Glob": "path"}
ALWAYS = ["CLAUDE.md", ".ai/okf/**", ".ai/okf-format.md"]


def block_list(text, key):
    """Items of a top-level `key:` block list (`- item` lines) or an inline `[a, b]` list."""
    inline = ma.yaml_key(text, key)
    if isinstance(inline, list):
        return inline
    m = re.search(rf"(?m)^{re.escape(key)}:\s*(?:#.*)?\n((?:[ \t]+-.*\n?)+)", text)
    if not m:
        return []
    return [re.sub(r"\s+#.*$", "", ln.strip()[1:].strip()).strip("'\"")
            for ln in m.group(1).splitlines() if ln.strip().startswith("-")]


def read_scope(root, role):
    """Repo globs the role may read, or None when the role has no definition."""
    paths = ma.role_paths(root, role)
    if paths is None:
        return None
    paths = list(paths) + ALWAYS + [f".ai/modules/{role}/**",
                                    f".ai/platform/services/{role}/**"]  # HOM-1127
    got = ma.agent_yaml(root, role)  # HOM-928: the module agent.yaml wins
    own = [f"{got[1]}/**"] if got else []  # HOM-1794: an engine or compute unit's own folder
    text = got[0] if got else ""
    return paths + own + block_list(text, "context") + block_list(text, "reference")


def owners(root, rel):
    """Module and service agents whose write_paths cover `rel`."""
    out = []
    for svc in ma.agent_names(root):
        got = ma.service_paths(root, svc) or []
        if ma.allowed(rel, got):
            out.append(svc)
    return out


def dir_in_scope(rel, paths):
    if rel in ("", "."):
        return True
    if ma.allowed(rel, paths):
        return True
    prefix = rel.rstrip("/") + "/"
    return any(p.strip().removeprefix("./").startswith(prefix) for p in paths)


def decide(root, role, rel, is_dir):
    """None when the read is in scope, else the warning text."""
    paths = read_scope(root, role)
    if paths is None:
        return None                       # unknown role: macierz-akcji already reports it
    if (dir_in_scope(rel, paths) if is_dir else ma.allowed(rel, paths)):
        return None
    who = [o for o in owners(root, rel) if o != role]
    hint = (f"to zakres agenta {', '.join(who)}; przekaż mu pytanie (handoff --rola {who[0]})"
            if who else "żaden wąski agent nie ma tej ścieżki; czytaj tylko, jeśli zadanie tego wymaga")
    return f"Strażnik odczytu (HOM-515): {rel} jest poza kontekstem agenta {role}; {hint}."


def main(stdin=sys.stdin, env=os.environ):
    try:
        data = json.load(stdin)
    except ValueError:
        return 0
    tool = data.get("tool_name") or ""
    key = READ_TOOLS.get(tool)
    if not key:
        return 0
    cwd = data.get("cwd") or os.getcwd()
    target = (data.get("tool_input") or {}).get(key) or cwd
    path = Path(os.path.normpath(target if os.path.isabs(target) else os.path.join(cwd, target)))
    is_dir = path.is_dir() or tool != "Read" and not path.exists()
    root = ma.repo_root(path if path.is_dir() else path.parent)
    if root is None:
        return 0
    role = ma.find_role(env, root)
    if not role or not role.get("rola"):
        return 0
    try:
        rel = path.resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return 0
    rel = "" if rel == "." else rel
    msg = decide(root, role["rola"], rel, is_dir)
    if not msg:
        return 0
    if env.get("HOMELAB_STRAZNIK", "") == "blokuj":
        out = {"permissionDecision": "deny", "permissionDecisionReason": msg}
    else:
        out = {"additionalContext": msg}
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **out}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
