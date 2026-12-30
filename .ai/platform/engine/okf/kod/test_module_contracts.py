#!/usr/bin/env python3
"""Tests for module_contracts.py and parity of module.yaml with the runner lists (HOM-1023)."""
import ast
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = str(next(p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, ".ai", "platform", "services", "smoke", "kod"))
import miniyaml  # noqa: E402
import module_contracts as mc  # noqa: E402
import service_facts as sf  # noqa: E402
import smoke  # noqa: E402
import stosy  # noqa: E402
import e2e  # noqa: E402
import renowacja  # noqa: E402

CARD = "---\ncode_refs: [{refs}]\n---\n# x\n"
POLICY = '[deploy]\ncomponents = ["comp"]\n[apps]\nstacks = ["app", "other"]\n'
SMOKE_PY = "def good_fn():\n    pass\n\ndef with_args(x):\n    pass\n"
GOOD = """smoke:
  checks:
    - {name: a, kind: custom, fn: good_fn}
    - {name: b, kind: http, port: 80, path: /h, body: ok, status: 200}
  e2e: {port: 8201, expect: App}
deploy: {mode: auto}
backup:
  pbs:
    - {folder: x/y, id: x-auto, archive: x.pxar, keep: long, order: 1, required: true}
  offsite:
    - {folder: x/y, exclude: [thumbs]}
  dump: {kind: postgres, db: app, order: 1, files: {service: web, path: /var/data}}
hoststats: {name: App, dump_name: App, update_tile: true, pinned: {web: pinned}}
"""
# Every field of HOM-1986, on top of GOOD.
FULL = GOOD.replace("deploy: {mode: auto}\n", """deploy:
  mode: manual
  why: "Migrates its database"
  migrates: [web]
  rollback: files+dump
  accepted_risk: {issue: HOM-1, scope: minor, why: "a, b", review_by: 2020-01-31}
state:
  owns: [/opt/app]
  shared: []
  databases:
    - {service: web, kind: postgres, dump: pre_deploy, restore_tested: null}
publish:
  - {name: summary, schema: 1, path: summary.json, max_age: 26h, sample: summary.sample.json}
tile: {title: Finanse, view: key-value, from: summary, link: /finanse}
host_ops:
  target: ct101
  read: [status, logs]
  write: [app-deploy, app-rollback]
  owner_consent: [db-restore]
  files: [/opt/app/stan/a.jsonl]
  probe: {kind: dovecot, service: web, users: /opt/app/sekrety/u.passwd}
""")
TESTED = "{date: 2026-12-01, issue: HOM-1, version: v1.2}"
SAMPLE = '{"schema": 1, "generated_at": "2026-12-22T06:00:00Z", "pairs": []}'


