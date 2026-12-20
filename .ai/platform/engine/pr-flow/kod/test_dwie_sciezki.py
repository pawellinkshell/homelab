"""HOM-1810 A1, A2: every reader finds its scripts in the old folders and in the new unit folders.

Copies the repo once per layout (nothing moved, one lane of HOM-1797 moved, everything moved) and
loads the readers there: a path that points at the folder a script has left fails the test. Goes
away with the old paths (HOM-1821).
"""
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# merge-guard runs the checks with main-ro/scripts/agent here: scripts would find their modules there
os.environ.pop("PYTHONPATH", None)
HERE = Path(__file__).resolve().parent
ROOT = next((p for p in HERE.parents if (p / ".ai").is_dir()), HERE.parent.parent)
ENGINE = ".ai/platform/engine/"
AGENT = "scripts/agent/"
# lane of HOM-1797 -> {old path: new path}; scripts of one lane move in one PR
LANES = {
    "okf": {"scripts/okf": ENGINE + "okf/kod"},
    "checks": {"scripts/checks": ENGINE + "checks/kod"},
    "ledger": {AGENT + n: ENGINE + "ledger/kod/" + n for n in ("zdarzenie", "zdarzenia-hostow", "emisja.py")},
    "langfuse": {AGENT + n: ENGINE + "langfuse/kod/" + n for n in (
        "langfuse-cache-raport", "langfuse-czytnik", "langfuse-dashboard", "langfuse-dashboard.json",
        "langfuse-import", "langfuse-laptop", "langfuse-oceny", "langfuse-zrodla", "langfuse_codex.py")},
    "bramka": {AGENT + "ha-admin": ENGINE + "bramka/kod/ha-admin",
               AGENT + "sekret": ".ai/platform/services/vaultwarden/kod/sekret"},
    "claude-code": {AGENT + "zdalnie.py": ENGINE + "claude-code/kod/zdalnie.py",
                    AGENT + "stanowisko-check": ENGINE + "claude-code/kod/stanowisko-check",
                    AGENT + "node-update": ".ai/infra/compute/claude/kod/node-update"},
    "handoff": {**{AGENT + n: ENGINE + "handoff/kod/" + n for n in (
        "handoff", "handoff-par", "kontekst", "sesje-stan", "sprzataj")},
        **{AGENT + n: ENGINE + "tokens/kod/" + n for n in ("handoff-cost", "pojemnosc")}},
    "macierz": {AGENT + n: ENGINE + "pr-flow/kod/" + n for n in ("linear", "macierz", "owner-inbox", "affected-paths")},
    "pr-flow": {AGENT + n: ENGINE + "pr-flow/kod/" + n for n in (
        "automerge", "klasy.json", "etap2", "ewaluacja_pr.py", "kryteria-dowody", "podziel-pr", "pr-etykiety",
        "pr-review", "pr-utworz", "recenzja-b")},
    "merge-guard": {AGENT + "merge_guard": ENGINE + "merge-guard/kod/merge_guard"},
}
ALL = {o: n for lane in LANES.values() for o, n in lane.items()}
# Readers outside the moved folders; the moved scripts themselves come from ALL.
READERS = (
    ".ai/modules/glos/kod/przejecia.py", ".ai/modules/homeassistant/kod/dom.py",
    ".ai/modules/wiedza/kod/budowa/zbuduj.py", ENGINE + "higiena/kod/higiena", ENGINE + "higiena/kod/po_scaleniu.py",
    ENGINE + "triage/kod/triage", ENGINE + "pr-flow/kod/nadzorca", ENGINE + "pr-flow/kod/pr-powiadomienia",
    # class C (HOM-1809)
    *(ENGINE + "orca/kod/" + n for n in ("silnik.py", "przebieg", "promocja-uwag", "wyzwalacz")),
    *(".claude/hooks/" + n for n in ("limit-guard.py", "macierz-akcji.py", "pr-etykiety.py", "pr-watch.py")))

