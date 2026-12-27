"""Cook at a Season 6 Dispatch Support Station.

The station's Craft Dish page lists every recipe, bookmarked ones first, and upstream never opens it. Cooking does not use up the station's
one interaction, so it goes first. The whole list is looked at once, then Research Data is spent on the way to a Swarm dish, and the best dish
that helps the team is cooked until none does. A recipe that is not learned is cooked once for Credits when a slot is still free.
"""

import re
from typing import NamedTuple

from ok import Logger

from src.en.battle import padded
from src.en.handlers import insert_before, loaded, register, wrap
from src.en.hide_notice import handle_hide_notice
from src.en.recipes import DISH_SLOTS, GOOD, MYTHIC, RECIPES, button_colour, closest, closest_rolling, has_pin, is_cream, is_short, kitchen_of, recipe_in
from src.en.reobserve import number_in
from src.en.screen import centre_of, frame_of, in_region, text_in_region
from src.en.state import progress_on
from src.en.stuck import forget

logger = Logger.get_logger(__name__)

# The station's way in, and the page's title.
CRAFT_DISH = "craft dish"
ENTRY_REGION, TITLE_REGION = (0.08, 0.22, 0.25, 0.28), (0.07, 0.025, 0.20, 0.070)
BACK = (0.042, 0.047)
# The list of recipes, how close two lines of one wrapped name are, and the line only a learned recipe has under its name.
LIST_REGION = (0.120, 0.295, 0.275, 0.815)
LINE_GAP = 0.045
CRAFTABLE = re.compile(r"craftable|dishes", re.I)
# The badge between a recipe's name and its craftable count, close enough to the name to be taken for its second line.
BADGE = re.compile(r"research|complete", re.I)
# A row's craftable count and its pin, both right of the name. The pin sits this far above the craftable line, or below an unlearned name.
COUNT_X, COUNT_REACH = (0.280, 0.310), 0.015
# How many times the count's cell is enlarged to be read on its own.
COUNT_ZOOM = 3
PIN_X, PIN_UP, PIN_DOWN = 0.290, 0.036, 0.039
# The selected recipe's name on the card at the right, and the counts of its basic ingredients, written in red where they fall short.
SELECTED_REGION = (0.77, 0.185, 0.95, 0.225)
INGREDIENTS_REGION = (0.355, 0.265, 0.550, 0.300)
# The one button under the card, its middle, and a plain part of it. It reads Craft, Acquire, or Temporary Craft when Research Data is short.
BUTTON_REGION, BUTTON, BUTTON_SPOT = (0.69, 0.88, 0.90, 0.93), (0.832, 0.906), (0.780, 0.906)
TEMPORARY, ACQUIRE, CRAFT = "temporary", "acquire", "craft"
# The recipe that opens Full Course. Every recipe under `TOP_COST` has to be learned before the game lists it, so those are bought on sight.
SWARM_PICK, TOP_COST = "Invader Energy Bar", 100
# The slot for a Dew of Life, which makes the dish Mythic. The plus on it is BGR (141, 166, 90) while one is carried and not put in, and at
# most (49, 52, 37) otherwise. Once put in it shows a cream drop, about (205, 237, 249), which is as bright but not green.
DEW, DEW_BRIGHT, DEW_GREEN = (0.606, 0.208), 110, 40
# The button under the list. It reads Bookmark Limit while two others are taken.
BOOKMARK, BOOKMARK_REGION = "bookmark", (0.09, 0.88, 0.29, 0.925)
ADD, REMOVE = "add", "remove"
# The bookmark given up for `SWARM_PICK`.
BOOKMARK_SPARE = "Dark Star Brunch"
DATA_REGION, CREDITS_REGION = (0.84, 0.025, 0.90, 0.070), (0.94, 0.025, 0.995, 0.070)
# Temporary Craft costs 50 Credits, and Meditation's 120 and its 100 for a reroll are kept back.
TEMPORARY_FLOOR = 270
# The popup a craft opens, and its own Craft button.
POPUP, POPUP_REGION = "begin crafting", (0.30, 0.07, 0.70, 0.14)
POPUP_CRAFT = (0.55, 0.86, 0.75, 0.93)
# How many times a row is tapped, a button pressed on one visit, and the list scrolled, before each is given up on.
ROW_TAPS, PRESSES, SCROLLS = 2, 20, 8
# How many times the Dew of Life slot is tapped for one dish, and the bookmark button on one visit.
DEW_TAPS, BOOKMARK_TAPS = 2, 3
SCROLL_NOTCHES = 3
# How far one swipe drags the list, how long it takes, and how long the finger rests before lifting, which stops the list from flinging on.
# Upstream's card scroll spends about 3.8 s a swipe, and one run made 76 of them on this list.
SWIPE_DISTANCE, SWIPE_SECONDS, SWIPE_SETTLE = 0.25, 0.5, 0.3
# Seconds without the station or its kitchen on screen after which it counts as another station. A shop visit takes about 20, and the station
# after a boss came 106 after the last one. A station after a hunt can come sooner, so choosing the hunt also starts a new visit.
FORGET = 60
VISIT = "_en_craft_visit"
RUN_TAG = "dishes forgotten with the run"