def tree(owners, policy=POLICY):
    """A repo with owners: {rel owner folder: (code_refs, module.yaml text)}."""
    d = tempfile.TemporaryDirectory()

    def put(rel, text):
        path = os.path.join(d.name, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    put(".ai/platform/services/pve-op/kod/policy.toml", policy)
    put(".ai/platform/services/smoke/kod/smoke.py", SMOKE_PY)
    put(mc.BACKUP_SH, "before_paperless_export() {\n  true\n}\n")
    put("deploy/app/manifest.json", '{"ct": "101"}')
    put("deploy/app/docker-compose.yml", "services:\n  web:\n    image: x\n")
    put("deploy/comp/manifest.json", '{"targets": ["pve"]}')
    put(mc.HOSTSTATS_PY, f"import os\n{mc.BEGIN}{mc.END}TAIL = 1\n")
    for owner, (refs, text) in owners.items():
        put(f"{owner}/card.md", CARD.format(refs=refs))
        put(f"{owner}/module.yaml", text)
        put(f"{owner}/summary.sample.json", SAMPLE)
    return d


def errors(text, refs="deploy/app/**", owner=".ai/modules/app"):
    with tree({owner: (refs, text)}) as d:
        return mc.load(d)[1]


class Validate(unittest.TestCase):
    def test_good_file_and_crlf(self):
        for text in (GOOD, GOOD.replace("\n", "\r\n")):
            with tree({".ai/modules/app": ("deploy/app/**", text)}) as d:
                owners, errs = mc.load(d)
            self.assertEqual(errs, [])
            self.assertEqual(owners[".ai/modules/app"][0], "app")
            self.assertEqual(owners[".ai/modules/app"][1]["hoststats"]["name"], "App")

    def test_rejected(self):
        cases = {
            "unknown key": GOOD + "extra: 1\n",
            "unknown kind": GOOD.replace("kind: http", "kind: ping"),
            "unknown check key": GOOD.replace("body: ok", "bodi: ok"),
            "missing port": GOOD.replace("port: 80, ", ""),
            "undefined custom": GOOD.replace("fn: good_fn", "fn: nope"),
            "custom with args": GOOD.replace("fn: good_fn", "fn: with_args"),
            "duplicate check name": GOOD.replace("name: b", "name: a"),
            "bad regex": GOOD.replace("expect: App", "expect: '('"),
            "e2e none and port": GOOD.replace("expect: App", "expect: App, none: x"),
            "e2e relative path": GOOD.replace("expect: App", "expect: App, path: login"),
            "unknown mode": GOOD.replace("mode: auto", "mode: yolo"),
            "manual without why": GOOD.replace("mode: auto", "mode: manual"),
            "why without manual": GOOD.replace("mode: auto", "mode: auto, why: x"),
            "deploy missing": GOOD.replace("deploy: {mode: auto}\n", ""),
            "dotdot folder": GOOD.replace("folder: x/y, id", "folder: x/../y, id"),
            "absolute folder": GOOD.replace("folder: x/y, id", "folder: /x, id"),
            "shell char": GOOD.replace("id: x-auto", "id: 'x;rm'"),
            "option-like id": GOOD.replace("id: x-auto", "id: -x"),
            "bad keep": GOOD.replace("keep: long", "keep: forever"),
            "order not int": GOOD.replace("keep: long, order: 1", "keep: long, order: first"),
            "unknown before": GOOD.replace("required: true", "before: nope"),
            "dotdot dump path": GOOD.replace("/var/data", "/var/../etc"),
            "unknown dump service": GOOD.replace("service: web", "service: db"),
            "dump without dump_name": GOOD.replace("dump_name: App, ", ""),
            "pinned unknown service": GOOD.replace("pinned: {web", "pinned: {db"),
            "pinned without tile": GOOD.replace("update_tile: true, ", ""),
            "list as kind": GOOD.replace("kind: http", "kind: [http]"),
            "list as before": GOOD.replace("required: true", "before: [a]"),
            "not yaml": "smoke: [\n",
            "empty": "# nothing\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertTrue(errors(text), name)

    def test_new_fields_accepted(self):   # HOM-1986
        self.assertEqual(errors(FULL), [])
        self.assertEqual(errors(FULL.replace("tested: null", f"tested: {TESTED}")), [])
        self.assertEqual(errors(FULL.replace("owns: [/opt/app]", "owns: []")), [])

    def test_new_fields_rejected_with_file_and_field(self):   # HOM-1986 A4
        cases = [  # old text, new text, field named in the message
            ("  migrates: [web]", "  migrate: [web]", "deploy: unknown key 'migrate'"),
            ("migrates: [web]", "migrates: [db]", "deploy.migrates"),
            ("migrates: [web]", "migrates: [[web]]", "deploy.migrates"),
            ("migrates: [web]", "migrates: web", "deploy.migrates"),
            ("rollback: files+dump", "rollback: dump", "deploy.rollback"),
            ("rollback: files+dump", "rollback: [files]", "deploy.rollback"),
            ("{issue: HOM-1, ", "{", "deploy.accepted_risk: missing key 'issue'"),
            ("issue: HOM-1,", "issue: 1,", "deploy.accepted_risk.issue"),
            ("scope: minor", "scope: all", "deploy.accepted_risk.scope"),
            (", review_by: 2020-01-31", "", "deploy.accepted_risk: missing key 'review_by'"),
            ("review_by: 2020-01-31", "review_by: 2020-02-31", "deploy.accepted_risk.review_by"),
            ("review_by: 2020-01-31", "review_by: soon", "deploy.accepted_risk.review_by"),
            ("  shared: []\n", "", "state: missing key 'shared'"),
            ("shared: []", "share: []", "state: unknown key 'share'"),
            ("owns: [/opt/app]", "owns: [opt/app]", "state.owns"),
            ("owns: [/opt/app]", "owns: /opt/app", "state.owns"),
            ("shared: []", "shared: [/opt/other/data]", "state.shared"),
            ("kind: postgres, dump: pre", "kind: oracle, dump: pre", "state.databases[0].kind"),
            ("kind: postgres, dump: pre", "kind: [postgres], dump: pre", "state.databases[0].kind"),
            ("{service: web, kind", "{service: db, kind", "state.databases[0].service"),
            ("dump: pre_deploy", "dump: yes", "state.databases[0].dump"),
            ("restore_tested: null", "restore_tested: true", "state.databases[0].restore_tested"),
            ("restore_tested: null", "restore_tested: 2026-12-01", "state.databases[0].restore_tested"),
            ("restore_tested: null", "restore_tested: {date: 2026-12-01, version: v1}",   # HOM-1990 A5
             "state.databases[0].restore_tested: missing key 'issue'"),
            ("restore_tested: null", "restore_tested: null, files: {service: db, path: /x}",
             "state.databases[0].files.service"),
            ("dump: pre_deploy, restore_tested: null",
             "dump: none, restore_tested: null, files: {service: web, path: /x}",
             "state.databases[0].files: only with dump: pre_deploy"),
            ("  migrates: [web]\n", "", "state.databases[0].dump: pre_deploy needs deploy.migrates"),
            ("dump: pre_deploy", "dump: none", "deploy.migrates: needs a database"),
            ("kind: postgres, dump: pre", "kind: sqlite, dump: pre", "state.databases[0].dump"),
            ("  rollback: files+dump\n", "", "deploy.rollback: must be files+dump"),
            (", restore_tested: null", "", "state.databases[0]: missing key 'restore_tested'"),
            ("    - {service: web, kind: postgres, dump: pre_deploy, restore_tested: null}", "    - web",
             "state.databases[0]"),
            ("schema: 1", "schema: true", "publish[0].schema"),
            ("schema: 1", "schema: 0", "publish[0].schema"),
            ("schema: 1", "schema: 2", "publish[0].sample"),
            ("path: summary.json", "path: /opt/pub/summary.json", "publish[0].path"),
            ("max_age: 26h", "max_age: 26", "publish[0].max_age"),
            ("sample: summary", "sample: nope", "publish[0].sample"),
            ("sample: summary", "sample: ../app/summary", "publish[0].sample"),
            ("max_age: 26h, ", "", "publish[0]: missing key 'max_age'"),
            ("view: key-value", "view: chart", "tile.view"),
            ("title: Finanse", "title: " + "x" * 121, "tile.title"),
            ("from: summary", "from: other", "tile.from"),
            ("link: /finanse", "url: /finanse", "tile: unknown key 'url'"),
            ("target: ct101", "target: 101", "host_ops.target"),
            ("read: [status, logs]", "read: ['status; rm']", "host_ops.read"),
            ("app-rollback]", "app-rollback, db-restore]", "host_ops.write: db-restore"),
            ("owner_consent:", "consent:", "host_ops: unknown key 'consent'"),
            ("files: [/opt/app/stan/a.jsonl]", "files: [/opt/other/stan/a.jsonl]", "host_ops.files"),  # HOM-2123
            ("files: [/opt/app/stan/a.jsonl]", "files: [/opt/app/stan/*.jsonl]", "host_ops.files"),
            ("files: [/opt/app/stan/a.jsonl]", "files: [/opt/app/stan/../.env]", "host_ops.files"),
            ("files: [/opt/app/stan/a.jsonl]", "files: [/opt/app/.env]", "host_ops.files"),
            ("files: [/opt/app/stan/a.jsonl]", "files: [/opt/app/stan/a.jsonl, /opt/app/stan/a.jsonl]",
             "host_ops.files"),
            ("files: [/opt/app/stan/a.jsonl]", "files: []", "host_ops.files"),
            ("target: ct101", "target: ct109", "host_ops: files and probe"),
            ("kind: dovecot", "kind: sh", "host_ops.probe.kind"),
            ("service: web, users", "service: db, users", "host_ops.probe.service"),
            ("users: /opt/app/sekrety/u.passwd", "users: /etc/shadow", "host_ops.probe.users"),
            ("users: /opt/app/sekrety/u.passwd", "users: /opt/app/../x/u", "host_ops.probe.users"),
            ("users: /opt/app/sekrety/u.passwd", "users: /opt/app/stan/a.jsonl", "host_ops.probe.users: never"),
            ("users: /opt/app/sekrety/u.passwd}", "users: /opt/app/u, cmd: ls}", "host_ops.probe: unknown key 'cmd'"),
        ]
        for old, new, field in cases:
            with self.subTest(new or old):
                self.assertEqual(FULL.count(old), 1)
                with tree({".ai/modules/app": ("deploy/app/**", FULL.replace(old, new)),
                           ".ai/modules/other": ("x", "smoke:\n  e2e: {none: no page}\n")}) as d:
                    found = mc.load(d)[1]
                self.assertTrue(any(e.startswith(f".ai/modules/app/module.yaml: {field}") for e in found), found)

    def test_section_of_the_wrong_shape(self):
        for key in ("state", "publish", "tile", "host_ops"):
            with self.subTest(key):
                self.assertIn(f"module.yaml: {key}: must be", "\n".join(errors(GOOD + f"{key}: foo\n")))

    def test_bad_sample(self):
        entry = {"sample": "s.json", "schema": 1}
        with tempfile.TemporaryDirectory() as d:
            for text, problem in ((SAMPLE, None), ("{", "not JSON"), ("[]", "generated_at"),
                                  ('{"schema": 1}', "generated_at"),
                                  (json.dumps({**json.loads(SAMPLE), "x": "y" * mc.SAMPLE_MAX}), "over")):
                with self.subTest(problem):
                    with open(os.path.join(d, "s.json"), "w", encoding="utf-8") as f:
                        f.write(text)
                    got = mc._sample(d, ".", entry)
                    self.assertTrue(got is None if problem is None else problem in got, got)
            with open(os.path.join(d, "s.json"), "wb") as f:
                f.write(b"\xff")
            os.mkdir(os.path.join(d, "folder"))
            for sample in ("s.json", "folder"):
                with self.subTest(sample):
                    self.assertIn("not a readable text file", mc._sample(d, ".", {"sample": sample, "schema": 1}))

    def test_duplicates_across_owners(self):
        other = ("deploy:\n  mode: auto\nbackup:\n  pbs:\n"
                 "    - {folder: z, id: x-auto, archive: z.pxar, keep: long, order: 2}\n"
                 "  offsite:\n    - {folder: x/y}\n")
        with tree({".ai/modules/app": ("deploy/app/**", GOOD),
                   ".ai/modules/other": ("deploy/other/**", other)}) as d:
            os.makedirs(os.path.join(d, "deploy", "other"))
            with open(os.path.join(d, "deploy", "other", "manifest.json"), "w") as f:
                f.write('{"ct": "101"}')
            errs = "\n".join(mc.load(d)[1])
        self.assertIn("id 'x-auto'", errs)
        self.assertIn("folder 'x/y'", errs)

    def test_owner_rules(self):
        only_smoke = "smoke:\n  e2e: {none: no page}\n"
        self.assertEqual(errors(only_smoke, refs="scripts/x/**, .ai/platform/engine/bramka/kod/automatyki/**",
                                owner=".ai/modules/ha"), [])
        self.assertTrue(errors(only_smoke + "deploy: {mode: auto}\n", refs="scripts/x/**"))
        self.assertTrue(errors(only_smoke, refs="deploy/app/**, deploy/comp/**"))
        self.assertTrue(errors(only_smoke, refs="deploy/nomanifest/**"))

    def test_units_need_one_target(self):
        text = "smoke:\n  checks:\n    - {name: u, kind: units, unit: a@b.service, oneshot: true}\ndeploy: {mode: auto}\n"
        self.assertEqual(errors(text, refs="deploy/comp/**", owner=".ai/platform/services/comp"), [])
        self.assertTrue(errors(text))

    def test_service_facts_fails_on_broken_file(self):
        with tree({".ai/modules/app": ("deploy/app/**", "nope: 1\n")}) as d:
            with open(os.path.join(d, ".ai/modules/app/card.md"), "w", encoding="utf-8") as f:
                f.write(CARD.format(refs="deploy/app/**"))
            with open(os.path.join(d, ".ai/modules/app/generated.md"), "w", encoding="utf-8") as f:
                f.write(sf.stamp(sf.generate("app", d), None))
            out = io.StringIO()
            with unittest.mock.patch.object(sf, "ROOT", d), contextlib.redirect_stdout(out):
                rc = sf.main([])
        self.assertEqual(rc, 1, out.getvalue())
        self.assertIn("module.yaml", out.getvalue())

    def test_policy_stack_needs_the_file_and_smoke(self):
        self.assertIn("smoke is required", "\n".join(errors("deploy: {mode: auto}\n")))
        with tree({".ai/modules/app": ("deploy/app/**", GOOD)}) as d:
            os.makedirs(os.path.join(d, ".ai/modules/c"))
            with open(os.path.join(d, ".ai/modules/c/card.md"), "w", encoding="utf-8") as f:
                f.write(CARD.format(refs="deploy/comp/**"))
            self.assertIn("no module.yaml, but comp", "\n".join(mc.load(d)[1]))


RECORD = """policy:
  none: 'runs from main-ro, pve-op has nothing to install'
  deployed_by: 'the main-ro refresh after a merge'
smoke:
  none: 'no process; its unit tests in CI prove it'
rollback: .ai/platform/engine/part/kod/README.md
"""
STACKS_PY = SMOKE_PY + """
STACKS = {
    "real": [("page", good_fn)],
    "helper": units("103", ["a.timer"]) + [("b", good_fn)],
    "nop": [("NOP: nothing", good_fn)],
}
"""


class Exceptions(unittest.TestCase):   # HOM-2017
    """deploy-exception.yaml: one negative test per rule."""

    def load(self, text, unit=".ai/platform/engine/part", policy=POLICY, extra=()):
        with tree({}, policy) as d:
            files = {mc.SMOKE_PY: STACKS_PY, mc.SMOKE_DATA[0]: json.dumps(
                         {"module": {"checks": [{"name": "x"}]}, "mnop": {"checks": [{"name": "NOP: y"}]},
                          "empty": {"checks": []}}),
                     ".ai/platform/engine/part/kod/README.md": "# part\n", f"{unit}/deploy-exception.yaml": text,
                     f"{unit}/kod/x": "", **dict.fromkeys(extra, "")}
            for rel, body in files.items():
                Path(d, rel).parent.mkdir(parents=True, exist_ok=True)
                Path(d, rel).write_text(body, encoding="utf-8")
            records, errs = mc.load_exceptions(d)
            # both early returns of check() (no module.yaml, broken module.yaml) keep the record's errors
            self.assertEqual([e for e in mc.check(d) if "deploy-exception" in e], errs)
            return records, "\n".join(errs)

    def rejected(self, want, *args, **kw):
        records, errs = self.load(*args, **kw)
        self.assertIn(want, errs)
        self.assertEqual(records, {})

    def smoke(self, line):
        return RECORD.replace("  none: 'no process; its unit tests in CI prove it'\n", line)

    def test_good_record_is_keyed_by_folder(self):
        records, errs = self.load(RECORD)
        self.assertEqual(errs, "")
        self.assertEqual(list(records), [".ai/platform/engine/part"])
        for stack in ("real", "helper", "module"):
            self.assertEqual(self.load(self.smoke(f"  stack: {stack}\n"))[1], "", stack)

    def test_empty_or_missing_reason(self):
        for key in ("none: 'runs from main-ro, pve-op has nothing to install'",
                    "deployed_by: 'the main-ro refresh after a merge'"):
            name = key.split(":")[0]
            for empty in ("''", "'  '", "", "[]", "yes"):
                self.rejected(f"policy.{name}: bad value", RECORD.replace(key, f"{name}: {empty}"))
            self.rejected(f"policy: missing key '{name}'", RECORD.replace(f"  {key}\n", ""))
        self.rejected("smoke.none: bad value", self.smoke("  none: ''\n"))

    def test_smoke_has_exactly_one_of_stack_and_none(self):
        self.rejected("smoke: unknown key 'stack'", self.smoke("  stack: real\n  none: why\n"))
        self.rejected("smoke: must be a non-empty mapping", self.smoke(""))
        self.rejected("smoke: missing key 'stack'", self.smoke("  other: x\n"))

    def test_smoke_stack_must_exist_and_be_able_to_fail(self):
        for stack in ("nope", "empty"):
            self.rejected("is not in smoke.STACKS", self.smoke(f"  stack: {stack}\n"))
        for stack in ("nop", "mnop"):
            self.rejected("always SKIPs", self.smoke(f"  stack: {stack}\n"))
        self.rejected("smoke.stack: bad value", self.smoke("  stack: [real]\n"))

    def test_rollback_names_an_existing_doc(self):
        doc = ".ai/platform/engine/part/kod/README.md"
        self.rejected("rollback: no file", RECORD.replace(doc, ".ai/platform/engine/gone/kod/README.md"))
        for bad in (".ai/platform/engine/part/card.md", "/etc/README.md", ".ai/../README.md", "''", "[a]"):
            self.rejected("rollback: must be the repo path", RECORD.replace(doc, bad))

    def test_top_level_keys(self):
        self.rejected("unknown key 'note'", RECORD + "note: x\n")
        self.rejected("missing key 'rollback'", RECORD.split("rollback:")[0])
        self.rejected("must be a non-empty mapping", "- a\n")
        self.rejected("must be a non-empty mapping", "")

    def test_record_sits_in_the_unit_root(self):
        """Not in agent/, which holds the card of pve-op, nor in kod/; no card is asked for."""
        self.assertEqual(self.load(RECORD, unit=".ai/platform/services/thing")[1], "")
        for bad in (".ai/platform/services/thing/agent", ".ai/platform/services/thing/kod", ".ai/platform/policies"):
            self.rejected("not in a unit's root folder", RECORD, unit=bad)

    def test_unit_of_the_policy_gets_no_record(self):
        """By folder: a unit that only shares the name of a deployed stack may have one (langfuse)."""
        self.rejected("other is in", RECORD, unit=".ai/platform/engine/other")
        self.assertEqual(self.load(RECORD, unit=".ai/platform/engine/other",
                                   extra=(".ai/modules/other/kod/y",))[1], "")

    def test_repo_records_are_valid(self):
        records, errs = mc.load_exceptions(ROOT)
        self.assertEqual(errs, [])
        self.assertIn(".ai/platform/engine/raport", records)


class Generate(unittest.TestCase):
    def test_e2e_path_reaches_the_page(self):
        """HOM-1485: Firefly redirects / to its own APP_URL, so its page starts at /login."""
        with tree({".ai/modules/app": ("deploy/app/**", GOOD.replace("expect: App", "expect: App, path: /login"))}) as d:
            for rel in (*mc.SMOKE_DATA, mc.DOCKER_DATA):
                os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            self.assertEqual(mc.check(d, write=True), [])
            with open(os.path.join(d, mc.SMOKE_DATA[0]), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["app"]["e2e"]["path"], "/login")

    def test_stale_file_fails_until_written(self):
        with tree({".ai/modules/app": ("deploy/app/**", GOOD)}) as d:
            for rel in (*mc.SMOKE_DATA, mc.DOCKER_DATA):
                os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            self.assertEqual(len(mc.check(d)), 4)
            self.assertEqual(mc.check(d, write=True), [])
            self.assertEqual(mc.check(d), [])
            with open(os.path.join(d, mc.SMOKE_DATA[0]), encoding="utf-8") as f:
                app = json.load(f)["app"]
            self.assertEqual(app["e2e"], {"name": "app", "port": 8201, "expect": "App", "after_deploy": True})
            self.assertEqual(app["deploy"], {"mode": "auto", "component": False})
            with open(os.path.join(d, ".ai/modules/app/module.yaml"), "w", encoding="utf-8") as f:
                f.write(GOOD.replace("port: 80,", "port: 81,"))
            self.assertEqual(len(mc.check(d)), 1)

    def test_only_the_migration_reaches_the_runners(self):   # HOM-1986, HOM-1990
        plain = GOOD.replace("mode: auto", "mode: manual, why: Migrates its database")
        got = []
        for text in (plain, FULL):
            with tree({".ai/modules/app": ("deploy/app/**", text)}) as d:
                owners, errs = mc.load(d)
                self.assertEqual(errs, [])
                got.append([json.loads(mc.smoke_data(d, owners)[0]),
                            *(f(d, owners) for f in (mc.backup_data, mc.hoststats_data))])
        deploy = got[1][0]["app"]["deploy"]
        self.assertEqual([deploy.pop(k) for k in ("migrates", "compose", "dumps")],
                         [["web"], "deploy/app/docker-compose.yml", [{"service": "web"}]])
        self.assertEqual(*got)

    def test_auto_only_after_a_proven_restore(self):   # HOM-1990, HOM-1991 A1
        auto = FULL.replace('mode: manual\n  why: "Migrates its database"', "mode: auto")
        bare = re.sub(r"  accepted_risk: .*\n", "", auto)
        tested = ("tested: null", f"tested: {TESTED}")
        blocked = "deploy.mode: stays manual"
        self.assertIn(blocked, "\n".join(errors(bare)))
        self.assertEqual(errors(bare.replace(*tested)), [])
        self.assertEqual(errors(auto), [])   # the owner's recorded exception
        self.assertIn("deploy.accepted_risk", "\n".join(errors(auto.replace("issue: HOM-1, scope", "scope"))))
        # the exception is about the proof: the dump itself is still required
        self.assertIn("needs a database with dump", "\n".join(errors(auto.replace("dump: pre_deploy", "dump: none"))))

    def test_accepted_risk_is_no_proof_for_the_ledger_and_the_documents(self):   # HOM-1991
        auto = FULL.replace('mode: manual\n  why: "Migrates its database"', "mode: auto")
        for stack in ("firefly", "paperless"):
            for text, want in ((auto, 1), (auto.replace("tested: null", f"tested: {TESTED}"), 0)):
                with self.subTest(stack=stack, blocked=want):
                    found = []
                    data = mc.miniyaml.loads(text)
                    mc._migration(found, "x", stack, data["deploy"], data["state"], "101")
                    self.assertEqual(sum("deploy.mode: stays manual" in e for e in found), want, found)
                    self.assertEqual(len(found), want, found)

    def test_docker_data(self):   # HOM-2123: ct101-op reads only what the generated file lists
        with tree({".ai/modules/app": ("deploy/app/**", FULL)}) as d:
            text, errs = mc.docker_data(d, mc.load(d)[0])
            self.assertEqual(errs, [])
            self.assertEqual(json.loads(text), {"files": ["/opt/app/stan/a.jsonl"], "probes": {"app": {
                "kind": "dovecot", "container": "app-web-1", "users": "/opt/app/sekrety/u.passwd"}}})
            with open(os.path.join(d, "deploy/app/manifest.json"), "w") as f:
                f.write('{"ct": "109"}')
            self.assertIn("only for a stack in CT 101", "\n".join(mc.docker_data(d, mc.load(d)[0])[1]))
        with tree({".ai/modules/app": ("deploy/app/**", GOOD)}) as d:
            self.assertEqual(json.loads(mc.docker_data(d, mc.load(d)[0])[0]), {"files": [], "probes": {}})

    def test_backup_data(self):   # HOM-1031
        other = ("deploy: {mode: auto}\nsmoke:\n  checks:\n    - {name: c, kind: containers}\n"
                 "backup:\n  pbs:\n    - {folder: a, id: a-auto, archive: a.pxar, keep: media, order: 0}\n"
                 "  offsite:\n    - {folder: a, optional: true}\n")
        with tree({".ai/modules/app": ("deploy/app/**", GOOD), ".ai/modules/o": ("deploy/other/**", other)},
                  ) as d:
            os.makedirs(os.path.join(d, "deploy/other"))
            with open(os.path.join(d, "deploy/other/manifest.json"), "w") as f:
                f.write('{"ct": "101"}')
            text, errors = mc.backup_data(d, mc.load(d)[0])
            self.assertEqual(errors, [])
            data = json.loads(text)
            self.assertEqual([e["stack"] for e in data["pbs"]], ["other", "app"])
            self.assertEqual([e["folder"] for e in data["offsite"]], ["a", "x/y"])
            self.assertEqual(data["dump"][0]["name"], "app")
            with open(os.path.join(d, "deploy/app/manifest.json"), "w") as f:
                f.write('{"ct": "109"}')
            self.assertIn("only for a stack in CT 101", "\n".join(mc.backup_data(d, mc.load(d)[0])[1]))

    def test_hoststats_block(self):   # HOM-1039
        other = ("deploy: {mode: auto}\nsmoke:\n  checks:\n    - {name: c, kind: containers}\n"
                 "backup:\n  dump: {kind: postgres, db: o, order: 0}\nhoststats: {name: O, dump_name: O}\n")
        with tree({".ai/modules/app": ("deploy/app/**", GOOD), ".ai/modules/o": ("deploy/other/**", other)},
                  ) as d:
            os.makedirs(os.path.join(d, "deploy/other"))

            def put(rel, text):
                with open(os.path.join(d, rel), "w", encoding="utf-8") as f:
                    f.write(text)

            def block():
                text, errors = mc.hoststats_data(d, mc.load(d)[0])
                self.assertEqual(errors, [])
                self.assertTrue(text.startswith("import os\n") and text.endswith("TAIL = 1\n"))
                scope = {}
                exec(text, scope)  # noqa: S102 - generated from the fixture above
                return scope

            put("deploy/other/manifest.json", '{"ct": "101"}')
            got = block()
            self.assertEqual(got["MODULE_STACK_NAMES"], {"app": "App", "other": "O"})
            self.assertEqual(got["MODULE_CONTAINER_TILES"], {"app": ["app-web-1"]})
            self.assertEqual(got["MODULE_PINNED_BY"], {"app-web-1": "pinned"})
            self.assertEqual(got["MODULE_CONTAINER_TILES_109"], set())
            self.assertEqual(list(got["MODULE_DUMPS_NAMES"]), ["other", "app"])  # by backup.dump.order
            for compose, name in (("name: proj\nservices:\n  web:\n    image: x\n", "proj-web-1"),
                                  ("services:\n  web:\n    container_name: own\n", "own")):
                put("deploy/app/docker-compose.yml", compose)
                self.assertEqual(block()["MODULE_CONTAINER_TILES"], {"app": [name]})
            put("deploy/app/manifest.json", '{"ct": "109"}')
            self.assertEqual(block()["MODULE_CONTAINER_TILES_109"], {"app"})
            put("deploy/app/manifest.json", '{"ct": "105"}')
            self.assertIn("CT 101 or 109", "\n".join(mc.hoststats_data(d, mc.load(d)[0])[1]))
            put(mc.HOSTSTATS_PY, "import os\n")
            self.assertIn("markers", "\n".join(mc.hoststats_data(d, mc.load(d)[0])[1]))

    def test_units_target_and_ct_101_only(self):
        unit = "smoke:\n  checks:\n    - {name: u, kind: units, unit: a.timer}\ndeploy: {mode: auto}\n"
        with tree({".ai/platform/services/comp": ("deploy/comp/**", unit)}) as d:
            comp = json.loads(mc.smoke_data(d, mc.load(d)[0])[0])["comp"]
        self.assertEqual((comp["checks"][0]["target"], comp["deploy"]["component"]), ("pve", True))
        with tree({".ai/modules/app": ("deploy/app/**", GOOD)}) as d:
            with open(os.path.join(d, "deploy/app/manifest.json"), "w") as f:
                f.write('{"ct": "109"}')
            self.assertIn("only for a stack in CT 101", "\n".join(mc.check(d)))


# --- parity with the lists the runners still hold (replaced runner by runner, T5) ------------
# The smoke runner has switched (HOM-1027): its tests are in .ai/platform/services/smoke/kod/test_smoke.py.
# The nightly backup has switched (HOM-1031): its calls are pinned in
# .ai/platform/services/nightly-backup/kod/test_nightly_backup.py.
# hoststats has switched (HOM-1039): test_hoststats pins the generated block and what stays by hand.
# A change to a runner file read here runs this file too (matrix type module-parity, HOM-1046);
# each runner's T5 PR replaces its part.
def source(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def constants(rel, *names):
    """Literal module-level constants of a script, without importing it."""
    out = {}
    for node in ast.parse(source(rel)).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) in names:
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return [out[n] for n in names]


UPDATES_PY = ".ai/modules/homepage/kod/hoststats/dziedziny/aktualizacje.py"
DUMPS_PY = ".ai/modules/homepage/kod/hoststats/dziedziny/kopie.py"
BACKUP_SCRIPTS = ("immich-pbs-backup", "zrzuty-baz", "kopia-poza-domem")


def runner_stacks():
    """(stacks the smoke runner names, stacks any runner names)."""
    with open(os.path.join(ROOT, ".ai/platform/services/smoke/kod/smoke.json"), encoding="utf-8") as f:
        known = set(json.load(f)) - {"wylaczone", "oczekiwane"}
    checks = known | set(smoke.STACKS) | set(e2e.STRONY) | set(e2e.STOSY) | set(e2e.BEZ_E2E)
    names, tiles = constants(UPDATES_PY, "RUNNER_STACK_NAMES", "RUNNER_CONTAINER_TILES")
    (dump_names,) = constants(DUMPS_PY, "RUNNER_DUMPS_NAMES")
    other = set().union(renowacja.AUTO, renowacja.SCALENIA, renowacja.KOMPONENTY, renowacja.RECZNE,
                        names, tiles, dump_names)
    return checks, checks | other


def missing(present):
    """Owner folders outside `present` that may carry module.yaml and that a runner names."""
    checks, every = runner_stacks()
    out = []
    for parent in mc.OWNER_DIRS:
        for name in sorted(os.listdir(os.path.join(ROOT, parent))):
            owner = f"{parent}/{name}"
            if owner in present or not os.path.exists(os.path.join(ROOT, owner, "card.md")):
                continue
            card = source(f"{owner}/card.md").split("\n---\n")[0].removeprefix("---\n")
            refs = miniyaml.loads(card).get("code_refs") or []
            stacks = {s for s in (mc.ref_stack(str(r)) for r in refs) if s}
            if not stacks:  # such an owner may carry smoke only
                if name in checks:
                    out.append(owner)
            elif len(stacks) == 1:
                stack = stacks.pop()
                if stack in every and os.path.exists(os.path.join(ROOT, stosy.manifest(stack, root=ROOT))):
                    out.append(owner)
    return out


class Parity(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.owners, cls.errors = mc.load(ROOT)

    def each(self):
        for owner, (stack, data) in sorted(self.owners.items()):
            path = os.path.join(ROOT, stosy.manifest(stack, root=ROOT))  # moved stacks too (HOM-1328)
            manifest = json.loads(source(path)) if os.path.exists(path) else {}
            with self.subTest(owner):
                yield stack, data, manifest

    def test_repo_files_are_valid(self):
        self.assertEqual(self.errors, [])
        self.assertTrue(self.owners)

    def test_accepted_risk_of_the_repo(self):   # HOM-1986 A5
        risk = {o.rsplit("/", 1)[-1]: d["deploy"] for o, (_, d) in self.owners.items()
                if "accepted_risk" in d.get("deploy", {})}
        self.assertEqual({m: d["mode"] for m, d in risk.items()},
                         dict.fromkeys(("homepage", "jellyfin", "navidrome", "poczta"), "auto"))

    def test_every_owner_a_runner_names_has_the_file(self):
        self.assertEqual(missing(self.owners), [])
        # a removed file is noticed, also of an owner without deploy code
        gone = {".ai/modules/homeassistant", ".ai/modules/immich"}
        self.assertEqual(missing(set(self.owners) - gone), sorted(gone))

    def test_generated_files_are_current(self):
        self.assertEqual(mc.check(ROOT), [])

    def test_backup(self):
        """One place per entry: what a module.yaml holds is not written in a backup script;
        the scripts keep only the copies no single owner writes."""
        scripts = {n: source(f".ai/platform/services/nightly-backup/kod/{n}") for n in BACKUP_SCRIPTS}
        pbs = scripts["immich-pbs-backup"]
        self.assertEqual(sorted(re.findall(r"--backup-id\s+([a-z][\w-]*)", pbs)),
                         ["media-library-auto", "nas-auto"])
        self.assertEqual(constants(".ai/platform/services/nightly-backup/kod/kopia-poza-domem", "RUNNER_SOURCES"), [["zrzuty"]])
        data = json.loads(source(mc.BACKUP_DATA))
        written = [e[k] for e in data["pbs"] for k in ("id", "archive")]
        written += [f"$CRUCIAL/{e['folder']}" for e in data["pbs"]]
        written += [f'"{e["folder"]}"' for e in data["offsite"]]
        written += [f'"{e["name"]}": (' for e in data["dump"]]
        self.assertTrue(data["pbs"] and data["offsite"] and data["dump"])
        for text in written:
            for name, script in scripts.items():
                self.assertNotIn(text, script, name)

    def test_hoststats(self):
        """One place per entry: the names of an owner come from the generated block of hoststats;
        aktualizacje.py and kopie.py keep only the entries no owner can hold."""
        names, tiles, tiles_109 = constants(UPDATES_PY, "RUNNER_STACK_NAMES", "RUNNER_CONTAINER_TILES",
                                            "RUNNER_CONTAINER_TILES_109")
        (dump_names,) = constants(DUMPS_PY, "RUNNER_DUMPS_NAMES")
        module_names, module_tiles, module_pinned, module_dumps = constants(
            mc.HOSTSTATS_PY, "MODULE_STACK_NAMES", "MODULE_CONTAINER_TILES", "MODULE_PINNED_BY",
            "MODULE_DUMPS_NAMES")
        owned = {stack: data["hoststats"] for stack, data, _ in self.each() if "hoststats" in data}
        # HOM-1785: update_tile needs `ct` in the manifest, and the vault's installs only on pve, so
        # its entries stay by hand, all of them, and its module.yaml has no `hoststats`
        self.assertNotIn("vaultwarden", owned)
        for runner in (names, tiles, tiles_109, dump_names):
            self.assertEqual(set(runner) & {stack for stack, _ in self.owners.values()}, {"vaultwarden"})
        self.assertEqual(module_names, {s: h["name"] for s, h in owned.items() if "name" in h})
        self.assertEqual({s: sorted(c) for s, c in module_tiles.items()},
                         {"immich": ["immich_machine_learning", "immich_postgres", "immich_redis",
                                     "immich_server"],
                          "immich-power-tools": ["immich_power_tools"]})
        self.assertEqual(module_pinned, {"immich_postgres": "ustala Immich"})
        self.assertEqual(list(module_dumps.items()), [("firefly", "Firefly"), ("spliit", "Spliit")])



class Resolver(unittest.TestCase):
    """HOM-1153: stack paths come from .ai/platform/services/smoke/kod/stosy.py."""

    def test_a1_card_refs_as_today(self):
        old = re.compile(r"^(?:deploy/([^/*]+)|\.ai/(?:modules|platform/engine|platform/services|infra/updates|infra/compute)/([^/*]+)/kod)/\*\*$")  # DEPLOY_REF before HOM-1153, plus every kod root (HOM-1258, HOM-1686)
        refs = ["deploy/a/**", "deploy/a/b/**", "deploy/a*/**", "deploy/a/f", "scripts/a/**"]
        for parent in mc.OWNER_DIRS:
            for name in sorted(os.listdir(os.path.join(ROOT, parent))):
                if os.path.exists(os.path.join(ROOT, parent, name, "card.md")):
                    card = source(f"{parent}/{name}/card.md").split("\n---\n")[0].removeprefix("---\n")
                    refs += miniyaml.loads(card).get("code_refs") or []
        for ref in map(str, refs):
            m = old.match(ref)
            self.assertEqual(mc.ref_stack(ref), (m.group(1) or m.group(2)) if m else None, ref)

    def test_a2_new_place(self):
        def outputs(d):
            owners, found = mc.load(d)
            self.assertEqual(found, [])
            return [fn(d, owners) for fn in (mc.smoke_data, mc.backup_data, mc.hoststats_data)]

        with tree({".ai/modules/app": ("deploy/app/**", GOOD)}) as d:
            want = outputs(d)
        with tree({".ai/modules/app": (".ai/modules/app/kod/**", GOOD)}) as d:
            os.rename(os.path.join(d, "deploy/app"), os.path.join(d, ".ai/modules/app/kod"))
            self.assertEqual(outputs(d), want)
            # a stack of policy.toml without module.yaml is still reported
            os.makedirs(os.path.join(d, ".ai/modules/z"))
            with open(os.path.join(d, ".ai/modules/z/card.md"), "w") as f:
                f.write(CARD.format(refs=".ai/modules/app/kod/**"))
            self.assertIn("no module.yaml, but app", "\n".join(mc.load(d)[1]))


if __name__ == "__main__":
    unittest.main()