# Runs inside a layout: loads every script, prints {script: [missing paths or errors]}.
PROBE = r'''
import importlib.machinery, importlib.util, json, os, re, sys, tempfile
from pathlib import Path
tree, names = sys.argv[1], json.loads(sys.argv[2])
base, mods, out = list(sys.path), set(sys.modules), {}

def load(name):
    path = os.path.join(tree, name)
    loader = importlib.machinery.SourceFileLoader("probe_mod", path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("probe_mod", loader))
    sys.modules["probe_mod"] = mod
    loader.exec_module(mod)
    return mod

def extra(name, m):
    """Lookups made inside a function."""
    n = os.path.basename(name)
    if n == "kryteria-dowody":
        assert m.load_repo(tree)[0], "no klasy.json"
    elif n == "ewaluacja_pr.py":
        m._load(tree)
    elif n == "handoff-par":
        m.WT = tree
        yield m.handoff_path()
        limit, why = m.brake(os.path.dirname(m.handoff_path()), 4)
        sys.modules.pop("pojemnosc_par", None)
    elif n == "langfuse-laptop":
        m.DIR = Path(tree)
        yield from map(m.skrypt, ("langfuse-laptop", "langfuse-import", "langfuse_codex.py"))
    elif n == "macierz":
        with tempfile.TemporaryDirectory() as d:
            m.load_ref("origin/main", d)
    elif n == "recenzja-b":
        assert m.secrets_module(lambda p: Path(tree, p).read_text() if Path(tree, p).exists() else None)
    elif n == "stanowisko-check":
        assert m.REPO == Path(tree), m.REPO
    elif n == "claims.py":
        m._check_okf()
    elif n == "jednostki.py":
        m.problems(tree)
    elif n == "macierz-akcji.py":
        yield m.zdarzenie(tree)
    elif n == "wyzwalacz":
        assert m.pr_review()
    elif n == "check_okf.py":
        m.index_generated()
    elif n == "check_forma.py":
        m.dowody(), m.klasa([])
    elif n == "matrix.py":
        assert m.load() and m._modules()

for name in names:
    sys.path[:] = base
    for k in set(sys.modules) - mods:
        if str(getattr(sys.modules[k], "__file__", None) or tree).startswith(tree):
            del sys.modules[k]
    bad = out[name] = []
    try:
        m = load(name)
        paths = [v for k, v in vars(m).items() if k.isupper() and isinstance(v, (str, Path))]
        src = open(os.path.join(tree, name)).read()
        fns = {f: getattr(m, f) for f in ("_kod", "_pr_flow") if hasattr(m, f)}
        for f, args in re.findall(r'(?<!def )\b(_kod|_pr_flow)\(((?:"[^"]+"(?:, )?)+)\)', src):
            paths.append(fns[f](*json.loads("[%s]" % args)))
        paths += extra(name, m) or ()
        for p in map(str, paths):
            p = os.path.normpath(p)
            rel = os.path.relpath(p, tree)
            if p.startswith(tree) and re.match(r"scripts/|.*/kod/", rel) and not os.path.exists(p):
                bad.append(rel)
        for k in ("ROOT", "REPO"):
            v = str(getattr(m, k, None) or tree)
            if v.startswith(tree) and os.path.normpath(v) != tree:  # ~/homelab is right for some
                bad.append("%s=%s" % (k, v))
    except Exception as e:
        bad.append("%s: %s" % (type(e).__name__, e))
print(json.dumps(out))
'''
ZDALNIE = '''import sys
def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    return lambda *a, **k: (print("ZDALNIE", __file__), sys.exit(0))
'''


def run(*cmd, cwd=None, **env):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **env})


def place(old, moved):
    """Path of an old name in a layout: the new one when its file or folder moved."""
    for o, n in moved.items():
        if old == o or old.startswith(o + "/"):
            return n + old[len(o):]
    return old


def now(old):
    """Where the file is in this checkout (a lane may have moved already)."""
    new = place(old, ALL)
    return new if (ROOT / new).exists() else old


