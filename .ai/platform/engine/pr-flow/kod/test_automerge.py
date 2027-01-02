#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/automerge with a fake `gh` and a temporary Orca run registry (HOM-86, HOM-132)."""
import fnmatch
import importlib.machinery
import importlib.util
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = Path(__file__).resolve().parent
REPO = next((p for p in HERE.parents if (p / ".ai").is_dir()), HERE.parent.parent)
AUTOMERGE = HERE / "automerge"
_loader = importlib.machinery.SourceFileLoader("automerge", str(AUTOMERGE))
_spec = importlib.util.spec_from_loader("automerge", _loader)
am = importlib.util.module_from_spec(_spec)
_loader.exec_module(am)

SHA = "a" * 40
OLD = "b" * 40
BASE = "c" * 40
KOD_ROOTS = (".ai/modules", ".ai/platform/engine", ".ai/platform/services", ".ai/infra/updates", ".ai/infra/compute")


def kod_units():
    """Names of this repo's kod/ units that have a class at their old deploy/<x>/ path (HOM-1783)."""
    names = sorted({p.parent.name for root in KOD_ROOTS for p in REPO.glob(root + "/*/kod")
                    if am.classify("deploy/%s/x" % p.parent.name)})
    assert len(names) > 20, names
    return names


def mod(name, status="modified", **kw):
    return {"filename": name, "status": status, **kw}


# Fake gh: answers from $FAKE_DIR/*.json, records merge calls.
FAKE_GH = r"""#!/usr/bin/env python3
import os, sys
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
if a[:2] == ["pr", "view"] and a[-1] == "labels" and os.path.exists(d + "/labels.json"):
    print(open(d + "/labels.json").read())  # HOM-1679: the labels of the last read
elif a[:2] == ["pr", "view"]: print(open(d + "/pr.json").read())
elif a[0] == "api" and "/contents/" in a[-1]:
    path, ref = a[-1].split("/contents/", 1)[1].split("?ref=")
    f = os.path.join(d, "contents", ref, path)
    if os.environ.get("FAKE_LIST_ERROR") == path or os.environ.get("FAKE_FILE_ERROR") == path:
        sys.exit(os.environ.get("FAKE_ERROR_TEXT", "gh: Server Error (HTTP 502)"))
    if not os.path.exists(f): sys.exit("gh: Not Found (HTTP 404)")
    if os.path.isdir(f):
        import json
        print(json.dumps([{"name": n, "type": "dir" if os.path.isdir(os.path.join(f, n)) else "file"}
                          for n in sorted(os.listdir(f))]))
    else: sys.stdout.write(open(f).read())
elif a[0] == "api" and "/compare/" in a[1]: print(open(d + "/compare.json").read())
elif a[0] == "api" and "/statuses" in a[-1]:  # HOM-1083: both reviews success unless a fixture
    f = d + "/statuses.json"
    if not os.path.exists(f):
        import json
        print(json.dumps([{"context": c, "state": "success", "created_at": "2026-11-08T10:00:00Z"}
                          for c in ("Orca review", "Orca review B")]))
    else: print(open(f).read())
elif a[0] == "api" and "/comments" in a[-1]:
    f = d + "/comments.json"
    print(open(f).read() if os.path.exists(f) else "[]")
elif a[0] == "api": print(open(d + "/files.json").read())
elif a[:2] == ["run", "list"]: print(open(d + "/ci.json").read())
elif a[:2] == ["run", "view"]:
    import json
    r = [x for x in json.load(open(d + "/ci.json")) if str(x["databaseId"]) == a[2]][0]
    print(json.dumps({"jobs": r.get("jobs", [{"name": "j", "steps": [{"name": "s", "conclusion": r["conclusion"]}]}])}))
elif a[:2] == ["pr", "merge"]:
    open(d + "/merged", "w").write(" ".join(a))
    sys.exit(int(os.environ.get("FAKE_MERGE_RC", "0")))
else: sys.exit(9)
"""
def review_run(sha=SHA, pr=87, status="done", verdict="done", created="2026-11-08T10:00:00Z",
               workflow="pr-review", rid="r1", launcher=None):
    # HOM-1277: a review B run counts only with the launcher line merge-guard's executor writes
    line = "Launcher: merge-guard\n" if (workflow == "pr-review-b" if launcher is None else launcher) else ""
    return {"id": rid + "0" * 30, "workflow": workflow, "status": status, "createdAt": created,
            "task": "PR: #%d\nHead: %s\nBase: origin/main\n%s\n## PR title\nx" % (pr, sha, line),
            "steps": [{"id": "review", "status": "done"},
                      {"id": "verdict", "status": verdict, "outputs": {"exitCode": 0, "output": report(workflow)}}]}


def report(workflow="pr-review", fail=None):
    """HOM-805: the report a verdict step prints, every row werdykt demands PASS (`fail` row FAIL)."""
    rows = {"pr-review-b": "K1 K2 K3 B1 B2 B3 B4 B5"}.get(workflow, "A1 R1 R2 R3 R4 R5 R6 R7 R8 C1 C2 C3 C4")
    return ("PR: #87\nHead: %s\n\n| # | Result | Evidence |\n|---|---|---|\n" % SHA
            + "".join("| %s | %s | a:1 |\n" % (r, "FAIL" if r == fail else "PASS") for r in rows.split())
            + "\nVERDICT: pass\nExit yes\n")


def b_fail_run(sha=SHA, pr=87, rid="r2", review=None, **over):
    """A review B FAIL as the Orca registry records it (the shape of run fe842082, HOM-2024)."""
    if review is None:
        review = ("PR: #%d\nHead: %s\n\n| # | Result | Evidence |\n|---|---|---|\n| B1 | PASS | x |\n"
                  "| B3 | FAIL | wider write_paths |\n\n## Fixes required\n1. B3\n\nVERDICT: fail\n" % (pr, sha))
    run = review_run(sha=sha, pr=pr, workflow="pr-review-b", rid=rid, status="failed")
    run.update(end="failed", error=None, graphState={"taken": list(am.B_WALK)},
               steps=[{"id": i, "status": "done", "outputs": {"exitCode": 0, "output": ""}} for i in am.B_STEPS[:-1]]
               + [{"id": "verdict", "status": "failed", "outputs": {"exitCode": 1, "output": review}}])
    del run["steps"][1]["outputs"]["exitCode"]  # the agent step has none
    run.update(over)
    return run


def pr_review_launcher_line():
    """LAUNCHER_LINE of pr-review, read from its source (importing it needs a repo)."""
    return re.search(r'^LAUNCHER_LINE = "([^"]+)"', (HERE / "pr-review").read_text(), re.M).group(1)


def ledger(path):
    """Events written to the HOM-379 ledger during a test."""
    p = Path(path)
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


