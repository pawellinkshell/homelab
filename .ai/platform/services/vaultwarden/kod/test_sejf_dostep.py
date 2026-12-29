#!/usr/bin/env python3
"""Tests for .ai/platform/services/vaultwarden/kod/sejf-dostep (HOM-134). No network: urlopen is mocked."""
import importlib.machinery
import importlib.util
import io
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("sejf_dostep", os.path.join(HERE, "sejf-dostep"))
_spec = importlib.util.spec_from_loader("sejf_dostep", _loader)
sd = importlib.util.module_from_spec(_spec)
_loader.exec_module(sd)

ORG = "o1"
COL = "c1-aaaaaaaa"


def sync(cols=None, ciphers=None, role=2):
    return {
        "profile": {"email": "agent-ct103@sejf.home.arpa", "organizations": [{"id": ORG, "name": "Homelab", "type": role}]},
        "collections": cols if cols is not None else [
            {"id": COL, "organizationId": ORG, "readOnly": True, "hidePasswords": False, "manage": False}],
        "ciphers": ciphers if ciphers is not None else [
            {"id": "x1", "organizationId": ORG, "collectionIds": [COL], "name": "2.enc|secret"}],
    }


class Evaluate(unittest.TestCase):
    def test_as_designed(self):
        ok, lines = sd.evaluate(sync())
        self.assertTrue(ok, lines)
        self.assertIn("wpisy: 1 (własne konta: 0, spoza widocznych kolekcji: 0)", lines)

    def test_no_value_in_output(self):
        _, lines = sd.evaluate(sync())
        self.assertNotIn("2.enc|secret", "\n".join(lines))

    def test_pascal_case(self):
        ok, _ = sd.evaluate({"Profile": {"Email": "a", "Organizations": [{"Name": "Homelab", "Type": 2}]},
                             "Collections": [{"Id": COL, "ReadOnly": True, "HidePasswords": False}],
                             "Ciphers": [{"OrganizationId": ORG, "CollectionIds": [COL]}]})
        self.assertTrue(ok)

    def test_one_writable_collection_is_ok(self):
        # HOM-228: „Agenci — wygenerowane” lets the agent store generated values.
        cols = [{"id": COL, "readOnly": True, "hidePasswords": False},
                {"id": "c2", "readOnly": False, "hidePasswords": False, "manage": False}]
        ok, lines = sd.evaluate(sync(cols=cols))
        self.assertTrue(ok, lines)
        self.assertFalse(any(x.startswith("UWAGA: kolekcji") for x in lines))

    def test_only_collection_writable(self):
        ok, lines = sd.evaluate(sync(cols=[{"id": COL, "readOnly": False, "hidePasswords": False}]))
        self.assertFalse(ok)
        self.assertTrue(any("jedyna kolekcja" in x for x in lines))

    def test_two_writable_collections(self):
        cols = [{"id": COL, "readOnly": False, "hidePasswords": False},
                {"id": "c2", "readOnly": False, "hidePasswords": False}]
        ok, lines = sd.evaluate(sync(cols=cols))
        self.assertFalse(ok)
        self.assertTrue(any("pozwalają na zmiany" in x for x in lines))

    def test_manage_collection(self):
        ok, _ = sd.evaluate(sync(cols=[{"id": COL, "readOnly": True, "hidePasswords": False, "manage": True}]))
        self.assertFalse(ok)

    def test_hidden_passwords(self):
        ok, _ = sd.evaluate(sync(cols=[{"id": COL, "readOnly": True, "hidePasswords": True}]))
        self.assertFalse(ok)

    def test_own_item(self):
        ok, _ = sd.evaluate(sync(ciphers=[{"id": "p", "organizationId": None, "collectionIds": []}]))
        self.assertFalse(ok)

    def test_item_outside_collections(self):
        ok, _ = sd.evaluate(sync(ciphers=[{"id": "p", "organizationId": ORG, "collectionIds": ["other"]}]))
        self.assertFalse(ok)

    def test_admin_role(self):
        ok, _ = sd.evaluate(sync(role=1))
        self.assertFalse(ok)

    def test_no_org(self):
        ok, _ = sd.evaluate({"profile": {"email": "a", "organizations": []}, "collections": [], "ciphers": []})
        self.assertFalse(ok)

    def test_collection_without_id(self):
        ok, _ = sd.evaluate(sync(cols=[{"readOnly": True, "hidePasswords": False}], ciphers=[]))
        self.assertTrue(ok)

    def test_empty_collection_is_ok(self):
        ok, lines = sd.evaluate(sync(ciphers=[]))
        self.assertTrue(ok)
        self.assertIn("UWAGA: kolekcja jest pusta", lines)


class Login(unittest.TestCase):
    def test_sends_client_version(self):
        with mock.patch.object(sd.urllib.request, "urlopen", return_value=io.BytesIO(b'{"access_token": "t"}')) as m:
            self.assertEqual(sd.login("http://sejf", "user.x", "s"), "t")
        # urllib stores header names capitalized
        self.assertRegex(m.call_args.args[0].get_header("Bitwarden-client-version") or "", r"^\d+\.\d+\.\d+$")


class Files(unittest.TestCase):
    def test_modes(self):
        with tempfile.TemporaryDirectory() as d:
            os.chmod(d, 0o700)
            for n in sd.KEY_FILES:
                p = os.path.join(d, n)
                with open(p, "w") as f:
                    f.write("x")
                os.chmod(p, 0o600)
            self.assertEqual(sd.check_files(d), [])
            os.chmod(os.path.join(d, "haslo"), 0o644)
            self.assertEqual(sd.check_files(d), ["plik haslo ma prawa 644, ma być 600"])
            os.remove(os.path.join(d, "client_id"))
            self.assertIn("brak pliku client_id", sd.check_files(d))

    def test_missing_dir(self):
        self.assertEqual(sd.check_files("/nonexistent/sejf-agent"), ["brak katalogu /nonexistent/sejf-agent"])

    def test_device_id_stable(self):
        self.assertEqual(sd.device_id("user.x"), sd.device_id("user.x"))
        self.assertNotEqual(sd.device_id("user.x"), sd.device_id("user.y"))


if __name__ == "__main__":
    unittest.main()
