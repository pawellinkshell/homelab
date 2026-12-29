#!/usr/bin/env python3
"""Tests of check_isolation.py (HOM-1987) on a small repo: python3 test_check_isolation.py"""
import contextlib
import io
import json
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

    def errs(self, known=None):
        files = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file()]
        return ci.compare(ci.Guard(self.root, files).run(), known or {})

    def alpha(self, extra):
        """alpha's compose with more lines in service `web` (they start at line 9)."""
        self.write(M + "alpha/kod/docker-compose.yml", ALPHA + extra)
        return self.errs()

    def one(self, errs, *parts):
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
        self.one(errs, "yml:10: [token] ALPHA_BETA_TOKEN")
        self.assertNotIn("s3cret", errs[0])

    def test_env_example_token_without_value(self):
        self.write(M + "alpha/kod/.env.example", "BETA_API_KEY=s3cret-value\n")
        errs = self.errs()
        self.one(errs, ".env.example:1: [token] BETA_API_KEY")
        self.assertNotIn("s3cret", errs[0])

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
        known = {M + "alpha/kod/docker-compose.yml": {"mount": ["web /opt/beta/state:ro"]}}
        self.alpha("      - /opt/beta/state:/b:ro\n")
        self.assertEqual(self.errs(known), [])
        self.alpha("      - /opt/beta/state:/b\n")
        self.assertTrue(any("[mount] web /opt/beta/state:rw" in e for e in self.errs(known)))
        self.alpha("")
        self.one(self.errs(known), ci.KNOWN, "no longer occurs", "remove the entry")

    def test_names_in_infra_smoke_and_homepage(self):
        for rel in (".ai/infra/compute/x/kod/run", ci.SMOKE + "run.py", M + "homepage/kod/a.yaml"):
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
            self.assertIn("published block: alpha/module.yaml: bad", self.stan(good)[0])
        with mock.patch.object(ci.published, "expected", side_effect=KeyError("tile")):
            self.assertIn("cannot compare the block (KeyError", self.stan(good)[0])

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

    def test_main_reads_git_and_the_list(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        self.write(ci.KNOWN, json.dumps({"known": {}}))
        for extra, code, last in (("", 0, "OK (0"), ("      - /opt/beta:/b\n", 1, "FAIL (0")):
            self.alpha(extra)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(ci.main(self.root), code)
            self.assertIn("module isolation: " + last, out.getvalue().splitlines()[-1])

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