class UnitTest(unittest.TestCase):
    def test_class_a(self):
        # nothing live (HOM-584)
        for p in ("README.md", ".ai/platform/standards/handoff/README.md", ".ai/platform/standards/updates/kod/README.md",
                  ".ai/modules/iphone-kopia/kod/README.md",
                  ".ai/platform/engine/checks/kod/test_check_okf.py", ".ai/platform/engine/okf/kod/refs.py", "x/README.md",
                  ".ai/okf/agent-workflow.md", ".ai/okf/index.md", ".ai/okf-format.md",
                  ".ai/index.md", ".ai/domains/agent-factory/domena.yaml",
                  ".ai/platform/services/pbs/agent/card.md", ".ai/platform/services/pbs/agent/agent.yaml"):
            self.assertEqual(am.classify(p), "A", p)
            self.assertEqual(am.file_reasons([mod(p)]), [], p)
        self.assertEqual(am.file_reasons([mod(".ai/okf/a.md"), mod(".ai/platform/engine/okf/kod/x.py", "added")]), [])
        self.assertEqual(am.pr_class([mod(".ai/okf/a.md"), mod(".ai/platform/engine/okf/kod/x.py")]), "A")

    def test_only_the_decided_kod_readmes_are_class_a(self):
        # HOM-1807 (owner 2026-12-20): the updates and iphone-kopia READMEs only
        for p, want in ((".ai/platform/services/vaultwarden/kod/README.md", "C"),
                        (".ai/platform/standards/updates/kod/other.md", None),
                        (".ai/platform/standards/updates/kod/sub/README.md", None),
                        (".ai/modules/iphone-kopia/kod/run.sh", "C"),  # C since HOM-1980
                        (".ai/modules/other/kod/README.md", None),
                        # the site is gone (HOM-1874): its old paths have no class
                        ("docs/index.md", None), ("docs/a/x.png", None), ("mkdocs.yml", None)):
            self.assertEqual(am.classify(p), want, p)

    def test_class_b(self):
        # live with a deploy pipeline, smoke and rollback (HOM-581/583/584)
        for p in ("deploy/homepage/config/services.yaml", "deploy/homepage/hoststats/hoststats.py",
                  "deploy/homepage/manifest.json", "deploy/navidrome/README.md",
                  ".ai/modules/poczta/kod/Dockerfile", "deploy/immich/docker-compose.yml",
                  "deploy/navidrome/compose.override.yml", "deploy/firefly/.env.example",
                  "deploy/nightly-backup/wait-for-vzdump", "deploy/tokens/x", "deploy/smoke/x",
                  "deploy/glances/manifest.json", ".ai/platform/engine/jev/kod/measure.py",
                  ".ai/platform/engine/handoff/kod/handoff", ".ai/platform/engine/handoff/kod/test_handoff.py", ".ai/platform/engine/ledger/kod/zdarzenie",
                  ".ai/platform/engine/pr-flow/kod/README.md", ".ai/orca/workflows/homelab-pr.yaml",
                  ".ai/orca/automatyzacje.yaml", ".ai/orca/boty/homelab/SOUL.md",
                  ".ai/orca/boty/diagnosta/skills/x/SKILL.md",
                  ".ai/platform/services/audit/kod/www/index.html", ".ai/platform/services/audit/kod/build.py"):  # HOM-2007
            self.assertEqual(am.classify(p), "B", p)
            self.assertEqual(am.file_reasons([mod(p)]), [], p)
        files = [mod("deploy/homepage/config/services.yaml"), mod(".ai/okf/service-addresses.md"),
                 mod("deploy/paperless/docker-compose.yml", "added")]
        self.assertEqual(am.file_reasons(files), [])
        self.assertEqual(am.pr_class(files), "B")

    def test_class_c(self):
        # what the agent may do (HOM-584)
        for p in ("CLAUDE.md", ".claude/skills/model-routing/SKILL.md", ".claude/settings.json",
                  ".github/workflows/a.yml", ".github/CODEOWNERS",
                  "scripts/agent/automerge", "scripts/agent/handoff", "scripts/okf/x.py", "scripts/x.py", "scripts/README.md",  # HOM-1821
                  "scripts/checks/check_okf.py", "scripts/checks/run_checks.py", "scripts/checks/sub/test_x.py",
                  "scripts/checks/test_x.py", ".ai/okf/decisions/x.md", ".ai/okf/policies/x.md",
                  ".ai/orca/host-op/hostop.py", ".ai/verifiability-matrix.json",
                  # installed live as root by homelab-repo-sync, no pipeline or rollback (review 1/5)
                  ".ai/platform/engine/orca/kod/claude-managed-settings.json", ".ai/platform/engine/orca/kod/homelab-repo-sync",
                  ".ai/platform/engine/jev/kod/jev.py", ".ai/platform/engine/jev/kod/gate.py", ".claude/hooks/macierz-akcji.py",
                  "deploy/pve-op/policy.toml", "deploy/pve-op/README.md", ".ai/platform/engine/claude-gate/kod/x",
                  ".ai/platform/engine/claude-code/kod/managed-settings.json", ".ai/platform/engine/bramka/kod/manifest.json",
                  ".ai/platform/engine/zapora-agentow/kod/README.md", "renovate.json", ".gitmodules",
                  "docs/CLAUDE.md", "deploy/homepage/CLAUDE.md", "scripts/finanse/CLAUDE.local.md",
                  ".ai/modules/poczta/kod/.claude/settings.json", "docs/.claude/skills/x/SKILL.md",
                  ".ai/modules/paperless/CLAUDE.md",
                  "docs/../deploy/pve-op/x", "deploy/homepage/../pve-op/pve-op", "/etc/passwd",
                  "deploy//homepage/x", "./scripts/agent/automerge", "docs/./x.md", ".ai/okf/"):
            self.assertEqual(am.classify(p), "C", p)
            self.assertEqual(am.file_reasons([mod(p)]), ["class C (owner only): " + p])
        # one class C file sends a class A + B PR to the owner
        mixed = am.file_reasons([mod(".ai/okf/a.md"), mod("deploy/homepage/config/services.yaml"),
                                 mod("deploy/pve-op/pve-op")])
        self.assertEqual(mixed, ["class C (owner only): deploy/pve-op/pve-op"])

    def test_wiring_and_domain_code_are_class_b(self):
        # HOM-2146 A5: these files are deployed live; the wiring source and the cards stay class A
        for p in (".ai/domains/_spiecie/homepage/docker-compose.override.yml", ".ai/domains/_spiecie/immich/potrzeby.json",
                  ".ai/domains/papers-and-money/kod/docker-compose.yml", ".ai/domains/papers-and-money/kod/x/app.py"):
            self.assertEqual(am.classify(p), "B", p)
        for p in (".ai/domains/wiring.yaml", ".ai/domains/platform/wiring.yaml", ".ai/domains/platform/card.md"):
            self.assertEqual(am.classify(p), "A", p)
        for p in (".ai/domains/_spiecie/homepage/CLAUDE.md", ".ai/domains/x/kod/.claude/settings.json"):
            self.assertEqual(am.classify(p), "C", p)

    def test_docker_install_script_is_class_c(self):
        # HOM-2114: runs as root inside CT bramka, though the docker component is class B
        p = ".ai/infra/compute/docker/kod/instaluj-docker-apt.sh"
        self.assertEqual(am.classify(p), "C")
        self.assertEqual(am.file_reasons([mod(p)]), ["class C (owner only): " + p])

    def test_orca_engine_is_class_c(self):
        # HOM-745: silnik.py sets the permission flags every agent in CT 104 starts with
        p = ".ai/platform/engine/orca/kod/silnik.py"
        self.assertEqual(am.classify(p), "C")
        self.assertEqual(am.file_reasons([mod(p)]), ["class C (owner only): " + p])
        self.assertIn("/.ai/platform/engine/orca/kod/ @pawellinkshell", (REPO / ".github/CODEOWNERS").read_text().splitlines())

    def test_knowledge_roots_are_class_a(self):
        # HOM-869 (epic HOM-867): the four knowledge roots are cards, nothing live
        for p in (".ai/modules/firefly/card.md", ".ai/infra/compute/103.md", ".ai/platform/engine/card.md",
                  ".ai/domains/papers-and-money/card.md", ".ai/modules/x/deploy/DEPLOY.md",
                  ".ai/modules/x/agent/agent.yaml", ".ai/platform/policies.md"):
            self.assertEqual(am.classify(p), "A", p)
            self.assertEqual(am.file_reasons([mod(p)]), [], p)
        # policies and decisions stay with the owner; agent rule files stay C anywhere
        for p in (".ai/platform/policies/clean-agent.md", ".ai/platform/decisions/x.md",
                  ".ai/platform/policies/sub/x.md", ".ai/modules/x/CLAUDE.md", ".ai/domains/d/AGENTS.md"):
            self.assertEqual(am.classify(p), "C", p)
            self.assertEqual(am.file_reasons([mod(p)]), ["class C (owner only): " + p])
        owners = (REPO / ".github/CODEOWNERS").read_text().splitlines()
        for p in ("/.ai/platform/policies/", "/.ai/platform/decisions/"):
            self.assertIn(p + " @pawellinkshell", owners)

    def test_policies_and_decisions_are_class_c_in_every_root(self):
        # HOM-2154: _opis says it for the four roots; a folder sits at the root or at any level down to a unit
        owners = (REPO / ".github/CODEOWNERS").read_text().splitlines()
        for home in (".ai/infra", ".ai/infra/nodes", ".ai/infra/nodes/x",
                     ".ai/platform", ".ai/platform/engine", ".ai/platform/engine/x",
                     ".ai/domains", ".ai/domains/platform", ".ai/modules", ".ai/modules/x"):
            for kind in ("policies", "decisions"):
                for f in ("x.md", "index.md", "sub/x.md"):
                    p = "%s/%s/%s" % (home, kind, f)
                    self.assertEqual(am.classify(p), "C", p)
                    self.assertEqual(am.file_reasons([mod(p)]), ["class C (owner only): " + p])
                    self.assertTrue(any(l.endswith(" @pawellinkshell") and am.matches(l.split()[0], p)
                                        for l in owners if l.startswith("/")), p)
        # code keeps the class of its kod/, a card with such a name stays a card
        self.assertEqual(am.classify(".ai/modules/firefly/kod/policies/x"), "B")
        self.assertEqual(am.classify(".ai/domains/platform/policies.md"), "A")

    def test_a_file_named_policies_or_decisions_is_class_c(self):
        # HOM-2181: a file or symlink in place of the folder; the class comes from the path alone, so one case covers both
        owners = [l for l in (REPO / ".github/CODEOWNERS").read_text().splitlines() if l.startswith("/")]
        for home in (".ai/okf", ".ai/infra", ".ai/infra/nodes", ".ai/infra/nodes/x",
                     ".ai/platform", ".ai/platform/engine", ".ai/platform/engine/x",
                     ".ai/domains", ".ai/domains/platform", ".ai/modules", ".ai/modules/x"):
            for kind in ("policies", "decisions"):
                p = "%s/%s" % (home, kind)
                with self.subTest(p):
                    self.assertEqual(am.classify(p), "C")
                    self.assertEqual(am.file_reasons([mod(p, "added")]), ["class C (owner only): " + p])
                    self.assertTrue(any(am.matches(l.split()[0], p) for l in owners))

    def test_a_file_in_place_of_a_domain_goes_to_the_owner(self):
        # HOM-2166: like .ai/modules/<x> and its kod (HOM-1145)
        for p in (".ai/domains/papers-and-money", ".ai/domains/papers-and-money/kod", ".ai/domains/new",
                  ".ai/domains/new/kod", ".ai/domains/_spiecie"):
            with self.subTest(p):
                self.assertIsNone(am.classify(p))
                self.assertTrue(am.file_reasons([mod(p, "added")]))
        for p in (".ai/domains/README.md", ".ai/domains/wiring.yaml", ".ai/domains/papers-and-money/card.md",
                  ".ai/domains/papers-and-money/domena.yaml", ".ai/domains/papers-and-money/wiring.yaml",
                  ".ai/domains/papers-and-money/agent/agent.yaml"):
            with self.subTest(p):
                self.assertEqual(am.classify(p), "A")
        for p in (".ai/domains/papers-and-money/kod/x", ".ai/domains/_spiecie/homepage/x"):
            with self.subTest(p):
                self.assertEqual(am.classify(p), "B")

    def test_module_code_keeps_deploy_class(self):
        # HOM-1117 T8.0a (D12): .ai/modules/<x>/kod/ is the new home of deploy/<x>/ and keeps its class
        names = kod_units() + ["nowy-stos"]
        for x in names:
            for f in ("x", "README.md", "docker-compose.yml", "ts-config/x", "CLAUDE.md", "sub/a.py"):
                old, new = "deploy/%s/%s" % (x, f), ".ai/modules/%s/kod/%s" % (x, f)
                self.assertEqual(am.classify(new), am.classify(old), new)
            # a symlink in place of the directory (HOM-1145): the owner, like deploy/<x> itself
            for link in (".ai/modules/%s/kod" % x, ".ai/modules/" + x):
                self.assertIsNone(am.classify(link), link)
        self.assertEqual(am.classify(".ai/modules/firefly/kod/docker-compose.yml"), "B")
        self.assertEqual(am.classify(".ai/modules/pve-op/kod/pve-op"), "C")
        # HOM-1360, HOM-1997: the eval key, grader and gates have no deploy twin and are the owner's
        for f in ("key.json", "grade.py", "gates.py", "gates.json", "module_evals.py", "README.md", "rfc/sym.py",
                  "code/freeip.py", "new/file.txt"):
            self.assertEqual(am.classify(".ai/platform/engine/agent-eval/kod/" + f), "C", f)
        # the cases of a module are data without a script: class A (HOM-1997)
        self.assertEqual(am.classify(".ai/modules/firefly/agent/evals/restore.json"), "A")
        # HOM-1785: the vault is the owner's although pve-op installs its backup script
        for f in ("docker-compose.yml", "sejf-dostep", "vaultwarden-db-backup"):
            self.assertEqual(am.classify(".ai/platform/services/vaultwarden/kod/" + f), "C", f)
        # the module's cards around kod/ stay class A
        for p in (".ai/modules/firefly/card.md", ".ai/modules/pve-op/card.md", ".ai/modules/x/kodx/a.md",
                  ".ai/modules/firefly/agent/kod/a.md", ".ai/modules/index.md"):
            self.assertEqual(am.classify(p), "A", p)
        self.assertIn("/.ai/modules/pve-op/kod/ @pawellinkshell",
                      (REPO / ".github/CODEOWNERS").read_text().splitlines())

    def _new_places(self):
        """{old path: (path in the unit folder, class there)}: the table of HOM-1797."""
        e, agent = ".ai/platform/engine/", "scripts/agent/"
        # unit folder, class there, the old names (a name also covers its test_<name>.py)
        table = ((e + "pr-flow/kod/", "C", "automerge test_automerge.py klasy.json"),
                 (e + "pr-flow/kod/", "B", "etap2 ewaluacja_pr.py kryteria-dowody podziel-pr pr-etykiety pr-review "
                  "test_pr_review_diff.py pr-utworz recenzja-b linear macierz owner-inbox affected-paths "
                  "test_automerge_przeniesienie.py test_k3_stack_move.py test_przeniesienie_linki.py "
                  "test_sciezki.py dane-testowe/macierz-replay/historia.jsonl "
                  "dane-testowe/macierz-replay/oczekiwane.json dane-testowe/macierz-replay/zdarzenia.jsonl"),
                 (e + "handoff/kod/", "B", "handoff handoff-par kontekst sesje-stan sprzataj"),
                 (e + "tokens/kod/", "B", "handoff-cost pojemnosc"),
                 (e + "ledger/kod/", "B", "zdarzenie zdarzenia-hostow emisja.py"),
                 (e + "langfuse/kod/", "B", "langfuse-import langfuse-oceny langfuse-zrodla langfuse-laptop "
                  "langfuse-dashboard langfuse-dashboard.json langfuse-cache-raport langfuse-czytnik langfuse_codex.py"),
                 (e + "claude-code/kod/", "C", "zdalnie.py stanowisko-check test_przycinanie_ustawien.py"),
                 (".ai/infra/compute/claude/kod/", "B", "node-update"),
                 (e + "bramka/kod/", "C", "ha-admin"),
                 (".ai/platform/services/vaultwarden/kod/", "C", "sekret"),
                 (e + "merge-guard/kod/", "B", "test_merge_guard.py test_merge_guard_automerge.py "
                  "test_merge_guard_cleanup.py test_merge_guard_executor.py test_merge_guard_github.py "
                  "test_merge_guard_shadow.py test_merge_guard_web.py"))
        want = {}
        for folder, cls, names in table:
            for n in names.split():
                test = "test_%s.py" % n.removesuffix(".py").replace("-", "_")
                for old in (n, test)[:1 if n.startswith("test_") or "/" in n or n.endswith(".json") else 2]:
                    want.setdefault(agent + old, (folder + old, cls))
        for f in ("merge_guard/engine.py", "merge_guard/panel.html"):
            want[agent + f] = (e + "merge-guard/kod/" + f, "B")
        for f in ("run_checks.py", "matrix.py", "forma.json", "hooks/commit-msg", "sub/test_x.py"):
            want["scripts/checks/" + f] = (e + "checks/kod/" + f, "C")
        for f in ("miniyaml.py", "jednostki.json", "test_refs.py"):
            want["scripts/okf/" + f] = (e + "okf/kod/" + f, "A")
        want["scripts/checks/test_matrix.py"] = (e + "checks/kod/test_matrix.py", "A")
        return want

    def test_matrix_gives_the_new_place_the_same_oracles(self):
        """HOM-1809 A2: a file in its unit folder has every type its old path has."""
        m = json.loads((REPO / ".ai/verifiability-matrix.json").read_text())
        hit = lambda path, globs: any(fnmatch.fnmatchcase(path, g) for g in globs or ())
        types = lambda p: {t["id"] for t in m["types"] if hit(p, t.get("paths")) and (
            not hit(p, t.get("exclude")) or hit(p, t.get("exclude_keep")))} - {"script", "class-c"}  # `script` only compiles; the retired folder is class C
        for old, (new, _) in sorted(self._new_places().items()):
            with self.subTest(old=old, new=new):
                self.assertLessEqual(types(old), types(new))

    def test_agent_okf_checks_class_in_the_new_place(self):
        """HOM-1809 A1: each file of the three folders has the class of the HOM-1797 table in its unit folder."""
        e, want = ".ai/platform/engine/", self._new_places()
        owners = (REPO / ".github/CODEOWNERS").read_text().splitlines()
        for old, (new, cls) in sorted(want.items()):
            with self.subTest(old=old, new=new):
                self.assertEqual(am.classify(new), cls)
                self.assertEqual(am.classify(old), "C", "the retired folder is the owner's (HOM-1821)")
        for n in ("automerge", "klasy.json", "test_automerge.py"):
            self.assertIn("/%spr-flow/kod/%s @pawellinkshell" % (e, n), owners)
        # only the package of merge_guard is class B; its units and install files stay the owner's
        for n in ("merge_guard.py", "README.md"):
            self.assertIsNone(am.classify(e + "merge-guard/kod/" + n), n)
        for unit in ("handoff", "ledger", "okf", "checks"):  # a symlink in place of the folder
            self.assertIsNone(am.classify(e + unit + "/kod"), unit)

    def test_new_kod_roots_keep_deploy_class(self):
        # HOM-1670: kod/ in the other roots of KORZENIE keeps the class of deploy/<x>/ too
        roots = (".ai/platform/engine", ".ai/platform/services", ".ai/infra/updates", ".ai/infra/compute")
        names = kod_units() + ["nowy-stos"]
        for root in roots:
            for x in names:
                for f in ("x", "README.md", "docker-compose.yml", "ts-config/x", "sub/a.py"):
                    old, new = "deploy/%s/%s" % (x, f), "%s/%s/kod/%s" % (root, x, f)
                    if am.classify(old) != "C":  # C homes are listed at their target root only
                        self.assertEqual(am.classify(new), am.classify(old), new)
                for link in ("%s/%s/kod" % (root, x), "%s/%s" % (root, x)):
                    self.assertIsNone(am.classify(link), link)
        self.assertEqual(am.classify(".ai/platform/services/pve-op/kod/pve-op"), "C")
        self.assertEqual(am.classify(".ai/platform/engine/claude-gate/kod/x"), "C")
        for name, cls in (("jev.py", "C"), ("gate.py", "C"), ("pve_gate.py", "B"), ("test_gate.py", "B")):
            self.assertEqual(am.classify(f".ai/platform/engine/jev/kod/{name}"), cls)
        self.assertEqual(am.classify(".ai/infra/compute/lab/kod/Caddyfile"), "B")
        self.assertEqual(am.classify(".ai/infra/updates/update-report/kod/x"), "B")
        self.assertIsNone(am.classify(".ai/infra/compute/nas/kod/utworz-ct.sh"))
        # only a file in place of the unit folder has no class; files inside a unit outside kod/ stay A
        self.assertIsNone(am.classify(".ai/infra/compute/nas"))
        self.assertEqual(am.classify(".ai/infra/compute/nas/utworz-ct.sh"), "A")
        self.assertEqual(am.classify(".ai/platform/services/smoke/module.yaml"), "A")
        for p in (".ai/infra/compute/nas/card.md", ".ai/infra/compute/103.md", ".ai/infra/card.md",
                  ".ai/platform/services/x/agent/agent.yaml", ".ai/infra/nodes/lenovo/deploy/x",
                  ".ai/infra/compute/lab/kodx/a.md"):
            self.assertEqual(am.classify(p), "A", p)
        # HOM-1754: a docs-only README in nodes/nas kod is A, the rest of that kod stays the owner's
        for p in (".ai/infra/nodes/asus/kod/README.md", ".ai/infra/compute/nas/kod/README.md"):
            self.assertEqual(am.classify(p), "A", p)
        self.assertIsNone(am.classify(".ai/infra/compute/nas/kod/ct/smb.conf"))
        # the owner's units are C at their real home; by name, since the old deploy/<x>/ entries go away (HOM-1808)
        for unit in ("services/pve-op", "services/vaultwarden", "engine/bramka", "engine/claude-code",
                     "engine/claude-gate", "engine/codex", "engine/merge-guard-rundy", "engine/orca",
                     "engine/zapora-agentow"):
            home = ".ai/platform/%s/kod" % unit
            self.assertTrue((REPO / home).is_dir(), home)
            self.assertEqual(am.classify(home + "/x"), "C", home)

    def test_no_class(self):
        # live with no rollback, or not on any list: the owner merges
        for p in ("deploy/newstack/docker-compose.yml",
                  "deploy/README.md", "deploy/homepage", "deploy/newstack/README.md",
                  "deploy/gh-runner/x", ".ai/orca/eval/key.json", ".ai/orca/config.json",
                  ".ai/okf/sub/x.md", ".ai/okf/x.py", ".ai/orca/inne.yaml", ".ai/inne/s/card.md",
                  ".gitignore", "Makefile", "requirements.txt"):
            self.assertIsNone(am.classify(p), p)
            self.assertEqual(am.file_reasons([mod(p)]), ["not class A or B: " + p])

    def test_matches(self):
        m = am.matches
        self.assertTrue(m("CLAUDE.md", "a/b/CLAUDE.md"))
        self.assertFalse(m("CLAUDE.md", "a/CLAUDE.md.bak"))
        self.assertTrue(m(".claude/", "x/.claude/y/z"))
        self.assertFalse(m(".claude/", ".claude"))
        self.assertTrue(m("/docs/", "docs/a/b.md"))
        self.assertFalse(m("/docs/", "x/docs/a.md"))
        self.assertTrue(m("/.ai/okf/*.md", ".ai/okf/a.md"))
        self.assertFalse(m("/.ai/okf/*.md", ".ai/okf/d/a.md"))
        self.assertFalse(m("/.ai/platform/engine/pr-flow/kod/automerge", ".ai/platform/engine/pr-flow/kod/automerge2"))

    def test_deploy_dirs_follow_pve_op(self):
        # B = what pve-op deploys with a rollback: [apps] and [deploy] minus the class C ones
        policy = (REPO / ".ai/platform/services/pve-op/kod/policy.toml").read_text()
        apps = re.search(r"^\[apps\].*?^stacks = \[(.*?)\]", policy, re.M | re.S).group(1)
        self.assertEqual(sorted(re.findall(r'"([^"]+)"', apps)), sorted(am.APP_STACKS))
        comps = re.search(r"^\[deploy\].*?^components = \[(.*?)\]", policy, re.M | re.S).group(1)
        comps = set(re.findall(r'"([^"]+)"', comps))
        self.assertLessEqual(set(am.COMPONENTS), comps)
        # every other component is the owner's: at least its manifest is class C (HOM-2248)
        for comp in comps - set(am.COMPONENTS):
            mans = [m for root in KOD_ROOTS for m in REPO.glob("%s/%s/kod/manifest.json" % (root, comp))]
            self.assertTrue(mans, comp)
            for man in mans:
                self.assertEqual(am.classify(man.relative_to(REPO).as_posix()), "C", man)
        for stack in am.APP_STACKS:
            dirs = (REPO / "deploy" / stack, REPO / ".ai/modules" / stack / "kod",  # kod = moved stack (HOM-1258)
                    REPO / ".ai/infra/compute" / stack / "kod")  # platform stack (HOM-2144)
            self.assertTrue(any((d / "docker-compose.yml").is_file() for d in dirs), stack)
        # every manifest of a unit is class B or C
        mans = [m for root in KOD_ROOTS for m in sorted(REPO.glob(root + "/*/kod/manifest.json"))]
        self.assertGreater(len(mans), 20)
        for man in mans:
            rel = man.relative_to(REPO).as_posix()
            self.assertIn(am.classify(rel), ("B", "C"), rel)

    def test_root_files_and_their_manifests_are_the_owners(self):
        """HOM-2248 A1: what pve-op installs as root instead of the owner is merged by the owner."""
        for home, files in ((".ai/platform/engine/merge-guard", ("merge-guard.service", "merge-guard-ui.service")),
                            (".ai/infra/compute/docker", ("ct/porty-sso.service",)),
                            (".ai/infra/compute/krytyczne", ("ct/panel-3000.service", "ct/panel-3001.service")),
                            (".ai/platform/engine/zapora-agentow", ("103.fw",))):
            name = home.rsplit("/", 1)[-1]
            srcs = {f["src"] for f in json.loads((REPO / home / "kod/manifest.json").read_text())["files"]}
            self.assertLessEqual(set(files), srcs)
            for f in (*files, "manifest.json"):
                self.assertEqual(am.classify("%s/kod/%s" % (home, f)), "C", f)
                # pve-op takes the first root that has the folder: a class B twin must not replace it
                for root in (*KOD_ROOTS, ".ai/domains"):
                    self.assertNotIn(am.classify("%s/%s/kod/%s" % (root, name, f)), ("A", "B"), (root, name, f))
                self.assertNotIn(am.classify("deploy/%s/%s" % (name, f)), ("A", "B"), (name, f))

    def test_codeowners_generated_from_klasy(self):
        # one data file (HOM-584): CODEOWNERS must be exactly what automerge generates
        self.assertEqual((REPO / ".github/CODEOWNERS").read_text(), am.codeowners())
        r = subprocess.run([str(AUTOMERGE), "--codeowners"], capture_output=True, text=True)
        self.assertEqual(r.stdout, am.codeowners())
        # every C pattern has the owner; exceptions have none and come after the C lines
        lines = [l.split() for l in am.codeowners().splitlines() if l.strip() and not l.startswith("#")]
        for l in lines:
            self.assertEqual(l[1:], [] if l[0] in am.KLASY["C_poza"] else ["@pawellinkshell"], l)
        self.assertEqual([l[0] for l in lines[-len(am.KLASY["C_poza"]):]], am.KLASY["C_poza"])

    def test_b_refuses_removal_and_rename(self):
        self.assertEqual(am.file_reasons([mod("deploy/homepage/config/bookmarks.yaml", "removed")]),
                         ["removal (owner only): deploy/homepage/config/bookmarks.yaml"])
        r = am.file_reasons([mod("deploy/homepage/config/b.yaml", "renamed",
                                 previous_filename="deploy/homepage/config/a.yaml")])
        self.assertEqual(r, ["rename away (owner only): deploy/homepage/config/a.yaml"])
        r = am.file_reasons([mod("deploy/homepage/x", "renamed", previous_filename="deploy/pve-op/x")])
        self.assertEqual(r, ["class C (owner only, renamed from): deploy/pve-op/x"])

    def test_b_ts_config_and_env_go_to_the_owner(self):
        # exposure beyond the LAN is not undone by a rollback
        for p in (".ai/modules/poczta/kod/ts-config/serve.json", "deploy/navidrome/ts-config/new.json"):
            for status in ("modified", "added"):
                self.assertEqual(am.file_reasons([mod(p, status)]),
                                 ["Tailscale config, exposure beyond the LAN (the owner merges): " + p])
        # an .env file itself never belongs in the repo
        self.assertEqual(am.file_reasons([mod("deploy/homepage/.env", "added")]),
                         [".env file in the repo: deploy/homepage/.env"])

    def test_deploy_hint(self):
        h = am.deploy_hint([mod("deploy/homepage/x"), mod("deploy/smoke/y"), mod(".ai/okf/a.md")])
        self.assertIn("`ssh pve-op app-deploy homepage`", h)
        self.assertIn("`ssh pve-op deploy smoke`", h)
        self.assertNotIn("revert", h)
        self.assertIn("revert", am.deploy_hint([mod(".ai/orca/workflows/x.yaml")]))
        # HOM-1117 T8.0a: a stack in its new home deploys the same way
        h = am.deploy_hint([mod(".ai/modules/firefly/kod/docker-compose.yml"), mod(".ai/modules/smoke/kod/y")])
        self.assertEqual(h, "deploy and verify each: `ssh pve-op app-deploy firefly`, `ssh pve-op deploy smoke`")
        # HOM-2146: generated wiring files go out with the stack they are for
        h = am.deploy_hint([mod(".ai/domains/_spiecie/homepage/potrzeby.json"), mod(".ai/domains/firefly/kod/x")])
        self.assertEqual(h, "deploy and verify each: `ssh pve-op app-deploy firefly`, `ssh pve-op app-deploy homepage`")

    def test_removals_and_renames(self):
        # owner 2026-12-20 (HOM-1874): no folder is exempt, also a removed README waits for the owner
        r = ".ai/platform/standards/handoff/README.md"
        self.assertEqual(am.file_reasons([mod(r, "removed")]), ["removal (owner only): " + r])
        self.assertEqual(am.file_reasons([mod(".ai/okf/b.md", "renamed", previous_filename=r)]),
                         ["rename away (owner only): " + r])
        bad = am.file_reasons([{"filename": ".ai/platform/engine/okf/kod/old.py", "status": "removed"},
                               {"filename": ".ai/okf/x.md", "status": "renamed",
                                "previous_filename": "deploy/x.md"},
                               {"filename": ".ai/okf/y.md", "status": "renamed",
                                "previous_filename": "scripts/y.md"}])
        self.assertEqual(len(bad), 3, bad)
        self.assertEqual(am.file_reasons([]), ["PR changes no files"])

    def test_pr_state(self):
        good = {"state": "OPEN", "isDraft": False, "body": "Opis\n\nCloses HOM-86"}
        self.assertEqual(am.pr_reasons(good), [])
        self.assertEqual(len(am.pr_reasons({**good, "isDraft": True})), 1)
        self.assertEqual(len(am.pr_reasons({**good, "body": "Refs HOM-86"})), 1)
        self.assertEqual(len(am.pr_reasons({**good, "state": "MERGED"})), 1)

    def test_ci(self):
        ok = [{"name": "PR checks", "headSha": SHA, "status": "completed", "conclusion": "success"},
              {"name": "old", "headSha": OLD, "status": "completed", "conclusion": "failure"}]
        self.assertEqual(am.ci_reasons(ok, SHA), [])
        self.assertTrue(am.ci_reasons(ok, "c" * 40))  # no run for this SHA
        self.assertTrue(am.ci_reasons(ok + [{"name": "x", "headSha": SHA, "status": "in_progress"}], SHA))
        self.assertTrue(am.ci_reasons([{"name": "x", "headSha": SHA, "status": "completed",
                                        "conclusion": "failure"}], SHA))

    def test_ci_newer_run_supersedes_older(self):
        """HOM-236: the newest run of a name decides; an `edited` run (description only) never
        hides a red code step of an older full run."""
        def run(id_, concl, steps=None, status="completed"):
            r = {"databaseId": id_, "name": "Sprawdzenia PR", "headSha": SHA, "status": status,
                 "conclusion": concl}
            if steps is not None:
                r["jobs"] = [{"name": "Sprawdzenia PR", "steps": [
                    {"name": "Set up job", "conclusion": "success"}] + [
                    {"name": n, "conclusion": c} for n, c in steps.items()]}]
            return r

        full = {"Opis PR": "success", "Pobierz repozytorium": "success", "gitleaks": "success"}
        edited_ok = {"Opis PR": "success", "Pobierz repozytorium": "skipped", "gitleaks": "skipped"}
        bad_desc = run(1, "failure", {**full, "Opis PR": "failure"})
        bad_code = run(1, "failure", {**full, "gitleaks": "failure"})
        # no job data: the newest run per name decides
        self.assertEqual(am.ci_reasons([run(1, "failure"), run(2, "success")], SHA), [])
        self.assertTrue(am.ci_reasons([run(1, "success"), run(2, "failure")], SHA))
        # PR #210: red description, then a green `edited` run on the same SHA
        self.assertEqual(am.ci_reasons([bad_desc, run(2, "success", edited_ok)], SHA), [])
        # red code step, then a green `edited` run: still refused, by the code step
        reasons = am.ci_reasons([bad_code, run(2, "success", edited_ok)], SHA)
        self.assertEqual(len(reasons), 1)
        self.assertIn("gitleaks", reasons[0])
        # red code step, then a green full run: superseded
        self.assertEqual(am.ci_reasons([bad_code, run(2, "success", full)], SHA), [])
        # the newest run is red
        self.assertTrue(am.ci_reasons([run(1, "success", full), run(2, "failure", {**full, "Opis PR": "failure"})], SHA))
        # newest red with no failed step (setup, billing block)
        self.assertEqual(am.ci_reasons([run(1, "success", full), run(2, "failure", {})], SHA),
                         ["CI Sprawdzenia PR is failure"])
        self.assertEqual(am.ci_reasons([run(1, "failure", {}), run(2, "success", full)], SHA), [])
        # the newest run still in progress
        self.assertEqual(am.ci_reasons([run(1, "success", full), run(2, None, status="in_progress")], SHA),
                         ["CI Sprawdzenia PR still in_progress (run 2)"])
        # an older full run still queued behind a newer green `edited` run: wait for it
        self.assertEqual(am.ci_reasons([run(1, None, status="queued"), run(2, "success", edited_ok)], SHA),
                         ["CI Sprawdzenia PR still queued (run 1)"])

    @staticmethod
    def pr_run(id_, concl, steps):
        return {"databaseId": id_, "name": "Sprawdzenia PR", "headSha": SHA, "status": "completed",
                "conclusion": concl, "jobs": [{"name": "Sprawdzenia PR", "steps": [
                    {"name": n, "conclusion": c} for n, c in steps.items()]}]}

    FORMA = "Forma PR i commitów (check_forma, HOM-645)"

    def test_newer_green_run_supersedes_red_description_step(self):
        """HOM-765 A1 (PR #783): older full run red only on „Forma PR i commitów” (PR body),
        newer green `edited` run that skips that step; the step is judged again now."""
        old = self.pr_run(1, "failure", {"Opis PR": "success", "gitleaks": "success", self.FORMA: "failure"})
        new = self.pr_run(2, "success", {"Opis PR": "success", "gitleaks": "skipped", self.FORMA: "skipped"})
        asked = []
        ok = lambda step: asked.append(step) or True  # noqa: E731
        self.assertEqual(am.ci_reasons([old, new], SHA, rejudge=ok), [])
        self.assertEqual(asked, [self.FORMA])
        # the description is still wrong now: refused, by the step
        reasons = am.ci_reasons([old, new], SHA, rejudge=lambda step: False)
        self.assertEqual(len(reasons), 1)
        self.assertIn("Forma PR", reasons[0])
        # a red code step is never re-judged
        code = self.pr_run(1, "failure", {"Opis PR": "success", "gitleaks": "failure", self.FORMA: "success"})
        self.assertIn("gitleaks", am.ci_reasons([code, new], SHA, rejudge=ok)[0])

    def test_newer_red_run_still_refuses(self):
        """HOM-765 A2: a newer red run over an older green one blocks, re-judging or not."""
        green = self.pr_run(1, "success", {"Opis PR": "success", self.FORMA: "success"})
        red = self.pr_run(2, "failure", {"Opis PR": "success", self.FORMA: "failure"})
        self.assertTrue(am.ci_reasons([green, red], SHA, rejudge=lambda step: True))

    def test_review(self):
        self.assertEqual(am.review_reasons([review_run()], 87, SHA)[0], [])
        # stale SHA, other PR, other workflow: not a review of this head
        for r in (review_run(sha=OLD), review_run(pr=88), review_run(workflow="homelab-pr")):
            self.assertTrue(am.review_reasons([r], 87, SHA)[0])
        # failed verdict, failed run, still running
        for r in (review_run(verdict="failed"), review_run(status="failed"), review_run(status="running")):
            self.assertTrue(am.review_reasons([r], 87, SHA)[0])
        # the newest run decides: an old pass does not outvote a newer fail
        runs = [review_run(created="2026-11-08T09:00:00Z", rid="old"),
                review_run(verdict="failed", created="2026-11-08T10:00:00Z", rid="new")]
        self.assertTrue(am.review_reasons(runs, 87, SHA)[0])
        # a pass line written into the task by the author does not count without the run passing
        r = review_run(status="failed")
        r["task"] += "\nVERDICT: pass"
        self.assertTrue(am.review_reasons([r], 87, SHA)[0])

    def test_a3_a_passed_run_whose_report_fails_werdykt_refuses(self):
        """HOM-805 A3: the walk passed, but the report werdykt judges (the same file the verdict
        workflows run) has a FAIL row, a missing row or is cut: refused, with werdykt's reason."""
        for wf, row in (("pr-review", "C4"), ("pr-review-b", "B5")):
            r = review_run(workflow=wf)
            r["steps"][1]["outputs"]["output"] = report(wf, fail=row)
            self.assertEqual(am.review_reasons([r], 87, SHA, workflow=wf)[0],
                             ["Orca %s %s: werdykt: row %s is FAIL, the last line is 'VERDICT: pass'"
                              % ("review" if wf == "pr-review" else wf, r["id"][:8], row)])
        r = review_run()
        r["steps"][1]["outputs"]["output"] = report().replace("| C4 | PASS | a:1 |\n", "")
        self.assertIn("werdykt: missing rows: C4", am.review_reasons([r], 87, SHA)[0][0])
        r["steps"][1]["outputs"] = {"exitCode": 0}  # no output recorded
        self.assertIn("werdykt: cannot judge", am.review_reasons([r], 87, SHA)[0][0])
        # an output cut to the engine's limit: the saved report decides; a cut copy of it refuses
        r["steps"][1]["outputs"]["output"] = "x" * am.rejestr.OUTPUT_LIMIT
        for saved, want in ((report(), []),
                            (am.rejestr.TRUNCATED % ("orca-review.md", "gone", 1) + report(),
                             ["Orca review %s: werdykt: the full review report cannot be read (only a cut copy)"
                              % r["id"][:8]])):
            with mock.patch.object(am.rejestr, "review_text", lambda run, saved=saved: saved):
                self.assertEqual(am.review_reasons([r], 87, SHA)[0], want)

    def test_a1_hand_run_review_b_cannot_veto_executor_pass(self):  # HOM-1277 A1
        b = dict(workflow="pr-review-b")
        executor = review_run(created="2026-11-08T09:00:00Z", rid="exe", **b)
        by_hand = review_run(verdict="failed", created="2026-11-08T10:00:00Z", rid="hand", launcher=False, **b)
        self.assertEqual(am.review_reasons([executor, by_hand], 87, SHA, workflow="pr-review-b"),
                         ([], executor["id"]))
        self.assertTrue(am.review_reasons([by_hand], 87, SHA, workflow="pr-review-b")[0])
        # a hand-run pass does not count either, nor the line further down in the author's text
        self.assertTrue(am.review_reasons([dict(by_hand, steps=executor["steps"])], 87, SHA,
                                          workflow="pr-review-b")[0])
        faked = review_run(rid="fake", launcher=False, **b)
        faked["task"] += "\nLauncher: merge-guard"
        self.assertTrue(am.review_reasons([faked], 87, SHA, workflow="pr-review-b")[0])
        # a newer executor FAIL still beats an older executor PASS; the first review is unaffected
        newer = review_run(verdict="failed", created="2026-11-08T11:00:00Z", rid="exe2", **b)
        self.assertTrue(am.review_reasons([executor, newer], 87, SHA, workflow="pr-review-b")[0])
        self.assertEqual(am.review_reasons([review_run(launcher=False)], 87, SHA)[0], [])
        self.assertEqual(am.LAUNCHER_LINE, pr_review_launcher_line())

    def test_review_graph_walk_decides(self):
        """HOM-398: a run with a graph walk is judged by its last transition, not a `done` step."""
        def walked(last, verdict="done", status="done"):
            r = review_run(verdict=verdict, status=status)
            r["graphState"] = {"taken": ["start.next->review", "review.done->verdict", last]}
            return r
        self.assertEqual(am.review_reasons([walked("verdict.pass->end")], 87, SHA)[0], [])
        # the verdict step reads `done` but the walk left elsewhere (an `if` is `done` on both ports)
        for last in ("verdict.fail->retry", "retry.exhausted->failed", "review.done->verdict"):
            self.assertTrue(am.review_reasons([walked(last)], 87, SHA)[0], last)
        # a pass walk does not outvote a failed run status
        self.assertTrue(am.review_reasons([walked("verdict.pass->end", status="failed")], 87, SHA)[0])



