"""Hand each cooked dish to a combatant in a Season 6 Chaos.

A crafted dish asks which combatant takes it. Each holds two, never the same dish twice, though a higher grade replaces a lower one.
Upstream predates the page. The combatant the save is farmed for is tried first, then the others, and a full one swaps out its weakest dish
only for something better, never one Full Course hangs on. Skip sells the dish, so it comes last.
"""

import numpy as np
from ok import Logger

from src.en.handlers import insert_before, loaded, register
from src.en.recipes import (CONFIRM_BUTTON, CONFIRM_SPOT, DISH_SLOTS, EACH, RECIPES, SKIP_BUTTON, WEAK, grade_at, has_pin, is_cream, is_orange, kitchen_of,
                            recipe_in, worth_of)
from src.en.reobserve import number_in
from src.en.screen import colour_share, frame_of, patch_of, text_in_region
from src.en.state import progress_on

logger = Logger.get_logger(__name__)

TITLE, TITLE_REGION = "add dish", (0.42, 0.105, 0.58, 0.155)
# The new dish's name and its middle, which its grade is read at.
DISH_REGION, DISH_NAME = (0.12, 0.255, 0.33, 0.297), (0.240, 0.275)
# The LEVEL caption each combatant's row starts with, how high the rows' captions sit, and how far off one may be read.
LEVEL, LEVEL_REGION = "level", (0.42, 0.28, 0.48, 0.80)
ROWS, ROW_REACH = (0.316, 0.539, 0.760), 0.05
# Where a row is tapped, clear of its card piles and equipment, measured down from its caption.
ROW_X, ROW_DROP = 0.540, 0.020
# A row's dish count, measured down from its caption.
COUNT_X, COUNT_DROP = (0.608, 0.637), (0.030, 0.065)
# Where upstream looks for the farmed combatant's portrait on a page with these rows.
PORTRAITS = (0.484, 0.169, 0.652, 0.858)
# A build preset's pin beside a row, its middle and how far above the row's caption it sits.
PIN_X, PIN_RISE = 0.894, 0.112
# The selected row's left edge, the half height of it that is sampled and how much of it the orange border covers.
SELECTED_X, SELECTED_REACH, SELECTED_SHARE = (0.423, 0.430), 0.06, 0.25
SELECTED = np.array((8, 60, 140), np.uint8), np.array((35, 255, 255), np.uint8)
# The notice a combatant gets who holds the dish at this grade or better, and where it shows.
REFUSED, REFUSED_REGION = "higher grade", (0.30, 0.24, 0.72, 0.31)
# The button reads Change instead of Confirm for a combatant who is full, and is orange either way.
CONFIRM, CHANGE, BUTTON_REGION = "确认", "change", (0.84, 0.90, 0.98, 0.96)
# The Replace Dish popup: its title, how high the dish names sit, the two held dishes and the new one, and its buttons.
REPLACE_TITLE, REPLACE_REGION = "replace dish", (0.42, 0.195, 0.58, 0.245)
NAME_Y, HELD_X, NEW_X = 0.313, (0.312, 0.468), 0.715
NAME_REACH = (0.075, 0.018)
CARD_Y = 0.460
REPLACE_SPOT, REPLACE, CANCEL = (0.600, 0.800), (0.645, 0.782), (0.354, 0.781)
# The green outline a picked dish gets, along its card's left edge, and its colour. It fills 0.25 of the strip, against 0.
OUTLINE_X, OUTLINE_REACH, OUTLINE_Y = (0.229, 0.384), 0.003, (0.35, 0.55)
OUTLINE_LOW, OUTLINE_HIGH = np.array((45, 60, 150), dtype=np.uint8), np.array((80, 200, 255), dtype=np.uint8)
OUTLINE_SHARE = 0.1
# How many times a held dish is tapped, or an unread popup looked at, before the popup is cancelled.
REPLACE_TRIES = 3
# Every way off the page clears the progress itself. A round with the Replace Dish popup takes over 5 seconds, so this is well above that.
FORGET = 30
PROGRESS = "_en_add_dish_progress"

_patched = False


