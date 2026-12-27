"""Check the Season 6 kitchen: what is learned and cooked, and which dishes the team keeps.

The Craft Dish page is played against a stand-in that holds its own stock, Research Data and bookmarks, since each step depends on what the
last one left. Only the reads are faked, so the order the page is worked through is the real one.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from src.en import add_dish, craft_dish, recipes  # noqa: E402
from src.en.handlers import standing_in  # noqa: E402
from src.en.recipes import BASICS, HUNTS, MYTHIC, RECIPES, SEEDED, SPIRITBEAST, SWARM, Kitchen, closest, closest_rolling, kitchen_of  # noqa: E402

BAR, BRUNCH, SANDWICH, TARTARE = "Invader Energy Bar", "Dark Star Brunch", "Seed of Seeding Sandwich", "Salamander Tartare"
# How many recipes the list shows at once, and how many it moves by.
SHOWN, STEP = 4, 2
CHEAP = {name for name, recipe in RECIPES.items() if recipe.cost < craft_dish.TOP_COST}


class KitchenPage:
    """A Craft Dish page that keeps count of what is spent, and hands each dish to the first combatant with room."""

    width = height = 1

    def __init__(self, learned, stock=(), data=0, dew=0):
        """Open the page with the two bookmarks every run starts on.

        Args:
            learned: The recipes already learned.
            stock: Ingredient -> how many are carried.
            data: The Research Data held.
            dew: How many Dews of Life are carried.
        """
        self.learned, self.stock, self.data, self.dew = set(learned), dict(stock), data, dew
        self.marks, self.top, self.dew_in, self.left, self.did, self.all_texts = [BRUNCH, SANDWICH], 0, False, False, [], []
        self.selected = self.listed()[0]

    def listed(self):
        """List the recipes in the page's order: bookmarked, learned, then the rest. The costly ones show once every other is learned."""
        shown = [name for name in RECIPES if name in CHEAP or CHEAP <= self.learned]
        return sorted(shown, key=lambda name: (name not in self.marks, name not in self.learned))

    def can_cook(self):
        """Say whether the selected recipe's ingredients are all carried."""
        return all(self.stock.get(name, 0) > 0 for name in RECIPES[self.selected].ingredients)

    def button(self):
        """Name what the page's one button does for the selected recipe."""
        return craft_dish.CRAFT if self.selected in self.learned else craft_dish.ACQUIRE if self.data >= RECIPES[self.selected].cost else craft_dish.TEMPORARY

    def sleep(self, seconds):
        """Wait for nothing."""

    def swipe_relative(self, from_x, from_y, to_x, to_y, duration, settle_time):
        """Move the list down for a swipe up, and up for a swipe down."""
        self.top = max(0, min(len(self.listed()) - SHOWN, self.top + (STEP if to_y < from_y else -STEP)))

    def click_box(self, target):
        """Press the bookmark button, or select a recipe."""
        if target != craft_dish.BOOKMARK:
            self.selected = target
            return
        self.did.append(("bookmark", self.selected))
        self.marks.remove(self.selected) if self.selected in self.marks else self.marks.append(self.selected)

    def click_relative(self, x, y):
        """Leave, put a Dew of Life in, or press the button."""
        if (x, y) == craft_dish.BACK:
            self.left = True
        elif (x, y) == craft_dish.DEW:
            self.dew_in = True
        elif (x, y) == craft_dish.BUTTON:
            self.did.append((self.button(), self.selected))
            if self.selected not in self.learned:
                self.data -= RECIPES[self.selected].cost
                self.learned.add(self.selected)
                return
            for name in RECIPES[self.selected].ingredients:
                self.stock[name] -= 1
            self.hand_out(MYTHIC if self.dew_in else 0)
            self.dew, self.dew_in, self.top, self.selected = self.dew - self.dew_in, False, 0, self.listed()[0]

    def hand_out(self, grade):
        """Give the cooked dish to the first combatant who can take it."""
        kitchen = kitchen_of(self)
        row = next((row for row in range(recipes.COMBATANTS) if len(kitchen.held.get(row, {})) < recipes.EACH and self.selected not in kitchen.held.get(row, {})), None)
        if row is not None:
            kitchen.held.setdefault(row, {})[self.selected] = grade
            kitchen.dishes += 1


def read_text(page, needle, region):
    """Stand in for `text_in_region` on the page's title, its button and its bookmark button."""
    if region == craft_dish.BUTTON_REGION:
        return needle if needle == page.button() else None
    if region == craft_dish.BOOKMARK_REGION:
        label = "Remove Bookmark" if page.selected in page.marks else "Bookmark Limit" if len(page.marks) > 1 else "Add Bookmark"
        return type("Button", (str,), {"name": label})(craft_dish.BOOKMARK)
    return needle