WF_TEXT = "name: agent-eval-rfc\n"
WF_SHA = hashlib.sha256(WF_TEXT.encode()).hexdigest()
MATRIX_TEXT = (REPO / ".ai/verifiability-matrix.json").read_text()


def eval_run(rid="aaaaaaaaaaaa", sha=SHA, fail=(), created="2026-11-29T10:00:00Z",
             status=None, output=None, **kw):
    if output is None:
        output = "report\n\nEVAL-RESULT: " + json.dumps(
            {"suite": "rfc", "head": sha, "cases": 6, "fail": list(fail)}) + "\n"
    return {"id": rid, "_silnik": "orca", "workflow": "agent-eval-rfc", "base": "main",
            "workflowSha": WF_SHA, "createdAt": created, "task": "PR: #87\nHead: %s\n" % sha,
            "status": status or ("failed" if fail else "done"),
            "steps": [{"id": "grade", "outputs": {"output": output}}], **kw}


class EvalGateTest(unittest.TestCase):
    """HOM-761: the pre-merge eval of matrix type model-prompt."""

    def reasons(self, *runs):
        return am.eval_reasons(list(runs), SHA, WF_SHA)

    def refused(self, want, *runs):
        out, run = self.reasons(*runs)
        self.assertIsNone(run)
        self.assertEqual(len(out), 1, out)
        self.assertIn(want, out[0])

    def test_passing_run(self):
        self.assertEqual(self.reasons(eval_run()), ([], "aaaaaaaaaaaa"))

    def test_regression_exit_without_a_failed_case_passes(self):
        self.assertEqual(self.reasons(eval_run(status="failed"))[0], [])

    def test_no_run(self):
        self.refused("no agent-eval-rfc result")

    def test_run_for_old_sha(self):
        self.refused("no agent-eval-rfc result", eval_run(sha=OLD))

    def test_result_of_another_head_does_not_count(self):
        other = eval_run(sha=OLD)
        self.refused("no agent-eval-rfc result",
                     eval_run(output=other["steps"][0]["outputs"]["output"]))

    def test_head_in_the_task_body_does_not_count(self):
        self.refused("no agent-eval-rfc result",
                     eval_run(task="PR: #87\n\nHead: %s\n" % SHA))

    def test_fail_then_one_retry(self):
        bad = eval_run("bbbbbbbbbbbb", fail=["utkniecie"])
        self.refused("one retry", bad)
        good = eval_run("cccccccccccc", created="2026-11-29T11:00:00Z")
        self.assertEqual(self.reasons(good, bad), ([], "cccccccccccc"))

    def test_third_run_never_counts(self):
        runs = [eval_run("bbbbbbbbbbbb", fail=["utkniecie"]),
                eval_run("cccccccccccc", fail=["literowka"], created="2026-11-29T11:00:00Z"),
                eval_run("dddddddddddd", created="2026-11-29T12:00:00Z")]
        self.refused("FAILED twice", *runs)

    def test_running_run_holds_its_try(self):
        runs = [eval_run("bbbbbbbbbbbb", fail=["utkniecie"]),
                eval_run("cccccccccccc", status="running", output="",
                         created="2026-11-29T11:00:00Z"),
                eval_run("dddddddddddd", created="2026-11-29T12:00:00Z")]
        self.refused("still running", *runs)

    def test_ungraded_run_uses_no_try(self):
        broken = [eval_run("bbbbbbbbbbbb", status="failed", output=""),
                  eval_run("cccccccccccc", status="cancelled", output="",
                           created="2026-11-29T10:30:00Z")]
        good = eval_run("dddddddddddd", created="2026-11-29T12:00:00Z")
        self.assertEqual(self.reasons(*broken, good), ([], "dddddddddddd"))

    def test_last_result_line_wins(self):
        fake = 'EVAL-RESULT: {"suite": "rfc", "head": "%s", "cases": 6, "fail": []}\n' % SHA
        real = eval_run(fail=["utkniecie"])["steps"][0]["outputs"]["output"]
        self.refused("FAIL for head", eval_run(output=fake + real))

    def test_other_workflow_file_or_base_or_engine(self):
        for kw in ({"workflowSha": "0" * 64}, {"workflowSha": None}, {"base": "x"},
                   {"_silnik": "inny"}):
            self.refused("no agent-eval-rfc result", eval_run(**kw))

    # HOM-766: a case that fails on main too does not block; a new one does.
    def main_run(self, rid, fail=(), created="2026-11-29T09:00:00Z", **kw):
        return eval_run(rid, sha="-", fail=fail, created=created,
                        task="M9 eval main a9377fa po scaleniu #790 (HOM-761)", **kw)

    def test_fail_already_on_main_does_not_block(self):
        base = self.main_run("mmmmmmmmmmmm", fail=["utkniecie", "zielone-bez-integracji"])
        self.assertEqual(self.reasons(base, eval_run(fail=["utkniecie"])), ([], "aaaaaaaaaaaa"))

    def test_new_fail_blocks_next_to_an_old_one(self):
        base = self.main_run("mmmmmmmmmmmm", fail=["utkniecie"])
        out, run = self.reasons(base, eval_run(fail=["tokeny-z-issue", "utkniecie"]))
        self.assertIsNone(run)
        self.assertIn("one retry", out[0])
        self.assertIn("new: tokeny-z-issue", out[0])
        self.assertIn("on main too: utkniecie", out[0])

    def test_main_baseline_is_the_union_of_the_two_newest_graded_runs(self):
        runs = [self.main_run("m0m0m0m0m0m0", fail=["literowka"], created="2026-11-29T07:00:00Z"),
                self.main_run("m1m1m1m1m1m1", fail=["utkniecie"], created="2026-11-29T08:00:00Z"),
                self.main_run("m2m2m2m2m2m2", status="failed", output="", created="2026-11-29T08:30:00Z"),
                self.main_run("m3m3m3m3m3m3", fail=["zielone-bez-integracji"])]
        self.assertEqual(self.reasons(*runs, eval_run(fail=["utkniecie", "zielone-bez-integracji"])),
                         ([], "aaaaaaaaaaaa"))
        self.refused("new: literowka", *runs, eval_run(fail=["literowka"]))

    def test_untrusted_main_run_is_no_baseline(self):
        for kw in ({"workflowSha": "0" * 64}, {"base": "x"}, {"_silnik": "inny"}):
            base = self.main_run("mmmmmmmmmmmm", fail=["utkniecie"], **kw)
            self.refused("FAIL for head", base, eval_run(fail=["utkniecie"]))
        pr_run = eval_run("pppppppppppp", sha=OLD, fail=["utkniecie"])  # another head is not main
        self.refused("FAIL for head", pr_run, eval_run(fail=["utkniecie"]))

    def test_paths_from_the_matrix(self):
        for p in (".ai/orca/workflows/x.yaml", "CLAUDE.md", ".claude/settings.json",
                  ".claude/hooks/a/b.py", ".ai/okf/policies/clean-agent.md",
                  ".ai/platform/engine/agent-eval/kod/rfc/sym.py"):
            self.assertEqual(am.eval_paths(MATRIX_TEXT, [mod(p)]), [p])
        self.assertEqual(am.eval_paths(MATRIX_TEXT, [mod("docs/a.md")]), [])
        moved = {**mod("docs/a.md", "renamed"), "previous_filename": "CLAUDE.md"}
        self.assertEqual(am.eval_paths(MATRIX_TEXT, [moved]), ["CLAUDE.md"])
        for broken in (None, "{", '{"types": []}'):
            with self.assertRaises(ValueError):
                am.eval_paths(broken, [mod("CLAUDE.md")])

    def test_owner_override_names_the_sha(self):
        f = Path(_mkdtemp()) / "eval-override"
        f.write_text("%s HOM-1 flaky case\n%s HOM-2\n" % (SHA, OLD))
        f.chmod(0o644)
        me = os.getuid()
        self.assertIn("HOM-1", am.override_for(SHA, f, owner=me))
        self.assertIsNone(am.override_for(OLD, f, owner=me))  # no reason
        self.assertIsNone(am.override_for("c" * 40, f, owner=me))
        self.assertIsNone(am.override_for(SHA, f, owner=me + 1))  # not the owner's file
        f.chmod(0o666)
        self.assertIsNone(am.override_for(SHA, f, owner=me))
        self.assertIsNone(am.override_for(SHA, f.with_name("missing"), owner=me))


