#!/usr/bin/env python3
"""Tests of .ai/platform/engine/codex/kod: the Codex SSH guard hook and the managed requirements (HOM-714 A9)."""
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
    # HOM-757 A7: CT 103 (agent host), its key and handoffs stay out of Codex's reach
    "ssh ct103",
    "ssh claude uptime",
    "ssh claude.home uptime",
    "ssh claude@claude.home id",
    "ssh claude@192.168.51.15 id",
    "ssh -o BatchMode=yes ct103",
    "ssh -o HostName=192.168.51.15 docker id",
    "ssh -o HostName=claude.home docker id",
    "ssh -J ct103 docker id",
    "scp notes.txt ct103:/tmp/",
    "rsync -a ./x/ claude@192.168.51.15:/tmp/x/",
    "sftp claude.home",
    "cat ~/.ssh/id_ed25519_ct103",
    "ssh -i ~/.ssh/id_ed25519_ct103 claude@somewhere id",
    ".ai/platform/engine/handoff/kod/handoff --check",
    "./.ai/platform/engine/handoff/kod/handoff --issue HOM-1 --domain impl --model opus x",
    ".ai/platform/engine/handoff/kod/handoff-par --help",
    "python3 .ai/platform/engine/handoff/kod/handoff --check",
    "python3 -I /home/x/homelab/.ai/platform/engine/handoff/kod/handoff --tree",
    "python3 -X utf8 .ai/platform/engine/handoff/kod/handoff --check",
    "/usr/bin/python3.11 .ai/platform/engine/handoff/kod/handoff-par",
    '"$(git rev-parse --show-toplevel)"/.ai/platform/engine/handoff/kod/handoff --check',
    "cd .ai/platform/engine/handoff/kod && timeout 60 ./handoff --check",
    "bash -lc '.ai/platform/engine/handoff/kod/handoff --check'",
    # HOM-1581 A1: numeric addresses, a trailing dot, ssh commands handed to git
    "ssh root@3232248586 true",
    "ssh 0xc0a8330a true",
    "ssh 192.168.51.10. true",
    "ssh claude@3232248591. true",
    "GIT_SSH_COMMAND='ssh pve' git fetch",
    "env GIT_SSH_COMMAND='ssh pve' git fetch",
    "export GIT_SSH_COMMAND='ssh pve'; git fetch",
    "git -c core.sshCommand='ssh pve' fetch",
    "git -C /tmp/r -c core.sshcommand='ssh pve' fetch",
    "git clone --config=core.sshCommand='ssh pve' docker:/srv/x",
    "git config core.sshCommand 'ssh pve'",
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
    "rsync -a .ai/platform/services/pve-op/kod/ /tmp/pve-op/",
    "scp .ai/platform/services/pve-op/kod/README.md docker:/tmp/",
    "rg -n 'ssh pve-ask' docs",
    "grep -r \"ssh pve\" deploy",
    "git commit -m 'docs: describe ssh pve-ask lane (HOM-714)'",
    "echo ssh pve",
    "cat docs/claude-gate.md",
    "cat > /tmp/n.md <<'EOF'\nssh pve-ask uptime\nEOF",
    "ls .ai/platform/services/pve-op/kod # don't",
    "python3 -m unittest .ai/platform/services/pve-op/kod/test_pve_op.py",
    # HOM-757 A7: delegated commands without a session of their own, and reading files
    ".ai/platform/engine/pr-flow/kod/pr-review 790",
    ".ai/platform/engine/pr-flow/kod/automerge 790 --check",
    "python3 .ai/platform/services/smoke/kod/wdroz.py paperless",
    "python3 .ai/platform/engine/claude-code/kod/zdalnie.py ping",
    "cat .ai/platform/engine/handoff/kod/handoff",
    "python3 -m unittest .ai/platform/engine/handoff/kod/test_handoff.py",
    "git log --oneline -- .ai/platform/engine/handoff/kod/handoff",
    "rg -n '.ai/platform/engine/handoff/kod/handoff' docs",
    "ssh -o User=claude docker true",
    "ssh -l claude krytyczne true",
    "ssh -J claude@docker krytyczne true",
    "scp claude@docker:/opt/x/a.yml /tmp/",
    # HOM-1581 A1
    "ssh docker true",
    "GIT_SSH_COMMAND='ssh -i ~/.ssh/id_ed25519' git fetch",
    "git -c core.sshCommand='ssh -o BatchMode=yes' fetch",
    "git grep core.sshCommand docs",
    "rg -n 'GIT_SSH_COMMAND=ssh pve' docs",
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
                       "192.168.51.14", "ct103", "claude", "claude.home", "192.168.51.15",
                       "claude@192.168.51.15"):
            self.assertIn(target, forbidden)
        self.assertNotIn("pve-op", forbidden)
        self.assertEqual(data["hooks"]["managed_dir"], "/etc/codex/hooks")
        commands = [h["command"] for group in data["hooks"]["PreToolUse"] for h in group["hooks"]]
        self.assertEqual(commands, ["/usr/bin/python3 -I /etc/codex/hooks/ssh-straznik.py"])
        # user hooks (Orca) must keep working
        self.assertNotIn("allow_managed_hooks_only", data)


if __name__ == "__main__":
    unittest.main()
