#!/usr/bin/env python3
"""Tests for straznik-lacza (HOM-475). Run: python3 .ai/platform/services/straznik-lacza/kod/test_straznik_lacza.py"""
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import time
import unittest

os.environ["TZ"] = "Europe/Warsaw"
time.tzset()

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("straznik", os.path.join(HERE, "straznik-lacza"))
spec = importlib.util.spec_from_loader("straznik", loader)
sl = importlib.util.module_from_spec(spec)
loader.exec_module(sl)

PORT = "enx6c1ff7d340ad"
INTERFACES = """auto lo
iface lo inet loopback

iface nic0 inet manual

iface nic1 inet manual

auto vmbr0
iface vmbr0 inet static
\taddress 192.168.51.10/24
\tgateway 192.168.51.1
\tbridge-ports enx6c1ff7d340ad  # USB 2.5G (HOM-475)
\tbridge-stp off
\tbridge-fd 0

iface vmbr1 inet manual
\tbridge-ports nic1

source /etc/network/interfaces.d/*
"""


def at(h, m, s=0, day=22):
    return time.mktime((2026, 11, day, h, m, s, 0, 0, -1))


class FakeSys:
    """Minimal sysfs: vmbr0 with a USB port on 2-1:1.0 bound to r8152."""

    def __init__(self, root, usb=True, in_bridge=True):
        self.root = root
        j = lambda *p: os.path.join(root, *p)
        os.makedirs(j("class", "net", "vmbr0", "brif"))
        os.makedirs(j("bus", "usb", "drivers", "r8152"))
        os.makedirs(j("bus", "usb", "devices"))
        for f in ("bind", "unbind"):
            open(j("bus", "usb", "drivers", "r8152", f), "w").close()
        if usb:
            intf = j("devices", "usb2", "2-1", "2-1:1.0")
            os.makedirs(intf)
            os.symlink(j("bus", "usb"), os.path.join(intf, "subsystem"))
            os.symlink(j("bus", "usb", "drivers", "r8152"), os.path.join(intf, "driver"))
            with open(j("devices", "usb2", "2-1", "authorized"), "w") as f:
                f.write("1")
            os.symlink(j("devices", "usb2", "2-1"), j("bus", "usb", "devices", "2-1"))
        else:
            intf = j("devices", "pci0000:00", "0000:00:1f.6")
            os.makedirs(intf)
            os.makedirs(j("bus", "pci"))
            os.symlink(j("bus", "pci"), os.path.join(intf, "subsystem"))
        self.intf = intf
        self.plug(in_bridge)

    def plug(self, in_bridge=True):
        net = os.path.join(self.root, "class", "net", PORT)
        os.makedirs(net, exist_ok=True)
        if not os.path.lexists(os.path.join(net, "device")):
            os.symlink(self.intf, os.path.join(net, "device"))
        with open(os.path.join(net, "carrier"), "w") as f:
            f.write("1")
        if in_bridge:
            open(os.path.join(self.root, "class", "net", "vmbr0", "brif", PORT), "w").close()

    def unplug(self):
        net = os.path.join(self.root, "class", "net", PORT)
        for f in os.listdir(net):
            os.remove(os.path.join(net, f))
        os.rmdir(net)
        brif = os.path.join(self.root, "class", "net", "vmbr0", "brif", PORT)
        if os.path.exists(brif):
            os.remove(brif)

    def read(self, *p):
        with open(os.path.join(self.root, *p)) as f:
            return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        sl.SYS = os.path.join(self.tmp.name, "sys")
        sl.MISTRZ = {}
        sl.METRYKI = os.path.join(self.tmp.name, "zrzuty-stan", "lacze.json")
        os.makedirs(sl.SYS)
        self.cmds = []
        self.logs = []
        sl.run = self.fake_run
        sl.sleep = lambda s: None
        sl.log = lambda lvl, msg: self.logs.append((lvl, msg))

    def fake_run(self, cmd, timeout=20):
        self.cmds.append(cmd)
        return 0, ""

    def text(self):
        return "\n".join(m for _, m in self.logs)


class BridgePorts(unittest.TestCase):
    def test_vmbr0_port_from_interfaces(self):
        self.assertEqual(sl.porty_mostu(INTERFACES), [PORT])

    def test_other_bridge(self):
        self.assertEqual(sl.porty_mostu(INTERFACES, "vmbr1"), ["nic1"])

    def test_none_and_missing(self):
        self.assertEqual(sl.porty_mostu("auto vmbr0\niface vmbr0 inet manual\n bridge-ports none\n"), [])
        self.assertEqual(sl.porty_mostu("auto lo\niface lo inet loopback\n"), [])

    def test_underscore_form_and_two_ports(self):
        self.assertEqual(sl.porty_mostu("iface vmbr0 inet manual\n bridge_ports nic1 enxaa\n"),
                         ["nic1", "enxaa"])


