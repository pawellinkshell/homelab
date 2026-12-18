#!/usr/bin/env python3
"""Tests of scripts/agent/stanowisko-check (HOM-714 A6, HOM-718): black box, fake HOME, /etc and PATH."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent / "stanowisko-check"

MANAGED = '{"permissions": {}}\n'
REQUIREMENTS = "[features]\nhooks = true\n"
GUARD = "#!/usr/bin/env python3\n"
CT104_MANAGED = '{"hooks": {}}\n'
SHARED = '{"autoCompactWindow": 200000}\n'
SHARED_REL = ".ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json"
SHARED_ETC = "claude-code/managed-settings.d/10-wspolne.json"
# HOM-1035: native Windows reads only C:\Program Files\ClaudeCode (STANOWISKO_ETC = C:\Program Files)
WINDOWS_SHARED_ETC = "ClaudeCode/managed-settings.d/10-wspolne.json"
PLUGINS = ("playground@claude-plugins-official", "pyright-lsp@claude-plugins-official")
CT104_TOOLS = ("claude", "git", "node")
NODE_UPDATE = "NODE_MAJOR=22   # line\nOKF_VERSION=v0.9.0\nGH_VERSION=v2.103.3\n"

TOOLS = {
    "claude": "2.1.332 (Claude Code)", "codex": "codex-cli 0.172.0", "git": "git version 2.47.3",
    "gh": "gh version 2.103.3 (2026-10-26)", "rg": "ripgrep 14.1.1", "python3": "Python 3.13.5", "jq": "jq-1.7",
    "okf": "okf version v0.9.0 (OKF v0.3 specification)", "node": "v22.23.5", "npm": "10.9.9",
    "pyright": "pyright 1.1.414",
}
ALIASES = {
    "pve-op": ("192.168.51.10", "pve-agent", "id_ed25519_pve_op"),
    "pve": ("192.168.51.10", "claude", "id_ed25519_hosts"),
    "pve-ask": ("192.168.51.10", "claude", "id_ed25519_hosts_ask"),
    "asus": ("192.168.51.14", "claude", "id_ed25519_hosts"),
    "asus-ask": ("192.168.51.14", "claude", "id_ed25519_hosts_ask"),
    "docker": ("192.168.51.12", "claude", "id_ed25519_ct101"),
    "docker-op": ("192.168.51.12", "claude", "id_ed25519_ct101_op"),
    "krytyczne": ("192.168.51.26", "claude", "id_ed25519_ct109"),
}


# HOM-757: the laptop's own alias; the fake `ssh -T` below plays the gate in CT 103
ALIASES_WSL = {"ct103": ("192.168.51.15", "claude", "id_ed25519_ct103")}
GATE = {
    "ok": "printf '\\036zdalnie start\\n' >&2; echo pong; printf '\\036zdalnie koniec 0\\n' >&2; exit 0",
    "down": "echo 'ssh: connect to host 192.168.51.15 port 22: Connection timed out' >&2; exit 255",
    "refused": "printf '\\036zdalnie odmowa nieznana wersja\\n' >&2; exit 2",
}


class Workstation:
    """A workstation that matches the reference; tests break one thing at a time."""

    def __init__(self, root, role):
        self.role = role
        self.home = root / "home"
        self.etc = root / "etc"
        self.repo = root / "repo"
        self.bin = root / "bin"
        for d in (self.home / ".ssh", self.home / ".local/bin", self.home / ".codex",
                  self.etc / "claude-code", self.etc / "codex/hooks", self.bin):
            d.mkdir(parents=True)
        self.aliases = dict(ALIASES, **(ALIASES_WSL if role == "wsl" else {}))
        self.gate = "ok"
        self.write(self.repo / ".ai/platform/engine/claude-code/kod/managed-settings.json", MANAGED)
        self.write(self.repo / ".ai/platform/engine/codex/kod/requirements.toml", REQUIREMENTS)
        self.write(self.repo / ".ai/platform/engine/codex/kod/ssh-straznik.py", GUARD)
        self.write(self.repo / "scripts/agent/node-update", NODE_UPDATE)
        self.write(self.repo / ".mcp.json",
                   '{"mcpServers": {"okf": {"command": "${HOME}/.local/bin/okf", "args": ["mcp", ".ai"]}}}')
        self.write(self.repo / ".claude/settings.json", json.dumps(
            {"enabledMcpjsonServers": ["okf"], "enabledPlugins": {name: True for name in PLUGINS}}))
        self.write(self.repo / ".ai/platform/engine/orca/kod/claude-managed-settings.json", CT104_MANAGED)
        self.write(self.repo / SHARED_REL, SHARED)
        self.write(self.etc / SHARED_ETC, SHARED)
        self.plugins(PLUGINS)
        self.write(self.repo / "AGENTS.md", "Read `CLAUDE.md` first.\n")
        self.write(self.etc / "claude-code/managed-settings.json", MANAGED)
        for name, version in TOOLS.items():
            self.tool(name, version)
        self.tool("okf", TOOLS["okf"], self.home / ".local/bin")
        self.tool("gh", TOOLS["gh"], self.home / ".local/bin")
        for _, _, key in self.aliases.values():
            self.write(self.home / ".ssh" / key, "key\n")
        if role == "wsl":
            self.write(self.etc / "codex/requirements.toml", REQUIREMENTS)
            self.write(self.etc / "codex/hooks/ssh-straznik.py", GUARD)
            self.write(self.home / ".codex/config.toml",
                       '[mcp_servers.okf]\ncommand = "%s"\nargs = ["mcp", ".ai"]\n'
                       % (self.home / ".local/bin/okf"))
        else:
            (self.bin / "codex").unlink()
        if role == "ct104":
            # CT 104: own base file, own node version, no SSH aliases, only the required tools.
            self.write(self.etc / "claude-code/managed-settings.json", CT104_MANAGED)
            for name in set(TOOLS) - set(CT104_TOOLS) - {"codex"}:
                (self.bin / name).unlink()
            self.tool("node", "v24.1.0")
            (self.home / ".local/bin/okf").unlink()
            (self.home / ".local/bin/gh").unlink()
            for _, _, key in ALIASES.values():
                (self.home / ".ssh" / key).unlink(missing_ok=True)
            self.aliases = {}
        if role == "windows":
            # HOM-1035: the native Windows laptop has only the shared drop-in, no base file
            shutil.rmtree(self.etc / "claude-code")
            self.write(self.etc / WINDOWS_SHARED_ETC, SHARED)
            self.aliases = {}

    def plugins(self, installed):
        entries = {}
        for name in installed:
            path = self.home / ".claude/plugins/cache" / name
            path.mkdir(parents=True, exist_ok=True)
            entries[name] = [{"scope": "project", "projectPath": "/elsewhere", "installPath": str(path)}]
        self.write(self.home / ".claude/plugins/installed_plugins.json",
                   json.dumps({"version": 2, "plugins": entries}))

    @staticmethod
    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def tool(self, name, version, where=None):
        path = (where or self.bin) / name
        # `git show` must fail, so the script falls back to the files of the fake repo.
        self.write(path, '#!/bin/sh\ncase "$*" in *show*) exit 128;; esac\necho "%s"\n' % version)
        path.chmod(0o755)

    def fake_ssh(self):
        cases = "".join(
            "  %s) printf 'hostname %s\\nuser %s\\nidentityfile ~/.ssh/%s\\n';;\n" % ((a,) + v)
            for a, v in self.aliases.items())
        path = self.bin / "ssh"
        gate = GATE[self.gate] if self.role == "wsl" else "exit 98"  # only the laptop connects
        self.write(path, '#!/bin/sh\n[ "$1" = -T ] && { %s; }\n[ "$1" = -G ] || exit 99\ncase "$2" in\n%s'
                   "  *) printf 'hostname %%s\\nuser pawel\\nidentityfile ~/.ssh/id_rsa\\n' \"$2\";;\n"
                   "esac\n" % (gate, cases))
        path.chmod(0o755)

    def run(self, *args):
        self.fake_ssh()
        env = {"HOME": str(self.home), "PATH": str(self.bin), "STANOWISKO_ETC": str(self.etc)}
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--role", self.role, "--repo", str(self.repo), *args],
            capture_output=True, text=True, env=env, timeout=60)


class StanowiskoCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.count = 0

    def station(self, role="wsl"):
        self.count += 1
        return Workstation(self.tmp / str(self.count), role)

    def assert_difference(self, w, *needles):
        r = w.run()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        diffs = [line for line in r.stdout.splitlines() if line.startswith("DIFF ")]
        self.assertEqual(len(diffs), 1, r.stdout)
        for needle in needles:
            self.assertIn(needle, diffs[0])

    def test_matching_workstation_exits_zero_on_both_roles(self):
        # HOM-714 A6
        for role in ("wsl", "ct103"):
            with self.subTest(role=role):
                r = self.station(role).run()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn("DIFF ", r.stdout)

    def test_station_with_current_settings_tools_and_plugins_exits_zero(self):
        # HOM-718 A3
        for role in ("wsl", "ct103", "ct104"):
            with self.subTest(role=role):
                r = self.station(role).run()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn("DIFF ", r.stdout)
                for name in ("claude", "node") if role == "ct104" else ("claude", "okf", "node", "pyright"):
                    version = "v24.1.0" if (role, name) == ("ct104", "node") else TOOLS[name]
                    self.assertIn("tool %s: %s" % (name, version), r.stdout.splitlines())

    def test_reference_settings_from_the_new_path_first(self):
        # HOM-1798: new path, then the old one, until the move of HOM-1796 is on main
        moves = (("deploy/claude-code/", ".ai/platform/engine/claude-code/kod/"),
                 ("deploy/orca/", ".ai/platform/engine/orca/kod/"))
        for role in ("wsl", "ct104"):
            with self.subTest(role=role):
                w = self.station(role)
                for rel in (".ai/platform/engine/claude-code/kod/managed-settings.json", SHARED_REL,
                            ".ai/platform/engine/orca/kod/claude-managed-settings.json"):
                    old = w.repo / rel
                    new = w.repo / next(n + rel[len(o):] for o, n in moves if rel.startswith(o))
                    new.parent.mkdir(parents=True, exist_ok=True)
                    new.write_bytes(old.read_bytes())
                    old.write_text("stale\n")
                r = w.run()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn("DIFF ", r.stdout)
        w = self.station("wsl")
        (w.repo / SHARED_REL).unlink()
        self.assert_difference(w, "no reference file .ai/platform/engine/claude-code/kod/")

    def test_ct104_needs_no_okf_pyright_or_plugins(self):
        # HOM-723 A1
        w = self.station("ct104")
        for path in (w.bin / "okf", w.home / ".local/bin/okf", w.bin / "pyright"):
            path.unlink(missing_ok=True)
        shutil.rmtree(w.home / ".claude")
        r = w.run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("DIFF ", r.stdout)

    def test_claude_in_npm_global_bin_is_found(self):
        # HOM-723 A2: CT 104 installs Claude Code there and `su - dev` has no such PATH entry
        w = self.station("ct104")
        (w.bin / "claude").unlink()
        w.tool("claude", TOOLS["claude"], w.home / ".npm-global/bin")
        r = w.run()
        self.assertNotIn("DIFF claude", r.stdout)
        self.assertIn("tool claude: %s" % TOOLS["claude"], r.stdout.splitlines())

    def test_workstation_without_okf_pyright_or_plugin_exits_one(self):
        # HOM-723 A3
        for role in ("wsl", "ct103"):
            with self.subTest(role=role, drift="pyright"):
                w = self.station(role)
                (w.bin / "pyright").unlink()
                self.assert_difference(w, "pyright", "not found")
            with self.subTest(role=role, drift="okf"):
                w = self.station(role)
                (w.bin / "okf").unlink()
                (w.home / ".local/bin/okf").unlink()
                r = w.run()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("DIFF okf: tool not found", r.stdout.splitlines())
            with self.subTest(role=role, drift="plugin"):
                w = self.station(role)
                w.plugins(PLUGINS[:1])
                self.assert_difference(w, PLUGINS[1])

    def test_missing_tool_is_named(self):
        w = self.station("ct103")
        (w.bin / "pyright").unlink()
        self.assert_difference(w, "pyright")

    def test_missing_python_module_is_named(self):
        for module in ("yaml", "ensurepip"):
            with self.subTest(module=module):
                w = self.station()
                w.write(w.bin / "python3", '#!/bin/sh\ncase "$*" in *%s*) exit 1;; esac\n' % module)
                self.assert_difference(w, "python3", module)

    def test_pinned_versions_are_compared(self):
        for name, version in (("node", "v20.1.0"), ("okf", "okf version v0.8.0 (x)")):
            with self.subTest(name=name):
                w = self.station()
                w.tool(name, version)
                w.tool(name, version, w.home / ".local/bin")
                self.assert_difference(w, name)

    def test_other_version_of_unpinned_tool_is_not_a_difference(self):
        w = self.station()
        w.tool("jq", "jq-1.0")
        self.assertEqual(w.run().returncode, 0)

    def test_laptop_without_a_working_connection_to_ct103_is_named(self):
        # HOM-757 A6
        for gate, needle in (("down", "Remote Control"), ("refused", "nieznana wersja")):
            with self.subTest(gate=gate):
                w = self.station()
                w.gate = gate
                self.assert_difference(w, "ct103", needle)
        w = self.station()
        del w.aliases["ct103"]
        self.assert_difference(w, "ssh ct103")
        w = self.station()
        (w.home / ".ssh/id_ed25519_ct103").unlink()
        self.assert_difference(w, "ssh ct103", "id_ed25519_ct103")
        w = self.station()
        w.gate = "down"
        r = w.run("--quiet")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ct103", json.loads(r.stdout)["systemMessage"])

    def test_gh_in_local_bin_is_required_and_pinned(self):
        # HOM-757 A6: repo scripts call ~/.local/bin/gh, the system gh of the laptop is too old
        for role in ("wsl", "ct103"):
            with self.subTest(role=role, drift="only the system gh"):
                w = self.station(role)
                (w.home / ".local/bin/gh").unlink()
                self.assert_difference(w, "gh", "node-update gh")
            with self.subTest(role=role, drift="old version"):
                w = self.station(role)
                w.tool("gh", "gh version 2.46.0 (2025-01-13)", w.home / ".local/bin")
                self.assert_difference(w, "gh", "v2.46.0", "v2.103.3")

    def test_wrong_or_missing_ssh_alias_is_named(self):
        w = self.station()
        del w.aliases["krytyczne"]
        self.assert_difference(w, "krytyczne")
        w = self.station()
        w.aliases["pve"] = ("192.168.51.10", "claude", "id_ed25519_hosts_ask")
        self.assert_difference(w, "pve", "id_ed25519_hosts")

    def test_missing_ssh_key_file_is_named(self):
        w = self.station()
        (w.home / ".ssh/id_ed25519_ct109").unlink()
        self.assert_difference(w, "krytyczne", "id_ed25519_ct109")

    def test_managed_settings_missing_or_changed(self):
        w = self.station("ct103")
        (w.etc / "claude-code/managed-settings.json").write_text("{}\n")
        self.assert_difference(w, "managed-settings.json")
        w = self.station()
        (w.etc / "claude-code/managed-settings.json").unlink()
        self.assert_difference(w, "managed-settings.json")

    def test_settings_tool_or_plugin_drift_exits_one_and_is_named(self):
        # HOM-718 A4
        base = "claude-code/managed-settings.json"
        for role in ("wsl", "ct103", "ct104"):
            with self.subTest(role=role, drift="shared file missing"):
                w = self.station(role)
                (w.etc / SHARED_ETC).unlink()
                self.assert_difference(w, SHARED_ETC, "missing")
            with self.subTest(role=role, drift="shared file changed"):
                w = self.station(role)
                (w.etc / SHARED_ETC).write_bytes(SHARED.replace("\n", "\r\n").encode())
                self.assert_difference(w, SHARED_ETC, "differs")
            with self.subTest(role=role, drift="extra settings file"):
                w = self.station(role)
                w.write(w.etc / "claude-code/managed-settings.d/99-local.json", "{}\n")
                self.assert_difference(w, "99-local.json")
            with self.subTest(role=role, drift="base file of another role"):
                w = self.station(role)
                (w.etc / base).write_text(MANAGED if role == "ct104" else CT104_MANAGED)
                self.assert_difference(w, base, "differs")
            for tool in ("claude", "node") if role == "ct104" else ("claude", "node", "pyright"):
                with self.subTest(role=role, drift="tool", tool=tool):
                    w = self.station(role)
                    (w.bin / tool).unlink()
                    self.assert_difference(w, tool, "not found")
            if role == "ct104":
                continue  # HOM-723: CT 104 needs no project plugins
            with self.subTest(role=role, drift="plugin not installed"):
                w = self.station(role)
                w.plugins(PLUGINS[:1])
                self.assert_difference(w, PLUGINS[1])
            with self.subTest(role=role, drift="plugin files gone"):
                w = self.station(role)
                shutil.rmtree(w.home / ".claude/plugins/cache" / PLUGINS[0])
                self.assert_difference(w, PLUGINS[0])
            with self.subTest(role=role, drift="no plugin state"):
                w = self.station(role)
                (w.home / ".claude/plugins/installed_plugins.json").unlink()
                r = w.run()
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                for name in PLUGINS:
                    self.assertIn("DIFF plugin %s: " % name, r.stdout)

    def test_session_start_shows_one_line_on_drift_and_never_blocks(self):
        # HOM-718 A5
        w = self.station()
        r = w.run("--quiet")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
        (w.etc / SHARED_ETC).unlink()
        w.plugins(())
        r = w.run("--quiet")
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)
        self.assertEqual(len(r.stdout.splitlines()), 1, r.stdout)
        warning = json.loads(r.stdout)["systemMessage"]
        self.assertEqual(len(warning.splitlines()), 1, warning)
        for needle in ("3", "10-wspolne.json", "scripts/agent/stanowisko-check"):
            self.assertIn(needle, warning)
        # a check that breaks says so in one line and still exits 0
        w.write(w.repo / ".claude/settings.json", "[]")
        r = w.run("--quiet")
        self.assertEqual((r.returncode, r.stderr), (0, ""), r.stdout + r.stderr)
        self.assertIn("AttributeError", json.loads(r.stdout)["systemMessage"])
        # the project hook runs the quiet mode and exits 0 even without a runnable script
        settings = json.loads((SCRIPT.parents[2] / ".claude/settings.json").read_text())
        commands = [hook["command"] for group in settings["hooks"]["SessionStart"]
                    for hook in group["hooks"] if "stanowisko-check" in hook["command"]]
        self.assertEqual(len(commands), 1, commands)
        self.assertIn("--quiet", commands[0])
        r = subprocess.run(["sh", "-c", commands[0]], capture_output=True, text=True, timeout=60,
                           env={"PATH": os.environ["PATH"], "CLAUDE_PROJECT_DIR": str(self.tmp)})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_codex_rules_are_required_only_on_wsl(self):
        for path in ("codex/requirements.toml", "codex/hooks/ssh-straznik.py"):
            with self.subTest(path=path):
                w = self.station()
                (w.etc / path).unlink()
                self.assert_difference(w, path)

    def test_okf_mcp_of_claude_and_codex(self):
        w = self.station("ct103")
        w.write(w.repo / ".claude/settings.json", "{}")
        self.assert_difference(w, "okf", "settings.json")
        w = self.station()
        w.write(w.home / ".codex/config.toml", "")
        self.assert_difference(w, "okf", "config.toml")

    def test_agents_md_must_point_to_claude_md(self):
        w = self.station()
        (w.repo / "AGENTS.md").unlink()
        self.assert_difference(w, "AGENTS.md")

    def test_native_windows_is_detected_as_its_own_role(self):
        # HOM-1035 A2: Claude Code on the laptop runs natively in Windows, not in WSL
        loader = importlib.machinery.SourceFileLoader("stanowisko_check", str(SCRIPT))
        spec = importlib.util.spec_from_loader("stanowisko_check", loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        with mock.patch.object(module.sys, "platform", "win32"):
            self.assertEqual(module.detect_role(), "windows")
        self.assertNotEqual(module.detect_role(), "windows")  # this Linux host keeps its role

    def test_hostname_orca_is_ct104(self):
        # HOM-1566: CT 104 has the hostname orca
        loader = importlib.machinery.SourceFileLoader("stanowisko_check", str(SCRIPT))
        spec = importlib.util.spec_from_loader("stanowisko_check", loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        with mock.patch.object(module.sys, "platform", "linux"), \
                mock.patch.object(module, "Path") as path:
            path.return_value.read_text.return_value = "6.8.12-pve"
            for host, role in (("orca", "ct104"), ("claude", "ct103"), ("stary", None)):
                with mock.patch.object(module.socket, "gethostname", return_value=host):
                    self.assertEqual(module.detect_role(), role, host)

    def test_windows_shared_file_missing_or_outdated_is_named(self):
        # HOM-1035 A2
        w = self.station("windows")
        r = w.run()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (w.etc / WINDOWS_SHARED_ETC).write_text("{}\n")
        self.assert_difference(w, "ClaudeCode", "10-wspolne.json", "sha256")
        (w.etc / WINDOWS_SHARED_ETC).unlink()
        self.assert_difference(w, "ClaudeCode", "10-wspolne.json", "missing")

    def test_unknown_role_is_a_usage_error(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "--role", "macos"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("invalid choice", r.stderr)


if __name__ == "__main__":
    unittest.main()
