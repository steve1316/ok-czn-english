"""Hold the Season 6 cooking tables, and what the run has learned and cooked so far.

The recipes, their ingredients and the hunts come from the game's own tables. The pages that cook, hand out dishes, gather and hunt all
judge an ingredient by the recipes it goes into, so the lookups and the shared record live here. Names are matched loosely, since the
reader drops a letter now and then.
"""

import difflib
import re
from typing import NamedTuple

import cv2
import numpy as np

from src.en.pins import MIN_ORANGE, PIN_HIGH, PIN_LOW
from src.en.screen import colour_share, frame_of, hsv_of, lines_in, patch_of


SEEDED, SPIRITBEAST, SWARM = "Seeded", "Spiritbeast", "Swarm"
WEAK, FAIR, GOOD = 1, 2, 3


class Recipe(NamedTuple):
    """One dish that can be cooked."""

    # Research Data it takes to learn, 0 for the two every account starts with.
    cost: int
    # The ingredients one craft uses.
    ingredients: tuple
    # Which of the three types it is. Full Course asks for one of each.
    kind: str
    # How much the dish helps a fight, from `WEAK` to `GOOD`. This is the guides' opinion, not the game's.
    quality: int


RECIPES = {
    "Dark Star Brunch": Recipe(0, ("Butter", "Dark Star Combat Ration"), SPIRITBEAST, GOOD),
    "Seed of Seeding Sandwich": Recipe(0, ("Mushroom", "Seed of Seeding"), SEEDED, GOOD),
    "Steamed Welwitschia": Recipe(30, ("Berry", "Unmilky Welwitschia"), SEEDED, FAIR),
    "Dullahan Over the Wall": Recipe(30, ("Egg", "Dullahan Horn"), SPIRITBEAST, WEAK),
    "Seed of Seeding Salad": Recipe(50, ("Berry", "Seed of Seeding"), SEEDED, FAIR),
    "Salamander Pudding": Recipe(50, ("Egg", "Salamander Breast"), SPIRITBEAST, WEAK),
    "Kefox Short Rib Patties": Recipe(50, ("Meat", "Kefox Foot"), SPIRITBEAST, FAIR),
    "Salamander Tartare": Recipe(70, ("Meat", "Egg", "Salamander Breast"), SPIRITBEAST, GOOD),
    "Kefox Spicy Stir-Fry": Recipe(70, ("Meat", "Butter", "Kefox Foot"), SPIRITBEAST, FAIR),
    "Dark Star Grilled Riceball": Recipe(70, ("Meat", "Egg", "Dark Star Combat Ration"), SPIRITBEAST, GOOD),
    "Phoenix Egg Omelet": Recipe(100, ("Meat", "Egg", "Phoenix Egg"), SPIRITBEAST, FAIR),
    "Fried Abyssal Bug": Recipe(100, ("Flesh", "Butter", "Abyssal Bug Leg"), SWARM, WEAK),
    "Arbitum Skewer": Recipe(100, ("Butter", "Mushroom", "Arbitum Swarm Wing"), SWARM, GOOD),
    "Invader Energy Bar": Recipe(100, ("Flesh", "Mushroom", "Invader Combat Ration"), SWARM, GOOD),
    "Shell Bug Bibimbap": Recipe(100, ("Flesh", "Berry", "Shell Bug Pincer"), SWARM, FAIR),
}
# What each hunt gives, in the order its card shows them. A hunt with a Legendary ingredient lists it first.
HUNTS = {
    "Spirit Kefox": ("Kefox Foot", "Meat", "Egg"),
    "Evil Spirit Dullahan": ("Dullahan Horn", "Meat", "Egg"),
    "Evil Spirit Salamander": ("Salamander Breast", "Meat", "Egg"),
    "Elemental Phoenix": ("Phoenix Egg", "Meat", "Egg"),
    "Dark Star: Evolved": ("Dark Star Combat Ration", "Egg", "Butter"),
    "Arbitum Swarm": ("Arbitum Swarm Wing", "Butter", "Mushroom"),
    "Shell Bug Swarm": ("Shell Bug Pincer", "Flesh", "Berry"),
    "Soldier Prime": ("Invader Combat Ration", "Flesh", "Mushroom"),
    "Abyssal Bugs": ("Abyssal Bug Leg", "Flesh", "Butter"),
    "Sprouting Ground Identified": ("Seed of Seeding", "Berry", "Mushroom"),
    "Owner of the Mistake Log Confirmation": ("Unmilky Welwitschia", "Berry", "Mushroom"),
    "Help Prepare the Catch": ("Flesh", "Egg", "Meat"),
    "Melting Forest Identified": ("Berry", "Mushroom", "Meat"),
    "Suspicious Dark Star Sighted": ("Flesh", "Egg", "Butter"),
    "Hideout in the Thicket Discovered": ("Butter", "Berry", "Mushroom"),
}
BASICS = frozenset(("Meat", "Egg", "Flesh", "Butter", "Berry", "Mushroom"))
# How alike a read name has to be to the table's. "Seed of Seeding Salad" and "Seed of Seeding Sandwich" are 0.84 alike, so the best one wins.
NAME_FLOOR = 0.75
# A name too long for its row rolls sideways and is read from its middle. How alike the part on show must be, how far ahead of the next name,
# and how many letters it needs. "Seed of Seeding S" fits both the Salad and the Sandwich, so a near tie is no match.
ROLLING_FLOOR, ROLLING_LEAD, ROLLING_LETTERS = 0.85, 0.05, 10
NOT_A_LETTER = re.compile(r"[^a-z]")
# The words the client puts in front of a hunt's name on its card.
HUNT_PREFIX = re.compile(r"^hunt(?:the)?")
# Six dishes, two on each of three combatants, is all a team holds. Full Course gives its bonus per dish up to that many.
DISH_SLOTS = 6
COMBATANTS = 3
EACH = DISH_SLOTS // COMBATANTS
# The red a count is written in when nothing, or not enough, is carried, as HSV bounds. A red "0" fills 0.028-0.036 of the box the pages
# cut around it and 0.10 of Gather's tighter one, against 0.000 for a count in any other colour. The reader often drops that lone "0".
SHORT_LOW, SHORT_HIGH = np.array((165, 90, 130), dtype=np.uint8), np.array((180, 255, 255), dtype=np.uint8)
# One red count in the wide strip of Craft Dish's ingredients fills only 0.0072, against 0.
SHORT_SHARE = 0.003
# A dish's grades from low to high, by the colour its name and card are drawn in: Rare blue, Legendary orange, Mythic purple. Around a name
# the right colour fills 0.26-0.56 of the patch and the others 0.
GRADES = tuple((np.array((low, 90, 150), dtype=np.uint8), np.array((high, 255, 255), dtype=np.uint8)) for low, high in ((95, 120), (8, 28), (125, 160)))
GRADE_SHARE = 0.10
MYTHIC = len(GRADES) - 1
# How much more an ingredient counts for when it goes into a type Full Course still needs, enough to beat any quality.
COURSE_LEAD = 10
# The half size of the patch looked at where a build preset's pin is drawn on a dish.
PIN_REACH = (0.006, 0.010)
# How far around a dish name's middle its grade is read, as a share of the screen.
GRADE_REACH = (0.05, 0.012)
# Half the side of the patch a button's colour is averaged over, as a share of the screen.
BUTTON_REACH = (0.003, 0.005)
# The darkest channel of a lit cream button is 203. A greyed one's reaches 151 and the dark green Acquire's 78.
CREAM_FLOOR = 185
# A lit Confirm is orange, BGR (45, 136, 245). Greyed it is (195, 195, 195).
ORANGE_BLUE, ORANGE_RED = 110, 210
# A plain part of Confirm on the pages that hand out dishes, gather, hunt and preserve, and the middles of Confirm and Skip.
CONFIRM_SPOT, CONFIRM_BUTTON, SKIP_BUTTON = (0.875, 0.905), (0.907, 0.930), (0.747, 0.930)
# Set on the task: the run's `Kitchen`.
KITCHEN = "_en_kitchen"


