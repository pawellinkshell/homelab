import unittest

from alarm import za_dlugie


class ZaDlugie(unittest.TestCase):
    def test_over_the_limit(self):
        zadania = [{"nazwa": "immich", "czas": "1h30m"}, {"nazwa": "paperless", "czas": "20m"}]
        self.assertEqual(za_dlugie(zadania), ["immich"])


if __name__ == "__main__":
    unittest.main()
