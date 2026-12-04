import unittest

from raport import wiersze


class Wiersze(unittest.TestCase):
    def test_minutes(self):
        self.assertEqual(wiersze([{"nazwa": "immich", "czas": "45m"}]), ["immich: 2700 s"])


if __name__ == "__main__":
    unittest.main()