class Kitchen:
    """What the run knows about its cooking."""

    def __init__(self):
        """Start with the recipes every account has and nothing cooked."""
        # Recipes seen learned, by name. Kept from run to run, since a recipe stays learned.
        self.learned = {name for name, recipe in RECIPES.items() if recipe.cost == 0}
        # The dishes handed out this run, as row on the Add Dish page -> dish name -> grade.
        self.held = {}
        # The dishes a build preset pinned, and the Add Dish rows that pinned each one, known once that page showed it.
        self.pinned, self.pinners = set(), {}
        # How many dishes the team held after the last one was handed out.
        self.dishes = 0

    def new_run(self):
        """Forget the dishes and pins, which a run does not carry over."""
        self.held = {}
        self.pinned, self.pinners = set(), {}
        self.dishes = 0

    def course_open(self):
        """Say whether Full Course can be reached, which takes a Swarm dish.

        Returns:
            True once a Swarm recipe is learned.
        """
        return any(RECIPES[name].kind == SWARM for name in self.learned)

    def missing(self):
        """List the dish types Full Course still needs from the team.

        Returns:
            The types no combatant holds, as a set. Empty until a Swarm recipe is learned, as the bonus is out of reach without one.
        """
        if not self.course_open():
            return set()
        return {RECIPES[name].kind for name in self.learned} - {RECIPES[name].kind for row in self.held.values() for name in row}

    def room_for(self, dish):
        """Say whether the team has a slot to spare for a dish.

        Args:
            dish: The dish's name in `RECIPES`.

        Returns:
            True when it has. One slot is held for each other type Full Course still needs.
        """
        return self.dishes < DISH_SLOTS - len(self.missing() - {RECIPES[dish].kind})

    def fills(self, dish):
        """Say whether a dish would go into an empty slot, which takes a combatant who does not hold it yet.

        Args:
            dish: The dish's name in `RECIPES`.

        Returns:
            True when it would. Once a build pinned anything, True exactly for a pinned dish that is still owed.
        """
        if self.pinned:
            return self.owed(dish)
        rows = [self.held.get(row, {}) for row in range(COMBATANTS)]
        return self.room_for(dish) and any(dish not in row and len(row) < EACH for row in rows)

    def pinned_by(self, dish, row):
        """Say whether a combatant's build pinned a dish.

        Args:
            dish: The dish's name in `RECIPES`, or None when it was not read.
            row: The combatant's row on the Add Dish page.

        Returns:
            True when it did.
        """
        return row in self.pinners.get(dish, ())

    def can_take_pinned(self, dish, row):
        """Say whether a combatant who pinned a dish is without it and can still take it.

        Args:
            dish: The dish's name in `RECIPES`.
            row: The combatant's row on the Add Dish page.

        Returns:
            True when they have a free slot, or hold a dish they did not pin.
        """
        held = self.held.get(row, {})
        return dish not in held and (len(held) < EACH or any(not self.pinned_by(other, row) for other in held))

    def owed(self, dish):
        """Say whether a pinned dish still has to be cooked for someone.

        Args:
            dish: The dish's name in `RECIPES`.

        Returns:
            True when a pinner can take it. Before the Add Dish page showed who pinned it, True until anyone holds it.
        """
        if dish not in self.pinned:
            return False
        if dish not in self.pinners:
            return not any(dish in held for held in self.held.values())
        return any(self.can_take_pinned(dish, row) for row in self.pinners[dish])

    def wants(self, dish):
        """Say whether cooking a dish could help the team, or is owed to someone who pinned it.

        Once a build pinned anything, ingredients are saved for the pinned dishes.

        Args:
            dish: The dish's name in `RECIPES`.

        Returns:
            True when it fills a slot, could be a better copy of a held one, or could beat a full team's weakest. With pins, True only
            when the dish is pinned and either owed or could be a better copy.
        """
        # With pins, only a pinner's copy is worth bettering. Every row counts until the Add Dish page showed who that is.
        rows = self.pinners.get(dish, self.held) if self.pinned else self.held
        better = any(self.held.get(row, {}).get(dish, MYTHIC) != MYTHIC for row in rows)
        if self.pinned:
            return self.owed(dish) or dish in self.pinned and better
        if self.fills(dish) or better:
            return True
        return self.dishes >= DISH_SLOTS and self.lowest() < self.gain(dish, MYTHIC)

    def gain(self, dish, grade):
        """Judge a new dish against the ones the team holds.

        Args:
            dish: The dish's name in `RECIPES`, or None when it was not read.
            grade: Its grade, or None when it was not read.

        Returns:
            Its worth from `worth_of`, `COURSE_LEAD` more for a type Full Course still needs, or None without a grade.
        """
        worth = worth_of(dish, grade)
        return worth + COURSE_LEAD if worth is not None and dish is not None and RECIPES[dish].kind in self.missing() else worth

    def completes(self, dish):
        """Say whether Full Course hangs on one held dish.

        Args:
            dish: The held dish's name in `RECIPES`, or None when it was not read.

        Returns:
            True when a Swarm recipe is learned and no other held dish is of its type.
        """
        if dish is None or not self.course_open():
            return False
        return sum(RECIPES[name].kind == RECIPES[dish].kind for row in self.held.values() for name in row) <= 1

    def lowest(self):
        """Judge the team's weakest dish.

        Returns:
            Its worth from `worth_of`, or 0 when some of the held dishes are not known.
        """
        worths = [worth_of(name, grade) for row in self.held.values() for name, grade in row.items()]
        return min(worths) if len(worths) >= DISH_SLOTS and None not in worths else 0

    def value_of(self, ingredient):
        """Judge how much the team gains from one ingredient.

        Args:
            ingredient: The ingredient's name.

        Returns:
            The quality of the best learned dish it goes into, `COURSE_LEAD` more for a type Full Course still needs, or 0 when none uses it.
        """
        missing = self.missing()
        return max((recipe.quality + COURSE_LEAD * (recipe.kind in missing) for recipe in map(RECIPES.get, self.learned) if ingredient in recipe.ingredients), default=0)

    def needed(self):
        """List the ingredients the learned recipes use.

        Returns:
            Their names as a set.
        """
        return {ingredient for name in self.learned for ingredient in RECIPES[name].ingredients}


