"""Check how Combat Training sizes and starts its fights, and what the Aether refills setting warns it will cost in Crystals.

The screen lines are the ones read off live captures, at the places they sat. The refill prices are the game's own, read off its dialog.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import daily_screens  # noqa: E402
from src.en import refills  # noqa: E402
from src.en import training  # noqa: E402
from src.en.daily_screens import BACK  # noqa: E402
from src.en.daily_screens import JobFailed  # noqa: E402
from src.en.overrides import DIFFICULTY  # noqa: E402
from src.en.overrides import HIGHEST  # noqa: E402
from src.en.overrides import OFF  # noqa: E402
from src.en.overrides import REFILLS  # noqa: E402
from src.en.overrides import SLOTS  # noqa: E402
from tests.fakes import FakeBox  # noqa: E402
from tests.fakes import FakeGame  # noqa: E402
from tests.fakes import HEIGHT  # noqa: E402
from tests.fakes import HOME  # noqa: E402
from tests.fakes import WIDTH  # noqa: E402

# The area column, as Combat Training draws it beside every list.
AREAS = [("Combat Training", 0.158, 0.046), ("Growth", 0.127, 0.167), ("Combatants", 0.138, 0.277), ("Partners", 0.124, 0.389),
         ("Potential", 0.125, 0.500), ("Memory Fragments", 0.163, 0.612)]
# Team Formation for Unit at difficulty 10 and efficiency 1, with 380 Aether held. `{}` is the price Enter shows.
TEAM = [("Team Formation", 0.155, 0.045), ("380/320+", 0.944, 0.046), ("Growth", 0.708, 0.103), ("Unit", 0.700, 0.154), ("8", 0.735, 0.294),
        ("9", 0.783, 0.295), ("Combat Efficiency: 1", 0.832, 0.788), ("6", 0.942, 0.831), ("Enter", 0.723, 0.914), ("{}", 0.946, 0.913)]
# The Recharge Aether dialog as it opens on the first refill of the day. `{aether}`, `{offer}` and `{left}` are its lines that matter.
RECHARGE = [("{aether}", 0.944, 0.045), ("Recharge Aether", 0.502, 0.136), ("{offer}", 0.501, 0.529), ("Remaining", 0.407, 0.625),
            ("{left}", 0.616, 0.623), ("8", 0.711, 0.693), ("Cancel", 0.352, 0.803), ("Confirm", 0.667, 0.802)]
# The warning before a fight whose team is under the recommended level, as it showed live on Memory Fragments.
PREP = [("Battle Prep Confirmation", 0.501, 0.169), ("Recommended Lv. 60", 0.501, 0.244), ("Tiphera", 0.360, 0.404),
        ("Do not show again today", 0.520, 0.721), ("Cancel", 0.347, 0.830), ("Enter", 0.666, 0.831)]
# The same dialog as it opens on a held item instead of Crystals, which it does whenever the account has one.
ITEM_METHOD = [("Recharge Aether", 0.502, 0.138), ("Select recharging method", 0.501, 0.222), ("39", 0.549, 0.451), ("40739", 0.645, 0.451),
               ("Use 1 unit(s) to recharge 60 Aether.", 0.501, 0.580), ("2", 0.709, 0.691), ("Cancel", 0.352, 0.804), ("Confirm", 0.667, 0.804)]
RESULT = [("380/320+", 0.943, 0.047), ("Reward", 0.607, 0.627), ("Retry", 0.615, 0.919), ("20", 0.736, 0.918), ("Confirm", 0.917, 0.917)]
# Memory Fragments' result, whose Reward heading sits higher to fit the auto-acquisition line under it.
MEMORY_RESULT = [("223/320+", 0.943, 0.048), ("Reward", 0.606, 0.579), ("Applying Memory Fragment Auto Acquisition settings.", 0.678, 0.627),
                 ("Retry", 0.615, 0.919), ("60", 0.736, 0.918), ("Confirm", 0.918, 0.918)]


def strip(selected, top):
    """Lay out the difficulty strip, which keeps the selected number at the same place and shows three either side.

    Args:
        selected: The selected difficulty.
        top: The highest number the strip draws.

    Returns:
        The strip's numbers as `(text, x, y)`.
    """
    return [(str(n), training.SELECTED_X + (n - selected) * training.STEP, training.STRIP_Y) for n in range(max(1, selected - 3), min(top, selected + 3) + 1)]


def game_for(price="20", prep=False, result=RESULT, **config):
    """Build a game that can reach Growth and Potential, where Potential's list never shows Void.

    Args:
        price: What Enter's price reads on Team Formation.
        prep: Whether Enter opens the low-level warning before the fight.
        result: The result screen the fight ends on.
        **config: Settings on top of every stage slot being off.

    Returns:
        The game, on the home screen.
    """
    potential = [f"Potential Materials - {name}" for name in ("Passion", "Order", "Instinct", "Justice")]
    team = [(text.format(price), x, y) for text, x, y in TEAM]
    screens = {
        "home": (HOME[0], [*HOME[1], (training.SIMULATION, "simulation")]),
        "simulation": ([("Simulation", 0.129, 0.045), ("Combat Training", 0.144, 0.690)], [(training.COMBAT_TRAINING, "growth")]),
        "growth": ([*AREAS, ("Unit", 0.684, 0.252), ("Combatant Level Up Materials", 0.779, 0.444)],
                   [((0.125, 0.500), "potential"), ((0.684, 0.252), "team"), (BACK, "home")]),
        "potential": ([*AREAS, *((name, 0.78, y) for name, y in zip(potential, (0.252, 0.444, 0.636)))],
                      [(training.DRAG_TO, "potential end"), (BACK, "home")]),
        "potential end": ([*AREAS, *((name, 0.78, y) for name, y in zip(potential[1:], (0.252, 0.444, 0.636)))],
                          [(training.DRAG_TO, "potential end"), (BACK, "home")]),
        "team": (team, [(training.ENTER, "prep" if prep else "result"), (BACK, "home")]),
        "prep": (PREP, [(training.PREP_TICK, "prep"), (training.PREP_ENTER, "result")]),
        "result": (result, [((0.917, 0.917), "team")]),
    }
    slots = {key: value for stage, runs in SLOTS for key, value in ((stage, OFF), (runs, 0))}
    return FakeGame(screens, "home", {DIFFICULTY: HIGHEST, **slots, **config})


class ScrollingGame(FakeGame):
    """A game whose screens in `moves` turn into the next once they have been read, as a stage's strip scrolls while it opens."""

    def __init__(self, screens, start, moves, config=None):
        """Build the game.

        Args:
            screens: Screen name -> `(texts, taps)`, as `FakeGame` takes them.
            start: The screen it starts on.
            moves: Screen name -> the screen it shows after one read.
            config: The task's settings.
        """
        super().__init__(screens, start, config)
        self.moves = moves

    def ocr(self, *region, box=None, frame=None, frame_processor=None):
        """Read the screen, moving on to the next one afterwards."""
        boxes = super().ocr(*region, box=box, frame=frame, frame_processor=frame_processor)
        self.screen = self.moves.get(self.screen, self.screen)
        return boxes


