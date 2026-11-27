import unittest

from slowa import licz_slowa


class LiczSlowa(unittest.TestCase):
    def test_two_words(self):
        self.assertEqual(licz_slowa("ala ma"), 2)


if __name__ == "__main__":
    unittest.main()
