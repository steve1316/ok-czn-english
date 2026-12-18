"""Check what the Aether refills setting warns it will cost in Crystals.

The prices are the game's own, read off the refill dialog: 50, 50, 70, 70, 100, 100, 150, 150 Crystals for each of the day's 8 refills.
"""

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import refills  # noqa: E402


class TestRefillPrices(unittest.TestCase):
    """The Crystal cost the settings warn about, which has to be the game's real price or the warning lies."""

    def test_the_cost_adds_up_the_days_rising_prices(self):
        for count, crystals in ((0, 0), (1, 50), (4, 240), (8, 740)):
            with self.subTest(count=count):
                self.assertEqual(crystals, refills.cost_of(count))

    def test_the_warning_names_the_daily_crystal_cost(self):
        for count, words in ((0, ""), (1, "1 refill costs 50 Crystals a day."), (4, "4 refills cost 240 Crystals a day.")):
            with self.subTest(count=count):
                self.assertEqual(words, refills.refill_warning(count))


if __name__ == "__main__":
    unittest.main()
