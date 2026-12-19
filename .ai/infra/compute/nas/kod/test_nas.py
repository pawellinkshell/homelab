#!/usr/bin/env python3
"""Tests for the nas unit (HOM-281). Run: python3 .ai/infra/compute/nas/kod/test_nas.py"""
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..", "..", "..")
loader = importlib.machinery.SourceFileLoader("nas_dysk", os.path.join(HERE, "nas-dysk"))
spec = importlib.util.spec_from_loader("nas_dysk", loader)
nd = importlib.util.module_from_spec(spec)
loader.exec_module(nd)


def read(*parts):
    with open(os.path.join(HERE, *parts)) as f:
        return f.read()


def disk(name, serial, size=750 * 10**9, children=(), mounts=()):
    return {"name": name, "path": f"/dev/{name}", "type": "disk", "size": size, "serial": serial,
            "mountpoints": list(mounts) or [None], "children": list(children)}


HDD = disk("sdb", "WX11A1234567")
CRUCIAL = disk("sda", "5000000000000001", size=2 * 10**12,
               children=[{"name": "sda1", "path": "/dev/sda1", "type": "part", "size": 1,
                          "mountpoints": ["/mnt/crucial"]}])
NVME = disk("nvme0n1", "FBFB180914S0003670", size=512 * 10**9)


class FindDisk(unittest.TestCase):
    def test_picks_by_serial(self):
        self.assertEqual(nd.find_disk("WX11A1234567", [NVME, CRUCIAL, HDD], {"sda", "nvme0n1"}), HDD)

    def refused(self, serial, disks, protected=frozenset({"sda", "nvme0n1"})):
        with self.assertRaises(nd.Odmowa) as e:
            nd.find_disk(serial, disks, protected)
        return str(e.exception)

    def test_never_crucial_or_system(self):
        self.assertIn("Crucial", self.refused("5000000000000001", [CRUCIAL, HDD]))
        self.assertIn("systemowy", self.refused("FBFB180914S0003670", [NVME, HDD]))

    def test_mounted_disk_refused_even_if_unprotected(self):
        self.assertIn("zamontowane", self.refused("5000000000000001", [CRUCIAL], set()))

    def test_unmounted_lvm_or_raid_member_refused(self):
        lv = {"name": "vg-data", "path": "/dev/mapper/vg-data", "type": "lvm", "size": 1, "mountpoints": [None]}
        pv = disk("sdc", "PV12345678", children=[{"name": "sdc1", "path": "/dev/sdc1", "type": "part",
                                                  "size": 1, "mountpoints": [None], "children": [lv]}])
        self.assertIn("w użyciu", self.refused("PV12345678", [pv]))
        md = disk("sdd", "MD12345678", children=[{"name": "md0", "path": "/dev/md0", "type": "raid1",
                                                  "size": 1, "mountpoints": [None]}])
        self.assertIn("w użyciu", self.refused("MD12345678", [md]))

    def test_unknown_duplicate_or_short_serial(self):
        self.assertIn("0 dysków", self.refused("NOPE1234", [HDD]))
        self.assertIn("2 dysków", self.refused("WX11A1234567", [HDD, disk("sdc", "WX11A1234567")]))
        self.assertIn("pełny numer", self.refused("WX", [HDD]))
        self.assertIn("pełny numer", self.refused("", [HDD]))

    def test_size_sanity(self):
        big = disk("sdc", "ZZ9912345", size=12 * 10**12)
        self.assertIn("750 GB", self.refused("ZZ9912345", [big]))

    def test_confirm_must_repeat_serial(self):
        with self.assertRaises(nd.Odmowa):
            nd.formatuj("WX11A1234567", "WX11A1234568")
        self.assertEqual(nd.main(["formatuj", "WX11A1234567"]), 1)   # no --potwierdz: usage


class Fstab(unittest.TestCase):
    def test_replaces_old_entry_keeps_rest(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("UUID=c /mnt/crucial ext4 defaults,nofail 0 2\n"
                    "# UUID=old /mnt/szybki ext4\nUUID=old /mnt/szybki ext4 defaults 0 2\n")
        nd.update_fstab("new-uuid", f.name)
        text = open(f.name).read()
        os.unlink(f.name)
        self.assertIn("UUID=c /mnt/crucial", text)
        self.assertIn("# UUID=old /mnt/szybki", text)
        self.assertNotIn("UUID=old /mnt/szybki ext4 defaults 0 2", text)
        self.assertIn("UUID=new-uuid /mnt/szybki ext4 defaults,noatime,nofail", text)


class Samba(unittest.TestCase):
    def setUp(self):
        self.conf = read("ct", "smb.conf")

    def opt(self, name):
        m = re.search(r"^\s*%s\s*=\s*(.+)$" % re.escape(name), self.conf, re.M)
        return m and m.group(1).strip()

    def test_security(self):
        self.assertEqual(self.opt("server min protocol"), "SMB3")
        self.assertEqual(self.opt("server signing"), "mandatory")
        self.assertEqual(self.opt("disable netbios"), "yes")
        self.assertEqual(self.opt("smb ports"), "445")
        self.assertEqual(self.opt("map to guest"), "never")
        self.assertEqual(self.opt("restrict anonymous"), "2")
        self.assertNotRegex(self.conf, r"guest ok\s*=\s*yes|public\s*=\s*yes")
        self.assertIn("hosts allow = 192.168.51.0/24", self.conf)

    def test_shares_for_two_people(self):
        shares = re.findall(r"^\[([^\]]+)\]", self.conf, re.M)
        self.assertEqual(shares, ["global", "wspolne", "prywatne-pawel", "prywatne-wiktoria"])
        people = re.search(r"PEOPLE=\(([^)]*)\)", read("ct", "setup.sh")).group(1).split()
        self.assertEqual(people, ["pawel", "wiktoria"])
        for p in people:
            self.assertRegex(self.conf, r"\[prywatne-%s\][^\[]*valid users = %s\n" % (p, p))

    def test_paths_under_mount_point(self):
        for path in re.findall(r"^\s*path = (\S+)", self.conf, re.M):
            self.assertTrue(path.startswith("/srv/szybki/"), path)
        self.assertIn("mp=/srv/szybki,backup=0", read("utworz-ct.sh"))

    def test_firewall_only_smb_from_lan(self):
        nft = read("ct", "nftables.conf")
        self.assertIn("policy drop", nft)
        self.assertEqual(re.findall(r"dport (\S+) accept", nft), ["445"])


class Wiring(unittest.TestCase):
    def test_address_matches_map(self):
        ip = re.search(r"^IP=(\S+)", read("utworz-ct.sh"), re.M).group(1)
        with open(os.path.join(ROOT, ".ai", "infra", "nodes", "network", "kod", "README.md")) as f:
            self.assertRegex(f.read(), r"CT 106 `nas`.*`%s`" % re.escape(ip))

    def test_ct_in_homepage(self):
        with open(os.path.join(ROOT, ".ai", "modules", "homepage", "kod", "hoststats", "hoststats.py")) as f:
            self.assertIn('"ct106": "106"', f.read())

    def test_shell_syntax(self):
        for name in ("utworz-ct.sh", os.path.join("ct", "setup.sh")):
            r = subprocess.run(["bash", "-n", os.path.join(HERE, name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + r.stderr)


if __name__ == "__main__":
    unittest.main()
