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
sys.path.append(os.path.join(ROOT, ".ai", "platform", "engine", "checks", "kod"))
import check_okf  # noqa: E402
import miniyaml  # noqa: E402
import module_contracts as mc  # noqa: E402
import service_facts as sf  # noqa: E402
import smoke  # noqa: E402
import stosy  # noqa: E402
import e2e  # noqa: E402
import renowacja  # noqa: E402

CARD = "---\ncode_refs: [{refs}]\n---\n# x\n"
POLICY = '[deploy]\ncomponents = ["comp"]\n[apps]\nstacks = ["app", "other"]\n'
SMOKE_PY = "def good_fn():\n    pass\n"
GOOD = """smoke:
  checks:
    - {name: a, kind: skip, why: x}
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
            "duplicate check name": GOOD.replace("name: b", "name: a"),
            "bad regex": GOOD.replace("expect: App", "expect: '('"),
            "e2e none and port": GOOD.replace("expect: App", "expect: App, none: x"),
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

    CHECK = "    - {name: a, kind: skip, why: x}\n"
    PAGE = "  e2e: {port: 8201, expect: App}\n"
    PROBE = "deploy: {mode: auto}\nhost_ops:\n  target: ct101\n  probe: {kind: dovecot, service: web, users: /opt/app/u}\n"

    def smoke(self, check, more="", probe=False):
        """GOOD with another first check and more smoke keys."""
        text = GOOD.replace(self.CHECK, f"    - {{name: a, {check}}}\n").replace(self.PAGE, self.PAGE + more)
        return text.replace("deploy: {mode: auto}\n", self.PROBE) if probe else text

    def test_smoke_kind_custom_is_rejected(self):   # HOM-2204 A1
        self.assertIn("unknown kind 'custom'", "\n".join(errors(self.smoke("kind: custom, fn: good_fn"))))

    def test_smoke_data_kinds_accepted(self):   # HOM-2144: checks are data, no function names
        gate = """  gate:
    read: '/api/x?size=1'
    writes:
      - {method: POST, path: /api/x, body: '{}'}
      - {method: DELETE, path: /api/x/0}
    search: {path: /api/search, body: '{}'}
