#!/usr/bin/env python3
"""Tests for sekrety-wychodzace.py (HOM-524). Run: python3 .claude/hooks/test_sekrety_wychodzace.py

Fake values are built by concatenation so gitleaks does not flag this file."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

D = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(D, "sekrety-wychodzace.py")

GH = "gh" + "p_" + "a1B2c3D4" * 5
LIN = "lin_" + "api_" + "Zx9Yw8" * 7
ANT = "sk-" + "ant-" + "api03-" + "Qq1Ww2Ee3" * 4
PVE_UUID = "1234abcd-12ab-34cd-56ef-1234567890ab"
PVE = "PVEAPI" + "Token=claude@pve!audyt=" + PVE_UUID
KEY = "-----BEGIN " + "OPENSSH PRIVATE KEY-----"
PW = "Xk29fjQm" + "28dLwP0z"


def run(data):
    r = subprocess.run([sys.executable, HOOK], input=json.dumps(data), capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    if not r.stdout:
        return None
    return json.loads(r.stdout)["hookSpecificOutput"]


def bash(cmd, cwd=None):
    d = {"tool_name": "Bash", "tool_input": {"command": cmd}}
    if cwd:
        d["cwd"] = cwd
    return run(d)


class Denied(unittest.TestCase):
    def assertDenied(self, out, value):
        self.assertIsNotNone(out)
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("HOM-524", out["permissionDecisionReason"])
        self.assertNotIn(value, out["permissionDecisionReason"])  # never echo the value

    def test_token_in_command(self):
        cases = [(f'gh pr comment 12 --body "token {GH}"', GH),
                 (f"gh pr create --title x --body 'klucz {LIN}'", LIN),
                 (f'cd /x && gh pr edit 3 --body "{ANT}"', ANT),
                 (f'gh issue comment 4 -b "curl -H Authorization: {PVE}"', PVE_UUID),
                 (f"scripts/agent/linear comment HOM-1 'LINEAR_API_KEY={LIN}'", LIN),
                 (f".ai/platform/engine/pr-flow/kod/linear comment HOM-1 'LINEAR_API_KEY={LIN}'", LIN),  # HOM-1809
                 (f".ai/platform/engine/pr-flow/kod/linear comment HOM-1 - <<'EOF'\n{KEY}\nEOF", "x" * 50),
                 (f"gh api repos/o/r/issues/1/comments -f body='{GH}'", GH),
                 (f"gh pr comment 1 --body 'GRAFANA_PASSWORD={PW}'", PW),
                 (f"gh pr comment 1 --body 'https://admin:{PW}@nas.home/'", PW)]
        for cmd, value in cases:
            with self.subTest(cmd=cmd[:40]):
                self.assertDenied(bash(cmd), value)

    def test_owner_data_to_github(self):
        # HOM-2029: GitHub is public; the same text may go to Linear.
        linear = ".ai/platform/engine/pr-flow/kod/linear comment HOM-1 '%s'"
        for kind, value in (("kwota", "1 234,56 zł"), ("numer rachunku", "53123400001111222233334444"),
                            ("numer umowy", "umowa nr 98/7654/X")):
            for cmd in ("gh pr create --title x --body 'a %s'", "gh pr edit 3 --title '%s'",
                        "gh issue comment 4 -b '%s'", "gh api repos/o/r/issues/1/comments -f body='%s'"):
                with self.subTest(kind=kind, cmd=cmd[:14]):
                    out = bash(cmd % value)
                    self.assertEqual(out["permissionDecision"], "deny")
                    self.assertIn(kind + " (wiersz 1)", out["permissionDecisionReason"])
                    self.assertNotIn(value, out["permissionDecisionReason"])
            self.assertIsNone(bash(linear % value))
        self.assertIsNone(bash("gh pr comment 1 --body 'HOM-2029, koszt $1.25, 1 234 tokenów, #1591'"))

    def test_owner_data_in_a_heredoc(self):
        # HOM-2029: a local file that mentions `gh` is not outgoing; the same file sent by `gh`, or a heredoc run by a shell, is.
        note = "cat > n.md <<'EOF'\nuruchom gh pr create, 1 234,56 zł\nEOF\n"
        self.assertIsNone(bash(note + "node n.js"))
        for cmd in (note + "gh pr comment 1 -F n.md", "gh pr comment 1 -F - <<'EOF'\n1 234,56 zł\nEOF",
                    "bash <<'EOF'\ngh pr comment 1 -b '1 234,56 zł'\nEOF",
                    "cat > n.md <<'EOF' && gh pr comment 1 -F n.md\n1 234,56 zł\nEOF"):
            with self.subTest(cmd=cmd[:30]):
                self.assertEqual((bash(cmd) or {}).get("permissionDecision"), "deny")

    def test_token_in_body_file(self):
        with tempfile.TemporaryDirectory() as t:
            with open(os.path.join(t, "body.md"), "w") as fh:
                fh.write(f"Opis\n\n{GH}\n")
            for cmd in ["gh pr create --title x --body-file body.md", "gh pr comment 1 -F body.md",
                        "gh pr edit 1 --body-file=body.md", ".ai/platform/engine/pr-flow/kod/linear comment HOM-1 -f body.md",
                        ".ai/platform/engine/pr-flow/kod/linear comment HOM-1 -f body.md",
                        "gh api repos/o/r/issues/1/comments -F body=@body.md"]:
                with self.subTest(cmd=cmd):
                    self.assertDenied(bash(cmd, cwd=t), GH)

    def test_token_in_file_read_at_run_time(self):
        # HOM-546: the text comes from a file the command reads while it runs.
        with tempfile.TemporaryDirectory() as t:
            with open(os.path.join(t, "plik.md"), "w") as fh:
                fh.write(f"Opis\n\n{LIN}\n")
            for cmd in ['gh pr comment 1 --body "$(cat plik.md)"',
                        f'gh pr create --title x --body "$(cat {t}/plik.md)"',
                        "gh pr edit 1 --body \"`cat plik.md`\"",
                        'gh pr comment 1 --body "$(<plik.md)"',
                        'gh pr comment 1 --body "$(head -n 50 plik.md)"',
                        "cat plik.md | gh pr comment 1 -F -",
                        "cat 'plik.md' | .ai/platform/engine/pr-flow/kod/linear comment HOM-1 -",
                        "gh pr comment 1 -F - < plik.md",
                        ".ai/platform/engine/pr-flow/kod/linear comment HOM-1 - <plik.md"]:
                with self.subTest(cmd=cmd):
                    self.assertDenied(bash(cmd, cwd=t), LIN)

    def test_token_in_file_read_after_cd_or_by_other_readers(self):
        # HOM-601: relative path after `cd dir &&`, and sed, jq, awk, envsubst, xargs.
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "katalog", "pod"))
            with open(os.path.join(t, "katalog", "plik.md"), "w") as fh:
                fh.write(f"Opis\n\n{LIN}\n")
            with open(os.path.join(t, "katalog", "dane.json"), "w") as fh:
                fh.write(json.dumps({"body": f"klucz {GH}"}))
            for cmd, value in [("cd katalog && cat plik.md | gh pr comment 1 -F -", LIN),
                               ('cd katalog; gh pr comment 1 --body "$(cat plik.md)"', LIN),
                               (f"cd {t} && cd katalog/pod && gh pr comment 1 -F - < ../plik.md", LIN),
                               ('cd "katalog" && .ai/platform/engine/pr-flow/kod/linear comment HOM-1 - <plik.md', LIN),
                               ("cd -P katalog && cat plik.md | gh pr comment 1 -F -", LIN),
                               ('cd -- katalog; gh pr comment 1 --body "$(sed -n p plik.md)"', LIN),
                               ("pushd -n katalog && gh pr comment 1 -F - < plik.md", LIN),
                               ('gh pr comment 1 --body "$(sed -n p katalog/plik.md)"', LIN),
                               ("sed -n '1,$p' katalog/plik.md | gh pr comment 1 -F -", LIN),
                               ('gh pr comment 1 --body "$(jq -r . katalog/dane.json)"', GH),
                               ("jq -r '.body | ascii_downcase' katalog/dane.json | gh pr comment 1 -F -", GH),
                               ('gh pr comment 1 --body "$(awk 1 katalog/plik.md)"', LIN),
                               ("envsubst < katalog/plik.md | gh pr comment 1 -F -", LIN),
                               ("echo katalog/plik.md | xargs cat | gh pr comment 1 -F -", LIN),
                               ("xargs -a katalog/plik.md -0 gh pr comment 1 --body", LIN)]:
                with self.subTest(cmd=cmd):
                    self.assertDenied(bash(cmd, cwd=t), value)

    def test_mcp_linear(self):
        for tool in ["mcp__claude_ai_Linear__save_comment", "mcp__claude_ai_Linear__save_issue"]:
            out = run({"tool_name": tool, "tool_input": {"issueId": "HOM-1", "body": f"klucz: {LIN}"}})
            self.assertDenied(out, LIN)


class Passes(unittest.TestCase):
    def test_names_and_paths(self):
        for cmd in ['gh pr comment 1 --body "Token LINEAR_API_KEY w ~/.config/homelab/linear-token"',
                    "gh pr create --body 'GITHUB_TOKEN=$(cat ~/.config/homelab/gh-token)'",
                    "gh pr edit 1 --body 'HOMEPAGE_VAR_GRAFANA_PASSWORD={{HOMEPAGE_VAR_GRAFANA_PASSWORD}}'",
                    "gh pr comment 1 --body 'PAPERLESS_SECRET_KEY=${PAPERLESS_SECRET_KEY} w /opt/paperless/.env'",
                    "gh pr comment 1 --body 'read -rs TOKEN; printf %s \"$TOKEN\" > ~/.config/homelab/x'",
                    "gh pr comment 1 --body 'commit 2df929aa2937451702f68577acdc0d45dde2a814'",
                    "gh pr comment 1 --body 'https://user:${PASS}@host/ i PASSWORD=<hasło>'",
                    ".ai/platform/engine/pr-flow/kod/linear comment HOM-1 'API_KEY=xxxxxxxxxxxxxxxxxxxx'"]:
            with self.subTest(cmd=cmd[:50]):
                self.assertIsNone(bash(cmd))

    def test_names_in_file_read_at_run_time(self):
        # HOM-546: a variable name or path in such a file passes; heredocs and missing files too.
        with tempfile.TemporaryDirectory() as t:
            with open(os.path.join(t, "plik.md"), "w") as fh:
                fh.write("Token LINEAR_API_KEY w ~/.config/homelab/linear-token, GITHUB_TOKEN=${GITHUB_TOKEN}\n")
            for cmd in ['gh pr comment 1 --body "$(cat plik.md)"',
                        "cat plik.md | gh pr comment 1 -F -",
                        "gh pr comment 1 -F - < plik.md",
                        "gh pr comment 1 --body \"$(cat nie-ma.md)\"",
                        "gh pr comment 1 -F - <<'EOF'\ntekst\nEOF",
                        'gh pr comment 1 --body "$(cat "$PLIK")"']:
                with self.subTest(cmd=cmd):
                    self.assertIsNone(bash(cmd, cwd=t))

    def test_names_in_file_read_after_cd_or_by_other_readers(self):
        # HOM-601: a variable name in such a file passes; a path from a variable stays out of scope.
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "katalog"))
            with open(os.path.join(t, "katalog", "plik.md"), "w") as fh:
                fh.write("Token LINEAR_API_KEY w ~/.config/homelab/linear-token, GITHUB_TOKEN=${GITHUB_TOKEN}\n")
            with open(os.path.join(t, "katalog", "dane.json"), "w") as fh:
                fh.write(json.dumps({"body": "zmienna GITHUB_TOKEN"}))
            for cmd in ["cd katalog && cat plik.md | gh pr comment 1 -F -",
                        'gh pr comment 1 --body "$(sed -n p katalog/plik.md)"',
                        'gh pr comment 1 --body "$(jq -r . katalog/dane.json)"',
                        "echo katalog/plik.md | xargs cat | gh pr comment 1 -F -",
                        'cd "$KATALOG" && gh pr comment 1 --body "$(cat nie-ma.md)"']:
                with self.subTest(cmd=cmd):
                    self.assertIsNone(bash(cmd, cwd=t))

    def test_not_outgoing(self):
        # Local commands are not outgoing text; gitleaks and check_secrets cover the repo.
        self.assertIsNone(bash(f"echo {GH} > /dev/null"))
        self.assertIsNone(bash(f"git log --grep {GH}"))
        self.assertIsNone(run({"tool_name": "Write", "tool_input": {"content": GH}}))
        self.assertIsNone(run({"tool_name": "mcp__claude_ai_Linear__get_issue", "tool_input": {"id": GH}}))

    def test_mcp_names_pass(self):
        out = run({"tool_name": "mcp__claude_ai_Linear__save_comment",
                   "tool_input": {"issueId": "HOM-1", "body": "Zmienna LINEAR_API_KEY, plik ~/.config/homelab/linear-token"}})
        self.assertIsNone(out)

    def test_bad_input_never_blocks(self):
        r = subprocess.run([sys.executable, HOOK], input="nie json", capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertIsNone(bash("gh pr comment 1 --body-file /nie/ma/pliku.md"))


if __name__ == "__main__":
    unittest.main()
