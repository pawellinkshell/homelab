#!/usr/bin/env python3
"""Tests for .ai/platform/services/vaultwarden/kod/sekret (HOM-228). No vault, no network: a fake /api/sync built with a
test RSA key generated here, local file writes in a temp dir, SSH replaced by a fake runner."""
import base64
import contextlib
import hashlib
import importlib.machinery
import importlib.util
import io
import os
import random
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("sekret", os.path.join(HERE, "sekret"))
_spec = importlib.util.spec_from_loader("sekret", _loader)
sk = importlib.util.module_from_spec(_spec)
_loader.exec_module(sk)

EMAIL = "Agent-CT103@sejf.home.arpa"
USER_ID = "user-ct103"
MASTER = "haslo"
KDF = {"kdf": 0, "kdfIterations": 1000}
ORG, COL, GEN = "org-1", "col-agenci", "col-gen"
VALUE = "wartosc-testowa"


# --- a throwaway RSA key (pure Python, test only) ----------------------------------------------
def _probable_prime(bits, rnd):
    while True:
        n = rnd.getrandbits(bits) | (1 << (bits - 1)) | 1
        if all(n % p for p in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37)) and _miller_rabin(n, rnd):
            return n


def _miller_rabin(n, rnd, rounds=20):
    d, r = n - 1, 0
    while d % 2 == 0:
        d, r = d // 2, r + 1
    for _ in range(rounds):
        x = pow(rnd.randrange(2, n - 1), d, n)
        if x in (1, n - 1):
            continue
        for _ in range(r - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _der(tag, body):
    n = len(body)
    ln = bytes([n]) if n < 128 else bytes([0x80 | ((n.bit_length() + 7) // 8)]) + n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag]) + ln + body


def _int(v):
    b = v.to_bytes((v.bit_length() + 8) // 8, "big")
    return _der(0x02, b)


def make_rsa():
    rnd = random.Random(228)
    e = 65537
    while True:
        p, q = _probable_prime(512, rnd), _probable_prime(512, rnd)
        phi = (p - 1) * (q - 1)
        if p != q and phi % e:
            break
    n, d = p * q, pow(e, -1, phi)
    rsa = _der(0x30, b"".join(_int(x) for x in (0, n, e, d, p, q, d % (p - 1), d % (q - 1), pow(q, -1, p))))
    alg = _der(0x30, _der(0x06, bytes.fromhex("2a864886f70d010101")) + b"\x05\x00")
    return n, e, _der(0x30, _int(0) + alg + _der(0x04, rsa))


def oaep_encrypt(msg, n, e, h=hashlib.sha1):
    k, hl = (n.bit_length() + 7) // 8, h().digest_size
    assert len(msg) <= k - 2 * hl - 2, "message too long for this key"
    db = h(b"").digest() + b"\x00" * (k - len(msg) - 2 * hl - 2) + b"\x01" + msg
    seed = os.urandom(hl)
    mdb = bytes(a ^ b for a, b in zip(db, sk._mgf1(seed, k - hl - 1, h)))
    mseed = bytes(a ^ b for a, b in zip(seed, sk._mgf1(mdb, hl, h)))
    return pow(int.from_bytes(b"\x00" + mseed + mdb, "big"), e, n).to_bytes(k, "big")


N, E, PKCS8 = make_rsa()


def _read(path):
    with open(path) as f:
        return f.read()


def fake_sync(gen=True, gen_readonly=False, extra=()):
    user_key, org_key = os.urandom(64), os.urandom(64)
    mk = sk.master_key(MASTER, EMAIL, KDF)
    item_key = os.urandom(64)
    ciphers = [
        {"id": "c1", "organizationId": ORG, "collectionIds": [COL], "name": sk.enc_encrypt("Immich — klucz", org_key),
         "login": {"password": sk.enc_encrypt(VALUE, org_key), "username": sk.enc_encrypt("api", org_key)},
         "notes": sk.enc_encrypt("notatka", org_key),
         "fields": [{"name": sk.enc_encrypt("Drugi klucz", org_key), "value": sk.enc_encrypt("drugi", org_key)}]},
        # item with its own cipher key (newer clients)
        {"id": "c2", "organizationId": ORG, "collectionIds": [COL], "key": sk.enc_encrypt(item_key, org_key),
         "name": sk.enc_encrypt("Notatka — tylko", item_key), "login": None,
         "notes": sk.enc_encrypt("  wartosc-z-notatki\n", item_key)},
        {"id": "c3", "organizationId": ORG, "collectionIds": [COL], "deletedDate": "2026-11-01",
         "name": sk.enc_encrypt("Immich — klucz", org_key), "login": {}},
    ] + [dict(x, name=sk.enc_encrypt(x["name"], org_key)) for x in extra]
    cols = [{"id": COL, "organizationId": ORG, "name": sk.enc_encrypt("Agenci", org_key), "readOnly": True}]
    if gen:
        cols.append({"id": GEN, "organizationId": ORG, "name": sk.enc_encrypt(sk.GEN_COLLECTION, org_key),
                     "readOnly": gen_readonly})
    data = {"profile": {"id": USER_ID, "email": EMAIL, "key": sk.enc_encrypt(user_key, mk),
                        "privateKey": sk.enc_encrypt(PKCS8, user_key),
                        "organizations": [{"id": ORG, "name": "Homelab", "type": 2,
                                           "key": "4." + base64.b64encode(oaep_encrypt(org_key, N, E)).decode()}]},
            "collections": cols, "ciphers": ciphers}
    return data, org_key


class Crypto(unittest.TestCase):
    def test_fips197_aes256(self):
        rk = sk._expand_key(bytes(range(32)))
        ct = sk._encrypt_block(rk, bytes.fromhex("00112233445566778899aabbccddeeff"))
        self.assertEqual(ct.hex(), "8ea2b7ca516745bfeafc49904b496089")
        self.assertEqual(sk._decrypt_block(rk, ct).hex(), "00112233445566778899aabbccddeeff")

    def test_cbc_roundtrip(self):
        key, iv = os.urandom(32), os.urandom(16)
        for n in (0, 1, 15, 16, 17, 100):
            data = os.urandom(n)
            self.assertEqual(sk.aes_cbc_decrypt(key, iv, sk.aes_cbc_encrypt(key, iv, data)), data)

    def test_encstring_roundtrip_and_mac(self):
        key = os.urandom(64)
        enc = sk.enc_encrypt("zażółć", key)
        self.assertTrue(enc.startswith("2."))
        self.assertEqual(sk.enc_decrypt(enc, key).decode(), "zażółć")
        with self.assertRaises(sk.Fail) as c:
            sk.enc_decrypt(enc, os.urandom(64))
        self.assertEqual(c.exception.code, 6)
        with self.assertRaises(sk.Fail):
            sk.enc_decrypt("0." + enc[2:], key)

    def test_rsa_oaep_sha1_and_sha256(self):
        priv = sk.rsa_private_key(PKCS8)
        self.assertEqual(priv[0], N)
        msg = os.urandom(64)
        self.assertEqual(sk.org_key("4." + base64.b64encode(oaep_encrypt(msg, N, E)).decode(), priv), msg)
        short = msg[:32]  # a 1024-bit test key holds at most 62 bytes with OAEP-SHA256
        enc = oaep_encrypt(short, N, E, hashlib.sha256)
        self.assertEqual(sk.org_key("3." + base64.b64encode(enc).decode(), priv), short)
        with self.assertRaises(sk.Fail):
            sk.org_key("4." + base64.b64encode(enc).decode(), priv)

    def test_master_key_salt_is_lowercase_email(self):
        self.assertEqual(sk.master_key("p", " A@B ", KDF), sk.master_key("p", "a@b", KDF))
        self.assertEqual(len(sk.master_key("p", "a@b", KDF)), 64)

    def test_argon2_refused(self):
        with self.assertRaises(sk.Fail) as c:
            sk.master_key("p", "a@b", {"kdf": 1, "kdfIterations": 3})
        self.assertEqual(c.exception.code, 6)

    def test_wrong_password(self):
        data, _ = fake_sync()
        with self.assertRaises(sk.Fail) as c:
            sk.Vault(data, "zle", KDF)
        self.assertEqual(c.exception.code, 6)


class VaultView(unittest.TestCase):
    def setUp(self):
        self.data, self.org_key = fake_sync()
        self.v = sk.Vault(self.data, MASTER, KDF)

    def test_names_skip_trash(self):
        self.assertEqual(self.v.names(), [("Immich — klucz", "Agenci"), ("Notatka — tylko", "Agenci")])

    def test_values(self):
        c = self.v.find("Immich — klucz")
        self.assertEqual(self.v.value(c, "haslo"), VALUE)
        self.assertEqual(self.v.value(c, "uzytkownik"), "api")
        self.assertEqual(self.v.value(c, "notatka"), "notatka")
        self.assertEqual(self.v.value(c, "pole:Drugi klucz"), "drugi")
        with self.assertRaises(sk.Fail):
            self.v.value(c, "pole:brak")

    def test_password_falls_back_to_note_with_cipher_key(self):
        self.assertEqual(self.v.value(self.v.find("Notatka — tylko"), "haslo"), "wartosc-z-notatki")

    def test_missing_and_duplicate(self):
        with self.assertRaises(sk.Fail) as c:
            self.v.find("Nie ma")
        self.assertEqual(c.exception.code, 1)
        data, _ = fake_sync(extra=[{"id": "d", "organizationId": ORG, "collectionIds": [COL], "name": "Immich — klucz"}])
        with self.assertRaises(sk.Fail) as c:
            sk.Vault(data, MASTER, KDF).find("Immich — klucz")
        self.assertIn("2 razy", str(c.exception))

    def test_new_item_is_encrypted_with_org_key(self):
        body = self.v.new_item("Nowy — wpis", "wartosc", "notatka")
        self.assertEqual(body["collectionIds"], [GEN])
        c = body["cipher"]
        self.assertEqual(c["organizationId"], ORG)
        self.assertEqual(c["encryptedFor"], USER_ID)
        self.assertNotIn("wartosc", str(body))
        self.assertEqual(sk.enc_decrypt(c["login"]["password"], self.org_key), b"wartosc")
        self.assertEqual(sk.enc_decrypt(c["name"], self.org_key), "Nowy — wpis".encode())

    def test_gen_collection_missing_or_readonly(self):
        for kw in ({"gen": False}, {"gen_readonly": True}):
            v = sk.Vault(fake_sync(**kw)[0], MASTER, KDF)
            with self.assertRaises(sk.Fail) as c:
                v.new_item("x", "y", "z")
            self.assertEqual(c.exception.code, 1)


class Targets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def test_bad_targets(self):
        for p in ("-", "/dev/stdout", "/proc/self/fd/1", "relative/file", "/run/user/1000/x", "/tmp/a\nb"):
            with self.assertRaises(sk.Fail, msg=p):
                sk.check_target(p, None)
        with self.assertRaises(sk.Fail):
            sk.check_target("/tmp/x.env", "1BAD")
        sk.check_target("~/.config/homelab/x", None)
        sk.check_target("/opt/homepage/.env", "HOSTSTATS_LINEAR_TOKEN")

    def test_file_mode_600_and_no_overwrite(self):
        p = os.path.join(self.d, "tok")
        out = sk.write_target(VALUE, p)
        self.assertNotIn(VALUE, out)
        self.assertEqual(_read(p), VALUE + "\n")
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
        with self.assertRaises(sk.Fail) as c:
            sk.write_target("inna", p)
        self.assertEqual(c.exception.code, 5)
        sk.write_target("inna", p, force=True)
        self.assertEqual(_read(p), "inna\n")
        self.assertEqual([f for f in os.listdir(self.d)], ["tok"])  # no temp files left

    def test_missing_dir_and_multiline(self):
        with self.assertRaises(sk.Fail):
            sk.write_target(VALUE, os.path.join(self.d, "nie", "ma"))
        with self.assertRaises(sk.Fail):
            sk.write_target("a\nb", os.path.join(self.d, "x"))

    def test_env_variable(self):
        p = os.path.join(self.d, ".env")
        with open(p, "w") as f:
            f.write("A=1\n# komentarz\nTOKEN=stary\nB=2")
        os.chmod(p, 0o640)
        with self.assertRaises(sk.Fail):
            sk.write_target(VALUE, p, zmienna="TOKEN")
        sk.write_target(VALUE, p, zmienna="TOKEN", force=True)
        sk.write_target("a b$c", p, zmienna="NOWY")
        self.assertEqual(_read(p), f"A=1\n# komentarz\nTOKEN={VALUE}\nB=2\nNOWY='a b$c'\n")
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o640)
        with self.assertRaises(sk.Fail):
            sk.write_target("it's", p, zmienna="Z")

    def test_env_new_file_is_600(self):
        p = os.path.join(self.d, "nowy.env")
        sk.write_target(VALUE, p, zmienna="X")
        self.assertEqual(_read(p), f"X={VALUE}\n")
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)

    def test_remote_value_only_on_stdin(self):
        seen = {}

        def runner(cmd, input, **kw):
            seen.update(cmd=cmd, input=input)
            return subprocess.CompletedProcess(cmd, 0, "zapisano /opt/x/.env (zmienna T), prawa 600", "")

        out = sk.write_target(VALUE, "/opt/x/.env", host="docker", zmienna="T", runner=runner)
        self.assertEqual(seen["cmd"][:2], ["ssh", "docker"])
        self.assertNotIn(VALUE, " ".join(seen["cmd"]))
        self.assertEqual(seen["input"], VALUE)
        self.assertTrue(out.startswith("docker:zapisano"))

    def test_remote_output_with_value_is_hidden(self):
        def runner(cmd, input, **kw):
            return subprocess.CompletedProcess(cmd, 1, "", "echo " + input)

        with self.assertRaises(sk.Fail) as c:
            sk.write_target(VALUE, "/opt/x", host="docker", runner=runner)
        self.assertNotIn(VALUE, str(c.exception))

    def test_generate(self):
        self.assertEqual(len(sk.generate("haslo", 32)), 32)
        self.assertTrue(sk.generate("haslo", 40).isalnum())
        self.assertEqual(len(sk.generate("hex", 16)), 32)
        self.assertNotEqual(sk.generate("base64", 32), sk.generate("base64", 32))


class Main(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data, self.org_key = fake_sync()
        self.posted = []
        vault = sk.Vault(self.data, MASTER, KDF)
        self.patches = [
            mock.patch.object(sk.sd, "check_files", return_value=[]),
            mock.patch.object(sk, "open_vault", return_value=(vault, "token")),
            mock.patch.object(sk, "_post_json", side_effect=lambda url, path, body, token=None: self.posted.append((path, body))),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sk.main(["--url", "http://127.0.0.1:1", *argv])
        return code, out.getvalue(), err.getvalue()

    def test_lista_names_only(self):
        code, out, _ = self.run_main("lista")
        self.assertEqual(code, 0)
        self.assertIn("Immich — klucz\t[Agenci]", out)
        self.assertNotIn(VALUE, out)

    def test_pobierz(self):
        p = os.path.join(self.tmp.name, "tok")
        code, out, err = self.run_main("pobierz", "Immich — klucz", p)
        self.assertEqual(code, 0, err)
        self.assertNotIn(VALUE, out + err)
        self.assertEqual(_read(p), VALUE + "\n")

    def test_pobierz_missing(self):
        code, _, err = self.run_main("pobierz", "Brak", os.path.join(self.tmp.name, "x"))
        self.assertEqual(code, 1)
        self.assertIn("brak wpisu", err)

    def test_bad_target_before_vault(self):
        code, _, _ = self.run_main("pobierz", "Immich — klucz", "/dev/stdout")
        self.assertEqual(code, 2)
        sk.open_vault.assert_not_called()

    def test_utworz(self):
        p = os.path.join(self.tmp.name, ".env")
        code, out, err = self.run_main("utworz", "Nowa usługa — klucz", p, "--zmienna", "KLUCZ", "--rodzaj", "hex")
        self.assertEqual(code, 0, err)
        path, body = self.posted[0]
        self.assertEqual(path, "/api/ciphers/create")
        value = sk.enc_decrypt(body["cipher"]["login"]["password"], self.org_key).decode()
        self.assertEqual(_read(p), f"KLUCZ={value}\n")
        self.assertNotIn(value, out + err)
        self.assertIn(p, sk.enc_decrypt(body["cipher"]["notes"], self.org_key).decode())

    def test_utworz_existing_name(self):
        code, _, _ = self.run_main("utworz", "Immich — klucz", os.path.join(self.tmp.name, "x"))
        self.assertEqual(code, 1)
        self.assertEqual(self.posted, [])

    def test_utworz_write_fails_after_vault(self):
        code, _, err = self.run_main("utworz", "Nowy", os.path.join(self.tmp.name, "nie", "ma"))
        self.assertEqual(code, 5)
        self.assertEqual(len(self.posted), 1)
        self.assertIn("sekret pobierz 'Nowy'", err)

    def test_key_files_missing(self):
        with mock.patch.object(sk.sd, "check_files", return_value=["brak pliku haslo"]):
            code, _, _ = self.run_main("lista")
        self.assertEqual(code, 4)


if __name__ == "__main__":
    unittest.main()