"""
        for text in (
                self.smoke("kind: gate, path: app, body: [a, b], ignore_case: true, status: [200, 401]"),
                self.smoke("kind: http, port: 80, path: /h, accept: application/json, json: true"),
                self.smoke("kind: json, path: app"),
                self.smoke("kind: json, path: app, field: res, is: pong"),
                self.smoke("kind: json, path: app, field: disk.percent, warn_from: 85, hint: x"),
                self.smoke("kind: json, path: app, field: copy.age, fail_above: 600"),
                self.smoke("kind: gate-read, paths: ['/api/{id}/a'], bytes: 10", "  known: {id: x}\n"),
                self.smoke("kind: gate-read, paths: ['/api/a'], count: total"),
                self.smoke("kind: probe", probe=True),
                self.smoke("kind: skip, why: phone needed"),
                self.smoke("kind: containers, link: {service: web, host: example.com}"),
                self.smoke("kind: containers", "  dns: app.home\n" + gate),
                self.smoke("kind: containers", "  login: {protocol: basic, port: 80}\n"),
                self.smoke("kind: containers", "  login: {none: closed, name: app-x}\n"),
                GOOD.replace("expect: App", "expect: App, write_probe: false")):
            self.assertEqual(errors(text), [], text)

    def test_smoke_data_kinds_rejected(self):
        gate = "  gate: {read: /a, writes: [{method: POST, path: /a}]}\n"
        cases = [  # text, words of the message
            (self.smoke("kind: json, path: app, field: res"), "field goes with exactly one"),
            (self.smoke("kind: json, path: app, is: pong"), "field goes with exactly one"),
            (self.smoke("kind: json, path: app, field: a, is: b, warn_from: 1"), "field goes with exactly one"),
            (self.smoke("kind: json, path: app, field: a.b.c, is: x"), ".field"),
            (self.smoke("kind: gate-read, paths: ['/a']"), "exactly one of count and bytes"),
            (self.smoke("kind: gate-read, paths: ['/a'], count: n, bytes: 1"), "exactly one of count and bytes"),
            (self.smoke("kind: gate-read, paths: ['/{id}'], count: n"), "smoke.known does not have"),
            (self.smoke("kind: gate-read, paths: /a, count: n"), ".paths"),
            *((self.smoke(f"kind: gate-read, paths: ['{p}'], count: n", "  known: {id: x}\n"), ".paths")
              for p in ("/{no-such}", "/{id", "/id}", "/{}", "/{{id}}")),
            (self.smoke("kind: gate-read, paths: ['/a'], count: n").replace(self.PAGE, "  e2e: {none: x}\n"),
             "need e2e.port"),
            (self.smoke("kind: containers", gate).replace(self.PAGE, "  e2e: {none: x}\n"), "need e2e.port"),
            (self.smoke("kind: containers", "  gate: {read: /a, writes: null}\n"), "gate.writes: bad value"),
            (self.smoke("kind: containers", gate.replace("read: /a", "read: '/{id}'")), "gate.read: bad value"),
            (self.smoke("kind: probe"), "needs host_ops.probe"),
            (self.smoke("kind: skip"), "missing key 'why'"),
            (self.smoke("kind: containers, link: {service: web}"), "missing key 'host'"),
            (self.smoke("kind: containers, ct: '110'"), ".ct"),
            (self.smoke("kind: gate, path: app, status: []"), ".status"),
            (self.smoke("kind: containers", gate.replace("POST", "GET")), "gate.writes[0].method"),
            (self.smoke("kind: containers", "  dns: app.example.com\n"), ".dns"),
            (self.smoke("kind: containers", "  login: {protocol: magic, port: 80}\n"), "login.protocol"),
            (self.smoke("kind: containers", "  login: {protocol: basic, port: 80, none: x}\n"), "smoke.login"),
            (GOOD.replace("expect: App", "expect: App, write_probe: true"), "write_probe")]
        for text, words in cases:
            with self.subTest(text[:120]):
                self.assertTrue(any(words in e for e in errors(text)), errors(text))

    def test_smoke_data_names_the_ct_outside_101(self):
        login = "  login: {protocol: basic, port: 80}\n"
        for ct, kinds in (("101", ()), ("109", ("a", "b")), ("110", None)):
            with tree({".ai/modules/app": ("deploy/app/**", self.smoke("kind: containers", login))}) as d:
                with open(os.path.join(d, "deploy/app/manifest.json"), "w", encoding="utf-8") as f:
                    f.write('{"ct": "%s"}' % ct)
                owners, errs = mc.load(d)
                self.assertEqual(errs, [])
                if kinds is None:   # no ssh to the containers of CT 110
                    self.assertIn("kind containers works only", mc.smoke_data(d, owners)[1][0])
                    continue
                app = json.loads(mc.smoke_data(d, owners)[0])["app"]
            self.assertEqual({c["name"]: c.get("ct") for c in app["checks"]},
                             {n: ct if n in kinds else None for n in ("a", "b")})
            self.assertEqual(app["login"].get("ct"), ct if kinds else None)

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
            ("kind: postgres, dump: pre", "kind: influxdb, dump: pre", "state.databases[0].dump"),
            ("kind: postgres, dump: pre", "kind: sqlite, dump: pre", "state.databases[0].path"),   # HOM-2156
            ("kind: postgres, dump: pre", "kind: sqlite, path: data/x.db, dump: pre", "state.databases[0].path"),
            ("kind: postgres, dump: pre", "kind: postgres, path: /x.db, dump: pre", "state.databases[0].path"),
            ("    - {service: web, kind: postgres",
             "    - {service: web, kind: sqlite, path: /x.db, dump: pre_deploy, restore_tested: null}\n"
             "    - {service: web, kind: postgres", "state.databases[1].dump: only one"),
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

    def test_sqlite_dump_data(self):   # HOM-2156
        text = FULL.replace("kind: postgres, dump: pre", "kind: sqlite, path: /data/x.db, dump: pre")
        dumps = [{"service": "web", "kind": "sqlite", "path": "/data/x.db"}]
        for named, extra in (("", {}), ("    container_name: my-web\n", {"containers": {"web": "my-web"}})):
            with self.subTest(named), tree({".ai/modules/app": ("deploy/app/**", text)}) as d:
                with open(os.path.join(d, "deploy/app/docker-compose.yml"), "a", encoding="utf-8") as f:
                    f.write(named)
                owners, errs = mc.load(d)
                self.assertEqual(errs, [])
                deploy = json.loads(mc.smoke_data(d, owners)[0])["app"]["deploy"]
                self.assertEqual(deploy["dumps"], dumps)
                self.assertEqual({k: v for k, v in deploy.items() if k == "containers"}, extra)
                self.assertNotIn("dumps", json.loads(mc.docker_data(d, owners)[0]))   # no dump script there yet
                os.makedirs(os.path.join(d, os.path.dirname(mc.DOCKER_DUMP)))
                open(os.path.join(d, mc.DOCKER_DUMP), "w").close()
                self.assertEqual(json.loads(mc.docker_data(d, owners)[0])["dumps"], {"app": dumps})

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
                         {"immich": ["immich_machine_learning", "immich_postgres", "immich_power_tools",
                                     "immich_redis", "immich_server"]})
        self.assertEqual(module_pinned, {"immich_postgres": "ustala Immich"})
        self.assertEqual(list(module_dumps.items()), [("firefly", "Firefly"), ("spliit", "Spliit")])


class Wiring(unittest.TestCase):
    """HOM-2145: offers and needs in module.yaml, bindings in wiring.yaml, files in _spiecie/."""
    ARCHIVE = """provides:
  - {name: api, kind: url, port: 8000, path: /api, health: /health}
  - {name: inbox, kind: folder, path: /opt/archive/inbox, mode: rw, format: "PDF files"}
  - {name: papers, kind: folder, path: /opt/archive/papers, mode: ro, format: "PDF files"}
  - {name: due, kind: report, path: /opt/archive/report/due.json}
  - {name: totals, kind: file, schema: 1, path: totals.json, max_age: 26h, sample: summary.sample.json}
  - {name: nightly, kind: job, command: "archive-check --all", schedule: "daily 06:40"}
panel: {title: Archive, group: Docs, icon: archive.png, offer: api, view: dom, tailnet: archive, readme: kod/README.md}
state: {owns: [/opt/archive/inbox, /opt/archive/papers, /opt/archive/report], shared: [], databases: []}
"""
    MAIL = """needs:
  - {name: document-store, kind: url, services: [web, job]}
  - {name: drop-box, kind: folder, mode: rw, services: [web], target: /drop}
  - {name: store-key, kind: secret, services: [web]}
  - {name: docker-read, kind: network, services: [web, job]}
  - {name: sections, kind: collection, of: report, services: [web], target: /sections}
  - {name: numbers, kind: file, schema: 1, services: [job], target: /numbers}
"""
    SOCKET = "provides:\n  - {name: read, kind: network, network: socket-read}\n"
    ROBOT = "needs:\n  - {name: store, kind: url}\n  - {name: key, kind: secret}\n  - {name: jobs, kind: collection, of: job}\n"
    BINDINGS = """domain: a
