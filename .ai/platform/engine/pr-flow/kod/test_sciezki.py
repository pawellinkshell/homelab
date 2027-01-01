"""HOM-1810, HOM-1821: every reader finds its scripts in the unit folders, and nothing names the old ones.

Copies the repo once, without tests and docs/, and loads the readers there: a path that points at a
missing script fails the test.
"""
import concurrent.futures
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# merge-guard runs the checks with its package folder here: scripts would find their modules there
os.environ.pop("PYTHONPATH", None)
ROOT = Path(__file__).resolve().parents[5]
ENGINE = ".ai/platform/engine/"
# The scripts of HOM-1797 by unit; "" = every .py file of the folder.
UNITS = {
    ENGINE + "okf/kod/": ("",),
    ENGINE + "checks/kod/": ("",),
    ENGINE + "ledger/kod/": ("zdarzenie", "zdarzenia-hostow", "emisja.py"),
    ENGINE + "langfuse/kod/": (
        "langfuse-cache-raport", "langfuse-czytnik", "langfuse-dashboard", "langfuse-import", "langfuse-laptop",
        "langfuse-oceny", "langfuse-zrodla", "langfuse_codex.py"),
    ENGINE + "bramka/kod/": ("ha-admin",),
    ".ai/platform/services/vaultwarden/kod/": ("sekret", "tokeny-claude"),
    ENGINE + "claude-code/kod/": ("zdalnie.py", "stanowisko-check"),
    ".ai/infra/compute/claude/kod/": ("node-update",),
    ENGINE + "handoff/kod/": ("handoff", "handoff-par", "kontekst", "sesje-stan", "sprzataj"),
    ENGINE + "linear/kod/": ("porzadek", "archiwum.py"),
    ENGINE + "tokens/kod/": ("handoff-cost", "pojemnosc"),
    ENGINE + "pr-flow/kod/": (
        "linear", "linear-token", "macierz", "owner-inbox", "affected-paths", "automerge", "etap2", "ewaluacja_pr.py",
        "kryteria-dowody", "podziel-pr", "pr-etykiety", "pr-review", "pr-utworz", "recenzja-b"),
}
SCRIPTS = [d + n for d, names in UNITS.items() for n in names if n]
# Jobs of several steps.
CYCLES = (ENGINE + "higiena/kod/cykl", ENGINE + "langfuse/kod/cykl")
# Readers outside UNITS.
READERS = (
    ".ai/modules/glos/kod/przejecia.py", ".ai/modules/homeassistant/kod/dom.py",
    ENGINE + "okf/kod/zbuduj.py", ENGINE + "higiena/kod/higiena", ENGINE + "higiena/kod/po_scaleniu.py",
    ENGINE + "triage/kod/triage", ENGINE + "pr-flow/kod/nadzorca", ENGINE + "pr-flow/kod/pr-powiadomienia",
    *(ENGINE + "orca/kod/" + n for n in ("silnik.py", "przebieg", "promocja-uwag", "wyzwalacz")),
    *(".claude/hooks/" + n for n in ("limit-guard.py", "macierz-akcji.py", "pr-etykiety.py", "pr-watch.py")))

# Files that name an old path on purpose (A1); globs, '*' crosses '/'.
OLD_PATHS = {
    "*.jsonl": "recorded data",
    "*/jev/kod/data/*": "recorded data",
    "*aag_bench*": "a frozen benchmark",
    "*/audyt-tokenow-*.md": "a dated report",
    "*/tokens/kod/audyt-aag-*.md": "a dated report",
    "knowledge/*": "dated analyses",
    "*/model-routing/evals/handoff-docs/checks/*": "recorded runs name the old path",
    ".claude/evals/laboratorium/*": "recorded runs",
    ".ai/verifiability-matrix.json": "globs stay: a planted file must not lose a check",
    "*/pr-flow/kod/macierz": "reads old commits",
    "*/tokens/kod/task-cost": "past PRs changed files there",
    "*/tokens/kod/test_task_cost.py": "its test",
    "*/ledger/kod/zdarzenie": "counts old commits",
    "*/ledger/kod/test_zdarzenie.py": "its test",
    ".ai/okf/factory-metrics.md": "lists FACTORY_PATHS",
    "*/pr-flow/kod/test_automerge.py": "the old paths are class C",
    "*/pr-flow/kod/test_recenzja_b.py": "the old paths are owner files",
    "*/checks/kod/test_matrix.py": "a planted file keeps its checks",
    "*/jev/kod/test_gate.py": "no allow for the old paths, deny cases stay",
    ".claude/hooks/test_sekrety_wychodzace.py": "a secret is stopped under any path",
    "*/orca/kod/test_silnik.py": "a case of the glob matcher",
    "*/pr-flow/kod/test_sciezki.py": "this list",
}
GIT = ("git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false")

