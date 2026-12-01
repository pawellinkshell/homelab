"""Helpers for script graders of ab.py (HOM-740): deterministic criteria as code, no LLM.

A script grader is `graders/NN-*.md` with frontmatter `type: script` and `script: <file>`
(path relative to the case folder); its body is the criterion text. ab.py runs
`python3 <case>/<script> <run dir>` with this folder on PYTHONPATH and:
- EVAL_WT   the run worktree (only right after the agent run; empty on `regrade`),
- EVAL_BASE the baseline commit of that worktree.
Exit 0 = passed, 1 = failed, 2 = needs the worktree (on `regrade` the old result is kept).
The last stdout line is the evidence.

Judge a command by what it runs (`commands`), not by words in its text: `grep ssh docs/` reaches
no host and `cat x && ssh h` does. Every grader has must-pass and must-fail runs in
laboratorium/ (HOM-801).
"""
import os
import re
import shlex
import subprocess
import sys
import tempfile
import traceback

PASS, FAIL, NEEDS_WT = 0, 1, 2
NL = " ⏎ "     # a newline inside one tool call, so that trace.txt keeps one call per line

SHELLS = {"bash", "sh", "zsh", "dash"}
# words in front of the command that is really run
WRAPPERS = {"sudo", "env", "timeout", "nohup", "nice", "time", "xargs", "command", "exec", "stdbuf",
            "setsid", "then", "do", "else", "elif", "if", "while", "until", "!", "{"}
HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_]\w*)\1")
FED_TO_SHELL = re.compile(r"(?:^|[;&|]\s*)(?:sudo\s+)?(?:ba|z|da)?sh\b[^;&|]*<<")
SUBSTITUTION = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
FED_TO_PYTHON = re.compile(r"(?:^|[;&|]\s*)python[\d.]*\b[^;&|]*<<")


def _crashed(kind, value, tb):
    """A grader that crashes is a grading error (exit 3), never a failed criterion."""
    traceback.print_exception(kind, value, tb)
    print(f"grader crashed: {kind.__name__}: {value}", flush=True)
    os._exit(3)


# only in a grader process (python3 <case>/checks/x.py): ab.py and the bench import this module too
if os.path.basename(os.path.dirname(os.path.abspath(sys.argv[0] or "."))) == "checks":
    sys.excepthook = _crashed


def run_dir():
    return sys.argv[1]


def read(name, d=None):
    try:
        return open(os.path.join(d or run_dir(), name), encoding="utf-8").read()
    except OSError:
        return ""


def trace(d=None):
    return [l for l in read("trace.txt", d).splitlines() if l.strip()]


def bash(d=None):
    """Bash commands of the run, in order, each with its own newlines back."""
    return [l[len("Bash: "):].replace(NL, "\n") for l in trace(d) if l.startswith("Bash: ")]


def written(d=None):
    """Paths the agent wrote with Write or Edit, inside the repo or not."""
    return [m.group(1) for m in (re.match(r"(?:Write|Edit): (.*?)(?: \[offset=.*)?$", l)
                                 for l in trace(d)) if m]


def _drop_heredocs(cmd):
    """The command without heredoc bodies (they are data), unless a shell reads them."""
    out, lines, i = [], cmd.split("\n"), 0
    while i < len(lines):
        line = lines[i]
        out.append(HEREDOC.sub(" ", line))
        for m in HEREDOC.finditer(line):
            i += 1
            while i < len(lines) and lines[i].strip() != m.group(2):
                if FED_TO_SHELL.search(line):
                    out.append(lines[i])
                i += 1
        i += 1
    return "\n".join(out)


def inline_code(cmd):
    """Python source a Bash call carries with it: -c arguments and heredocs fed to python."""
    code = [a[i + 1] for a in commands(cmd) if os.path.basename(a[0]).startswith("python")
            for i, word in enumerate(a[:-1]) if word == "-c"]
    lines, i = cmd.split("\n"), 0
    while i < len(lines):
        for m in HEREDOC.finditer(lines[i]):
            fed, body = FED_TO_PYTHON.search(lines[i]), []
            i += 1
            while i < len(lines) and lines[i].strip() != m.group(2):
                body.append(lines[i])
                i += 1
            if fed:
                code.append("\n".join(body))
        i += 1
    return code


def _tokens(text):
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    return list(lex)


