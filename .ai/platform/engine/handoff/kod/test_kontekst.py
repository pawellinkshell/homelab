#!/usr/bin/env python3
"""Tests for .ai/platform/engine/handoff/kod/kontekst (HOM-381): Bounded Context of a task."""
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


PATH = Path(__file__).resolve().with_name("kontekst")


def load():
    loader = SourceFileLoader("kontekst", str(PATH))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("kontekst", loader))
    loader.exec_module(mod)
    return mod


# HOM-2023: fixture memory, both files at the cap; never the live one in ~/.claude (set before load, CLI tests inherit it)
MEMORY = Path(_mkdtemp())
for _name in ("base.md", "paperless.md"):
    (MEMORY / _name).write_text(f"fixture: {_name} " + "y" * 2000)
os.environ["KONTEKST_MEMORY_DIR"] = str(MEMORY)
K = load()
CARETAKER = ".ai/platform/standards/agent-factory/CARETAKER.md"


class KontekstTest(unittest.TestCase):
    def test_mapping_points_at_existing_folders(self):
        # the one mapping file must name only real agents and domain files
        m = K.mapping()
        self.assertIn("paperless", m)
        for label, entry in m.items():
            self.assertEqual(label, label.lower(), label)
            if entry.get("service"):
                self.assertIsNotNone(K.agent_file(entry["service"]), label)
            else:
                self.assertTrue((K.REPO / f".ai/domains/{entry['domain']}/domena.yaml").is_file(), label)

    def test_every_agent_lists_mcp_and_existing_context(self):
        for name in K.agent_names():
            a = K.agent(name)
            self.assertIsInstance(a.get("mcp"), list, name)
            for f in (a.get("context") or []) + (a.get("reference") or []):
                self.assertTrue((K.REPO / f).is_file(), f"{name}: {f}")

    def test_targets_from_labels_and_field(self):
        self.assertEqual(K.targets(["Obszar/paperless"]), [("paperless", "service", "paperless")])
        self.assertEqual(K.targets([], "x\n**Obszar:** backup\n"),
                         [("backup", "service", "nightly-backup")])
        self.assertEqual(K.targets(["Smart-Home"], "Obszar: smart-home"),
                         [("smart-home", "domain", "home")])  # dedup, case-insensitive
        self.assertEqual(K.targets(["dokumenty", "Bug"], "obszar w tekście: backup"), [])

    def test_targets_from_paths(self):
        # HOM-513: no label or Obszar line → one agent whose write_paths cover the named paths
        self.assertEqual(K.targets([], "Fix `.ai/modules/paperless/kod/compose.yaml` timeouts"),
                         [("paths", "service", "paperless")])
        self.assertEqual(K.targets([], "see .ai/modules/paperless/kod/ and docs/dokumenty.md."),
                         [("paths", "service", "paperless")])
        # several agents → no guess, path_agents lists them
        text = ".ai/modules/paperless/kod/x and .ai/modules/firefly/kod/y"
        self.assertEqual(K.targets([], text), [])
        self.assertEqual(K.path_agents(text), ["firefly", "paperless"])
        # a mapped label wins over paths; an unmapped one leaves the fallback on
        self.assertEqual(K.targets(["Obszar/backup"], ".ai/modules/paperless/kod/x"),
                         [("backup", "service", "nightly-backup")])
        self.assertEqual(K.targets(["Obszar/dokumenty"], ".ai/modules/paperless/kod/x"),
                         [("paths", "service", "paperless")])
        self.assertEqual(K.name_agents("usługi krytyczne i poczta"), [])
        self.assertEqual(K.targets([], "no paths here"), [])
        # no path → agent name as a whole word; paths win over names
        self.assertEqual(K.targets([], "Daty Paperless są złe"), [("paths", "service", "paperless")])
        self.assertEqual(K.targets([], "Paperless i Firefly"), [])
        self.assertEqual(K.targets([], "Paperless: .ai/modules/firefly/kod/x"), [("paths", "service", "firefly")])
        self.assertEqual(K.name_agents("paperless-ngx homelab.home"), [])
        self.assertEqual(K.task_text({"title": "T", "description": None}), "T\n")
        self.assertIn("paths or names in the task → service `paperless`", K.build(K.targets([], ".ai/modules/paperless/kod/a")))

    def test_module_agent_without_old_folder(self):  # HOM-928 A1, live data: spliit is a module only
        self.assertTrue((K.REPO / ".ai/modules/spliit/agent/agent.yaml").is_file())
        self.assertIn("spliit", K.agent_names())
        self.assertEqual(K.targets([], "Spliit: rozliczenie z partnerem"), [("paths", "service", "spliit")])
        # module wins: firefly's old folder listed the spliit stack, its module file does not
        self.assertEqual(K.path_agents("fix .ai/modules/spliit/kod/nginx.conf"), ["spliit"])
        b = K.build(K.targets([], "fix .ai/modules/spliit/kod/nginx.conf"))
        self.assertIn("--- .ai/modules/spliit/card.md ---", b)
        self.assertIn(f"--- {CARETAKER} ---", b)  # HOM-2003
        self.assertNotIn("--- .ai/domains/", b)
        self.assertIn("- Write only: .ai/modules/spliit/kod/**, .ai/modules/spliit/**.", b)
        self.assertIn("\nService `spliit`.\n", b)  # a module does not name its domain (HOM-2008)

    def test_unit_agent(self):  # HOM-1794 A2: agent/ next to an engine or compute card
        root = Path(_mkdtemp())
        for rel, text in {".ai/platform/engine/bramka/agent/agent.yaml": "service: bramka\nmcp: []\n",
                          ".ai/infra/compute/docker/agent/agent.yaml": "service: docker\nmcp: []\n",
                          ".ai/infra/compute/docker/agent/invariants.yaml":
                              "service: docker\ninvariants:\n  - id: one-host\n    why: only 101\n"}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        K._miniyaml()
        old = K.REPO
        K.REPO = root
        try:
            self.assertEqual(K.agent_names(), ["bramka", "docker"])
            self.assertEqual(K.agent_file("bramka"), ".ai/platform/engine/bramka/agent/agent.yaml")
            self.assertEqual(K.service_folder("docker"), ".ai/infra/compute/docker")
            self.assertIn("- one-host: only 101 (checked by run_checks.py)", K._invariants("docker"))
        finally:
            K.REPO = old

    def test_platform_agent_without_old_folder(self):  # HOM-1127 A1: a tree after T7
        root = Path(_mkdtemp())
        files = {
            ".ai/platform/services/homepage/agent/agent.yaml":
                "service: homepage\ndomain: platform\nmcp: []\ncontext:\n  - .ai/platform/services/homepage/card.md\n"
                "write_paths: [deploy/homepage/**]\n",
            ".ai/platform/services/homepage/card.md": "x\n",
            ".ai/platform/services/homepage/agent/invariants.yaml":  # HOM-1137 A1
                "service: homepage\ninvariants:\n  - id: ports-on-host-ip\n    why: only .26\n",
            ".ai/modules/spliit/agent/agent.yaml": "service: spliit\nmcp: []\nwrite_paths: [deploy/spliit/**]\n",
        }
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        K._miniyaml()
        old = K.REPO
        K.REPO = root
        try:
            self.assertEqual(K.agent_names(), ["homepage", "spliit"])
            self.assertEqual(K.agent_file("homepage"), ".ai/platform/services/homepage/agent/agent.yaml")
            self.assertEqual(K.path_agents("fix deploy/homepage/services.yaml"), ["homepage"])
            block = K.build([("homepage", "service", "homepage")], memory=False)
            self.assertIn("--- .ai/platform/services/homepage/card.md ---", block)
            self.assertIn("- ports-on-host-ip: only .26", block)  # HOM-1137 A1
        finally:
            K.REPO = old

    def test_host_agents_outside_old_folder(self):  # HOM-1137 A2
        for name in ("adguard", "pbs", "pve", "router"):
            self.assertIn(name, K.agent_names())
            self.assertEqual(K.agent_dir(name), f".ai/platform/services/{name}/agent", name)
        self.assertEqual(K.agent_dir("docker"), ".ai/infra/compute/docker/agent")  # HOM-1794

    def test_module_wins_over_old_folder(self):  # HOM-928 A2: one source, the module file
        for m in ("firefly", "paperless"):
            self.assertEqual(K.agent_file(m), f".ai/modules/{m}/agent/agent.yaml")
            self.assertIn(f".ai/modules/{m}/**", K.agent(m)["write_paths"])
        # HOM-1137: no agent resolves to the old service folder any more
        self.assertEqual([n for n in K.agent_names() if not K.agent_file(n).startswith((".ai/modules/", ".ai/platform/", ".ai/infra/compute/"))], [])
        self.assertIsNone(K.agent_file("nie-ma-takiego"))
        self.assertEqual(K.agent_names().count("paperless"), 1)
        b = K.build(K.targets(["paperless"]))
        self.assertIn("--- .ai/modules/paperless/card.md ---", b)
        self.assertIn("  - barcode-dpi: ", b)  # invariants from the module folder

    def test_covers(self):
        self.assertTrue(K._covers("deploy/x/**", "deploy/x"))
        self.assertTrue(K._covers("deploy/x/**", "deploy/x/a/b.py"))
        self.assertFalse(K._covers("deploy/x/**", "deploy/xy/a"))
        self.assertTrue(K._covers("docs/finanse*.md", "docs/finanse-raport.md"))

    def test_labels_of_takes_only_obszar_group(self):
        i = {"labels": {"nodes": [{"name": "paperless", "parent": {"name": "Obszar"}},
                                  {"name": "Bug", "parent": None},
                                  {"name": "x", "parent": {"name": "Typ"}}]}}
        self.assertEqual(K.labels_of(i), ["paperless"])
        self.assertEqual(K.labels_of({}), [])

    def test_service_block(self):
        b = K.build(K.targets(["paperless"]))
        self.assertTrue(b.startswith("Bounded Context (HOM-381): Obszar/paperless → service `paperless`."))
        self.assertIn("do not read the OKF index", b)
        self.assertIn("- Write only: .ai/okf/paperless-terminy.md, .ai/modules/paperless/**", b)
        self.assertIn("- MCP servers: claude_ai_Linear, okf, paperless.", b)
        self.assertIn("  - barcode-dpi: ", b)
        for f in ("modules/paperless/card.md", "modules/paperless/agent/AGENT.md"):  # HOM-928: the module agent.yaml wins
            self.assertIn(f"--- .ai/{f} ---", b)
        ref = next(ln for ln in b.splitlines() if ln.startswith("Reference, read on demand: "))
        for f in ("modules/paperless/generated.md", "modules/paperless/kod/README.md"):  # HOM-1989
            self.assertIn(f".ai/{f}", ref)
            self.assertNotIn(f"--- .ai/{f} ---", b)
        self.assertTrue(b.endswith("--- end of Bounded Context (HOM-381) ---\n"))
        for f in ("base.md", "paperless.md"):  # HOM-2023 A1: the fixture, not the live memory
            self.assertIn(f"fixture: {f} ", b)
        # the limit covers the block without memory, which is capped on its own
        self.assertLess(len(K.build(K.targets(["paperless"]), memory=False)), K.MAX_CHARS)
        self.assertEqual(K.build([]), "")

    def test_agent_memory(self):
        # HOM-514: base.md + <agent>.md, each capped; none for a domain target
        with tempfile.TemporaryDirectory() as d:
            old = K.AGENT_MEMORY_DIR
            K.AGENT_MEMORY_DIR = Path(d)
            try:
                (Path(d) / "base.md").write_text("gh: ~/.local/bin/gh\n")
                (Path(d) / "paperless.md").write_text("x: " + "y" * 2000)
                m = K.memory_part(K.targets(["paperless"]))
                self.assertIn("gh: ~/.local/bin/gh", m)
                self.assertIn("[cut at 1500 bytes: shorten paperless.md]", m)
                self.assertIn(f"`{Path(d) / 'paperless.md'}`", m)
                self.assertIn("[firefly.md: none yet]", K.memory_part(K.targets(["firefly"])))
                self.assertEqual(K.memory_part(K.targets(["smart-home"])), "")
                self.assertIn("--- agent memory (HOM-514) ---", K.build(K.targets(["paperless"])))
                self.assertNotIn("agent memory", K.build(K.targets(["paperless"]), memory=False))
                K.AGENT_MEMORY_DIR = Path(d) / "nonexistent"  # CT 104: no memory dir → no part
                self.assertEqual(K.memory_part(K.targets(["paperless"])), "")
            finally:
                K.AGENT_MEMORY_DIR = old

    def test_size_limit_lists_the_rest(self):
        b = K.build(K.targets(["paperless"]), max_chars=4000)
        self.assertNotIn("--- .ai/modules/paperless/card.md ---", b)
        omitted = b.split("Not included (size limit): ", 1)[1].split("; read them", 1)[0].split(", ")
        self.assertIn(".ai/modules/paperless/card.md", omitted)

    def test_module_block_is_a_leaf(self):  # HOM-1988 A1, A2: every module, live data
        modules = sorted(p.parent.parent.name for p in (K.REPO / ".ai/modules").glob("*/agent/agent.yaml"))
        self.assertTrue(modules)
        for m in modules:
            with self.subTest(module=m):
                b = K.build([(m, "service", m)], memory=False)
                self.assertNotIn("Not included (size limit)", b)
                self.assertNotIn("--- .ai/domains/", b)
                # HOM-2003 A1: own AGENT.md or the shared caretaker, never both, and no file of another module
                own = f".ai/modules/{m}/agent/AGENT.md"
                profile = own if (K.REPO / own).is_file() else CARETAKER
                text = (K.REPO / profile).read_text(encoding="utf-8").strip()
                self.assertIn(f"--- {profile} ---\n{text}\n", b)
                pasted = re.findall(r"(?m)^--- (\.ai/\S+) ---$", b)
                self.assertEqual([f for f in pasted if f != CARETAKER and not f.startswith(f".ai/modules/{m}/")], [])
                self.assertEqual(CARETAKER in pasted, profile == CARETAKER)

    def test_domain_label_gets_the_domain_card(self):  # HOM-1989 A5
        domains = {l: e["domain"] for l, e in K.mapping().items() if e.get("domain")}
        self.assertLessEqual({"smart-home", "papers-and-money"}, set(domains))
        for label, d in domains.items():
            with self.subTest(label=label):
                card = (K.REPO / f".ai/domains/{d}/card.md").read_text(encoding="utf-8").strip()
                self.assertIn(f"--- .ai/domains/{d}/card.md ---\n{card}\n", K.build(K.targets([label])))

    def test_domain_block(self):
        b = K.build(K.targets(["smart-home"]))
        self.assertIn("Domain `home`: service folders .ai/modules/glos/", b)  # HOM-948: module root
        self.assertIn(".ai/okf/smart-home.md", b)
        self.assertIn("--- .ai/domains/home/domena.yaml ---", b)

    def test_domain_takes_module_services(self):
        # HOM-948 A3: a domain's services also come from modules: of its wiring.yaml (HOM-2008)
        root = Path(_mkdtemp())
        files = {
            ".ai/domains/pm/domena.yaml": "domain: pm\nservices: [poczta]\n",
            ".ai/domains/pm/wiring.yaml": "domain: pm\nmodules: [paperless, poczta]\n",
            ".ai/modules/poczta/agent/agent.yaml": "service: poczta\nmcp: []\n",
            ".ai/modules/paperless/agent/agent.yaml": "service: paperless\nmcp: [paperless]\n",
            ".ai/modules/glos/agent/agent.yaml": "service: glos\nmcp: [przegladarka]\n",
        }
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        K._miniyaml()  # the parser comes from the real repo, before REPO points at the fixture
        old = K.REPO
        K.REPO = root
        try:
            tgts = [("pm", "domain", "pm")]
            self.assertEqual(K.domain_services("pm"), ["poczta", "paperless"])
            self.assertEqual(K.allowed_mcp(tgts), {"okf", "claude_ai_Linear", "paperless"})
            self.assertEqual(K.deny_mcp(tgts, root), ["mcp__przegladarka"])
            self.assertIn("Domain `pm`: service folders .ai/modules/poczta/, .ai/modules/paperless/",
                          K.build(tgts, memory=False))
        finally:
            K.REPO = old

    def test_papers_and_money_task_gets_paperless(self):
        # HOM-948 A3, live data: a task of that domain resolves and may use the paperless server
        tgts = K.targets(["Obszar/papers-and-money"])
        self.assertEqual(tgts, [("papers-and-money", "domain", "papers-and-money")])
        home = Path(_mkdtemp())
        (home / ".claude.json").write_text(json.dumps({"mcpServers": {"github": {}, "paperless": {}}}))
        self.assertEqual(K.deny_mcp(tgts, home), ["mcp__github", "mcp__przegladarka"])

    def test_deny_mcp(self):
        home = Path(_mkdtemp())
        (home / ".claude.json").write_text(json.dumps({
            "mcpServers": {"przegladarka": {}, "github": {}},
            "projects": {"/x": {"mcpServers": {"paperless": {}}}}}))
        self.assertEqual(K.deny_mcp(K.targets(["paperless"]), home),
                         ["mcp__github", "mcp__przegladarka"])
        self.assertEqual(K.deny_mcp(K.targets(["firefly"]), home),
                         ["mcp__github", "mcp__paperless", "mcp__przegladarka"])
        self.assertEqual(K.deny_mcp([], home), [])  # no context: no restriction
        self.assertNotIn("mcp__okf", K.deny_mcp(K.targets(["firefly"]), home))

    def test_run_step_writes_file_and_never_fails(self):
        d = Path(_mkdtemp())
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        cwd = os.getcwd()
        old = K.LINEAR
        K.LINEAR = str(d / "no-linear")  # Linear unreachable: description field only
        try:
            os.chdir(d)
            self.assertEqual(K.run_step("HOM-1: zmiana\n\nObszar: paperless\n"), 0)
            f = d / ".git/orca-kontekst.md"
            self.assertIn("service `paperless`", f.read_text())
            self.assertNotIn("agent memory", f.read_text())  # HOM-514: the run keeps global rules
            self.assertEqual(K.run_step("HOM-2: bez obszaru"), 0)
            self.assertFalse(f.exists())  # a stale block from an earlier task is removed
        finally:
            os.chdir(cwd)
            K.LINEAR = old

    def test_orca_step_reads_run_file(self):  # HOM-657
        d = Path(_mkdtemp())
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        run = d / "run.json"
        run.write_text(json.dumps({"id": "r1", "task": "HOM-1: zmiana\n\nObszar: paperless\n"}))
        cwd, old, env = os.getcwd(), K.LINEAR, os.environ.get("ORCA_RUN_FILE")
        K.LINEAR = str(d / "no-linear")
        try:
            os.chdir(d)
            os.environ["ORCA_RUN_FILE"] = str(run)
            self.assertEqual(K.run_step(), 0)
            self.assertIn("service `paperless`", (d / ".git/orca-kontekst.md").read_text())
            os.environ["ORCA_RUN_FILE"] = str(d / "missing.json")
            self.assertEqual(K.run_step(), 0)  # unreadable run never fails the step
            os.environ.pop("ORCA_RUN_FILE")
            self.assertEqual(K.run_step(), 0)
        finally:
            os.chdir(cwd)
            K.LINEAR = old
            if env is not None:
                os.environ["ORCA_RUN_FILE"] = env

    def test_cli(self):
        r = subprocess.run([str(PATH), "--labels", "paperless", "--deny-mcp"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("mcp__paperless", r.stdout)
        r = subprocess.run([str(PATH), "--labels", "nic"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 3)


if __name__ == "__main__":
    unittest.main()