# Runs inside the copy: loads every script, prints {script: [missing paths or errors]}.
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


def build(dst):
    """The tracked files of this checkout at dst, as one commit on main."""
    files = run("git", "-C", str(ROOT), "ls-files", "-z", "-c", "-o", "--exclude-standard").stdout.split("\0")
    for f in filter(None, files):
        src = ROOT / f
        if not src.is_file() or "/test_" in f or f.startswith(("docs/", ".ai/platform/services/audit/kod/www/")):
            continue
        out = dst / f
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out)
    for c in (("init", "-q", "-b", "main"), ("add", "-A", "-f"), ("commit", "-qm", "x"),
              ("remote", "add", "origin", str(dst)), ("fetch", "-q", "origin")):
        r = run(*GIT, "-C", str(dst), *c)
        if r.returncode:
            raise RuntimeError(r.stderr)
    return dst


def readers():
    """Python scripts that read others: READERS and every script of UNITS."""
    out = list(READERS)
    for d, names in UNITS.items():
        for f in (sorted((ROOT / d).glob("*.py")) if names == ("",) else [ROOT / d / n for n in names]):
            if not f.name.startswith("test_") and (f.suffix == ".py" or b"python3" in f.read_bytes()[:40]):
                out.append(d + f.name)
    return out


class Paths(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="sciezki-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.tree = build(Path(cls.tmp.name).resolve() / "repo")

    def test_every_reader_finds_its_scripts(self):
        r = run(sys.executable, "-c", PROBE, str(self.tree), json.dumps(readers()), cwd="/", HOME=self.tmp.name)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual({n: b for n, b in json.loads(r.stdout.splitlines()[-1]).items() if b}, {})

    def test_old_paths_only_where_listed(self):
        """HOM-1821 A1: scripts/{agent,okf,checks} are named only in history and deliberate exceptions."""
        out = run("git", "-C", str(ROOT), "grep", "-lE", "scripts/(agent|okf|checks)").stdout.split()
        self.assertTrue(out)
        self.assertEqual([p for p in out if not any(fnmatch.fnmatchcase(p, g) for g in OLD_PATHS)], [])
        self.assertEqual([g for g in OLD_PATHS if not fnmatch.filter(out, g)], [], "nothing left here: drop the row")

    def test_merge_guard_with_the_path_of_its_units(self):
        """PYTHONPATH exactly as in both unit files; the package finds the scripts it runs."""
        code = ("import os\nfrom merge_guard import _eval, executor, sources, __main__ as m\n"
                "for p in (executor.PR_REVIEW, executor.ETAP2, executor.AUTOMERGE, executor.LINEAR,\n"
                "          os.path.join(sources.ROOT, sources.CLASS_RULES)):\n    assert os.path.exists(p), p\n"
                "_eval._module()\nassert m.fingerprint()\nprint(sources.HERE)")
        value, ui = (re.search(r"^Environment=PYTHONPATH=(.+)$", (ROOT / ENGINE / "merge-guard/kod" / u).read_text(),
                               re.M).group(1) for u in ("merge-guard.service", "merge-guard-ui.service"))
        self.assertEqual(value, ui)
        r = run(sys.executable, "-c", code, cwd=str(self.tree), PYTHONPATH=value.replace(
            "/home/claude/homelab/.claude/worktrees/main-ro", str(self.tree)))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(Path(r.stdout.strip()), self.tree / ENGINE / "merge-guard/kod/merge_guard")

    def test_zdalnie_is_used_and_its_absence_is_visible(self):
        """HOM-1810 A2: in a repo a missing zdalnie.py stops the script with an error, never a silent pass."""
        def helps():
            with concurrent.futures.ThreadPoolExecutor(2) as ex:
                return zip(CALLERS, ex.map(lambda n: run(sys.executable, str(self.tree / n), "--help", cwd="/"), CALLERS))

        z = self.tree / ENGINE / "claude-code/kod/zdalnie.py"
        saved = z.read_text()
        try:
            z.write_text(ZDALNIE)
            for name, r in helps():
                with self.subTest(script=name):
                    self.assertEqual(r.stdout.strip(), "ZDALNIE %s" % z, r.stderr)
            z.unlink()
            for name, r in helps():
                with self.subTest(script=name, zdalnie="missing"):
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
        """HOM-1809 A2: the hook denies a secret in `linear comment`, whatever folder linear is in."""
        value = "lin_api_" + "a1B2" * 10
        for linear in (ENGINE + "pr-flow/kod/linear", "other/folder/linear"):
            data = {"tool_name": "Bash", "tool_input": {"command": "%s comment HOM-1 '%s'" % (linear, value)}}
            with self.subTest(linear=linear):
                r = subprocess.run([sys.executable, str(self.tree / ".claude/hooks/sekrety-wychodzace.py")],
                                   input=json.dumps(data), capture_output=True, text=True, timeout=60)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn('"deny"', r.stdout)

    def test_session_start_hook_and_commit_msg(self):
        """HOM-1809 A2: settings.json starts stanowisko-check, commit-msg starts check_forma."""
        settings = json.loads((ROOT / ".claude/settings.json").read_text())
        cmd, = [h["command"] for g in settings["hooks"]["SessionStart"] for h in g["hooks"]
                if "stanowisko-check" in h["command"]]
        check = self.tree / ENGINE / "claude-code/kod/stanowisko-check"
        saved = check.read_text()
        try:
            check.write_text("import sys\nprint('RUN', *sys.argv[1:])\n")
            r = run("sh", "-c", cmd, cwd="/", CLAUDE_PROJECT_DIR=str(self.tree))
            self.assertEqual(r.stdout, "RUN --quiet\n", r.stderr)
        finally:
            check.write_text(saved)
        hook = str(self.tree / ENGINE / "checks/kod/hooks/commit-msg")
        for text, ok in (("feat: one place (HOM-1821)\n", True), ("bez typu\n", False)):
            with self.subTest(text=text), tempfile.NamedTemporaryFile("w") as f:
                f.write(text)
                f.flush()
                r = run("sh", hook, f.name, cwd=str(self.tree))
                self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
                self.assertNotIn("No such file", r.stderr)

    def test_ip_map_skips_the_checks_folder(self):
        own = self.tree / ENGINE / "checks/kod/check_ip_map.py"
        example = own.parent / "przyklad.txt"  # an address outside the map, as in a test of this folder
        example.write_text("192.168.51." + "77\n")
        try:
            run("git", "add", "-A", cwd=str(self.tree))
            r = run(sys.executable, str(own), cwd=str(self.tree))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        finally:
            example.unlink()
            run("git", "add", "-A", cwd=str(self.tree))

    def test_ct103_jobs(self):
        """The command of every job of a platform unit starts only scripts that exist (SCRIPTS). A module tests its own."""
        job_file, catalog = ROOT / ".ai/infra/compute/claude/kod/ct103-zadanie", ".ai/domains/_spiecie/claude/katalog.json"
        jobs = [j for j in json.loads((ROOT / catalog).read_text())["jobs"] if not j["unit"].startswith("modules/")]
        self.assertIn("higiena", [j["offer"] for j in jobs])
        with tempfile.TemporaryDirectory() as d:
            wt = os.path.join(d, "wt")
            for name in SCRIPTS:
                p = Path(wt, name)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text('#!/bin/sh\necho "RUN $0"\n')
                p.chmod(0o755)
            for name in (catalog, *CYCLES):
                Path(wt, name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, Path(wt, name))
            run("git", "init", "-q", wt)
            for job in (j["offer"] for j in jobs):
                with self.subTest(job=job):
                    r = run("bash", str(job_file), job, cwd=d, HOME=d, CT103_WORKTREE=wt)
                    ran = {os.path.relpath(os.path.join(wt, line[4:]), wt)
                           for line in r.stdout.splitlines() if line.startswith("RUN ")}
                    self.assertTrue(ran, r.stderr)
                    self.assertLessEqual(ran, set(SCRIPTS))

    def test_cycles_run_every_step_and_return_the_worst_code(self):
        """HOM-2169: a failed step does not stop the next one."""
        for cycle in CYCLES:
            with self.subTest(cycle=cycle), tempfile.TemporaryDirectory() as d:
                steps = re.findall(r"^step (python3 )?(\S+)", (ROOT / cycle).read_text(), re.M)
                self.assertGreater(len(steps), 2)
                for n, (python, name) in enumerate(steps):
                    self.assertTrue((ROOT / name).is_file(), name)
                    p = Path(d, name)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    code = {0: 1, 1: 3}.get(n, 0)
                    p.write_text(f"print('RUN')\nraise SystemExit({code})\n" if python else f"#!/bin/sh\necho RUN\nexit {code}\n")
                    p.chmod(0o755)
                r = run("bash", str(ROOT / cycle), cwd=d)
                self.assertEqual((r.stdout.count("RUN"), r.returncode), (len(steps), 3), r.stderr)

    def test_workflows(self):
        """Every `git show` of a script in the Orca workflows, and the class step."""
        text = {n: (ROOT / ".ai/orca/workflows" / n).read_text() for n in
                ("homelab-pr.yaml", "pr-review.yaml", "pr-review-b.yaml")}
        shows = [s for t in text.values() for s in re.findall(r'git show "origin/[^"]+/kod/[^"]+"', t)]
        self.assertTrue(any("matrix.py" in s for s in shows) and any("recenzja-b" in s for s in shows))
        for s in shows:
            with self.subTest(show=s):
                self.assertTrue(run("bash", "-c", s, cwd=str(self.tree), ORCA_BASE="main").stdout)
        step = re.search(r"- id: c-classes.*?command: \|\n(.*?)\n  - id:", text["homelab-pr.yaml"], re.S).group(1)
        r = run("bash", "-c", re.sub(r"^ {6}", "", step, flags=re.M), cwd=str(self.tree), ORCA_BASE="main")
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("trusted scripts: main", r.stdout)

    def test_pr_snapshot_takes_every_script_from_main(self):
        """homelab-pr pr-open and its dry run: a branch that changes a script never runs its own copy,
        and a branch that adds scripts/ again does not bring it into the snapshot."""
        text = (ROOT / ".ai/orca/workflows/homelab-pr.yaml").read_text()
        steps = re.findall(r"^ +(t=scripts && .*?\$t\) \| tar -x -C \"\$snap\") &&$", text, re.M | re.S)
        self.assertEqual(len(steps), 2)
        names = [n for n in SCRIPTS if n.startswith(ENGINE)]
        names += [ENGINE + "checks/kod/" + n for n in ("check_okf.py", "check_forma.py")]
        main = {n: (self.tree / n).read_bytes() for n in names}
        planted = self.tree / "scripts/agent/automerge"
        try:
            planted.parent.mkdir(parents=True, exist_ok=True)
            for p in [planted, *(self.tree / n for n in names)]:
                p.write_text("BRANCH\n")
            run(*GIT, "add", "-A", cwd=str(self.tree))
            self.assertEqual(run(*GIT, "commit", "-qm", "branch", cwd=str(self.tree)).returncode, 0)
            for step in steps:
                with self.subTest(), tempfile.TemporaryDirectory() as snap:
                    r = run("bash", "-c", "set -eo pipefail\n" + step, cwd=str(self.tree), snap=snap, main="HEAD~1")
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertEqual([n for n in names if Path(snap, n).read_bytes() != main[n]], [])
                    self.assertFalse(Path(snap, "scripts/agent").exists())
        finally:
            run(*GIT, "reset", "-q", "--hard", "HEAD~1", cwd=str(self.tree))


CALLERS = [
    *(ENGINE + n for n in (
        "pr-flow/kod/automerge", "bramka/kod/ha-admin", "handoff/kod/handoff", "handoff/kod/handoff-par",
        "langfuse/kod/langfuse-cache-raport", "langfuse/kod/langfuse-dashboard", "langfuse/kod/langfuse-import",
        "langfuse/kod/langfuse-oceny", "langfuse/kod/langfuse-zrodla", "pr-flow/kod/pr-review",
        "ledger/kod/zdarzenia-hostow")),
    ".ai/platform/services/vaultwarden/kod/sekret",
    ".ai/modules/firefly/kod/finanse/kategorie.py", ".ai/modules/firefly/kod/finanse/paragony.py",
    ".ai/modules/glos/kod/przejecia.py", ".ai/modules/homeassistant/kod/inwentarz.py",
    ".ai/platform/services/audit/kod/vzdump.py", ".ai/modules/immich/kod/duplikaty.py",
    ENGINE + "higiena/kod/higiena", ENGINE + "higiena/kod/po_scaleniu.py", ENGINE + "triage/kod/zbierz",
    *(".ai/platform/services/smoke/kod/" + n for n in ("e2e.py", "renowacja.py", "smoke.py", "wdroz.py")),
    ENGINE + "orca/kod/przebiegi", ENGINE + "orca/kod/rejestr.py", ENGINE + "pr-flow/kod/nadzorca",
    ENGINE + "pr-flow/kod/pr-powiadomienia", ENGINE + "tokens/kod/task-cost",
    ".ai/platform/services/vaultwarden/kod/sejf-dostep"]


if __name__ == "__main__":
    unittest.main()