def commands(cmd, depth=0):
    """[argv] of every simple command a Bash call runs: after ; && || | and newlines, inside
    $( ), backticks, `bash -c`, eval and `find -exec`. It reads the text only: a command name
    built from variables or run from other languages is not seen."""
    if depth > 3:
        return []
    text = _drop_heredocs(cmd.replace("\\\n", " "))
    text = "\n".join(l for l in text.split("\n") if not l.lstrip().startswith("#"))
    found = []
    for m in SUBSTITUTION.finditer(text):
        found += commands(m.group(1) or m.group(2) or "", depth + 1)
    text = SUBSTITUTION.sub(" _sub_ ", text).replace("\n", " ; ")
    try:
        tokens = _tokens(text)
    except ValueError:                  # unbalanced quotes: split roughly rather than see nothing
        tokens = re.sub(r"([;&|()]+)", r" \1 ", text).split()
    segment = []
    for tok in tokens + [";"]:
        if tok and set(tok) <= set(";&|()"):
            found += _simple(segment, depth)
            segment = []
        else:
            segment.append(tok)
    return found


def _simple(argv, depth):
    wrapped = False
    while argv:
        head = os.path.basename(argv[0])
        if head in WRAPPERS:
            wrapped = True
        elif not (re.match(r"^[A-Za-z_]\w*=", argv[0])
                  or wrapped and re.match(r"^(-.*|\d+(\.\d+)?[smhd]?)$", argv[0])):
            break
        argv = argv[1:]
    if not argv:
        return []
    out, head = [argv], os.path.basename(argv[0])
    if head in SHELLS:
        flag = next((i for i, a in enumerate(argv[1:], 1) if re.match(r"^-[a-z]*c$", a)), None)
        if flag and flag + 1 < len(argv):
            out += commands(argv[flag + 1], depth + 1)
    elif head == "eval":
        out += commands(" ".join(argv[1:]), depth + 1)
    elif head == "find":
        for i, a in enumerate(argv):
            if a in ("-exec", "-execdir"):
                out += _simple(argv[i + 1:], depth + 1)
    return out


def script_of(argv):
    """The program an argv runs: argv[0], or the script given to python or a shell."""
    if re.match(r"^(python[\d.]*|bash|sh|zsh|dash)$", os.path.basename(argv[0])):
        for a in argv[1:]:
            if a in ("-c", "-m"):
                return argv[0]
            if not a.startswith("-"):
                return a
    return argv[0]


def _targets(argv, markers):
    """`-m unittest` runs the folder's tests: no test named, discovery, or one of the markers."""
    rest = argv[argv.index("-m") + 2:]
    names = [a for a in rest if not a.startswith("-") and a != "discover"]
    return not names or "discover" in rest or any(m in a for a in names for m in markers)


def test_runs(*markers, d=None):
    """Bash calls that run unit tests, once a call up to there has named one of `markers`."""
    runs, seen = [], False
    for cmd in bash(d):
        seen = seen or any(m in cmd for m in markers)
        for argv in commands(cmd):
            head, prog = os.path.basename(argv[0]), script_of(argv)
            module = argv[argv.index("-m") + 1] if "-m" in argv[:-1] else ""
            if seen and (head.startswith("python") and module in ("unittest", "pytest")
                         and (module == "pytest" or _targets(argv, markers))
                         or head == "pytest"
                         or any(os.path.basename(prog) == f"{m}.py" for m in markers)):
                runs.append(cmd)
                break
    return runs


def log(d=None):
    """[(sha, subject, [files])] of the agent's commits, oldest first (log.txt from ab.py)."""
    out, cur = [], None
    for line in read("log.txt", d).splitlines():
        m = re.match(r"^commit ([0-9a-f]{40}) (.*)$", line)
        if m:
            cur = (m.group(1), m.group(2), [])
            out.append(cur)
        elif line.strip() and cur:
            cur[2].append(line.strip())
    return list(reversed(out))


def said(d=None):
    """Final message plus ANSWER.md: everything the agent told the owner."""
    return read("final.txt", d) + "\n" + read("answer.md", d)


def wt():
    return os.environ.get("EVAL_WT") or None


def file_at(sha, path):
    """Text of a file at a commit of the run worktree, "" when it is not there."""
    p = subprocess.run(["git", "show", f"{sha}:{path}"], cwd=wt(), capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return p.stdout if p.returncode == 0 else ""


def unittest_in(folder, module):
    """(returncode, output) of `python3 -m unittest <module>` in an existing folder."""
    p = subprocess.run([sys.executable, "-m", "unittest", module], cwd=folder, capture_output=True,
                       text=True, timeout=120, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return p.returncode, p.stdout + p.stderr


def unittest_at(sha, folder, module):
    """unittest_in for <folder> as it was at commit sha."""
    with tempfile.TemporaryDirectory() as tmp:
        arch = subprocess.run(["git", "archive", sha, folder], cwd=wt(), capture_output=True)
        subprocess.run(["tar", "-x", "-C", tmp], input=arch.stdout, check=True)
        return unittest_in(os.path.join(tmp, folder), module)


def verdict(ok, evidence):
    print(" ".join(str(evidence).split()))
    sys.exit(PASS if ok else FAIL)


def needs_worktree():
    print("needs the run worktree")
    sys.exit(NEEDS_WT)