def worth_of(dish, grade):
    """Judge a dish by how good it is and how well it came out, where one step of either counts the same.

    Args:
        dish: The dish's name in `RECIPES`, or None when it was not read, which counts as a fair one.
        grade: Its grade, or None when it was not read.

    Returns:
        The two added up, or None without a grade.
    """
    return None if grade is None else (FAIR if dish is None else RECIPES[dish].quality) + grade


def kitchen_of(task):
    """Get the run's `Kitchen`, made on first use.

    Args:
        task: The running task.

    Returns:
        The `Kitchen` kept on the task.
    """
    kitchen = getattr(task, KITCHEN, None)
    if kitchen is None:
        kitchen = Kitchen()
        setattr(task, KITCHEN, kitchen)
    return kitchen


def closest(text, names):
    """Match a name read off the screen to one in a table.

    Args:
        text: The name as read.
        names: The table's names.

    Returns:
        The closest name, or None when none is at least `NAME_FLOOR` alike, or two are about as alike and neither is read whole.
    """
    read = NOT_A_LETTER.sub("", text.lower())
    scored = [(difflib.SequenceMatcher(None, read, NOT_A_LETTER.sub("", name.lower())).ratio(), name) for name in names]
    (score, name), (runner_up, _) = sorted(scored, reverse=True)[:2]
    # The Sandwich's name caught rolling, as "Seed of Seeding Sandn", is nearly as much like the Salad's, which took the Sandwich's pin.
    return name if score == 1 or (score >= NAME_FLOOR and score - runner_up >= ROLLING_LEAD) else None


