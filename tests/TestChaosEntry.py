"""Check that a Chaos run started on the home screen walks to the picked Regular Chaos map, this week's Event Chaos or Zero System, and that one
started anywhere else is left alone. Also that Chaos and Sortie go home when they stop themselves.

The screens are the lines read off the emulator at the places they sat, with the map list in the two positions a swipe moves it between.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "ok_tasks"))

import utils  # noqa: E402
import utils_chaos  # noqa: E402
import utils_sortie  # noqa: E402

from src.en import chaos_entry  # noqa: E402
from src.en import daily_screens  # noqa: E402
from src.en import end_home  # noqa: E402
from src.en import navigation  # noqa: E402
from src.en.daily_screens import JobFailed  # noqa: E402
from src.en.overrides import CHAOS_MAP  # noqa: E402
from src.en.overrides import CHAOS_MAPS  # noqa: E402
from src.en.overrides import CHAOS_TYPE  # noqa: E402
from src.en.overrides import EVENT_CHAOS  # noqa: E402
from src.en.overrides import REGULAR_CHAOS  # noqa: E402
from src.en.overrides import ZERO_SYSTEM  # noqa: E402
from tests.fakes import FakeBox  # noqa: E402
from tests.fakes import FakeGame  # noqa: E402
from tests.fakes import HOME  # noqa: E402

CHAOS_BUTTON = (0.891, 0.442)
MANIFESTATION = (0.245, 0.80)
ZERO_TILE = (0.711, 0.803)
# Where a swipe left and a swipe right end, which is how the fake game tells them apart.
SWIPED_LEFT = (0.2, 0.55)
SWIPED_RIGHT = (0.8, 0.55)
MAP_SCREEN = ([("Reward Info", 0.334, 0.90), ("Enter", 0.935, 0.90)], [])
# The map list as it opens, and as it sits after one swipe left. The rightmost name on the first view is cut off at the edge.
FIRST_VIEW = [("Twin Star's Shadow", 0.563, 0.306), ("Swamp of", 0.944, 0.306), ("The Blue Pot", 0.318, 0.676), ("City of Mist", 0.727, 0.676)]
RIGHT_VIEW = [("Twin Star's", 0.26, 0.306), ("Swamp of Judgment", 0.62, 0.306), ("City of Mist", 0.39, 0.676), ("The Foretold Ruin", 0.82, 0.676)]
SCREENS = {
    "home": (HOME[0] + [("Simulation", 0.875, 0.354), ("Chaos", *CHAOS_BUTTON)], [(CHAOS_BUTTON, "picker")]),
    "picker": ([("Chaos", 0.125, 0.046), ("Chaos Manifestation", *MANIFESTATION), ("Zero System", *ZERO_TILE)], [(MANIFESTATION, "maps"), (ZERO_TILE, "zero")]),
    "zero": ([("Zero System", 0.120, 0.046), ("Codex", 0.812, 0.469)], []),
    "maps": (FIRST_VIEW, [((0.318, 0.676), "The Blue Pot"), (SWIPED_LEFT, "maps right")]),
    "maps right": (RIGHT_VIEW, [((0.82, 0.676), "The Foretold Ruin"), (SWIPED_RIGHT, "maps")]),
    "The Blue Pot": MAP_SCREEN,
    "The Foretold Ruin": MAP_SCREEN,
    "battle": ([("End Turn", 0.9, 0.85), ("Deck", 0.1, 0.9)], []),
    # An equipment pick whose names carry "Command", and the home screen with a notice covering all but its caption.
    "equipment": ([("The Final Command", 0.85, 0.5), ("Tactical Command", 0.85, 0.27), ("Select", 0.9, 0.9)], []),
    "covered home": ([("Operational Command", 0.834, 0.268), ("Notice", 0.5, 0.2), ("Close", 0.5, 0.8)], []),
    # The home screen faded to its screensaver, which shows no text.
    "screensaver": ([], [(daily_screens.WAKE, "home")]),
}


STAR = (0.777, 0.05)
MOVE_TO = (0.863, 0.892)
HUB_CHAOS = (0.203, 0.527)
# A second "Chaos" on the hub with no Weekly Progress under it, read ahead of the real one.
HUB_DECOY = (0.6, 0.2)
STORY = (0.447, 0.369)
# The Event list's banners down the left column, and where the column ends after a swipe up.
BANNERS = [("Nightmare Dream Park", 0.11, 0.27), ("A Promise Upon the", 0.098, 0.394), ("Core Break", 0.074, 0.519),
           ("A Spring Day", 0.081, 0.645), ("Virtual Tactical", 0.099, 0.766)]
LOWER_BANNERS = [("Daily Supplies", 0.1, 0.3), ("Login Reward", 0.1, 0.45)]
SWIPED_UP = (0.12, 0.2)
# Where the column ends after a swipe down, back toward its top.
SCROLLED_DOWN = (0.12, 0.8)
# How far below their resting place the banners were read on PC while the list sprang back from a swipe past its top.
SPRING = 0.035
EVENT_CHAOS_SIDE = [("Weekly Progress", 0.901, 0.669), ("Supply Store", 0.905, 0.783), ("Move to Galactic Disaster", *MOVE_TO)]
OTHER_SIDE = [("Event Period", 0.7, 0.2), ("Go", 0.86, 0.89)]


def event_screens(holder):
    """Build the Event list with each banner open in turn, and the hub and map behind the one holding the Event Chaos.

    Args:
        holder: The index into `BANNERS` of the banner whose right side shows the Event Chaos, or None when none does.

    Returns:
        A screen table that starts at home.
    """
    # Since Season 6 the page is titled after the open banner, so the title is no way to tell the list.
    column = [("Galactic Disaster", 0.159, 0.047), ("Recommended Events", 0.089, 0.137), *BANNERS, ("Regular Events", 0.07, 0.845)]
    taps = [((x, y), f"event {index}") for index, (_, x, y) in enumerate(BANNERS)] + [(SWIPED_UP, "event lower")]
    screens = {f"event {index}": (column + (EVENT_CHAOS_SIDE if index == holder else OTHER_SIDE),
                                  taps + ([(MOVE_TO, "hub")] if index == holder else [])) for index in range(len(BANNERS))}
    lower = [("Next Season", 0.13, 0.047), ("Regular Events", 0.07, 0.15), *LOWER_BANNERS]
    screens["event lower"] = (lower + OTHER_SIDE, [((x, y), "event lower") for _, x, y in LOWER_BANNERS])
    screens["home"] = (SCREENS["home"][0], [(STAR, "event 0")])
    screens["hub"] = ([("Galactic Disaster", 0.159, 0.045), ("Chaos", *HUB_DECOY), ("Story", *STORY), ("Chaos", *HUB_CHAOS), ("Weekly Progress", 0.182, 0.567),
                       ("8000/8000", 0.189, 0.601), ("Supply Store", 0.126, 0.729), ("Nebula", 0.364, 0.793)],
                      [(HUB_CHAOS, "event map"), (STORY, "story"), (HUB_DECOY, "story")])
    screens["event map"] = ([("Chaos", 0.117, 0.046), ("Season Info", 0.3, 0.046), ("Re-observe", 0.773, 0.794), ("Enter", 0.937, 0.899),
                             ("Weekly Progress", 0.5, 0.886)], [])
    screens["story"] = ([("Story", 0.1, 0.05)], [])
    return screens


def game_on(screen, name=CHAOS_MAPS[0], screens=SCREENS, translated=None, kind=REGULAR_CHAOS):
    """Set up a Chaos run on a screen, with that screen's text already read by Chaos's own pass.

    Args:
        screen: The screen the run starts on.
        name: The Regular Chaos map picked in the settings.
        screens: The screen table, for a test that changes one.
        translated: What Chaos's own pass read, when it differs from the raw read of `screen`.
        kind: Which Chaos the settings pick.

    Returns:
        The fake game.
    """
    game = FakeGame(screens, screen, {CHAOS_TYPE: kind, CHAOS_MAP: name})
    game.all_texts = [FakeBox(text, x, y) for text, x, y in (translated or screens[screen][0])]
    return game


def run_handler(game):
    """Run the entry handler with the game standing in for the clock and the give-up hook recorded.

    Args:
        game: The fake game.

    Returns:
        What the handler returned, and the `give_up` stand-in.
    """
    with mock.patch.object(daily_screens, "time", game), mock.patch.object(chaos_entry, "give_up") as give_up:
        return chaos_entry.handle_chaos_entry(game), give_up


class TestRegularChaos(unittest.TestCase):

    def test_a_run_started_at_home_reaches_the_picked_map(self):
        for name, place in ((CHAOS_MAPS[0], (0.318, 0.676)), ("The Foretold Ruin", (0.82, 0.676))):
            with self.subTest(name=name):
                game = game_on("home", name)
                handled, give_up = run_handler(game)
                self.assertTrue(handled)
                give_up.assert_not_called()
                self.assertEqual(game.screen, name)
                x, y = game.taps[-1][1]
                self.assertAlmostEqual(x, place[0], delta=0.01)
                self.assertAlmostEqual(y, place[1], delta=0.01)

    def test_a_run_started_away_from_home_is_left_alone(self):
        for screen in ("The Foretold Ruin", "battle", "equipment", "covered home"):
            with self.subTest(screen=screen):
                game = game_on(screen)
                chaos_read = list(game.all_texts)
                handled, _ = run_handler(game)
                self.assertFalse(handled)
                self.assertEqual(game.taps, [])
                self.assertEqual(game.drags, [])
                self.assertEqual(game.all_texts, chaos_read)

    def test_a_run_started_on_the_screensaver_wakes_it(self):
        game = game_on("screensaver")
        handled, _ = run_handler(game)
        self.assertTrue(handled)
        self.assertEqual(game.taps, [("screensaver", daily_screens.WAKE)])
        self.assertEqual(game.screen, "home")

    def test_a_blank_frame_that_fills_in_is_left_alone(self):
        """A loading screen mid-run is blank for a moment, and a tap there could land on the map it gives way to."""
        game = game_on("The Foretold Ruin")
        game.all_texts = []
        handled, _ = run_handler(game)
        self.assertFalse(handled)
        self.assertEqual(game.taps, [])
        self.assertEqual(game.all_texts, [])

    def test_a_map_never_found_stops_the_mode(self):
        screens = {**SCREENS, "maps": (FIRST_VIEW, [])}
        game = game_on("home", "The Foretold Ruin", screens)
        handled, give_up = run_handler(game)
        self.assertTrue(handled)
        give_up.assert_called_once()
        self.assertIn("The Foretold Ruin", give_up.call_args[0][1])
        self.assertIn("Regular Chaos", give_up.call_args[0][1])

    def test_home_is_seen_through_the_translated_read(self):
        translated = [("Operational Command", 0.829, 0.268), ("方舟城市", 0.883, 0.521), ("Chaos", *CHAOS_BUTTON)]
        game = game_on("home", translated=translated)
        handled, _ = run_handler(game)
        self.assertTrue(handled)
        self.assertEqual(game.screen, CHAOS_MAPS[0])


    def test_a_home_caption_misread_for_a_moment_still_counts_as_home(self):
        """The menu animates in, and OCR drops the caption's first letter on some frames. Upstream stops the mode on that frame's Story button."""
        misread = [("故事", 0.885, 0.158), ("perational Command", 0.834, 0.268), ("Ark City", 0.883, 0.521), ("Chaos", *CHAOS_BUTTON)]
        game = game_on("home", translated=misread)
        read_screen = game.ocr
        reads = iter([[FakeBox(text, x, y) for text, x, y in misread]])
        game.ocr = lambda *args, **kwargs: next(reads, None) or read_screen(*args, **kwargs)
        handled, _ = run_handler(game)
        self.assertTrue(handled)
        self.assertEqual(game.screen, CHAOS_MAPS[0])


class TestPlace(unittest.TestCase):

    def test_the_walk_runs_ahead_of_the_home_screen_stop_in_the_real_list(self):
        """Navigation swaps out the anchor before this install runs, and upstream stops any mode that sees the home screen."""
        with (
            mock.patch.dict(sys.modules, utils_chaos=utils_chaos, utils_sortie=utils_sortie),
            mock.patch.dict(vars(utils_chaos)),
            mock.patch.object(utils_chaos, "PAGE_HANDLERS", list(utils_chaos.PAGE_HANDLERS)),
            mock.patch.object(utils_sortie, "PAGE_HANDLERS", list(utils_sortie.PAGE_HANDLERS)),
            mock.patch.object(navigation, "_patched", False),
            mock.patch.object(navigation, "register", lambda install: install()),
        ):
            navigation.apply()
            chaos_entry.install()
            names = [handler.__name__ for handler in utils_chaos.PAGE_HANDLERS]
        self.assertIn("handle_chaos_entry", names)
        self.assertEqual(names.index("handle_chaos_entry") + 1, names.index("handle_save_target_member"))
        self.assertLess(names.index("handle_chaos_entry"), names.index("handle_non_battle_page"))


class TestEventChaos(unittest.TestCase):

    def test_the_event_with_a_weekly_chaos_is_found_and_entered(self):
        game = game_on("home", screens=event_screens(1), kind=EVENT_CHAOS)
        handled, give_up = run_handler(game)
        self.assertTrue(handled)
        give_up.assert_not_called()
        self.assertEqual(game.screen, "event map")
        self.assertFalse(any(abs(x - STORY[0]) < 0.03 and abs(y - STORY[1]) < 0.03 for _, (x, y) in game.taps))

    def test_a_run_started_on_the_event_hub_goes_on_from_there(self):
        # Live, a run started on the hub sat there, as only the home screen was known.
        game = game_on("hub", screens=event_screens(1), kind=EVENT_CHAOS)
        self.assertTrue(run_handler(game)[0])
        self.assertEqual(game.screen, "event map")

    def test_the_notice_board_over_the_lobby_is_closed(self):
        # Live, its text was taken for event options and its banner led to the shop.
        screens = {**SCREENS, "board": ([("Notice", 0.15, 0.12), ("Update", 0.30, 0.12)], [(chaos_entry.BOARD_CLOSE, "home")])}
        game = game_on("board", screens=screens)
        self.assertTrue(run_handler(game)[0])
        self.assertEqual(game.screen, "home")

    def test_a_list_opened_on_a_lower_event_is_read_from_its_top(self):
        # The list opens on the last event looked at, which can leave the Event Chaos above it.
        screens = event_screens(1)
        screens["home"] = (screens["home"][0], [(STAR, "event lower")])
        screens["event lower"] = (screens["event lower"][0], screens["event lower"][1] + [(SCROLLED_DOWN, "event 0")])
        game = game_on("home", screens=screens, kind=EVENT_CHAOS)
        handled, give_up = run_handler(game)
        self.assertTrue(handled)
        give_up.assert_not_called()
        self.assertEqual(game.screen, "event map")

    def test_a_list_springing_back_from_a_swipe_is_read_once_it_stops(self):
        """A swipe past the top springs the list back after the read, and on PC a tap that far off lands between two banners."""
        game = game_on("home", screens=event_screens(1), kind=EVENT_CHAOS)
        swipe, springing = game.swipe_relative, []

        def drag(*args, **kwargs):
            swipe(*args, **kwargs)
            springing.append(True)

        def read(*args, **kwargs):
            shift = SPRING if springing and springing.pop() else 0
            return [FakeBox(text, x, y + shift) for text, x, y in game.screens[game.screen][0]]

        game.swipe_relative, game.ocr = drag, read
        handled, give_up = run_handler(game)
        self.assertTrue(handled)
        give_up.assert_not_called()
        self.assertEqual(game.screen, "event map")

    def test_no_event_chaos_stops_the_mode(self):
        game = game_on("home", screens=event_screens(None), kind=EVENT_CHAOS)
        handled, give_up = run_handler(game)
        self.assertTrue(handled)
        self.assertEqual(game.drags, [("event 0", SCROLLED_DOWN), ("event 4", SWIPED_UP), ("event lower", SWIPED_UP)])
        self.assertIn("event lower", [screen for screen, _ in game.taps])
        give_up.assert_called_once()
        self.assertIn("No Event Chaos is running right now", give_up.call_args[0][1])


class TestZeroSystem(unittest.TestCase):

    def test_a_run_started_at_home_reaches_the_zero_system_home(self):
        game = game_on("home", kind=ZERO_SYSTEM)
        handled, give_up = run_handler(game)
        self.assertTrue(handled)
        give_up.assert_not_called()
        self.assertEqual(game.screen, "zero")

    def test_a_zero_system_never_shown_stops_the_mode(self):
        screens = {**SCREENS, "picker": (SCREENS["picker"][0], [(MANIFESTATION, "maps")])}
        game = game_on("home", screens=screens, kind=ZERO_SYSTEM)
        handled, give_up = run_handler(game)
        self.assertTrue(handled)
        give_up.assert_called_once()
        self.assertIn("Could not reach Zero System:", give_up.call_args[0][1])


class TestEndHome(unittest.TestCase):

    def stop(self, name="ChaosMode", own_thread=True, current=True, home=None):
        """Disable a stand-in mode through the wrapper, and record the trip home and the real disable.

        Args:
            name: The mode's class name.
            own_thread: Whether `disable` is called on the executor's own thread.
            current: Whether the mode is the executor's current task.
            home: What the trip home raises, or None when it gets there.

        Returns:
            "home" and "disable" in the order they happened.
        """
        calls = []
        task = type(name, (), {"enabled": True})()
        task.executor = SimpleNamespace(is_executor_thread=lambda: own_thread, current_task=task if current else None)

        def go_home(_):
            calls.append("home")
            if home is not None:
                raise home

        with mock.patch.object(end_home, "go_home", go_home):
            end_home.homeward(lambda _: calls.append("disable"))(task)
        return calls

    def test_a_mode_that_stops_itself_ends_at_home(self):
        # Not getting home must still stop the mode.
        for name, home in (("ChaosMode", None), ("SortieMode", None), ("ChaosMode", JobFailed("x"))):
            with self.subTest(name=name, home=home):
                self.assertEqual(["home", "disable"], self.stop(name, home=home))

    def test_a_mode_stopped_from_outside_or_story_stays_put(self):
        # The Stop button and the MCP bridge stop from their own threads, and Chaos switches Sortie off as it starts.
        for case in ({"name": "StoryMode"}, {"own_thread": False}, {"current": False}):
            with self.subTest(**case):
                self.assertEqual(["disable"], self.stop(**case))

    def test_chaos_plays_out_its_result_screens_before_the_round_limit_stops_it(self):
        """Upstream plays out the result and Save Data screens before the round limit stops Chaos."""
        stop = end_home.stopping_at_rest(utils.handle_auto_stop)
        ending = {"result": [("探险结果", 0.625, 0.122), ("下一步", 0.89, 0.92)],
                  "weekly": [("Weekly Progress +4000", 0.65, 0.35), ("确认", 0.918, 0.918)],
                  "save data": [("存储数据收集完成", 0.505, 0.111), ("下一步", 0.89, 0.92)], "map": MAP_SCREEN[0]}
        # Sortie has no map to come back to, so its stop is left where upstream makes it.
        for mode, screen, stops in (("ChaosMode", "result", False), ("ChaosMode", "weekly", False), ("ChaosMode", "save data", False),
                                    ("ChaosMode", "map", True), ("SortieMode", "result", True)):
            with self.subTest(mode=mode, screen=screen):
                game = type(mode, (FakeGame,), {})({screen: (ending[screen], [])}, screen, {"几轮后停止(0为不停止)": 1})
                game.node_status, game.disable = {"total_rounds": 1}, mock.Mock()
                game.all_texts = [FakeBox(text, x, y) for text, x, y in ending[screen]]
                self.assertEqual(stops, stop(game))
                self.assertEqual(stops, game.disable.called)


if __name__ == "__main__":
    unittest.main()