class Sysfs(Base):
    def test_usb_port(self):
        FakeSys(sl.SYS)
        self.assertEqual(sl.usb_karty(PORT), {"interfejs": "2-1:1.0", "sterownik": "r8152"})
        self.assertEqual(sl.urzadzenie_usb("2-1:1.0"), "2-1")
        self.assertTrue(sl.nosna(PORT))

    def test_pci_port_is_not_usb(self):
        FakeSys(sl.SYS, usb=False)
        self.assertIsNone(sl.usb_karty(PORT))

    def test_missing_port(self):
        self.assertIsNone(sl.usb_karty(PORT))
        self.assertIsNone(sl.nosna(PORT))


class Ladder(Base):
    def setUp(self):
        super().setUp()
        self.fs = FakeSys(sl.SYS)
        self.stan = {}

    def tick(self, t, ok):
        return sl.przebieg(self.stan, t, [PORT], ok)

    def test_healthy_is_quiet_after_first_line(self):
        self.assertEqual(self.tick(at(10, 0), True), 0)
        self.assertEqual(len(self.logs), 1)
        self.assertIn("łącze OK", self.logs[0][1])
        self.tick(at(10, 1), True)
        self.assertEqual(len(self.logs), 1)
        self.assertEqual(self.stan["usb"][PORT]["interfejs"], "2-1:1.0")
        self.assertEqual(self.cmds, [])

    def test_no_action_before_threshold(self):
        self.tick(at(11, 5), False)
        self.tick(at(11, 6), False)
        self.assertEqual(self.cmds, [])
        self.assertEqual(self.tick(at(11, 7), True), 0)
        self.assertNotIn("bledy", self.stan)
        self.assertNotIn("historia", self.stan)

    def test_steps_escalate_with_cooldown_and_never_reboot(self):
        for m in range(5, 8):
            self.assertEqual(self.tick(at(11, m), False), 1)
        self.assertEqual(self.stan["kroki"][0]["krok"], "link")
        self.assertIn(["ip", "link", "set", "dev", PORT, "down"], self.cmds)
        self.assertIn(["ip", "link", "set", "dev", PORT, "up"], self.cmds)
        self.assertTrue(any(c[0] == "lsusb" for c in self.cmds), "diagnostics before the step")
        n = len(self.cmds)
        self.tick(at(11, 8), False)
        self.tick(at(11, 9), False)
        self.assertEqual(len(self.cmds), n, "cooldown between steps")
        self.tick(at(11, 10), False)
        self.assertEqual([k["krok"] for k in self.stan["kroki"]], ["link", "sterownik"])
        drv = ("bus", "usb", "drivers", "r8152")
        self.assertEqual(self.fs.read(*drv, "unbind"), "2-1:1.0")
        self.assertEqual(self.fs.read(*drv, "bind"), "2-1:1.0")
        self.tick(at(11, 13), False)
        self.assertEqual([k["krok"] for k in self.stan["kroki"]], ["link", "sterownik", "usb"])
        self.assertEqual(self.fs.read("devices", "usb2", "2-1", "authorized"), "1")
        for c in self.cmds:
            self.assertNotIn(c[0], ("reboot", "shutdown", "systemctl"), c)
        # ladder exhausted: nothing for an hour, then from the start
        n = len(self.cmds)
        for m in range(14, 60):
            self.tick(at(11, m), False)
        self.assertEqual(len(self.cmds), n)
        self.tick(at(12, 13), False)
        self.assertEqual(self.stan["kroki"][-1]["krok"], "link")

    def test_recovery_logs_duration_and_steps(self):
        for m in range(5, 8):
            self.tick(at(11, m), False)
        self.assertEqual(self.tick(at(11, 9), True), 0)
        self.assertIn("łącze wróciło po 4 min", self.text())
        self.assertIn("kroki: link", self.text())
        h = self.stan["historia"][-1]
        self.assertEqual((h["od"], h["kroki"][0]["krok"]), ("2026-11-22 11:05:00", "link"))
        for k in ("bledy", "od", "krok", "kroki", "ostatnia_akcja"):
            self.assertNotIn(k, self.stan)

    def test_daily_cap(self):
        t = at(0, 0)
        for i in range(600):
            self.tick(t + 60 * i, False)
        self.assertEqual(self.stan["akcje_dzis"], sl.LIMIT_DZIENNY)
        self.assertEqual(len(self.stan["kroki"]), sl.LIMIT_DZIENNY)
        self.tick(at(0, 1, day=23), False)
        self.assertEqual(self.stan["akcje_dzis"], 1, "new day resets the cap")

    def test_readds_port_to_bridge(self):
        os.remove(os.path.join(sl.SYS, "class", "net", "vmbr0", "brif", PORT))
        for m in range(5, 8):
            self.tick(at(11, m), False)
        self.assertIn(["ip", "link", "set", "dev", PORT, "master", "vmbr0"], self.cmds)

    def test_vanished_usb_nic_uses_remembered_device(self):
        self.tick(at(10, 0), True)
        self.fs.unplug()
        for m in range(5, 8):
            self.tick(at(11, m), False)
        self.assertIn("nie istnieje", self.text())
        self.assertNotIn("kroki", self.stan, "skipped step does not count")
        self.tick(at(11, 10), False)        # sterownik: bind from the remembered interface
        self.assertEqual(self.fs.read("bus", "usb", "drivers", "r8152", "bind"), "2-1:1.0")
        self.assertIn("nie wrócił", self.text())

    def test_proba_changes_nothing(self):
        for m in range(5, 7):
            self.tick(at(11, m), False)
        self.assertEqual(sl.przebieg(self.stan, at(11, 7), [PORT], False, proba=True), 1)
        self.assertEqual(self.cmds, [])
        self.assertNotIn("kroki", self.stan)