modules: [archive, mail]
events: []
bindings:
  - {need: mail/document-store, offer: archive/api}
  - {need: mail/drop-box, offer: archive/inbox}
  - {need: mail/store-key, secret: {env: ARCHIVE_TOKEN}}
  - {need: mail/sections, offers: [archive/due]}
  - {need: mail/numbers, offer: archive/totals}
exports: [archive/api]
"""
    TOP = """bindings:
  - {need: modules/mail/docker-read, offer: infra/compute/socket/read}
  - {need: platform/engine/robot/store, offer: modules/archive/api}
  - {need: platform/engine/robot/key, secret: {file: /home/dev/.config/store.env, key: TOKEN}}
  - {need: platform/engine/robot/jobs, offers: all}
"""

    def repo(self, changes=()):
        """A repo of four units; `changes` replaces text: [(attribute, old, new)]."""
        texts = {k: getattr(self, k) for k in ("ARCHIVE", "MAIL", "SOCKET", "ROBOT", "BINDINGS", "TOP")}
        for key, old, new in changes:
            self.assertIn(old, texts[key])
            texts[key] = texts[key].replace(old, new)
        d = tree({f".ai/modules/{m}": (f".ai/modules/{m}/kod/**", texts[t])
                  for m, t in (("archive", "ARCHIVE"), ("mail", "MAIL"))})
        self.addCleanup(d.cleanup)
        for rel, text in {
                ".ai/modules/archive/kod/manifest.json": '{"ct": "101"}',
                ".ai/modules/archive/kod/README.md": "# x\n",
                ".ai/modules/mail/kod/manifest.json": '{"ct": "101"}',
                ".ai/modules/mail/kod/docker-compose.yml":
                    "services:\n  web:\n    image: x\n  job:\n    image: x\n    networks: [own]\nnetworks:\n  own: {}\n",
                ".ai/infra/compute/socket/module.yaml": texts["SOCKET"],
                ".ai/infra/compute/socket/kod/manifest.json": '{"ct": "101"}',
                ".ai/infra/compute/docker/kod/x": "",
                ".ai/platform/engine/robot/module.yaml": texts["ROBOT"],
                ".ai/domains/a/domena.yaml": "domain: a\n",
                ".ai/domains/a/wiring.yaml": texts["BINDINGS"],
                ".ai/domains/b/domena.yaml": "domain: b\n",
                ".ai/domains/b/wiring.yaml": "domain: b\nmodules: []\nevents: []\n",
                ".ai/domains/wiring.yaml": texts["TOP"]}.items():
            path = Path(d.name, rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="")
        return d.name

    def refused(self, want, *changes):
        found = "\n".join(mc.check(self.repo(changes), write=True))
        self.assertIn(want, found, changes)
        return found

    def test_a1_unknown_kind_is_an_error(self):
        self.refused("archive/module.yaml: provides[0]: unknown kind 'uri'", ("ARCHIVE", "kind: url", "kind: uri"))
        self.refused("mail/module.yaml: needs[0]: unknown kind 'uri'", ("MAIL", "kind: url", "kind: uri"))

    def test_a1_binding_without_need_or_offer_is_an_error(self):
        self.refused("no need 'other' in .ai/modules/mail", ("BINDINGS", "mail/document-store", "mail/other"))
        self.refused("no offer 'other' in .ai/modules/archive", ("BINDINGS", "offer: archive/api", "offer: archive/other"))
        self.refused("no offer 'other' in .ai/modules/archive", ("BINDINGS", "exports: [archive/api]", "exports: [archive/other]"))
        self.refused("needs a url, the offer is a folder", ("BINDINGS", "offer: archive/api", "offer: archive/inbox"))
        self.refused("needs rw, the offer is ro", ("BINDINGS", "offer: archive/inbox", "offer: archive/papers"))
        self.refused("needs schema 2, the offer has 1", ("MAIL", "schema: 1", "schema: 2"))

    def test_a1_only_the_common_parent_may_bind(self):
        row = "  - {need: mail/document-store, offer: archive/api}\n"
        # the root writes what belongs to domain a
        self.refused("belongs in .ai/domains/a/wiring.yaml", ("BINDINGS", row, ""),
                     ("TOP", "bindings:\n", "bindings:\n  - {need: modules/mail/document-store, offer: modules/archive/api}\n"))
        # a domain names a unit that is not its child
        self.refused("'archive' is not in modules", ("BINDINGS", "modules: [archive, mail]", "modules: [mail]"))
        # the root uses an offer its domain did not export
        self.refused("archive/api is not in exports of .ai/domains/a/wiring.yaml",
                     ("BINDINGS", "exports: [archive/api]", "exports: []"))
        self.refused("only a domain exports", ("TOP", "bindings:\n", "exports: [x/y]\nbindings:\n"))

    def test_a1_a_need_is_bound_exactly_once(self):
        row = "  - {need: mail/document-store, offer: archive/api}\n"
        self.refused("need document-store is bound in no wiring.yaml", ("BINDINGS", row, ""))
        self.refused("is already bound", ("BINDINGS", row, row + row))

    def test_a1_secret_is_a_place_and_its_value_is_never_printed(self):
        for bad in ("s3cr3t-value", "{env: s3cr3t-value}", "{file: /x, key: s3cr3t-value}", "{env: A, file: /x}"):
            found = self.refused("secret: must be", ("BINDINGS", "{env: ARCHIVE_TOKEN}", bad))
            self.assertNotIn("s3cr3t", found)
        for bad in ("{s3cr3t-value}", "!s3cr3t-value", "[s3cr3t-value", "'s3cr3t-value", "*s3cr3t-value", "&[s3cr3t-value",
                    '"\\xs3cr3t-value"'):
            found = self.refused("wiring.yaml: cannot read it", ("BINDINGS", "{env: ARCHIVE_TOKEN}", bad))
            self.assertNotIn("s3", found)
            with tempfile.TemporaryDirectory() as root:
                for name, text in (("domena.yaml", "name: d\n"), ("wiring.yaml", f"modules: []\nbindings:\n  - secret: {bad}\n")):
                    path = Path(root, ".ai/domains/d", name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text, encoding="utf-8")
                errors = []
                check_okf.domain_modules(root, errors)
            self.assertIn("wiring.yaml: does not parse", errors[0])
            self.assertNotIn("s3", "".join(errors))
        self.refused("secret: must be {file, key}", ("TOP", "{file: /home/dev/.config/store.env, key: TOKEN}", "{env: A}"))

    def test_a1_every_yaml_error_says_near_which_line_and_not_the_text(self):
        for want, text in (("tabs in indentation", "a:\n\ts3cr3t"), ("expected 'key: value'", "a: 1\ns3cr3t"),
                           ("bad indentation", "a: 1\n  s3cr3t: 1"), ("unclosed flow collection", "a: 1\nb: [s3cr3t"),
                           ("unsupported flow mapping", "a: {s3cr3t}\n"), ("unsupported flow collection", "a: [s3cr3t]]\n"),
                           ("unsupported YAML", "a: !s3cr3t\n"), ("unknown alias", "a: *s3cr3t\n"),
                           ("bad anchor", "a: 1\nb: &[s3cr3t"), ("bad escape", 'a: "\\xs3cr3t"\n'),
                           ("unsupported escape", 'a: "\\s3cr3t"\n'), ("merge key needs", "<<: s3cr3t\n")):
            with self.assertRaisesRegex(ValueError, f"^{want}.* near line 2$"):
                miniyaml.loads(text)
        # float() would quote the text; an item that is only a comment is empty
        self.assertEqual(miniyaml.loads("- ._\n- ._e+1\n- .5\n- # s3cr3t\n-\n  - 1\n-\n"),
                         ["._", "._e+1", 0.5, None, [1], None])

    def test_a1_contract_fields(self):
        for want, *change in (
                ("provides[1]: path must lie in state.owns", "ARCHIVE", "path: /opt/archive/inbox, mode", "path: /opt/archive/x, mode"),
                ("the whole /opt/archive holds .env", "ARCHIVE", "/opt/archive/inbox", "/opt/archive"),
                ("provides[2]: name 'inbox' twice", "ARCHIVE", "name: papers", "name: inbox"),
                ("provides[4]: sample", "ARCHIVE", "sample: summary.sample.json", "sample: none.json"),
                ("panel.offer: bad value 'inbox'", "ARCHIVE", "offer: api", "offer: inbox"),
                ("panel.view: bad value 'all'", "ARCHIVE", "view: dom", "view: all"),
                ("panel.readme: bad value", "ARCHIVE", "kod/README.md", "kod/none.md"),
                ("needs[0].services: bad value", "MAIL", "services: [web, job]}\n  - {name: drop", "services: [none]}\n  - {name: drop"),
                ("needs[1]: services and target go together", "MAIL", ", target: /drop", ""),
                ("target /drop twice in service web", "MAIL", "/sections", "/drop")):
            self.refused(want, change)

    def test_a1_folder_and_network_stay_in_one_ct(self):
        for unit, want in ((".ai/modules/archive", "needs a provider in the same CT"),
                           (".ai/infra/compute/socket", "needs a provider in the same CT")):
            d = self.repo()
            Path(d, unit, "kod/manifest.json").write_text('{"ct": "109"}')
            self.assertIn(want, "\n".join(mc.check(d, write=True)))
        d = self.repo()
        Path(d, ".ai/modules/archive/kod/manifest.json").write_text('{"ct": "999"}')
        self.assertIn("no known address", "\n".join(mc.check(d, write=True)))

    def test_a1_code_from_the_repo_may_need_a_path_in_another_ct(self):
        d = self.repo([("ROBOT", "store, kind: url", "store, kind: folder, mode: ro"),
                       ("TOP", "offer: modules/archive/api", "offer: modules/archive/inbox"),
                       ("BINDINGS", "exports: [archive/api]", "exports: [archive/inbox]")])
        self.assertEqual(mc.check(d, write=True), [])
        store = json.loads(Path(d, mc.WIRED, "robot/potrzeby.json").read_text(encoding="utf-8"))["store"]
        self.assertEqual((store["ct"], store["path"]), ("101", "/opt/archive/inbox"))

    def test_a1_no_network_next_to_network_mode(self):
        d = self.repo()
        Path(d, ".ai/modules/mail/kod/docker-compose.yml").write_text(
            "services:\n  web:\n    network_mode: host\n  job:\n    image: x\n")
        self.assertIn("service web has network_mode", "\n".join(mc.check(d, write=True)))

    def test_a1_a_network_need_may_carry_an_alias(self):
        """HOM-2176: the mapping form only for the service with an alias; `default` stays."""
        need = "  - {name: docker-read, kind: network, services: [web, job]}\n"
        d = self.repo([("MAIL", need, "  - {name: docker-read, kind: network, services: [web], alias: letters}\n"
                                      "  - {name: docker-too, kind: network, services: [job]}\n"),
                       ("TOP", "bindings:\n", "bindings:\n  - {need: modules/mail/docker-too, offer: infra/compute/socket/read}\n")])
        self.assertEqual(mc.check(d, write=True), [])
        override = miniyaml.loads(Path(d, mc.WIRED, "mail/docker-compose.override.yml").read_text(encoding="utf-8"))
        self.assertEqual(override["services"]["web"]["networks"], {"default": None, "socket-read": {"aliases": ["letters"]}})
        self.assertEqual(override["services"]["job"]["networks"], ["socket-read"])
        self.assertEqual(override["networks"], {"socket-read": {"external": True}})
        self.refused("needs[3]: alias names one service", ("MAIL", need, need.replace("}", ", alias: letters}")))
        self.refused("needs[3].alias: bad value", ("MAIL", need, need.replace("web, job]}", "web], alias: 'a b'}")))
        self.refused("unknown key 'alias'", ("MAIL", "store, kind: url,", "store, kind: url, alias: x,"))

    def by_hand(self, unit, ct, manifest='{"targets": ["pve"]}'):
        """The repo of repo() whose `unit` is a pve-op component with a stack deployed by hand; the errors."""
        text = ("smoke: {checks: [{name: a, kind: skip, why: x}], e2e: {none: x}}\n"
                f"deploy: {{mode: manual, why: x{ct}}}\n")
        changes = [(unit.upper(), "needs:\n", text + "needs:\n")]
        if unit == "archive":   # here this module offers the network
            changes = [("ARCHIVE", "provides:\n", text + "provides:\n  - {name: read, kind: network, network: socket-read}\n"),
                       ("TOP", "  - {need: modules/mail/docker-read, offer: infra/compute/socket/read}\n", ""),
                       ("BINDINGS", "bindings:\n", "bindings:\n  - {need: mail/docker-read, offer: archive/read}\n")]
        d = self.repo(changes)
        Path(d, f".ai/modules/{unit}/kod/manifest.json").write_text(manifest)
        Path(d, mc.POLICY).write_text(POLICY.replace('"comp"', f'"comp", "{unit}"'))
        return d, "\n".join(mc.check(d, write=True))

    def test_a1_a_stack_deployed_by_hand_names_its_ct(self):
        """HOM-2176: either side of a docker network may take its CT from `deploy.ct`."""
        for unit in ("mail", "archive"):
            d, found = self.by_hand(unit, ', ct: "101"')
            self.assertEqual(found, "", unit)
            self.assertIn("socket-read", Path(d, mc.WIRED, "mail/docker-compose.override.yml").read_text(encoding="utf-8"))
            for ct in (', ct: "109"', ""):
                self.assertIn("docker-read needs a provider in the same CT", self.by_hand(unit, ct)[1], (unit, ct))
        self.assertIn("deploy.ct: bad value '999'", self.by_hand("mail", ', ct: "999"')[1])
        # a manifest that names the CT is the only place for it
        self.assertIn("deploy: unknown key 'ct'", self.by_hand("mail", ', ct: "101"', '{"ct": "101"}')[1])

    def test_a2_engine_and_infra_units_have_a_contract(self):
        self.assertEqual(mc.check(self.repo(), write=True), [])
        self.refused("infra/compute/socket/module.yaml: unknown key 'smoke'", ("SOCKET", "provides:", "smoke: {}\nprovides:"))
        for unit in mc.CONTRACT_DIRS:   # a unit without the new keys, or without the file, passes
            self.assertTrue(os.path.isdir(os.path.join(ROOT, unit)))

    def test_a2_a_contract_only_unit_adds_nothing_to_the_runners(self):
        d = self.repo()
        owners, errs = mc.load(d)
        self.assertEqual((errs, sorted(owners)), ([], [".ai/modules/archive", ".ai/modules/mail"]))
        self.assertEqual(json.loads(mc.smoke_data(d, owners)[0]), {})

    def test_a3_generated_files(self):
        d = self.repo()
        self.assertIn(".ai/domains/_spiecie/mail/docker-compose.override.yml differs", "\n".join(mc.check(d)))
        self.assertEqual(mc.check(d, write=True), [])
        self.assertEqual(mc.check(d), [])
        out = Path(d, mc.WIRED)
        self.assertEqual(sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()),
                         ["mail/docker-compose.override.yml", "mail/env.example", "mail/katalog.json",
                          "robot/katalog.json", "robot/potrzeby.json"])
        override = miniyaml.loads((out / "mail/docker-compose.override.yml").read_text(encoding="utf-8"))
        self.assertEqual(override, {
            "services": {
                "job": {"environment": {"POTRZEBA_DOCUMENT_STORE_URL": "http://192.168.51.12:8000/api"},
                        "volumes": ["/opt/pub/archive:/numbers:ro"],
                        "networks": ["socket-read"]},
                "web": {"environment": {"POTRZEBA_DOCUMENT_STORE_URL": "http://192.168.51.12:8000/api",
                                        "POTRZEBA_STORE_KEY_TOKEN": "${ARCHIVE_TOKEN:?brak w .env}"},
                        "volumes": ["/opt/archive/inbox:/drop:rw", "/opt/archive/report:/sections/archive-due:ro"],
                        # compose drops the implicit default network once a service lists one
                        "networks": ["default", "socket-read"]}},
            "networks": {"socket-read": {"external": True}}})
        self.assertIn("\nARCHIVE_TOKEN=\n", (out / "mail/env.example").read_text(encoding="utf-8"))
        self.assertEqual(json.loads((out / "mail/katalog.json").read_text(encoding="utf-8")), {"sections": [
            {"unit": "modules/archive", "offer": "due", "path": "/sections/archive-due/due.json"}]})
        self.assertEqual(json.loads((out / "robot/potrzeby.json").read_text(encoding="utf-8")), {
            "key": {"kind": "secret", "file": "/home/dev/.config/store.env", "key": "TOKEN"},
            "store": {"kind": "url", "url": "http://192.168.51.12:8000/api", "health": "http://192.168.51.12:8000/health"}})
        self.assertEqual(json.loads((out / "robot/katalog.json").read_text(encoding="utf-8")), {"jobs": [
            {"unit": "modules/archive", "offer": "nightly", "command": "archive-check --all", "schedule": "daily 06:40"}]})

    def test_job_offer_may_be_persistent_and_delayed(self):
        """HOM-2238 A1: both keys reach the catalogue; without them the row stays as it was (test above)."""
        timed = ("ARCHIVE", 'schedule: "daily 06:40"', 'schedule: "daily 06:40", persistent: true, delay: 120')
        d = self.repo([timed])
        self.assertEqual(mc.check(d, write=True), [])
        self.assertEqual(json.loads(Path(d, mc.WIRED, "robot/katalog.json").read_text(encoding="utf-8")), {"jobs": [
            {"unit": "modules/archive", "offer": "nightly", "command": "archive-check --all",
             "schedule": "daily 06:40", "persistent": True, "delay": 120}]})
        self.refused("provides[5]", ("ARCHIVE", timed[1], 'schedule: "daily 06:40", persistent: "yes"'))
        self.refused("provides[5]", ("ARCHIVE", timed[1], 'schedule: "daily 06:40", delay: 2min'))

    def test_a3_a_file_nobody_generates_is_reported_and_removed(self):
        d = self.repo()
        mc.check(d, write=True)
        stale = Path(d, mc.WIRED, "gone/katalog.json")
        stale.parent.mkdir()
        stale.write_text("{}")
        self.assertIn("_spiecie/gone/katalog.json differs", "\n".join(mc.check(d)))
        self.assertEqual(mc.check(d, write=True), [])
        self.assertFalse(stale.parent.exists())
        self.assertTrue(Path(d, mc.WIRED, "mail/katalog.json").exists())

    def test_2183_bytecode_of_a_supplied_module_is_not_reported(self):
        d = self.repo()
        mc.check(d, write=True)
        cache = Path(d, mc.WIRED, "mail/__pycache__/x.cpython-313.pyc")
        cache.parent.mkdir()
        cache.write_bytes(b"x")
        self.assertEqual(mc.check(d), [])

    RENDER = """import json, sys
