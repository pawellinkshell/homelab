#!/usr/bin/env python3
"""Tests for miniyaml.py and service_facts.py (HOM-380)."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import miniyaml  # noqa: E402
import service_facts as sf  # noqa: E402

ROOT = sf.ROOT

COMPOSE = """# comment
services:
  web:
    image: example/web:1.2.3@sha256:abc
    ports:
      - "192.168.51.12:8000:8000"
    volumes:
      - ./data:/data
      - /mnt/crucial/foo/media:/media:ro
      - ./sekrety/web:/sekrety:ro
    environment:
      SECRET: ${FOO_SECRET:?set in .env}
      DPI: 150
      TOOLS_ALLOW: >-
        list_a,get_b,
        search_c
    mem_limit: 1g
    read_only: true
  ts:
    image: tailscale/tailscale:v1.0.0
    hostname: foo
    environment:
      - TS_AUTHKEY=${TS_AUTHKEY:-}
"""
ENV_EXAMPLE = "# comment\nFOO_SECRET=do-not-print-me\nTS_AUTHKEY=\n"
SERVICES_YAML = """- Grupa:
    - Foo:
        href: http://192.168.51.12:8000
        widget:
          type: customapi
    - Inne:
        href: http://192.168.51.12:9999
    - Zdalnie:
        tailscale: foo.tail0.ts.net
"""
BACKUP = json.dumps({"pbs": [{"stack": "foo", "folder": "foo", "id": "foo-auto", "archive": "foo.pxar",
                              "before": "export"}], "offsite": []})
INVARIANTS = """service: foo
invariants:
  - id: dpi
    check:
      kind: env_equals
      container: web
      name: DPI
      value: "150"
  - id: ro
    check:
      kind: env_items_exclude
      container: web
      name: TOOLS_ALLOW
      pattern: "^(create|delete)_"
  - id: mem
    check:
      kind: key_set
      containers: [web]
      key: mem_limit
  - id: ports
    check:
      kind: ports_bound_to
      ip: 192.168.51.12
