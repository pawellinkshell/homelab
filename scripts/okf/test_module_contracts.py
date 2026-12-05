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

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts", "smoke"))
import miniyaml  # noqa: E402
import module_contracts as mc  # noqa: E402
import service_facts as sf  # noqa: E402
import smoke  # noqa: E402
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


def tree(owners, policy=POLICY):
    """A repo with owners: {rel owner folder: (code_refs, module.yaml text)}."""
    d = tempfile.TemporaryDirectory()

    def put(rel, text):
        path = os.path.join(d.name, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    put("deploy/pve-op/policy.toml", policy)
    put("scripts/smoke/smoke.py", SMOKE_PY)
    put("deploy/app/manifest.json", '{"ct": "101"}')
    put("deploy/app/docker-compose.yml", "services:\n  web:\n    image: x\n")
    put("deploy/comp/manifest.json", '{"targets": ["pve"]}')
    for owner, (refs, text) in owners.items():
        put(f"{owner}/card.md", CARD.format(refs=refs))
        put(f"{owner}/module.yaml", text)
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
        self.assertEqual(errors(only_smoke, refs="scripts/x/**, deploy/bramka/automatyki/**",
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


# --- parity with the lists the runners hold today (replaced runner by runner, T5) -------------
# shortcut: runs on scripts/okf changes and --all, not when only a runner changes; each runner's
# T5 PR replaces its part.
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


def runner_check(stack, label, fn, manifest):
    """A smoke.py STACKS entry as a module.yaml check, from the values its closure holds."""
    kind = fn.__qualname__.split(".")[0]
    cells = dict(zip(fn.__code__.co_freevars, (c.cell_contents for c in fn.__closure__ or ())))
    out = {"name": label}
    if kind == "simple":
        url = cells["url"]
        if url.startswith(smoke.ZDROWIE + "/"):
            out.update(kind="gate", path=url[len(smoke.ZDROWIE) + 1:])
        else:
            m = re.match(rf"http://{re.escape(smoke.APPS)}:(\d+)(/.*)$", url)
            out.update(kind="http", port=int(m.group(1)), path=m.group(2))
        if cells["want_body"] is not None:
            out["body"] = cells["want_body"].decode()
        if cells["want_status"] != 200:
            out["status"] = cells["want_status"]
    elif kind == "wyoming":
        out.update(kind="wyoming", port=cells["port"], want=cells["want"].decode())
    elif kind == "kontenery":
        assert cells["stack"] == stack and cells["host"] is None, (stack, cells)
        out["kind"] = "containers"
    elif kind == "jednostka":
        assert [cells["target"]] == manifest["targets"], (stack, cells)
        out.update(kind="units", unit=cells["unit"])
        if cells["oneshot"]:
            out["oneshot"] = True
    else:
        assert getattr(smoke, fn.__name__) is fn, (stack, label)
        out.update(kind="custom", fn=fn.__name__)
    return out


PBS_OWNER = {"immich-library-auto": "immich", "documents-auto": "paperless", "mail-auto": "poczta",
             "zdrowie-auto": "zdrowie", "nas-auto": None, "media-library-auto": None}
OFFSITE_OWNER = {"immich": "immich", "dokumenty": "paperless", "poczta": "poczta",
                 "zdrowie/surowe": "zdrowie", "zrzuty": None}


def runner_pbs():
    """{stack: [pbs entry without order, with the script position]} from immich-pbs-backup."""
    text = source("deploy/nightly-backup/immich-pbs-backup")
    var = dict(re.findall(r'^(\w+)="\$CRUCIAL/([\w./-]+)"', text, re.M))
    out, end = {}, 0
    pattern = (r'([\w-]+\.pxar):"\$(?:CRUCIAL/)?([\w./-]+)".*?--backup-id\s+(\S+).*?'
               r'\$\{KEEP_(LONG|MEDIA)\[@\]\}')
    for pos, m in enumerate(re.finditer(pattern, text, re.S)):
        archive, ref, bid, keep = m.groups()
        folder = var.get(ref, ref)
        entry = {"folder": folder, "id": bid, "archive": archive, "keep": keep.lower()}
        if f'! -d "$CRUCIAL/{folder}"' in text:
            entry["required"] = True
        if "document_exporter" in text[end:m.start()]:
            entry["before"] = "paperless-export"
        end = m.end()
        out.setdefault(PBS_OWNER[bid], []).append((pos, entry))
    return out


def runner_stacks():
    """(stacks the smoke runner names, stacks any runner names)."""
    with open(os.path.join(ROOT, "scripts/smoke/smoke.json"), encoding="utf-8") as f:
        known = set(json.load(f)) - {"wylaczone", "oczekiwane"}
    checks = known | set(smoke.STACKS) | set(e2e.STRONY) | set(e2e.STOSY) | set(e2e.BEZ_E2E)
    (dumps,) = constants("deploy/nightly-backup/zrzuty-baz", "STACKS")
    names, tiles = constants("deploy/homepage/hoststats/dziedziny/aktualizacje.py",
                             "STACK_NAMES", "CONTAINER_TILES")
    (dump_names,) = constants("deploy/homepage/hoststats/dziedziny/kopie.py", "DUMPS_NAMES")
    other = set().union(renowacja.AUTO, renowacja.SCALENIA, renowacja.KOMPONENTY, renowacja.RECZNE,
                        runner_pbs(), OFFSITE_OWNER.values(), dumps, names, tiles, dump_names)
    return checks, checks | (other - {None})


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
            stacks = {m.group(1) for m in (mc.DEPLOY_REF.match(str(r)) for r in refs) if m}
            if not stacks:  # such an owner may carry smoke only
                if name in checks:
                    out.append(owner)
            elif len(stacks) == 1:
                stack = stacks.pop()
                if stack in every and os.path.exists(os.path.join(ROOT, "deploy", stack, "manifest.json")):
                    out.append(owner)
    return out


class Parity(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.owners, cls.errors = mc.load(ROOT)

    def each(self):
        for owner, (stack, data) in sorted(self.owners.items()):
            path = os.path.join(ROOT, "deploy", stack, "manifest.json")
            manifest = json.loads(source(path)) if os.path.exists(path) else {}
            with self.subTest(owner):
                yield stack, data, manifest

    def test_repo_files_are_valid(self):
        self.assertEqual(self.errors, [])
        self.assertTrue(self.owners)

    def test_every_owner_a_runner_names_has_the_file(self):
        self.assertEqual(missing(self.owners), [])
        # a removed file is noticed, also of an owner without deploy code
        gone = {".ai/modules/homeassistant", ".ai/modules/immich"}
        self.assertEqual(missing(set(self.owners) - gone), sorted(gone))

    def test_smoke(self):
        with open(os.path.join(ROOT, "scripts/smoke/smoke.json"), encoding="utf-8") as f:
            config = json.load(f)
        for stack, data, manifest in self.each():
            own = data.get("smoke", {})
            self.assertEqual(own.get("checks", []),
                             [runner_check(stack, label, fn, manifest) for label, fn in smoke.STACKS.get(stack, [])])
            self.assertEqual(own.get("known"), config.get(stack))
            page = own.get("e2e", {})
            key = page.get("name", stack)
            if "port" in page:
                self.assertEqual((f"{e2e.GATE}:{page['port']}/", page["expect"]), e2e.STRONY.get(key))
                self.assertEqual(e2e.STOSY.get(stack), [f"{key} strona"] if manifest else None)
                self.assertNotIn(stack, e2e.BEZ_E2E)
            else:
                self.assertEqual(page.get("none"), e2e.BEZ_E2E.get(stack))
                self.assertNotIn(stack, e2e.STRONY)
                self.assertNotIn(stack, e2e.STOSY)

    def test_deploy_mode(self):
        for stack, data, _ in self.each():
            if stack in renowacja.RECZNE:
                want = {"mode": "manual", "why": renowacja.RECZNE[stack]}
            elif stack in renowacja.AUTO | renowacja.KOMPONENTY:
                want = {"mode": "auto"}
            elif stack in renowacja.SCALENIA:
                want = {"mode": "after-owner-merge"}
            else:
                want = None
            self.assertEqual(data.get("deploy"), want)

    def test_backup(self):
        pbs, orders = runner_pbs(), []
        sources, optional, excludes = constants("deploy/nightly-backup/kopia-poza-domem",
                                                "SOURCES", "OPTIONAL_SOURCES", "EXCLUDES")
        self.assertEqual(set(sources + optional), set(OFFSITE_OWNER))
        (dumps,) = constants("deploy/nightly-backup/zrzuty-baz", "STACKS")
        dump_orders = []
        for stack, data, _ in self.each():
            backup = data.get("backup", {})
            mine = sorted(backup.get("pbs", []), key=lambda e: e["order"])
            self.assertEqual([{k: v for k, v in e.items() if k != "order"} for e in mine],
                             [e for _, e in pbs.get(stack, [])])
            orders += [(e["order"], pos) for e, (pos, _) in zip(mine, pbs.get(stack, []))]
            want = []
            for folder in sources + optional:
                if OFFSITE_OWNER[folder] == stack:
                    entry = {"folder": folder}
                    if folder in optional:
                        entry["optional"] = True
                    below = [x.split(f"/{folder}/", 1)[1] for x in excludes if f"/{folder}/" in x]
                    if below:
                        entry["exclude"] = below
                    want.append(entry)
            self.assertEqual(backup.get("offsite", []), want)
            dump = dict(backup.get("dump") or {})
            if stack in dumps:
                compose_dir, db, files = dumps[stack]
                self.assertEqual(compose_dir, f"/opt/{stack}")
                dump_orders.append((dump.pop("order"), list(dumps).index(stack)))
                expected = {"kind": "postgres", "db": db}
                if files:
                    expected["files"] = {"service": files[0], "path": files[1]}
                self.assertEqual(dump, expected)
            else:
                self.assertEqual(dump, {})
        for pairs in (orders, dump_orders):
            self.assertEqual([p for _, p in sorted(pairs)], sorted(p for _, p in pairs))

    def test_hoststats(self):
        updates = "deploy/homepage/hoststats/dziedziny/aktualizacje.py"
        names, tiles, pinned = constants(updates, "STACK_NAMES", "CONTAINER_TILES", "PINNED_BY")
        (dump_names,) = constants("deploy/homepage/hoststats/dziedziny/kopie.py", "DUMPS_NAMES")
        for stack, data, _ in self.each():
            own = data.get("hoststats", {})
            self.assertEqual(own.get("name"), names.get(stack))
            self.assertEqual(own.get("dump_name"), dump_names.get(stack))
            self.assertEqual(own.get("update_tile", False), stack in tiles)
            compose = os.path.join(ROOT, "deploy", stack, "docker-compose.yml")
            services = miniyaml.load(compose)["services"] if os.path.exists(compose) else {}
            container = {s: (v or {}).get("container_name", f"{stack}-{s}-1") for s, v in services.items()}
            if stack in tiles:
                self.assertEqual(sorted(container.values()), sorted(tiles[stack]))
            self.assertEqual({container[s]: why for s, why in own.get("pinned", {}).items()},
                             {c: why for c, why in pinned.items() if c in container.values()})


if __name__ == "__main__":
    unittest.main()
