"""Bookmark the dishes to cook in a Season 6 Chaos.

Season 6 opens a run by asking which dishes to cook, and marks the ingredients they need for the rest of the run. Upstream predates the season,
so it would press Confirm with nothing bookmarked. The Swarm dish Full Course needs is picked once it is on the list, and the two dishes whose
recipes every account starts with fill what is left.
"""

from ok import Logger

from src.en.handlers import insert_before, register
from src.en.screen import text_in_region
from src.en.state import progress_on

logger = Logger.get_logger(__name__)

# The screen's title, "Bookmark the dish you intend to craft.", as (x1, y1, x2, y2). It stays readable behind the open dish list.
TITLE = "dish you intend to"
TITLE_REGION = (0.300, 0.100, 0.720, 0.160)
# The dish list's own title, "Bookmark (1/2)", and how it reads once both slots are taken.
LIST_TITLE = "bookmark"
LIST_TITLE_REGION = (0.690, 0.030, 0.860, 0.075)
FULL = "2/2"
# The dish names in the list, and the X that closes it.
LIST_REGION = (0.780, 0.250, 0.985, 0.740)
CLOSE = (0.968, 0.053)
# The button under the list, which reads "Remove Bookmark" for a dish that already has one.
ADD = "add bookmark"
ADD_REGION = (0.710, 0.895, 0.980, 0.965)
# The second slot, which opens the list and is the last to be filled. A filled slot shows its dish's "[ Dish / Course 12 ]" line.
SLOT = (0.603, 0.520)
COURSE = "course"
COURSE_REGION = (0.310, 0.600, 0.690, 0.660)
SLOTS = 2
# The "Do not show again today" box.
HIDE = (0.403, 0.796)
# The dishes to bookmark, best first, by words no other dish has: Invader Energy Bar, Seed of Seeding Sandwich, then Dark Star Brunch. Only the
# first page of the list is looked at, and the Craft Dish page puts a bookmark right later.
DISHES = ("energy bar", "sandwich", "brunch")
# How many times the slot is tapped before giving up on the list opening.
OPEN_LIMIT = 3
# Seconds without seeing the screen after which it counts as a new one.
FORGET = 60
# Set on the task: the `Progress` made on the screen.
PROGRESS = "_en_bookmark_progress"

_patched = False


class Progress:
    """What has been done on one showing of the Bookmark screen."""

    def __init__(self):
        """Start with nothing tried."""
        # How many of `DISHES` have been tapped in the list.
        self.tried = 0
        # True while the last tap was on a dish, so an Add Bookmark button belongs to it.
        self.selected = False
        # How many times the slot was tapped to open the list.
        self.opened = 0
        # True once there is nothing more to bookmark.
        self.done = False
        # True once the "Do not show again today" box was tapped. A second tap would untick it.
        self.hidden = False


def handle_bookmark(task):
    """Bookmark the dishes in `DISHES`, tick the box that hides the screen for the day, and leave Confirm to upstream.

    Args:
        task: The running Chaos task, whose `all_texts` holds the current OCR pass.

    Returns:
        True when it tapped something, and False off this screen or once only Confirm is left.
    """
    if text_in_region(task, TITLE, TITLE_REGION) is None:
        return False
    progress = progress_on(task, PROGRESS, Progress, FORGET)
    title = text_in_region(task, LIST_TITLE, LIST_TITLE_REGION)
    if title is not None:
        pick_dish(task, progress, FULL in title.name)
    elif not progress.done and progress.opened < OPEN_LIMIT and slots_filled(task) < SLOTS:
        progress.opened += 1
        task.click_relative(*SLOT)
    elif not progress.hidden:
        progress.hidden = True
        task.click_relative(*HIDE)
    else:
        return False
    task.sleep(1)
    return True


def pick_dish(task, progress, full):
    """Take the next step in the open dish list: add the selected dish, select the next one, or close the list.

    Args:
        task: The running Chaos task.
        progress: This screen's `Progress`, which is updated.
        full: True when both slots are taken.
    """
    add = text_in_region(task, ADD, ADD_REGION)
    if progress.selected and add is not None and not full:
        progress.selected = False
        task.click_box(add)
        return
    progress.selected = False
    while not full and progress.tried < len(DISHES):
        dish = DISHES[progress.tried]
        progress.tried += 1
        row = text_in_region(task, dish, LIST_REGION)
        if row is not None:
            logger.info(f"bookmarking the dish {row.name}")
            progress.selected = True
            task.click_box(row)
            return
        logger.info(f"the dish list does not show {dish}")
    progress.done = True
    task.click_relative(*CLOSE)


def slots_filled(task):
    """Count the bookmark slots that already hold a dish.

    Args:
        task: The running Chaos task.

    Returns:
        How many slots show a dish's course line.
    """
    left, top, right, bottom = COURSE_REGION
    middle = (left + right) / 2
    return sum(text_in_region(task, COURSE, half) is not None for half in ((left, top, middle, bottom), (middle, top, right, bottom)))


def apply():
    """Bookmark the dishes ahead of the Confirm that would skip them."""
    global _patched
    if _patched:
        return
    register(lambda: insert_before("handle_confirm", handle_bookmark, only=("utils_chaos",)))
    _patched = True
