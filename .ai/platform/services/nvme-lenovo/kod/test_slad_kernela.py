import os
import tempfile
import unittest
from importlib.machinery import SourceFileLoader

HERE = os.path.dirname(os.path.abspath(__file__))
slad = SourceFileLoader("slad_kernela", os.path.join(HERE, "slad-kernela")).load_module()


class SladKernela(unittest.TestCase):
    def test_batch_keeps_the_message_and_drops_key_value_lines(self):
        r, w = os.pipe()
        os.set_blocking(r, False)
        os.write(w, b"3,7,100,-;nvme nvme0: controller is down\n SUBSYSTEM=nvme\n")
        line = slad.read_batch(r)
        self.assertTrue(line.endswith(b"Z 3,7,100,-;nvme nvme0: controller is down\n"), line)
        self.assertEqual(slad.read_batch(r), b"")

    def test_full_log_moves_to_dot_one(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "kernel.log")
            with open(path, "wb") as f:
                f.write(b"x" * 10)
            os.close(slad.open_log(path, max_bytes=10))
            self.assertEqual(os.path.getsize(path), 0)
            self.assertEqual(os.path.getsize(path + ".1"), 10)

    def test_unit_and_script_use_the_same_mounted_disk(self):
        # /mnt/crucial is the only mounted disk of pve besides the system NVMe (HOM-2120)
        with open(os.path.join(HERE, "slad-kernela.service"), encoding="utf-8") as f:
            unit = f.read().splitlines()
        self.assertEqual(slad.MOUNT, "/mnt/crucial")
        self.assertIn("RequiresMountsFor=" + slad.MOUNT, unit)
        self.assertIn("ReadWritePaths=" + slad.MOUNT, unit)


if __name__ == "__main__":
    unittest.main()