_patched = False


class Row(NamedTuple):
    """One recipe on show in the list."""

    # The recipe's name in `RECIPES`.
    name: str
    # The OCR box of its first line, which is where it is tapped.
    box: object
    # True when the line only a learned recipe has was read under it.
    learned: bool
    # The height of that line as a screen fraction, beside which the count of how many can be cooked sits. None for an unlearned recipe.
    under: float | None = None
    # True when a build preset pinned it.
    pinned: bool = False


class Visit:
    """What has been done at one station's kitchen."""

    def __init__(self):
        """Start with nothing looked at."""
        # True once the kitchen has nothing more to give.
        self.done = False
        # How many times the station's button was tapped without the page opening, and how many times a button on the page was pressed.
        self.opened = self.presses = 0
        # How many times the Dew of Life slot was tapped for the dish about to be cooked, and the bookmark button on this visit.
        self.dew = self.bookmarks = 0
        self.restart()
        # True while the list still has to be scrolled back to its top. The page opens there, so only a restart partway down needs it.
        self.rewinding = False

    def restart(self):
        """Look at the whole list again, as a newly learned recipe can bring more with it."""
        # The recipes whose card was read, how many times each row was tapped, and whether the list was seen to its end.
        self.looked, self.taps, self.surveyed = set(), {}, False
        # What can be done now, by recipe: learned with Research Data, cooked, or cooked once for Credits.
        self.buyable, self.cookable, self.temporary = set(), set(), set()
        self.rewinding = True
        self.aim(None)

    def aim(self, goal):
        """Set the recipe to go back to, and look for it from the top of the list.

        Args:
            goal: The recipe's name in `RECIPES`, or None.
        """
        self.goal, self.upward, self.dew = goal, True, 0
        self.start_scrolling()
        if goal is not None:
            self.taps[goal] = 0

    def start_scrolling(self):
        """Start going through the list one way, up or down."""
        # The names on show at the last scroll, and how often the list was scrolled.
        self.scrolled_from, self.scrolls = None, 0

    def can_scroll(self, names):
        """Say whether the list may have more to show the way it is being scrolled.

        Args:
            names: The recipes on show.

        Returns:
            False once a scroll changed nothing, or `SCROLLS` were made.
        """
        return names != self.scrolled_from and self.scrolls < SCROLLS

    def drop(self, dish):
        """Give up on a recipe for this visit.

        Args:
            dish: The recipe's name in `RECIPES`.
        """
        for names in (self.buyable, self.cookable, self.temporary):
            names.discard(dish)
        if self.goal == dish:
            self.aim(None)


def count_at(task, y):
    """Read how many of a recipe can be cooked.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        y: The height of the row's craftable line, as a screen fraction.

    Returns:
        The count, or None when it was not read.
    """
    region = (COUNT_X[0], y - COUNT_REACH, COUNT_X[1], y + COUNT_REACH)
    count = number_in(task, region)
    if count is not None:
        return count
    # The full pass often misses a lone digit, so its cell is read again, enlarged.
    boxes = task.ocr(*region, frame=frame_of(task), frame_processor=lambda image: padded(image, COUNT_ZOOM)) or []
    return next((int(box.name) for box in boxes if box.name.strip().isdigit()), None)


