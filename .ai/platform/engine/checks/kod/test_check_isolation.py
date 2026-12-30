#!/usr/bin/env python3
"""Tests of check_isolation.py (HOM-1987, HOM-2147) on a small repo: python3 test_check_isolation.py"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_isolation as ci  # noqa: E402

ALPHA = """services:
  web:
    image: x
    ports:
      - "192.168.51.12:7001:80"
    volumes:
      - ./data:/data
      - /opt/pub/alpha:/pub
"""
BETA = """services:
  api:
    image: y
    ports:
      - "192.168.51.12:7002:80"
"""
METRYKI = """services:
  metryki-rozmiary:
    image: z
    network_mode: none
    volumes:
      - ./rozmiary:/rozmiary
      - /opt:/host/opt:ro
      - /mnt/crucial:/host/crucial:ro
  metryki-stan:
    image: z
    volumes:
      - /opt/pub:/pub:ro
"""
PVE_OP = 'LANES = {"status": "auto", "deploy": "auto", "app-deploy": "auto", "ct101-op": "auto", "snapshot": "auto"}\n'
POLICY = """[targets.101]
read_units = ["x.service"]
snapshot = false
[apps]
cts = ["101"]
stacks = ["alpha"]
[deploy]
components = ["smoke"]
"""
# with the caller scope of HOM-2011, which says who may call and not what a module may ask for
POLICY_CALLERS = POLICY + """[isolation]
mode = "trial"
[callers.platform]
stacks = ["*"]
ops = ["self-update"]
"""
M = ci.MODULES


class Isolation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.write(M + "alpha/kod/docker-compose.yml", ALPHA)
        self.write(M + "beta/kod/docker-compose.yml", BETA)
        self.write(M + "beta/module.yaml", "state:\n  owns:\n    - /mnt/crucial/beta-data\n")
        self.write(M + "metryki/kod/docker-compose.yml", METRYKI)
        self.write(ci.PVE_OP, PVE_OP)
        self.write(ci.POLICY, POLICY)

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")

    def guard(self):
        files = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()]
        return ci.Guard(self.root, files).run().wiring()

    def errs(self, known=None):
        """Errors; every listed violation counts as present in the merge base."""
        known = known or {}
        return ci.compare(self.guard(), known, {(f, r, t) for f, rules in known.items() for r, ts in rules.items() for t in ts})[0]

    def found(self, rel, text):
        """{(rule, target)} of one file with this text."""
        self.write(rel, text)
        got = {(r, t) for f, r, t in self.guard().found if f == rel}
        (self.root / rel).unlink()
        return got

    def alpha(self, extra):
        """alpha's compose with more lines in service `web` (they start at line 9)."""
        self.write(M + "alpha/kod/docker-compose.yml", ALPHA + extra)
        return self.errs()

    def one(self, errs, *parts):
        if not any("[name]" in p for p in parts):       # the name rule reports the same line on its own
            errs = [e for e in errs if "[name] beta " not in e]
        self.assertEqual(len(errs), 1, errs)
        for p in parts:
            self.assertIn(p, errs[0])

    def test_clean_repo_passes(self):
        self.assertEqual(self.errs(), [])

    # A1
    def test_foreign_mount(self):
        self.one(self.alpha("      - /opt/beta/state:/b:ro\n"),
                 "alpha/kod/docker-compose.yml:9: [mount] web /opt/beta/state:ro")

    def test_relative_owned_and_parent_mounts(self):
        for src in ("../beta/state", "./../../opt/beta", "/mnt/crucial/beta-data/x", "/mnt/crucial", "/opt", "~/../opt/beta", "${UNSET_DIR}"):
            with self.subTest(src):
                self.one(self.alpha("      - %s:/b\n" % src), "yml:9: [mount] web ")

    def test_long_mount_and_env_file(self):
        self.one(self.alpha("      - type: bind\n        source: /opt/beta\n        target: /b\n"), "[mount] web /opt/beta:rw")
        self.one(self.alpha("    env_file: ../beta/.env\n"), "yml:9: [env_file] web /opt/beta/.env")

    def test_build_files(self):
        for lines in ("      dockerfile: ../beta/Dockerfile\n", "      context: ./../beta\n",
                      "      additional_contexts:\n        b: ../beta\n"):
            with self.subTest(lines):
                self.one(self.alpha("    build:\n" + lines), "[file] web /opt/beta")
        self.assertEqual(self.alpha("    build:\n      context: .\n      dockerfile: Dockerfile.x\n"), [])

    def test_include_files(self):
        self.one(self.alpha("include:\n  - path: ../beta/x.yml\n"), "[file] include /opt/beta/x.yml")
        self.one(self.alpha("include:\n  - path: x.yml\n    env_file: ../beta/.env\n"), "[env_file] include /opt/beta/.env")

    def test_import_from_another_module(self):
        for code in ('sys.path.insert(0, ".ai/modules/beta/kod")\n',
                     'sys.path.insert(0, os.path.join(HERE, "..", "..", "beta", "kod"))\n',
                     'P = ROOT / "modules" / "beta" / "kod"\n',
                     'sys.path.insert(0, str(Path(__file__).parents[2] / "beta" / "kod"))\n',
                     'P = Path(__file__).resolve().parent.parent.parent / "beta" / "kod"\n',
                     'P = HERE.parents[1].joinpath("beta", "kod")\n',
                     'P = os.path.join(os.path.dirname(os.path.dirname(HERE)), "beta", "kod")\n',
                     'P = MODS / "beta" / "kod"\n',
                     'P = f"{MODS}/beta/kod"\n'):
            for name in ("run.py", "test_run.py"):
                with self.subTest(code=code, name=name):
                    self.write(M + "alpha/kod/" + name, "import sys\n" + code)
                    self.one(self.errs(), name + ":2: [path] .ai/modules/beta/kod")
                    (self.root / M / "alpha/kod" / name).unlink()

    def test_other_module_forms_without_kod(self):
        for code, target in (('P = HERE.parents[1] / "beta" / "x.py"', ".ai/modules/beta/x.py"),
                             ("from beta.kod import run", ".ai/modules/beta"),
                             ('P = Path("/opt") / "beta" / "x"', "/opt/beta"),
                             ('P = os.path.join("/mnt/crucial", "beta-data")', "/mnt/crucial/beta-data")):
            with self.subTest(code):
                self.write(M + "alpha/kod/run.py", code + "\n")
                self.one(self.errs(), "run.py:1: [path] %s reaches" % target)
        self.write(M + "alpha/kod/run.py", 'P = HERE.parents[1] / "alpha" / "kod"\nQ = HERE.parent / "betamax"\n')
        self.assertEqual(self.errs(), [])

    def test_path_does_not_swallow_the_next_list_item(self):
        self.write(M + "alpha/kod/run.py", 'X = [".ai/modules/beta/kod/a.md", "ls"]\n')
        self.one(self.errs(), "[path] .ai/modules/beta/kod/a.md reaches")

    def test_own_path_address_and_token_pass(self):
        self.write(M + "alpha/kod/run.py",
                   'A = "/opt/alpha/x"\nB = ".ai/modules/alpha/kod"\nC = "http://192.168.51.12:7001"\nD = env["ALPHA_TOKEN"]\n')
        self.assertEqual(self.errs(), [])

    def test_networks_and_docker_socket(self):
        self.one(self.alpha("networks:\n  beta_default:\n    external: true\n"), "[network] external beta_default")
        self.one(self.alpha("    network_mode: container:api\n"), "[network] web container:api")
        self.one(self.alpha("      - /var/run/docker.sock:/s:ro\n"), "[docker.sock] web")

    # A2 and A6
    def test_foreign_address_and_token(self):
        self.one(self.alpha("    environment:\n      URL: http://192.168.51.12:7002/api\n"),
                 "yml:10: [address] 192.168.51.12:7002")
        errs = self.alpha("    environment:\n      ALPHA_BETA_TOKEN: s3cret-value\n")
        self.assertEqual([e.split("yml:10: ")[1].split(" reaches")[0] for e in errs], ["[name] beta", "[token] ALPHA_BETA_TOKEN"])
        self.assertNotIn("s3cret", "".join(errs))

    def test_env_example_token_without_value(self):
        self.write(M + "alpha/kod/.env.example", "BETA_API_KEY=s3cret-value\n")
        errs = self.errs()
        self.assertIn(".env.example:1: [token] BETA_API_KEY", errs[1])
        self.assertNotIn("s3cret", "".join(errs))

    def test_unreadable_compose_fails_without_its_text(self):
        self.write(M + "alpha/kod/docker-compose.yml", 'services:\n  web: {TOKEN: "s3cret-value\n')
        errs = self.errs()
        self.one(errs, "not readable as YAML")
        self.assertNotIn("s3cret", errs[0])

    # A3
    def test_pub_only_own_subfolder(self):
        for src in ("/opt/pub:/p:rw", "/opt/pub:/p", "/opt/pub:/p:ro", "/opt/pub/beta:/p", "/opt/pub/alpha/../beta:/p"):
            with self.subTest(src):
                self.one(self.alpha("      - %s\n" % src), "yml:9: web uses /opt/pub", "only /opt/pub/alpha")

    def test_pub_write_cannot_be_listed(self):
        self.alpha("      - /opt/pub:/p:rw\n")
        errs = self.errs({M + "alpha/kod/docker-compose.yml": {"mount": ["web /opt/pub:rw"]}})
        self.assertTrue(any("web uses /opt/pub:rw" in e for e in errs), errs)

    def test_state_reader_may_not_write_pub(self):
        self.write(M + "metryki/kod/docker-compose.yml", METRYKI.replace("/pub:ro", "/pub:rw"))
        self.one(self.errs(), "metryki-stan uses /opt/pub:rw")

    # A4
    def test_sizes_reader_needs_no_network_and_read_only(self):
        f = M + "metryki/kod/docker-compose.yml"
        self.write(f, METRYKI.replace("    network_mode: none\n", ""))
        self.one(self.errs(), "yml:2: metryki-rozmiary must have `network_mode: none`")
        self.write(f, METRYKI.replace("/host/opt:ro", "/host/opt"))
        self.one(self.errs(), "yml:7: metryki-rozmiary must mount /opt with :ro")

    def test_sizes_reader_may_mount_opt_but_not_build_from_it(self):
        self.write(M + "metryki/kod/docker-compose.yml", METRYKI.replace("    image: z\n    network_mode", "    build: ..\n    network_mode"))
        self.one(self.errs(), "[file] metryki-rozmiary /opt")

    def test_sizes_reader_mode_is_checked_on_the_resolved_path(self):
        f = M + "metryki/kod/docker-compose.yml"
        opt = "      - /opt:/host/opt:ro\n"
        for src in ("..", "./../", "${R:-/opt}", "~/../opt"):
            with self.subTest(src):
                self.write(f, METRYKI.replace("/opt:/host/opt:ro", src + ":/host/opt"))
                self.one(self.errs(), "yml:7: metryki-rozmiary must mount /opt with :ro")
                self.write(f, METRYKI.replace("/opt:/host/opt:ro", src + ":/host/opt:ro"))
                self.assertEqual(self.errs(), [])
        for new, extra, text in (
                ("      - type: bind\n        source: ..\n        target: /host/opt\n", "", "must mount /opt with :ro"),
                ("      - ${R}:/host/opt\n", "", "with :ro"),
                ("      - all:/host/opt\n", "volumes:\n  all:\n    driver_opts:\n      device: /opt\n", "must mount /opt with :ro"),
                ("    volumes_from:\n      - metryki-stan\n", "", "must not use volumes_from")):
            with self.subTest(new):
                text_in = METRYKI.replace(opt, "") if "volumes_from" in new else METRYKI.replace(opt, new)
                if "volumes_from" in new:
                    text_in = text_in.replace("    network_mode: none\n", "    network_mode: none\n" + new)
                self.write(f, text_in + extra)
                self.assertTrue(any("metryki-rozmiary " + text in e or text in e for e in self.errs()), self.errs())

    # A5
    def test_known_violation_passes_until_mode_changes_or_it_is_fixed(self):
        known = {M + "alpha/kod/docker-compose.yml": {"mount": ["web /opt/beta/state:ro"], "name": ["beta"]}}
        self.alpha("      - /opt/beta/state:/b:ro\n")
        self.assertEqual(self.errs(known), [])
        self.alpha("      - /opt/beta/state:/b\n")
        self.assertTrue(any("[mount] web /opt/beta/state:rw" in e for e in self.errs(known)))
        self.alpha("")
        self.assertEqual(self.errs(known), [])

    def test_names_in_infra_smoke_and_every_module(self):
        for rel in (".ai/infra/compute/x/kod/run", ci.SMOKE + "run.py", M + "homepage/kod/a.yaml", M + "alpha/kod/a.yaml"):
            with self.subTest(rel):
                self.write(rel, "# beta in a comment\nname: beta\n")
                self.one(self.errs(), rel + ":2: [name] beta")
                (self.root / rel).unlink()

    def stan(self, block, before="", after=""):
        self.write(ci.STAN, before + ci.published.BEGIN + block + ci.published.END + after)
        return self.errs()

    def test_generated_block_may_name_modules_only_while_it_is_current(self):
        spec = {"beta": {"path": "summary.json", "title": "Beta"}}
        good = "PUBLISHED = %s\n" % json.dumps(spec, ensure_ascii=False, indent=4)
        with mock.patch.object(ci.published, "expected", return_value=(spec, [])) as expected:
            self.assertEqual(self.stan(good), [])
            expected.assert_called_with(str(self.root))      # the checked tree, not this checkout
            # a name outside the block
            self.one(self.stan(good, before='X = "beta"\n'), ci.STAN + ":1: [name] beta")
            self.one(self.stan(good, after='X = "beta"\n'), "[name] beta")
            # a line or a module added by hand, an old block
            for block in (good + 'X = "alpha"\n', good.replace('"beta"', '"alpha"'), "PUBLISHED = {}\n"):
                with self.subTest(block=block):
                    errs = self.stan(block)
                    self.assertIn("published block: the block differs", errs[0])
                    self.assertEqual(any("[name] alpha" in e for e in errs), "alpha" in block)
            # no list entry waives it
            self.stan(good + "Y = 1\n")
            self.assertTrue(any("the block differs" in e for e in self.errs({ci.STAN: {"name": ["beta"]}})))
            # two blocks, and other rules inside a current block
            self.assertIn("cannot compare the block", self.stan(good + ci.published.END + ci.published.BEGIN)[0])
            spec["beta"]["title"] = "/opt/beta/x"
            self.one(self.stan("PUBLISHED = %s\n" % json.dumps(spec, ensure_ascii=False, indent=4)), "[path] /opt/beta/x")
        with mock.patch.object(ci.published, "expected", return_value=(spec, ["alpha/module.yaml: bad"])):
            self.assertIn("published block: published.py rejects a module.yaml", self.stan(good)[0])
        with mock.patch.object(ci.published, "expected", side_effect=KeyError("s3cret-value")):
            errs = self.stan(good)
            self.assertIn("cannot compare the block (KeyError)", errs[0])
            self.assertNotIn("s3cret", "".join(errs))

    def test_two_owners_of_one_folder(self):
        self.write(M + "alpha/module.yaml", "state:\n  owns:\n    - /mnt/crucial/beta-data/sub\n")
        self.one(self.errs(), "alpha/module.yaml:3: state.owns", "belongs to module beta")

    def test_host_ops_with_both_policy_shapes(self):
        for policy in (POLICY, POLICY_CALLERS):
            self.write(ci.POLICY, policy)
            for op, ok in (("status", True), ("app-deploy", True), ("snapshot", False), ("deploy", False), ("no-such-op", False)):
                with self.subTest(op=op, shape=len(policy)):
                    self.write(M + "alpha/module.yaml", "host_ops:\n  target: ct101\n  read:\n    - %s\n" % op)
                    errs = self.errs()
                    if ok:
                        self.assertEqual(errs, [])
                    else:
                        self.one(errs, "module.yaml:4: [host_op] ct101 " + op)

    # HOM-2147 A1: one hit and one non-hit of every new rule
    def test_name_in_an_identifier(self):
        for text, hit in (("BETA_URL = 1", True), ("read_beta_rows()", True), ("X = BETA", True), ("fetchBeta()", True),
                          ("betaUrl = 1", True), ("Beta otwiera dokument", False), ("ALPHABETA_URL = 1", False),
                          ("betamax_url = 1", False), ("alphabeta()", False), ("# BETA_URL", False), ("ALPHA_URL = 1", False)):
            with self.subTest(text):
                self.assertEqual(self.found(M + "alpha/kod/run.py", text + "\n"), {("name", "beta")} if hit else set())
        self.write(M + "beta-x/kod/a", "")
        self.assertEqual(self.found(M + "alpha/kod/run.py", "BETA_X_URL = 1\n"), {("name", "beta-x")})
        self.assertEqual(self.found(M + "beta-x/kod/run.py", "BETA_X_URL = 1\n"), set())

    def test_tailnet_address_of_another_unit(self):     # panel, an offer, or the hostname of its tailscale service
        self.write(M + "beta/module.yaml", "panel:\n  tailnet: docs\nprovides:\n  - name: api\n    kind: url\n    port: 1\n    tailnet: rest\n")
        self.write(".ai/platform/services/sejf/kod/docker-compose.yml",
                   "services:\n  ts:\n    image: tailscale/tailscale:1\n    hostname: vault\n  db:\n    image: a/b\n    hostname: inner\n")
        self.write(M + "metryki/kod/docker-compose.yml", METRYKI + "  ts:\n    image: tailscale/tailscale:1\n    hostname: alpha\n")
        for name, hit in (("docs", True), ("rest", True), ("vault", True), ("inner", False), ("nobody", False), ("alpha", False)):
            with self.subTest(name):
                self.assertEqual(self.found(M + "alpha/kod/run.py", 'U = "https://%s.tail0.ts.net/x"\n' % name),
                                 {("address", name + ".*.ts.net")} if hit else set())
        self.assertEqual(self.found(M + "alpha/kod/a.yaml", "# https://docs.tail0.ts.net\n"), set())
        self.assertEqual(self.found(M + "beta/kod/run.py", 'U = "https://docs.tail0.ts.net"\n'), set())

    def test_platform_and_infra_path_in_a_module(self):
        self.write(".ai/platform/engine/jev/card.md", "")
        self.write(".ai/infra/compute/beta/kod/x", "")
        jev = {("path", ".ai/platform/engine/jev")}
        for text, want in (("# copy of .ai/platform/engine/jev/kod/jev.py", jev),
                           ('P = ROOT / ".ai" / "platform" / "engine" / "jev"', jev),
                           ('P = HERE.parents[3] / "platform/engine/jev/kod"', jev),
                           ("P = '../../../platform/engine/jev/kod'", jev),
                           (".ai/platform/engine/s3cret-value/kod", {("path", ".ai/platform/engine")}),
                           (".ai/infra/compute/beta/kod/x", {("path", ".ai/infra/compute/beta")}),
                           ("the platform/engine folder", set()), ("https://x.ai/platform/engine/jev", set())):
            for name in ("run.py", "test_run.py"):
                with self.subTest(text=text, name=name):
                    self.write(".ai/platform/engine/README.md", "")
                    self.assertEqual(self.found(M + "alpha/kod/" + name, text + "\n"), want)
        self.assertEqual(self.found(ci.SMOKE + "run.py", "# .ai/platform/engine/jev/kod/jev.py\n"), set())

    def test_mount_of_a_folder_nobody_owns(self):
        self.one(self.alpha("      - /mnt/crucial/media:/m:ro\n"), "yml:9: [mount] web /mnt/crucial/media:ro")
        self.one(self.alpha("      - /opt/old:/m:ro\n"), "[mount] web /opt/old:ro")
        self.write(M + "alpha/module.yaml", "state:\n  owns:\n    - /mnt/crucial/media\n")
        self.assertEqual(self.alpha("      - /mnt/crucial/media/films:/m:ro\n      - /etc/localtime:/l:ro\n"), [])

    def test_compose_of_a_platform_unit(self):
        rel = ".ai/platform/services/sejf/kod/docker-compose.yml"
        text = "services:\n  web:\n    image: a/b\n    volumes:\n      - %s:/x:ro\n"
        self.assertEqual(self.found(rel, text % "/var/run/docker.sock"), set())    # only a platform unit may
        self.assertEqual(self.found(rel, text % "./data"), set())
        self.assertEqual(self.found(rel, text % "/opt/beta/x"), {("mount", "web /opt/beta/x:ro")})

    # HOM-2147 A2
    def test_image_of_a_registry_is_not_a_module(self):
        for image, more, hit in (("gtstef/beta@sha256:0a", "", False), ("ghcr.io/x/beta:1", "", False),
                                 ("beta-x:local", "", True), ("homelab/beta:1", "", True), ("x/beta:local", "", True),
                                 ("beta:1", "", True), ("x/beta:1", "    build: .\n", True)):
            with self.subTest(image=image, more=more):
                self.write(M + "alpha/kod/docker-compose.yml", ALPHA.replace("image: x\n", "image: %s\n%s" % (image, more)))
                errs = self.errs()
                if hit:
                    self.one(errs, "yml:3: [name] beta")
                else:
                    self.assertEqual(errs, [])
        self.one(self.alpha("  beta:\n    image: gtstef/beta:1\n"), "yml:9: [name] beta")      # only the value of image:

    def domain(self, wiring, needs="needs:\n  - name: api\n    kind: url\n    services: [web]\n"):
        self.write(M + "beta/module.yaml", "provides:\n  - name: api\n    kind: url\n    service: api\n    port: 80\n")
        self.write(M + "alpha/module.yaml", needs)
        for m in ("alpha", "beta"):
            self.write(M + m + "/kod/manifest.json", '{"ct": "101"}\n')
        self.write(".ai/domains/d/domena.yaml", "name: d\n")
        self.write(".ai/domains/d/wiring.yaml", "domain: d\nmodules: [alpha, beta]\n" + wiring)

    BOUND = "bindings:\n  - need: alpha/api\n    offer: beta/api\n"

    def test_wired_files_equal_the_output_of_the_generator(self):
        self.domain(self.BOUND)
        out = ".ai/domains/_spiecie/alpha/docker-compose.override.yml"
        self.one(self.errs(), out + ":1: module_contracts.py rejects")
        owners = {M + m: (None, self.guard().meta[m]) for m in ("alpha", "beta")}
        files, errors = ci.module_contracts.wiring_files(str(self.root), owners)
        self.assertEqual((errors, list(files)), ([], [out]))
        self.write(out, files[out])
        self.assertEqual(self.errs(), [])
        self.write(out, files[out] + "# s3cret-value\n")
        errs = self.errs({out: {"path": ["x"]}})
        self.one(errs, out)
        self.assertNotIn("s3cret", errs[0])

    def test_wrong_bindings_fail_without_their_text(self):
        for wiring in ("bindings: []\n", self.BOUND.replace("beta/api", "beta/s3cret-value"), self.BOUND.replace("alpha/api", "s3cret-value/api"),
                       "bindings:\n  - s3cret-value\n", "bindings: s3cret-value\n", "bindings: {a: 's3cret-value\n"):
            with self.subTest(wiring):
                self.domain(wiring)
                errs = self.errs()
                self.assertTrue(errs)
                self.assertNotIn("s3cret", "".join(errs))
        self.domain("bindings: []\n")
        self.write(".ai/domains/wiring.yaml", "bindings:\n  - need: modules/alpha/api\n    offer: modules/beta/api\n")
        self.assertIn(".ai/domains/wiring.yaml:1: module_contracts.py rejects", self.errs()[0])     # not the common parent

    def test_parent_names_only_children_that_offer(self):
        self.domain("bindings: []\n", needs="tile: x\n")
        for text, want in (("name: beta", set()), ("BETA_ROWS = 1", set()), ("name: alpha", {("name", "alpha")}),
                           ("name: metryki", {("name", "metryki")}), ('P = "/opt/beta/x"', {("path", "/opt/beta/x")}),
                           ('P = ".ai/modules/beta/kod"', {("path", ".ai/modules/beta/kod")}),
                           ('U = "http://192.168.51.12:7002"', {("address", "192.168.51.12:7002")}),
                           ('T = env["BETA_TOKEN"]', {("token", "BETA_TOKEN")}), ('P = "/opt/d/x"', set())):
            with self.subTest(text):
                self.assertEqual(self.found(".ai/domains/d/kod/run.py", text + "\n"), want)
        self.assertEqual(self.found(".ai/domains/_spiecie/d/kod/run.py", "name: alpha\n"), set())
        self.assertEqual(self.found(".ai/domains/d/kod/docker-compose.yml", "services:\n  x:\n    image: a/b\n    volumes:\n      - /opt/beta:/b\n"),
                         {("mount", "x /opt/beta:rw")})

    def main(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ci.main(self.root)
        return code, out.getvalue()

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
                       cwd=self.root, check=True, capture_output=True)

    # HOM-2147 A3 and A4
    def test_main_waives_only_what_the_merge_base_has(self):
        self.write(ci.KNOWN, json.dumps({"known": {}}))
        self.git("init", "-q")
        with mock.patch.dict(os.environ, {"HOMELAB_BASE": "main"}):
            self.assertIn("OK (0 known", self.main()[1])
            entry = {M + "alpha/kod/docker-compose.yml": {"mount": ["web /opt/beta:rw"], "name": ["beta"]}}
            self.write(ci.KNOWN, json.dumps({"known": entry}))
            code, out = self.main()     # no commit, so no base
            self.assertEqual(code, 2)
            self.assertIn("FAIL no merge base", out)
            self.git("add", ".")
            self.git("commit", "-qm", "clean")
            self.git("branch", "-M", "main")
            self.git("checkout", "-qb", "work")
            # A4: an entry without its violation
            code, out = self.main()
            self.assertEqual(code, 0)
            self.assertRegex(out, r"(?s)^WARN .*no longer occurs.*module isolation: OK \(0 known violations left\)\n$")
            # A3: listed, but the base version has no such violation
            self.alpha("      - /opt/beta:/b\n")
            code, out = self.main()
            self.assertEqual(code, 1)
            self.assertIn("yml:9: [mount] web /opt/beta:rw reaches outside its module; it is not in the merge base", out)
            self.git("commit", "-qam", "violation")
            self.assertEqual(self.main()[0], 1)      # a commit of the branch is not the base
            self.git("branch", "-f", "main", "work")
            self.assertEqual(self.main(), (0, "module isolation: OK (2 known violations left)\n"))
            # in the base, but not on the list
            self.write(ci.KNOWN, json.dumps({"known": {}}))
            code, out = self.main()
            self.assertEqual(code, 1)
            self.assertIn("FAIL (0 known", out)

    def test_skipped_files_are_the_ones_module_contracts_compares(self):   # HOM-2123
        sys.path.insert(0, str(ci.ROOT / ".ai" / "platform" / "engine" / "okf" / "kod"))
        import module_contracts as mc
        self.assertEqual(set(ci.GENERATED), {*mc.SMOKE_DATA, mc.DOCKER_DATA})

    def test_real_list_is_sorted(self):
        known = json.loads((ci.ROOT / ci.KNOWN).read_text(encoding="utf-8"))["known"]
        self.assertEqual(list(known), sorted(known))
        for rules in known.values():
            for targets in rules.values():
                self.assertEqual(targets, sorted(set(targets)))


if __name__ == "__main__":
    unittest.main()