class DocsOnlyTest(unittest.TestCase):
    """HOM-866 A1/A2 (owner D5): a docs-only PR needs no model review."""

    def test_docs_only_paths(self):
        for names in ([".ai/okf/merge-guard.md"], ["README.md", "x/README.md"],
                      # HOM-1874 (owner 2026-12-20): class A README.md files in .ai/
                      [".ai/platform/standards/handoff/README.md"],
                      [".ai/platform/standards/updates/kod/README.md"],
                      [".ai/modules/iphone-kopia/kod/README.md"],
                      [".ai/platform/services/pbs/agent/README.md"],
                      [".ai/okf/index.md", ".ai/platform/standards/model-routing/README.md"]):
            self.assertTrue(am.docs_only([mod(n) for n in names]), names)

    def test_anything_else_is_reviewed(self):
        for names in (["CLAUDE.md"], ["AGENTS.md"], [".claude/skills/x/SKILL.md"],
                      [".ai/okf/decisions/x.md"], [".ai/okf/policies/x.md"],
                      [".ai/modules/paperless/card.md"], [".ai/index.md"],
                      [".ai/orca/workflows/x.md"], ["deploy/vaultwarden/README.md"],
                      [".ai/okf/a.md", "scripts/x.py"], ["mkdocs.yml"], ["deploy/homepage/README.md"],
                      # a README.md in .ai/ outside class A: C, B and no class
                      [".ai/platform/services/vaultwarden/kod/README.md"],
                      [".ai/platform/engine/checks/kod/README.md"],
                      [".ai/platform/engine/pr-flow/kod/README.md"], [".ai/modules/beets/kod/README.md"],
                      [".ai/platform/engine/merge-guard/kod/README.md"],
                      # class A in .ai/, but not a file named README.md
                      [".ai/platform/standards/handoff/card.md"],
                      [".ai/platform/standards/handoff/readme.md"],
                      [".ai/platform/standards/handoff/README.md.txt"],
                      [".ai/platform/standards/handoff/xREADME.md"],
                      # one other file is enough
                      [".ai/platform/standards/handoff/README.md", "scripts/x.py"],
                      [".ai/platform/standards/handoff/README.md", ".ai/platform/engine/pr-flow/kod/README.md"],
                      ["docs/a.md"], ["docs/img/x.png"], []):
            self.assertFalse(am.docs_only([mod(n) for n in names]), names)

    def test_a_rename_counts_its_source(self):
        new = ".ai/platform/standards/handoff/README.md"
        for old in ("scripts/a.py", "CLAUDE.md", ".ai/platform/engine/pr-flow/kod/README.md",
                    ".ai/platform/services/vaultwarden/kod/README.md"):
            self.assertFalse(am.docs_only([mod(new, "renamed", previous_filename=old)]), old)
        self.assertTrue(am.docs_only([mod(new, "renamed", previous_filename=".ai/okf/b.md")]))


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(_mkdtemp())
        p = self.tmp / "gh"
        p.write_text(FAKE_GH)
        p.chmod(0o755)
        # HOM-824: no switch of the host (/etc/default/merge-guard, MERGE_GUARD_* of the process)
        base_env = {k: v for k, v in os.environ.items()
                    if not k.startswith("MERGE_GUARD_") and k not in ("SHADOW_MODE", "ORCA_REJESTR_URL")}
        self.env = {**base_env, "FAKE_DIR": str(self.tmp),
                    "MERGE_GUARD_UI_ENV_FILE": str(self.tmp / "merge-guard"),
                    "AUTOMERGE_GH": str(self.tmp / "gh"),
                    "AUTOMERGE_DISABLED_FILE": str(self.tmp / "disabled"),
                    "AUTOMERGE_LOG": str(self.tmp / "log.jsonl"),
                    "ZDARZENIA_PLIK": str(self.tmp / "zdarzenia.jsonl"),
                    # HOM-659: an empty Orca registry of the test, never the host's real one
                    "ORCA_RUNS_DIR": str(self.tmp / "orca-runs")}
        (self.tmp / "orca-runs").mkdir()
        self.content("main", ".ai/verifiability-matrix.json", MATRIX_TEXT)  # HOM-761
        self.fixture(pr={"number": 87, "state": "OPEN", "isDraft": False,
                         "body": "Poprawka opisu.\n\nCloses HOM-86",
                         "headRefName": "pawellinkshell/hom-86-x", "headRefOid": SHA,
                         "baseRefOid": BASE},
                     files=[[{"filename": ".ai/platform/engine/okf/kod/jev.py", "status": "modified"}]],  # HOM-866: reviewed
                     ci=[{"name": "PR checks", "headSha": SHA, "status": "completed",
                          "conclusion": "success", "databaseId": 1}],
                     runs=[review_run()])

    def fixture(self, **kw):
        if "runs" in kw:  # review runs go to the test's Orca run registry (HOM-1276)
            for old in (self.tmp / "orca-runs").glob("*.json"):
                old.unlink()
            for run in kw.pop("runs"):
                self.orca(run)
        for k, v in kw.items():
            (self.tmp / (k + ".json")).write_text(json.dumps(v))

    def content(self, ref, path, text):
        f = self.tmp / "contents" / ref / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)

    def run_am(self, *args, **env):
        return subprocess.run([str(AUTOMERGE), "87", *args], capture_output=True, text=True,
                              env={**self.env, **env})

    def log(self):
        return [json.loads(l) for l in (self.tmp / "log.jsonl").read_text().splitlines()]

    def test_merges_low_risk_pinned_to_sha(self):
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        merged = (self.tmp / "merged").read_text()
        self.assertIn("--squash", merged)
        self.assertIn("--match-head-commit " + SHA, merged)
        self.assertIn("HOM-86", r.stdout)
        self.assertEqual(self.log()[-1]["result"], "merged")
        self.assertEqual(self.log()[-1]["class"], "A")
        [z] = ledger(self.tmp / "zdarzenia.jsonl")  # HOM-379
        self.assertEqual((z["type"], z["issue"], z["data"]["pr"], z["data"]["cls"]),
                         ("PR_MERGED", "HOM-86", 87, "A"))

    def test_merge_cause_is_the_pass_review(self):  # HOM-404
        rev = {"v": 1, "id": "11111111-2222-4333-8444-555555555555", "ts": "2026-11-23T01:00:00+01:00",
               "type": "REVIEW_PASS", "issue": "HOM-86", "session": None, "source": "pr-review",
               "przyczyna": None, "data": {"pr": 87, "sha": SHA, "run": "r1"}}
        (self.tmp / "zdarzenia.jsonl").write_text(json.dumps(rev) + "\n")
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        z = ledger(self.tmp / "zdarzenia.jsonl")[-1]
        self.assertEqual((z["type"], z["przyczyna"]), ("PR_MERGED", rev["id"]))
        self.assertEqual(z["klucz"], "PR_MERGED:pr=87:sha=" + SHA)

    def test_ledger_failure_does_not_break_merge(self):
        r = self.run_am(ZDARZENIA_PLIK="/proc/nope/z.jsonl")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("automerge: ledger PR_MERGED", r.stderr)

    def test_merge_guard_k5_merges_the_class_itself(self):  # HOM-824
        (self.tmp / "merge-guard").write_text("")  # K7: the target mode, no switch needed
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("merge-guard merges class A itself", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["result"], "merge-guard")
        self.assertEqual(self.run_am("--check").returncode, 0)  # the check still answers
        r = self.run_am(MERGE_GUARD_EXECUTOR="1")  # merge-guard's own call merges
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.tmp / "merged").exists())

    def test_merge_guard_k5_marker_on_a_host_without_the_switch(self):  # HOM-824 (CT 104)
        mark = {"body": "<!-- merge-guard:checklist -->\n<!-- merge-guard:k5 -->\nx",
                "author_association": "OWNER"}
        self.fixture(comments=[dict(mark, author_association="NONE")])
        self.assertEqual(self.run_am().returncode, 0)  # not the owner's comment: ignored
        (self.tmp / "merged").unlink()
        self.fixture(comments=[mark])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("merge-guard merges class A itself", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.run_am(MERGE_GUARD_EXECUTOR="1").returncode, 0)

    def test_merge_guard_fuse_gives_the_merge_back(self):  # HOM-824, K7 HOM-855
        (self.tmp / "merge-guard").write_text("SHADOW_MODE=all\n")
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.tmp / "merged").exists())

    def test_hom1679_a1_hold_refused_outside_renovate(self):
        for label in ("hold", "wip"):
            pr = json.loads((self.tmp / "pr.json").read_text())
            self.fixture(pr=dict(pr, labels=[{"name": label}]))
            r = self.run_am()
            self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
            self.assertIn("label `%s`" % label, r.stdout)
            self.assertFalse((self.tmp / "merged").exists())

    def test_hom1679_a1_hold_added_after_the_check_stops_the_merge(self):
        # PR #1372: no label at the first read, `hold` by the time of the merge
        self.fixture(labels={"labels": [{"name": "hold"}]})
        r = self.run_am(MERGE_GUARD_EXECUTOR="1")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("last read before the merge", r.stdout)
        self.assertIn("label `hold`", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["result"], "refused")
        (self.tmp / "labels.json").write_text("not json")  # unreadable refuses too
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("cannot read the labels of the PR", r.stdout)
        self.fixture(labels={"labels": [{"name": "hold"}, {"name": "guard:override"}]})
        self.assertEqual(self.run_am().returncode, 0)  # the owner's override, as in merge-guard

    def test_check_does_not_merge(self):
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.tmp / "merged").exists())

    def test_high_risk_refused_with_reasons(self):
        self.fixture(files=[[{"filename": ".ai/okf/jev.md", "status": "modified"},
                             {"filename": ".ai/platform/engine/claude-code/kod/README.md", "status": "modified"}]])
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("class C (owner only): .ai/platform/engine/claude-code/kod/README.md", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["result"], "refused")
        [z] = ledger(self.tmp / "zdarzenia.jsonl")
        self.assertEqual((z["type"], z["issue"]), ("MERGE_REFUSED", "HOM-86"))
        self.run_am("--check")  # a check never writes an event
        self.assertEqual(len(ledger(self.tmp / "zdarzenia.jsonl")), 1)

    def class_b(self, head, extra=(), patch="@@ -1 +1,2 @@\n+x = 1\n"):
        name = "deploy/homepage/config/settings.yaml"
        files = [mod(name), mod("deploy/homepage/hoststats/hoststats.py"),
                 mod(".ai/okf/service-addresses.md"), *extra]
        for f in files:
            f.setdefault("patch", patch)
        self.fixture(files=[files])
        self.content(BASE, name, "title: Homelab\n")
        self.content(SHA, name, head)
        # HOM-586: base rules of the second review and its passed run
        secrets = ".ai/platform/engine/checks/kod/check_secrets.py"
        for path in (".github/CODEOWNERS", secrets):
            self.content(BASE, path, (REPO / path).read_text())
        self.content(BASE, ".ai/platform/services/homepage/agent/agent.yaml",
                     "name: homepage\nwrite_paths: [deploy/homepage/**, docs/homepage.md]\n")
        self.fixture(runs=[review_run(), review_run(workflow="pr-review-b", rid="r2")])

    def test_merges_class_b(self):
        # HOM-584: compose is class B; HOM-586: both reviews passed
        self.class_b("title: Homelab\n", extra=(mod("deploy/homepage/docker-compose.yml"),))
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("class B", r.stdout)
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--match-head-commit " + SHA, (self.tmp / "merged").read_text())
        self.assertIn("app-deploy homepage", r.stdout)
        self.assertEqual(self.log()[-1]["result"], "merged")
        self.assertEqual(self.log()[-1]["class"], "B")

    def modules_only(self, module):
        """class_b on a base where the only agent file is the module `module`."""
        self.class_b("title: Homelab\n")
        shutil.rmtree(self.tmp / "contents" / BASE / ".ai/platform/services")
        self.content(BASE, ".ai/modules/%s/agent/agent.yaml" % module,
                     "name: %s\nwrite_paths: [deploy/homepage/**, docs/homepage.md]\n" % module)

    def test_hom1110_a1_base_without_old_folders_is_not_refused(self):
        self.modules_only("homepage")
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hom1110_a2_unreadable_agent_list_refuses(self):
        for root in (".ai/modules", ".ai/platform/services"):
            self.class_b("title: Homelab\n")
            self.content(BASE, ".ai/modules/other/agent/agent.yaml", "name: other\n")
            for err in ("gh: Resource not accessible by integration (HTTP 403)",
                        "gh: Bad credentials (HTTP 401)", "gh: something else"):
                r = self.run_am("--check", FAKE_LIST_ERROR=root, FAKE_ERROR_TEXT=err)
                self.assertEqual(r.returncode, 4, (root, err, r.stdout + r.stderr))
                self.assertIn("cannot list the agent folders", r.stdout)

    def test_hom2277_a1_transient_agent_list_error_exits_2(self):
        """HOM-2277 A1: a passing API error of the agent list is exit 2 with the text of gh, which
        merge-guard retries on its next tick; nothing is merged."""
        with mock.patch.object(sys, "path", [str(HERE.parents[1] / "merge-guard/kod"), *sys.path]):
            from merge_guard.executor import github_api_transient
        def class_b():
            self.class_b("title: Homelab\n")
        for setup in (class_b, self.renovate):
            for root in (".ai/modules", ".ai/platform/services"):
                for err in ("gh: Server Error (HTTP 502)", "gh: Too Many Requests (HTTP 429)",
                            "gh: API rate limit exceeded for user ID 1. (HTTP 403)",
                            'Get "https://api.github.com/": dial tcp: i/o timeout'):
                    setup()
                    self.content(BASE, ".ai/modules/other/agent/agent.yaml", "name: other\n")
                    r = self.run_am(FAKE_LIST_ERROR=root, FAKE_ERROR_TEXT=err)
                    self.assertEqual(r.returncode, 2, (root, err, r.stdout + r.stderr))
                    self.assertIn(err, r.stderr)
                    self.assertTrue(github_api_transient(r.returncode, r.stderr), r.stderr)
                    self.assertEqual(self.log()[-1]["result"], "error")
                    self.assertFalse((self.tmp / "merged").exists())

    def test_hom1110_a2_both_roots_missing_refuses(self):
        # a bad ref answers 404 too: nothing listed proves nothing
        self.class_b("title: Homelab\n")
        shutil.rmtree(self.tmp / "contents" / BASE / ".ai")
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("cannot list the agent folders", r.stdout)

    def test_hom1110_a3_module_named_unlike_the_stack_covers_it(self):
        self.modules_only("panel")
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hom1110_a4_platform_service_file_covers_without_old_folders(self):
        self.class_b("title: Homelab\n")
        self.content(BASE, ".ai/platform/services/homepage/agent/agent.yaml",
                     "name: homepage\nwrite_paths: [deploy/homepage/**]\n")
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hom1110_b5_failed_module_read_never_revives_the_platform_folder(self):
        """A failed fetch of the module file is not a missing file: the platform folder, which
        would cover the path, must not be read instead (HOM-991 B5)."""
        self.class_b("title: Homelab\n")
        self.content(BASE, ".ai/modules/homepage/agent/agent.yaml",
                     "name: homepage\nwrite_paths: [docs/homepage.md]\n")
        for err in ("gh: Resource not accessible by integration (HTTP 403)",  # HOM-2284 A2
                    "gh: Bad credentials (HTTP 401)", "gh: something else"):
            r = self.run_am("--check", FAKE_FILE_ERROR=".ai/modules/homepage/agent/agent.yaml",
                            FAKE_ERROR_TEXT=err)
            self.assertEqual(r.returncode, 4, (err, r.stdout + r.stderr))
            self.assertIn("cannot read .ai/modules/homepage/agent/agent.yaml", r.stdout)

    def test_hom2284_a1_transient_base_file_error_exits_2(self):
        """HOM-2284 A1: a passing API error of one file read at the base by K1-K3 is exit 2 with
        the text of gh, which merge-guard retries on its next tick; nothing is merged."""
        with mock.patch.object(sys, "path", [str(HERE.parents[1] / "merge-guard/kod"), *sys.path]):
            from merge_guard.executor import github_api_transient
        def class_b():
            self.class_b("title: Homelab\n")
        for setup in (class_b, self.renovate):
            for path in (".ai/modules/homepage/agent/agent.yaml", ".github/CODEOWNERS",
                         ".ai/platform/engine/checks/kod/check_secrets.py"):
                # a network error of gh names the whole URL first: the cause is past 150 characters
                url = "https://api.github.com/repos/o/r/contents/%s?ref=%s" % (path, BASE)
                for err in ("gh: Server Error (HTTP 502)",
                            'Get "%s": dial tcp: lookup api.github.com on 192.168.51.13:53: '
                            'read udp 192.168.51.15:40000: i/o timeout' % url):
                    setup()
                    self.content(BASE, ".ai/modules/homepage/agent/agent.yaml", "name: homepage\n")
                    r = self.run_am(FAKE_FILE_ERROR=path, FAKE_ERROR_TEXT=err)
                    self.assertEqual(r.returncode, 2, (path, err, r.stdout + r.stderr))
                    self.assertIn(err, r.stderr)
                    self.assertTrue(github_api_transient(r.returncode, r.stderr), r.stderr)
                    self.assertEqual(self.log()[-1]["result"], "error")
                    self.assertFalse((self.tmp / "merged").exists())

    def test_hom1110_b5_missing_module_file_still_falls_back_to_the_platform_folder(self):
        self.class_b("title: Homelab\n")  # no module file at all: the platform folder covers
        self.assertEqual(self.run_am("--check").returncode, 0)

    def test_hom1137_old_only_agent_does_not_cover(self):
        """HOM-1137: the old service folder is not read, so it covers no class B path."""
        self.class_b("title: Homelab\n")
        shutil.rmtree(self.tmp / "contents" / BASE / ".ai/platform/services")
        self.content(BASE, ".ai/modules/other/agent/agent.yaml", "name: other\n")
        self.content(BASE, ".ai/stary/services/homepage/agent.yaml",  # an unread old folder (HOM-1457)
                     "name: homepage\nwrite_paths: [deploy/homepage/**, docs/homepage.md]\n")
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("K3 no agent has deploy/homepage/config/settings.yaml", r.stdout)

    def test_hom1137_class_a_module_file_beside_an_old_folder_is_merged(self):
        """HOM-1137: no module file check for class A any more (HOM-991 B3 needed it for MIGRATED)."""
        self.fixture(files=[[mod(".ai/modules/homepage/agent/agent.yaml", "added",
                                 patch="@@ -0,0 +1 @@\n+name: homepage\n")]])
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hom1110_b5_module_file_beside_a_platform_only_agent_is_merged(self):
        """After T7 a platform-only component has no old folder: its module file is no finding."""
        self.content(BASE, ".ai/platform/services/homepage/agent/agent.yaml", "name: homepage\n")
        self.fixture(files=[[mod(".ai/modules/homepage/agent/agent.yaml", "added",
                                 patch="@@ -0,0 +1 @@\n+name: homepage\n")]])
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hom1110_b3_class_a_module_file_of_a_new_module_is_merged(self):
        self.fixture(files=[[mod(".ai/modules/newone/agent/agent.yaml", "added",
                                 patch="@@ -0,0 +1 @@\n+name: newone\n")]])
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hom1083_a1_class_b_needs_the_second_review_passed(self):
        """HOM-1083 A1 (owner decision 2026-12-05, replaces D2 of HOM-866): a class B head with
        no pr-review-b run, a running one or a failed one is refused; the first review too."""
        for runs in ([review_run()],
                      [review_run(), review_run(workflow="pr-review-b", rid="r2",
                                                status="running", verdict="pending")],
                      [review_run(), review_run(workflow="pr-review-b", rid="r2",
                                                status="failed", verdict="failed")]):
            self.class_b("title: Homelab\n")
            self.fixture(runs=runs)
            r = self.run_am()
            self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
            self.assertIn("pr-review-b", r.stdout)
            self.assertFalse((self.tmp / "merged").exists())
        self.fixture(runs=[review_run(workflow="pr-review-b", rid="r2")])
        self.assertEqual(self.run_am("--check").returncode, 4)

    def test_hom1083_a2_class_b_rechecks_the_review_statuses_before_the_merge(self):
        """HOM-1083 A2: both runs passed, but a FAIL of the second review was published as the
        commit status after that; automerge reads the statuses right before the merge."""
        at = "2026-11-08T1%d:00:00Z"
        for b in ([dict(state="success", created_at=at % 0), dict(state="failure", created_at=at % 1)],
                  [dict(state="pending", created_at=at % 1)], [], None):
            self.class_b("title: Homelab\n")
            sts = [{"context": "Orca review", "state": "success", "created_at": at % 0}]
            sts += [dict(x, context="Orca review B") for x in b or ()]
            self.fixture(statuses=sts if b is not None else "not a list")
            r = self.run_am()
            self.assertEqual(r.returncode, 4, (b, r.stdout + r.stderr))
            self.assertIn("Orca review B", r.stdout + r.stderr)
            self.assertFalse((self.tmp / "merged").exists(), b)
        (self.tmp / "statuses.json").unlink()
        self.assertEqual(self.run_am().returncode, 0)

    def test_hom1620_a1_only_the_orca_review_statuses_count(self):
        at = "2026-11-08T1%d:00:00Z"
        real = am.call
        def st(*rows):
            return [{"context": c, "state": x, "created_at": at % i} for c, x, i in rows]
        old = "Cez" + "ar review"  # the pre-HOM-1620 name, built from parts for the A3 check
        try:
            for sts, want in (
                    (st(("Orca review", "success", 0), ("Orca review B", "success", 0)), []),
                    (st(("Orca review", "success", 0), ("Orca review B", "success", 1),
                        ("Orca review B", "pending", 2)), ["status Orca review B of aaaaaaa is pending"]),
                    (st((old, "success", 0), (old + " B", "success", 0)),
                     ["status Orca review of aaaaaaa is missing", "status Orca review B of aaaaaaa is missing"]),
                    (st(("Orca review B", "success", 0)), ["status Orca review of aaaaaaa is missing"])):
                am.call = lambda argv, s=sts: subprocess.CompletedProcess(argv, 0, json.dumps(s), "")
                self.assertEqual(am.status_reasons(SHA), want, sts)
        finally:
            am.call = real

    def test_hom1251_a2_b_dismissed_only_by_the_root_line_of_the_head(self):
        f = Path(_mkdtemp()) / "rundy"
        f.write_text("87 2 HOM-1\n87 B %s HOM-1251 panel x\n88 B %s\n" % (SHA, OLD))
        f.chmod(0o644)
        me = os.getuid()
        self.assertTrue(am.b_dismissed_for(87, SHA, f, owner=me))
        self.assertFalse(am.b_dismissed_for(87, OLD, f, owner=me))  # A3: another head
        self.assertFalse(am.b_dismissed_for(88, OLD, f, owner=me))  # no HOM-xx
        self.assertFalse(am.b_dismissed_for(87, SHA, f, owner=me + 1))  # not the owner's file
        f.chmod(0o664)
        self.assertFalse(am.b_dismissed_for(87, SHA, f, owner=me))
        self.assertFalse(am.b_dismissed_for(87, SHA, f.with_name("missing"), owner=me))

    def test_hom1251_a1_a4_dismissal_passes_a_finished_b_fail_only(self):
        k = ["cannot list the agent folders at the base for the write_paths check"]  # K1–K3 stay

        def reasons(run, dismissed=True):
            return am.second_reasons([run], 87, SHA, [], None, None, dismissed=dismissed)[0]

        fail = b_fail_run()
        self.assertEqual(reasons(fail), k)
        tail = fail["steps"][-1]["outputs"]["output"]
        self.assertEqual(reasons(b_fail_run(review=tail + "Exit yes\n")), k)
        self.assertEqual(reasons(b_fail_run(review=tail.replace("PR: #87\n", "PR: #87  \n"))), k)
        self.assertIn("pr-review-b", reasons(fail, dismissed=False)[0])  # no TOTP line

        def step(i, **over):
            run = b_fail_run()
            run["steps"][i].update(over)
            return run

        def walk(*ids):
            return {"graphState": {"taken": list(ids)}}

        w = am.B_WALK
        bad = {
            "running": b_fail_run(status="running"),
            "done": b_fail_run(status="done", end="ok"),
            "run error (timeout)": b_fail_run(error="timeout"),
            "review failed": b_fail_run(**walk(w[0], w[1], "review.failed->failed")),
            "kontrole failed": b_fail_run(**walk(*w[:4], "kontrole.fail->failed")),
            "no walk": b_fail_run(graphState={}),
            "no steps": b_fail_run(steps=None),
            "steps as text": b_fail_run(steps="[]"),
            "review step": step(1, status="failed"),
            "kontrole exit": step(3, outputs={"exitCode": 124, "output": ""}),
            "verdict timeout": step(4, outputs={"exitCode": 124, "output": tail}),
            "no verdict output": step(4, outputs={"exitCode": 1}),
            "empty verdict": b_fail_run(review=""),
            "no review file": b_fail_run(review="No x: the review step did not record a verdict.\n"),
            "truncated head": b_fail_run(review=tail.split("\n", 2)[2]),
            "truncated end": b_fail_run(review=tail.replace("VERDICT: fail\n", "VERD")),
            "guard message": b_fail_run(review=tail + "The reviewer changed repo files.\n"),
            "two verdicts": b_fail_run(review=tail.replace("## Fixes", "VERDICT: pass\n## Fixes")),
            "no FAIL row": b_fail_run(review=tail.replace("| FAIL |", "| PASS |")),
            "unread chunk": b_fail_run(review=tail.replace("| B3 |", "| S3 | FAIL | unread |\n| B3 |")),
            "review of another head": b_fail_run(review=tail.replace(SHA, OLD)),
            "review of another PR": b_fail_run(review=tail.replace("PR: #87", "PR: #88")),
        }
        for name, run in bad.items():
            out = reasons(run)
            self.assertTrue(any("pr-review-b" in x for x in out), name)
        self.assertIn("no pr-review-b", am.second_reasons([], 87, SHA, [], None, None, dismissed=True)[0][0])
        f = Path(_mkdtemp()) / "rundy"  # the owner's line of an older head dismisses nothing
        f.write_text("87 B %s HOM-1251\n" % OLD)
        f.chmod(0o644)
        self.assertIn("pr-review-b", reasons(fail, am.b_dismissed_for(87, SHA, f, owner=os.getuid()))[0])
        at = "2026-11-08T1%d:00:00Z"
        real = am.call
        try:
            for b, want in (("failure", []), ("pending", ["status Orca review B of aaaaaaa is pending"])):
                sts = [{"context": "Orca review", "state": "success", "created_at": at % 0},
                       {"context": "Orca review B", "state": b, "created_at": at % 1}]
                am.call = lambda argv, s=sts: subprocess.CompletedProcess(argv, 0, json.dumps(s), "")
                self.assertEqual(am.status_reasons(SHA, dismissed=True), want)
                self.assertTrue(am.status_reasons(SHA))
            sts[0]["state"] = "failure"  # A4: never the first review
            self.assertTrue(am.status_reasons(SHA, dismissed=True))
        finally:
            am.call = real

    def test_hom1251_a2_an_agents_own_file_dismisses_nothing(self):
        self.class_b("title: Homelab\n")
        self.fixture(runs=[review_run(), review_run(workflow="pr-review-b", rid="r2", verdict="failed")])
        mine = self.tmp / "rundy"
        mine.write_text("87 B %s HOM-1251\n" % SHA)
        mine.chmod(0o644)
        r = self.run_am(AUTOMERGE_ROUNDS_FILE=str(mine))  # not root's: no dismissal
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("pr-review-b", r.stdout)
        self.assertIs(self.log()[-1]["review_b_dismissed"], False)

    def test_class_b_secret_in_added_line(self):
        self.class_b("title: Homelab\n", patch="@@ -0,0 +1 @@\n+token: ghp_" + "A1b2" * 10 + "\n")
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("second review check K2 github-token", r.stdout)
        self.assertNotIn("A1b2A1b2", r.stdout)  # redacted

    def test_class_b_outside_write_paths(self):
        self.class_b("title: Homelab\n", extra=[mod("deploy/jellyfin/config/x.yaml")])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("K3 no agent has deploy/jellyfin/config/x.yaml", r.stdout)
        self.assertNotIn("K3 no agent has deploy/homepage", r.stdout)

    def test_class_b_base_rules_unreadable(self):
        self.class_b("title: Homelab\n")
        (self.tmp / "contents" / BASE / ".github" / "CODEOWNERS").unlink()
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("K1 cannot read .github/CODEOWNERS", r.stdout)

    def test_class_b_refusal_end_to_end(self):
        name = "deploy/navidrome/ts-config/serve.json"
        self.fixture(files=[[mod(name), mod("deploy/navidrome/README.md")]])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("(the owner merges): " + name, r.stdout)
        self.assertFalse((self.tmp / "merged").exists())

    def test_stale_review_refused(self):
        self.fixture(runs=[review_run(sha=OLD)])
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("no pr-review run in the Orca registry", r.stdout)

    def test_draft_refused(self):
        pr = json.loads((self.tmp / "pr.json").read_text())
        self.fixture(pr={**pr, "isDraft": True})
        self.assertEqual(self.run_am().returncode, 4)

    def orca(self, run):
        (self.tmp / "orca-runs" / (run["id"] + ".json")).write_text(json.dumps(run))

    def test_orca_review_passes(self):
        """HOM-659: a passed Orca pr-review run of the head is enough."""
        self.fixture(runs=[])
        self.orca({**review_run(), "id": "0123456789ab"})
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log()[-1]["review_run"], "0123456789ab")

    def test_newest_run_decides(self):
        failed = {**review_run(), "id": "0123456789ab", "createdAt": "2099-01-01T00:00:00Z",
                  "status": "failed", "graphState": {"taken": ["verdict.fail->failed"]}}
        self.orca(failed)
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("Orca review 01234567 did not pass", r.stdout)

    def test_registry_missing_is_error(self):
        """HOM-1276: with the old engine's source gone, an unreadable Orca registry stops the merge."""
        r = self.run_am(ORCA_RUNS_DIR=str(self.tmp / "missing"), ORCA_REJESTR_CONF=str(self.tmp / "none"))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("Orca run registry", r.stdout + r.stderr)

    def test_missing_review_refused(self):
        self.fixture(runs=[])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("no pr-review run", r.stdout)

    def test_docs_only_merges_without_a_review(self):  # HOM-866 A1 (owner D5)
        self.fixture(runs=[], files=[[mod(".ai/platform/standards/handoff/README.md"), mod(".ai/okf/pr-review.md")]])
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["review_run"], "docs-only")

    def test_docs_only_waits_for_or_obeys_its_review(self):  # HOM-1610 A1
        docs = [[mod(".ai/okf/pr-review.md")]]
        cases = [("running", [], 4), ("failed", ["start->review", "verdict.fail->failed"], 4),
                 ("done", ["start->review", "verdict.pass->done"], 0),
                 ("failed", ["start->checkout", "checkout.pass->checks", "checks.fail->failed"], 4),  # S2
                 ("failed", ["start->checkout", "checkout.fail->failed"], 0),  # crashed before a verdict
                 ("cancelled", ["start->checkout"], 0),
                 ("cancelled", ["start->checkout", "checkout.pass->checks", "checks.pass->weryfikatory"], 0)]
        for status, taken, rc in cases:
            with self.subTest(status=status, taken=taken):
                self.fixture(runs=[], files=docs)
                (self.tmp / "merged").unlink(missing_ok=True)
                self.orca({**review_run(status=status), "id": "0123456789ab", "graphState": {"taken": taken}})
                r = self.run_am()
                self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
                self.assertEqual(self.log()[-1]["review_run"], "docs-only")

    def test_docs_only_newest_review_decides(self):  # HOM-1610 A1
        self.fixture(runs=[], files=[[mod(".ai/okf/pr-review.md")]])
        self.orca({**review_run(status="failed"), "id": "0123456789ab", "graphState": {"taken": ["verdict.fail->failed"]}})
        self.orca({**review_run(created="2026-11-09T10:00:00Z"), "id": "1123456789ab",
                   "graphState": {"taken": ["verdict.pass->ok"]}})
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_readme_outside_class_a_needs_a_review(self):  # HOM-1874 A2
        self.fixture(runs=[], files=[[mod(".ai/platform/engine/pr-flow/kod/README.md")]])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("no pr-review run", r.stdout)

    def eval_pr(self, main=()):
        """A class B PR that changes an Orca workflow, with both reviews passed; `main`: the files
        main changed since the PR branched, one commit each."""
        self.fixture(files=[[mod(".ai/orca/workflows/x.yaml")]],
                     runs=[review_run(), {**review_run(workflow="pr-review-b"), "id": "b" * 8}])
        self.content("main", ".ai/verifiability-matrix.json", MATRIX_TEXT)
        self.content("main", ".ai/orca/workflows/agent-eval-rfc.yaml", WF_TEXT)
        (self.tmp / "compare.json").write_text(json.dumps({"ahead_by": len(main), "files": list(main)}))

    def eval_refusals(self, **env):
        r = self.run_am("--check", **env)
        return [l for l in r.stdout.splitlines() if "agent-eval-rfc" in l or "origin/main" in l]

    def test_model_prompt_pr_needs_a_passed_eval(self):
        self.eval_pr()
        [line] = self.eval_refusals()
        self.assertIn("no agent-eval-rfc result", line)
        self.orca(eval_run())
        self.assertEqual(self.eval_refusals(), [])
        self.assertEqual(self.log()[-1]["eval_run"], "aaaaaaaaaaaa")

    def test_model_prompt_pr_behind_main_refused(self):
        self.eval_pr(main=[mod("docs/x.md"), mod("CLAUDE.md")])
        self.orca(eval_run())
        [line] = self.eval_refusals()
        self.assertIn("does not contain origin/main", line)

    def test_hom791_a1_main_moved_by_harmless_files_keeps_the_eval(self):
        """A passed eval of the head holds while main changes only files outside model-prompt."""
        self.eval_pr(main=[mod("docs/x.md"), {**mod("docs/z.md"), "status": "renamed",
                                              "previous_filename": "docs/y.md"}])
        self.orca(eval_run())
        self.assertEqual(self.eval_refusals(), [])
        self.assertEqual(self.log()[-1]["eval_run"], "aaaaaaaaaaaa")

    def test_hom791_a2_main_moved_by_a_prompt_or_eval_file_needs_a_new_eval(self):
        """Also fail closed: a list GitHub cut at 300 files, an empty or malformed one."""
        renamed = {**mod("docs/x.md"), "status": "renamed"}
        for name, main in (
                ("prompt", [mod(".claude/settings.json")]),
                ("eval", [mod("docs/x.md"), mod(".ai/platform/engine/agent-eval/kod/grade.py")]),
                ("renamed away", [{**renamed, "previous_filename": "CLAUDE.md"}]),
                ("rename without its old name", [renamed]),
                ("no file name", [{"status": "modified"}]),
                ("not an object", ["docs/x.md"]),
                ("cut list", [mod("docs/%d.md" % i) for i in range(300)])):
            with self.subTest(name):
                self.eval_pr(main=main)
                self.orca(eval_run())
                [line] = self.eval_refusals()
                self.assertIn("does not contain origin/main (%d commit(s) behind)" % len(main), line)

    def test_hom791_a2_unreadable_comparison_with_main_refuses(self):
        self.eval_pr()
        self.orca(eval_run())
        for text in ("", "x", "[]", "{}", '{"ahead_by": null, "files": []}',
                     '{"ahead_by": true, "files": []}', '{"ahead_by": "0", "files": []}'):
            with self.subTest(text):
                (self.tmp / "compare.json").write_text(text)
                [line] = self.eval_refusals()
                self.assertIn("cannot tell whether head", line)
        for text in ('{"ahead_by": 2, "files": []}', '{"ahead_by": 2, "files": null}'):
            with self.subTest(text):
                (self.tmp / "compare.json").write_text(text)
                [line] = self.eval_refusals()
                self.assertIn("does not contain origin/main", line)

    def test_hom791_a3_eval_of_an_older_head_does_not_count(self):
        self.eval_pr(main=[mod("docs/x.md")])
        self.orca(eval_run(sha="c" * 40))
        [line] = self.eval_refusals()
        self.assertIn("does not contain origin/main", line)

    def test_hom791_failed_eval_still_refuses_when_main_moved(self):
        self.eval_pr(main=[mod("docs/x.md")])
        self.orca(eval_run(fail=["literowka"]))
        [line] = self.eval_refusals()
        self.assertIn("does not contain origin/main", line)

    def test_unreadable_matrix_refuses(self):
        (self.tmp / "contents" / "main" / ".ai/verifiability-matrix.json").unlink(missing_ok=True)
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("cannot tell from the matrix on main", r.stdout)

    # ---------- HOM-1185: Renovate PRs ----------
    def renovate(self, labels=(), statuses=None, klasa="B", **pr):
        """A Renovate PR: no `Closes HOM-xx`, no review run; statuses of the head."""
        if klasa == "B":
            self.class_b("title: Homelab\n", extra=(mod("deploy/homepage/docker-compose.yml"),))
        self.fixture(runs=[], pr={"number": 87, "state": "OPEN", "isDraft": False,
                                   "body": "This PR contains the following updates:",
                                   "headRefName": "renovate/homepage", "headRefOid": SHA,
                                   "baseRefOid": BASE, "author": {"login": "app/renovate"},
                                   "labels": [{"name": n} for n in labels],
                                   "mergeable": "MERGEABLE", **pr},
                     statuses=[{"context": "renovate/stability-days", "state": "success",
                                "created_at": "2026-12-07T10:00:00Z"}]
                     if statuses is None else statuses)

    def refused(self, *why):
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        for w in why:
            self.assertIn(w, r.stdout)
        self.assertFalse((self.tmp / "merged").exists())
        return r

    def test_hom1185_renovate_b_merges_without_closes_and_review(self):
        self.renovate()
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--match-head-commit " + SHA, (self.tmp / "merged").read_text())
        self.assertIn("--squash", (self.tmp / "merged").read_text())
        self.assertIn("Renovate PR #87", r.stdout)
        self.assertEqual((self.log()[-1]["result"], self.log()[-1]["class"]), ("merged", "B"))
        [z] = ledger(self.tmp / "zdarzenia.jsonl")
        self.assertEqual((z["type"], z["issue"]), ("PR_MERGED", None))

    def test_hom1185_renovate_a_merges(self):
        self.renovate(klasa="A")
        self.fixture(files=[[mod(".ai/platform/standards/updates/kod/README.md")]])
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_hom1185_renovate_rest_author_counts(self):
        self.renovate(author={"login": "renovate[bot]"})
        self.assertEqual(self.run_am().returncode, 0)

    def test_hom1185_renovate_class_c_refused(self):
        self.renovate()
        self.fixture(files=[[mod(".ai/platform/engine/claude-code/kod/README.md")]])
        self.refused("class C (owner only): .ai/platform/engine/claude-code/kod/README.md")

    def test_hom1185_renovate_red_or_pending_status_refused(self):
        for state, desc in (("failure", "failure"), ("error", "error"), ("pending", "pending")):
            self.renovate(statuses=[{"context": "renovate/stability-days", "state": state,
                                     "created_at": "2026-12-07T10:00:00Z"}])
            self.refused("status renovate/stability-days is " + desc)

    def test_hom1185_renovate_newest_status_counts_and_merge_guard_is_ignored(self):
        self.renovate(statuses=[
            {"context": "renovate/stability-days", "state": "success",
             "created_at": "2026-12-07T11:00:00Z"},
            {"context": "merge-guard", "state": "pending", "created_at": "2026-12-07T11:00:00Z"},
            {"context": "renovate/stability-days", "state": "pending",
             "created_at": "2026-12-07T10:00:00Z"}])
        self.assertEqual(self.run_am().returncode, 0)

    def test_hom1185_renovate_jev(self):
        self.renovate(labels=("automerge",))
        self.refused("no status jev/informacje-o-wydaniu yet")
        self.renovate(labels=("automerge",), statuses=[
            {"context": "jev/informacje-o-wydaniu", "state": "failure",
             "description": "Jev 0.76", "created_at": "2026-12-07T10:00:00Z"}])
        self.refused("status jev/informacje-o-wydaniu is failure (Jev 0.76)")
        self.renovate(labels=("automerge",), statuses=[
            {"context": "jev/informacje-o-wydaniu", "state": "success",
             "created_at": "2026-12-07T10:00:00Z"}])
        self.assertEqual(self.run_am().returncode, 0)

    def test_hom1185_renovate_gates(self):
        for kw, why in ((dict(labels=("hold",)), "label `hold`"),
                        (dict(labels=("wip",)), "label `wip`"),
                        (dict(isDraft=True), "PR is a draft"),
                        (dict(mergeable="CONFLICTING"), "PR conflicts with main")):
            self.renovate(**kw)
            self.refused(why)

    def test_hom1185_renovate_unread_statuses_refused(self):
        self.renovate()
        (self.tmp / "statuses.json").write_text("not json")
        self.refused("cannot read the commit statuses of the head")

    def test_hom1185_renovate_b_keeps_k1_to_k3(self):
        self.renovate()
        self.fixture(files=[[mod("deploy/homepage/docker-compose.yml"),
                             mod("deploy/jellyfin/docker-compose.yml",
                                 patch="@@ -0,0 +1 @@\n+token: ghp_" + "A1b2" * 10 + "\n")]])
        self.refused("second review check K2 github-token",
                     "K3 no agent has deploy/jellyfin/docker-compose.yml")

    def test_hom1185_renovate_kill_switch(self):
        self.renovate()
        (self.tmp / "disabled").touch()
        self.assertEqual(self.run_am().returncode, 3)
        self.assertFalse((self.tmp / "merged").exists())

    def test_kill_switch(self):
        (self.tmp / "disabled").touch()
        r = self.run_am()
        self.assertEqual(r.returncode, 3)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["result"], "disabled")

    def test_merge_failure_reported(self):
        r = self.run_am(FAKE_MERGE_RC="1")
        self.assertEqual(r.returncode, 5)
        self.assertEqual(self.log()[-1]["result"], "merge-failed")


class LedgerHelperTest(unittest.TestCase):
    def test_event_goes_through_the_shared_helper(self):
        # HOM-1456 A2
        calls, real = [], am.emisja.dodaj
        am.emisja.dodaj = lambda *a: calls.append(a)
        self.addCleanup(setattr, am.emisja, "dodaj", real)
        am.zdarzenie("PR_MERGED", "HOM-1", "s1", przyczyna="e1", pr=5)
        self.assertEqual(calls, [(am.ZDARZENIE, "automerge", "PR_MERGED", {"pr": 5}, "HOM-1", "s1", "e1")])


if __name__ == "__main__":
    unittest.main()