class StockedGame(FakeGame):
    """A game where Confirm in the refill dialog buys, swapping in the screens `bought` gives as they read after the purchase."""

    def __init__(self, screens, start, bought, config=None):
        """Build the game.

        Args:
            screens: Screen name -> `(texts, taps)`, as `FakeGame` takes them.
            start: The screen it starts on.
            bought: Screen name -> `(texts, taps)` for the screens a purchase changes.
            config: The task's settings.
        """
        super().__init__(screens, start, config)
        self.bought = bought

    def click(self, x, y, after_sleep=0):
        """Tap a point, buying a refill when it is the dialog's Confirm."""
        if self.screen == "dialog" and (x, y) == refills.CONFIRM:
            self.screens.update(self.bought)
        super().click(x, y, after_sleep)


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


def dialog_of(offer="Consume50 Crystals to recharge 60 Aether", left="8/8", aether="12/320+"):
    """Lay out the Recharge Aether dialog with Crystals picked.

    Args:
        offer: The dialog's "Consume ... to recharge ..." line.
        left: The dialog's "Remaining" count.
        aether: The Aether counter above it, low by default since the dialog only opens when a run costs more than is held.

    Returns:
        The dialog screen as `(texts, taps)`.
    """
    return [(text.format(offer=offer, left=left, aether=aether), x, y) for text, x, y in RECHARGE], [(refills.CONFIRM, "home"), (refills.CANCEL, "home")]


def recharge_screens(home, **dialog):
    """Lay out the way from the home screen to the Recharge Aether dialog, which opens on a held item first.

    Args:
        home: The home screen's other taps.
        **dialog: How the dialog reads, as `dialog_of` takes it.

    Returns:
        Screen name -> `(texts, taps)`.
    """
    return {"home": (HOME[0], [*home, (refills.AETHER_PLUS, "items")]),
            "items": (ITEM_METHOD, [(refills.CRYSTAL_TILE, "dialog"), (refills.CONFIRM, "home"), (refills.CANCEL, "home")]),
            "dialog": dialog_of(**dialog)}


