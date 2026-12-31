#!/usr/bin/env python3
"""HOM-1146 (T8.0c of HOM-1117): stack path resolver, new .ai/modules/<x>/kod/ before deploy/<x>/."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stosy  # noqa: E402

REPO = Path(__file__).resolve().parents[5]


def tree(*dirs):
    d = tempfile.TemporaryDirectory()
    for p in dirs:
        os.makedirs(os.path.join(d.name, p))
    return d


class Katalog(unittest.TestCase):
    def test_a1_only_old_place(self):
        with tree("deploy/wymiana") as root:
            self.assertEqual(stosy.katalog("wymiana", root=root), "deploy/wymiana")
            self.assertEqual(stosy.manifest("wymiana", root=root), "deploy/wymiana/manifest.json")

    def test_a2_both_places_new_wins(self):
        with tree("deploy/wymiana", ".ai/modules/wymiana/kod") as root:
            self.assertEqual(stosy.katalog("wymiana", root=root), ".ai/modules/wymiana/kod")
            self.assertEqual(stosy.manifest("wymiana", root=root), ".ai/modules/wymiana/kod/manifest.json")

    def test_only_new_place_and_missing(self):
        with tree(".ai/modules/spliit/kod", ".ai/modules/firefly") as root:
            self.assertEqual(stosy.katalog("spliit", root=root), ".ai/modules/spliit/kod")
            # a module card without kod/ and an unknown name fall back to the old place
            self.assertEqual(stosy.katalog("firefly", root=root), "deploy/firefly")
            self.assertEqual(stosy.katalog("nowy", root=root), "deploy/nowy")

    def test_new_roots_in_order(self):
        # HOM-1670, HOM-2146 A3: the roots of the decision code-next-to-card and the domains; modules first, deploy/ last
        roots = [".ai/modules/x/kod", ".ai/platform/engine/x/kod", ".ai/platform/services/x/kod",
                 ".ai/infra/updates/x/kod", ".ai/infra/compute/x/kod", ".ai/domains/x/kod", "deploy/x"]
        self.assertEqual([p.format(x="x") for p in stosy.KORZENIE], roots)
        for i, want in enumerate(roots):
            self.assertEqual(stosy.katalog("x", exists=set(roots[i:]).__contains__), want)
        # langfuse: the CT setup in infra/compute never hides the stack in modules
        have = {".ai/modules/langfuse/kod", ".ai/infra/compute/langfuse/kod"}
        self.assertEqual(stosy.katalog("langfuse", exists=have.__contains__), ".ai/modules/langfuse/kod")

    def test_exists_injected(self):
        # pve-op passes a blob-tree lookup instead of the file system
        seen = {".ai/modules/pve-op/kod"}
        self.assertEqual(stosy.katalog("pve-op", exists=seen.__contains__), ".ai/modules/pve-op/kod")
        self.assertEqual(stosy.katalog("smoke", exists=seen.__contains__), "deploy/smoke")

    def test_symlink_on_the_path_is_not_a_directory(self):
        # same as pve-op's git tree lookup: a linked kod/ or module dir is not the new place
        with tree("deploy/a", "deploy/b") as root:
            os.makedirs(os.path.join(root, ".ai/modules/b"))
            os.symlink("../../deploy/a", os.path.join(root, ".ai/modules/a"))
            os.symlink("../../../deploy/b", os.path.join(root, ".ai/modules/b/kod"))
            os.makedirs(os.path.join(root, "deploy/a/kod"))
            self.assertEqual(stosy.katalog("a", root=root), "deploy/a")
            self.assertEqual(stosy.katalog("b", root=root), "deploy/b")

    def test_a1_repo_today(self):
        # every unit with a manifest resolves to its own directory, first root wins (HOM-1783)
        found = {}
        for pattern in stosy.KORZENIE:
            at = pattern.split("/").index("{x}")
            for m in sorted(REPO.glob(pattern.format(x="*") + "/manifest.json")):
                rel = m.parent.relative_to(REPO)
                found.setdefault(rel.parts[at], rel.as_posix())
        self.assertGreater(len(found), 20)
        for name, path in found.items():
            self.assertEqual(stosy.katalog(name), path, name)


class ZeSciezki(unittest.TestCase):
    def test_both_shapes(self):
        f = stosy.stos_z_sciezki
        self.assertEqual(f("deploy/homepage/config/services.yaml"), "homepage")
        self.assertEqual(f(".ai/modules/homepage/kod/config/services.yaml"), "homepage")
        self.assertEqual(f(".ai/modules/homepage/kod/x"), "homepage")
        for root in ("platform/engine", "platform/services", "infra/updates", "infra/compute"):  # HOM-1670
            self.assertEqual(f(".ai/%s/lab/kod/Caddyfile" % root), "lab")
            self.assertIsNone(f(".ai/%s/lab/card.md" % root))
            self.assertIsNone(f(".ai/%s/lab/kod" % root))
        self.assertIsNone(f(".ai/infra/nodes/lab/kod/x"))
        # HOM-2146: a stack of a domain and the generated wiring files of a stack
        self.assertEqual(f(".ai/domains/papers-and-money/kod/docker-compose.yml"), "papers-and-money")
        self.assertEqual(f(".ai/domains/_spiecie/homepage/config/services.yaml"), "homepage")
        for p in (".ai/domains/wiring.yaml", ".ai/domains/platform/wiring.yaml", ".ai/domains/_spiecie/homepage",
                  ".ai/domains/_spiecie/x.json"):
            self.assertIsNone(f(p), p)
        for p in ("deploy/README.md", "deploy/homepage", ".ai/modules/homepage/card.md",
                  ".ai/modules/homepage/kod", ".ai/modules/homepage/kodx/a", "docs/deploy/x/y",
                  "scripts/smoke/stosy.py", ""):
            self.assertIsNone(f(p), p)


class Kopie(unittest.TestCase):
    def test_copies_of_korzenie_know_every_root(self):
        # HOM-2150: two scripts run alone and cannot import this module; here, so a new root runs it
        for name in ("kryteria-dowody", "recenzja-b"):
            with self.subTest(name):
                code = (REPO / ".ai/platform/engine/pr-flow/kod" / name).read_text(encoding="utf-8")
                mod = {"__name__": "kopia"}
                exec(compile(code, name, "exec"), mod)  # noqa: S102 - our own script
                unknown = [r for r in stosy.KORZENIE if mod["stack_of"](r.format(x="probe") + "/f.yml") != "probe"]
                self.assertEqual(unknown, [], "%s does not know these roots of KORZENIE" % name)


class Stosy(unittest.TestCase):
    def test_policy_lists(self):
        s = stosy.stosy(str(REPO))
        self.assertEqual(s["homepage"], "app")
        self.assertEqual(s["smoke"], "component")
        self.assertNotIn("pve-op", s)
        self.assertEqual(len([n for n, k in s.items() if k == "app"]), 21)
        self.assertEqual(len([n for n, k in s.items() if k == "component"]), 18)


if __name__ == "__main__":
    unittest.main()
