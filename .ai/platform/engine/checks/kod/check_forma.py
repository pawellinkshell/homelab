#!/usr/bin/env python3
"""Form of commit messages and PR bodies (HOM-645): one validator, rules in forma.json.

The owner's rule (2026-11-25): form rules are rigid and deterministic, and they fail when the
commit or the PR body is written, not in the review. This script is the single check for:

- a commit message (Conventional Commits `type(scope): subject`, English, HOM-xx, see
  forma.json `commit`; commits authored before `cc_od` need only English + HOM-xx),
- a PR title and body (forma.json `pr`: `Closes HOM-xx`, sections „Zmiany” and „Weryfikacja”,
  a `Klasa: A|B|C` line equal to the class of the changed files, no WIP, the lines
  `Wdrożenie: …` / `Eval: …` that the changed paths require, `pr.linie`, HOM-732), plus every finding of
  .ai/platform/engine/pr-flow/kod/kryteria-dowody (evidence per criterion A<n>, „Delta karty”, no footer).

Usage:
  check_forma.py                              same as `commits`
  check_forma.py commit MSG_FILE              commit-msg hook (.ai/platform/engine/checks/kod/hooks/commit-msg)
  check_forma.py commits [--range BASE..HEAD] every non-merge commit of the branch (run_checks)
  check_forma.py pr --pr N [--issue-file F]   PR on GitHub: title, body, files, commits via gh
  check_forma.py pr --body-file B --title T [--base origin/main] [--issue-file F]
                                              before the PR exists: files and commits from git

Without --issue-file the criteria evidence (A<n>) is not checked; every other rule is.
Prints one finding per line, nothing when all is well. Findings carry only this script's text
(pr-review puts them into a trusted header). Exit 0 none, 1 findings, 2 bad usage or input.
PR_AUTHOR=renovate[bot]: PR rules and commit rules are skipped.
"""
import argparse
import datetime
import fnmatch
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
# HOM-1809: kryteria-dowody and pr-etykiety move together, the new folder first
AGENT = os.path.join(ROOT, ".ai/platform/engine/pr-flow/kod")
if not os.path.exists(os.path.join(AGENT, "pr-etykiety")):
    AGENT = os.path.join(ROOT, "scripts", "agent")
RULES_FILE = os.path.join(HERE, "forma.json")
GH = os.environ.get("GH") or (os.path.expanduser("~/.local/bin/gh")
                              if os.path.exists(os.path.expanduser("~/.local/bin/gh")) else "gh")
sys.path.insert(0, HERE)
import check_commits  # noqa: E402 - language + HOM-xx rule (HOM-342)

_mods = {}


def module(name, path):
    """Load a script without the .py suffix (kryteria-dowody, pr-etykiety) once."""
    if name not in _mods:
        loader = importlib.machinery.SourceFileLoader(name, path)
        spec = importlib.util.spec_from_loader(name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        _mods[name] = mod
    return _mods[name]


def dowody():
    return module("kryteria_dowody", os.path.join(AGENT, "kryteria-dowody"))


def rules(path=RULES_FILE):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def clean_message(text):
    """A commit message as git stores it: no `#` comment lines, nothing below the scissors."""
    out = []
    for line in text.splitlines():
        if line.startswith("# ------------------------ >8"):
            break
        if not line.startswith("#"):
            out.append(line)
    lines = "\n".join(out).strip("\n").split("\n")
    return lines[0].strip(), "\n".join(lines[1:]).strip("\n")


def when(iso):
    d = datetime.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)