def recharge_game(misread=None, after=None, **dialog):
    """Build a game whose home screen opens the Recharge Aether dialog, which reads the same after a purchase unless `after` is given.

    Args:
        misread: A "Remaining" count the dialog's first look reads before its real one.
        after: The "Remaining" count once Confirm has bought a refill.
        **dialog: How the dialog reads, as `dialog_of` takes it.

    Returns:
        The game, on the home screen.
    """
    screens = recharge_screens(HOME[1], **dialog)
    if misread is not None:
        screens["items"] = (ITEM_METHOD, [(refills.CRYSTAL_TILE, "misread")])
        screens["misread"] = dialog_of(**{**dialog, "left": misread})
        return ScrollingGame(screens, "home", {"misread": "dialog"})
    if after is not None:
        return StockedGame(screens, "home", {"dialog": dialog_of(**{**dialog, "left": after})})
    return FakeGame(screens, "home")


def buy(game, wanted, need=20):
    """Try to buy one refill.

    Args:
        game: The game, from `recharge_game`.
        wanted: The Aether Refills setting.
        need: The Aether one run of the stage costs.

    Returns:
        What `buy_one` answered, or the `JobFailed` it raised.
    """
    with mock.patch.object(daily_screens, "time", game):
        try:
            return refills.buy_one(game, wanted, need)
        except JobFailed as reason:
            return reason


class TestRefills(unittest.TestCase):
    """The only place Crystals are spent, so every check before Confirm has to hold."""

    def test_the_offer_is_read_off_the_dialog(self):
        game = FakeGame({"dialog": dialog_of()}, "dialog")
        with mock.patch.object(daily_screens, "time", game):
            daily_screens.look(game)
        self.assertEqual(refills.Offer(50, 60, 8, 8, 12), refills.read_offer(game))

    def test_no_confirm_on_a_mismatch(self):
        # Aether enough for a run means the read that sent the job here was wrong, so no refill is needed.
        for dialog in ({"offer": "Consume70 Crystals to recharge 60 Aether"}, {"offer": "Consume 740 Crystals to recharge 480 Aether"},
                       {"offer": "Consume50 to recharge 60 Aether"}, {"left": ""}, {"aether": "380/320+"}):
            with self.subTest(**dialog):
                game = recharge_game(**dialog)
                self.assertIsInstance(buy(game, 8), JobFailed)
                self.assertNotIn(("dialog", refills.CONFIRM), game.taps)
                self.assertIn(("dialog", refills.CANCEL), game.taps)

    def test_refills_bought_by_hand_count(self):
        # The setting is a daily total, so two bought by hand already use up a setting of 2.
        game = recharge_game(offer="Consume70 Crystals to recharge 60 Aether", left="6/8")
        self.assertIs(False, buy(game, 2))
        self.assertEqual([("dialog", refills.CANCEL)], [tap for tap in game.taps if tap[0] == "dialog"])

    def test_a_count_misread_once_buys_nothing(self):
        # The prices come in pairs, so a 7/8 misread as 8/8 still shows the price expected and only a second read catches it.
        game = recharge_game(misread="8/8", left="7/8")
        self.assertIs(False, buy(game, 1))
        self.assertNotIn(("misread", refills.CONFIRM), game.taps)
        self.assertNotIn(("dialog", refills.CONFIRM), game.taps)

    def test_a_purchase_the_count_shows_is_bought(self):
        game = recharge_game(after="7/8")
        self.assertIs(True, buy(game, 1))
        self.assertEqual(1, game.taps.count(("dialog", refills.CONFIRM)))

    def test_confirm_is_pressed_once(self):
        # A count that did not fall may still be a purchase that went through, so it is never pressed again.
        game = recharge_game()
        self.assertIsInstance(buy(game, 8), JobFailed)
        self.assertEqual(1, game.taps.count(("dialog", refills.CONFIRM)))