def rows_of(task):
    """Read the recipes on show in the list.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.

    Returns:
        The `Row`s from the top. One cut off by the list's edge is left out.
    """
    lines = sorted((box for box in task.all_texts if in_region(box, LIST_REGION, task.width, task.height) and len(box.name.strip()) > 2),
                   key=lambda box: box.y)
    groups, craftable = [], []
    for box in lines:
        y = centre_of(box, task.width, task.height)[1]
        if CRAFTABLE.search(box.name):
            craftable.append(y)
        elif BADGE.search(box.name):
            continue
        elif groups and y - groups[-1][-1][0] < LINE_GAP:
            groups[-1].append((y, box))
        else:
            groups.append([(y, box)])
    rows = []
    for index, group in enumerate(groups):
        text = " ".join(box.name for _, box in group)
        name = closest(text, RECIPES) or closest_rolling(text, RECIPES)
        end = groups[index + 1][0][0] if index + 1 < len(groups) else 1.0
        if name is None:
            continue
        under = next((y for y in craftable if group[-1][0] < y < end), None)
        pinned = has_pin(frame_of(task), PIN_X, group[0][0] + PIN_DOWN if under is None else under - PIN_UP)
        rows.append(Row(name, group[0][1], under is not None, under, pinned))
    return rows


def is_finished(kitchen):
    """Say whether cooking has nothing left to give the team.

    Args:
        kitchen: The run's `Kitchen`.

    Returns:
        True when every slot holds a good dish of the top grade and no pinned dish is owed.
    """
    return kitchen.dishes >= DISH_SLOTS and kitchen.lowest() >= GOOD + MYTHIC and not any(map(kitchen.owed, kitchen.pinned))


def handle_open_kitchen(task):
    """Open the Craft Dish page once per station while the team has a dish to gain or improve.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it opened the page.
    """
    entry = text_in_region(task, CRAFT_DISH, ENTRY_REGION)
    if entry is None:
        return False
    visit = progress_on(task, VISIT, Visit, FORGET)
    if visit.done or visit.opened >= ROW_TAPS or is_finished(kitchen_of(task)):
        return False
    visit.opened += 1
    task.click_box(entry)
    task.sleep(1.5)
    return True


def handle_craft_popup(task):
    """Press Craft on the popup that asks whether to begin, ticking its opt-out first.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it ticked the box or pressed the button.
    """
    if text_in_region(task, POPUP, POPUP_REGION) is None:
        return False
    # This runs ahead of `handle_hide_notice`, so the box would never be ticked and every dish would wait on the popup.
    if handle_hide_notice(task):
        return True
    button = text_in_region(task, CRAFT, POPUP_CRAFT)
    if button is None:
        return False
    task.click_box(button)
    # The dish takes about three seconds to come out.
    task.sleep(3)
    return True