def commit_findings(subject, body, date=None, r=None):
    """Problems of one commit message. date: ISO author date; None = now (hook)."""
    c = (r or rules())["commit"]
    if any(re.match(p, subject) for p in c["pomijaj"]):
        return []
    out = ["commit: " + p for p in check_commits.check_message(subject, body)]
    if date and when(date) < when(c["cc_od"]):
        return out
    m = re.match(c["temat"], subject)
    if not m:
        out.append("commit: subject is not Conventional Commits `type(scope): subject`, "
                   "types: " + ", ".join(c["typy"]))
    elif m.group("typ") not in c["typy"]:
        out.append("commit: type `%s` is not one of: %s" % (m.group("typ")[:20], ", ".join(c["typy"])))
    if len(subject) > c["max_dlugosc"]:
        out.append("commit: subject longer than %d characters" % c["max_dlugosc"])
    if c.get("bez_kropki_na_koncu") and subject.rstrip().endswith("."):
        out.append("commit: subject ends with a full stop")
    return out


def commits_findings(commits, r=None):
    """commits: [(sha, subject, body, iso date)]. Findings prefixed with the short SHA."""
    r = r or rules()
    out = []
    for sha, subject, body, date in commits:
        out += ["%s %s" % (p.split(": ", 1)[0], "%s: %s" % (sha[:7], p.split(": ", 1)[1]))
                for p in commit_findings(subject, body, date, r)]
    return out


def klasa(files):
    """Merge class of the changed files, as pr-etykiety sets the label (C = owner merges)."""
    return module("pr_etykiety", os.path.join(AGENT, "pr-etykiety")).klasa(files)


def has_section(body, name):
    kd = dowody()
    want = name.lower()
    return any(kd.heading(line) == want for line in body.splitlines())


def pr_findings(title, body, files=None, issue=None, r=None):
    """Findings of a PR title + body. files: [{filename, status, previous_filename}] or None."""
    p = (r or rules())["pr"]
    body = body or ""
    out = []
    if not re.search(p["closes"], body):
        out.append("E: PR body has no `Closes HOM-xx`")
    if re.search(p["wip"], title or ""):
        out.append("E: PR title says WIP; open a PR only for finished work")
    if len(title or "") > p["max_tytul"]:
        out.append("E: PR title longer than %d characters" % p["max_tytul"])
    for s in p["sekcje"]:
        if not has_section(body, s):
            out.append("E: PR body has no section „%s”" % s)
    declared = [m.group(1) for m in re.finditer(p["klasa"], body, re.M)]
    if not declared:
        out.append("E: PR body has no line `Klasa: A|B|C`")
    elif len(set(declared)) > 1:
        out.append("E: PR body names more than one class")
    elif files is not None:
        want = klasa(files)
        if declared[0] != want:
            out.append("E: PR body says `Klasa: %s`, the changed files are class %s" % (declared[0], want))
    names = [f["filename"] for f in files or []]
    out += line_findings(body, names, p)
    out += dowody().findings(issue or "", [body], names)
    return out


def _glob(path, patterns):
    return any(fnmatch.fnmatchcase(path, g) or fnmatch.fnmatchcase(os.path.basename(path), g)
               for g in patterns)


def line_findings(body, names, p):
    """HOM-732: body lines (`Wdrożenie: …`, `Eval: …`) that changed paths require, from forma.json
    `pr.linie`. Only the form is checked; whether the sentence is true stays with the reviewer.
    Findings quote forma.json, never the body or the file names."""
    out, missing = [], set()
    for rule in p.get("linie", []):
        if not any(_glob(n, rule["sciezki"]) and not _glob(n, rule.get("bez", [])) for n in names):
            continue
        name = rule["linia"]
        texts = [m.group(1).strip() for m in
                 re.finditer(r"^[ \t]*%s:[ \t]*(.*)$" % re.escape(name), body, re.M)]
        texts = [t for t in texts if t]
        if not texts:
            if name in missing:
                continue
            missing.add(name)
            msg = ("E: PR body has no line `%s: …`; the changed files match %s (forma.json "
                   "`pr.linie`, HOM-732; pr-utworz --%s)"
                   % (name, ", ".join("`%s`" % g for g in rule["sciezki"]),
                      {"Wdrożenie": "wdrozenie"}.get(name, name.lower())))
            out.append(msg)
            continue
        bare = rule.get("bez_powodu") or []
        if bare and any(re.fullmatch(r"(?:%s)\s*:?\s*" % "|".join(map(re.escape, bare)), t, re.I)
                        for t in texts):
            out.append("E: line `%s:` needs a reason after %s (`%s: <powód>`)"
                       % (name, " / ".join("`%s:`" % b for b in bare), bare[0]))
        if rule.get("wymaga") and not any(rule["wymaga"] in t for t in texts):
            out.append("E: line `%s:` must name `%s`; the changed files match %s (matrix row "
                       "model-prompt, Clean Agent M9)"
                       % (name, rule["wymaga"], ", ".join("`%s`" % g for g in rule["sciezki"])))
    return out


