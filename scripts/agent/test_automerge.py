#!/usr/bin/env python3
"""Tests for scripts/agent/automerge with fake `gh` and `cezar-api` (HOM-86, HOM-132)."""
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
AUTOMERGE = HERE / "automerge"
_loader = importlib.machinery.SourceFileLoader("automerge", str(AUTOMERGE))
_spec = importlib.util.spec_from_loader("automerge", _loader)
am = importlib.util.module_from_spec(_spec)
_loader.exec_module(am)

SHA = "a" * 40
OLD = "b" * 40
BASE = "c" * 40
def mod(name, status="modified", **kw):
    return {"filename": name, "status": status, **kw}


def fetch_from(base, head):
    """A fetch() for file_reasons: dicts path -> text; a missing path cannot be read."""
    return lambda path, side: {"base": base, "head": head}[side].get(path)


# Fake gh: answers from $FAKE_DIR/*.json, records merge calls.
FAKE_GH = r"""#!/usr/bin/env python3
import os, sys
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
if a[:2] == ["pr", "view"]: print(open(d + "/pr.json").read())
elif a[0] == "api" and "/contents/" in a[-1]:
    path, ref = a[-1].split("/contents/", 1)[1].split("?ref=")
    f = os.path.join(d, "contents", ref, path)
    if not os.path.exists(f): sys.exit(1)
    if os.path.isdir(f):
        import json
        print(json.dumps([{"name": n, "type": "dir" if os.path.isdir(os.path.join(f, n)) else "file"}
                          for n in sorted(os.listdir(f))]))
    else: sys.stdout.write(open(f).read())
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
FAKE_CEZAR = r"""#!/bin/sh
cat "$FAKE_DIR/cezar.json"
"""


def review_run(sha=SHA, pr=87, status="done", verdict="done", created="2026-11-08T10:00:00Z",
               workflow="pr-review", rid="r1"):
    return {"id": rid + "0" * 30, "workflow": workflow, "status": status, "createdAt": created,
            "task": "PR: #%d\nHead: %s\nBase: origin/main\n\n## PR title\nx" % (pr, sha),
            "steps": [{"id": "review", "status": "done"}, {"id": "verdict", "status": verdict}]}


def ledger(path):
    """Events written to the HOM-379 ledger during a test."""
    p = Path(path)
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


class UnitTest(unittest.TestCase):
    def test_class_a(self):
        for p in ("docs/index.md", "docs/notatki-proxmox/x.md", "README.md", "mkdocs.yml",
                  "scripts/finanse/paragony.py", "scripts/README.md", "scripts/agent2/x"):
            self.assertEqual(am.classify(p), "A", p)
        self.assertEqual(am.file_reasons([mod("docs/a.md"), mod("scripts/x.py", "added")]), [])
        self.assertEqual(am.pr_class([mod("docs/a.md"), mod("scripts/x.py")]), "A")

    def test_class_b(self):
        for p in ("deploy/homepage/config/services.yaml", "deploy/homepage/hoststats/hoststats.py",
                  "deploy/homepage/manifest.json", "deploy/navidrome/README.md",
                  "deploy/poczta/Dockerfile", "deploy/immich/docker-compose.yml",
                  "deploy/firefly/.env.example"):
            self.assertEqual(am.classify(p), "B", p)
        files = [mod("deploy/homepage/config/services.yaml"), mod("docs/service-addresses.md"),
                 mod("deploy/paperless/new.conf", "added")]
        tiles = {"deploy/homepage/config/services.yaml": "- Media:\n    - Jellyfin:\n        href: http://x\n"}
        self.assertEqual(am.file_reasons(files, fetch_from(tiles, tiles)), [])
        self.assertEqual(am.pr_class(files), "B")

    def test_class_c(self):
        for p in ("CLAUDE.md", ".claude/skills/model-routing/SKILL.md", ".claude/settings.json",
                  ".ai/cezar/workflows/pr-review.yaml", ".github/workflows/a.yml", ".github/CODEOWNERS",
                  "scripts/agent/automerge", "scripts/agent/test_automerge.py", "scripts/agent/zdarzenie",
                  "scripts/checks/check_okf.py", "scripts/agent/sub/test_x.py", "scripts/agent/test_x.sh",
                  ".ai/okf/decisions/x.md", ".ai/okf/policies/x.md", ".ai/cezar/services/s/agent.yaml",
                  ".ai/cezar/services/s/invariants.yaml", ".ai/verifiability-matrix.json",
                  ".ai/cezar/domains/sub/x.yaml", ".ai/cezar/domains/../workflows/x.yaml",
                  "scripts/checks/run_checks.py", "scripts/jev/jev.py", "scripts/jev/README.md",
                  "deploy/pve-op/policy.toml", "deploy/pve-op/README.md", "deploy/claude-gate/x",
                  "deploy/claude-code/managed-settings.json", "deploy/cezar/README.md",
                  "deploy/nightly-backup/wake-pbs-for-backup", "deploy/glances/x",
                  "deploy/update-report/x", "deploy/vzdump-check/x", "deploy/unattended-upgrades/x",
                  "deploy/claude-usage/x", "renovate.json", ".gitmodules",
                  "docs/CLAUDE.md", "deploy/homepage/CLAUDE.md", "scripts/finanse/CLAUDE.local.md",
                  "deploy/poczta/.claude/settings.json", "docs/.claude/skills/x/SKILL.md",
                  "docs/../deploy/pve-op/x", "deploy/homepage/../pve-op/pve-op", "/etc/passwd",
                  "deploy//homepage/x", ".ai/okf-format.md.bak", ".ai/cezar/eval/key.json",
                  ".ai/okf/sub/x.md", ".ai/okf/x.py", ".ai/okf/CLAUDE.md", ".ai/okf/../cezar/x.md",
                  ".ai/okf/.claude/x.md", ".ai/okf/"):
            self.assertEqual(am.classify(p), "C", p)
            self.assertEqual(am.file_reasons([mod(p)]), ["class C (owner only): " + p])
        # one class C file sends a class A + B PR to the owner
        mixed = am.file_reasons([mod("docs/a.md"), mod("deploy/homepage/config/services.yaml"),
                                 mod("deploy/pve-op/pve-op")])
        self.assertEqual(mixed, ["class C (owner only): deploy/pve-op/pve-op"])

    def test_okf_cards_are_class_a(self):
        # HOM-285: an OKF card goes with class A or B code; the rest of .ai/ stays with the owner
        for p in (".ai/okf/agent-workflow.md", ".ai/okf/index.md"):
            self.assertEqual(am.classify(p), "A", p)
        files = [mod("scripts/finanse/x.py"), mod(".ai/okf/finance.md")]
        self.assertEqual(am.file_reasons(files), [])
        self.assertEqual(am.pr_class(files), "A")
        files = [mod("deploy/homepage/config/services.yaml"), mod(".ai/okf/homepage.md")]
        tiles = {"deploy/homepage/config/services.yaml": "- Media:\n    - Jellyfin:\n        href: http://x\n"}
        self.assertEqual(am.file_reasons(files, fetch_from(tiles, tiles)), [])
        self.assertEqual(am.pr_class(files), "B")
        r = am.file_reasons([mod(".ai/okf/cezar.md"), mod(".ai/cezar/workflows/pr-review.yaml")])
        self.assertEqual(r, ["class C (owner only): .ai/cezar/workflows/pr-review.yaml"])
        # a card is removed or renamed away only by the owner (same rule as class A)
        r = am.file_reasons([mod(".ai/okf/nas.md", "removed")])
        self.assertEqual(r, ["removal outside docs/: .ai/okf/nas.md"])

    def test_hom460_free_files_are_class_a(self):
        # HOM-460: tests, the OKF format guide, domain glossaries and event catalogues
        for p in ("scripts/agent/test_handoff.py", "scripts/checks/test_check_okf.py",
                  ".ai/okf-format.md", ".ai/cezar/domains/agent-factory.yaml",
                  ".ai/cezar/services/paperless/events.yaml"):
            self.assertEqual(am.classify(p), "A", p)
            self.assertEqual(am.file_reasons([mod(p)]), [])
        # the guard of the class lists and the scripts under test stay with the owner
        for p in ("scripts/agent/test_automerge.py", "scripts/agent/handoff", "scripts/checks/run_checks.py",
                  "scripts/jev/test_jev.py", "scripts/agent/test_x/conftest.py",
                  "scripts/checks/../agent/test_x.py", ".ai/cezar/services/paperless/events.yaml.bak"):
            self.assertEqual(am.classify(p), "C", p)
        self.assertEqual(am.file_reasons([mod("scripts/agent/test_handoff.py"), mod("scripts/agent/handoff")]),
                         ["class C (owner only): scripts/agent/handoff"])

    def test_cezar_service_cards_are_class_a(self):
        # HOM-400: card.md and generated.md of a service folder are class A, the rest stays C
        for p in (".ai/cezar/services/paperless/card.md", ".ai/cezar/services/paperless/generated.md"):
            self.assertEqual(am.classify(p), "A", p)
            self.assertEqual(am.file_reasons([mod(p)]), [])
        for p in (".ai/cezar/services/paperless/agent.yaml", ".ai/cezar/services/paperless/invariants.yaml",
                  ".ai/cezar/services/paperless/CLAUDE.md",
                  ".ai/cezar/services/paperless/sub/card.md", ".ai/cezar/services/card.md",
                  ".ai/cezar/services/paperless/card.md.bak", ".ai/cezar/services/../x/card.md",
                  ".ai/cezar/workflows/card.md"):
            self.assertEqual(am.classify(p), "C", p)
        r = am.file_reasons([mod(".ai/cezar/services/paperless/card.md"),
                             mod(".ai/cezar/services/paperless/agent.yaml")])
        self.assertEqual(r, ["class C (owner only): .ai/cezar/services/paperless/agent.yaml"])

    def test_no_class(self):
        # not on any list: the owner merges (a new stack, the password vault, repo root files)
        for p in ("deploy/vaultwarden/docker-compose.yml", "deploy/newstack/docker-compose.yml",
                  "deploy/README.md", "deploy/homepage", ".gitignore", "Makefile", "requirements.txt"):
            self.assertIsNone(am.classify(p), p)
            self.assertEqual(am.file_reasons([mod(p)]), ["not class A or B: " + p])

    def test_every_root_component_is_class_c(self):
        # deploy/<x>/manifest.json with "targets" = installed as root by `pve-op deploy`
        found = 0
        for m in sorted((REPO / "deploy").glob("*/manifest.json")):
            rel = m.relative_to(REPO).as_posix()
            if "targets" in json.loads(m.read_text()):
                found += 1
                self.assertEqual(am.classify(rel), "C", rel)
            else:  # "ct": "101" = app stack for `pve-op app-deploy`
                self.assertEqual(am.classify(rel), "B", rel)
        self.assertGreater(found, 3)

    def test_app_stacks_are_compose_stacks(self):
        for stack in am.APP_STACKS:
            self.assertTrue((REPO / "deploy" / stack / "docker-compose.yml").is_file(), stack)
            self.assertFalse(("deploy/%s/" % stack).startswith(am.OWNER_ONLY_PREFIXES), stack)
        policy = (REPO / "deploy/pve-op/policy.toml").read_text()
        apps = re.search(r"^\[apps\].*?^stacks = \[(.*?)\]", policy, re.M | re.S).group(1)
        # what the agent may deploy, it may merge, and the other way round (HOM-417)
        self.assertEqual(sorted(re.findall(r'"([^"]+)"', apps)), sorted(am.APP_STACKS))

    def test_codeowners_lists_class_c(self):
        lines = [l.split() for l in (REPO / ".github/CODEOWNERS").read_text().splitlines()
                 if l.strip() and not l.startswith("#")]
        owners = {l[0]: l[1:] for l in lines}
        # patterns without an owner: OKF cards (HOM-285), after /.ai/ so they win there
        order = [l[0] for l in lines]
        for free in ("/.ai/okf/*.md", "/.ai/cezar/services/*/card.md",
                     "/.ai/cezar/services/*/generated.md",  # service cards: HOM-400
                     "/.ai/okf-format.md", "/.ai/cezar/domains/*.yaml",
                     "/.ai/cezar/services/*/events.yaml"):  # HOM-460
            self.assertEqual(owners.pop(free), [])
            self.assertGreater(order.index(free), order.index("/.ai/"))
        for free, owned in (("/scripts/agent/test_*.py", "/scripts/agent/"),
                            ("/scripts/checks/test_*.py", "/scripts/checks/")):  # HOM-460
            self.assertEqual(owners.pop(free), [])
            self.assertGreater(order.index(free), order.index(owned))
        # the guard of these lists stays with the owner, after the free test pattern
        self.assertGreater(order.index("/scripts/agent/test_automerge.py"),
                           order.index("/scripts/agent/test_*.py"))
        self.assertEqual(owners.pop("/scripts/agent/test_automerge.py"), ["@pawellinkshell"])
        for pattern, who in owners.items():
            self.assertEqual(who, ["@pawellinkshell"], pattern)
        want = ({"/" + p for p in am.OWNER_ONLY_PREFIXES if p != ".claude/"}
                | {"/" + f for f in am.OWNER_ONLY_FILES}
                | am.OWNER_ONLY_NAMES | {d + "/" for d in am.OWNER_ONLY_DIRS})  # no slash: any directory
        self.assertEqual(set(owners), want)

    def test_b_refuses_removal_and_rename(self):
        self.assertEqual(am.file_reasons([mod("deploy/homepage/config/bookmarks.yaml", "removed")]),
                         ["removal outside docs/: deploy/homepage/config/bookmarks.yaml"])
        r = am.file_reasons([mod("deploy/homepage/config/b.yaml", "renamed",
                                 previous_filename="deploy/homepage/config/a.yaml")])
        self.assertEqual(r, ["rename away from a path outside docs/: deploy/homepage/config/a.yaml"])
        r = am.file_reasons([mod("deploy/homepage/x", "renamed", previous_filename="deploy/pve-op/x")])
        self.assertEqual(r, ["class C (owner only, renamed from): deploy/pve-op/x"])
        # a removed compose file is refused without reading it
        r = am.file_reasons([mod("deploy/beets/docker-compose.yml", "removed")], fetch_from({}, {}))
        self.assertEqual(r, ["removal outside docs/: deploy/beets/docker-compose.yml"])

    def test_b_sends_runtime_files_to_the_owner(self):
        # what runs and what it can reach: the owner merges, whatever the change (HOM-132)
        for p in ("deploy/navidrome/docker-compose.yml", "deploy/immich/docker-compose.override.yml",
                  "deploy/poczta/compose.yaml", "deploy/poczta/Dockerfile",
                  "deploy/poczta/Dockerfile.dev", "deploy/poczta/Containerfile",
                  "deploy/beets/app.dockerfile", "deploy/homepage/.env.example",
                  "deploy/homepage/wud.env.example", "deploy/poczta/ts-config/serve.json",
                  "deploy/navidrome/ts-config/new.json"):
            for status in ("modified", "added"):
                r = am.file_reasons([mod(p, status)], fetch_from({}, {}))
                self.assertEqual(r, ["compose, Dockerfile, .env.example or Tailscale config "
                                     "(the owner merges): " + p], (p, status))
        # an .env file itself never belongs in the repo
        self.assertEqual(am.file_reasons([mod("deploy/homepage/.env", "added")]),
                         [".env file in the repo: deploy/homepage/.env"])

    def test_b_yaml_that_could_be_a_compose_file(self):
        # compose can load any file name (-f, include, extends): a stack YAML/JSON file with a
        # `services` key, an escape that could spell one, a control character or a BOM refuses
        name = "deploy/ezviz-proxy/go2rtc.yaml"
        base = "streams:\n  door: rtsp://x\n"
        for head in (base + "services:\n  x:\n    image: alpine\n",
                     base + '"services" : {}\n', base + "? services\n: {}\n",
                     base + "  Services:\n", '{"services": {}}',
                     base + '"\\x73ervices": {}\n', base + '"\\u0073ervices": {}\n',
                     "\ufeff" + base, base + "a:\x0cb\n", base + "a: b\rservices: {}\n"):
            r = am.file_reasons([mod(name)], fetch_from({name: base}, {name: head}))
            self.assertTrue(r and "could be a compose file" in r[0], (head, r))
        # the base counts too: turning a compose file into something else is refused
        r = am.file_reasons([mod(name)], fetch_from({name: "services: {}\n"}, {name: base}))
        self.assertTrue(r and "could be a compose file" in r[0], r)
        # ordinary config passes: Homepage tiles and settings, a CRLF file, the word in a value
        tiles = "deploy/homepage/config/services.yaml"
        ok = {tiles: "- Media:\n    - Jellyfin:\n        href: http://x\n",
              name: base.replace("\n", "\r\n"),
              "deploy/homepage/config/settings.yaml": "layout:\n  Media:\n    tab: Usługi\n"
                                                      "title: my services page\n"}
        for n, head in ok.items():
            self.assertEqual(am.file_reasons([mod(n)], fetch_from({n: ""}, {n: head})), [], n)
        # a new file has no base
        self.assertEqual(am.file_reasons([mod(name, "added")], fetch_from({}, {name: base})), [])

    def test_b_other_files_are_not_read(self):
        # app code, scripts and plain configs merge after CI and the Cezar review
        files = [mod("deploy/poczta/odsiew.py"), mod("deploy/poczta/nginx.conf"),
                 mod("deploy/homepage/hoststats/hoststats.py"), mod("deploy/poczta/manifest.json")]
        man = {"deploy/poczta/manifest.json": '{"ct": "101", "files": []}'}
        self.assertEqual(am.file_reasons(files, fetch_from(man, man)), [])

    def test_unreadable_file_refused(self):
        name = "deploy/homepage/config/settings.yaml"
        want = ["cannot read %s to check whether it is a compose file" % name]
        self.assertEqual(am.file_reasons([mod(name)]), want)                          # no fetch at all
        self.assertEqual(am.file_reasons([mod(name)], fetch_from({}, {name: "a: 1\n"})), want)  # no base
        self.assertEqual(am.file_reasons([mod(name)], fetch_from({name: "a: 1\n"}, {})), want)  # no head

    def test_removals_and_renames(self):
        ok = [{"filename": "docs/a.md", "status": "removed"},
              {"filename": "docs/b.md", "status": "renamed", "previous_filename": "docs/c.md"}]
        self.assertEqual(am.file_reasons(ok), [])
        bad = am.file_reasons([{"filename": "scripts/old.py", "status": "removed"},
                               {"filename": "docs/x.md", "status": "renamed",
                                "previous_filename": "deploy/x.md"},
                               {"filename": "docs/y.md", "status": "renamed",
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


    def test_review_resumed_after_limit(self):
        """HOM-153: the review step hit the usage limit, Cezar resumed it as continue-1."""
        def resumed(last="done"):
            r = review_run(verdict="pending")
            r["steps"] = [{"id": "review", "status": "failed", "startedAt": "2026-11-11T22:01:18Z",
                           "error": "You've hit your 5-hour limit"},
                          {"id": "verdict", "status": "pending"},
                          {"id": "continue-1", "status": last, "startedAt": "2026-11-11T23:07:41Z"}]
            return r
        ok = "CEZ:PR=87\n\nPR: #87\nHead: %s\n| A1 | x | PASS | f:1 |\n\nVERDICT: pass\n\nCEZ:DONE" % SHA
        self.assertEqual(am.review_reasons([resumed()], 87, SHA, lambda _: ok)[0], [])
        for text in (ok.replace("VERDICT: pass", "VERDICT: fail"),   # resumed review failed
                     ok.replace(SHA, OLD),                            # review of another commit
                     ok + "\nVERDICT: fail",                          # pass not on the last line
                     ""):                                             # no review text
            self.assertTrue(am.review_reasons([resumed()], 87, SHA, lambda _, t=text: t)[0], text)
        # continuation not finished, or no continuation at all: not a pass
        self.assertTrue(am.review_reasons([resumed(last="failed")], 87, SHA, lambda _: ok)[0])
        plain = review_run(verdict="pending")
        self.assertTrue(am.review_reasons([plain], 87, SHA, lambda _: ok)[0])


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for name, src in (("gh", FAKE_GH), ("cezar-api", FAKE_CEZAR)):
            p = self.tmp / name
            p.write_text(src)
            p.chmod(0o755)
        self.env = {**os.environ, "FAKE_DIR": str(self.tmp),
                    "AUTOMERGE_GH": str(self.tmp / "gh"),
                    "AUTOMERGE_CEZAR": str(self.tmp / "cezar-api"),
                    "AUTOMERGE_DISABLED_FILE": str(self.tmp / "disabled"),
                    "AUTOMERGE_LOG": str(self.tmp / "log.jsonl"),
                    "ZDARZENIA_PLIK": str(self.tmp / "zdarzenia.jsonl")}
        self.fixture(pr={"number": 87, "state": "OPEN", "isDraft": False,
                         "body": "Poprawka opisu.\n\nCloses HOM-86",
                         "headRefName": "pawellinkshell/hom-86-x", "headRefOid": SHA,
                         "baseRefOid": BASE},
                     files=[[{"filename": "docs/jev.md", "status": "modified"}]],
                     ci=[{"name": "PR checks", "headSha": SHA, "status": "completed",
                          "conclusion": "success", "databaseId": 1}],
                     cezar=[review_run()])

    def fixture(self, **kw):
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

    def test_check_does_not_merge(self):
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.tmp / "merged").exists())

    def test_high_risk_refused_with_reasons(self):
        self.fixture(files=[[{"filename": "docs/jev.md", "status": "modified"},
                             {"filename": "deploy/cezar/README.md", "status": "modified"}]])
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("class C (owner only): deploy/cezar/README.md", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["result"], "refused")
        [z] = ledger(self.tmp / "zdarzenia.jsonl")
        self.assertEqual((z["type"], z["issue"]), ("MERGE_REFUSED", "HOM-86"))
        self.run_am("--check")  # a check never writes an event
        self.assertEqual(len(ledger(self.tmp / "zdarzenia.jsonl")), 1)

    def class_b(self, head, extra=(), patch="@@ -1 +1,2 @@\n+x = 1\n"):
        name = "deploy/homepage/config/settings.yaml"
        files = [mod(name), mod("deploy/homepage/hoststats/hoststats.py"),
                 mod("docs/service-addresses.md"), *extra]
        for f in files:
            f.setdefault("patch", patch)
        self.fixture(files=[files])
        self.content(BASE, name, "title: Homelab\n")
        self.content(SHA, name, head)
        # HOM-586: base rules of the second review and its passed run
        for path in (".github/CODEOWNERS", "scripts/checks/check_secrets.py"):
            self.content(BASE, path, (REPO / path).read_text())
        self.content(BASE, ".ai/cezar/services/homepage/agent.yaml",
                     "name: homepage\nwrite_paths: [deploy/homepage/**, docs/homepage.md]\n")
        self.fixture(cezar=[review_run(), review_run(workflow="pr-review-b", rid="r2")])

    def test_merges_class_b(self):
        self.class_b("title: Homelab\nlayout:\n  Media:\n    tab: Usługi\n")
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("class B", r.stdout)
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--match-head-commit " + SHA, (self.tmp / "merged").read_text())
        self.assertIn("deploy and verify homepage", r.stdout)
        self.assertEqual(self.log()[-1]["result"], "merged")
        self.assertEqual(self.log()[-1]["class"], "B")

    def test_class_b_needs_second_review(self):
        """HOM-586: one PASS is not enough for class B."""
        self.class_b("title: Homelab\n")
        self.fixture(cezar=[review_run()])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("no Cezar pr-review-b run for PR #87", r.stdout)
        self.assertIn("--drugi", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())

    def test_class_b_second_review_failed(self):
        self.class_b("title: Homelab\n")
        self.fixture(cezar=[review_run(), review_run(workflow="pr-review-b", rid="r2",
                                                     status="failed", verdict="failed")])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("Cezar pr-review-b r2000000 did not pass", r.stdout)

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
        self.assertIn("K3 no Cezar agent has deploy/jellyfin/config/x.yaml", r.stdout)
        self.assertNotIn("K3 no Cezar agent has deploy/homepage", r.stdout)

    def test_class_b_base_rules_unreadable(self):
        self.class_b("title: Homelab\n")
        (self.tmp / "contents" / BASE / ".github" / "CODEOWNERS").unlink()
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("K1 cannot read .github/CODEOWNERS", r.stdout)

    def test_class_b_refusal_end_to_end(self):
        name = "deploy/navidrome/docker-compose.yml"
        self.fixture(files=[[mod(name), mod("deploy/navidrome/README.md")]])
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("(the owner merges): " + name, r.stdout)
        self.assertFalse((self.tmp / "merged").exists())

    def test_class_b_compose_under_another_name_end_to_end(self):
        self.class_b("services:\n  x:\n    image: alpine\n")
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("could be a compose file", r.stdout)

    def test_class_b_unreadable_content_refused(self):
        self.class_b("title: x\n")
        (self.tmp / "contents" / BASE / "deploy/homepage/config/settings.yaml").unlink()
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("cannot read deploy/homepage/config/settings.yaml", r.stdout)

    def test_stale_review_refused(self):
        self.fixture(cezar=[review_run(sha=OLD)])
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("no Cezar pr-review run", r.stdout)

    def test_draft_refused(self):
        pr = json.loads((self.tmp / "pr.json").read_text())
        self.fixture(pr={**pr, "isDraft": True})
        self.assertEqual(self.run_am().returncode, 4)

    def test_missing_review_refused(self):
        self.fixture(cezar=[])
        self.assertEqual(self.run_am().returncode, 4)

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


if __name__ == "__main__":
    unittest.main()