"""


COMPUTE_CARD = """---
type: lxc
vmid: 101
node: okf:infra/nodes/pve
ip: 192.168.51.11
---
# CT 101
"""
MODULE_CARD = """---
type: Module
code_refs: [deploy/foo/**]
---
# m
"""


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class MiniYaml(unittest.TestCase):
    def test_subset(self):
        d = miniyaml.loads(COMPOSE)
        web = d["services"]["web"]
        self.assertEqual(web["ports"], ["192.168.51.12:8000:8000"])
        self.assertEqual(web["environment"]["DPI"], 150)
        self.assertEqual(web["environment"]["TOOLS_ALLOW"], "list_a,get_b, search_c")
        self.assertIs(web["read_only"], True)
        self.assertEqual(d["services"]["ts"]["environment"], ["TS_AUTHKEY=${TS_AUTHKEY:-}"])

    def test_flow_and_seq_of_maps(self):
        d = miniyaml.loads("a: [x, 'y, z']\nb: {k: v}\nc:\n- n: 1\n  m: [2]\n- |\n  line\n")
        self.assertEqual(d, {"a": ["x", "y, z"], "b": {"k": "v"}, "c": [{"n": 1, "m": [2]}, "line\n"]})

    def test_anchors_aliases_merge(self):
        text = ("x-common: &common\n  restart: unless-stopped\n  environment:\n    A: \"1\"\n"
                "services:\n  one:\n    <<: *common\n    restart: always\n  two:\n    image: i\n    <<: *common\n"
                "list:\n  - &item {k: v}\n  - *item\nscalar: &s hello\nagain: *s\nmany:\n  <<: [*common, {extra: 1}]\n")
        d = miniyaml.loads(text)
        self.assertEqual(d["services"]["one"], {"restart": "always", "environment": {"A": "1"}})
        self.assertEqual(d["services"]["two"], {"image": "i", "restart": "unless-stopped", "environment": {"A": "1"}})
        self.assertEqual(d["list"], [{"k": "v"}, {"k": "v"}])
        self.assertEqual(d["again"], "hello")
        self.assertEqual(d["many"], {"restart": "unless-stopped", "environment": {"A": "1"}, "extra": 1})
        d["services"]["one"]["environment"]["A"] = "changed"
        self.assertEqual(d["services"]["two"]["environment"]["A"], "1")  # aliases are copies

    def test_multi_line_flow(self):
        d = miniyaml.loads('cmd: ["--a", "${X:-1}",  # note\n      "--b"]\nnext:\n  - [1,\n     2]\n  - {k: v,\n     l: w}\n')
        self.assertEqual(d, {"cmd": ["--a", "${X:-1}", "--b"], "next": [[1, 2], {"k": "v", "l": "w"}]})

    def test_a_plain_integer_key_is_an_int(self):  # HOM-816
        d = miniyaml.loads('a:\n  0:\n    x\n  "1": one\n  v2: two\nb: {3: three}\nc:\n- 4: four\n')
        self.assertEqual(d, {"a": {0: "x", "1": "one", "v2": "two"}, "b": {3: "three"},
                             "c": [{4: "four"}]})

    def test_unsupported_raises(self):
        for text in ("a: !tag x\n", "a: *missing\n", "a: [1,\n", "a:\n  <<: plain\n"):
            with self.assertRaises(ValueError, msg=text):
                miniyaml.loads(text)

    def test_matches_pyyaml_on_repo_files(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("no PyYAML (CI has it)")
        # Tracked files only: the main checkout keeps gitignored worktree copies under .ai (HOM-486).
        out = subprocess.run(["git", "ls-files", "--", "deploy/*docker-compose.y*ml", ".ai/modules/*/kod/docker-compose.y*ml", ".ai/orca/*.yaml"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
        rels = [sf.HOMEPAGE_SERVICES] + out.split()
        self.assertIn(".ai/modules/tailnet/kod/docker-compose.yml", rels)
        self.assertIn(".ai/modules/paperless/kod/docker-compose.yml", rels)
        for rel in sorted(rels):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                text = f.read()
            self.assertEqual(miniyaml.loads(text), yaml.safe_load(text), rel)


P = ".ai/platform/services/"  # platform agent folders (HOM-1457)


class Generate(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        write(self.root, "deploy/foo/docker-compose.yml", COMPOSE)
        write(self.root, "deploy/foo/.env.example", ENV_EXAMPLE)
        write(self.root, "deploy/foo/manifest.json", '{"ct": "101", "files": [{"src": "docker-compose.yml"}]}')
        write(self.root, sf.HOMEPAGE_SERVICES, SERVICES_YAML)
        write(self.root, ".ai/platform/services/nightly-backup/kod/moduly.json", BACKUP)
        write(self.root, P + "foo/agent/agent.yaml", "service: foo\nkind: service\n")
        write(self.root, P + "foo/agent/invariants.yaml", INVARIANTS)

    def test_facts(self):
        out = sf.generate("foo", self.root)
        self.assertIn("`example/web`", out)
        self.assertNotIn("1.2.3", out)
        self.assertNotIn("sha256", out)
        self.assertIn("192.168.51.12:8000 → 8000", out)
        self.assertIn("`/mnt/crucial/foo/media` (ro)", out)
        self.assertIn("`FOO_SECRET` (required)", out)
        self.assertIn("„Grupa” → „Foo” (widget `customapi`)", out)
        self.assertIn("„Grupa” → „Zdalnie”", out)
        self.assertNotIn("Inne", out)
        self.assertIn("PBS `host/foo-auto`", out)
        self.assertIn("before the copy: step `export`", out)
        self.assertIn("CT 101", out)

    def test_unbound_port_tile_nested_timer_and_full_archive_name(self):
        # HOM-1073 A1: tile on a 0.0.0.0 port, timer in a subfolder, hyphenated archive name.
        write(self.root, "deploy/foo/docker-compose.yml", 'services:\n  web:\n    ports:\n      - "2283:2283"\n'
              "    volumes:\n      - /mnt/crucial/foo/media:/media\n")
        write(self.root, ".ai/infra/compute/docker/card.md", COMPUTE_CARD)
        write(self.root, sf.HOMEPAGE_SERVICES, "- Grupa:\n    - Foo:\n        href: http://192.168.51.11:2283\n"
              "    - Obcy:\n        href: http://192.168.51.11:22830\n"
              "    - Telefon:\n        href: https://github.com/o/homelab/blob/main/deploy/bar/README.md\n")
        write(self.root, "deploy/bar/asus/bar.timer", "[Timer]\nOnCalendar=*-*-* 02:05:00\n")
        write(self.root, ".ai/platform/services/nightly-backup/kod/job", 'x media-library.pxar:"$CRUCIAL/foo/media" --backup-id foo-auto\n')
        out = sf.generate("foo", self.root)
        self.assertIn("„Grupa” → „Foo”", out)
        self.assertNotIn("Obcy", out)
        self.assertIn("archive `media-library.pxar`", out)
        host = sf.generate("bar", self.root)
        self.assertIn("`asus/bar.timer`", host)
        self.assertIn("- `bar.timer`: `*-*-* 02:05:00`", host)
        self.assertIn("„Grupa” → „Telefon”", host)

    def test_image_tag_bump_keeps_output(self):
        # HOM-380 review: Renovate bumps tags and digests without regenerating generated.md.
        before = sf.generate("foo", self.root)
        write(self.root, "deploy/foo/docker-compose.yml",
              COMPOSE.replace("web:1.2.3@sha256:abc", "web:1.3.0@sha256:def").replace("v1.0.0", "v1.1.0"))
        self.assertEqual(sf.generate("foo", self.root), before)
        self.assertEqual(sf.image_ref("localhost:5000/a/b:1.2@sha256:x"), "localhost:5000/a/b")

    def test_drift_fails_only_when_inputs_change(self):
        # a backup data file with no module.yaml in the tree is itself a finding (HOM-1031)
        os.remove(os.path.join(self.root, ".ai/platform/services/nightly-backup/kod/moduly.json"))
        write(self.root, P + "foo/agent/generated.md", "stale\n")
        old_root = sf.ROOT
        sf.ROOT = self.root
        self.addCleanup(setattr, sf, "ROOT", old_root)
        cases = ((["docs/x.md"], 0), (["deploy/foo/docker-compose.yml"], 1),
                 ([sf.HOMEPAGE_SERVICES], 1), ([P + "foo/agent/card.md"], 1), (None, 1))
        for changed, rc in cases:
            with unittest.mock.patch.object(sf, "changed_since", return_value=changed and set(changed)):
                self.assertEqual(sf.main(["foo"]), rc, changed)
        with unittest.mock.patch.object(sf, "changed_since", return_value={"deploy/foo/docker-compose.yml"}), \
                unittest.mock.patch.dict(os.environ, {"PR_AUTHOR": "renovate[bot]"}):
            self.assertEqual(sf.main(["foo"]), 0)

    def test_runtime_from_compute_card(self):
        # HOM-872 A1: ct 101 in the manifest + a compute card with vmid 101 -> Runtime section.
        write(self.root, ".ai/infra/compute/krytyczne/card.md", COMPUTE_CARD)
        out = sf.generate("foo", self.root)
        self.assertIn("## Runtime", out)
        self.assertIn("- LXC 101, node `pve`, IP `192.168.51.11`", out)
        self.assertIn("`.ai/infra/compute/krytyczne/card.md`", out)
        self.assertTrue(out.rstrip("\n").endswith("card.md`)"), "Runtime is the last section")

    def test_no_matching_compute_card_keeps_output(self):
        # HOM-872 A2: no compute card, or none with the manifest's ct, leaves the output as it was.
        before = sf.generate("foo", self.root)
        self.assertNotIn("Runtime", before)
        write(self.root, ".ai/infra/compute/inny/card.md", COMPUTE_CARD.replace("vmid: 101", "vmid: 102"))
        self.assertEqual(sf.generate("foo", self.root), before)

    def test_module_generated_md_drift(self):
        # HOM-872 A3: a module card with code_refs deploy/foo/** gets .ai/modules/m/generated.md;
        # when it differs, the check exits 1 and names the file.
        # a backup data file with no module.yaml in the tree is itself a finding (HOM-1031)
        os.remove(os.path.join(self.root, ".ai/platform/services/nightly-backup/kod/moduly.json"))
        write(self.root, P + "foo/agent/generated.md", sf.stamp(sf.generate("foo", self.root), None))
        write(self.root, ".ai/modules/m/card.md", MODULE_CARD)
        write(self.root, ".ai/modules/m/generated.md", "stale\n")
        old_root = sf.ROOT
        sf.ROOT = self.root
        self.addCleanup(setattr, sf, "ROOT", old_root)
        with unittest.mock.patch.object(sf, "changed_since", return_value=None):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(sf.main([]), 1)
            self.assertIn("FAIL .ai/modules/m/generated.md differs", buf.getvalue())
            self.assertNotIn(P + "foo/agent/generated.md differs", buf.getvalue())
            self.assertIn("m", sf.module_targets(self.root))
            write(self.root, ".ai/modules/m/generated.md", sf.stamp(sf.generate("foo", self.root), None))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(sf.main([]), 0, buf.getvalue())
        self.assertIn(".ai/infra/compute/", sf.inputs_of("foo"))
        self.assertIn(".ai/modules/", sf.inputs_of("foo"))

    def test_never_prints_env_values(self):
        self.assertNotIn("do-not-print-me", sf.generate("foo", self.root))

    def test_tailnet_name_from_a_generated_env_file(self):  # HOM-2161
        write(self.root, "deploy/foo/docker-compose.yml", "services:\n  a:\n    image: tailscale/tailscale:v1\n"
              "    env_file: [./ts/a.conf]\n  b:\n    image: tailscale/tailscale:v1\n    env_file: [./b.env]\n")
        write(self.root, ".ai/domains/_spiecie/foo/ts/a.conf", "TS_HOSTNAME=photos\n")
        out = sf.generate("foo", self.root)
        self.assertIn("- Tailnet names: `photos`\n", out)
        self.assertIn("- `b` secret files: `./b.env`", out)
        self.assertNotIn("`a` secret files", out)

    def test_generated_wiring_files_count_as_the_stack(self):  # HOM-2161
        d = ".ai/domains/_spiecie/foo/"
        write(self.root, d + "docker-compose.override.yml", 'services:\n  web:\n    environment:\n'
              '      NEED_KEY: "${NEED_TOKEN:?missing}"\n    volumes:\n      - "/mnt/crucial/wired/in:/in:rw"\n')
        write(self.root, d + "env.example", "NEED_TOKEN=do-not-print-me\n")
        write(self.root, d + "__pycache__/x.cpython-313.pyc", "")   # left by a test that imports a supplied .py
        out = sf.generate("foo", self.root)
        self.assertRegex(out, r"- `web`: .*`/mnt/crucial/foo/media` \(ro\).*`/mnt/crucial/wired/in`")
        self.assertRegex(out, r"No nightly copy found for: .*`/mnt/crucial/wired/in`")
        self.assertRegex(out, r"from `.env.example`\): .*`NEED_TOKEN`")
        self.assertIn("`NEED_TOKEN` (required)", out)
        self.assertRegex(out, r"  - `web`: .*\bDPI\b.*\bNEED_KEY\b")
        self.assertIn("- Generated, from `.ai/domains/_spiecie/foo/`: `docker-compose.override.yml`, `env.example`", out)
        self.assertNotIn("do-not-print-me", out)

    def test_uncovered_crucial_folder(self):
        os.remove(os.path.join(self.root, ".ai/platform/services/nightly-backup/kod/moduly.json"))
        self.assertIn("No nightly copy found for: `/mnt/crucial/foo/media`", sf.generate("foo", self.root))

    def test_subfolder_copies(self):
        # HOM-385: a copy of a subfolder covers only that subfolder; offsite entries count.
        os.remove(os.path.join(self.root, ".ai/platform/services/nightly-backup/kod/moduly.json"))
        write(self.root, ".ai/platform/services/nightly-backup/kod/backup", 'M="$CRUCIAL/foo/media"\n"$PBC" backup m.pxar:"$M" --backup-id m-auto\n'
              'X="$CRUCIAL/foo/other"\n"$PBC" backup x.pxar:"$X" --backup-id x-auto\n')
        write(self.root, ".ai/platform/services/nightly-backup/kod/offsite", 'RUNNER_SOURCES = ["foo/media"]\n')
        out = sf.generate("foo", self.root)
        self.assertIn("`/mnt/crucial/foo/media` → PBS `host/m-auto`", out)
        self.assertIn("`/mnt/crucial/foo/media` in the offsite copy (`.ai/platform/services/nightly-backup/kod/offsite` RUNNER_SOURCES)", out)
        self.assertNotIn("x-auto", out)
        self.assertNotIn("No nightly copy", out)
        self.assertTrue(sf.covers("foo", "foo/media") and not sf.covers("foo/media", "foo")
                        and not sf.covers("fo", "foo/media"))

    def test_invariants_hold(self):
        self.assertEqual(sf.check_invariants("foo", self.root), [])

    def test_invariants_break(self):
        bad = (COMPOSE.replace("DPI: 150", "DPI: 300").replace("get_b,", "get_b,create_x,")
               .replace("    mem_limit: 1g\n", "").replace('"192.168.51.12:8000:8000"', '"8000:8000"'))
        write(self.root, "deploy/foo/docker-compose.yml", bad)
        errs = sf.check_invariants("foo", self.root)
        self.assertEqual(len(errs), 4, errs)
        self.assertTrue(any("create_x" in e for e in errs))


class HostStack(unittest.TestCase):
    """HOM-440: a stack without docker-compose.yml (nightly-backup, pve-op)."""
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        write(self.root, "deploy/bar/manifest.json", """{"targets": ["pve"], "files": [
          {"src": "skrypt", "dest": "/usr/local/sbin/skrypt", "mode": "0700"},
          {"src": "x.timer", "dest": "/etc/systemd/system/x.timer", "mode": "0644", "enable": ["x.timer"]},
          {"src": "time.conf", "dest": "/etc/systemd/system/x.timer.d/time.conf", "mode": "0644"}]}""")
        write(self.root, "deploy/bar/x.timer", "[Timer]\nOnCalendar=*-*-* 01:45:00\n")
        write(self.root, "deploy/bar/time.conf", "[Timer]\nOnCalendar=\nOnCalendar=*-*-* 01:55:00\n")
        write(self.root, "deploy/baz/narzedzie", "#!/bin/sh\n")
        write(self.root, "deploy/baz/test_narzedzie.py", "")
        write(self.root, P + "bar/agent/invariants.yaml", "service: bar\ninvariants: []\n")

    def test_facts(self):
        out = sf.generate("bar", self.root)
        self.assertIn("targets `pve`", out)
        self.assertIn("| `skrypt` | `/usr/local/sbin/skrypt` | 0700 | - |", out)
        self.assertIn("- `x.timer`: `*-*-* 01:55:00`", out)  # the drop-in reset wins
        self.assertNotIn("01:45", out)
        self.assertIn("Files in the folder: `narzedzie`", sf.generate("baz", self.root))

    def test_missing_stack_fails(self):
        with self.assertRaises(SystemExit):
            sf.generate("nic", self.root)

    def test_bare_host_agent(self):
        """HOM-516: a host or gate agent without deploy/<x>/ gets a stub; a service still fails."""
        write(self.root, P + "router/agent/agent.yaml", "service: router\nkind: host\n")
        self.assertIn("No `deploy/router/` in the repo", sf.generate("router", self.root))
        write(self.root, P + "nic/agent/agent.yaml", "service: nic\nkind: service\n")
        with self.assertRaises(SystemExit):
            sf.generate("nic", self.root)

    def test_unit_agent_targets(self):  # HOM-1794 A2: agent/ next to an engine or compute card
        write(self.root, ".ai/platform/engine/bramka/agent/agent.yaml", "service: bramka\nkind: host\n")
        write(self.root, ".ai/platform/engine/bramka/agent/invariants.yaml", "invariants: []\n")
        write(self.root, ".ai/infra/compute/docker/agent/agent.yaml", "service: docker\nkind: host\n")
        got = dict(sf.targets(["bramka", "docker"], self.root))
        self.assertEqual(got, {".ai/platform/engine/bramka/generated.md": "bramka",
                               ".ai/infra/compute/docker/generated.md": "docker"})
        self.assertEqual(sf.agent_kind("docker", self.root), "host")
        self.assertIn(("bramka", ".ai/platform/engine/bramka/agent/invariants.yaml"), sf.module_invariants(self.root))
        self.assertIn(".ai/platform/engine/bramka/", sf.inputs_of("bramka", self.root))

    def test_orca_folder_reads_orca_stack(self):
        """HOM-1279: the orca service folder reads .ai/platform/engine/orca/kod/."""
        write(self.root, ".ai/platform/engine/orca/kod/manifest.json", """{"targets": ["ct104"], "files": [
          {"src": "o.timer", "dest": "/etc/systemd/system/o.timer", "mode": "0644"}]}""")
        write(self.root, ".ai/platform/engine/orca/kod/o.timer", "[Timer]\nOnCalendar=daily\n")
        write(self.root, P + "orca/agent/agent.yaml", "service: orca\nkind: host\n")
        out = sf.generate("orca", self.root)
        self.assertIn("manifest `.ai/platform/engine/orca/kod/manifest.json`, `ssh pve-op deploy orca`", out)
        self.assertIn("`o.timer`: `daily`", out)
        self.assertIn("from .ai/platform/engine/orca/kod/, Homepage", out)
        self.assertEqual(sf.inputs_of("orca", self.root)[0], ".ai/platform/engine/orca/kod/")

    def test_invariants_need_compose(self):
        self.assertEqual(sf.check_invariants("bar", self.root), [])
        write(self.root, P + "bar/agent/invariants.yaml", INVARIANTS.replace("foo", "bar"))
        self.assertEqual(len(sf.check_invariants("bar", self.root)), 1)


class ModuleInvariants(unittest.TestCase):
    """HOM-992: kontekst prints „checked by run_checks.py” on module rules, so they must be checked."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.addCleanup(setattr, sf, "ROOT", sf.ROOT)
        sf.ROOT = self.root

    def rules(self, module, ip):
        rel = f".ai/modules/{module}/agent/invariants.yaml"
        write(self.root, rel, f"service: {module}\ninvariants:\n  - id: only-ip\n    check:\n"
                              f"      kind: ports_bound_to\n      ip: {ip}\n")
        return rel

    def run_main(self):
        buf = io.StringIO()
        with unittest.mock.patch.object(sf, "changed_since", return_value=set()), contextlib.redirect_stdout(buf):
            return sf.main([]), buf.getvalue()

    def test_broken_module_rule_fails_with_path_and_id(self):  # A1
        write(self.root, "deploy/foo/docker-compose.yml", COMPOSE)
        write(self.root, ".ai/modules/m/card.md", MODULE_CARD)
        write(self.root, ".ai/modules/m/generated.md", "stale\n")
        rel = self.rules("m", "10.0.0.1")
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn(f"FAIL {rel} [only-ip]", out)

    def test_module_without_old_folder_or_code_refs_is_checked(self):  # A2
        write(self.root, "deploy/solo/docker-compose.yml", COMPOSE)
        rel = self.rules("solo", "10.0.0.1")
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn(f"FAIL {rel} [only-ip]", out)
        self.rules("solo", "192.168.51.12")
        code, out = self.run_main()
        self.assertEqual(code, 0, out)

    def test_module_rules_without_compose_fail(self):  # A3
        rel = self.rules("nostack", "10.0.0.1")
        code, out = self.run_main()
        self.assertEqual(code, 1, out)
        self.assertIn(f"FAIL {rel}: every check kind reads deploy/nostack/docker-compose.yml", out)


class Repo(unittest.TestCase):
    def test_generated_at_is_last_change(self):
        """HOM-508 (OKF v0.3 §5.2): generated.at keeps the old instant while the facts are the same."""
        want = sf.FRONTMATTER.format(s="foo", d="deploy/foo", at=sf.AT_PLACEHOLDER) + "\nbody\n"
        now = sf.dt.datetime(2026, 11, 23, 12, 0, tzinfo=sf.dt.timezone.utc)
        first = sf.stamp(want, None, now)
        self.assertIn("generated: {by: service-facts/1, at: 2026-11-23T12:00:00Z}", first)
        later = now + sf.dt.timedelta(days=1)
        self.assertEqual(sf.stamp(want, first, later), first)
        self.assertIn("at: 2026-11-24T12:00:00Z", sf.stamp(want.replace("body", "new"), first, later))
        self.assertEqual(sf.facts(first), want)
        self.assertIsNone(sf.generated_at(want.replace(", at: " + sf.AT_PLACEHOLDER, "")))

    def test_repo_generated_md_up_to_date(self):
        for rel, s in sf.targets(None):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                self.assertEqual(sf.facts(f.read()), sf.generate(s), f"run: python3 .ai/platform/engine/okf/kod/service_facts.py --write {s}")

    def test_every_domain_service_has_generated_facts(self):  # HOM-1457 A3: no facts lost with the old folder
        import glob
        listed = set()
        for path in glob.glob(os.path.join(ROOT, ".ai", "domains", "*", "domena.yaml")):
            with open(path, encoding="utf-8") as f:
                listed |= set((miniyaml.loads(f.read()) or {}).get("services") or [])
        self.assertGreater(len(listed), 40)
        have = {s for _, s in sf.targets(None)} | {rel.split("/")[-2] for rel, _ in sf.targets(None)}
        # homeassistant: no deploy/ stack, its module card says why it has no generated.md
        self.assertEqual(sorted(listed - have), ["homeassistant"], "domain services without a generated.md")

    def test_repo_module_invariants_hold(self):  # HOM-992 A4
        checked = dict((rel, s) for s, rel in sf.module_invariants())
        for m in ("spliit", "firefly", "pytania"):
            self.assertIn(f".ai/modules/{m}/agent/invariants.yaml", checked)
        for rel, s in checked.items():
            self.assertEqual(sf.check_invariants(s, rel=rel), [])



class Resolver(unittest.TestCase):
    """HOM-1153: stack paths come from .ai/platform/services/smoke/kod/stosy.py."""

    def test_a1_paths_of_today(self):
        # HOM-1365: tracked files only, so an untracked __pycache__ of a moved stack is no stack
        tracked = subprocess.run(["git", "ls-files", "--", "deploy", ".ai"], cwd=ROOT, capture_output=True,
                                 text=True, encoding="utf-8", check=True).stdout.splitlines()
        homes = {}  # first root of KORZENIE wins; deploy/ itself may be gone (HOM-1783)
        for pattern in sf.stosy.KORZENIE:
            head, tail = pattern.split("{x}")
            for rel in tracked:
                n, _, rest = rel[len(head):].partition("/") if rel.startswith(head) else ("", "", "")
                if rest and ("/" + rest).startswith(tail + "/"):
                    homes.setdefault(n, f"{head}{n}{tail}/")
        self.assertGreater(len(homes), 20)
        for n, home in homes.items():
            self.assertEqual(sf.inputs_of(n)[0], home, n)

    def test_a2_new_place(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        kod = ".ai/modules/foo/kod"
        write(d.name, f"{kod}/docker-compose.yml", COMPOSE)
        write(d.name, f"{kod}/manifest.json", '{"ct": "101"}')
        write(d.name, f"{kod}/.env.example", ENV_EXAMPLE)
        write(d.name, ".ai/modules/foo/card.md", MODULE_CARD.replace("deploy/foo/**", f"{kod}/**"))
        write(d.name, ".ai/modules/foo/agent/invariants.yaml", INVARIANTS)
        write(d.name, ".ai/modules/h/kod/manifest.json",
              json.dumps({"targets": ["pve"], "files": [{"src": "a.timer", "dest": "/etc/systemd/system/a.timer"}]}))
        write(d.name, ".ai/modules/h/kod/a.timer", "[Timer]\nOnCalendar=daily\n")
        self.assertEqual(sf.module_targets(d.name), {"foo": "foo"})
        self.assertEqual(sf.inputs_of("foo", d.name)[0], f"{kod}/")
        out = sf.generate("foo", d.name)
        self.assertIn(f"manifest `{kod}/manifest.json`", out)
        self.assertIn("FOO_SECRET", out)
        self.assertIn(f"from {kod}/, Homepage", out)  # HOM-1272: header names the moved stack
        self.assertNotIn("deploy/foo/", out)
        host = sf.generate("h", d.name)
        self.assertIn("manifest `.ai/modules/h/kod/manifest.json`", host)
        self.assertIn("`a.timer`: `daily`", host)
        rel = ".ai/modules/foo/agent/invariants.yaml"
        self.assertNotIn("host stack lacks", "\n".join(sf.check_invariants("foo", d.name, rel)))


class TileSection(unittest.TestCase):
    def test_a_link_into_another_module_is_not_written(self):  # HOM-1717
        gh = "https://github.com/pawellinkshell/homelab/blob/main/"
        tiles = [("Dom", "A", gh + ".ai/modules/glos/kod/README.md", ""),
                 ("Dom", "B", gh + ".ai/modules/metryki/kod/README.md", ""),
                 ("Dom", "C", gh + "docs/x.md", "")]
        out = "\n".join(sf.tile_section(tiles, ".ai/modules/metryki/kod"))
        self.assertNotIn(".ai/modules/glos/", out)
        self.assertIn("„A”: (link into another module)", out)
        self.assertIn(".ai/modules/metryki/kod/README.md", out)
        self.assertIn("docs/x.md", out)


if __name__ == "__main__":
    unittest.main()