def build(dst, moved):
    """The tracked files of this checkout at dst, with the old and new folders laid out per `moved`."""
    files = run("git", "-C", str(ROOT), "ls-files", "-z", "-c", "-o", "--exclude-standard").stdout.split("\0")
    back = {n: o for o, n in ALL.items()}
    for f in filter(None, files):
        src = ROOT / f
        stub = place(f, ALL) != f and (ROOT / place(f, ALL)).exists()
        if not src.is_file() or stub or "/test_" in f or (
                f.startswith(("docs/", ".ai/modules/homepage/kod/audyt/"))):
            continue
        out = dst / place(place(f, back), moved)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out)
    git = ("git", "-C", str(dst), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false")
    for c in (("init", "-q", "-b", "main"), ("add", "-A", "-f"), ("commit", "-qm", "x"),
              ("remote", "add", "origin", str(dst)), ("fetch", "-q", "origin")):
        r = run(*git, *c)
        if r.returncode:
            raise RuntimeError(r.stderr)
    return dst


def scripts(moved):
    """Python scripts of a layout that read others: the readers and every moved script."""
    out = [f for f in READERS]
    for old in ALL:
        src = ROOT / now(old)
        for f in (sorted(src.glob("*.py")) if src.is_dir() and src.name != "merge_guard" else [src]):
            rel = old + ("/" + f.name if src.is_dir() else "")
            if (f.is_file() and not f.name.startswith("test_")
                    and (f.suffix == ".py" or b"python3" in f.read_bytes()[:40])):
                out.append(place(rel, moved))
    return out


class TwoPaths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="dwie-sciezki-")
        cls.addClassCleanup(cls.tmp.cleanup)
        base = Path(cls.tmp.name).resolve()
        cls.layouts = {"old": {}, **LANES, "all": ALL}
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            jobs = {k: ex.submit(build, base / k, m) for k, m in cls.layouts.items()}
            cls.trees = {k: j.result() for k, j in jobs.items()}

    def test_every_reader_finds_both_places(self):
        def probe(k):
            return k, run(sys.executable, "-c", PROBE, str(self.trees[k]), json.dumps(scripts(self.layouts[k])),
                          cwd="/", HOME=self.tmp.name)
        with concurrent.futures.ThreadPoolExecutor(2) as ex:
            for k, r in ex.map(probe, self.trees):
                with self.subTest(layout=k):
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual({n: b for n, b in json.loads(r.stdout.splitlines()[-1]).items() if b}, {})

    def test_merge_guard_with_the_path_of_its_units(self):
        """PYTHONPATH exactly as in both unit files; the package finds the scripts it runs."""
        code = ("import os\nfrom merge_guard import _eval, executor, sources, __main__ as m\n"
                "for p in (executor.PR_REVIEW, executor.ETAP2, executor.AUTOMERGE, executor.LINEAR,\n"
                "          os.path.join(sources.ROOT, sources.CLASS_RULES)):\n    assert os.path.exists(p), p\n"
                "_eval._module()\nassert m.fingerprint()\nprint(sources.HERE)")
        value, ui = (re.search(r"^Environment=PYTHONPATH=(.+)$", (ROOT / ENGINE / "merge-guard/kod" / u).read_text(),
                               re.M).group(1) for u in ("merge-guard.service", "merge-guard-ui.service"))
        self.assertEqual(value, ui)
        for k, tree in self.trees.items():
            with self.subTest(layout=k):
                r = run(sys.executable, "-c", code, cwd=str(tree), PYTHONPATH=value.replace(
                    "/home/claude/homelab/.claude/worktrees/main-ro", str(tree)))
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(Path(r.stdout.strip()), tree / place(AGENT + "merge_guard", self.layouts[k]))

    def test_zdalnie_in_both_places_and_its_absence_is_visible(self):
        """A2: in a repo a missing zdalnie.py stops the script with an error, never a silent pass."""
        def helps(tree, moved):
            with concurrent.futures.ThreadPoolExecutor(2) as ex:
                return zip(CALLERS, ex.map(lambda old: run(
                    sys.executable, str(tree / place(old, moved)), "--help", cwd="/"), CALLERS))

        for k in ("old", "claude-code", "all"):
            tree, moved = self.trees[k], self.layouts[k]
            z = tree / place(AGENT + "zdalnie.py", moved)
            saved = z.read_text()
            try:
                z.write_text(ZDALNIE)
                for old, r in helps(tree, moved):
                    with self.subTest(layout=k, script=old):
                        self.assertEqual(r.stdout.strip(), "ZDALNIE %s" % z, r.stderr)
                z.unlink()
                for old, r in helps(tree, moved):
                    with self.subTest(layout=k, script=old, zdalnie="missing"):
                        self.assertNotEqual(r.returncode, 0)
                        self.assertIn("No module named 'zdalnie'", r.stderr)
            finally:
                z.write_text(saved)

    def test_installed_copy_without_the_repo_still_runs(self):
        """smoke.py is installed as /usr/local/lib/homelab-smoke/smoke.py: no repo, no zdalnie."""
        with tempfile.TemporaryDirectory() as d:
            for f in (ROOT / ".ai/platform/services/smoke/kod").glob("*.[pj]*"):
                shutil.copy(f, d)
            r = run(sys.executable, "-I", os.path.join(d, "smoke.py"), "--help", cwd="/")
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_secret_check_of_the_linear_hook(self):
        """HOM-1809 A2: the hook denies a secret in `linear comment` wherever linear and checks are."""
        value = "lin_api_" + "a1B2" * 10
        for k, tree in self.trees.items():
            for old in (AGENT + "linear", ".ai/platform/engine/pr-flow/kod/linear"):
                data = {"tool_name": "Bash", "tool_input": {"command": "%s comment HOM-1 '%s'" % (old, value)}}
                with self.subTest(layout=k, linear=old):
                    r = subprocess.run([sys.executable, str(tree / ".claude/hooks/sekrety-wychodzace.py")],
                                       input=json.dumps(data), capture_output=True, text=True, timeout=60)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertIn('"deny"', r.stdout)

    def test_session_start_hook_and_commit_msg(self):
        """HOM-1809 A2: settings.json starts stanowisko-check, commit-msg starts check_forma, in both places."""
        settings = json.loads((ROOT / ".claude/settings.json").read_text())
        cmd, = [h["command"] for g in settings["hooks"]["SessionStart"] for h in g["hooks"]
                if "stanowisko-check" in h["command"]]
        for k, tree in self.trees.items():
            moved = self.layouts[k]
            check, saved = tree / place(AGENT + "stanowisko-check", moved), None
            with self.subTest(layout=k, hook="SessionStart"):
                try:
                    saved = check.read_text()
                    check.write_text("import sys\nprint('RUN', *sys.argv[1:])\n")
                    r = run("sh", "-c", cmd, cwd="/", CLAUDE_PROJECT_DIR=str(tree))
                    self.assertEqual(r.stdout, "RUN --quiet\n", r.stderr)
                finally:
                    check.write_text(saved)
            hook = str(tree / place("scripts/checks/hooks/commit-msg", moved))
            for text, ok in (("feat: both places (HOM-1809)\n", True), ("bez typu\n", False)):
                with self.subTest(layout=k, hook="commit-msg", text=text), tempfile.NamedTemporaryFile("w") as f:
                    f.write(text)
                    f.flush()
                    r = run("sh", hook, f.name, cwd=str(tree))
                    self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
                    self.assertNotIn("No such file", r.stderr)

    def test_ip_map_skips_the_checks_folder(self):
        for k in ("old", "checks"):
            with self.subTest(layout=k):
                tree = self.trees[k]
                own = tree / place("scripts/checks/check_ip_map.py", self.layouts[k])
                example = own.parent / "przyklad.txt"  # an address outside the map, as in a test of this folder
                example.write_text("192.168.51." + "77\n")
                try:
                    run("git", "add", "-A", cwd=str(tree))
                    r = run(sys.executable, str(own), cwd=str(tree))
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                finally:
                    example.unlink()
                    run("git", "add", "-A", cwd=str(tree))

    def test_ct103_jobs(self):
        job_file = ROOT / ".ai/infra/compute/claude/kod/ct103-zadanie"
        jobs = run("bash", str(job_file), "lista").stdout.split()
        self.assertIn("langfuse", jobs)
        for k in ("old", "all"):
            moved = self.layouts[k]
            with tempfile.TemporaryDirectory() as d:
                want = set()
                for old in ALL:
                    if (ROOT / now(old)).is_file():
                        p = Path(d, "wt", place(old, moved))
                        p.parent.mkdir(parents=True, exist_ok=True)
                        p.write_text('#!/bin/sh\necho "RUN $0"\n')
                        p.chmod(0o755)
                        want.add(place(old, moved))
                run("git", "init", "-q", os.path.join(d, "wt"))
                for job in jobs:
                    if job == "glos-przejecia":
                        continue
                    with self.subTest(layout=k, job=job):
                        r = run("bash", str(job_file), job, cwd=d, HOME=d, CT103_WORKTREE=os.path.join(d, "wt"))
                        wt = os.path.join(d, "wt")
                        ran = {os.path.relpath(os.path.join(wt, line[4:]), wt)
                               for line in r.stdout.splitlines() if line.startswith("RUN ")}
                        self.assertTrue(ran, r.stderr)
                        self.assertLessEqual(ran, want)
                        self.assertNotIn("scripts/agent/", r.stderr)

    def test_wiedza_budowa(self):
        for k in ("old", "all"):
            with self.subTest(layout=k), tempfile.TemporaryDirectory() as d:
                Path(d, "ssh").write_text("#!/bin/sh\ncat >/dev/null\n")
                Path(d, "ssh").chmod(0o755)
                r = run("bash", str(ROOT / ".ai/infra/compute/claude/kod/wiedza-budowa"), "--force", HOME=d,
                        WIEDZA_REPO=str(self.trees[k]), WIEDZA_STAN=d, PATH=d + ":" + os.environ["PATH"])
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("wiedza-budowa:", r.stdout)

    def test_workflows(self):
        """Every `git show new || git show old` of the Orca workflows, and the class step."""
        text = {n: (ROOT / ".ai/orca/workflows" / n).read_text() for n in
                ("homelab-pr.yaml", "pr-review.yaml", "pr-review-b.yaml")}
        shows = [s for t in text.values() for s in re.findall(r"\{ git show .*?; \}", t)]
        self.assertTrue(any("matrix.py" in s for s in shows) and any("recenzja-b" in s for s in shows))
        for name in ("run_checks.py", "recenzja-b", "matrix.py", "kontekst", "automerge"):
            for t in text.values():  # prose and the owner-only globs (HOM-1809) aside
                for line in t.splitlines():
                    if re.search(r"[=:/\"]scripts/(agent|checks)/%s" % re.escape(name), line) and "glob:" not in line:
                        self.assertRegex(line, r"\.ai/platform/engine/[a-z-]+/kod/" + re.escape(name) + r"|^\s*#")
        step = re.search(r"- id: c-classes.*?command: \|\n(.*?)\n  - id:", text["homelab-pr.yaml"], re.S).group(1)
        for k in ("old", "all"):
            tree = str(self.trees[k])
            for s in shows:
                with self.subTest(layout=k, show=s):
                    self.assertTrue(run("bash", "-c", s, cwd=tree, ORCA_BASE="main").stdout)
            with self.subTest(layout=k, step="c-classes"):
                r = run("bash", "-c", re.sub(r"^ {6}", "", step, flags=re.M), cwd=tree, ORCA_BASE="main")
                self.assertNotIn("Traceback", r.stderr)
                self.assertIn("trusted scripts: main", r.stdout)

    def test_pr_snapshot_takes_every_script_from_main(self):
        """homelab-pr pr-open and its dry run: a branch that changes a script never runs its own copy."""
        text = (ROOT / ".ai/orca/workflows/homelab-pr.yaml").read_text()
        steps = re.findall(r"^ +(t=scripts && .*?\$t\) \| tar -x -C \"\$snap\") &&$", text, re.M | re.S)
        self.assertEqual(len(steps), 2)
        for k in ("old", "all"):
            tree, moved = self.trees[k], self.layouts[k]
            names = [place(o, moved) for o in ALL if (ROOT / now(o)).is_file() and ALL[o].startswith(ENGINE)]
            names += [place("scripts/checks/" + n, moved) for n in ("check_okf.py", "check_forma.py")]
            main = {n: (tree / n).read_bytes() for n in names}
            git = ("git", "-C", str(tree), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false")
            try:
                for n in names:
                    (tree / n).write_text("BRANCH\n")
                self.assertEqual(run(*git, "commit", "-qam", "branch").returncode, 0)
                for step in steps:
                    with self.subTest(layout=k), tempfile.TemporaryDirectory() as snap:
                        r = run("bash", "-c", "set -eo pipefail\n" + step, cwd=str(tree), snap=snap, main="HEAD~1")
                        self.assertEqual(r.returncode, 0, r.stderr)
                        self.assertEqual([n for n in names if Path(snap, n).read_bytes() != main[n]], [])
            finally:
                run(*git, "reset", "-q", "--hard", "HEAD~1")


CALLERS = [o for o in (
    *(AGENT + n for n in ("automerge", "ha-admin", "handoff", "handoff-par", "langfuse-cache-raport", "langfuse-dashboard",
                          "langfuse-import", "langfuse-oceny", "langfuse-zrodla", "pr-review", "sekret",
                          "zdarzenia-hostow")),
    ".ai/modules/firefly/kod/finanse/kategorie.py", ".ai/modules/firefly/kod/finanse/paragony.py",
    ".ai/modules/glos/kod/przejecia.py", ".ai/modules/homeassistant/kod/inwentarz.py",
    ".ai/modules/homepage/kod/audyt-budowa/vzdump.py", ".ai/modules/immich/kod/duplikaty.py",
    ENGINE + "higiena/kod/higiena", ENGINE + "higiena/kod/po_scaleniu.py", ENGINE + "triage/kod/zbierz",
    *(".ai/platform/services/smoke/kod/" + n for n in ("e2e.py", "renowacja.py", "smoke.py", "wdroz.py")),
    ENGINE + "orca/kod/przebiegi", ENGINE + "orca/kod/rejestr.py", ENGINE + "pr-flow/kod/nadzorca",
    ENGINE + "pr-flow/kod/pr-powiadomienia", ENGINE + "tokens/kod/task-cost",
    ".ai/platform/services/vaultwarden/kod/sejf-dostep")]

if __name__ == "__main__":
    unittest.main()
