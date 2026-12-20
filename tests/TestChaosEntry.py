"""Check that a Chaos run started on the home screen walks to the picked Regular Chaos map, and that one started anywhere else is left alone.

The screens are the lines read off the emulator at the places they sat, with the map list in the two positions a swipe moves it between.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import chaos_entry  # noqa: E402
from src.en import daily_screens  # noqa: E402
from src.en.overrides import CHAOS_MAP  # noqa: E402
from src.en.overrides import CHAOS_MAPS  # noqa: E402
from src.en.overrides import CHAOS_TYPE  # noqa: E402
from src.en.overrides import REGULAR_CHAOS  # noqa: E402
from tests.fakes import FakeBox  # noqa: E402
from tests.fakes import FakeGame  # noqa: E402
from tests.fakes import HOME  # noqa: E402

CHAOS_BUTTON = (0.891, 0.442)
MANIFESTATION = (0.245, 0.80)
# Where a swipe left and a swipe right end, which is how the fake game tells them apart.
SWIPED_LEFT = (0.2, 0.55)
SWIPED_RIGHT = (0.8, 0.55)
MAP_SCREEN = ([("Reward Info", 0.334, 0.90), ("Enter", 0.935, 0.90)], [])
# The map list as it opens, and as it sits after one swipe left. The rightmost name on the first view is cut off at the edge.
FIRST_VIEW = [("Twin Star's Shadow", 0.563, 0.306), ("Swamp of", 0.944, 0.306), ("The Blue Pot", 0.318, 0.676), ("City of Mist", 0.727, 0.676)]
RIGHT_VIEW = [("Twin Star's", 0.26, 0.306), ("Swamp of Judgment", 0.62, 0.306), ("City of Mist", 0.39, 0.676), ("The Foretold Ruin", 0.82, 0.676)]
SCREENS = {
    "home": (HOME[0] + [("Simulation", 0.875, 0.354), ("Chaos", *CHAOS_BUTTON)], [(CHAOS_BUTTON, "picker")]),
    "picker": ([("Chaos", 0.125, 0.046), ("Chaos Manifestation", *MANIFESTATION), ("Zero System", 0.711, 0.803)], [(MANIFESTATION, "maps")]),
    "maps": (FIRST_VIEW, [((0.318, 0.676), "The Blue Pot"), (SWIPED_LEFT, "maps right")]),
    "maps right": (RIGHT_VIEW, [((0.82, 0.676), "The Foretold Ruin"), (SWIPED_RIGHT, "maps")]),
    "The Blue Pot": MAP_SCREEN,
    "The Foretold Ruin": MAP_SCREEN,
    "battle": ([("End Turn", 0.9, 0.85), ("Deck", 0.1, 0.9)], []),
}


def game_on(screen, name=CHAOS_MAPS[0], screens=SCREENS, translated=None):
    """Set up a Chaos run on a screen, with that screen's text already read by Chaos's own pass.

    Args:
        screen: The screen the run starts on.
        name: The Regular Chaos map picked in the settings.
        screens: The screen table, for a test that changes one.
        translated: What Chaos's own pass read, when it differs from the raw read of `screen`.

    Returns:
        The fake game.
    """
    game = FakeGame(screens, screen, {CHAOS_TYPE: REGULAR_CHAOS, CHAOS_MAP: name})
    game.all_texts = [FakeBox(text, x, y) for text, x, y in (translated or screens[screen][0])]
    return game


class TestRegularChaos(unittest.TestCase):

    def run_handler(self, game):
        """Run the entry handler with the game standing in for the clock and the give-up hook recorded.

        Args:
            game: The fake game.

        Returns:
            What the handler returned, and the `give_up` stand-in.
        """
        with mock.patch.object(daily_screens, "time", game), mock.patch.object(chaos_entry, "give_up") as give_up:
            return chaos_entry.handle_chaos_entry(game), give_up

    def test_a_run_started_at_home_reaches_the_picked_map(self):
        for name, place in ((CHAOS_MAPS[0], (0.318, 0.676)), ("The Foretold Ruin", (0.82, 0.676))):
            with self.subTest(name=name):
                game = game_on("home", name)
                handled, give_up = self.run_handler(game)
                self.assertTrue(handled)
                give_up.assert_not_called()
                self.assertEqual(game.screen, name)
                x, y = game.taps[-1][1]
                self.assertAlmostEqual(x, place[0], delta=0.01)
                self.assertAlmostEqual(y, place[1], delta=0.01)

    def test_a_run_started_away_from_home_is_left_alone(self):
        for screen in ("The Foretold Ruin", "battle"):
            with self.subTest(screen=screen):
                game = game_on(screen)
                handled, _ = self.run_handler(game)
                self.assertFalse(handled)
                self.assertEqual(game.taps, [])
                self.assertEqual(game.drags, [])

    def test_a_map_never_found_stops_the_mode(self):
        screens = {**SCREENS, "maps": (FIRST_VIEW, [])}
        game = game_on("home", "The Foretold Ruin", screens)
        handled, give_up = self.run_handler(game)
        self.assertTrue(handled)
        give_up.assert_called_once()
        self.assertIn("The Foretold Ruin", give_up.call_args[0][1])
        self.assertIn("Regular Chaos", give_up.call_args[0][1])

    def test_home_is_seen_through_the_translated_read(self):
        translated = [("Operational Command", 0.829, 0.268), ("方舟城市", 0.883, 0.521), ("Chaos", *CHAOS_BUTTON)]
        game = game_on("home", translated=translated)
        handled, _ = self.run_handler(game)
        self.assertTrue(handled)
        self.assertEqual(game.screen, CHAOS_MAPS[0])


if __name__ == "__main__":
    unittest.main()