def handle_craft_dish(task):
    """Take the next step on the Craft Dish page: press its button, look at another recipe, or go back.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    if text_in_region(task, CRAFT_DISH, TITLE_REGION) is None:
        return False
    visit, kitchen = progress_on(task, VISIT, Visit, FORGET), kitchen_of(task)
    # The door worked, so its tries start over in case a dish lands the run back at the station.
    visit.opened = 0
    rows = rows_of(task)
    kitchen.learned.update(row.name for row in rows if row.learned)
    kitchen.pinned.update(row.name for row in rows if row.pinned)
    if visit.done or is_finished(kitchen) or visit.presses >= PRESSES:
        leave(task, visit)
        return True
    # Scrolling the list changes too little of the picture for upstream's stuck clock, whose fallback then taps the card. Every step here has
    # its own limit, so the clock starts over.
    forget(task)
    if not mend_bookmark(task, visit, kitchen) and not press_button(task, visit, kitchen):
        look_further(task, visit, kitchen, rows)
    return True


def mend_bookmark(task, visit, kitchen):
    """Hand the bookmark of `BOOKMARK_SPARE` to `SWARM_PICK` once that is learned, as the game then points out its ingredients.

    Args:
        task: The running task, on the Craft Dish page.
        visit: This station's `Visit`, which is updated.
        kitchen: The run's `Kitchen`.

    Returns:
        True when it pressed the bookmark button.
    """
    dish = recipe_in(task, SELECTED_REGION)
    wanted = {SWARM_PICK: ADD, BOOKMARK_SPARE: REMOVE}.get(dish)
    button = text_in_region(task, BOOKMARK, BOOKMARK_REGION)
    if SWARM_PICK not in kitchen.learned or wanted is None or button is None or wanted not in button.name.casefold() or visit.bookmarks >= BOOKMARK_TAPS:
        return False
    logger.info(f"{wanted} the bookmark of {dish}")
    visit.bookmarks += 1
    if wanted == REMOVE:
        # The other one can have been looked at already, so the list is gone through again for it. What the other cards said still holds.
        visit.looked.discard(SWARM_PICK)
        visit.taps.pop(SWARM_PICK, None)
        visit.surveyed, visit.rewinding = False, True
        visit.aim(None)
    task.click_box(button)
    task.sleep(1.5)
    return True


def press_button(task, visit, kitchen):
    """Press the page's button when the selected recipe is the one to cook or learn, and note what its card says otherwise.

    Args:
        task: The running task, on the Craft Dish page.
        visit: This station's `Visit`, which is updated.
        kitchen: The run's `Kitchen`, which is updated.

    Returns:
        True when the button was pressed, or a Dew of Life put in first.
    """
    dish = recipe_in(task, SELECTED_REGION)
    kind = next((kind for kind in (TEMPORARY, ACQUIRE, CRAFT) if text_in_region(task, kind, BUTTON_REGION)), None)
    if kind is None or dish is None:
        return False
    visit.looked.add(dish)
    lit = is_cream(task, *BUTTON_SPOT)
    if kind == CRAFT:
        kitchen.learned.add(dish)
        ready, names = lit and kitchen.wants(dish), visit.cookable
    elif kind == ACQUIRE:
        ready, names = (number_in(task, DATA_REGION) or 0) >= RECIPES[dish].cost, visit.buyable
    else:
        affords = lit and (number_in(task, CREDITS_REGION) or 0) >= TEMPORARY_FLOOR
        ready, names = affords and kitchen.fills(dish) and not is_short(frame_of(task), INGREDIENTS_REGION), visit.temporary
    if not ready:
        visit.drop(dish)
        return False
    names.add(dish)
    on_the_way = kind == ACQUIRE and (dish == SWARM_PICK or RECIPES[dish].cost < TOP_COST or dish in kitchen.pinned)
    if visit.goal != dish and not on_the_way:
        return False
    _, green, red = button_colour(task, *DEW)
    # Tapping the drop takes it back out, so only the plus is tapped.
    if kind == CRAFT and RECIPES[dish].quality >= GOOD and visit.dew < DEW_TAPS and green >= DEW_BRIGHT and green - red >= DEW_GREEN:
        logger.info(f"putting a Dew of Life in {dish}")
        visit.dew += 1
        task.click_relative(*DEW)
        task.sleep(1)
        return True
    logger.info(f"{kind} {dish}, with {kitchen.dishes} of {DISH_SLOTS} dish slots filled")
    visit.presses += 1
    if kind == ACQUIRE:
        visit.restart()
    else:
        visit.temporary.discard(dish)
        visit.aim(None)
    task.click_relative(*BUTTON)
    # A learned recipe scrolls the list by itself. Cooking plays an animation of about 3 seconds, and the next page has Confirm in the button's place.
    task.sleep(2 if kind == ACQUIRE else 4)
    return True


def next_goal(visit, kitchen):
    """Choose what to do once the whole list was looked at.

    Args:
        visit: This station's `Visit`.
        kitchen: The run's `Kitchen`.

    Returns:
        The recipe's name in `RECIPES`, or None when nothing is left. Learning lasts, so it goes first, and a craft for Credits goes last.
    """
    def value(name):
        return kitchen.owed(name), kitchen.fills(name), RECIPES[name].quality, RECIPES[name].kind in kitchen.missing(), -RECIPES[name].cost

    choices = visit.buyable or {name for name in visit.cookable if kitchen.wants(name)} or {name for name in visit.temporary if kitchen.fills(name)}
    return max(sorted(choices), key=value, default=None)


def look_further(task, visit, kitchen, rows):
    """Select the next recipe worth a look, scroll on, go back to the one chosen, or leave.

    Args:
        task: The running task, on the Craft Dish page.
        visit: This station's `Visit`, which is updated.
        kitchen: The run's `Kitchen`.
        rows: The `Row`s on show, from `rows_of`.
    """
    names = [row.name for row in rows]
    if visit.rewinding:
        if visit.can_scroll(names):
            scroll(task, visit, names, SCROLL_NOTCHES)
        else:
            visit.rewinding = False
            visit.start_scrolling()
        return
    if not visit.surveyed:
        data, credits = number_in(task, DATA_REGION) or 0, number_in(task, CREDITS_REGION) or 0
        row = next((row for row in rows if not nothing_there(task, row, kitchen) and worth_a_look(row.name, visit, kitchen, data, credits)), None)
        if row is not None:
            tap_row(task, visit, row)
        elif visit.can_scroll(names):
            scroll(task, visit, names, -SCROLL_NOTCHES)
        else:
            visit.surveyed = True
            logger.debug(f"can learn {sorted(visit.buyable)}, cook {sorted(visit.cookable)}, cook for Credits {sorted(visit.temporary)}")
        return
    if visit.goal is None:
        visit.aim(next_goal(visit, kitchen))
        if visit.goal is None:
            leave(task, visit)
        # The chosen one can be the one selected already, which the next frame settles.
        return
    row = next((row for row in rows if row.name == visit.goal), None)
    if row is not None and visit.taps[visit.goal] < ROW_TAPS:
        tap_row(task, visit, row)
    elif row is None and visit.can_scroll(names):
        scroll(task, visit, names, SCROLL_NOTCHES if visit.upward else -SCROLL_NOTCHES)
    elif row is None and visit.upward:
        # The top was reached, so the rest of the list is gone through.
        visit.upward = False
        visit.start_scrolling()
    else:
        logger.info(f"could not get back to {visit.goal}, so it is left")
        visit.drop(visit.goal)


def nothing_there(task, row, kitchen):
    """Say whether a row shows there is nothing to do with it, which saves reading its card.

    Args:
        task: The running task, on the Craft Dish page.
        row: The recipe's `Row`.
        kitchen: The run's `Kitchen`.

    Returns:
        True for a learned recipe that none can be cooked of, or that no build pinned once one pinned anything. The two bookmarks are swapped
        on their cards, so those are still read.
    """
    if row.under is None or row.name in (SWARM_PICK, BOOKMARK_SPARE):
        return False
    # The count is read last, since it can cost a second OCR pass.
    return (bool(kitchen.pinned) and row.name not in kitchen.pinned) or count_at(task, row.under) == 0


def worth_a_look(name, visit, kitchen, data, credits):
    """Say whether a recipe's card should be read.

    Args:
        name: The recipe's name in `RECIPES`.
        visit: This station's `Visit`.
        kitchen: The run's `Kitchen`.
        data: The Research Data held.
        credits: The Credits held.

    Returns:
        True for one not read yet that is learned, can be, or can be cooked for Credits into a free slot.
    """
    if name in visit.looked or visit.taps.get(name, 0) >= ROW_TAPS:
        return False
    return name in kitchen.learned or data >= RECIPES[name].cost or (kitchen.dishes < DISH_SLOTS and credits >= TEMPORARY_FLOOR)


def tap_row(task, visit, row):
    """Select a recipe in the list.

    Args:
        task: The running task, on the Craft Dish page.
        visit: This station's `Visit`, which is updated.
        row: The recipe's `Row`.
    """
    visit.taps[row.name] = visit.taps.get(row.name, 0) + 1
    task.click_box(row.box)
    task.sleep(1)


def scroll(task, visit, names, notches):
    """Scroll the list, and remember what was on show to tell when it stops moving.

    Args:
        task: The running task, on the Craft Dish page.
        visit: This station's `Visit`, which is updated.
        names: The recipes on show.
        notches: How far to scroll, negative for down.
    """
    visit.scrolled_from = names
    visit.scrolls += 1
    left, top, right, bottom = LIST_REGION
    x, y = (left + right) / 2, (top + bottom) / 2
    task.swipe_relative(x, y, x, y - SWIPE_DISTANCE if notches < 0 else y + SWIPE_DISTANCE, duration=SWIPE_SECONDS, settle_time=SWIPE_SETTLE)


def leave(task, visit):
    """Go back to the station and stay out of its kitchen.

    Args:
        task: The running task, on the Craft Dish page.
        visit: This station's `Visit`, which is marked done.
    """
    logger.info("nothing more to cook here, so back to the station")
    visit.done = True
    task.click_relative(*BACK)
    task.sleep(1)


def forgetting_dishes(reset):
    """Wrap upstream's run reset so the next run starts with no dishes.

    Args:
        reset: Upstream's `reset_mission_status`, or another patch's wrapper of it.

    Returns:
        The wrapped function.
    """
    def reset_mission_status(task):
        kitchen_of(task).new_run()
        return reset(task)

    return reset_mission_status


def install():
    """Put the kitchen's pages ahead of the plain buttons, and its door ahead of the shop's and Rest's."""
    for handler in (handle_craft_popup, handle_craft_dish):
        insert_before("handle_archive_target_member", handler, only=("utils_chaos",))
    insert_before("handle_shop", handle_open_kitchen, only=("utils_chaos",))
    if loaded("utils") is not None:
        wrap(loaded("utils"), "reset_mission_status", forgetting_dishes, RUN_TAG)


def apply():
    """Cook at every station that has something to cook."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
