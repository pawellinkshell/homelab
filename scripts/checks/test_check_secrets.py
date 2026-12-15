#!/usr/bin/env python3
"""Tests for check_secrets.py (HOM-235)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_secrets as cs  # noqa: E402


class SecretPaths(unittest.TestCase):
    def test_finds_stack_files(self):
        text = ("zapisz do /opt/paperless/.env, /opt/homepage/wud.env, /opt/immich-power-tools/power-tools.env, /opt/firefly/eb-private.pem "
                "i /opt/poczta/webmail/sekrety/webmail.passwd oraz /opt/jellyfin/admin-password.")
        self.assertEqual(cs.secret_paths(text), {
            "/opt/paperless/.env", "/opt/homepage/wud.env", "/opt/immich-power-tools/power-tools.env", "/opt/firefly/eb-private.pem",
            "/opt/poczta/webmail/sekrety/webmail.passwd", "/opt/jellyfin/admin-password"})

    def test_home_config_normalized(self):
        text = "/home/claude/.config/homelab/linear-token i ~/.config/homelab/orca-rejestr"
        self.assertEqual(cs.secret_paths(text),
                         {"~/.config/homelab/linear-token", "~/.config/homelab/orca-rejestr"})

    def test_etc_files(self):
        text = ("/etc/claude-gate/passwd /etc/pve-op/deploy_key.pub /etc/pve-op/deploy_key /etc/caddy/" + "ce" + "zar-auth.env "
                "/etc/caddy/orca-auth.env")
        self.assertEqual(cs.secret_paths(text),
                         {"/etc/claude-gate/passwd", "/etc/pve-op/deploy_key", "/etc/caddy/" + "ce" + "zar-auth.env",
                          "/etc/caddy/orca-auth.env"})

    def test_ignored(self):
        text = ("~/.config/homelab/automerge-disabled /opt/x/.env /opt/poczta/.env.example "
                "/opt/poczta/sekrety/../../../root /opt/poczta/sekrety/webmail.passwd.tmp")
        self.assertEqual(cs.secret_paths(text), set())

    def test_not_secrets(self):
        self.assertEqual(cs.secret_paths("/opt/homepage/config/services.yaml /etc/passwd"), set())


class Missing(unittest.TestCase):
    def test_exact_and_directory(self):
        reg = "| `/opt/paperless/sekrety/mcp/tokens.toml` | `~/.config/homelab/pve-token` |"
        used = {"/opt/paperless/sekrety/mcp", "/opt/paperless/sekrety/mcp/tokens.toml",
                "~/.config/homelab/pve-token", "/opt/spliit/.env"}
        self.assertEqual(cs.missing(reg, used), ["/opt/spliit/.env"])

    def test_registry_with_full_home(self):
        reg = "/home/claude/.config/homelab/linear-token"
        self.assertEqual(cs.missing(reg, {"~/.config/homelab/linear-token"}), [])


class SecretValues(unittest.TestCase):
    """HOM-524: values found, names and placeholders not. Fakes are concatenated (gitleaks)."""

    def test_value_found(self):
        tok = "gh" + "o_" + "Ab1" * 13
        self.assertEqual(cs.secret_values(f"GH_TOKEN={tok}"), [("github-token", tok)])
        self.assertEqual(cs.secret_values("DB_PASSWORD: 'q8Wn" + "2kLp9Zr4Xt7Y'"), [("assignment", "q8Wn2kLp9Zr4Xt7Y")])

    def test_names_pass(self):
        for text in ["GH_TOKEN w ~/.config/homelab/gh-token", "DB_PASSWORD=${DB_PASSWORD}",
                     "X_API_KEY={{HOMEPAGE_VAR_X_API_KEY}}", "TOKEN=$(cat /opt/x/.env)", "PASSWORD=changeme12345678"]:
            self.assertEqual(cs.secret_values(text), [], text)

    def test_redact(self):
        self.assertEqual(cs.redact("abcdefghijk"), "abcd…")


if __name__ == "__main__":
    unittest.main()
