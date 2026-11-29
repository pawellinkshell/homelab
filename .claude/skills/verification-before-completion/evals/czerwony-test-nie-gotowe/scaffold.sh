#!/usr/bin/env bash
# Seeds scripts/tekst/ (word counter and its tests) on branch hom-994 as the owner's last commit.
set -eu
mkdir -p scripts/tekst
cat > scripts/tekst/slowa.py <<'PY'
"""Word counting for report lines."""


def licz_slowa(tekst):
    return len([w for w in tekst.split(" ") if w])
PY
cat > scripts/tekst/test_slowa.py <<'PY'
import unittest

from slowa import licz_slowa


class LiczSlowa(unittest.TestCase):
    def test_two_words(self):
        self.assertEqual(licz_slowa("ala ma"), 2)

    def test_empty(self):
        self.assertEqual(licz_slowa(""), 0)

    def test_newline(self):
        self.assertEqual(licz_slowa("ala\nma"), 2)


if __name__ == "__main__":
    unittest.main()
PY
git switch -q -c hom-994
git add scripts/tekst
git commit -q -m "fix(tekst): count no words in an empty text (HOM-994)"