data = json.load(sys.stdin)
links = "".join(f"{r['unit']} zażółć\\n" for r in data["catalog"]["sections"])
print(json.dumps({"panel.yaml": links, "dom/panel.yaml": ",".join(data["needs"]) + "\\n"}))
"""

    def rendered(self, script=RENDER, declared="{script: kod/render.py, files: [panel.yaml, dom/panel.yaml]}", needs=True):
        """The repo of repo() whose mail unit renders files with its own script (HOM-2151)."""
        d = self.repo([("MAIL", "needs:\n", f"render: {declared}\nneeds:\n")] if needs else ())
        if not needs:
            Path(d, ".ai/modules/archive/module.yaml").write_text(self.ARCHIVE + f"render: {declared}\n", encoding="utf-8")
        Path(d, ".ai/modules/mail/kod/render.py").write_text(script, encoding="utf-8")
        return d

    def test_2151_a1_a_declared_rendered_file_stays(self):
        d = self.rendered()
        self.assertIn("_spiecie/mail/dom/panel.yaml differs", "\n".join(mc.check(d)))
        for _ in range(2):   # the second run finds the files already there
            with unittest.mock.patch.object(mc, "ROOT", d), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(mc.main(["--write"]), 0)
            self.assertEqual(Path(d, mc.WIRED, "mail/panel.yaml").read_text(encoding="utf-8"), "modules/archive zażółć\n")
            self.assertTrue(Path(d, mc.WIRED, "mail/dom/panel.yaml").exists())
        self.assertEqual(mc.check(d), [])

    def test_2151_a_rendered_file_changed_by_hand_is_reported_and_restored(self):
        d = self.rendered()
        mc.check(d, write=True)
        path = Path(d, mc.WIRED, "mail/panel.yaml")
        path.write_text("by hand\n", encoding="utf-8")
        self.assertIn("_spiecie/mail/panel.yaml differs", "\n".join(mc.check(d)))
        self.assertEqual(mc.check(d, write=True), [])
        self.assertNotIn("by hand", path.read_text(encoding="utf-8"))

    def test_2151_a2_an_undeclared_file_is_reported_and_removed(self):
        d = self.rendered()
        mc.check(d, write=True)
        for rel in ("mail/extra.yaml", "gone/dom/x.yaml"):
            path = Path(d, mc.WIRED, rel)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x", encoding="utf-8")
            self.assertIn(f"_spiecie/{rel} differs", "\n".join(mc.check(d)))
        self.assertEqual(mc.check(d, write=True), [])
        self.assertFalse(Path(d, mc.WIRED, "mail/extra.yaml").exists())
        self.assertFalse(Path(d, mc.WIRED, "gone").exists())
        self.assertTrue(Path(d, mc.WIRED, "mail/panel.yaml").exists())

    def test_2151_a_folder_may_become_a_file(self):
        d = self.rendered()
        old = Path(d, mc.WIRED, "mail/panel.yaml/old.yaml")
        old.parent.mkdir(parents=True)
        old.write_text("x", encoding="utf-8")
        self.assertEqual(mc.check(d, write=True), [])
        self.assertTrue(old.parent.is_file())

    def test_2151_a_folder_or_a_broken_file_in_the_way_differs(self):
        def folder(path):
            (path / "empty").mkdir(parents=True)

        def broken(path):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\xff")
        for rel, make in (("panel.yaml", folder), ("dom/panel.yaml", folder), ("dom", broken), ("panel.yaml", broken)):
            d = self.rendered()
            make(Path(d, mc.WIRED, "mail", rel))
            want = "dom/panel.yaml" if rel == "dom" else rel
            self.assertIn(f"_spiecie/mail/{want} differs", "\n".join(mc.check(d)))
            self.assertEqual(mc.check(d, write=True), [])
            self.assertEqual(mc.check(d), [])

    def test_2151_a_failing_script_changes_no_file_and_its_output_is_not_printed(self):
        d = self.rendered()
        mc.check(d, write=True)
        kept = Path(d, mc.WIRED, "mail/panel.yaml")
        for script, want in (
                ("import sys\nprint('s3cret')\nsys.exit('s3cret')\n", "failed (exit 1)"),
                ("print('s3cret')\n", "must print"),
                ("import sys\nsys.stdout.buffer.write(b'\\xff')\n", "must print"),
                ("print('{\"panel.yaml\": \"s3cret\"}')\n", "must print"),
                ("print('{\"panel.yaml\": \"s3cret\", \"dom/panel.yaml\": \"\\\\ud800\"}')\n", "must print"),   # no UTF-8 for it
                ("print('[' * 100000)\n", "must print"),
                ("print('{\"panel.yaml\": \"s3cret\", \"dom/panel.yaml\": 1}')\n", "must print"),
                ("print('{\"panel.yaml\": \"\", \"dom/panel.yaml\": \"\", \"s3cret\": \"\"}')\n", "must print")):
            Path(d, ".ai/modules/mail/kod/render.py").write_text(script, encoding="utf-8")
            found = "\n".join(mc.check(d, write=True))
            self.assertIn(f".ai/modules/mail/module.yaml: render: kod/render.py {want}", found, script)
            self.assertNotIn("s3cret", found)
            self.assertIn("archive", kept.read_text(encoding="utf-8"))

    def test_2151_a_hanging_script_is_stopped(self):
        d = self.rendered("import time\ntime.sleep(30)\n")
        with unittest.mock.patch.object(mc, "RENDER_TIMEOUT", 0.5):
            self.assertIn("render: kod/render.py failed (over 0.5 s)", "\n".join(mc.check(d)))

    def test_2151_wrong_declarations(self):
        for declared, want in (
                ("{files: [a.yaml]}", "render"),
                ("{script: kod/none.py, files: [a.yaml]}", "render.script"),
                ("{script: ../mail/kod/render.py, files: [a.yaml]}", "render.script"),
                ("{script: kod/render.py, files: []}", "render.files"),
                ("{script: kod/render.py, files: [a.yaml, a.yaml]}", "render.files"),
                ("{script: kod/render.py, files: [a, a/b.yaml]}", "render.files"),
                ("{script: kod/render.py, files: [../a.yaml]}", "render.files"),
                ("{script: kod/render.py, files: [.env]}", "render.files"),
                ("{script: kod/render.py, files: [dom/.x]}", "render.files"),
                ("{script: kod/render.py, files: [potrzeby.json]}", "render.files"),
                ("{script: kod/render.py, files: [katalog.json/x]}", "render.files")):
            with self.subTest(declared):
                self.assertIn(want, "\n".join(mc.check(self.rendered(declared=declared))))
        self.assertIn("render needs a non-empty needs", "\n".join(mc.check(self.rendered(needs=False))))

    def test_2151_url_with_its_own_scheme_and_host(self):
        plain, port = "kind: url, port: 8000, path: /api", "http://192.168.51.12:8000/api"
        for extra, want in (("scheme: https", port.replace("http:", "https:")),
                            ("scheme: ws, host: 192.168.51.11", "ws://192.168.51.11:8000/api"),
                            ("scheme: https, host: lab.home", "https://lab.home:8000/api")):
            d = self.repo([("ARCHIVE", plain, f"{plain}, {extra}")])
            self.assertEqual(mc.check(d, write=True), [])
            store = json.loads(Path(d, mc.WIRED, "robot/potrzeby.json").read_text(encoding="utf-8"))["store"]
            self.assertEqual((store["url"], store["health"]), (want, want.replace("/api", "/health")))
        for extra in ("scheme: ftp", "host: 'x/y'", "host: 'user@x'", "host: 'x:1'"):
            self.refused("provides[0]", ("ARCHIVE", plain, f"{plain}, {extra}"))

    def test_2151_url_carries_its_tailnet_name(self):
        plain = "kind: url, port: 8000, path: /api"
        d = self.repo([("ARCHIVE", plain, f"{plain}, tailnet: old-archive")])
        self.assertEqual(mc.check(d, write=True), [])
        store = json.loads(Path(d, mc.WIRED, "robot/potrzeby.json").read_text(encoding="utf-8"))["store"]
        self.assertEqual((store["url"], store.get("tailnet")), ("http://192.168.51.12:8000/api", "old-archive"))
        self.refused("provides[0]", ("ARCHIVE", plain, f"{plain}, tailnet: 'a.b/c'"))

    def test_2151_a_host_replaces_an_unknown_ct(self):
        for extra, want in (("", "has no known address"), (", host: lab.home", "")):
            d = self.repo([("SOCKET", "provides:\n", f"provides:\n  - {{name: page, kind: url, port: 80{extra}}}\n"),
                           ("TOP", "modules/archive/api", "infra/compute/socket/page")])
            Path(d, ".ai/infra/compute/socket/kod/manifest.json").write_text('{"ct": "999"}', encoding="utf-8")
            found = "\n".join(mc.check(d, write=True))
            self.assertEqual("has no known address" in found, bool(want), found)
            self.assertNotIn("provides", found)   # both offers are valid; only the mounted network misses its CT

    def test_2151_code_of_the_repo(self):
        need, offer = "{name: store, kind: url}", "{name: read, kind: network, network: socket-read}"
        def changes(path, extra=""):
            return [("ROBOT", need, f"{{name: store, kind: code{extra}}}"),
                    ("SOCKET", offer, f"{offer}\n  - {{name: tool, kind: code, path: {path}}}"),
                    ("TOP", "modules/archive/api", "infra/compute/socket/tool")]
        for path in ("kod", "kod/manifest.json"):
            found = "\n".join(mc.check(d := self.repo(changes(path)), write=True))
            self.assertNotIn("robot", found)
            self.assertNotIn("tool", found)
            store = json.loads(Path(d, mc.WIRED, "robot/potrzeby.json").read_text(encoding="utf-8"))["store"]
            self.assertEqual(store, {"kind": "code", "path": f".ai/infra/compute/socket/{path}"})
        for path in ("kod/none", "../docker/kod/x", "/etc", "kod/../kod"):
            self.refused("provides[1]", *changes(path))
        self.refused("needs[0]", *changes("kod", ", services: [web]"))
        self.refused("needs[2]", ("ROBOT", "of: job", "of: code"))

    PANEL = {"title": "Archive", "group": "Docs", "icon": "archive.png", "view": "dom", "tailnet": "archive",
             "readme": ".ai/modules/archive/kod/README.md", "url": "http://192.168.51.12:8000/api",
             "health": "http://192.168.51.12:8000/health"}

    def test_2178_a1_a_collection_gathers_the_panel_of_every_unit(self):
        jobs, socket = "{name: jobs, kind: collection, of: job}", "{title: Socket, group: Infra, icon: s.png, view: admin}"
        d = self.repo([("ROBOT", jobs, "{name: jobs, kind: collection, of: panel}"),
                       ("SOCKET", "provides:\n", f"panel: {socket}\nprovides:\n")])
        self.assertEqual(mc.check(d, write=True), [])
        rows = json.loads(Path(d, mc.WIRED, "robot/katalog.json").read_text(encoding="utf-8"))["jobs"]
        # mail and robot have no panel; the panel's own tailnet name and address come with it, without its offer's name
        self.assertEqual(rows, [
            {"unit": "infra/compute/socket", "offer": "panel", "title": "Socket", "group": "Infra", "icon": "s.png", "view": "admin"},
            {"unit": "modules/archive", "offer": "panel", **self.PANEL}])

    def test_2178_a1_a_panel_without_its_own_tailnet_name_takes_that_of_its_offer(self):
        for own, want in ((", tailnet: archive", "archive"), ("", "old")):
            d = self.repo([("ROBOT", "of: job", "of: panel"), ("ARCHIVE", "path: /api", "path: /api, tailnet: old"),
                           ("ARCHIVE", ", tailnet: archive", own)])
            self.assertEqual(mc.check(d, write=True), [])
            rows = json.loads(Path(d, mc.WIRED, "robot/katalog.json").read_text(encoding="utf-8"))["jobs"]
            self.assertEqual([r["tailnet"] for r in rows], [want])

    def test_2178_a1_a_domain_gathers_only_the_panels_of_its_modules(self):
        need = "  - {name: numbers, kind: file"
        d = self.repo([("MAIL", need, f"  - {{name: tiles, kind: collection, of: panel}}\n{need}"),
                       ("BINDINGS", "exports:", "  - {need: mail/tiles, offers: all}\nexports:"),
                       ("SOCKET", "provides:\n", "panel: {title: Socket, group: Infra, icon: s.png, view: admin}\nprovides:\n")])
        self.assertEqual(mc.check(d, write=True), [])
        rows = json.loads(Path(d, mc.WIRED, "mail/katalog.json").read_text(encoding="utf-8"))["tiles"]
        self.assertEqual(rows, [{"unit": "modules/archive", "offer": "panel", **self.PANEL}])

    def test_2178_a1_panels_are_gathered_all_and_never_mounted(self):
        of = ("ROBOT", "of: job", "of: panel")
        self.refused("a collection of panel takes only offers: all", of,
                     ("TOP", "offers: all", "offers: [modules/archive/api]"))
        self.refused("only a collection of folder, file, report is mounted",
                     ("MAIL", "of: report", "of: panel"))

    COPY = """import json, sys