class PciPort(Base):
    def test_only_link_step(self):
        FakeSys(sl.SYS, usb=False)
        stan = {}
        for m in range(0, 20):
            sl.przebieg(stan, at(11, m), [PORT], False)
        self.assertEqual([k["krok"] for k in stan["kroki"]], ["link"])
        self.assertIn("pominięte", self.text())


class Main(Base):
    def test_config_error_and_state_file(self):
        FakeSys(sl.SYS)
        sl.INTERFACES = os.path.join(self.tmp.name, "interfaces")
        sl.STAN = os.path.join(self.tmp.name, "stan", "stan.json")
        sl.lacze_ok = lambda cele=None: True
        self.assertEqual(sl.main([]), 2)
        with open(sl.INTERFACES, "w") as f:
            f.write(INTERFACES)
        self.assertEqual(sl.main([]), 0)
        with open(sl.STAN) as f:
            self.assertIn("ostatni_ok", json.load(f))


BOND = """auto lo
iface lo inet loopback

auto nic1
iface nic1 inet manual

iface enx6c1ff7d340ad inet manual

auto bond0
iface bond0 inet manual
\tbond-slaves enx6c1ff7d340ad nic1
\tbond-mode active-backup
\tbond-primary enx6c1ff7d340ad
\tbond-arp-interval 1000
\tbond-arp-ip-target 192.168.51.1

auto vmbr0
iface vmbr0 inet static
\taddress 192.168.51.10/24
\tbridge-ports bond0
"""


