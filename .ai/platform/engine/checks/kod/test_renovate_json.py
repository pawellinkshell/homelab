import json
import os
import unittest
from pathlib import Path

ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))


def walk(o):
    yield o
    for v in (o.values() if isinstance(o, dict) else o if isinstance(o, list) else ()):
        yield from walk(v)


class TestRenovateJson(unittest.TestCase):
    """HOM-1191: merge-guard is the only merger of Renovate PRs, so Renovate must never merge itself."""

    def setUp(self):
        with open(os.path.join(ROOT, "renovate.json"), encoding="utf-8") as f:
            self.cfg = json.load(f)

    def test_renovate_never_merges(self):
        self.assertIs(self.cfg["automerge"], False)
        for d in walk(self.cfg):
            if isinstance(d, dict):
                self.assertIsNot(d.get("automerge"), True, d.get("description"))
                self.assertNotIn("automergeSchedule", d)
                self.assertIsNot(d.get("platformAutomerge"), True)

    def test_stability_days_and_majors_held(self):
        self.assertEqual(self.cfg["minimumReleaseAge"], "3 days")
        major = [r for r in self.cfg["packageRules"] if r.get("matchUpdateTypes") == ["major"]]
        self.assertTrue(major and major[0]["dependencyDashboardApproval"])
        self.assertTrue(self.cfg["dependencyDashboard"])

    def test_deploy_paths_match_module_code_too(self):
        # HOM-1254 A4: a stack moved to .ai/modules/<x>/kod/ (D12) keeps its Renovate rules without a class C PR
        for d in walk(self.cfg):
            if not isinstance(d, list):
                continue
            for p in (x for x in d if isinstance(x, str)):
                if p.startswith("/^"):
                    self.assertNotIn("^deploy/", p, "regex needs (?:deploy/x|\\.ai/modules/x/kod)/")
                elif p.lstrip("!").startswith("deploy/"):
                    neg, rest = ("!", p[1:]) if p.startswith("!") else ("", p)
                    name, tail = rest[len("deploy/"):].split("/", 1)
                    self.assertIn(f"{neg}.ai/modules/{name}/kod/{tail}", d, p)

    def test_jev_label_kept(self):  # renowacja's Jev reads only PRs with this label (HOM-302)
        self.assertTrue(any("automerge" in r.get("addLabels", []) for r in self.cfg["packageRules"]))


if __name__ == "__main__":
    unittest.main()