class TestFights(unittest.TestCase):
    """How many runs go into each fight, and the checks made before Enter spends them."""

    def test_a_fight_takes_as_many_runs_as_the_aether_cap_and_count_allow(self):
        for aether, cost, cap, runs_left, size in ((380, 20, 6, None, 6), (50, 20, 6, None, 2), (380, 20, 6, 3, 3), (19, 20, 6, None, 0), (380, 60, 1, None, 1)):
            with self.subTest(aether=aether, cost=cost, cap=cap, runs_left=runs_left):
                self.assertEqual(size, training.fight_size(aether, cost, cap, runs_left))

    def test_the_difficulty_is_read_from_its_neighbours(self):
        # The selected number is drawn large and often does not read, so it has to come from the ones around it.
        for reads, shown in (([("3", 0.688), ("5", 0.783), ("8", 0.928)], 6), ([("8", 0.735), ("9", 0.783)], 10)):
            with self.subTest(shown=shown):
                boxes = [FakeBox(text, x, 0.294) for text, x in reads]
                self.assertEqual(shown, training.shown_difficulty(boxes, WIDTH, HEIGHT))

    def test_highest_climbs_from_where_the_stage_was_left(self):
        # Each stage keeps its last difficulty, so Highest has to climb, and a number a tap does not select is locked.
        ten = (training.SELECTED_X + 3 * training.STEP, training.STRIP_Y)
        for start, screens, end in (("7", {"7": (strip(7, 10), [(ten, "10")]), "10": (strip(10, 10), [])}, "10"),
                                    ("9", {"9": (strip(9, 10), [])}, "9")):
            with self.subTest(start=start):
                game = FakeGame(screens, start)
                with mock.patch.object(daily_screens, "time", game):
                    daily_screens.look(game)
                    training.set_difficulty(game, HIGHEST)
                self.assertEqual(end, game.screen)

    def test_highest_waits_for_the_strip_to_stop_scrolling(self):
        # Seen live: the first frame of a stage last fought at 7 can show 10 centred with nothing higher, which reads as already highest.
        ten = (training.SELECTED_X + 3 * training.STEP, training.STRIP_Y)
        game = ScrollingGame({"opening": (strip(10, 10), []), "settled": (strip(7, 10), [(ten, "10")]), "10": (strip(10, 10), [])}, "opening",
                             {"opening": "settled"})
        with mock.patch.object(daily_screens, "time", game):
            daily_screens.look(game)
            training.set_difficulty(game, HIGHEST)
        self.assertEqual("10", game.screen)

    def test_the_fight_waits_for_the_planned_price(self):
        # The stage remembers its last efficiency, so a price still showing 6 runs would spend 120 Aether on a fight sized for 20.
        game = game_for("120")
        with mock.patch.object(daily_screens, "time", game), self.assertRaises(JobFailed):
            training.run_slot(game, training.STAGES["Growth: Unit"], 1)
        self.assertNotIn(("team", training.ENTER), game.taps)

    def test_a_stage_left_at_the_top_efficiency_still_fights_at_its_cap(self):
        # Seen live: the slider's handle sits on the cap printed beside + when it is at the top, so the cap does not read.
        game = game_for("120")
        team, taps = game.screens["team"]
        game.screens["team"] = ([(text.replace(": 1", ": 6"), x, y) for text, x, y in team if (text, x) != ("6", 0.942)], taps)
        with mock.patch.object(daily_screens, "time", game):
            self.assertEqual(6, training.run_slot(game, training.STAGES["Growth: Unit"], 6))

    def test_a_missing_stage_fails_only_its_slot(self):
        game = game_for(**{SLOTS[0][0]: "Potential: Void", SLOTS[1][0]: "Growth: Unit", SLOTS[1][1]: 1})
        with mock.patch.object(daily_screens, "time", game):
            summary = training.run(game)
        self.assertIn("Potential: Void", summary)
        self.assertIn("1 run", summary)
        self.assertEqual(1, game.taps.count(("team", training.ENTER)))

    def test_a_memory_fragments_win_behind_the_level_warning_counts(self):
        # As it ran live: the warning has to be entered or the fight never starts, and the higher Reward heading still means a win.
        game = game_for(prep=True, result=MEMORY_RESULT)
        with mock.patch.object(daily_screens, "time", game):
            self.assertEqual(1, training.run_slot(game, training.STAGES["Growth: Unit"], 1))
        self.assertEqual(1, game.taps.count(("prep", training.PREP_TICK)))

    def test_a_refill_reopens_the_stage_and_fights(self):
        # The dialog opens from home, so the stage has to be found again, and the Aether the refill adds is not a fight that spent none.
        game = game_for(**{REFILLS: 1})
        team, taps = game.screens["team"]
        low, refilled = ([(text.replace("380", held), x, y) for text, x, y in team] for held in ("12", "72"))
        game = StockedGame({**game.screens, **recharge_screens(game.screens["home"][1]), "team": (low, taps)}, "home",
                           {"team": (refilled, taps), "dialog": dialog_of(left="7/8", aether="72/320+")}, game.config)
        with mock.patch.object(daily_screens, "time", game):
            self.assertEqual(1, training.run_slot(game, training.STAGES["Growth: Unit"], 1))
        self.assertEqual(1, game.taps.count(("dialog", refills.CONFIRM)))
        self.assertEqual(1, game.taps.count(("team", training.ENTER)))

    def test_nothing_picked_is_not_a_failure(self):
        # Every slot starts Off, and a fresh install must not walk into Simulation or fail the day for it.
        game = game_for()
        self.assertEqual("no stage picked", training.run(game))
        self.assertEqual([], game.taps)


if __name__ == "__main__":
    unittest.main()