class Bond(Base):
    """HOM-478: vmbr0 on bond0 (USB primary + nic1 backup)."""

    def setUp(self):
        super().setUp()
        self.fs = FakeSys(sl.SYS, in_bridge=False)
        j = lambda *p: os.path.join(sl.SYS, *p)
        os.makedirs(j("class", "net", "bond0", "bonding"))
        os.makedirs(j("class", "net", "nic1"))
        self.active(PORT)
        sl.INTERFACES = os.path.join(self.tmp.name, "interfaces")
        sl.STAN = os.path.join(self.tmp.name, "stan.json")
        with open(sl.INTERFACES, "w") as f:
            f.write(BOND)
        sl.lacze_ok = lambda cele=None: True
        sl.PROC = os.path.join(self.tmp.name, "proc")
        os.makedirs(os.path.join(sl.PROC, "net", "bonding"))
        self.journal = ""
        self.alerts = []
        sl.alert = lambda t, m: self.alerts.append((t, m)) or True

    def fake_run(self, cmd, timeout=20):
        self.cmds.append(cmd)
        return 0, self.journal if cmd[0] == "journalctl" else ""

    def bpath(self, name):
        return os.path.join(sl.SYS, "class", "net", "bond0", "bonding", name)

    def slaves_path(self):
        return self.bpath("slaves")

    def slaves(self):
        with open(self.slaves_path()) as f:
            return f.read()

    def carrier(self, name):
        with open(os.path.join(sl.SYS, "class", "net", name, "carrier"), "w") as f:
            f.write("1")

    def enslave(self, name):
        link = os.path.join(sl.SYS, "class", "net", name, "master")
        if not os.path.lexists(link):
            os.symlink(os.path.join(sl.SYS, "class", "net", "bond0"), link)

    def lfc(self, n):
        with open(os.path.join(sl.PROC, "net", "bonding", "bond0"), "w") as f:
            f.write(f"Bonding Mode: fault-tolerance\n\nSlave Interface: {PORT}\nMII Status: up\n"
                    f"Link Failure Count: {n}\n\nSlave Interface: nic1\nLink Failure Count: 4\n")

    def active(self, name):
        with open(os.path.join(sl.SYS, "class", "net", "bond0", "bonding", "active_slave"), "w") as f:
            f.write(name + "\n")

    def test_layout(self):
        karty, mistrz, bond, primary = sl.uklad(BOND)
        self.assertEqual(karty, [PORT, "nic1"])
        self.assertEqual(mistrz, {PORT: "bond0", "nic1": "bond0"})
        self.assertEqual((bond, primary), ("bond0", PORT))
        self.assertEqual(sl.uklad(INTERFACES)[1:], ({PORT: "vmbr0"}, None, None))

    def test_primary_active_is_ok(self):
        self.assertEqual(sl.main([]), 0)
        self.assertEqual([c for c in self.cmds if c[0] != "journalctl"], [])

    def test_backup_active_disables_primary_once(self):
        """HOM-649: no ladder on the USB primary; after PROG runs it leaves the bond, one alert."""
        self.active("nic1")
        self.carrier("nic1")
        self.enslave(PORT)
        codes = [sl.main([]) for _ in range(5)]
        self.assertEqual(codes, [3, 3, 0, 0, 0])
        self.assertEqual(self.slaves(), f"-{PORT}")
        self.assertFalse(any(c[:2] == ["ip", "link"] and PORT in c for c in self.cmds))
        self.assertEqual(len(self.alerts), 1)
        self.assertIn("straznik-lacza-usb-wroc", self.alerts[0][1])
        with open(sl.STAN) as f:
            self.assertEqual(json.load(f)["usb_wylaczona"]["karta"], PORT)
        # back in the bond after a reboot: out again, quietly, exit 0
        self.active(PORT)
        self.enslave(PORT)
        os.remove(self.slaves_path())
        self.assertEqual(sl.main([]), 0)
        self.assertEqual(self.slaves(), f"-{PORT}")
        self.assertEqual(len(self.alerts), 1)

    def test_unplugged_primary_ends_quiet(self):
        """Adapter pulled out (25.11 evening): one alert, then exit 0 on nic1."""
        self.fs.unplug()
        self.active("nic1")
        self.carrier("nic1")
        codes = [sl.main([]) for _ in range(6)]
        self.assertEqual(codes, [3, 3, 0, 0, 0, 0])
        self.assertEqual(len(self.alerts), 1)
        self.assertFalse(os.path.exists(self.slaves_path()))

    def test_tx71_burst_disables_at_once(self):
        self.carrier("nic1")
        self.enslave(PORT)
        self.journal = "\n".join(f"r8152 2-4:1.0 {PORT}: Tx status -71" for _ in range(sl.PROG_TX71))
        self.assertEqual(sl.main([]), 0)
        self.assertEqual(self.slaves(), f"-{PORT}")
        self.assertIn("Tx status -71", self.alerts[0][1])

    def test_few_tx71_other_port_ignored(self):
        self.carrier("nic1")
        self.enslave(PORT)
        self.journal = "\n".join(["r8152 x nic9: Tx status -71"] * 50 + [f"{PORT}: Tx status -71"] * 2)
        self.assertEqual(sl.main([]), 0)
        self.assertEqual(self.alerts, [])

    def test_link_failure_count_growth(self):
        self.carrier("nic1")
        self.enslave(PORT)
        self.lfc(10)
        self.assertEqual(sl.main([]), 0)
        self.lfc(11)
        self.assertEqual(sl.main([]), 0)
        self.assertEqual(self.alerts, [])
        self.lfc(11 + sl.PROG_LFC)
        self.assertEqual(sl.main([]), 0)
        self.assertIn("Link Failure Count", self.alerts[0][1])

    def test_no_backup_carrier_keeps_primary(self):
        self.enslave(PORT)
        self.journal = "\n".join([f"{PORT}: Tx status -71"] * 50)
        self.assertEqual(sl.main([]), 0)
        self.assertEqual(self.alerts, [])
        self.assertIn("żadna inna karta", self.text())

    def test_disabled_router_down_ladders_only_backup(self):
        self.carrier("nic1")
        with open(sl.STAN, "w") as f:
            json.dump({"usb_wylaczona": {"karta": PORT}}, f)
        sl.lacze_ok = lambda cele=None: False
        for _ in range(3):
            self.assertEqual(sl.main([]), 1)
        self.assertIn("link nic1", self.text())
        self.assertNotIn(f"link {PORT}", self.text())

    def test_sets_primary_reselect_failure(self):
        with open(self.bpath("primary_reselect"), "w") as f:
            f.write("always 0\n")
        sl.main([])
        self.assertEqual(self.fs.read("class", "net", "bond0", "bonding", "primary_reselect"), "failure")

    def test_proba_does_not_disable(self):
        self.carrier("nic1")
        self.enslave(PORT)
        self.journal = "\n".join([f"{PORT}: Tx status -71"] * 50)
        sl.main(["--proba"])
        self.assertIn("wyłączyłbym", self.text())
        self.assertFalse(os.path.exists(self.slaves_path()))
        self.assertEqual(self.alerts, [])

    def test_manual_return_ok(self):
        with open(sl.STAN, "w") as f:
            json.dump({"usb_wylaczona": {"karta": PORT}}, f)
        self.carrier("nic1")
        self.active("nic1")
        orig = sl.zapisz_sys
        sl.zapisz_sys = lambda plik, w: (orig(plik, w), self.active(w) if plik.endswith("active_slave") else None)
        self.addCleanup(setattr, sl, "zapisz_sys", orig)
        self.assertEqual(sl.main(["--usb-wroc"]), 0)
        self.assertIn(["ip", "link", "set", "dev", PORT, "master", "bond0"], self.cmds)
        with open(sl.STAN) as f:
            self.assertNotIn("usb_wylaczona", json.load(f))
        self.assertEqual(self.alerts, [])

    def test_manual_return_falls_back_on_tx71(self):
        self.carrier("nic1")
        self.active(PORT)
        self.enslave(PORT)
        self.journal = f"{PORT}: Tx status -71"
        self.assertEqual(sl.main(["--usb-wroc"]), 1)
        self.assertEqual(self.slaves(), f"-{PORT}")
        with open(sl.STAN) as f:
            self.assertIn("po powrocie", json.load(f)["usb_wylaczona"]["powod"])
        self.assertEqual(len(self.alerts), 1)

    def test_manual_return_needs_card(self):
        self.fs.unplug()
        self.assertEqual(sl.main(["--usb-wroc"]), 2)

    def test_timer_skips_while_manual_return_runs(self):
        lock = sl.zablokuj()
        self.addCleanup(lock.close)
        self.assertEqual(sl.main([]), 0)
        self.assertIn("pomijam przebieg", self.text())

    def test_router_down_repairs_all_cards(self):
        sl.lacze_ok = lambda cele=None: False
        for _ in range(3):
            self.assertEqual(sl.main([]), 1)
        self.assertIn("link nic1", self.text())
        self.assertIn(f"link {PORT}", self.text())

    def test_metrics_file_for_tile(self):
        self.carrier("nic1")
        self.enslave(PORT)
        self.lfc(7)
        os.makedirs(os.path.join(sl.SYS, "class", "net", PORT, "statistics"))
        with open(os.path.join(sl.SYS, "class", "net", PORT, "statistics", "tx_errors"), "w") as f:
            f.write("639198\n")
        self.assertEqual(sl.main([]), 0)
        with open(sl.METRYKI) as f:
            m = json.load(f)
        self.assertEqual(m["bond"], "bond0")
        self.assertEqual([k["karta"] for k in m["karty"]], [PORT, "nic1"])
        usb, nic1 = m["karty"]
        self.assertEqual((usb["rola"], usb["aktywna"], usb["tx_errors"], usb["link_failure_count"], usb["tx71_2min"]),
                         ("podstawowa", True, 639198, 7, 0))
        self.assertEqual((nic1["rola"], nic1["usb"], nic1["tx71_2min"]), ("zapasowa", False, None))

    def test_metrics_dir_missing_logs_once(self):
        sl.METRYKI = "/proc/nie-ma/lacze.json"
        sl.main([])
        sl.main([])
        self.assertEqual(self.text().count("metryki:"), 1)

    def test_bond_diagnostics(self):
        sl.MISTRZ = {PORT: "bond0"}
        sl.diagnostyka([PORT])
        self.assertIn(["cat", "/proc/net/bonding/bond0"], self.cmds)


if __name__ == "__main__":
    unittest.main()
