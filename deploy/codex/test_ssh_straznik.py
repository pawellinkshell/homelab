#!/usr/bin/env python3
"""Tests of deploy/codex: the Codex SSH guard hook and the managed requirements (HOM-714 A9)."""
import json
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE / "ssh-straznik.py"
REQUIREMENTS = HERE / "requirements.toml"

DENIED = (
    "ssh pve-ask uptime",
    "ssh asus-ask 'pct list # HOM-714'",
    "ssh PVE-Ask uptime",
    "ssh pve uptime",
    "ssh asus uptime",
    "ssh pbs uptime",
    "ssh pve.home uptime",
    "ssh claude@pve uptime",
    "ssh root@192.168.51.10 id",
    "ssh 192.168.51.14 id",
    "ssh ssh://claude@pve:22 id",
    "ssh -o BatchMode=yes pve-op help",
    "ssh pve-op -v help",
    "ssh -o HostName=192.168.51.10 docker id",
    "ssh -J pve docker id",
    "ssh -F /tmp/other.conf docker id",
    "ssh -i ~/.ssh/id_ed25519_hosts_ask claude@somewhere id",
    "cat ~/.ssh/id_ed25519_hosts",
    "cp ~/.ssh/id_ed25519_hosts_ask /tmp/k",
    "/usr/bin/ssh pve-ask uptime",
    "timeout 20 ssh pve-ask uptime",
    "env LC_ALL=C ssh pve-ask uptime",
    "command ssh pve-ask uptime",
    "FOO=1 ssh pve uptime",
    "cd /tmp && ssh pve-ask uptime",
    "true; ssh asus-ask id",
    "echo x | ssh pve-ask 'cat >f'",
    "(ssh pve-ask id)",
    'echo "$(ssh pve-ask id)"',
    "echo `ssh pve-ask id`",
    "bash -lc 'ssh pve-ask uptime'",
    'sh -c "ssh asus uptime"',
    "eval 'ssh pve-ask uptime'",
    "H=pve-ask; ssh $H uptime",
    "echo pve-ask | xargs -I{} ssh {} uptime",
    "if true; then ssh pve-ask id; fi",
    "ssh pve-op help\nssh pve-ask uptime",
    "bash <<'EOF'\nssh pve-ask uptime\nEOF",
    "scp notes.txt pve:/tmp/",
    "scp claude@192.168.51.14:/etc/hosts .",
    "rsync -a ./x/ asus:/tmp/x/",
    "sftp pve",
    "rsync -e 'ssh -i k' x claude@pve:/tmp",
)
ALLOWED = (
    "ssh pve-op help",
    "ssh pve-op status 103 # HOM-714",
    "ssh pve-op logs claude-usage.service | tail -5",
    "ssh docker 'docker ps'",
    "ssh krytyczne true",
    "ssh -o BatchMode=yes docker true",
    "ssh docker 'grep pve /etc/hosts'",
    "scp docker:/opt/x/docker-compose.yml /tmp/",
    "rsync -a deploy/pve-op/ /tmp/pve-op/",
    "scp deploy/pve-op/README.md docker:/tmp/",
    "rg -n 'ssh pve-ask' docs",
    "grep -r \"ssh pve\" deploy",
    "git commit -m 'docs: describe ssh pve-ask lane (HOM-714)'",
    "echo ssh pve",
    "cat docs/claude-gate.md",
    "cat > /tmp/n.md <<'EOF'\nssh pve-ask uptime\nEOF",
    "ls deploy/pve-op # don't",
    "python3 -m unittest deploy/pve-op/test_pve_op.py",
)


def hook(command):
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash",
               "tool_input": {"command": command}}
    return subprocess.run([sys.executable, "-I", str(HOOK)], input=json.dumps(payload),
                          capture_output=True, text=True, timeout=30)


class SshGuardTest(unittest.TestCase):
    def test_routes_around_pve_op_are_denied(self):
        # HOM-714 A9
        for command in DENIED:
            with self.subTest(command=command):
                r = hook(command)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertIn("pve-op", r.stderr)

    def test_pve_op_apps_and_ordinary_commands_pass(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                r = hook(command)
                self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)

    def test_unreadable_input_is_denied(self):
        r = subprocess.run([sys.executable, "-I", str(HOOK)], input="not json",
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("ssh-straznik", r.stderr)

    def test_requirements_forbid_the_host_aliases_and_run_the_hook(self):
        self.assertTrue(REQUIREMENTS.is_file(), "requirements.toml missing")
        data = tomllib.loads(REQUIREMENTS.read_text())
        forbidden = set()
        for rule in data["rules"]["prefix_rules"]:
            self.assertEqual(rule["decision"], "forbidden")
            first, second = rule["pattern"][0], rule["pattern"][1]
            if first.get("token") == "ssh":
                forbidden.update(second.get("any_of", [second.get("token")]))
        for target in ("pve", "pve-ask", "asus", "asus-ask", "pbs", "192.168.51.10",
                       "192.168.51.14"):
            self.assertIn(target, forbidden)
        self.assertNotIn("pve-op", forbidden)
        self.assertEqual(data["hooks"]["managed_dir"], "/etc/codex/hooks")
        commands = [h["command"] for group in data["hooks"]["PreToolUse"] for h in group["hooks"]]
        self.assertEqual(commands, ["/usr/bin/python3 -I /etc/codex/hooks/ssh-straznik.py"])
        # user hooks (Orca) must keep working
        self.assertNotIn("allow_managed_hooks_only", data)


if __name__ == "__main__":
    unittest.main()