class Progress:
    """What has been tried with one dish."""

    def __init__(self):
        """Start with nobody asked."""
        # The rows in the order they are asked, or None until the page is read.
        self.order = None
        # True when every combatant held two dishes as the page opened, so there is no free slot to look for.
        self.packed = False
        # The rows whose build pinned this dish and who can still take it.
        self.pinned = []
        # The dish on offer and its grade, read as the page opens since the refusal notice covers its name.
        self.dish = self.grade = None
        # The row tapped last whose answer has not been read, and the rows already asked.
        self.tapped, self.asked = None, set()
        # The rows that answered Change, in order, and the ones whose Replace Dish popup was opened.
        self.full, self.opened = [], []
        # Tries on the open Replace Dish popup.
        self.tries = 0


def rows_in_order(task, utils):
    """List the combatants' rows, the one the save is farmed for first.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        utils: Upstream's `utils` module, for its portrait search.

    Returns:
        Row numbers, 0 to 2 from the top. Empty while the page is still drawing.
    """
    left, top, right, bottom = LEVEL_REGION
    levels = [(row, box) for row, y in enumerate(ROWS)
              if (box := text_in_region(task, LEVEL, (left, max(top, y - ROW_REACH), right, min(bottom, y + ROW_REACH))))]
    if not levels:
        return []
    target = utils._find_target_member_index(task, [box for _, box in levels], PORTRAITS)
    rows = [row for row, _ in levels]
    return rows if target is None else [rows[target], *(row for row in rows if row != rows[target])]


def count_read(task, row):
    """Read the dish count beside a combatant's piles.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        row: The combatant's row.

    Returns:
        The count, or None when it was not read.
    """
    return number_in(task, (COUNT_X[0], ROWS[row] + COUNT_DROP[0], COUNT_X[1], ROWS[row] + COUNT_DROP[1]))


def dish_count(task, row):
    """Read how many dishes a combatant holds.

    Args:
        task: The running task, whose `all_texts` holds the current OCR pass.
        row: The combatant's row.

    Returns:
        The count beside their piles, or how many this run handed them when it was not read.
    """
    read = count_read(task, row)
    return len(kitchen_of(task).held.get(row, ())) if read is None else read


def can_improve(held, new):
    """Say whether a full combatant could swap a dish for a better one.

    Args:
        held: The dishes this run handed them and their grades, from `Kitchen.held`.
        new: What the new dish is worth, from `Kitchen.gain`, or None when its grade was not read.

    Returns:
        False only when both their dishes are known and neither is worth less.
    """
    worths = [worth_of(dish, grade) for dish, grade in held.items()]
    return new is None or len(worths) < EACH or None in worths or min(worths) < new


def given_up(held, dish):
    """Judge what a full combatant would lose to a new dish.

    Args:
        held: The dishes this run handed them and their grades, from `Kitchen.held`.
        dish: The new dish's name in `RECIPES`, or None when it was not read.

    Returns:
        The worth of their own copy of the dish, which it always replaces, or else of their weakest. `infinity` while either dish is unknown.
    """
    worths = [worth_of(name, grade) for name, grade in held.items() if dish not in held or name == dish]
    return float("inf") if len(held) < EACH or None in worths else min(worths)


def is_selected(frame, row):
    """Say whether a combatant's row is the highlighted one.

    Args:
        frame: The Add Dish page's frame.
        row: The combatant's row.

    Returns:
        True when the row has the selection's border.
    """
    region = (SELECTED_X[0], ROWS[row] - SELECTED_REACH, SELECTED_X[1], ROWS[row] + SELECTED_REACH)
    return colour_share(patch_of(frame, region), *SELECTED) >= SELECTED_SHARE