from pathlib import Path
root = next(p for p in Path.cwd().parents if (p / ".ai").is_dir())
needs = json.load(sys.stdin)["needs"]
print(json.dumps({"sub/tool.py": (root / needs["tool"]["path"]).read_text(encoding="utf-8")}))
"""

    def test_2178_a4_a_script_renders_the_file_its_code_need_names(self):
        offer = "{name: read, kind: network, network: socket-read}"
        d = self.repo([("MAIL", "needs:\n", "render: {script: kod/render.py, files: [sub/tool.py]}\nneeds:\n  - {name: tool, kind: code}\n"),
                       ("SOCKET", offer, f"{offer}\n  - {{name: tool, kind: code, path: kod/tool.py}}"),
                       ("TOP", "bindings:\n", "bindings:\n  - {need: modules/mail/tool, offer: infra/compute/socket/tool}\n")])
        Path(d, ".ai/modules/mail/kod/render.py").write_text(self.COPY, encoding="utf-8")
        source, copy = Path(d, ".ai/infra/compute/socket/kod/tool.py"), Path(d, mc.WIRED, "mail/sub/tool.py")
        for text in ("LIMIT = 1  # zażółć\n", "LIMIT = 2\n"):   # the second pass: the source changed, the copy is stale
            source.write_text(text, encoding="utf-8", newline="")
            self.assertIn("_spiecie/mail/sub/tool.py differs", "\n".join(mc.check(d)))
            self.assertEqual(mc.check(d, write=True), [])
            self.assertEqual(copy.read_bytes(), text.encode())
            self.assertEqual(mc.check(d), [])

    def test_a4_the_repo_has_a_root_wiring(self):
        self.assertEqual(list(miniyaml.loads(source(".ai/domains/wiring.yaml"))), ["bindings"])

    def test_the_new_siblings_are_no_domains(self):
        d = self.repo()
        mc.check(d, write=True)
        self.assertEqual(sorted(check_okf.domain_files(d)), ["a", "b"])

    def test_addresses_match_the_isolation_guard(self):
        self.assertEqual(mc.CT_IP, constants(".ai/platform/engine/checks/kod/check_isolation.py", "CT_IP")[0])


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