# --- inputs --------------------------------------------------------------------------------

def git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), check=True, capture_output=True,
                          text=True).stdout


def git_commits(rng):
    out = git("log", "--no-merges", "--format=%h%x1f%aI%x1f%s%x1f%b%x1e", rng)
    for rec in out.split("\x1e"):
        if rec.strip():
            sha, date, subject, body = (rec.strip("\n").split("\x1f") + ["", "", ""])[:4]
            yield sha.strip(), subject, body, date


STATUS = {"A": "added", "M": "modified", "D": "removed", "R": "renamed", "C": "copied", "T": "modified"}


def git_files(base, head="HEAD"):
    # -z: without it Git C-quotes unusual paths; bytes: text mode would turn a CR in a path into LF.
    # --raw: `:<old mode> <new mode> <old blob> <new blob> <status>`, the modes for HOM-1320
    out = subprocess.run(["git", "-C", ROOT, "diff", "--raw", "-z", "-M",
                          "%s...%s" % (base, head)], check=True, capture_output=True).stdout
    fields = iter(os.fsdecode(out).split("\0")[:-1])
    files = []
    for meta in fields:
        meta = meta.split()
        code = meta[-1]
        st = STATUS.get(code[:1], "modified")
        old = next(fields) if st in ("renamed", "copied") else None
        f = {"filename": next(fields), "status": st}
        if st == "renamed":
            f["previous_filename"] = old
            f["previous_mode"], f["mode"] = meta[0].lstrip(":"), meta[1]
            if code == "R100":  # the files API's `changes`: an exact rename changes no line
                f["changes"] = 0
            else:  # HOM-1319: the files API's `patch`, so a link-only stack move keeps its class
                f["patch"] = git("--literal-pathspecs", "diff", "--no-color", "-U0", "-M",
                                 "%s...%s" % (base, head), "--", old, f["filename"])
        files.append(f)
    return files


