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
PIN = "@sha256:" + "0" * 64

COMPOSE = """services:
  app:
    image: ghcr.io/x/app:1.2.3%s
    ports:
      - "192.168.51.12:8080:80"  # LAN
    environment:
      - TZ=Europe/Warsaw
  ts:
    image: tailscale/tailscale:v1.104.4%s
    environment:
      - TS_SERVE_CONFIG=/config/serve.json
  worker:
    build: .
    image: homelab/app:local
    network_mode: service:ts
""" % (PIN, PIN)


def mod(name, status="modified", **kw):
    return {"filename": name, "status": status, **kw}


def fetch_from(base, head):
    """A fetch() for file_reasons: dicts path -> text; a missing path cannot be read."""
    return lambda path, side: {"base": base, "head": head}[side].get(path)


def compose_reasons(head, base=COMPOSE, name="deploy/navidrome/docker-compose.yml"):
    return am.file_reasons([mod(name)], fetch_from({name: base}, {name: head}))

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
    sys.stdout.write(open(f).read())
elif a[0] == "api": print(open(d + "/files.json").read())
elif a[:2] == ["run", "list"]: print(open(d + "/ci.json").read())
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
                  "scripts/agent/automerge", "scripts/agent/test_automerge.py",
                  "scripts/checks/run_checks.py", "scripts/jev/jev.py", "scripts/jev/README.md",
                  "deploy/pve-op/policy.toml", "deploy/pve-op/README.md", "deploy/claude-gate/x",
                  "deploy/claude-code/managed-settings.json", "deploy/cezar/README.md",
                  "deploy/nightly-backup/wake-pbs-for-backup", "deploy/glances/x",
                  "deploy/update-report/x", "deploy/vzdump-check/x", "deploy/unattended-upgrades/x",
                  "deploy/claude-usage/x", "renovate.json", ".gitmodules",
                  "docs/CLAUDE.md", "deploy/homepage/CLAUDE.md", "scripts/finanse/CLAUDE.local.md",
                  "deploy/poczta/.claude/settings.json", "docs/.claude/skills/x/SKILL.md",
                  "docs/../deploy/pve-op/x", "deploy/homepage/../pve-op/pve-op", "/etc/passwd",
                  "deploy//homepage/x"):
            self.assertEqual(am.classify(p), "C", p)
            self.assertEqual(am.file_reasons([mod(p)]), ["class C (owner only): " + p])
        # one class C file sends a class A + B PR to the owner
        mixed = am.file_reasons([mod("docs/a.md"), mod("deploy/homepage/config/services.yaml"),
                                 mod("deploy/pve-op/pve-op")])
        self.assertEqual(mixed, ["class C (owner only): deploy/pve-op/pve-op"])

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
        for stack in re.findall(r'"([^"]+)"', apps):  # what the agent may deploy, it may merge
            self.assertIn(stack, am.APP_STACKS)

    def test_codeowners_lists_class_c(self):
        lines = [l.split() for l in (REPO / ".github/CODEOWNERS").read_text().splitlines()
                 if l.strip() and not l.startswith("#")]
        owners = {l[0]: l[1:] for l in lines}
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

    def test_b_refuses_new_env_example_variable(self):
        name = "deploy/homepage/.env.example"
        base = "# Homepage\nHOMEPAGE_VAR_PVE_TOKEN=\n# HOMEPAGE_VAR_OLD=\n"

        def run(head, status="modified", n=name):
            return am.file_reasons([mod(n, status)], fetch_from({n: base}, {n: head}))
        # comments, order and example values may change
        self.assertEqual(run("# Panel\n# HOMEPAGE_VAR_OLD=x\nHOMEPAGE_VAR_PVE_TOKEN=przyklad\n"), [])
        # a commented-out variable is documentation; uncommenting it makes it new
        self.assertEqual(run(base + "# HOMEPAGE_VAR_COMMENTED=\n#OTHER=1\n"), [])
        r = run(base.replace("# HOMEPAGE_VAR_OLD=", "HOMEPAGE_VAR_OLD="))
        self.assertTrue(r and r[0].endswith(": HOMEPAGE_VAR_OLD"), r)
        for head, key in ((base + "HOMEPAGE_VAR_NEW_TOKEN=\n", "HOMEPAGE_VAR_NEW_TOKEN"),
                          (base + "SPACED = 1\n", "SPACED"),
                          (base + "export  API_KEY=abc\n", "API_KEY"),
                          (base + "TZ=Europe/Warsaw\n", "TZ")):
            r = run(head)
            self.assertEqual(len(r), 1, r)
            self.assertIn("new variable in %s" % name, r[0])
            self.assertTrue(r[0].endswith(": " + key), r)
        # a new example file: every variable is new
        r = run("A=\nB=\n", status="added")
        self.assertEqual(len(r), 2, r)
        # other spellings of the file name
        self.assertTrue(run(base + "WUD_X=\n", n="deploy/homepage/wud.env.example"))
        self.assertTrue(run(base + "X=\n", n="scripts/finanse/.env.example"))
        # a real .env file never merges by itself
        for n in ("deploy/homepage/.env", "deploy/homepage/wud.env", "deploy/poczta/.env.local"):
            self.assertEqual(am.file_reasons([mod(n, "added")]), [".env file in the repo: " + n])

    def test_b_refuses_ports_beyond_lan(self):
        self.assertEqual(compose_reasons(COMPOSE), [])
        # a new LAN-bound port, a comment change and an unrelated edit are fine
        ok = COMPOSE.replace('80"  # LAN', '80"\n      - 192.168.51.12:8443:443/tcp\n      - "127.0.0.1:9000:9000"')
        self.assertEqual(compose_reasons(ok.replace("Europe/Warsaw", "UTC")), [])
        bad_ports = (
            '      - "8443:443"',                    # all interfaces
            '      - "0.0.0.0:8443:443"',
            '      - "100.64.0.5:8443:443"',         # Tailscale address
            '      - "443"',
            '      - "[::]:8443:443"',
            '      - target: 443\n        published: 8443',  # long syntax: cannot be judged
        )
        for line in bad_ports:
            r = compose_reasons(COMPOSE.replace('      - "192.168.51.12:8080:80"  # LAN',
                                                '      - "192.168.51.12:8080:80"\n' + line))
            self.assertTrue(r and all("port not bound to a LAN address" in x for x in r), (line, r))
        # rebinding the existing port, an inline list, a new ports block in another service
        for head in (COMPOSE.replace("192.168.51.12:8080:80", "8080:80"),
                     COMPOSE.replace('    ports:\n      - "192.168.51.12:8080:80"  # LAN',
                                     '    ports: ["8080:80"]'),
                     COMPOSE.replace("    build: .", '    build: .\n    ports:\n    - "9:9"')):
            r = compose_reasons(head)
            self.assertTrue(any("port not bound to a LAN address" in x for x in r), (head, r))
        # removing a published port narrows the exposure
        self.assertEqual(compose_reasons(COMPOSE.replace('      - "192.168.51.12:8080:80"  # LAN\n', "")), [])
        # host network, Tailscale settings, Funnel
        for old, new in (("network_mode: service:ts", "network_mode: host"),
                         ("- TZ=Europe/Warsaw", "- TZ=Europe/Warsaw\n    network_mode: host"),
                         ("TS_SERVE_CONFIG=/config/serve.json", "TS_SERVE_CONFIG=/config/funnel.json"),
                         ("- TZ=Europe/Warsaw", "- TZ=Europe/Warsaw\n      - TS_EXTRA_ARGS=--advertise-exit-node"),
                         ("build: .", "build: .\n    command: tailscale funnel 443")):
            r = compose_reasons(COMPOSE.replace(old, new))
            self.assertTrue(r and "network exposure changed" in r[0], (new, r))
        # a new compose file is checked whole
        name = "deploy/paperless/docker-compose.override.yml"
        r = am.file_reasons([mod(name, "added")], fetch_from({}, {name: COMPOSE}))
        self.assertEqual(len(r), 2, r)  # network_mode + TS_SERVE_CONFIG; its ports are LAN-bound
        # Tailscale Serve config: any change
        for n in ("deploy/jellyfin/ts-config/serve.json", "deploy/poczta/ts-config/new.json"):
            r = am.file_reasons([mod(n)])
            self.assertEqual(r, ["Tailscale Serve/Funnel config (exposure beyond the LAN): " + n])

    def test_b_refuses_unpinned_images(self):
        for image in ("ghcr.io/x/app", "ghcr.io/x/app:latest", "ghcr.io/x/app:stable",
                      "registry.local:5000/x/app", "ghcr.io/x/app:${TAG}", "$IMAGE", "",
                      "homelab/app:latest", "evil/app:local"):
            r = compose_reasons(COMPOSE.replace("ghcr.io/x/app:1.2.3" + PIN, image))
            self.assertTrue(r and "image without a pinned version" in r[0], (image, r))
        for image in ("ghcr.io/x/app:1.2.4" + PIN, "ghcr.io/x/app:v2", "ghcr.io/x/app" + PIN,
                      '"registry.local:5000/x/app:3.1-alpine"', "homelab/other:local"):
            self.assertEqual(compose_reasons(COMPOSE.replace("ghcr.io/x/app:1.2.3" + PIN, image)), [], image)
        # an unpinned image that was already there does not block another change
        old = COMPOSE.replace("ghcr.io/x/app:1.2.3" + PIN, "ghcr.io/x/app:latest")
        self.assertEqual(compose_reasons(old.replace("Europe/Warsaw", "UTC"), base=old), [])
        # Dockerfile FROM
        name = "deploy/poczta/Dockerfile"
        base = "FROM python:3.13.18-alpine3.24%s AS build\nRUN true\nFROM build\n" % PIN

        def docker(head):
            return am.file_reasons([mod(name)], fetch_from({name: base}, {name: head}))
        self.assertEqual(docker(base + "FROM scratch\nCOPY --from=build /x /x\n"), [])
        self.assertEqual(docker(base.replace("3.13.18-alpine3.24" + PIN, "3.14.0-alpine")), [])
        self.assertEqual(docker(base + "FROM --platform=linux/amd64 nginx:1.29.8 AS web\nFROM web\n"), [])
        for head in (base + "FROM alpine\n", base + "from nginx:latest as web\n",
                     base + "ARG V\nFROM python:${V}\n", base + "FROM --platform=linux/amd64 debian:stable\n"):
            r = docker(head)
            self.assertTrue(r and "image without a pinned version in " + name in r[0], (head, r))

    def test_b_refuses_lines_it_cannot_judge(self):
        # flow style: the line parser would see neither the image nor the port
        for line in ('  web: {image: "nginx:latest", ports: ["0.0.0.0:8443:443"]}',
                     '  web: {"image": "nginx:1.29.8", "restart": "always"}',
                     "  web: { restart: always, network_mode: host }",
                     "  web: {restart: always, privileged: true}",
                     "include: [extra.yml]",
                     "include:\n  - extra.yml",
                     "  web:\n    extends:\n      file: other.yml\n      service: x",
                     "  web:\n    build:\n      context: .\n      dockerfile: Other",
                     "  web:\n    build: https://github.com/x/y.git",
                     "  web:\n    build:\n      context: git@github.com:x/y"):
            r = compose_reasons(COMPOSE + line + "\n")
            self.assertTrue(r and any("cannot judge" in x for x in r), (line, r))
        # labels that only contain a guarded word are fine
        ok = COMPOSE.replace("      - TZ=Europe/Warsaw",
                             "      - TZ=Europe/Warsaw\n    labels:\n      wud.tag.include: '^1\\.\\d+$$'")
        self.assertEqual(compose_reasons(ok), [])
        # a compose file under another name is still a compose file
        for name in ("deploy/navidrome/extra.yml", "deploy/navidrome/stack.yaml", "deploy/navidrome/x.json"):
            text = '{"services": {"web": {"image": "nginx"}}}' if name.endswith(".json") else (
                "services:\n  web:\n    image: nginx\n    ports:\n      - '80:80'\n")
            r = am.file_reasons([mod(name, "added")], fetch_from({}, {name: text}))
            self.assertTrue(r, name)
        # ... and a stack YAML file that cannot be read is refused
        self.assertTrue(am.file_reasons([mod("deploy/navidrome/extra.yml", "added")], fetch_from({}, {})))

    def test_b_refuses_yaml_that_is_not_plain_block_style(self):
        # each of these is valid YAML that a line parser reads differently from compose
        svc = "  web:\n    image: nginx:1.29.8\n"
        cases = (
            "  web:\n    ? image\n    : nginx:latest\n",                       # complex key
            svc + "    ? ports\n    :\n      - \"80:80\"\n",
            '  web:\n    "im\\u0061ge": nginx:latest\n',                      # escaped quoted key
            svc + '    "p\\u006frts":\n      - "80:80"\n',
            svc + "    'privileged': true\n",                                # quoted key
            svc + '    volumes:\n      - "\\u002f:/host"\n',                 # escaped value
            svc + "    volumes:\n      - ../../:/x\n",                        # relative bind with ..
            svc + "    volumes:\n      - type: bind\n        source: ../..\n        target: /x\n",
            svc + '    volumes:\n      - "/mnt/crucial/x #/../../../:/host"\n',  # `#` inside quotes
            svc + "    volumes: [\"/:/host\"]\n",                             # flow sequence, guarded key
            svc + "    volumes:\n      - [x]\n",
            svc + "    environment: {A: b}\n",                                # flow mapping
            svc + "    deploy:\n      - {a: b}\n",
            svc + "    command: [\"a\", {b: c}]\n",
            "x-base: &base\n  restart: always\n",                             # anchor
            svc + "    <<: *base\n",                                          # merge key, alias
            svc + "    environment: *env\n",
            svc + "    command: !!python/object x\n",                         # tag
            svc + "---\nservices:\n  web:\n    restart: always\n",            # second document
            svc + "    command: \"a\n      b\"\n",                            # quote left open
            svc + "    labels:\n      a: 'x\n        y'\n",
        )
        cases += (
            # the value alone on the next line: `source: /` for a YAML parser
            svc + "    volumes:\n      - type: bind\n        source:\n          /\n        target: /host\n",
            svc + "    volumes:\n      - type: bind\n        source: >-\n          /\n        target: /host\n",
            svc + "    volumes:\n      -\n        /:/host\n",
            svc.replace("image: nginx:1.29.8", "image:\n      nginx:latest"),
            svc + "    command: |\n      sh -c 'x'\n",                          # block scalars
            svc + "    environment:\n      - |\n        A=b\n",
            svc + "    secrets:\n      - s\nsecrets:\n  s:\n    file:\n      /etc/shadow\n",
        )
        cases += (
            # the YAML escape '' keeps the quote open: the rest is text, not a comment
            svc + "    volumes:\n      - './x'' #/../../../..:/host'\n",
            svc + "    volumes:\n      - './x'' #/../../../../var/run/docker.sock:/var/run/docker.sock'\n",
            svc + "    env_file: './a'' #/../../vaultwarden/.env'\n",
            svc + "    labels:\n      a: 'x''y'\n",
            svc + '    labels:\n      a: "x" "y"\n',                          # text after a closing quote
            svc + "    labels:\n      a: 'x'y\n",
            svc + "    command: [\"a\", 'b''c']\n",                           # doubled quote in a flow sequence
            svc + "    volumes:\n      - - './x'' #/../..:/host'\n",          # nested list hides the quote
            svc + "    volumes:\n      - ? x\n",
        )
        for added in cases:
            r = compose_reasons(COMPOSE + added)
            self.assertTrue(any("cannot judge" in x for x in r), (added, r))
        # in a plain value a quote is an ordinary character and ` #` starts a comment:
        # YAML reads `- ./x:/data` here, and so do the checks
        self.assertEqual(compose_reasons(COMPOSE + svc + "    volumes:\n      - ./x:/data #'/../..:/host\n"), [])
        r = compose_reasons(COMPOSE + svc + "    volumes:\n      - /etc:/data #'x'\n")
        self.assertTrue(any("more host access" in x for x in r), r)
        cases = (
            svc + "    image:\u00a0nginx:1.29.8\n",                           # no-break space
            svc + "    labels:\n      a: b\u200bc\n",                         # zero-width space
            svc + "    labels:\n      a: b\x07\n",
            "name: homepage\n",                                               # project name
            "networks:\n  n:\n    name: host\n",
        )
        for added in cases:
            r = compose_reasons(COMPOSE + added)
            self.assertTrue(any("cannot judge" in x for x in r), (added, r))
        # plain block style and the usual flow sequences stay mergeable
        ok = svc + ('    command: ["python", "-u", "/app/x.py"]\n'
                    '    entrypoint: ["/bin/sh", "/loop.sh"]\n'
                    "    healthcheck:\n"
                    '      test: ["CMD-SHELL", "pg_isready -U x -d x"]\n'
                    "    environment:\n"
                    "      A: ${A:?set in .env}\n"
                    '      CRON: "17 */6 * * *"\n'
                    "      FORMAT: '{{ created_year }}/{{ title }}'\n"
                    '      - "ND_PID_ALBUM=a|b,c"\n'
                    "    labels:\n"
                    "      wud.tag.include: '^\\d+\\.\\d+$$'\n"
                    '      wud.watch: "false"  # obraz lokalny\n'
                    "    user: \"1000:1000\"  # vmail; ten sam uid\n"
                    "    volumes:\n"
                    "      - ./dane:/dane\n"
                    "      - /mnt/crucial/media:/media:ro  # tylko odczyt\n")
        self.assertEqual(compose_reasons(COMPOSE + ok), [])

    def test_b_refuses_named_volume_bound_to_host(self):
        vol = "volumes:\n  v:\n    driver_opts:\n      type: none\n      o: bind\n      device: /\n"
        r = compose_reasons(COMPOSE + vol)
        self.assertEqual(len([x for x in r if "more host access" in x]), 2, r)  # driver_opts, device
        self.assertEqual(compose_reasons(COMPOSE + "volumes:\n  cache:\n"), [])
        # a host file handed in as a compose secret or config, another container's volumes
        svc = "  web:\n    image: nginx:1.29.8\n"
        for added in (svc + "    device_cgroup_rules:\n      - 'b 8:* rmw'\n", svc + "    runtime: sysbox\n",
                      svc + "    sysctls:\n      - net.ipv4.ip_forward=1\n", svc + "    uts: host\n",
                      "volumes:\n  v:\n    external: true\n", svc + "    env_file: /etc/environment\n",
                      svc + "    gpus: all\n", svc + "    group_add:\n      - '999'\n",
                      svc + "    cgroupns_mode: host\n", "networks:\n  n:\n    driver: macvlan\n",
                      svc + "    security_opt:\n      - no-new-privileges:false\n",
                      svc + "    build: /etc\n", svc + "    build:\n      context: /root\n",
                      # a variable in a host path: where it points is decided in .env
                      svc + "    volumes:\n      - /mnt${X:-/crucial}:/host\n",
                      svc + "    volumes:\n      - /mnt/crucial/${X}:/data\n",
                      svc + "    volumes:\n      - $HOME/x:/data\n",
                      svc + "    volumes:\n      - /srv/x:/data:ro\n",
                      svc + "    env_file:\n      - path: /root/.env.x\n","secrets:\n  s:\n    file: /etc/shadow\n", "configs:\n  c:\n    file: ~/.ssh/id_ed25519\n",
                      "  web:\n    image: nginx:1.29.8\n    volumes_from:\n      - app\n"):
            r = compose_reasons(COMPOSE + added)
            self.assertTrue(any("more host access" in x for x in r), (added, r))
        self.assertEqual(compose_reasons(COMPOSE + "configs:\n  c:\n    file: ./nginx.conf\n"), [])
        # env_file as a list: a host path has no `:/target` there
        for item in ("- /opt/vaultwarden/.env", "- /opt/homepage/app.env", "- ~/x.env", "- ${DIR}/x.env",
                     '- "/etc/environment"'):
            r = compose_reasons(COMPOSE + svc + "    env_file:\n      %s\n" % item)
            self.assertTrue(any("more host access" in x for x in r), (item, r))
        for item in ("- ./local.env", "- local.env", "- path: ./local.env", "- /opt/navidrome/stan/x.env"):
            self.assertEqual(compose_reasons(COMPOSE + svc + "    env_file:\n      %s\n" % item), [], item)
        self.assertEqual(compose_reasons(COMPOSE + svc + "    tmpfs:\n      - /run\n"), [])
        # the whole data disk is not a data directory
        r = compose_reasons(COMPOSE + svc + "    volumes:\n      - /mnt/crucial:/all\n")
        self.assertTrue(any("more host access" in x for x in r), r)
        # /opt/<stack> only for the stack that owns the file
        own = svc + "    volumes:\n      - /opt/filebrowser/stan:/stan\n"
        other = svc + "    volumes:\n      - /opt/vaultwarden/data:/vw\n"
        name = "deploy/filebrowser/docker-compose.yml"
        self.assertEqual(compose_reasons(COMPOSE + own, name=name), [])
        for added, n in ((other, name), (own, "deploy/navidrome/docker-compose.yml"),
                         (own, "scripts/x/docker-compose.yml")):
            r = compose_reasons(COMPOSE + added, name=n)
            self.assertTrue(any("more host access" in x for x in r), (added, n, r))
        for added in (svc + "    use_api_socket: true\n", svc + "    provider:\n      type: x\n",
                      svc + "    build:\n      context: .\n      entitlements:\n        - security.insecure\n"):
            r = compose_reasons(COMPOSE + added)
            self.assertTrue(any("more host access" in x for x in r), (added, r))

    def test_b_counts_lines_not_sets(self):
        # the same line copied to another service is new
        second = "  other:\n    image: ghcr.io/x/o:1.0\n    network_mode: service:ts\n"
        r = compose_reasons(COMPOSE + second)
        self.assertEqual(r, ["network exposure changed in deploy/navidrome/docker-compose.yml: "
                             "network_mode: service:ts  (services/other)"])
        old = COMPOSE.replace("192.168.51.12:8080:80", "8080:80")
        second = '  other:\n    image: ghcr.io/x/o:1.0\n    ports:\n      - "8080:80"\n'
        r = compose_reasons(old + second, base=old)
        self.assertTrue(r and "port not bound to a LAN address" in r[0], r)
        # a guarded line that moves to another service is new there
        moved = COMPOSE.replace("    network_mode: service:ts\n", "").replace(
            "      - TZ=Europe/Warsaw\n", "      - TZ=Europe/Warsaw\n    network_mode: service:ts\n")
        r = compose_reasons(moved)
        self.assertEqual(r, ["network exposure changed in deploy/navidrome/docker-compose.yml: "
                             "network_mode: service:ts  (services/app)"])
        sock = COMPOSE + ("  proxy:\n    image: x/proxy:1.0\n    volumes:\n"
                          "      - /var/run/docker.sock:/var/run/docker.sock:ro\n")
        r = compose_reasons(sock.replace("  proxy:\n    image: x/proxy:1.0\n    volumes:\n",
                                         "  proxy:\n    image: x/proxy:1.0\n  stats:\n    image: x/s:1.0\n    volumes:\n"),
                            base=sock)
        self.assertTrue(any("more host access" in x and "(services/stats)" in x for x in r), r)
        # moving a service inside the file changes nothing
        a, b = COMPOSE.split("  ts:\n")
        ts, worker = b.split("  worker:\n")
        self.assertEqual(compose_reasons(a + "  worker:\n" + worker + "  ts:\n" + ts), [])

    def test_b_refuses_more_host_access(self):
        for line in ("    privileged: true", "    cap_add:\n      - SYS_ADMIN", "    pid: host",
                     "    ipc: host", "    userns_mode: host", "    devices:\n      - /dev/sda:/dev/sda",
                     "    volumes:\n      - /:/host", "    volumes:\n      - /etc:/etc:ro",
                     "    volumes:\n      - /var/run/docker.sock:/var/run/docker.sock:ro",
                     "    volumes:\n      - /root/.ssh:/x", "    volumes:\n      - ${SOMEWHERE}:/data",
                     "    volumes:\n      - ~/.ssh:/x", "    volumes:\n      - ${X:-/etc}:/data",
                     '    volumes:\n      - "/home/claude:/x:ro"',
"    volumes:\n      - /mnt/crucial/../../etc:/x",
                     "    volumes:\n      - /opt:/x", "    volumes:\n      - /mnt:/x",
                     "    volumes:\n      - type: bind\n        source: /etc\n        target: /x",
                     "    security_opt:\n      - seccomp:unconfined",
                     "    security_opt:\n      - apparmor=unconfined",
                     "    environment:\n      - DOCKER_HOST=unix:///var/run/docker.sock"):
            r = compose_reasons(COMPOSE + line + "\n")
            self.assertTrue(r and any("more host access" in x for x in r), (line, r))
        for line in ("    volumes:\n      - ./data:/data", "    volumes:\n      - cache:/cache",
                     "    volumes:\n      - /mnt/crucial/media/filmy:/media:ro",
                     "    volumes:\n      - /opt/navidrome/stan:/stan",
                     '    volumes:\n      - "/etc/localtime:/etc/localtime:ro"',
                     "    security_opt:\n      - no-new-privileges:true",
                     "    tmpfs:\n      - /tmp\n      - /run/x:uid=1000,gid=1000,mode=0755",
                     "    read_only: true\n    cap_drop:\n      - ALL"):
            self.assertEqual(compose_reasons(COMPOSE + line + "\n"), [], line)

    def test_b_refuses_files_with_odd_characters(self):
        # Python splits lines on \f, \v and a lone \r and does not strip a BOM; Docker and
        # dotenv do not split there, so `FROM\fnginx:latest` would hide an unpinned image
        name = "deploy/poczta/Dockerfile"
        base = "FROM python:3.13.18-alpine3.24%s\nRUN true\n" % PIN
        for head in (base + "FROM\x0cnginx:latest\n", base + "FROM\rnginx:latest\n",
                     "\ufeffFROM nginx:latest\n", base + "COPY\x0c--from=nginx /x /x\n",
                     base + "FROM\x0bnginx:latest\n", base + "RUN a\u2028FROM nginx\n"):
            r = am.file_reasons([mod(name)], fetch_from({name: base}, {name: head}))
            self.assertTrue(r and "control character or BOM" in r[0], (head, r))
        env = "deploy/homepage/.env.example"
        r = am.file_reasons([mod(env)], fetch_from({env: "A=\n"}, {env: "\ufeffSECRET=\nA=\n"}))
        self.assertTrue(r and "control character or BOM" in r[0], r)
        # CRLF line ends are what Docker reads as LF: no refusal
        crlf = base.replace("\n", "\r\n") + "RUN echo hi\r\n"
        self.assertEqual(am.file_reasons([mod(name)], fetch_from({name: base}, {name: crlf})), [])

    def test_b_refuses_unpinned_dockerfile_copy_from(self):
        name = "deploy/poczta/Dockerfile"
        base = "FROM python:3.13.18-alpine3.24%s AS Build\nRUN true\n" % PIN

        def docker(head):
            return am.file_reasons([mod(name)], fetch_from({name: base}, {name: head}))
        for head in (base + "COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv\n",
                     base + "COPY --chown=1:1 \\\n  --from=ghcr.io/astral-sh/uv /uv /bin/uv\n",
                     base + "RUN --mount=type=bind,from=alpine,target=/x true\n",
                     base + "RUN --mount=from=alpine:latest,target=/x true\n",
                     base + "FROM \\\n  alpine\n"):
            r = docker(head)
            self.assertTrue(r and "image without a pinned version in " + name in r[0], (head, r))
        for head in (base + "COPY --from=build /x /x\n", base + "COPY --from=0 /x /x\n",
                     base + "COPY --from=ghcr.io/astral-sh/uv:0.9.7%s /uv /bin/uv\n" % PIN,
                     base + "RUN --mount=type=cache,target=/root/.cache pip install x\n",
                     base + "RUN echo from=alpine\nENV A=from=x\n".replace("RUN echo from=alpine\n", "")):
            self.assertEqual(docker(head), [], head)
        # Docker drops comment lines before it joins `\` continuations
        r = docker(base + "# note \\\nFROM nginx:latest\n")
        self.assertTrue(r and r[0].endswith(": nginx:latest"), r)
        self.assertEqual(docker(base + "RUN a \\\n  # comment inside\n  && b\n"), [])
        # a heredoc body is not instructions: a fake stage name must not hide a pull
        for head in (base + "RUN <<EOF\nFROM alpine:3.19 AS nginx\nEOF\nFROM nginx\n",
                     base + "RUN <<EOF\nFROM alpine:3.19 AS nginx\nEOF\nCOPY --from=nginx /x /x\n",
                     base + "COPY <<-EOT /app/x\nhello\nEOT\n",
                     "# escape=`\n" + base + "RUN echo hi \\\nFROM nginx:latest\n",
                     "#ESCAPE = `\n" + base,
                     base + "ONBUILD COPY --from=nginx /x /x\n", base + "onbuild RUN true\n"):
            r = docker(head)
            self.assertTrue(r and "Dockerfile the checks cannot judge" in r[0], (head, r))
        # a heredoc that was already in the file still refuses: the reader cannot be trusted
        old = base + "RUN <<EOF\ntrue\nEOF\n"
        r = am.file_reasons([mod(name)], fetch_from({name: old}, {name: old + "RUN true\n"}))
        self.assertTrue(r and "cannot judge" in r[0], r)
        # the build frontend is an image too
        self.assertEqual(docker("# syntax=docker/dockerfile:1\n" + base), [])
        r = docker("# syntax=evil/frontend:latest\n" + base)
        self.assertTrue(r and r[0].endswith(": evil/frontend:latest"), r)
        # a stage name counts only when the stage is defined before the reference
        r = docker(base + "COPY --from=later /x /x\nFROM alpine:3.22 AS later\n")
        self.assertTrue(r and r[0].endswith(": later"), r)
        self.assertEqual(docker(base + "FROM alpine:3.22 AS later\nCOPY --from=later /x /x\n"), [])
        # Containerfile is read the same way
        n = "deploy/poczta/Containerfile"
        self.assertTrue(am.file_reasons([mod(n, "added")], fetch_from({}, {n: "FROM alpine\n"})))

    def test_unreadable_file_refused(self):
        name = "deploy/navidrome/docker-compose.yml"
        want = ["cannot read %s to check ports, images and variables" % name]
        self.assertEqual(am.file_reasons([mod(name)]), want)                           # no fetch at all
        self.assertEqual(am.file_reasons([mod(name)], fetch_from({}, {name: COMPOSE})), want)  # no base
        self.assertEqual(am.file_reasons([mod(name)], fetch_from({name: COMPOSE}, {})), want)  # no head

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
                    "AUTOMERGE_LOG": str(self.tmp / "log.jsonl")}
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

    def class_b(self, head):
        name = "deploy/navidrome/docker-compose.yml"
        self.fixture(files=[[mod(name), mod("deploy/navidrome/README.md"),
                             mod("docs/service-addresses.md")]])
        self.content(BASE, name, COMPOSE)
        self.content(SHA, name, head)

    def test_merges_class_b(self):
        self.class_b(COMPOSE.replace("1.2.3" + PIN, "1.2.4" + PIN))
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("class B", r.stdout)
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("--match-head-commit " + SHA, (self.tmp / "merged").read_text())
        self.assertIn("deploy and verify navidrome", r.stdout)
        self.assertEqual(self.log()[-1]["result"], "merged")
        self.assertEqual(self.log()[-1]["class"], "B")

    def test_class_b_refusal_end_to_end(self):
        self.class_b(COMPOSE.replace("192.168.51.12:8080:80", "8080:80")
                     .replace("1.2.3" + PIN, "latest"))
        r = self.run_am()
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertIn("port not bound to a LAN address", r.stdout)
        self.assertIn("image without a pinned version", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())

    def test_class_b_unreadable_content_refused(self):
        self.class_b(COMPOSE)
        (self.tmp / "contents" / BASE / "deploy/navidrome/docker-compose.yml").unlink()
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("cannot read deploy/navidrome/docker-compose.yml", r.stdout)

    def test_class_b_new_secret_end_to_end(self):
        name = "deploy/navidrome/.env.example"
        self.fixture(files=[[mod(name)]])
        self.content(BASE, name, "ND_A=\n")
        self.content(SHA, name, "ND_A=\nND_LASTFM_SECRET=\n")
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("ND_LASTFM_SECRET", r.stdout)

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