class TestCraftDish(unittest.TestCase):

    def cook(self, page):
        """Work the page until the bot leaves it.

        Args:
            page: The `KitchenPage`.

        Returns:
            What was pressed, in order, as `(button, recipe)` pairs.
        """
        with standing_in(craft_dish, text_in_region=read_text, loaded=lambda name: None, recipe_in=lambda task, region: task.selected,
                         rows_of=lambda task: [craft_dish.Row(name, name, name in task.learned) for name in task.listed()[task.top:task.top + SHOWN]],
                         number_in=lambda task, region: task.data if region == craft_dish.DATA_REGION else 0, frame_of=lambda task: task,
                         is_cream=lambda task, x, y: task.button() == craft_dish.ACQUIRE or task.can_cook(), is_short=lambda task, region: not task.can_cook(),
                         button_colour=lambda task, x, y: (0, craft_dish.DEW_BRIGHT if task.dew and not task.dew_in else 0, 0)):
            for _ in range(200):
                craft_dish.handle_craft_dish(page)
                if page.left:
                    return page.did
        self.fail(f"the page was never left, after {page.did}")

    def test_the_swarm_recipe_is_learned_and_bookmarked_and_the_list_above_it_still_cooked(self):
        # Live, the list was only gone through downward after a purchase, which missed Brunch's bookmark and a dish that could be cooked above.
        page = KitchenPage(CHEAP, {"Meat": 1, "Egg": 1, "Salamander Breast": 1}, data=100)
        self.assertEqual([(craft_dish.ACQUIRE, BAR), ("bookmark", BRUNCH), ("bookmark", BAR), (craft_dish.CRAFT, TARTARE)], self.cook(page))
        self.assertEqual({SANDWICH, BAR}, set(page.marks))

    def test_a_full_pantry_gives_six_dishes_of_all_three_types(self):
        page = KitchenPage(CHEAP | {BAR}, dict.fromkeys({name for recipe in RECIPES.values() for name in recipe.ingredients}, 9))
        self.cook(page)
        kitchen = kitchen_of(page)
        self.assertEqual(recipes.DISH_SLOTS, kitchen.dishes)
        self.assertEqual({SEEDED, SPIRITBEAST, SWARM}, {RECIPES[name].kind for row in kitchen.held.values() for name in row})

    def test_a_dew_of_life_goes_in_the_good_dish(self):
        # Pudding is a weak dish that could be cooked too, and the one Dew has to wait for Tartare.
        page = KitchenPage(CHEAP, {"Meat": 1, "Egg": 2, "Salamander Breast": 2}, dew=1)
        self.cook(page)
        held = {name: grade for row in kitchen_of(page).held.values() for name, grade in row.items()}
        self.assertEqual({TARTARE: MYTHIC, "Salamander Pudding": 0}, held)

    def test_research_data_short_of_the_swarm_recipe_is_kept(self):
        page = KitchenPage(CHEAP, data=90)
        self.assertEqual([], self.cook(page))


class TestRecipes(unittest.TestCase):

    def test_every_ingredient_comes_from_a_hunt(self):
        # The names tie the two tables together, so a typo in either would leave a recipe the bot never hunts for.
        given = {name for hunt in HUNTS.values() for name in hunt}
        for name, recipe in RECIPES.items():
            with self.subTest(name):
                self.assertLessEqual(set(recipe.ingredients), given)
                self.assertEqual(1, len(set(recipe.ingredients) - BASICS))

    def test_the_salad_and_the_sandwich_are_never_taken_for_each_other(self):
        # A long name rolls sideways in its row and is read from the middle, where only a letter of the last word may show.
        for match, read, expected in ((closest, "Seed of Seeding Salad", "Seed of Seeding Salad"), (closest, "Seed ofSeeding Sandwch", SANDWICH),
                                      (closest_rolling, "ich Seed of Seeding S", SANDWICH), (closest_rolling, "Seed of Seeding S", None)):
            with self.subTest(read):
                self.assertEqual(expected, match(read, RECIPES))


class TestReplaceDish(unittest.TestCase):
    """The popup that swaps one of a full combatant's two dishes for the new one."""

    def swap(self, held, new, team):
        """Show the popup once.

        Args:
            held: The two held dishes as `(name, grade)`.
            new: The new dish as `(name, grade)`.
            team: What the other combatants hold, as row -> dish -> grade.

        Returns:
            Where the popup was tapped.
        """
        kitchen = Kitchen()
        kitchen.learned |= {BAR, TARTARE}
        kitchen.held = {0: dict(held), **team}
        kitchen.dishes = recipes.DISH_SLOTS
        task = SimpleNamespace(frame=None, click_relative=mock.Mock(), sleep=lambda seconds: None, **{recipes.KITCHEN: kitchen})
        shown = [*held, new]
        places = (*add_dish.HELD_X, add_dish.NEW_X)
        with standing_in(add_dish, text_in_region=lambda *args: True, grade_at=lambda frame, x, y: shown[places.index(x)][1], picked=lambda frame, place: False,
                         recipe_in=lambda task_, region: shown[min(range(3), key=lambda place: abs(places[place] - (region[0] + region[2]) / 2))][0]):
            self.assertTrue(add_dish.handle_replace_dish(task))
        return task.click_relative.call_args.args

    def test_the_weakest_dish_goes_unless_full_course_hangs_on_it(self):
        others = {1: {BRUNCH: MYTHIC, SANDWICH: MYTHIC}, 2: {BRUNCH: MYTHIC, SANDWICH: MYTHIC}}
        left, right = ((x, add_dish.CARD_Y) for x in add_dish.HELD_X)
        for why, held, new, team, expected in (
            ("the weaker one goes", [("Steamed Welwitschia", 0), (BRUNCH, 1)], (TARTARE, 1), {1: {BAR: 0, SANDWICH: 2}, 2: others[2]}, left),
            ("the only Swarm dish stays", [(BAR, 0), (BRUNCH, 1)], (TARTARE, 2), others, right),
            ("nothing weaker", [(SANDWICH, 2), (BRUNCH, 2)], (TARTARE, 1), {1: {BAR: 0, SANDWICH: 2}, 2: others[2]}, add_dish.CANCEL),
        ):
            with self.subTest(why):
                self.assertEqual(expected, self.swap(held, new, team))


if __name__ == "__main__":
    unittest.main()