def gh(*args):
    r = subprocess.run([GH] + list(args), capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise OSError("gh %s: %s" % (args[0], r.stderr.strip()[:200]))
    return r.stdout


def full_message(headline, body):
    """GitHub cuts a long subject: headline `abc…`, body `…def` + blank line + rest. Join it back."""
    if headline.endswith("…") and body.startswith("…"):
        rest, _, body = body[1:].partition("\n")
        return headline[:-1] + rest.rstrip("\r"), body.lstrip("\r\n")
    return headline, body


def gh_pr(number):
    """(title, body, files, commits, author) of an open PR."""
    pr = json.loads(gh("pr", "view", str(number), "--json", "title,body,author,commits"))
    files = []
    for page in gh("api", "--paginate", "repos/{owner}/{repo}/pulls/%d/files?per_page=100" % number,
                   "--jq", ".[] | {filename, status, previous_filename, changes, patch}").splitlines():
        if page.strip():
            files.append({k: v for k, v in json.loads(page).items() if v is not None})
    am = module("pr_etykiety", os.path.join(AGENT, "pr-etykiety")).am
    if any(am.stack_move(f) for f in files):  # HOM-1320: the modes, as pr-etykiety reads them
        pull = json.loads(gh("api", "repos/{owner}/{repo}/pulls/%d" % number))
        files = am.add_modes(files, pull["base"]["sha"], pull["head"]["sha"],
                             lambda path: json.loads(gh("api", path)))
    # `gh pr view` has no parents (HOM-1259): merge commits, any subject (HOM-1242), come from REST.
    merges = {m["sha"] for m in (json.loads(x) for x in gh(
        "api", "--paginate", "repos/{owner}/{repo}/pulls/%d/commits?per_page=100" % number,
        "--jq", ".[] | {sha, parents: (.parents | length)}").splitlines() if x.strip())
        if m["parents"] > 1}
    commits = [(c.get("oid", ""),) + full_message(c.get("messageHeadline", ""), c.get("messageBody", ""))
               + (c.get("authoredDate", ""),) for c in pr.get("commits") or []
               if c.get("oid") not in merges]
    return pr.get("title", ""), pr.get("body") or "", files, commits, (pr.get("author") or {}).get("login")


def read(path):
    if path == "-":
        return sys.stdin.read()
    with open(path, encoding="utf-8") as f:
        return f.read()


def default_base():
    base = os.environ.get("HOMELAB_BASE") or "origin/main"
    ok = subprocess.run(["git", "-C", ROOT, "rev-parse", "--verify", "-q", base],
                        capture_output=True).returncode == 0
    return base if ok else "main"


def default_head():
    """PR head, not HEAD: on a pull_request event actions/checkout checks out the merge
    commit with a newer main, whose commits and cards are not the PR's (HOM-645)."""
    head = None
    if os.environ.get("GITHUB_EVENT_PATH"):
        try:
            with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
                head = (json.load(f).get("pull_request") or {}).get("head", {}).get("sha")
        except (OSError, ValueError, AttributeError):
            head = None
    if head and subprocess.run(["git", "-C", ROOT, "rev-parse", "--verify", "-q",
                                head + "^{commit}"], capture_output=True).returncode == 0:
        return head
    return "HEAD"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    c = sub.add_parser("commit")
    c.add_argument("msg_file")
    cs = sub.add_parser("commits")
    cs.add_argument("--range")
    p = sub.add_parser("pr")
    p.add_argument("--pr", type=int)
    p.add_argument("--body-file")
    p.add_argument("--title", default="")
    p.add_argument("--base")
    p.add_argument("--head")
    p.add_argument("--issue-file")
    a = ap.parse_args(argv)
    renovate = os.environ.get("PR_AUTHOR") == "renovate[bot]"
    try:
        r = rules()
        if a.cmd == "commit":
            subject, body = clean_message(read(a.msg_file))
            out = commit_findings(subject, body, None, r)
            what = "commit message"
        elif a.cmd == "pr":
            issue = read(a.issue_file) if a.issue_file else None
            if a.pr:
                title, body, files, commits, author = gh_pr(a.pr)
                renovate = renovate or author in ("renovate", "app/renovate", "renovate[bot]")
            elif a.body_file:
                base = a.base or default_base()
                title, body = a.title, read(a.body_file)
                head = a.head or default_head()
                files = git_files(base, head)
                commits = list(git_commits("%s..%s" % (base, head)))
            else:
                ap.error("pr needs --pr N or --body-file")
            out = [] if renovate else pr_findings(title, body, files, issue, r) + \
                ["E: " + f for f in commits_findings(commits, r)]
            what = "PR"
        else:
            rng = getattr(a, "range", None) or "%s..%s" % (default_base(), default_head())
            commits = list(git_commits(rng))
            out = [] if renovate else commits_findings(commits, r)
            what = "%d commit(s) in %s" % (len(commits), rng)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        print("check_forma: %s" % e, file=sys.stderr)
        return 2
    for line in out:
        print(line)
    if out:
        print("FAIL %s: %d finding(s); rules in .ai/platform/engine/checks/kod/forma.json (HOM-645). "
              "Commits: reword without force push (OKF card agent-workflow); PR: .ai/platform/engine/pr-flow/kod/pr-utworz."
              % (what, len(out)), file=sys.stderr)
        return 1
    print("OK   %s: form rules met (HOM-645)." % what, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