def closest_rolling(text, names):
    """Match a name that was read while it rolled sideways, such as "ich Seed of Seeding S".

    Args:
        text: The part of the name on show, as read.
        names: The table's names.

    Returns:
        The one name that fits, or None when none does or two fit about as well.
    """
    read = NOT_A_LETTER.sub("", text.lower())
    if len(read) < ROLLING_LETTERS:
        return None
    scored = []
    for name in names:
        letters = NOT_A_LETTER.sub("", name.lower())
        rolled = letters * (2 + len(read) // len(letters))
        scored.append((max(difflib.SequenceMatcher(None, read, rolled[start:start + len(read)]).ratio() for start in range(len(letters))), name))
    (score, name), (runner_up, _) = sorted(scored, reverse=True)[:2]
    return name if score >= ROLLING_FLOOR and score - runner_up >= ROLLING_LEAD else None


def recipe_in(task, region):
    """Read which dish a part of the screen names.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        region: The name's `(left, top, right, bottom)` region in screen fractions.

    Returns:
        The dish's name in `RECIPES`, or None.
    """
    return closest(lines_in(task, region), RECIPES)


def hunt_in(task, region):
    """Read which hunt a part of the screen names.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        region: The title's `(left, top, right, bottom)` region in screen fractions.

    Returns:
        The hunt's name in `HUNTS`, or None.
    """
    return closest(HUNT_PREFIX.sub("", NOT_A_LETTER.sub("", lines_in(task, region).lower())), HUNTS)


def is_short(frame, region):
    """Say whether a count is written in the red that means none, or not enough, is carried.

    Args:
        frame: The frame to read.
        region: The count's `(left, top, right, bottom)` region in screen fractions.

    Returns:
        True when it is.
    """
    return colour_share(patch_of(frame, region), SHORT_LOW, SHORT_HIGH) >= SHORT_SHARE


def grade_at(frame, x, y):
    """Read a dish's grade from the colour its name is drawn in.

    Args:
        frame: The frame to read.
        x: The middle of the name, as a share of the screen's width.
        y: The middle of the name, as a share of the screen's height.

    Returns:
        0 for Rare, 1 for Legendary, 2 for Mythic, or None when no grade's colour is there.
    """
    patch = patch_of(frame, (x - GRADE_REACH[0], y - GRADE_REACH[1], x + GRADE_REACH[0], y + GRADE_REACH[1]))
    share, grade = max((colour_share(patch, low, high), grade) for grade, (low, high) in enumerate(GRADES))
    return grade if share >= GRADE_SHARE else None


def button_colour(task, x, y):
    """Average a button's colour at a plain part of it.

    Args:
        task: The running task.
        x: The spot, as a share of the screen's width.
        y: The spot, as a share of the screen's height.

    Returns:
        The `(blue, green, red)` average, black when there is no frame.
    """
    patch = patch_of(frame_of(task), (x - BUTTON_REACH[0], y - BUTTON_REACH[1], x + BUTTON_REACH[0], y + BUTTON_REACH[1]))
    return (0, 0, 0) if hsv_of(patch) is None else cv2.mean(patch)[:3]


def has_pin(frame, x, y):
    """Say whether a build preset's orange pin is drawn at a spot.

    Args:
        frame: The frame to read, or None when there is none.
        x: The pin's middle, as a share of the screen's width.
        y: Its height, as a share of the screen's height.

    Returns:
        True when it is.
    """
    patch = patch_of(frame, (x - PIN_REACH[0], y - PIN_REACH[1], x + PIN_REACH[0], y + PIN_REACH[1]))
    return patch is not None and colour_share(patch, PIN_LOW, PIN_HIGH) >= MIN_ORANGE


def is_cream(task, x, y):
    """Say whether one of the green pages' buttons is lit. Upstream's `is_button_active` takes their tinted grey for lit.

    Args:
        task: The running task.
        x: A plain part of the button, as a share of the screen's width.
        y: A plain part of the button, as a share of the screen's height.

    Returns:
        True when it is drawn in the lit cream.
    """
    return min(button_colour(task, x, y)) >= CREAM_FLOOR


def is_orange(task, x, y):
    """Say whether a Confirm button is lit.

    Args:
        task: The running task.
        x: A plain part of the button, as a share of the screen's width.
        y: A plain part of the button, as a share of the screen's height.

    Returns:
        True when it is drawn in the lit orange.
    """
    blue, _, red = button_colour(task, x, y)
    return blue <= ORANGE_BLUE and red >= ORANGE_RED