def handle_add_dish(task):
    """Give the dish to the first combatant who can take it.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    if text_in_region(task, TITLE, TITLE_REGION) is None:
        return False
    progress = progress_on(task, PROGRESS, Progress, FORGET)
    if progress.order is None:
        progress.order = rows_in_order(task, loaded("utils")) or None
        if progress.order is None:
            task.sleep(0.5)
            return True
        # Counted here as well as in `give`, since a dish that is swapped in or sold is never given, and a restarted bot starts from 0.
        kitchen = kitchen_of(task)
        counts = [dish_count(task, row) for row in range(len(ROWS))]
        progress.dish, progress.grade = dish, grade = recipe_in(task, DISH_REGION), grade_at(frame_of(task), *DISH_NAME)
        kitchen.dishes, new = sum(counts), kitchen.gain(dish, grade)
        progress.packed = all(count >= EACH for count in counts)
        pinned = [row for row in range(len(ROWS)) if has_pin(frame_of(task), PIN_X, ROWS[row] - PIN_RISE)]
        if dish is not None:
            kitchen.pinners[dish] = set(pinned)
            if pinned:
                kitchen.pinned.add(dish)
        progress.pinned = [row for row in pinned if dish is not None and kitchen.can_take_pinned(dish, row)]
        # Whoever pinned the dish is asked first. Then a free slot is tried before a swap, the swap that loses least comes first, and a
        # combatant known to hold nothing lower is not asked.
        progress.order.sort(key=lambda row: (row not in progress.pinned, given_up(kitchen.held.get(row, {}), dish) if counts[row] >= EACH else -1))
        progress.order = [row for row in progress.order if row in progress.pinned or counts[row] < EACH or can_improve(kitchen.held.get(row, {}), new)]
        if not progress.pinned and kitchen.dishes >= DISH_SLOTS and new is not None and new <= max(kitchen.lowest(), WEAK):
            logger.info("the team is full and holds nothing weaker than the dish, so it is sold")
            setattr(task, PROGRESS, None)
            task.click_relative(*SKIP_BUTTON)
            task.sleep(1)
            return True
    row, progress.tapped = progress.tapped, None
    selected = row is not None and is_selected(frame_of(task), row)
    if row is not None and not selected and text_in_region(task, REFUSED, REFUSED_REGION):
        note_refused(task, row, progress)
    # A combatant who cannot take the dish leaves the one before highlighted, button and all, which is not their answer.
    lit = selected and is_orange(task, *CONFIRM_SPOT)
    if lit and text_in_region(task, CONFIRM, BUTTON_REGION):
        give(task, row)
        return True
    if lit and text_in_region(task, CHANGE, BUTTON_REGION):
        # With no free slot anywhere, the first Change is pressed instead of asking the others.
        if progress.packed or row in progress.full or row in progress.pinned:
            held, dish = kitchen_of(task).held.get(row, {}), recipe_in(task, DISH_REGION)
            if dish in held:
                # A dish they already hold is swapped at once, without the Replace Dish popup.
                logger.info(f"a better {dish} goes to combatant {row + 1}")
                held[dish] = grade_at(frame_of(task), *DISH_NAME)
            progress.asked.add(row)
            progress.opened.append(row)
            progress.tries = 0
            task.click_relative(*CONFIRM_BUTTON)
            task.sleep(1)
            return True
        progress.full.append(row)
        note_held(task, row)
    if row is not None:
        # A full row asked a second time that did not answer Change again is not asked a third.
        if row in progress.asked:
            progress.opened.append(row)
        progress.asked.add(row)
    following = next((other for other in progress.order if other not in progress.asked), None)
    if following is None:
        following = next((other for other in progress.full if other not in progress.opened), None)
    if following is None:
        logger.info("nobody can use the dish, so it is sold")
        kitchen, dish = kitchen_of(task), recipe_in(task, DISH_REGION)
        if len(progress.full) == len(ROWS) and not any(dish in held for held in kitchen.held.values()):
            # Change on every row means a full team when none of them holds this dish, whatever the counts read. OCR drops a lone "1" now and then.
            kitchen.dishes = DISH_SLOTS
        setattr(task, PROGRESS, None)
        task.click_relative(*SKIP_BUTTON)
    else:
        progress.tapped = following
        task.click_relative(ROW_X, ROWS[following] + ROW_DROP)
    task.sleep(1)
    return True


def note_held(task, row):
    """Record the dish for a combatant whose button reads Change with a slot to spare, which only happens when they hold it already.

    Args:
        task: The running task, on the Add Dish page with Change lit.
        row: The selected combatant's row.
    """
    dish, read = recipe_in(task, DISH_REGION), count_read(task, row)
    if dish is not None and read is not None and read < EACH:
        kitchen_of(task).held.setdefault(row, {}).setdefault(dish, None)


def note_refused(task, row, progress):
    """Record that a combatant already holds the dish on offer, at its grade or better.

    Args:
        task: The running task, on the Add Dish page with the refusal showing.
        row: The refused combatant's row.
        progress: This page's `Progress`, for the dish and grade on offer.
    """
    if progress.dish is None:
        return
    held = kitchen_of(task).held.setdefault(row, {})
    held[progress.dish] = max((grade for grade in (held.get(progress.dish), progress.grade) if grade is not None), default=None)
    logger.info(f"combatant {row + 1} already holds {progress.dish}")


def give(task, row):
    """Confirm the dish for the selected combatant and record it.

    Args:
        task: The running task, on the Add Dish page with Confirm lit.
        row: The selected combatant's row.
    """
    kitchen, dish = kitchen_of(task), recipe_in(task, DISH_REGION)
    held = kitchen.held.setdefault(row, {})
    counts = [dish_count(task, other) for other in range(len(ROWS))]
    # A higher grade of a dish they hold takes the old one's place.
    kitchen.dishes = sum(counts) + (dish not in held)
    if dish is not None:
        held[dish] = grade_at(frame_of(task), *DISH_NAME)
    logger.info(f"{dish} goes to combatant {row + 1}, for {kitchen.dishes} dishes in the team")
    setattr(task, PROGRESS, None)
    task.click_relative(*CONFIRM_BUTTON)
    task.sleep(1)


def handle_replace_dish(task):
    """Swap out a full combatant's weakest dish for a better one, and cancel otherwise.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when this frame was claimed.
    """
    if text_in_region(task, REPLACE_TITLE, REPLACE_REGION) is None:
        return False
    progress = progress_on(task, PROGRESS, Progress, FORGET)
    frame, kitchen = frame_of(task), kitchen_of(task)
    *names, dish = (recipe_in(task, (x - NAME_REACH[0], NAME_Y - NAME_REACH[1], x + NAME_REACH[0], NAME_Y + NAME_REACH[1])) for x in (*HELD_X, NEW_X))
    grade = grade_at(frame, NEW_X, NAME_Y)
    worths, new = [worth_of(name, grade_at(frame, x, NAME_Y)) for name, x in zip(names, HELD_X)], kitchen.gain(dish, grade)
    unread = new is None or None in worths
    row = progress.opened[-1] if progress.opened else None
    wanted = row in progress.pinned
    # A dish they pinned is never traded for one they did not.
    spare = [place for place, name in enumerate(names) if kitchen.pinned_by(dish, row) or not kitchen.pinned_by(name, row)]
    if wanted:
        # Their pin outranks worth, though the only dish of a type Full Course needs still goes last.
        unread, lowest = False, min(spare, key=lambda place: (kitchen.completes(names[place]), worths[place] or 0), default=None)
    else:
        # The only dish of its type is given up for nothing but another of that type.
        spare = [place for place in spare if not kitchen.completes(names[place]) or dish is not None and RECIPES[dish].kind == RECIPES[names[place]].kind]
        lowest = None if unread or not spare else min(spare, key=worths.__getitem__)
    if progress.tries >= REPLACE_TRIES or not spare or (not wanted and not unread and new <= worths[lowest]):
        logger.info(f"the held {names} are worth {worths} and the new {dish} {new}, so they are kept")
        task.click_relative(*CANCEL)
    elif unread:
        progress.tries += 1
    elif picked(frame, lowest) and is_cream(task, *REPLACE_SPOT):
        logger.info(f"{names[lowest]}, worth {worths[lowest]}, makes way for {dish}, worth {new}")
        if progress.opened:
            held = kitchen.held.setdefault(progress.opened[-1], {})
            held.pop(names[lowest], None)
            if dish is not None:
                held[dish] = grade
        setattr(task, PROGRESS, None)
        task.click_relative(*REPLACE)
    else:
        progress.tries += 1
        task.click_relative(HELD_X[lowest], CARD_Y)
    task.sleep(1)
    return True


def picked(frame, place):
    """Say whether a held dish on the Replace Dish popup wears the picked outline.

    Args:
        frame: The frame to read.
        place: 0 for the left held dish, 1 for the right.

    Returns:
        True when it does.
    """
    strip = patch_of(frame, (OUTLINE_X[place] - OUTLINE_REACH, OUTLINE_Y[0], OUTLINE_X[place] + OUTLINE_REACH, OUTLINE_Y[1]))
    return colour_share(strip, OUTLINE_LOW, OUTLINE_HIGH) >= OUTLINE_SHARE


def install():
    """Put both pages ahead of upstream's card and Confirm handlers, the popup before the page it covers."""
    for handler in (handle_replace_dish, handle_add_dish):
        insert_before("handle_archive_target_member", handler, only=("utils_chaos",))


def apply():
    """Hand out dishes instead of waiting on a grey Confirm."""
    global _patched
    if _patched:
        return
    register(install)
    _patched = True
